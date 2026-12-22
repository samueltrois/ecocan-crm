"""KI liest Lieferanten-PDF, wendet den Faktor an, glättet die Texte; ein Mensch gibt frei [A-06] [A-04] [A-02] [R-02] [T-06]
(Architektur 12.8, 12.9, 12.13; Vertrag „KI aus Lieferanten-PDF“).

Ablauf:
1. POST /angebote/{id}/lieferanten-pdf: Prüfungen (Recht, Sichtbarkeit, bearbeitbar, PDF, Größe, Doppelt), dann
   die Datenschutz-Sperre KI_DOKUMENTE_EXTERN, dann der KI-Adapter (pdf_auslesen, texte_glaetten,
   produktgruppe_vorschlagen für Zeilen ohne Gruppe aus dem Artikel, 12.16). Erst wenn alles
   geklappt hat, werden Dokument (Kategorie lieferanten_pdf) und Freigabe (Typ ki_angebot) gespeichert.
2. POST /freigaben/{id}/entscheiden: Bei Freigabe werden die Positionen hinten angehängt und die Artikel nach
   12.9 verknüpft oder angelegt (keine Doppeleinträge). Bei Ablehnung bleibt nur das Dokument.
"""

import hashlib
import os
import re
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import Float, cast, func, select
from sqlalchemy.orm import Session

from app.angebot_dienst import (
    bearbeitbar_pruefen,
    ek_recht,
    faktor_ermitteln,
    flush,
    heute,
    menge_runden,
    position_berechnen,
    produktgruppe_id,
    vk_aus_faktor,
)
from app.auswahl import wert_id
from app.fehler import ApiFehler
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.ki import GruppeAuswahl, KiKontext, PdfAuswertung, dokumente_an_adapter_erlaubt, ki_adapter
from app.modelle import Angebot, AngebotPosition, Artikel, Dokument, Firma, Freigabe, Produktgruppe
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, RECHT_PREISE_EK_SEHEN, Angemeldet
from app.schemas_angebote import PositionEingabe
from app.schemas_firmen import KiPositionKorrektur
from app.sichtbarkeit import firma_holen, firma_sichtbar

MAX_BYTES = 20 * 1024 * 1024
PDF_MIME = {"application/pdf", "application/x-pdf"}
LIEFERANT_AEHNLICH_AB = 0.6
ZIFFERN = r"\d+"


# ---------------------------------------------------------------- Hilfen


def _f(wert) -> float | None:
    return None if wert is None else float(wert)


def ziffern_gleich(original: str, neu: str) -> bool:
    """[A-06] (12.13) Alle Ziffernfolgen des Originals müssen im geglätteten Text vorkommen."""
    return not (Counter(re.findall(ZIFFERN, original)) - Counter(re.findall(ZIFFERN, neu)))


def _lieferant_zuordnen(sitzung: Session, angemeldet: Angemeldet, a: PdfAuswertung, lieferant_firma_id: int | None) -> dict:
    """UID -> firma.uid, sonst Name ähnlich (K-03-Logik). Nur sichtbare Firmen; es wird nichts angelegt."""
    from app.firmen_dienst import name_normalisieren

    firma, zuordnung = None, None
    if lieferant_firma_id is not None:
        firma, zuordnung = firma_holen(sitzung, angemeldet, lieferant_firma_id), "eingabe"
    elif a.lieferant_uid:
        uid = "".join(ch for ch in a.lieferant_uid.upper() if ch.isalnum())
        firma = sitzung.scalars(select(Firma).where(Firma.uid == uid, firma_sichtbar(angemeldet, Firma.id))).first()
        zuordnung = "uid" if firma else None
    if firma is None and lieferant_firma_id is None and a.lieferant_name:
        norm = name_normalisieren(sitzung, a.lieferant_name)
        wert = cast(func.similarity(Firma.name_normalisiert, norm), Float)
        z = sitzung.execute(select(Firma, wert).where(wert >= LIEFERANT_AEHNLICH_AB, firma_sichtbar(angemeldet, Firma.id))
                            .order_by(wert.desc(), Firma.id).limit(1)).first()
        if z is not None:
            firma, zuordnung = z[0], "name"
    return {"firma_id": firma.id if firma else None, "name": firma.name if firma else None, "zuordnung": zuordnung,
            "name_erkannt": a.lieferant_name, "uid_erkannt": a.lieferant_uid}


