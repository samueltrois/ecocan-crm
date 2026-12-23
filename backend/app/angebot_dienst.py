"""Geschäftslogik Angebote [A-01] [A-02] [A-03] [A-04] [A-05] [R-02] (docs/architektur.md §12).

* Faktor einer Position (12.3) wird NUR hier ermittelt: manuell > Projektfaktor (nur bei gleichem
  Vertriebsweg oder Projekt ohne Vertriebsweg) > Standardfaktor (Produktgruppe, Vertriebsweg) > keiner
  (dann VK direkt Pflicht, sonst 422 preis_fehlt). Kein stiller Rückfall auf 1,0.
* Geld wird nur mit Decimal und ROUND_HALF_UP gerundet (wie PostgreSQL round(numeric, 2)), nie mit
  round(): 84,5 × 1,45 = 122,525 -> 122,53. Sonst scheitert der CHECK angebot_position_faktor_ck.
* Marge, Mindestmarge und Freigabe-Stand rechnet die Datenbank (Sicht v_angebot_kalkulation,
  angebot_marge_ok, angebot_pruefsumme aus 0005). Die API liest nur.
* R-02: Ohne preise.ek_sehen fehlen EK, Faktor, Faktor-Quelle, Marge und Margengründe überall.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Boolean, Float, func, literal, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ausgabe import benutzer_kurz, personenname
from app.auswahl import wert_id, wert_kurz
from app.config import einstellungen as app_einstellungen
from app import zusatzfelder as zf
from app.fehler import ApiFehler, trigger_fehler
from app.mailing_dienst import platzhalter_pruefen
from app.modelle import (
    Angebot,
    AngebotPosition,
    Artikel,
    Aufschlagsfaktor,
    Beschaeftigung,
    Dokument,
    EmailNachricht,
    Firma,
    Freigabe,
    Person,
    Produktgruppe,
    Projekt,
    ProjektFaktor,
)
from app.rechte import RECHT_MARGE_FREIGEBEN, RECHT_PREISE_EK_SEHEN, Angemeldet
from app.sichtbarkeit import firma_holen, firma_sichtbar, projekt_sichtbar

GELD = Decimal("0.01")
BEARBEITBAR = ("entwurf", "freigabe_noetig", "freigegeben")
VERSENDET_ODER_DANACH = ("versendet", "angenommen", "abgelehnt", "storniert")
VERSCHIEBUNG_POS_NR = 1_000_000  # UNIQUE (angebot_id, pos_nr) ist nicht aufschiebbar, pos_nr > 0


# ---------------------------------------------------------------- Rundung [A-02] (12.14)


def geld(wert) -> Decimal:
    """Kaufmännisch auf Cent (halb weg von null), wie PostgreSQL round(numeric, 2)."""
    return Decimal(wert).quantize(GELD, rounding=ROUND_HALF_UP)


def vk_aus_faktor(ek, faktor) -> Decimal:
    """[A-02] vk_einzel = round(ek_einzel × faktor, 2) – dieselbe Rechnung wie der CHECK angebot_position_faktor_ck."""
    return geld(Decimal(ek) * Decimal(faktor))


def menge_runden(menge, einheit: str) -> Decimal:
    """[A-05] (12.7) Stk: kaufmännisch auf ganze Stück, mindestens 1; sonst 3 Nachkommastellen (mindestens 0,001)."""
    if einheit == "Stk":
        return max(Decimal(menge).quantize(Decimal("1"), rounding=ROUND_HALF_UP), Decimal("1"))
    return max(Decimal(menge).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP), Decimal("0.001"))


def marge_pct(vk_gesamt, ek_gesamt) -> Decimal | None:
    if ek_gesamt is None or vk_gesamt is None or Decimal(vk_gesamt) <= 0:
        return None
    return geld((Decimal(vk_gesamt) - Decimal(ek_gesamt)) / Decimal(vk_gesamt) * 100)


def zahl(wert) -> float | None:
    return None if wert is None else float(wert)


# ---------------------------------------------------------------- Einstellungen


def einstellung(sitzung: Session, schluessel: str):
    return sitzung.execute(text("SELECT wert FROM einstellung WHERE schluessel = :s"), {"s": schluessel}).scalar()


def heute(sitzung: Session) -> date:
    return sitzung.scalar(select(func.current_date()))


def gueltig_bis_standard(sitzung: Session, datum: date) -> date | None:
    """[A-08] (12.6, Frage 23) datum + angebot_gueltig_tage; ohne Einstellung kein Standard."""
    tage = einstellung(sitzung, "angebot_gueltig_tage")
    if isinstance(tage, bool) or not isinstance(tage, (int, float)):
        return None
    return datum + timedelta(days=int(tage))


# ---------------------------------------------------------------- Laden und Rechte [R-02]


def ek_recht(angemeldet: Angemeldet) -> bool:
    return angemeldet.hat(RECHT_PREISE_EK_SEHEN)


def angebot_holen(sitzung: Session, angemeldet: Angemeldet, angebot_id: int, sperren: bool = False) -> Angebot:
    """Angebot laden; 404, wenn es nicht existiert oder die Firma nicht sichtbar ist (R-02, 12.1)."""
    q = select(Angebot).where(Angebot.id == angebot_id, firma_sichtbar(angemeldet, Angebot.firma_id))
    if sperren:
        q = q.with_for_update(of=Angebot)
    a = sitzung.scalars(q).first()
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Angebot wurde nicht gefunden.", {"angebot_id": angebot_id})
    return a


def ist_bearbeitbar(a: Angebot) -> bool:
    """[A-01] [A-03] (12.6) Positionen änderbar nur in entwurf/freigabe_noetig/freigegeben und ohne Export."""
    return a.status in BEARBEITBAR and a.exportiert_am is None


def bearbeitbar_pruefen(a: Angebot) -> None:
    if not ist_bearbeitbar(a):
        raise ApiFehler(
            409,
            "angebot_gesperrt",
            "Das Angebot ist versendet, exportiert oder abgeschlossen und kann nicht mehr geändert werden. "
            "Duplizieren Sie es für eine neue Fassung.",
            {"feld": "positionen", "status": a.status, "exportiert_am": a.exportiert_am.isoformat() if a.exportiert_am else None},
        )


def projekt_sichtbar_holen(sitzung: Session, angemeldet: Angemeldet, projekt_id: int) -> Projekt:
    p = sitzung.scalars(select(Projekt).where(Projekt.id == projekt_id, projekt_sichtbar(angemeldet, Projekt.id))).first()
    if p is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Projekt wurde nicht gefunden.", {"projekt_id": projekt_id})
    return p


def ansprechpartner_pruefen(sitzung: Session, firma_id: int, beschaeftigung_id: int | None) -> None:
    if beschaeftigung_id is None:
        return
    b = sitzung.get(Beschaeftigung, beschaeftigung_id)
    if b is None or b.firma_id != firma_id:
        raise ApiFehler(
            422,
            "ansprechpartner_falsche_firma",
            "Der Ansprechpartner gehört nicht zu dieser Firma.",
            {"feld": "ansprechpartner_id", "ansprechpartner_id": beschaeftigung_id, "firma_id": firma_id},
        )


def produktgruppe_id(sitzung: Session, code: str | None, feld: str = "produktgruppe") -> int | None:
    if code is None:
        return None
    pg = sitzung.scalars(select(Produktgruppe).where(Produktgruppe.code == code)).first()
    if pg is None:
        raise ApiFehler(422, "produktgruppe_unbekannt", "Diese Produktgruppe gibt es nicht.", {"feld": feld, "wert": code})
    return pg.id


# ---------------------------------------------------------------- Speichern mit Übersetzung der DB-Regeln


def speichern(sitzung: Session) -> None:
    """Commit. Regeln, die die Datenbank ablehnt (Trigger/CHECKs aus 0005), kommen als passender Code,
    nie als 500 (Vertrag Block A, „Datenbankfehler“). Die API prüft vorher selbst."""
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        raise db_fehler(e) from e


def flush(sitzung: Session) -> None:
    """flush() mit derselben Übersetzung wie speichern()."""
    try:
        sitzung.flush()
    except IntegrityError as e:
        sitzung.rollback()
        raise db_fehler(e) from e


def db_fehler(e: IntegrityError) -> ApiFehler:
    bekannt = trigger_fehler(e)  # [R-03] Block-R-Trigger (zusatzfeld_*)
    if bekannt is not None:
        return bekannt
    orig = getattr(e, "orig", None)
    diag = getattr(orig, "diag", None)
    meldung = getattr(diag, "message_primary", None) or str(orig)
    constraint = getattr(diag, "constraint_name", None)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate == "23505" and constraint == "angebot_lexware_uk":
        return ApiFehler(409, "lexware_nummer_doppelt", "Diese Lexware-Nummer ist schon bei einem anderen Angebot eingetragen.",
                         {"feld": "lexware_nummer"})
    if sqlstate == "23505" and constraint == "freigabe_mindestmarge_offen_uk":
        return ApiFehler(409, "freigabe_offen", "Für dieses Angebot ist schon eine Freigabe offen.", None)
    if sqlstate == "23505" and constraint == "produktgruppe_code_key":
        return ApiFehler(409, "code_doppelt", "Diesen Code gibt es schon.", {"feld": "code"})
    if sqlstate == "23503":
        return ApiFehler(409, "angebot_nicht_loeschbar", "Am Angebot hängen Daten; stornieren Sie es stattdessen.", None)
    if sqlstate == "23514":
        if "Mindestmarge" in meldung:
            return ApiFehler(409, "mindestmarge_freigabe_noetig",
                             "Das Angebot liegt unter der Mindestmarge und braucht eine Freigabe der Geschäftsführung.", None)
        if "Statuswechsel" in meldung or "Status und Firma" in meldung:
            return ApiFehler(409, "status_wechsel_unzulaessig", "Dieser Statuswechsel ist nicht erlaubt.", None)
        if "gelöscht" in meldung:
            return ApiFehler(409, "angebot_nicht_loeschbar", "Dieses Angebot kann nicht gelöscht werden, nur storniert.", None)
        if "nicht mehr gültig" in meldung:
            return ApiFehler(409, "abgelaufen", "Das Angebot ist nicht mehr gültig.", None)
        if "gesperrt" in meldung or "unveränderlich" in meldung or "zurückgesetzt" in meldung:
            return ApiFehler(409, "angebot_gesperrt", "Das Angebot ist in diesem Stand gesperrt.", None)
        return ApiFehler(422, "validierung", "Die Eingaben verletzen eine Regel der Datenbank.", {"constraint": constraint})
    return ApiFehler(409, "konflikt", "Der Eintrag verletzt eine Regel der Datenbank (z. B. doppelter Wert).", {"constraint": constraint})


# ---------------------------------------------------------------- Faktor [A-02] (12.3)


def faktor_ermitteln(sitzung: Session, a: Angebot, pg_id: int | None) -> tuple[Decimal | None, str | None]:
    """Stufe 2 und 3 aus 12.3: Projektfaktor (nur bei gleichem Vertriebsweg oder Projekt ohne
    Vertriebsweg), sonst Standardfaktor (Produktgruppe, Vertriebsweg des Angebots); sonst (None, None)."""
    if pg_id is None:
        return None, None
    if a.projekt_id is not None:
        projekt_vw = sitzung.scalar(select(Projekt.vertriebsweg_id).where(Projekt.id == a.projekt_id))
        if projekt_vw is None or projekt_vw == a.vertriebsweg_id:
            pf = sitzung.get(ProjektFaktor, (a.projekt_id, pg_id))
            if pf is not None:
                return Decimal(pf.faktor), "projekt"
    af = sitzung.get(Aufschlagsfaktor, (pg_id, a.vertriebsweg_id))
    if af is not None:
        return Decimal(af.faktor), "standard"
    return None, None


PREIS_FEHLT_TEXT = {
    "ohne_produktgruppe": "keine Produktgruppe und kein Preis. Geben Sie einen VK ein oder wählen Sie eine Produktgruppe.",
    "faktor_fehlt": "für diese Produktgruppe und diesen Vertriebsweg ist kein Faktor hinterlegt. Geben Sie einen VK ein.",
    "ek_fehlt": "ohne Einkaufspreis lässt sich kein VK aus dem Faktor rechnen. Geben Sie einen VK ein.",
}


def _preis_fehlt(pos_nr: int, grund: str) -> ApiFehler:
    return ApiFehler(422, "preis_fehlt", "Position " + str(pos_nr) + ": " + PREIS_FEHLT_TEXT[grund], {"pos_nr": pos_nr, "grund": grund})


def position_berechnen(
    sitzung: Session, a: Angebot, e, bisher: AngebotPosition | None, darf_ek: bool, pos_nr: int,
    gruppe_aus_artikel: bool = True,
) -> dict[str, Any]:
    """Spaltenwerte einer Position nach der Preisregel (Vertrag „Positionen und Faktoren“, 12.3, 12.10).

    Ohne preise.ek_sehen behält eine vorhandene Position ihren verborgenen EK und Faktor; wird ihr VK
    geändert, wird sie „VK direkt“ (Faktor NULL), der EK bleibt. Ein unveränderter Faktor bzw. VK
    behält seine Herkunft (standard/projekt), damit Speichern keinen Faktor still neu anwendet.
    gruppe_aus_artikel=False: produktgruppe gilt wie gesendet, auch None (KI-Freigabe mit Korrektur, 12.16).
    """
    gesendet = e.model_fields_set
    artikel = None
    if e.artikel_id is not None:
        artikel = sitzung.get(Artikel, e.artikel_id)
        if artikel is None:
            raise ApiFehler(422, "artikel_unbekannt", "Diesen Artikel gibt es nicht.", {"pos_nr": pos_nr, "artikel_id": e.artikel_id})
    artikel_neu = artikel is not None and (bisher is None or bisher.artikel_id != artikel.id)
    if e.produktgruppe is not None:
        pg_id = produktgruppe_id(sitzung, e.produktgruppe)
    elif bisher is not None and "produktgruppe" not in gesendet and not artikel_neu:
        pg_id = bisher.produktgruppe_id   # nicht mitgesendet = unverändert
    else:
        pg_id = artikel.produktgruppe_id if (artikel and gruppe_aus_artikel) else None
    einheit = (e.einheit or "").strip() or (artikel.einheit if artikel else None) or (bisher.einheit if bisher else None) or "Stk"

    # EK
    if darf_ek:
        if e.ek_einzel is not None:
            ek = e.ek_einzel
        elif artikel_neu:
            ek = artikel.ek_listenpreis
        elif "ek_einzel" in gesendet or bisher is None:
            ek = None
        else:
            ek = bisher.ek_einzel
    else:
        ek = artikel.ek_listenpreis if artikel_neu else (bisher.ek_einzel if bisher else None)
    ek = None if ek is None else Decimal(ek)

    gleicher_stand = bisher is not None and bisher.ek_einzel == ek and bisher.produktgruppe_id == pg_id

    # Faktor und VK (Reihenfolge laut Vertrag)
    if darf_ek and e.faktor is not None:
        faktor = Decimal(e.faktor)
        if ek is None:
            raise ApiFehler(422, "faktor_ohne_ek", "Position " + str(pos_nr) + ": ein Faktor braucht einen Einkaufspreis.", {"pos_nr": pos_nr})
        vk = vk_aus_faktor(ek, faktor)
        if e.vk_einzel is not None and Decimal(e.vk_einzel) != vk:
            raise ApiFehler(
                422, "validierung", "Position " + str(pos_nr) + ": der VK passt nicht zu EK × Faktor.",
                [{"feld": "positionen." + str(pos_nr - 1) + ".vk_einzel", "fehler": "vk_passt_nicht_zum_faktor",
                  "hinweis": "Erwartet " + str(vk) + "."}],
            )
        quelle = bisher.faktor_quelle if (bisher is not None and bisher.faktor == faktor and bisher.faktor_quelle) else "manuell"
    elif e.vk_einzel is not None:
        vk_eingabe = Decimal(e.vk_einzel)
        if gleicher_stand and bisher.faktor is not None and bisher.vk_einzel == vk_eingabe:
            faktor, quelle, vk = bisher.faktor, bisher.faktor_quelle, bisher.vk_einzel   # unverändert gerechnet
        else:
            faktor, quelle, vk = None, None, vk_eingabe                                   # VK direkt
    elif gleicher_stand and bisher.faktor is not None and bisher.faktor_quelle in ("standard", "projekt"):
        faktor, quelle = Decimal(bisher.faktor), bisher.faktor_quelle                     # nicht rückwirkend
        vk = vk_aus_faktor(ek, faktor)
    else:
        if pg_id is None:
            raise _preis_fehlt(pos_nr, "ohne_produktgruppe")
        faktor, quelle = faktor_ermitteln(sitzung, a, pg_id)
        if faktor is None:
            raise _preis_fehlt(pos_nr, "faktor_fehlt")
        if ek is None:
            raise _preis_fehlt(pos_nr, "ek_fehlt")
        vk = vk_aus_faktor(ek, faktor)

    return {
        "artikel_id": artikel.id if artikel else None,
        "produktgruppe_id": pg_id,
        "text": e.text.strip(),
        "menge": Decimal(e.menge),
        "einheit": einheit,
        "ek_einzel": ek,
        "faktor": None if faktor is None else Decimal(faktor),
        "faktor_quelle": quelle,
        "vk_einzel": Decimal(vk),
        "rabatt_pct": Decimal(e.rabatt_pct),
        "ist_optional": e.ist_optional,
    }


def _setzen(p: AngebotPosition, werte: dict[str, Any]) -> bool:
    """Nur geänderte Spalten setzen (jede Änderung setzt eine Freigabe zurück, 12.5)."""
    geaendert = False
    for feld, wert in werte.items():
        if getattr(p, feld) != wert:
            setattr(p, feld, wert)
            geaendert = True
    return geaendert


def positionen_schreiben(sitzung: Session, a: Angebot, soll: list[tuple[AngebotPosition | None, dict[str, Any]]]) -> None:
    """Liste in dieser Reihenfolge speichern: pos_nr = 1, 2, 3 … Nicht mehr enthaltene Positionen
    werden gelöscht. Verschobene Positionen gehen erst auf pos_nr + 1 000 000 (UNIQUE nicht aufschiebbar)."""
    vorhanden = list(sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id)))
    behalten = {p.id for p, _ in soll if p is not None}
    for p in vorhanden:
        if p.id not in behalten:
            sitzung.delete(p)
    flush(sitzung)
    verschoben = False
    for nr, (p, _) in enumerate(soll, start=1):
        if p is not None and p.pos_nr != nr:
            p.pos_nr = VERSCHIEBUNG_POS_NR + nr
            verschoben = True
    if verschoben:
        flush(sitzung)
    for nr, (p, werte) in enumerate(soll, start=1):
        if p is not None:
            _setzen(p, {**werte, "pos_nr": nr})
    flush(sitzung)
    for nr, (p, werte) in enumerate(soll, start=1):
        if p is None:
            sitzung.add(AngebotPosition(angebot_id=a.id, pos_nr=nr, **werte))
    flush(sitzung)


def positionen_ersetzen(sitzung: Session, angemeldet: Angemeldet, a: Angebot, eingaben: list) -> None:
    """[A-02] [R-02] PUT /angebote/{id}/positionen: ganze Liste ersetzen."""
    bearbeitbar_pruefen(a)
    darf_ek = ek_recht(angemeldet)
    if not darf_ek:
        for i, e in enumerate(eingaben, start=1):
            if e.ek_einzel is not None or e.faktor is not None:
                raise ApiFehler(
                    403, "ek_recht_noetig", "Einkaufspreis und Faktor darf nur eingeben, wer Einkaufspreise sehen darf.",
                    {"pos_nr": i, "recht": RECHT_PREISE_EK_SEHEN},
                )
    bisherige = {p.id: p for p in sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id))}
    gesehen: set[int] = set()
    soll = []
    for i, e in enumerate(eingaben, start=1):
        bisher = None
        if e.id is not None:
            bisher = bisherige.get(e.id)
            if bisher is None:
                raise ApiFehler(404, "nicht_gefunden", "Die Position wurde nicht gefunden.", {"pos_nr": i, "position_id": e.id})
            if e.id in gesehen:
                raise ApiFehler(422, "validierung", "Eine Position kommt doppelt vor.",
                                [{"feld": "positionen." + str(i - 1) + ".id", "fehler": "doppelt", "hinweis": "Position doppelt."}])
            gesehen.add(e.id)
        soll.append((bisher, position_berechnen(sitzung, a, e, bisher, darf_ek, i)))
    positionen_schreiben(sitzung, a, soll)


def faktoren_anwenden(sitzung: Session, a: Angebot) -> list[int]:
    """[A-02] (12.3) Positionen mit faktor_quelle standard/projekt nach den aktuellen Faktoren neu rechnen.
    Manuelle Faktoren und VK direkt bleiben. Gibt es für eine Position keinen Faktor mehr, bleibt sie
    unverändert (offene Frage an Samuel, STATUS)."""
    bearbeitbar_pruefen(a)
    geaendert = []
    for p in sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id).order_by(AngebotPosition.pos_nr)):
        if p.faktor_quelle not in ("standard", "projekt") or p.ek_einzel is None:
            continue
        faktor, quelle = faktor_ermitteln(sitzung, a, p.produktgruppe_id)
        if faktor is None:
            continue
        if _setzen(p, {"faktor": faktor, "faktor_quelle": quelle, "vk_einzel": vk_aus_faktor(p.ek_einzel, faktor)}):
            geaendert.append(p.pos_nr)
    flush(sitzung)
    return geaendert


# ---------------------------------------------------------------- Kalkulation [A-03] (12.4)


def kalkulation_roh(sitzung: Session, angebot_id: int) -> dict[str, Any]:
    z = sitzung.execute(text("SELECT * FROM v_angebot_kalkulation WHERE angebot_id = :a"), {"a": angebot_id}).mappings().first()
    return dict(z) if z else {}


def kalkulation_ausgeben(k: dict[str, Any], darf_ek: bool) -> dict[str, Any]:
    aus = {
        "vk_netto": zahl(k["vk_netto"]),
        "vk_optional": zahl(k["vk_optional"]),
        "anzahl_pflicht": int(k["anzahl_pflicht"]),
    }
    if darf_ek:
        gruende = list(k["gruende"] or [])
        aus.update({
            # [R-02] §14.13 E2: anzahl_ohne_ek > 0 ist der Margengrund ek_fehlt, darum nur mit preise.ek_sehen
            "anzahl_ohne_ek": int(k["anzahl_ohne_ek"]),
            "ek_netto": zahl(k["ek_netto"]),
            "marge_eur": zahl(k["marge_eur"]),
            "marge_pct": zahl(k["marge_pct"]),
            "min_marge_pct_optional": zahl(None if k["min_marge_pct_optional"] is None else geld(k["min_marge_pct_optional"])),
            "mindestmarge_pct": zahl(k["mindestmarge_pct"]),
            "unter_mindestmarge": bool(gruende),
            "gruende": gruende,
        })
    return aus


def pruefsumme(sitzung: Session, angebot_id: int) -> str:
    return sitzung.execute(text("SELECT angebot_pruefsumme(:a)"), {"a": angebot_id}).scalar_one()


def marge_ok(sitzung: Session, angebot_id: int) -> bool:
    return bool(sitzung.execute(text("SELECT angebot_marge_ok(:a)"), {"a": angebot_id}).scalar())


def marge_pruefen(sitzung: Session, angemeldet: Angemeldet, a: Angebot) -> None:
    """[A-03] (12.5, 12.10) Vor Versand und Export: ohne gültige Freigabe 409 mindestmarge_freigabe_noetig.
    `details.gruende` nur mit preise.ek_sehen (kein Margen-Orakel). Die DB prüft dasselbe im Trigger."""
    if marge_ok(sitzung, a.id):
        return
    details: dict[str, Any] = {"status": a.status}
    if ek_recht(angemeldet):
        details["gruende"] = list(kalkulation_roh(sitzung, a.id).get("gruende") or [])
    raise ApiFehler(409, "mindestmarge_freigabe_noetig",
                    "Das Angebot braucht eine Freigabe der Geschäftsführung (Mindestmarge). Bitte die Freigabe anfordern.", details)


# ---------------------------------------------------------------- Ausgabe [R-02]


def _position_ausgeben(p: AngebotPosition, artikel: dict, gruppen: dict, darf_ek: bool) -> dict[str, Any]:
    aus = {
        "id": p.id,
        "pos_nr": p.pos_nr,
        "artikel": artikel.get(p.artikel_id),
        "produktgruppe": gruppen.get(p.produktgruppe_id),
        "text": p.text,
        "menge": zahl(p.menge),
        "einheit": p.einheit,
        "vk_einzel": zahl(p.vk_einzel),
        "rabatt_pct": zahl(p.rabatt_pct),
        "vk_gesamt": zahl(p.vk_gesamt),
        "ist_optional": p.ist_optional,
    }
    if darf_ek:
        aus.update({
            "ek_einzel": zahl(p.ek_einzel),
            "ek_gesamt": zahl(p.ek_gesamt),
            "faktor": zahl(p.faktor),
            "faktor_quelle": p.faktor_quelle,
            "marge_pct": zahl(marge_pct(p.vk_gesamt, p.ek_gesamt)),
        })
    return aus


def _gruppen(sitzung: Session, ids) -> dict[int, dict]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {g.id: {"code": g.code, "name": g.name} for g in sitzung.scalars(select(Produktgruppe).where(Produktgruppe.id.in_(ids)))}


def _artikel(sitzung: Session, ids) -> dict[int, dict]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {
        x.id: {"id": x.id, "artikelnummer": x.artikelnummer, "hersteller": x.hersteller, "bezeichnung": x.bezeichnung}
        for x in sitzung.scalars(select(Artikel).where(Artikel.id.in_(ids)))
    }


def annahme_link(a: Angebot) -> str | None:
    if not a.annahme_token:
        return None
    return app_einstellungen().oeffentliche_url.rstrip("/") + "/annahme/" + str(a.annahme_token)


def mindestmarge_freigabe_letzte(sitzung: Session, angebot_id: int) -> Freigabe | None:
    return sitzung.scalars(
        select(Freigabe)
        .where(Freigabe.typ == "mindestmarge", Freigabe.bezug_tabelle == "angebot", Freigabe.bezug_id == angebot_id)
        .order_by(Freigabe.beantragt_am.desc(), Freigabe.id.desc())
    ).first()


def _nachfass_grund(sitzung: Session, a: Angebot) -> str | None:
    from app.nachfass_dienst import gestoppt_grund

    return gestoppt_grund(sitzung, a)


def angebot_ausgeben(sitzung: Session, angemeldet: Angemeldet, a: Angebot) -> dict[str, Any]:
    """Angebot mit Positionen, Kalkulation, jüngster Mindestmarge-Freigabe und Mails [A-01] bis [A-05] [R-02]."""
    darf_ek = ek_recht(angemeldet)
    positionen = list(sitzung.scalars(select(AngebotPosition).where(AngebotPosition.angebot_id == a.id).order_by(AngebotPosition.pos_nr)))
    artikel = _artikel(sitzung, [p.artikel_id for p in positionen])
    gruppen = _gruppen(sitzung, [p.produktgruppe_id for p in positionen])
    firma = sitzung.get(Firma, a.firma_id)
    ansprechpartner = None
    if a.ansprechpartner_id is not None:
        b = sitzung.get(Beschaeftigung, a.ansprechpartner_id)
        if b is not None:
            person = sitzung.get(Person, b.person_id)
            ansprechpartner = {"id": b.id, "person_id": b.person_id, "email": b.email,
                               "name": personenname((person.titel, person.vorname, person.nachname)) if person else ""}
    projekt = None
    if a.projekt_id is not None:
        p = sitzung.get(Projekt, a.projekt_id)
        projekt = {"id": p.id, "nummer": p.nummer, "name": p.name} if p else None
    vorlage = None
    if a.vorlage_angebot_id is not None:
        v = sitzung.get(Angebot, a.vorlage_angebot_id)
        vorlage = {"id": v.id, "nummer": v.nummer} if v else None
    mails = list(sitzung.scalars(select(EmailNachricht).where(EmailNachricht.angebot_id == a.id).order_by(EmailNachricht.gesendet_am)))
    ausgehend = [m.gesendet_am for m in mails if m.richtung == "ausgehend"]
    oeffnungen = [m.erste_oeffnung_am for m in mails if m.erste_oeffnung_am is not None]
    stufen = einstellung(sitzung, "nachfass_tage")
    f = mindestmarge_freigabe_letzte(sitzung, a.id)
    freigabe = None
    if f is not None:
        freigabe = {
            "id": f.id, "status": f.status,
            "beantragt_von": benutzer_kurz(sitzung, f.beantragt_von), "beantragt_am": f.beantragt_am,
            "entschieden_von": benutzer_kurz(sitzung, f.entschieden_von), "entschieden_am": f.entschieden_am,
            "kommentar": f.kommentar,
            "begruendung": (f.daten or {}).get("begruendung"),   # [A-03] Begründung des Antragstellers (kein EK)
            "gilt_fuer_aktuellen_stand": (f.daten or {}).get("stand") == pruefsumme(sitzung, a.id),
        }
    return {
        "id": a.id,
        "nummer": a.nummer,
        "lexware_nummer": a.lexware_nummer,
        "version": a.version,
        "firma": {"id": firma.id, "name": firma.name},
        "ansprechpartner": ansprechpartner,
        "projekt": projekt,
        "vorlage_angebot": vorlage,
        "vertriebsweg": wert_kurz(sitzung, a.vertriebsweg_id),
        "datum": a.datum,
        "gueltig_bis": a.gueltig_bis,
        "status": a.status,
        "abgelaufen": a.gueltig_bis is not None and a.gueltig_bis < heute(sitzung),
        "einleitung": a.einleitung,
        "schlusstext": a.schlusstext,
        "ersteller": benutzer_kurz(sitzung, a.ersteller_id),
        "exportiert_am": a.exportiert_am,
        "versendet_am": min(ausgehend, default=None),
        "bearbeitbar": ist_bearbeitbar(a),
        "nachfass": {"stufe": a.nachfass_stufe, "naechstes_am": a.naechstes_nachfassen_am,
                     "stufen_gesamt": len(stufen) if isinstance(stufen, list) else 0,
                     "gestoppt_grund": _nachfass_grund(sitzung, a)},
        "annahme": {"link": annahme_link(a), "angenommen_am": a.angenommen_am, "angenommen_name": a.angenommen_name,
                    "bemerkung": a.annahme_bemerkung},
        "oeffnung": {"erste_oeffnung_am": min(oeffnungen, default=None), "oeffnungen": sum(m.oeffnungen for m in mails)},
        "positionen": [_position_ausgeben(p, artikel, gruppen, darf_ek) for p in positionen],
        "kalkulation": kalkulation_ausgeben(kalkulation_roh(sitzung, a.id), darf_ek),
        "freigabe": freigabe,
        "mails": [{"id": m.id, "betreff": m.betreff, "gesendet_am": m.gesendet_am, "empfaenger": m.empfaenger,
                   "erste_oeffnung_am": m.erste_oeffnung_am, "oeffnungen": m.oeffnungen} for m in mails],
        **zf.ausgeben(sitzung, "angebot", a.zusatzfelder),  # [R-03]
        "erstellt_am": a.erstellt_am,
        "geaendert_am": a.geaendert_am,
        "bestellungen": _bestellungen(sitzung, angemeldet, a.id),
    }


def _bestellungen(sitzung: Session, angemeldet: Angemeldet, angebot_id: int) -> list[dict[str, Any]]:
    """[B-01] [A-01] Bestellungen zum Angebot (13.11); das Angebot selbst ändert sich nicht."""
    from app.bestellung_dienst import bestellungen_zum_angebot

    return [{k: v for k, v in b.items() if k != "vk_netto"} for b in bestellungen_zum_angebot(sitzung, angemeldet, angebot_id)]


def angebote_kurz_ausgeben(sitzung: Session, angebote: list[Angebot]) -> list[dict[str, Any]]:
    if not angebote:
        return []
    ids = [a.id for a in angebote]
    summen = dict(sitzung.execute(text("SELECT angebot_id, vk_netto FROM v_angebot_kalkulation WHERE angebot_id = ANY(:i)"), {"i": ids}).all())
    versendet = dict(sitzung.execute(
        select(EmailNachricht.angebot_id, func.min(EmailNachricht.gesendet_am))
        .where(EmailNachricht.angebot_id.in_(ids), EmailNachricht.richtung == "ausgehend").group_by(EmailNachricht.angebot_id)
    ).all())
    firmen = {f.id: f.name for f in sitzung.scalars(select(Firma).where(Firma.id.in_({a.firma_id for a in angebote})))}
    pids = {a.projekt_id for a in angebote if a.projekt_id}
    projekte = {}
    if pids:
        projekte = {p.id: {"id": p.id, "nummer": p.nummer, "name": p.name} for p in sitzung.scalars(select(Projekt).where(Projekt.id.in_(pids)))}
    h = heute(sitzung)
    return [
        {
            "id": a.id, "nummer": a.nummer, "lexware_nummer": a.lexware_nummer,
            "firma": {"id": a.firma_id, "name": firmen.get(a.firma_id, "")},
            "projekt": projekte.get(a.projekt_id), "datum": a.datum, "gueltig_bis": a.gueltig_bis, "status": a.status,
            "abgelaufen": a.gueltig_bis is not None and a.gueltig_bis < h,
            "summe_netto": zahl(summen.get(a.id, 0)), "ersteller": benutzer_kurz(sitzung, a.ersteller_id),
            "versendet_am": versendet.get(a.id), "nachfass": {"naechstes_am": a.naechstes_nachfassen_am},
        }
        for a in angebote
    ]


# ---------------------------------------------------------------- Anlegen und Ändern [A-01]


def vertriebsweg_bestimmen(sitzung: Session, code: str | None, projekt: Projekt | None) -> int:
    if code is not None:
        return wert_id(sitzung, "vertriebsweg", code, "vertriebsweg")
    if projekt is not None and projekt.vertriebsweg_id is not None:
        return projekt.vertriebsweg_id
    raise ApiFehler(422, "vertriebsweg_fehlt", "Bitte den Vertriebsweg angeben (direkt oder über Elektriker).", {"feld": "vertriebsweg"})


def _vor_datum() -> ApiFehler:
    return ApiFehler(422, "validierung", "„Gültig bis“ liegt vor dem Angebotsdatum.",
                     [{"feld": "gueltig_bis", "fehler": "vor_datum", "hinweis": "Darf nicht vor dem Angebotsdatum liegen."}])


def angebot_anlegen(sitzung: Session, angemeldet: Angemeldet, e) -> Angebot:
    """[A-01] POST /angebote. Nummer vergibt der Trigger (A-JJJJ-NNN aus datum)."""
    firma_holen(sitzung, angemeldet, e.firma_id)
    ansprechpartner_pruefen(sitzung, e.firma_id, e.ansprechpartner_id)
    projekt = projekt_sichtbar_holen(sitzung, angemeldet, e.projekt_id) if e.projekt_id is not None else None
    vw = vertriebsweg_bestimmen(sitzung, e.vertriebsweg, projekt)
    platzhalter_pruefen(e.einleitung, e.schlusstext, verwendung="angebot")   # [A-07] (12.12)
    zusatz = zf.pruefen(sitzung, "angebot", e.zusatzfelder, None, formular=True)  # [R-03]
    datum = e.datum or heute(sitzung)
    gueltig_bis = e.gueltig_bis or gueltig_bis_standard(sitzung, datum)
    if gueltig_bis is not None and gueltig_bis < datum:
        raise _vor_datum()
    a = Angebot(
        firma_id=e.firma_id, ansprechpartner_id=e.ansprechpartner_id, projekt_id=e.projekt_id, vertriebsweg_id=vw,
        datum=datum, gueltig_bis=gueltig_bis, einleitung=e.einleitung, schlusstext=e.schlusstext,
        ersteller_id=angemeldet.benutzer.id, zusatzfelder=zusatz,
    )
    sitzung.add(a)
    flush(sitzung)
    return a


def _gesperrt(feld: str, a: Angebot) -> ApiFehler:
    return ApiFehler(409, "angebot_gesperrt", "Dieses Feld ist nach Versand, Export oder Abschluss gesperrt.",
                     {"feld": feld, "status": a.status})


def offene_mindestmarge_zurueckziehen(sitzung: Session, angebot_id: int, grund: str) -> None:
    sitzung.execute(
        text("UPDATE freigabe SET status = 'zurueckgezogen', kommentar = concat_ws(' – ', kommentar, CAST(:g AS text)) "
             "WHERE typ = 'mindestmarge' AND status = 'offen' AND bezug_tabelle = 'angebot' AND bezug_id = :a"),
        {"a": angebot_id, "g": grund},
    )


ERLAUBT_VON_HAND = {
    "storniert": ("entwurf", "freigabe_noetig", "freigegeben", "versendet"),
    "abgelehnt": ("versendet",),
    "angenommen": ("versendet",),
}


def angebot_aendern(sitzung: Session, angemeldet: Angemeldet, a: Angebot, daten: dict[str, Any]) -> None:
    """[A-01] [A-03] [A-08] PATCH /angebote/{id} mit Sperren nach 12.6."""
    versendet_oder_danach = a.status in VERSENDET_ODER_DANACH
    abgeschlossen = a.status in ("angenommen", "abgelehnt", "storniert")
    neuer_status = daten.pop("status", None)
    angenommen_name = daten.pop("angenommen_name", None)

    if "vertriebsweg" in daten:
        code = daten.pop("vertriebsweg")
        if code is None:
            raise ApiFehler(422, "vertriebsweg_fehlt", "Der Vertriebsweg ist Pflicht.", {"feld": "vertriebsweg"})
        vw = wert_id(sitzung, "vertriebsweg", code, "vertriebsweg")
        if vw != a.vertriebsweg_id:
            if versendet_oder_danach or a.exportiert_am is not None:
                raise _gesperrt("vertriebsweg", a)
            if neuer_status is not None:
                raise ApiFehler(409, "status_wechsel_unzulaessig", "Status und Vertriebsweg bitte nicht in derselben Änderung.",
                                {"von": a.status, "nach": neuer_status})
            a.vertriebsweg_id = vw
    for feld in ("einleitung", "schlusstext"):
        if feld in daten and daten[feld] != getattr(a, feld):
            if versendet_oder_danach:
                raise _gesperrt(feld, a)
            platzhalter_pruefen(daten[feld], verwendung="angebot")   # [A-07] (12.12)
            setattr(a, feld, daten[feld])
    if "ansprechpartner_id" in daten and daten["ansprechpartner_id"] != a.ansprechpartner_id:
        if versendet_oder_danach:
            raise _gesperrt("ansprechpartner_id", a)
        ansprechpartner_pruefen(sitzung, a.firma_id, daten["ansprechpartner_id"])
        a.ansprechpartner_id = daten["ansprechpartner_id"]
    if "projekt_id" in daten and daten["projekt_id"] != a.projekt_id:
        if daten["projekt_id"] is not None:
            projekt_sichtbar_holen(sitzung, angemeldet, daten["projekt_id"])
        a.projekt_id = daten["projekt_id"]
    if "gueltig_bis" in daten and daten["gueltig_bis"] != a.gueltig_bis:
        if abgeschlossen:
            raise _gesperrt("gueltig_bis", a)
        if daten["gueltig_bis"] is None:
            raise ApiFehler(422, "validierung", "„Gültig bis“ ist Pflicht.",
                            [{"feld": "gueltig_bis", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
        if daten["gueltig_bis"] < a.datum:
            raise _vor_datum()
        a.gueltig_bis = daten["gueltig_bis"]
    if "lexware_nummer" in daten:
        wert = (daten["lexware_nummer"] or "").strip() or None
        if wert != a.lexware_nummer:
            if wert is not None and sitzung.scalar(select(Angebot.id).where(Angebot.lexware_nummer == wert, Angebot.id != a.id)):
                raise ApiFehler(409, "lexware_nummer_doppelt", "Diese Lexware-Nummer ist schon bei einem anderen Angebot eingetragen.",
                                {"feld": "lexware_nummer"})
            a.lexware_nummer = wert
    if daten.get("zusatzfelder") is not None:  # [R-03] je Schlüssel zusammenführen (nicht mehr ersetzen)
        a.zusatzfelder = zf.pruefen(sitzung, "angebot", daten["zusatzfelder"], a.zusatzfelder, formular=True)

    if neuer_status is not None and neuer_status != a.status:
        if a.status not in ERLAUBT_VON_HAND[neuer_status]:
            raise ApiFehler(409, "status_wechsel_unzulaessig", "Dieser Statuswechsel ist nicht erlaubt.",
                            {"von": a.status, "nach": neuer_status})
        if neuer_status == "angenommen":
            name = (angenommen_name or "").strip()
            if not name:
                raise ApiFehler(422, "validierung", "Bitte den Namen der Person angeben, die angenommen hat.",
                                [{"feld": "angenommen_name", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
            if a.gueltig_bis is not None and a.gueltig_bis < heute(sitzung):
                raise ApiFehler(409, "abgelaufen", "Das Angebot ist nicht mehr gültig.", {"gueltig_bis": a.gueltig_bis.isoformat()})
            a.angenommen_name = name
            a.angenommen_am = datetime.now(UTC)
        if neuer_status == "storniert":
            offene_mindestmarge_zurueckziehen(sitzung, a.id, "Angebot storniert")
        a.status = neuer_status
    elif neuer_status is not None and neuer_status == a.status:
        pass
    elif angenommen_name is not None:
        raise ApiFehler(422, "validierung", "angenommen_name nur zusammen mit status = angenommen.",
                        [{"feld": "angenommen_name", "fehler": "nur_mit_status", "hinweis": "Nur mit status = angenommen."}])
    flush(sitzung)


def angebot_loeschen(sitzung: Session, a: Angebot) -> None:
    """[A-01] (12.6) Löschen nur als Entwurf ohne Export, Dokumente, Mails und Freigaben; sonst stornieren."""
    haengt = (
        sitzung.scalar(select(func.count()).select_from(Dokument).where(Dokument.angebot_id == a.id))
        or sitzung.scalar(select(func.count()).select_from(EmailNachricht).where(EmailNachricht.angebot_id == a.id))
        or sitzung.scalar(select(func.count()).select_from(Freigabe).where(Freigabe.bezug_tabelle == "angebot", Freigabe.bezug_id == a.id))
        or sitzung.scalar(select(func.count()).select_from(Angebot).where(Angebot.vorlage_angebot_id == a.id))
        or sitzung.execute(text("SELECT count(*) FROM lexware_export WHERE angebot_id = :a"), {"a": a.id}).scalar()
    )
    if a.status != "entwurf" or a.exportiert_am is not None or haengt:
        raise ApiFehler(409, "angebot_nicht_loeschbar",
                        "Nur ein Entwurf ohne Export, Dokumente, Mails, Freigaben und Duplikate lässt sich löschen. "
                        "Stornieren Sie das Angebot.", {"status": a.status})
    sitzung.delete(a)
    flush(sitzung)


# ---------------------------------------------------------------- Mindestmarge-Freigabe [A-03] (12.5)


def freigabe_anfordern(sitzung: Session, angemeldet: Angemeldet, a: Angebot, kommentar: str | None) -> Freigabe:
    offen = sitzung.scalars(
        select(Freigabe).where(Freigabe.typ == "mindestmarge", Freigabe.status == "offen",
                               Freigabe.bezug_tabelle == "angebot", Freigabe.bezug_id == a.id)
    ).first()
    if offen is not None:
        raise ApiFehler(409, "freigabe_offen", "Für dieses Angebot ist schon eine Freigabe offen.", {"freigabe_id": offen.id})
    if a.status != "entwurf":
        raise ApiFehler(409, "angebot_status", "Eine Freigabe lässt sich nur für einen Entwurf anfordern.", {"status": a.status})
    k = kalkulation_roh(sitzung, a.id)
    gruende = list(k.get("gruende") or [])
    # 12.10: ohne preise.ek_sehen IMMER anlegen (kein Margen-Orakel)
    if ek_recht(angemeldet) and not gruende:
        raise ApiFehler(409, "keine_freigabe_noetig", "Das Angebot erreicht die Mindestmarge; eine Freigabe ist nicht nötig.", None)
    mmo = k.get("min_marge_pct_optional")
    daten = {
        "stand": pruefsumme(sitzung, a.id),
        "angebot_nummer": a.nummer,
        "vk_netto": zahl(k.get("vk_netto")),
        "ek_netto": zahl(k.get("ek_netto")),
        "marge_pct": zahl(k.get("marge_pct")),
        "min_marge_pct_optional": zahl(None if mmo is None else geld(mmo)),
        "mindestmarge_pct": zahl(k.get("mindestmarge_pct")),
        "gruende": gruende,
        "anzahl_ohne_ek": int(k.get("anzahl_ohne_ek") or 0),
        "begruendung": (kommentar or "").strip() or None,   # Begründung des Antragstellers (kein EK, R-02 erlaubt)
    }
    f = Freigabe(typ="mindestmarge", status="offen", erforderliches_recht=RECHT_MARGE_FREIGEBEN, daten=daten,
                 bezug_tabelle="angebot", bezug_id=a.id, beantragt_von=angemeldet.benutzer.id)
    sitzung.add(f)
    a.status = "freigabe_noetig"
    flush(sitzung)
    return f


def mindestmarge_entscheiden(sitzung: Session, angemeldet: Angemeldet, f: Freigabe, entscheidung: str, kommentar: str | None) -> None:
    """[A-03] (12.5) POST /freigaben/{id}/entscheiden für Typ mindestmarge.

    Passt der Stand nicht mehr zur Prüfsumme, wird die Freigabe zurückgezogen (gespeichert) und es kommt
    409 freigabe_veraltet. Freigeben setzt das Angebot auf freigegeben, Ablehnen zurück auf entwurf."""
    a = sitzung.get(Angebot, f.bezug_id, with_for_update=True)
    if a is None:
        raise ApiFehler(404, "nicht_gefunden", "Das Angebot wurde nicht gefunden.", {"angebot_id": f.bezug_id})
    if (f.daten or {}).get("stand") != pruefsumme(sitzung, a.id):
        f.status = "zurueckgezogen"
        f.kommentar = " – ".join(t for t in (f.kommentar, "Angebot nach Antrag geändert") if t)
        speichern(sitzung)
        raise ApiFehler(409, "freigabe_veraltet",
                        "Das Angebot wurde nach dem Antrag geändert; die Freigabe gilt nicht mehr. Bitte neu anfordern.",
                        {"freigabe_id": f.id, "angebot_id": a.id})
    if a.status != "freigabe_noetig":
        raise ApiFehler(409, "angebot_status", "Das Angebot wartet nicht auf eine Freigabe.", {"status": a.status})
    with sitzung.no_autoflush:
        f.status = "freigegeben" if entscheidung == "freigeben" else "abgelehnt"
        f.entschieden_von = angemeldet.benutzer.id
        f.entschieden_am = datetime.now(UTC)
        f.kommentar = kommentar
        f.ergebnis_tabelle, f.ergebnis_id = ("angebot", a.id) if entscheidung == "freigeben" else (None, None)
        a.status = "freigegeben" if entscheidung == "freigeben" else "entwurf"
    flush(sitzung)


# ---------------------------------------------------------------- R-02 in freigabe.daten (12.8)

EK_DATEN_SCHLUESSEL = {"mindestmarge_pct", "gruende", "anzahl_ohne_ek", "ek_listenpreis"}


def _ek_schluessel(schluessel: str) -> bool:
    return (schluessel.startswith(("ek_", "faktor", "marge_", "min_marge")) or schluessel in EK_DATEN_SCHLUESSEL)


def daten_ohne_ek(daten):
    """Entfernt rekursiv EK, Faktor, Marge und Margengründe (R-02, 12.8)."""
    if isinstance(daten, dict):
        return {k: daten_ohne_ek(v) for k, v in daten.items() if not _ek_schluessel(k)}
    if isinstance(daten, list):
        return [daten_ohne_ek(v) for v in daten]
    return daten


def freigabe_daten_filtern(typ: str, daten: dict | None, darf_ek: bool) -> dict:
    daten = daten or {}
    if darf_ek:
        return daten
    if typ == "mindestmarge":   # Vertrag: ohne preise.ek_sehen nur Angebotsnummer und Begründung des Antrags
        return {"angebot_nummer": daten.get("angebot_nummer"), "begruendung": daten.get("begruendung")}
    return daten_ohne_ek(daten)


# ---------------------------------------------------------------- Ähnliche Positionen [A-04] (12.10)


def aehnliche_positionen(
    sitzung: Session, angemeldet: Angemeldet, suchtext: str | None, artikel_id: int | None, ohne_angebot_id: int | None, limit: int
) -> list[dict[str, Any]]:
    """Gleicher Artikel zuerst, dann Trigramm ≥ 0,3; nur sichtbare Firmen, ohne stornierte Angebote."""
    darf_ek = ek_recht(angemeldet)
    t = (suchtext or "").strip().lower()
    if t:
        aehnlich = func.similarity(func.lower(AngebotPosition.text), t)
    else:
        aehnlich = literal(0.0, type_=Float)
    if artikel_id is not None:
        gleich = func.coalesce(AngebotPosition.artikel_id == artikel_id, False)
    else:
        gleich = literal(False, type_=Boolean)
    bedingungen = []
    if artikel_id is not None:
        bedingungen.append(AngebotPosition.artikel_id == artikel_id)
    if t:
        bedingungen.append(func.similarity(func.lower(AngebotPosition.text), t) >= 0.3)
    q = (
        select(AngebotPosition, Angebot, Firma.name, gleich.label("gleich"), aehnlich.label("sim"))
        .join(Angebot, Angebot.id == AngebotPosition.angebot_id)
        .join(Firma, Firma.id == Angebot.firma_id)
        .where(or_(*bedingungen), Angebot.status != "storniert", firma_sichtbar(angemeldet, Angebot.firma_id))
    )
    if ohne_angebot_id is not None:
        q = q.where(Angebot.id != ohne_angebot_id)
    q = q.order_by(gleich.desc(), aehnlich.desc(), Angebot.datum.desc(), AngebotPosition.id.desc()).limit(limit)
    zeilen = sitzung.execute(q).all()
    gruppen = _gruppen(sitzung, [z[0].produktgruppe_id for z in zeilen])
    ergebnis = []
    for p, a, firmenname, ist_gleich, sim in zeilen:
        rabatt = Decimal(p.rabatt_pct or 0)
        eintrag = {
            "angebot": {"id": a.id, "nummer": a.nummer, "datum": a.datum, "status": a.status},
            "firma": {"id": a.firma_id, "name": firmenname},
            "gleicher_artikel": bool(ist_gleich),
            "artikel_id": p.artikel_id,
            "produktgruppe": gruppen.get(p.produktgruppe_id),
            "aehnlichkeit": float(Decimal(str(sim or 0)).quantize(GELD, rounding=ROUND_HALF_UP)),
            "text": p.text,
            "menge": zahl(p.menge),
            "einheit": p.einheit,
            "vk_einzel": zahl(p.vk_einzel),
            "rabatt_pct": zahl(rabatt),
            "vk_einzel_netto": zahl((Decimal(p.vk_einzel) * (1 - rabatt / 100)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        }
        if darf_ek:
            eintrag.update({"ek_einzel": zahl(p.ek_einzel), "faktor": zahl(p.faktor), "marge_pct": zahl(marge_pct(p.vk_gesamt, p.ek_gesamt))})
        ergebnis.append(eintrag)
    return ergebnis


# ---------------------------------------------------------------- Duplizieren [A-05] (12.7)


def duplizieren(sitzung: Session, angemeldet: Angemeldet, vorlage: Angebot, e) -> Angebot:
    darf_ek = ek_recht(angemeldet)
    if e.preise == "neu_berechnen" and not darf_ek:
        raise ApiFehler(403, "ek_recht_noetig", "Preise neu berechnen darf nur, wer Einkaufspreise sehen darf.",
                        {"recht": RECHT_PREISE_EK_SEHEN})
    gesendet = e.model_fields_set
    firma_id = e.firma_id if e.firma_id is not None else vorlage.firma_id
    andere_firma = firma_id != vorlage.firma_id
    if andere_firma:
        firma_holen(sitzung, angemeldet, firma_id)   # 404, wenn nicht sichtbar (R-02)
    if "ansprechpartner_id" in gesendet:
        ansprechpartner_id = e.ansprechpartner_id
    else:
        ansprechpartner_id = None if andere_firma else vorlage.ansprechpartner_id
    ansprechpartner_pruefen(sitzung, firma_id, ansprechpartner_id)
    if "projekt_id" in gesendet:
        projekt_id = e.projekt_id
        if projekt_id is not None:
            projekt_sichtbar_holen(sitzung, angemeldet, projekt_id)
    else:
        projekt_id = None if andere_firma else vorlage.projekt_id
    vw = wert_id(sitzung, "vertriebsweg", e.vertriebsweg, "vertriebsweg") if e.vertriebsweg is not None else vorlage.vertriebsweg_id

    positionen = list(sitzung.scalars(
        select(AngebotPosition).where(AngebotPosition.angebot_id == vorlage.id).order_by(AngebotPosition.pos_nr)))
    bekannte = {p.id for p in positionen}
    unbekannt = [pid for pid in e.mengen if pid not in bekannte]
    if unbekannt:
        raise ApiFehler(422, "validierung", "Diese Positionen gehören nicht zum Angebot.",
                        [{"feld": "mengen." + str(pid), "fehler": "position_unbekannt", "hinweis": "Position unbekannt."} for pid in unbekannt])

    werte_liste = []
    for p in positionen:
        if p.id in e.mengen:
            menge = Decimal(e.mengen[p.id])
            if menge == 0:
                continue
        else:
            menge = Decimal(p.menge) * Decimal(e.mengenfaktor)
        werte_liste.append({
            "artikel_id": p.artikel_id, "produktgruppe_id": p.produktgruppe_id, "text": p.text,
            "menge": menge_runden(menge, p.einheit), "einheit": p.einheit, "ek_einzel": p.ek_einzel, "faktor": p.faktor,
            "faktor_quelle": p.faktor_quelle, "vk_einzel": p.vk_einzel, "rabatt_pct": p.rabatt_pct, "ist_optional": p.ist_optional,
        })
    if not werte_liste:
        raise ApiFehler(422, "keine_positionen", "Es bleibt keine Position übrig.", None)

    datum = heute(sitzung)
    neu = Angebot(
        firma_id=firma_id, ansprechpartner_id=ansprechpartner_id, projekt_id=projekt_id, vertriebsweg_id=vw,
        vorlage_angebot_id=vorlage.id, datum=datum, gueltig_bis=gueltig_bis_standard(sitzung, datum),
        einleitung=vorlage.einleitung, schlusstext=vorlage.schlusstext, ersteller_id=angemeldet.benutzer.id,
        zusatzfelder=zf.nur_aktive(sitzung, "angebot", vorlage.zusatzfelder),  # [R-03] nur aktive Felder
    )
    sitzung.add(neu)
    flush(sitzung)
    if e.preise == "neu_berechnen":
        for werte in werte_liste:
            _neu_berechnen(sitzung, neu, werte)
    for nr, werte in enumerate(werte_liste, start=1):
        sitzung.add(AngebotPosition(angebot_id=neu.id, pos_nr=nr, **werte))
    flush(sitzung)
    return neu


def _neu_berechnen(sitzung: Session, a: Angebot, werte: dict[str, Any]) -> None:
    """[A-05] preise = neu_berechnen: EK aus dem aktuellen Artikel, Faktor nach 12.3. Manuelle Faktoren
    bleiben (mit neuem EK), „VK direkt“ bleibt. Ohne Faktor oder EK bleibt der bisherige VK als VK direkt."""
    if werte["artikel_id"] is not None:
        artikel = sitzung.get(Artikel, werte["artikel_id"])
        if artikel is not None and artikel.ek_listenpreis is not None:
            werte["ek_einzel"] = Decimal(artikel.ek_listenpreis)
    ek = werte["ek_einzel"]
    if werte["faktor_quelle"] == "manuell":
        if ek is not None:
            werte["vk_einzel"] = vk_aus_faktor(ek, werte["faktor"])
        return
    if werte["faktor_quelle"] in ("standard", "projekt"):
        faktor, quelle = faktor_ermitteln(sitzung, a, werte["produktgruppe_id"])
        if faktor is not None and ek is not None:
            werte.update({"faktor": faktor, "faktor_quelle": quelle, "vk_einzel": vk_aus_faktor(ek, faktor)})
        else:
            werte.update({"faktor": None, "faktor_quelle": None})   # VK direkt mit bisherigem VK
