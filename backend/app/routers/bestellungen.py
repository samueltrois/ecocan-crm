"""Bestellungen, Vorjahresvergleich, Lieferanten-Auswahl, Bestellvorschlag aus dem Angebot
[B-01] [B-02] [B-03] [A-01] [P-18] [R-01] [R-02] [T-06] [T-08] (Vertrag „# Block B“, Architektur §13).

* Lesen: sichtbar, wenn Kunde, Projekt der Bestellung, wirksames Projekt einer Lieferung sichtbar ist oder man
  selbst Verkäufer ist (sonst 404). Schreiben: bestellung.bearbeiten. MCP-Token: schreibend 403 (app.auth).
* Kein DELETE /bestellungen/{id} (405): Fehleingaben werden storniert (13.4).
* Ohne preise.ek_sehen fehlen EK und Marge in allen Antworten; Sortierung nach EK/Marge und EK-Eingaben 403.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import bestellung_dienst as bd
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app import zusatzfelder as zf
from app.fehler import ApiFehler
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Angebot, AngebotPosition, Artikel, Bestellung, Firma, FirmaTyp, Auswahlwert, Lieferung, Projekt
from app.rechte import RECHT_ANGEBOT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_bestellungen import (
    DATUM_MAX,
    DATUM_MIN,
    GJ_MAX,
    GJ_MIN,
    BestellungAenderung,
    BestellungAusgabe,
    BestellungKurz,
    BestellungNeu,
    Bestellvorschlag,
    Lieferant,
    LieferungAusgabe,
    LieferungNeu,
    Stornieren,
    Vergleich,
)
from app.schemas_firmen import Seite

router = APIRouter(tags=["Bestellungen"])
RECHT_BESTELLUNG_BEARBEITEN = "bestellung.bearbeiten"
bearbeiten = recht_erforderlich(RECHT_BESTELLUNG_BEARBEITEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_404 = {404: {"model": Fehler, "description": "nicht vorhanden oder nach R-02 nicht sichtbar"}}
FEHLER_SCHREIBEN = {
    **FEHLER, **FEHLER_404,
    403: {"model": Fehler, "description": "bestellung.bearbeiten fehlt, ek_recht_noetig, mcp_nur_ueber_entwurf"},
    409: {"model": Fehler, "description": "bestellung_storniert, bestellung_hat_lieferungen, keine_lieferung, status_wechsel_unzulaessig, "
                                          "angebot_status, bestellung_vorhanden, lieferschein_doppelt"},
    422: {"model": Fehler, "description": "firma_unbekannt, kein_lieferant, projekt_unbekannt, projekt_verloren, kunde_nicht_beteiligt, "
                                          "verkaeufer_fehlt, benutzer_unbekannt, angebot_passt_nicht, geschaeftsjahr_wechsel, anteil_zu_hoch, "
                                          "lieferdatum_vor_bestellung, garantie_monate_fehlt, validierung"},
}
SORTIERUNGEN = Literal["-bestelldatum", "bestelldatum", "nummer", "-nummer", "-vk_netto", "vk_netto", "-marge_eur", "-marge_pct", "-ek_netto", "ek_netto"]
EK_SORTIERUNGEN = {"ek_netto", "marge_eur", "marge_pct"}


def _ek_eingabe_pruefen(angemeldet: Angemeldet, gesendet: bool, feld: str = "ek_netto") -> None:
    if gesendet and not bd.ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Einkaufspreise darf nur eingeben, wer sie sehen darf.", {"feld": feld})


def bestell_filter(
    gj: int | None = Query(default=None, ge=GJ_MIN, le=GJ_MAX,
                           description="Startjahr des Geschäftsjahres (2026 = 1.7.2026–30.6.2027), 2000 bis 2098"),
    kunde_id: int | None = None,
    lieferant_id: int | None = None,
    firma_id: int | None = Query(default=None, description="als Kunde oder Lieferant"),
    projekt_id: int | None = Query(default=None, description="Projekt der Bestellung oder wirksames Projekt einer Lieferung"),
    ohne_projekt: bool | None = None,
    verkaeufer_id: int | None = None,
    konzern_id: int | None = Query(default=None, description="Konzern des Kunden"),
    lieferstatus: list[Literal["offen", "teilgeliefert", "geliefert", "storniert"]] | None = Query(default=None, description="wiederholbar"),
    suche: str | None = Query(default=None, description="Teil von Nummer, Konditionen, Name von Kunde oder Lieferant"),
    datum_von: date | None = None,
    datum_bis: date | None = None,
) -> bd.BestellFilter:
    return bd.BestellFilter(
        gj=gj, kunde_id=kunde_id, lieferant_id=lieferant_id, firma_id=firma_id, projekt_id=projekt_id, ohne_projekt=ohne_projekt,
        verkaeufer_id=verkaeufer_id, konzern_id=konzern_id, lieferstatus=list(lieferstatus or []), suche=suche,
        datum_von=datum_von, datum_bis=datum_bis,
    )


# ---------------------------------------------------------------- Lesen


@router.get("/bestellungen", response_model=Seite[BestellungKurz], response_model_exclude_unset=True, summary="Bestellliste",
            responses={**FEHLER, 403: {"model": Fehler, "description": "ek_recht_noetig (Sortierung nach EK/Marge)"}})
def get_bestellungen(
    f: bd.BestellFilter = Depends(bestell_filter),
    sortierung: SORTIERUNGEN = "-bestelldatum",
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[B-01] [B-02] [B-03] [R-02] Filter wie im Vertrag; Standard neueste Bestellung zuerst."""
    spalte_name = sortierung.lstrip("-")
    if spalte_name in EK_SORTIERUNGEN and not bd.ek_recht(angemeldet):
        raise ApiFehler(403, "ek_recht_noetig", "Nach Einkaufspreis oder Marge sortieren darf nur, wer Einkaufspreise sehen darf.",
                        {"feld": "sortierung"})
    q = select(Bestellung, bd.kz).join(bd.kz, bd.kz.c.bestellung_id == Bestellung.id).where(*bd.filter_bedingungen(angemeldet, f))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.with_only_columns(Bestellung.id).subquery()))
    spalte = {"bestelldatum": Bestellung.bestelldatum, "nummer": Bestellung.nummer, "vk_netto": Bestellung.vk_netto,
              "ek_netto": Bestellung.ek_netto, "marge_eur": bd.kz.c.marge_eur, "marge_pct": bd.kz.c.marge_pct}[spalte_name]
    ordnung = spalte.desc().nulls_last() if sortierung.startswith("-") else spalte.asc().nulls_last()
    zeilen = sitzung.execute(q.order_by(ordnung, Bestellung.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    paare = [(z[0], z) for z in zeilen]
    return {"eintraege": bd.bestellungen_kurz_ausgeben(sitzung, angemeldet, paare, f.firma_id, f.projekt_id), "gesamt": gesamt, "seite": seite,
            "pro_seite": pro_seite}


@router.get("/bestellungen/vergleich", response_model=Vergleich, response_model_exclude_unset=True, summary="Vorjahresvergleich",
            responses={**FEHLER, 422: {"model": Fehler}})
def get_vergleich(
    f: bd.BestellFilter = Depends(bestell_filter),
    vergleich: Literal["zeitraum", "ganzes_jahr"] | None = Query(default=None, description="Standard: zeitraum im laufenden GJ, sonst ganzes_jahr"),
    stichtag: date | None = Query(default=None, ge=DATUM_MIN, le=DATUM_MAX, description="Stichtag (Standard heute), 2000-01-01 bis 2099-12-31"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[B-03] [R-02] Kennzahlen aktuell gegen Vorjahr (Startwert Frage 34); stornierte zählen nie. EK und Marge nur
    mit preise.ek_sehen."""
    return bd.vergleich_berechnen(sitzung, angemeldet, f, f.gj, vergleich, stichtag_oder_heute(sitzung, stichtag))


@router.get("/bestellungen/{bestellung_id}", response_model=BestellungAusgabe, response_model_exclude_unset=True,
            summary="Eine Bestellung", responses={**FEHLER, **FEHLER_404})
def get_bestellung(bestellung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[B-01] [B-02] [P-18] mit Lieferungen (Garantieende), Wert je Projekt, Rechnungen und Anzahl Dokumente."""
    return bd.bestellung_ausgeben(sitzung, angemeldet, bd.bestellung_holen(sitzung, angemeldet, bestellung_id))


@router.get("/bestellungen/{bestellung_id}/lieferungen", response_model=list[LieferungAusgabe], response_model_exclude_unset=True,
            summary="Lieferungen einer Bestellung", responses={**FEHLER, **FEHLER_404})
def get_lieferungen_der_bestellung(bestellung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
                                   sitzung: Session = Depends(db_sitzung)):
    b = bd.bestellung_holen(sitzung, angemeldet, bestellung_id)
    liste = list(sitzung.scalars(select(Lieferung).where(Lieferung.bestellung_id == b.id).order_by(Lieferung.lieferdatum, Lieferung.id)))
    return bd.lieferungen_ausgeben(sitzung, angemeldet, liste)


# ---------------------------------------------------------------- Anlegen [B-01] [A-01] (13.6, 13.11)


def _aus_angebot(sitzung: Session, angemeldet: Angemeldet, e: BestellungNeu, gesendet: set[str]) -> tuple[Angebot, dict]:
    """Vorschläge aus einem angenommenen Angebot: Kunde, Projekt, VK und EK der Gruppe + gewählte Optionen."""
    from app.angebot_dienst import angebot_holen

    aa = e.aus_angebot
    if e.angebot_id is not None and e.angebot_id != aa.angebot_id:
        raise ApiFehler(422, "validierung", "angebot_id und aus_angebot.angebot_id müssen gleich sein.",
                        [{"feld": "angebot_id", "fehler": "ungleich", "hinweis": "Gleiches Angebot angeben."}])
    a = angebot_holen(sitzung, angemeldet, aa.angebot_id)
    if a.status != "angenommen":
        raise ApiFehler(409, "angebot_status", "Eine Bestellung lässt sich nur aus einem angenommenen Angebot anlegen.",
                        {"angebot_id": a.id, "status": a.status})
    positionen = gruppen_positionen(sitzung, a.id).get(aa.gruppe_lieferant_id, [])
    pflicht = [p for p, _ in positionen if not p.ist_optional]
    optional = {p.id: p for p, _ in positionen if p.ist_optional}
    for oid in aa.optionen:
        if oid not in optional:
            raise ApiFehler(422, "validierung", "Diese Option gehört nicht zur gewählten Gruppe des Angebots.",
                            [{"feld": "aus_angebot.optionen", "fehler": "fremde_position", "hinweis": f"Position {oid} ist keine Option dieser Gruppe."}])
    gewaehlt = pflicht + [optional[o] for o in dict.fromkeys(aa.optionen)]
    vorschlag: dict = {"angebot_id": a.id}
    if "kunde_firma_id" not in gesendet or e.kunde_firma_id is None:
        vorschlag["kunde_firma_id"] = a.firma_id
    if "projekt_id" not in gesendet:
        vorschlag["projekt_id"] = a.projekt_id
    if "vk_netto" not in gesendet or e.vk_netto is None:
        vorschlag["vk_netto"] = sum((p.vk_gesamt for p in gewaehlt), Decimal(0))
    if "ek_netto" not in gesendet:
        # auch ohne preise.ek_sehen serverseitig (unsichtbar gespeichert, 13.10); nur wenn alle Positionen einen EK haben
        vorschlag["ek_netto"] = sum((p.ek_gesamt for p in gewaehlt), Decimal(0)) if gewaehlt and all(p.ek_gesamt is not None for p in gewaehlt) else None
    if aa.gruppe_lieferant_id is not None and e.lieferant_firma_id is not None and e.lieferant_firma_id != aa.gruppe_lieferant_id:
        raise ApiFehler(422, "validierung", "Der Lieferant passt nicht zur gewählten Gruppe des Angebots.",
                        [{"feld": "lieferant_firma_id", "fehler": "andere_gruppe", "hinweis": "Lieferant der Gruppe angeben."}])
    return a, vorschlag


def gruppen_positionen(sitzung: Session, angebot_id: int) -> dict[int | None, list[tuple[AngebotPosition, Artikel | None]]]:
    """Positionen eines Angebots je Lieferant des Artikels (None = ohne Artikel bzw. ohne Lieferant), 13.11."""
    zeilen = sitzung.execute(
        select(AngebotPosition, Artikel).outerjoin(Artikel, Artikel.id == AngebotPosition.artikel_id)
        .where(AngebotPosition.angebot_id == angebot_id).order_by(AngebotPosition.pos_nr)
    ).all()
    gruppen: dict[int | None, list] = {}
    for p, art in zeilen:
        gruppen.setdefault(art.lieferant_firma_id if art is not None else None, []).append((p, art))
    return gruppen


@router.post("/bestellungen", response_model=BestellungAusgabe, response_model_exclude_unset=True, status_code=status.HTTP_201_CREATED,
             summary="Bestellung anlegen", responses=FEHLER_SCHREIBEN)
def post_bestellung(eingabe: BestellungNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[B-01] [B-02] Nummer B-JJJJ-NNN vergibt das System (Geschäftsjahr aus bestelldatum). Mit `aus_angebot` werden
    Kunde, Projekt, Verkäufer, VK und EK aus dem angenommenen Angebot vorgeschlagen (13.11)."""
    gesendet = set(eingabe.model_fields_set)
    _ek_eingabe_pruefen(angemeldet, eingabe.ek_netto is not None)
    zusatz = zf.pruefen(sitzung, "bestellung", eingabe.zusatzfelder, None, formular=True)  # [R-03]
    werte = eingabe.model_dump(exclude={"aus_angebot", "trotzdem", "kunde_beteiligen"})
    angebot = None
    if eingabe.aus_angebot is not None:
        angebot, vorschlag = _aus_angebot(sitzung, angemeldet, eingabe, gesendet)
        werte.update(vorschlag)
    elif eingabe.trotzdem:
        raise ApiFehler(422, "validierung", "„trotzdem“ gilt nur zusammen mit aus_angebot.", [{"feld": "trotzdem", "fehler": "ohne_aus_angebot"}])
    kunde = bd.kunde_pruefen(sitzung, angemeldet, werte["kunde_firma_id"])
    bd.lieferant_pruefen(sitzung, werte["lieferant_firma_id"], kunde.id)
    if werte["vk_netto"] is None:
        raise ApiFehler(422, "validierung", "Bitte den Verkaufswert (VK netto) angeben.",
                        [{"feld": "vk_netto", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    projekt = None
    if werte["projekt_id"] is not None:
        projekt = bd.projekt_fuer_bestellung(sitzung, angemeldet, werte["projekt_id"])
    if angebot is None and werte["angebot_id"] is not None:
        angebot = bd.angebot_verknuepfung_pruefen(sitzung, angemeldet, werte["angebot_id"], kunde.id)
    elif angebot is not None and kunde.id != angebot.firma_id:
        bd.angebot_verknuepfung_pruefen(sitzung, angemeldet, angebot.id, kunde.id)
    if werte["verkaeufer_id"] is not None:
        bd.benutzer_pruefen(sitzung, werte["verkaeufer_id"])
    else:
        werte["verkaeufer_id"] = bd.verkaeufer_vorschlag(sitzung, angemeldet, projekt, angebot)
        if werte["verkaeufer_id"] is None:
            raise ApiFehler(422, "verkaeufer_fehlt", "Bitte den Verkäufer angeben.", {"feld": "verkaeufer_id"})
    if eingabe.aus_angebot is not None and not eingabe.trotzdem:
        vorhanden = sitzung.execute(
            select(Bestellung.id, Bestellung.nummer).where(
                Bestellung.angebot_id == angebot.id, Bestellung.lieferant_firma_id == werte["lieferant_firma_id"], Bestellung.status != "storniert"
            ).order_by(Bestellung.id)
        ).first()
        if vorhanden is not None:
            raise ApiFehler(409, "bestellung_vorhanden", "Zu diesem Angebot gibt es schon eine Bestellung bei diesem Lieferanten.",
                            {"bestellung_id": vorhanden.id, "nummer": vorhanden.nummer})
    hinweise = []
    if projekt is not None:
        kb = eingabe.kunde_beteiligen.model_dump() if eingabe.kunde_beteiligen else None
        bd.beteiligung_sichern(sitzung, angemeldet, projekt, kunde.id, kb)
    elif eingabe.kunde_beteiligen is not None:
        raise ApiFehler(422, "validierung", "kunde_beteiligen gilt nur zusammen mit einem Projekt.", [{"feld": "kunde_beteiligen", "fehler": "ohne_projekt"}])
    if bd.typ_kunde_ergaenzen(sitzung, kunde.id):
        hinweise.append("typ_kunde_ergaenzt")
    hinweise += bd.projekt_hinweis(sitzung, werte["projekt_id"])
    b = Bestellung(
        kunde_firma_id=kunde.id, lieferant_firma_id=werte["lieferant_firma_id"], projekt_id=werte["projekt_id"],
        angebot_id=angebot.id if angebot is not None else None, verkaeufer_id=werte["verkaeufer_id"],
        bestelldatum=werte["bestelldatum"] or bd.heute(sitzung), liefertermin=werte["liefertermin"],
        konditionen=(werte["konditionen"] or "").strip() or None, vk_netto=werte["vk_netto"], ek_netto=werte["ek_netto"],
        notiz=werte["notiz"], zusatzfelder=zusatz, erstellt_von=angemeldet.benutzer.id,
    )
    sitzung.add(b)
    bd.flush(sitzung)
    bd.speichern(sitzung)
    sitzung.refresh(b)
    return bd.bestellung_ausgeben(sitzung, angemeldet, b, hinweise)


# ---------------------------------------------------------------- Ändern, Stornieren [B-01] [B-02] [B-03]

NICHT_NULL = ("kunde_firma_id", "lieferant_firma_id", "bestelldatum", "vk_netto", "status")
NACH_STORNO_ERLAUBT = {"notiz", "zusatzfelder"}


@router.patch("/bestellungen/{bestellung_id}", response_model=BestellungAusgabe, response_model_exclude_unset=True,
              summary="Bestellung ändern", responses=FEHLER_SCHREIBEN)
def patch_bestellung(bestellung_id: int, eingabe: BestellungAenderung, angemeldet: Angemeldet = Depends(bearbeiten),
                     sitzung: Session = Depends(db_sitzung)):
    """[B-01] [B-02] [B-03] Nur gesendete Felder. Kunde/Lieferant nur ohne Lieferungen, Bestelldatum nur innerhalb des
    Geschäftsjahres, `status` offen|geliefert (storniert nur über /stornieren). Nach Storno nur notiz und zusatzfelder."""
    b = bd.bestellung_holen(sitzung, angemeldet, bestellung_id, sperren=True)
    daten = eingabe.model_dump(exclude_unset=True)
    _ek_eingabe_pruefen(angemeldet, "ek_netto" in daten)
    kunde_beteiligen = daten.pop("kunde_beteiligen", None)
    for feld in NICHT_NULL:
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", [{"feld": feld, "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    if "verkaeufer_id" in daten and daten["verkaeufer_id"] is None:
        raise ApiFehler(422, "verkaeufer_fehlt", "Bitte den Verkäufer angeben.", {"feld": "verkaeufer_id"})
    if "konditionen" in daten:
        daten["konditionen"] = (daten["konditionen"] or "").strip() or None
    zusatz = daten.pop("zusatzfelder", None)
    if zusatz is not None:  # [R-03] je Schlüssel zusammenführen (nicht mehr ersetzen); auch nach Storno erlaubt
        daten["zusatzfelder"] = zf.pruefen(sitzung, "bestellung", zusatz, b.zusatzfelder, formular=True)
    geaendert = {k for k, v in daten.items() if getattr(b, k) != v}
    if b.status == "storniert":
        verboten = sorted(geaendert - NACH_STORNO_ERLAUBT) or (["kunde_beteiligen"] if kunde_beteiligen else [])
        if verboten:
            raise bd.fehler("bestellung_storniert", {"feld": verboten[0]})
    hat_lieferung = sitzung.scalar(select(func.count()).select_from(Lieferung).where(Lieferung.bestellung_id == b.id)) > 0
    if hat_lieferung and geaendert & {"kunde_firma_id", "lieferant_firma_id"}:
        raise bd.fehler("bestellung_hat_lieferungen", {"feld": sorted(geaendert & {"kunde_firma_id", "lieferant_firma_id"})[0]},
                        "Kunde und Lieferant sind nach der ersten Lieferung fest.")
    stand = {k: daten.get(k, getattr(b, k)) for k in ("kunde_firma_id", "lieferant_firma_id", "projekt_id", "bestelldatum", "vk_netto", "ek_netto")}
    hinweise: list[str] = []
    if "kunde_firma_id" in geaendert:
        bd.kunde_pruefen(sitzung, angemeldet, stand["kunde_firma_id"])
    if geaendert & {"kunde_firma_id", "lieferant_firma_id"}:
        bd.lieferant_pruefen(sitzung, stand["lieferant_firma_id"], stand["kunde_firma_id"])
    if "bestelldatum" in geaendert:
        if bd.geschaeftsjahr_von(stand["bestelldatum"]) != bd.geschaeftsjahr_von(b.bestelldatum):
            raise bd.fehler("geschaeftsjahr_wechsel", {"feld": "bestelldatum", "geschaeftsjahr": b.geschaeftsjahr})
        frueheste = sitzung.scalar(select(func.min(Lieferung.lieferdatum)).where(Lieferung.bestellung_id == b.id))
        if frueheste is not None and frueheste < stand["bestelldatum"]:
            raise ApiFehler(422, "lieferdatum_vor_bestellung", "Es gibt schon eine Lieferung vor diesem Bestelldatum.",
                            {"feld": "bestelldatum", "lieferdatum": frueheste.isoformat()})
    if stand["projekt_id"] is not None and (geaendert & {"projekt_id", "kunde_firma_id"} or kunde_beteiligen):
        p = bd.projekt_fuer_bestellung(sitzung, angemeldet, stand["projekt_id"])
        bd.beteiligung_sichern(sitzung, angemeldet, p, stand["kunde_firma_id"], kunde_beteiligen)
        hinweise += bd.projekt_hinweis(sitzung, p.id)
    elif kunde_beteiligen is not None:
        raise ApiFehler(422, "validierung", "kunde_beteiligen gilt nur zusammen mit einem Projekt.", [{"feld": "kunde_beteiligen", "fehler": "ohne_projekt"}])
    if "verkaeufer_id" in geaendert:
        bd.benutzer_pruefen(sitzung, daten["verkaeufer_id"])
    if "angebot_id" in geaendert and daten["angebot_id"] is not None:
        bd.angebot_verknuepfung_pruefen(sitzung, angemeldet, daten["angebot_id"], stand["kunde_firma_id"])
    if geaendert & {"vk_netto", "ek_netto"}:
        bd.anteile_pruefen(sitzung, angemeldet, b, stand["vk_netto"], stand["ek_netto"])
    if "status" in geaendert:
        if daten["status"] == "geliefert" and not hat_lieferung:
            raise bd.fehler("keine_lieferung", {"feld": "status"})
    if "kunde_firma_id" in geaendert and bd.typ_kunde_ergaenzen(sitzung, stand["kunde_firma_id"]):
        hinweise.append("typ_kunde_ergaenzt")
    for feld in geaendert:
        setattr(b, feld, daten[feld])
    bd.flush(sitzung)
    bd.speichern(sitzung)
    sitzung.refresh(b)
    return bd.bestellung_ausgeben(sitzung, angemeldet, b, hinweise)


@router.post("/bestellungen/{bestellung_id}/stornieren", response_model=BestellungAusgabe, response_model_exclude_unset=True,
             summary="Bestellung stornieren", responses=FEHLER_SCHREIBEN)
def post_stornieren(bestellung_id: int, eingabe: Stornieren, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[B-01] [T-06] Stornieren statt Löschen: nur aus „offen“, nur ohne Lieferungen, mit Grund. Die Nummer bleibt
    sichtbar; stornierte Bestellungen zählen nicht in Summen und Vergleich."""
    b = bd.bestellung_holen(sitzung, angemeldet, bestellung_id, sperren=True)
    grund = (eingabe.grund or "").strip()
    if not grund:
        raise ApiFehler(422, "validierung", "Bitte einen Grund für das Stornieren angeben.",
                        [{"feld": "grund", "fehler": "missing", "hinweis": "Pflichtfeld fehlt."}])
    if b.status == "storniert":
        raise bd.fehler("bestellung_storniert", {"feld": "status"}, "Die Bestellung ist schon storniert.")
    if b.status != "offen":
        raise bd.fehler("status_wechsel_unzulaessig", {"status": b.status}, "Eine gelieferte Bestellung kann nicht storniert werden.")
    if sitzung.scalar(select(func.count()).select_from(Lieferung).where(Lieferung.bestellung_id == b.id)):
        raise bd.fehler("bestellung_hat_lieferungen", None, "Stornieren geht nur ohne Lieferungen. Löschen Sie Fehleingaben zuerst.")
    b.status = "storniert"
    b.storno_grund = grund
    bd.speichern(sitzung)
    sitzung.refresh(b)
    return bd.bestellung_ausgeben(sitzung, angemeldet, b, [])


# ---------------------------------------------------------------- Lieferung anlegen [B-02] [P-18] (13.8, 13.9)


@router.post("/bestellungen/{bestellung_id}/lieferungen", response_model=LieferungAusgabe, response_model_exclude_unset=True,
             status_code=status.HTTP_201_CREATED, summary="Lieferung erfassen", responses=FEHLER_SCHREIBEN)
def post_lieferung(bestellung_id: int, eingabe: LieferungNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[B-02] [P-18] (Teil-)Lieferung mit Projektzuordnung (null = Projekt der Bestellung), Anteil am Bestellwert und
    Garantie in Monaten (Vorschlag aus garantie_monate_standard). `letzte_lieferung` setzt die Bestellung auf geliefert."""
    b = bd.bestellung_holen(sitzung, angemeldet, bestellung_id, sperren=True)
    _ek_eingabe_pruefen(angemeldet, eingabe.ek_netto is not None)
    if b.status == "storniert":
        raise bd.fehler("bestellung_storniert", {"feld": "bestellung_id"}, "Zu einer stornierten Bestellung gibt es keine Lieferung.")
    if eingabe.lieferdatum < b.bestelldatum:
        raise ApiFehler(422, "lieferdatum_vor_bestellung", "Das Lieferdatum liegt vor dem Bestelldatum.",
                        {"feld": "lieferdatum", "bestelldatum": b.bestelldatum.isoformat()})
    lieferschein = (eingabe.lieferschein_nr or "").strip() or None
    _lieferschein_pruefen(sitzung, b.id, lieferschein)
    projekt_id = bd.lieferung_projekt_pruefen(sitzung, angemeldet, b, eingabe.projekt_id)
    monate = eingabe.garantie_monate if eingabe.garantie_monate is not None else bd.garantie_standard(sitzung)
    bd.anteile_pruefen(sitzung, angemeldet, b, b.vk_netto, b.ek_netto, {"vk_netto": eingabe.vk_netto, "ek_netto": eingabe.ek_netto})
    l = Lieferung(
        bestellung_id=b.id, projekt_id=projekt_id, lieferdatum=eingabe.lieferdatum, lieferschein_nr=lieferschein,
        umfang=(eingabe.umfang or "").strip() or None, vk_netto=eingabe.vk_netto, ek_netto=eingabe.ek_netto, garantie_monate=monate,
    )
    sitzung.add(l)
    bd.flush(sitzung)
    if eingabe.letzte_lieferung and b.status == "offen":
        b.status = "geliefert"
        bd.flush(sitzung)
    bd.speichern(sitzung)
    sitzung.refresh(l)
    return bd.lieferungen_ausgeben(sitzung, angemeldet, [l])[0]


def _lieferschein_pruefen(sitzung: Session, bestellung_id: int, lieferschein: str | None, ausser: int | None = None) -> None:
    if lieferschein is None:
        return
    q = select(Lieferung.id).where(Lieferung.bestellung_id == bestellung_id, Lieferung.lieferschein_nr == lieferschein)
    if ausser is not None:
        q = q.where(Lieferung.id != ausser)
    vorhanden = sitzung.scalar(q)
    if vorhanden is not None:
        raise ApiFehler(409, "lieferschein_doppelt", "Diese Lieferscheinnummer ist bei dieser Bestellung schon erfasst.",
                        {"feld": "lieferschein_nr", "lieferung_id": vorhanden})


# ---------------------------------------------------------------- Bestellvorschlag [A-01] [B-01] (13.11)


@router.get("/angebote/{angebot_id}/bestellvorschlag", response_model=Bestellvorschlag, response_model_exclude_unset=True,
            summary="Bestellvorschlag je Lieferant aus einem angenommenen Angebot",
            responses={**FEHLER, **FEHLER_404, 403: {"model": Fehler}, 409: {"model": Fehler, "description": "angebot_status"}})
def get_bestellvorschlag(angebot_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[A-01] [B-01] Positionen gruppiert nach Lieferant des Artikels: Summe der Pflichtpositionen, optionale Positionen
    einzeln, dazu die schon vorhandenen Bestellungen. EK-Werte nur mit preise.ek_sehen."""
    from app.angebot_dienst import angebot_holen

    a = angebot_holen(sitzung, angemeldet, angebot_id)
    if a.status != "angenommen":
        raise ApiFehler(409, "angebot_status", "Ein Bestellvorschlag gibt es nur für ein angenommenes Angebot.", {"angebot_id": a.id, "status": a.status})
    darf_ek = bd.ek_recht(angemeldet)
    gruppen = gruppen_positionen(sitzung, a.id)
    lieferanten = bd._firmen(sitzung, [k for k in gruppen if k is not None])
    ist_lief = set(sitzung.scalars(
        select(FirmaTyp.firma_id).join(Auswahlwert, Auswahlwert.id == FirmaTyp.typ_id)
        .where(FirmaTyp.firma_id.in_(list(lieferanten) or [0]), Auswahlwert.code == "lieferant")
    ))
    aus_gruppen = []
    for lid in sorted(gruppen, key=lambda k: (k is None, lieferanten[k].name if k is not None else "")):
        pflicht = [p for p, _ in gruppen[lid] if not p.ist_optional]
        g = {
            "lieferant": {"id": lid, "name": lieferanten[lid].name, "ist_lieferant": lid in ist_lief} if lid is not None else None,
            "vk_netto": sum((p.vk_gesamt for p in pflicht), Decimal(0)), "anzahl_positionen": len(pflicht),
            "optionen": [],
        }
        if darf_ek:
            ohne = sum(1 for p in pflicht if p.ek_gesamt is None)
            g["ek_netto"] = sum((p.ek_gesamt for p in pflicht), Decimal(0)) if pflicht and ohne == 0 else None
            g["anzahl_ohne_ek"] = ohne
        for p, _ in gruppen[lid]:
            if p.ist_optional:
                o = {"position_id": p.id, "pos_nr": p.pos_nr, "text": p.text, "vk_gesamt": p.vk_gesamt}
                if darf_ek:
                    o["ek_gesamt"] = p.ek_gesamt
                g["optionen"].append(o)
        aus_gruppen.append(g)
    firma = sitzung.get(Firma, a.firma_id)
    projekt = sitzung.get(Projekt, a.projekt_id) if a.projekt_id else None
    return {
        "angebot": {"id": a.id, "nummer": a.nummer, "firma": {"id": firma.id, "name": firma.name},
                    "projekt": {"id": projekt.id, "nummer": projekt.nummer, "name": projekt.name} if projekt else None,
                    "annahme_bemerkung": a.annahme_bemerkung},
        "vorschlag": {"kunde_firma_id": a.firma_id, "projekt_id": a.projekt_id,
                      "verkaeufer_id": bd.verkaeufer_vorschlag(sitzung, angemeldet, projekt, a)},
        "gruppen": aus_gruppen,
        "bestehende_bestellungen": bd.bestellungen_zum_angebot(sitzung, angemeldet, a.id),
    }


# ---------------------------------------------------------------- Lieferanten-Auswahl (13.6)


@router.get("/lieferanten", response_model=list[Lieferant], summary="Lieferanten zur Auswahl",
            responses={**FEHLER, 403: {"model": Fehler, "description": "bestellung.bearbeiten oder angebot.bearbeiten fehlt"}})
def get_lieferanten(
    suche: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[B-01] [A-04] Alle Firmen mit Typ lieferant, nur id, name, ort, ohne Zeilenfilter R-02 (Auswahl beim Anlegen)."""
    if not (angemeldet.hat(RECHT_BESTELLUNG_BEARBEITEN) or angemeldet.hat(RECHT_ANGEBOT_BEARBEITEN)):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": RECHT_BESTELLUNG_BEARBEITEN})
    q = (
        select(Firma.id, Firma.name, Firma.ort)
        .join(FirmaTyp, FirmaTyp.firma_id == Firma.id)
        .join(Auswahlwert, Auswahlwert.id == FirmaTyp.typ_id)
        .where(Auswahlwert.liste == "firmentyp", Auswahlwert.code == "lieferant")
    )
    if suche and suche.strip():
        muster = f"%{suche.strip()}%"
        q = q.where(or_(Firma.name.ilike(muster), Firma.ort.ilike(muster)))
    return [{"id": i, "name": n, "ort": o} for i, n, o in sitzung.execute(q.order_by(Firma.name, Firma.id).limit(limit))]