def _artikel_sichtbar(sitzung: Session, angemeldet: Angemeldet, artikel_id: int) -> Artikel | None:
    from app.routers.artikel import _sichtbar

    return sitzung.scalars(select(Artikel).where(Artikel.id == artikel_id, _sichtbar(angemeldet))).first()


def _pg_code(sitzung: Session, pg_id: int | None) -> str | None:
    return sitzung.scalar(select(Produktgruppe.code).where(Produktgruppe.id == pg_id)) if pg_id else None


# ---------------------------------------------------------------- 1. Hochladen und Auslesen


def _datei_lesen(datei: UploadFile) -> bytes:
    inhalt = datei.file.read(MAX_BYTES + 1)
    if len(inhalt) > MAX_BYTES:
        raise ApiFehler(413, "datei_zu_gross", "Das PDF ist zu groß (höchstens 20 MB).", {"max_bytes": MAX_BYTES})
    if not inhalt:
        raise ApiFehler(422, "pdf_leer", "Die Datei ist leer.", {"feld": "datei"})
    mime = (datei.content_type or "").split(";")[0].strip().lower()
    if mime not in PDF_MIME or not inhalt.startswith(b"%PDF"):
        raise ApiFehler(422, "kein_pdf", "Bitte ein PDF hochladen.", {"feld": "datei", "mime_typ": mime or None})
    return inhalt


def _aktive_gruppen(sitzung: Session) -> list[GruppeAuswahl]:
    """[A-06] (12.16) Nur Code und Name der aktiven Produktgruppen (keine Faktoren, keine Preise)."""
    return [GruppeAuswahl(code=c, name=n) for c, n in sitzung.execute(
        select(Produktgruppe.code, Produktgruppe.name).where(Produktgruppe.aktiv.is_(True)).order_by(Produktgruppe.code))]


def positionen_vorschlagen(sitzung: Session, angemeldet: Angemeldet, a: Angebot, auswertung: PdfAuswertung,
                           geglaettet: list[str], lieferant_id: int | None,
                           vorschlagen: Callable[[list[str], list[GruppeAuswahl]], Any] | None = None,
                           ) -> tuple[list[dict[str, Any]], list[str]]:
    """Je Zeile: Artikel-Abgleich (12.9), Produktgruppe aus dem Artikel, sonst Vorschlag des KI-Adapters (12.16),
    Faktor (12.3) und VK = EK × Faktor. Ergebnis: Zeilen und Hinweise für daten.hinweise.

    Reihenfolge der Hinweise je Zeile: glaettung_verworfen, menge_unklar, gruppe_vorgeschlagen bzw.
    gruppe_vorschlag_verworfen, ek_fehlt, faktor_fehlt."""
    from app.routers.artikel import abgleich

    zeilen = []
    for z, text in zip(auswertung.zeilen, geglaettet, strict=True):
        hinweise: list[str] = []
        if not ziffern_gleich(z.bezeichnung, text) or not text.strip():
            text = z.bezeichnung.strip()   # Originaltext bleibt (12.13)
            hinweise.append("glaettung_verworfen")
        einheit_roh = (z.einheit or "").strip()
        nummer = (z.artikelnummer or "").strip() or None
        x, kandidaten = abgleich(sitzung, lieferant_id, nummer, text)
        pg_id = x.produktgruppe_id if x else None
        einheit = einheit_roh or (x.einheit if x else "Stk")
        menge = menge_runden(z.menge, einheit)
        if menge != z.menge:
            hinweise.append("menge_unklar")
        zeilen.append({"z": z, "text": text, "nummer": nummer, "x": x, "kandidaten": kandidaten, "pg_id": pg_id,
                       "pg_quelle": "artikel" if pg_id else None, "einheit": einheit, "menge": menge, "hinweise": hinweise})

    # [A-06] (12.16) Vorschlag nur für Zeilen ohne Gruppe aus dem Artikel und nur, wenn es aktive Gruppen gibt
    globale_hinweise: list[str] = []
    offen = [e for e in zeilen if e["pg_id"] is None]
    gruppen = _aktive_gruppen(sitzung) if (vorschlagen is not None and offen) else []
    if offen and gruppen:
        antwort = vorschlagen([e["text"] for e in offen], gruppen)
        ids = dict(sitzung.execute(select(Produktgruppe.code, Produktgruppe.id).where(
            Produktgruppe.code.in_([g.code for g in gruppen]))).all())
        if not isinstance(antwort, list) or len(antwort) != len(offen):
            globale_hinweise.append("gruppe_vorschlag_verworfen")   # alle Vorschläge verworfen
        else:
            for e, code in zip(offen, antwort, strict=True):
                if code is None:
                    continue
                if isinstance(code, str) and code in ids:
                    e["pg_id"], e["pg_quelle"] = ids[code], "vorschlag"
                    e["hinweise"].append("gruppe_vorgeschlagen")
                else:
                    e["hinweise"].append("gruppe_vorschlag_verworfen")   # unbekannter Code: Zeile bleibt ohne Gruppe

    aus = []
    for nr, e in enumerate(zeilen, start=1):
        z, x, kandidaten, hinweise = e["z"], e["x"], e["kandidaten"], e["hinweise"]
        ek = z.ek_einzel
        faktor, quelle = faktor_ermitteln(sitzung, a, e["pg_id"])
        vk = vk_aus_faktor(ek, faktor) if (faktor is not None and ek is not None) else None
        if ek is None:
            hinweise.append("ek_fehlt")
        if faktor is None:
            hinweise.append("faktor_fehlt")
        aus.append({
            "zeile": nr, "text_original": z.bezeichnung, "text": e["text"], "artikelnummer": e["nummer"],
            "hersteller": z.hersteller, "menge": _f(e["menge"]), "einheit": e["einheit"], "ek_einzel": _f(ek),
            "produktgruppe": _pg_code(sitzung, e["pg_id"]), "produktgruppe_quelle": e["pg_quelle"],
            "faktor": _f(faktor), "faktor_quelle": quelle if vk is not None else None, "vk_einzel": _f(vk),
            "artikel_id": x.id if x else None,
            "artikel_kandidaten": [{"id": k.id, "artikelnummer": k.artikelnummer, "bezeichnung": k.bezeichnung,
                                    "aehnlichkeit": round(w, 2), "ek_listenpreis": _f(k.ek_listenpreis)} for k, w in kandidaten],
            "artikel_aktion": "verknuepfen" if x else ("keiner" if kandidaten else "neu"),
            "hinweise": hinweise,
        })
    return aus, globale_hinweise


def pdf_hochladen(sitzung: Session, angemeldet: Angemeldet, angebot_id: int, datei: UploadFile,
                  lieferant_firma_id: int | None) -> Freigabe:
    """[A-06] POST /angebote/{id}/lieferanten-pdf. Ergebnis: offene Freigabe ki_angebot (noch keine Positionen)."""
    from app.angebot_dienst import angebot_holen
    from app.routers.dokumente import ablage

    if not ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Lieferanten-PDFs enthalten Einkaufspreise. Dafür fehlt Ihnen das Recht.",
                        {"recht": RECHT_PREISE_EK_SEHEN})
    a = angebot_holen(sitzung, angemeldet, angebot_id, sperren=True)
    bearbeitbar_pruefen(a)
    if lieferant_firma_id is not None:
        firma_holen(sitzung, angemeldet, lieferant_firma_id)
    inhalt = _datei_lesen(datei)
    sha = hashlib.sha256(inhalt).hexdigest()
    vorhanden = sitzung.scalars(select(Dokument).where(Dokument.angebot_id == a.id, Dokument.sha256 == sha)).first()
    if vorhanden is not None:
        offen = sitzung.scalars(select(Freigabe).where(Freigabe.typ == "ki_angebot", Freigabe.status == "offen",
                                                       Freigabe.daten["dokument_id"].astext == str(vorhanden.id))).first()
        raise ApiFehler(409, "pdf_vorhanden", "Dieses PDF ist an diesem Angebot schon hochgeladen.",
                        {"dokument_id": vorhanden.id, "freigabe_id": offen.id if offen else None})
    # Datenschutz-Sperre vor jedem Aufruf des Adapters (12.8)
    try:
        adapter = ki_adapter()
        dokumente_an_adapter_erlaubt(adapter.name)
        kontext = KiKontext(heute=heute(sitzung))
        auswertung = adapter.pdf_auslesen(inhalt, kontext)
        if not auswertung.zeilen:
            raise ApiFehler(422, "pdf_leer", "Im PDF wurden keine Positionen erkannt.", {"hinweise": auswertung.hinweise})
        roh = [z.bezeichnung for z in auswertung.zeilen]
        geglaettet = adapter.texte_glaetten(roh, kontext)
        hinweise = list(auswertung.hinweise)
        if not isinstance(geglaettet, list) or len(geglaettet) != len(roh):
            geglaettet, hinweise = list(roh), hinweise + ["glaettung_verworfen"]
        lieferant = _lieferant_zuordnen(sitzung, angemeldet, auswertung, lieferant_firma_id)
        # [A-06] (12.16) Produktgruppe vorschlagen: im selben try, also hinter der Sperre KI_DOKUMENTE_EXTERN
        positionen, gruppen_hinweise = positionen_vorschlagen(
            sitzung, angemeldet, a, auswertung, [str(t) for t in geglaettet], lieferant["firma_id"],
            lambda texte, gruppen: adapter.produktgruppe_vorschlagen(texte, gruppen, kontext))
        hinweise += gruppen_hinweise
    except AdapterNichtKonfiguriert as e:
        raise ApiFehler(503, "adapter_nicht_konfiguriert", e.meldung, {"adapter": e.adapter, "dienst": e.dienst}) from e

    # Datei ablegen und Dokument + Freigabe in einer Transaktion
    jetzt = datetime.now(UTC)
    relativ = Path(f"{jetzt:%Y}") / f"{jetzt:%m}" / uuid.uuid4().hex
    ziel = ablage() / relativ
    ziel.parent.mkdir(parents=True, exist_ok=True)
    temp = ziel.with_suffix(".teil")
    temp.write_bytes(inhalt)
    os.replace(temp, ziel)
    try:
        from app.routers.dokumente import _dateiname

        d = Dokument(dateiname=_dateiname(datei.filename or "lieferantenangebot.pdf"), mime_typ="application/pdf",
                     groesse_bytes=len(inhalt), sha256=sha, speicherpfad=relativ.as_posix(),
                     kategorie_id=wert_id(sitzung, "dokumentkategorie", "lieferanten_pdf", "kategorie"),
                     beschreibung="Lieferantenangebot (KI-Auswertung)",
                     firma_id=lieferant["firma_id"] if lieferant_firma_id is not None else a.firma_id,
                     angebot_id=a.id, hochgeladen_von=angemeldet.benutzer.id)
        sitzung.add(d)
        flush(sitzung)
        f = Freigabe(typ="ki_angebot", status="offen", erforderliches_recht=RECHT_ANGEBOT_BEARBEITEN,
                     bezug_tabelle="angebot", bezug_id=a.id, beantragt_von=angemeldet.benutzer.id,
                     daten={"dokument_id": d.id, "adapter": adapter.name, "angebot_nummer": a.nummer, "lieferant": lieferant,
                            "hinweise": hinweise, "positionen": positionen})
        sitzung.add(f)
        flush(sitzung)
        sitzung.commit()
    except BaseException:
        sitzung.rollback()
        ziel.unlink(missing_ok=True)
        raise
    sitzung.refresh(f)
    return f


# ---------------------------------------------------------------- 2. Entscheiden


def _artikel_fuer_zeile(sitzung: Session, angemeldet: Angemeldet, z: dict, k: KiPositionKorrektur | None, text: str,
                        ek: Decimal | None, pg_code: str | None, einheit: str, lieferant_id: int | None,
                        aehnliche_bestaetigt: bool) -> Artikel | None:
    """Artikel nach 12.9 verknüpfen oder anlegen (409 aehnliche_artikel / artikel_doppelt mit Zeile)."""
    from app.routers.artikel import abgleich, treffer_liste

    aktion = (k.artikel_aktion if k and k.artikel_aktion else None) or z.get("artikel_aktion") or "keiner"
    preis_aktualisieren = bool(k and k.artikel_preis_aktualisieren)
    if aktion == "keiner":
        return None
    if aktion == "verknuepfen":
        artikel_id = (k.artikel_id if k and k.artikel_id is not None else None) or z.get("artikel_id")
        x = _artikel_sichtbar(sitzung, angemeldet, artikel_id) if artikel_id else None
        if x is None:
            raise ApiFehler(422, "artikel_unbekannt", f"Zeile {z['zeile']}: Diesen Artikel gibt es nicht.",
                            {"zeile": z["zeile"], "artikel_id": artikel_id})
    else:   # neu
        nummer = z.get("artikelnummer")
        x, treffer = abgleich(sitzung, lieferant_id, nummer, text)
        if x is None and nummer is None and treffer and not aehnliche_bestaetigt:
            raise ApiFehler(409, "aehnliche_artikel", f"Zeile {z['zeile']}: Es gibt ähnliche Artikel bei diesem Lieferanten. "
                            "Bitte einen verknüpfen oder die Neuanlage bestätigen.", {"zeile": z["zeile"], "treffer": treffer_liste(treffer)})
        if x is not None and nummer is None:
            raise ApiFehler(409, "artikel_doppelt", f"Zeile {z['zeile']}: Diesen Artikel gibt es schon.",
                            {"zeile": z["zeile"], "artikel_id": x.id, "bezeichnung": x.bezeichnung})
        if x is None:   # neu anlegen; gleiche Nummer beim selben Lieferanten = derselbe Artikel (12.9, Regel 1)
            x = Artikel(lieferant_firma_id=lieferant_id, artikelnummer=nummer, hersteller=z.get("hersteller"),
                        bezeichnung=text.strip(), produktgruppe_id=produktgruppe_id(sitzung, pg_code), einheit=einheit,
                        ek_listenpreis=ek)
            sitzung.add(x)
            flush(sitzung)
            return x
    if preis_aktualisieren and ek is not None:
        x.ek_listenpreis = ek
    return x


def ki_angebot_entscheiden(sitzung: Session, angemeldet: Angemeldet, f: Freigabe, eingabe) -> None:
    """[A-06] Freigeben: Positionen hinten anhängen, Artikel verknüpfen/anlegen. Ablehnen: nur Status.
    Bei jedem Fehler bleibt die Freigabe offen (keine Änderung, die Transaktion wird verworfen)."""
    if not ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Über KI-Angebote entscheidet, wer Einkaufspreise sehen darf.",
                        {"recht": RECHT_PREISE_EK_SEHEN})
    if eingabe.entscheidung != "freigeben":
        f.status = "abgelehnt"
        return
    a = sitzung.scalars(select(Angebot).where(Angebot.id == f.bezug_id).with_for_update()).first()
    daten = f.daten or {}
    if a is None or sitzung.get(Dokument, daten.get("dokument_id")) is None:
        raise ApiFehler(409, "freigabe_veraltet", "Angebot oder PDF gibt es nicht mehr.", None)
    bearbeitbar_pruefen(a)
    lieferant_id = eingabe.lieferant_firma_id if eingabe.lieferant_firma_id is not None else (daten.get("lieferant") or {}).get("firma_id")
    if lieferant_id is not None:
        firma_holen(sitzung, angemeldet, lieferant_id)
    vorschlag = {z["zeile"]: z for z in daten.get("positionen") or []}
    korrekturen: dict[int, KiPositionKorrektur] = {}
    for k in eingabe.positionen or []:
        if k.zeile not in vorschlag or k.zeile in korrekturen:
            raise ApiFehler(422, "validierung", "Diese Zeile gibt es im Vorschlag nicht (oder doppelt).",
                            [{"feld": "positionen", "fehler": "zeile_unbekannt", "hinweis": f"Zeile {k.zeile}"}])
        korrekturen[k.zeile] = k
    nr = int(sitzung.scalar(select(func.coalesce(func.max(AngebotPosition.pos_nr), 0)).where(AngebotPosition.angebot_id == a.id)))
    neue = 0
    for zeile in sorted(vorschlag):
        z, k = vorschlag[zeile], korrekturen.get(zeile)
        if k is not None and k.weglassen:
            continue
        gesetzt = k.model_fields_set if k else set()
        text = k.text.strip() if k and k.text else z["text"]
        einheit = (k.einheit.strip() if k and k.einheit else None) or z.get("einheit") or "Stk"
        ek_roh = k.ek_einzel if "ek_einzel" in gesetzt else z.get("ek_einzel")
        ek = None if ek_roh is None else Decimal(str(ek_roh))
        # [A-06] (12.16) Vorrang der Gruppe: Korrektur des Menschen (auch null) > Gruppe des tatsächlich verknüpften
        # Artikels > Vorschlag aus daten. Ein neu angelegter Artikel bekommt die so ermittelte Gruppe.
        korrigiert = "produktgruppe" in gesetzt
        pg_code = k.produktgruppe if korrigiert else z.get("produktgruppe")
        artikel = _artikel_fuer_zeile(sitzung, angemeldet, z, k, text, ek, pg_code, einheit, lieferant_id, eingabe.aehnliche_bestaetigt)
        if not korrigiert and artikel is not None and artikel.produktgruppe_id is not None:
            pg_code = _pg_code(sitzung, artikel.produktgruppe_id)
        faktor = vk = None
        if k is not None and k.faktor is not None and (z.get("faktor") is None or Decimal(str(k.faktor)) != Decimal(str(z["faktor"]))):
            faktor = k.faktor                                    # geändert = manuell
        elif k is not None and k.vk_einzel is not None and (z.get("vk_einzel") is None or Decimal(str(k.vk_einzel)) != Decimal(str(z["vk_einzel"]))):
            vk = k.vk_einzel                                     # VK direkt
        e = PositionEingabe(
            artikel_id=artikel.id if artikel else None, produktgruppe=pg_code, text=text,
            menge=k.menge if k and k.menge is not None else Decimal(str(z["menge"])), einheit=einheit,
            ek_einzel=ek, faktor=faktor, vk_einzel=vk,
            rabatt_pct=k.rabatt_pct if k and k.rabatt_pct is not None else Decimal("0"),
            ist_optional=bool(k.ist_optional) if k and k.ist_optional is not None else False,
        )
        werte = position_berechnen(sitzung, a, e, None, True, zeile, gruppe_aus_artikel=not korrigiert)
        nr += 1
        sitzung.add(AngebotPosition(angebot_id=a.id, pos_nr=nr, **werte))
        flush(sitzung)
        neue += 1
    if neue == 0:
        raise ApiFehler(422, "keine_positionen", "Es bleibt keine Position übrig. Lehnen Sie den Vorschlag stattdessen ab.", None)
    f.status = "freigegeben"
    f.ergebnis_tabelle, f.ergebnis_id = "angebot", a.id

