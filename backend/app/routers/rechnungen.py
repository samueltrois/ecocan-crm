"""Rechnungen (manuelle Erfassung) und Nachkalkulation je Projekt [P-10] [P-11] [R-01] [R-02].

* GET/POST/PATCH/DELETE /rechnungen: Schreiben mit rechnung.bearbeiten; Eingangsrechnungen
  (Lieferant) lesen und schreiben nur mit preise.ek_sehen (docs/architektur.md 11.6, 11.9).
  Eindeutig je art, firma_id, nummer -> 409 rechnung_doppelt. Gutschrift = negativer Betrag.
* GET /projekte/{id}/nachkalkulation: v_nachkalkulation (Kunden- minus Lieferantenrechnungen =
  Materialmarge) und v_nachkalkulation_verkaeufer (Aufteilung nach Provision, sonst 100 % an den
  Verantwortlichen). Ohne preise.ek_sehen keine EK-/Margenwerte.
"""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Benutzer, Bestellung, Firma, Projekt, Rechnung
from app.rechte import RECHT_PREISE_EK_SEHEN, RECHT_RECHNUNG_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import BenutzerKurz, Seite
from app.schemas_personen import FirmaKurz
from app.schemas_projekte_b import (
    AufteilungZeile,
    BestellungNummer,
    Nachkalkulation,
    ProjektKurz,
    RechnungAenderung,
    RechnungAusgabe,
    RechnungNeu,
)
from app.sichtbarkeit import firma_ist_sichtbar, firma_sichtbar, projekt_sichtbar

router = APIRouter(tags=["Rechnungen und Nachkalkulation"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "rechnung.bearbeiten fehlt, bei eingang auch preise.ek_sehen"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar"},
    409: {"model": Fehler, "description": "rechnung_doppelt"},
    422: {"model": Fehler, "description": "firma_unbekannt, projekt_unbekannt, bestellung_unbekannt, bestellung_passt_nicht, validierung"},
}
bearbeiten = recht_erforderlich(RECHT_RECHNUNG_BEARBEITEN)


def ek_sichtbar(angemeldet: Angemeldet) -> bool:
    return angemeldet.hat(RECHT_PREISE_EK_SEHEN)


def rechnung_sichtbar(angemeldet: Angemeldet):
    """[R-02] Firma sichtbar oder Projekt sichtbar; Eingangsrechnungen nur mit preise.ek_sehen."""
    bedingung = or_(
        firma_sichtbar(angemeldet, Rechnung.firma_id),
        Rechnung.projekt_id.is_not(None) & projekt_sichtbar(angemeldet, Rechnung.projekt_id),
    )
    if not ek_sichtbar(angemeldet):
        bedingung = bedingung & (Rechnung.art == "ausgang")
    return bedingung


def rechnungen_ausgeben(sitzung: Session, rechnungen: list[Rechnung]) -> list[RechnungAusgabe]:
    if not rechnungen:
        return []
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_({r.firma_id for r in rechnungen})))}
    pids = {r.projekt_id for r in rechnungen if r.projekt_id}
    projekte = {p.id: p for p in sitzung.scalars(select(Projekt).where(Projekt.id.in_(pids)))} if pids else {}
    bids = {r.bestellung_id for r in rechnungen if r.bestellung_id}
    bestellungen = {b.id: b for b in sitzung.scalars(select(Bestellung).where(Bestellung.id.in_(bids)))} if bids else {}
    aus = []
    for r in rechnungen:
        p = projekte.get(r.projekt_id)
        b = bestellungen.get(r.bestellung_id)
        aus.append(
            RechnungAusgabe(
                id=r.id,
                art=r.art,
                nummer=r.nummer,
                firma=FirmaKurz(id=r.firma_id, name=firmen[r.firma_id].name),
                projekt=ProjektKurz(id=p.id, nummer=p.nummer, name=p.name) if p else None,
                bestellung=BestellungNummer(id=b.id, nummer=b.nummer) if b else None,
                rechnungsdatum=r.rechnungsdatum,
                betrag_netto=r.betrag_netto,
                ist_gutschrift=r.betrag_netto < 0,
                geschaeftsjahr=r.geschaeftsjahr,
                quelle=r.quelle,
                erstellt_am=r.erstellt_am,
                geaendert_am=r.geaendert_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, rechnung_id: int) -> Rechnung:
    r = sitzung.scalars(select(Rechnung).where(Rechnung.id == rechnung_id, rechnung_sichtbar(angemeldet))).first()
    if r is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Rechnung wurde nicht gefunden.", {"rechnung_id": rechnung_id})
    return r


def _art_pruefen(angemeldet: Angemeldet, art: str) -> None:
    if art == "eingang" and not ek_sichtbar(angemeldet):
        raise ApiFehler(403, "keine_berechtigung", "Lieferantenrechnungen erfassen nur Personen, die Einkaufspreise sehen dürfen.", {"recht": RECHT_PREISE_EK_SEHEN})


def _verweise_pruefen(sitzung: Session, angemeldet: Angemeldet, firma_id: int | None, projekt_id: int | None) -> None:
    if firma_id is not None and (sitzung.get(Firma, firma_id) is None or not firma_ist_sichtbar(sitzung, angemeldet, firma_id)):
        raise ApiFehler(422, "firma_unbekannt", "Diese Firma gibt es nicht.", {"feld": "firma_id", "wert": firma_id})
    if projekt_id is not None:
        da = sitzung.scalar(select(Projekt.id).where(Projekt.id == projekt_id, projekt_sichtbar(angemeldet, Projekt.id)))
        if da is None:
            raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": "projekt_id", "wert": projekt_id})


def _bestellung_pruefen(sitzung: Session, angemeldet: Angemeldet, bestellung_id: int | None, art: str, firma_id: int) -> Bestellung | None:
    """[P-10] [B-01] (13.11) Bestellung sichtbar; ausgang: Firma = Kunde, eingang: Firma = Lieferant der Bestellung."""
    if bestellung_id is None:
        return None
    from app.bestellung_dienst import bestellung_sichtbar

    b = sitzung.scalars(select(Bestellung).where(Bestellung.id == bestellung_id, bestellung_sichtbar(angemeldet))).first()
    if b is None:
        raise ApiFehler(422, "bestellung_unbekannt", "Diese Bestellung gibt es nicht.", {"feld": "bestellung_id", "wert": bestellung_id})
    soll = b.kunde_firma_id if art == "ausgang" else b.lieferant_firma_id
    if firma_id != soll:
        raise ApiFehler(422, "bestellung_passt_nicht",
                        "Die Firma der Rechnung passt nicht zur Bestellung (Kundenrechnung: Kunde, Lieferantenrechnung: Lieferant).",
                        {"feld": "firma_id", "erwartet": soll})
    return b


def _betrag_pruefen(betrag: Decimal | None) -> None:
    if betrag is not None and betrag == 0:
        raise ApiFehler(422, "validierung", "Der Betrag darf nicht 0 sein (Gutschrift = negativer Betrag).", {"feld": "betrag_netto"})


def _doppelt_pruefen(sitzung: Session, art: str, firma_id: int, nummer: str, ausser: int | None = None) -> None:
    q = select(Rechnung.id).where(Rechnung.art == art, Rechnung.firma_id == firma_id, Rechnung.nummer == nummer)
    if ausser is not None:
        q = q.where(Rechnung.id != ausser)
    vorhanden = sitzung.scalar(q)
    if vorhanden is not None:
        raise ApiFehler(409, "rechnung_doppelt", "Diese Rechnung ist bei dieser Firma schon erfasst.", {"rechnung_id": vorhanden})


def _speichern(sitzung: Session, art: str, firma_id: int, nummer: str) -> None:
    try:
        sitzung.commit()
    except IntegrityError as e:
        sitzung.rollback()
        if getattr(getattr(e, "orig", None), "sqlstate", None) == "23505":
            _doppelt_pruefen(sitzung, art, firma_id, nummer)
        raise


@router.get("/rechnungen", response_model=Seite[RechnungAusgabe], summary="Rechnungen suchen", responses=FEHLER)
def get_rechnungen(
    art: Literal["ausgang", "eingang"] | None = None,
    projekt_id: int | None = None,
    firma_id: int | None = None,
    bestellung_id: int | None = Query(default=None, description="[B-01] Rechnungen zu einer Bestellung"),
    gj: int | None = Query(default=None, description="Startjahr des Geschäftsjahres (1.7.–30.6.)"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-10] [R-02] Ohne preise.ek_sehen keine Eingangsrechnungen."""
    q = select(Rechnung).where(rechnung_sichtbar(angemeldet))
    if art:
        q = q.where(Rechnung.art == art)
    if projekt_id is not None:
        q = q.where(Rechnung.projekt_id == projekt_id)
    if firma_id is not None:
        q = q.where(Rechnung.firma_id == firma_id)
    if bestellung_id is not None:
        q = q.where(Rechnung.bestellung_id == bestellung_id)
    if gj is not None:
        q = q.where(Rechnung.geschaeftsjahr == gj)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(Rechnung.rechnungsdatum.desc(), Rechnung.id.desc()).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[RechnungAusgabe](eintraege=rechnungen_ausgeben(sitzung, list(zeilen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/rechnungen/{rechnung_id}", response_model=RechnungAusgabe, summary="Eine Rechnung", responses={**FEHLER, 404: {"model": Fehler}})
def get_rechnung(rechnung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return rechnungen_ausgeben(sitzung, [_holen(sitzung, angemeldet, rechnung_id)])[0]


@router.post("/rechnungen", response_model=RechnungAusgabe, status_code=status.HTTP_201_CREATED, summary="Rechnung erfassen", responses=FEHLER_SCHREIBEN)
def post_rechnung(eingabe: RechnungNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-10] Kunden- (ausgang) oder Lieferantenrechnung (eingang, nur mit preise.ek_sehen), quelle manuell.
    [B-01] Optional `bestellung_id`; ohne mitgesendetes `projekt_id` übernimmt die Rechnung das Projekt der Bestellung."""
    _art_pruefen(angemeldet, eingabe.art)
    nummer = eingabe.nummer.strip()
    if not nummer:
        raise ApiFehler(422, "validierung", "Die Rechnungsnummer darf nicht leer sein.", {"feld": "nummer"})
    _betrag_pruefen(eingabe.betrag_netto)
    _verweise_pruefen(sitzung, angemeldet, eingabe.firma_id, eingabe.projekt_id)
    bestellung = _bestellung_pruefen(sitzung, angemeldet, eingabe.bestellung_id, eingabe.art, eingabe.firma_id)
    projekt_id = eingabe.projekt_id
    if bestellung is not None and "projekt_id" not in eingabe.model_fields_set:
        projekt_id = bestellung.projekt_id   # Vorschlag aus der Bestellung, danach eigene Angabe (13.1, 13.11)
    _doppelt_pruefen(sitzung, eingabe.art, eingabe.firma_id, nummer)
    r = Rechnung(
        art=eingabe.art, nummer=nummer, firma_id=eingabe.firma_id, projekt_id=projekt_id, bestellung_id=eingabe.bestellung_id,
        rechnungsdatum=eingabe.rechnungsdatum, betrag_netto=eingabe.betrag_netto, quelle="manuell",
    )
    sitzung.add(r)
    _speichern(sitzung, eingabe.art, eingabe.firma_id, nummer)
    sitzung.refresh(r)
    return rechnungen_ausgeben(sitzung, [r])[0]


@router.patch("/rechnungen/{rechnung_id}", response_model=RechnungAusgabe, summary="Rechnung ändern", responses=FEHLER_SCHREIBEN)
def patch_rechnung(
    rechnung_id: int, eingabe: RechnungAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-10] Nur gesendete Felder; art ist fest."""
    r = _holen(sitzung, angemeldet, rechnung_id)
    _art_pruefen(angemeldet, r.art)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("nummer", "firma_id", "rechnungsdatum", "betrag_netto"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "nummer" in daten:
        daten["nummer"] = daten["nummer"].strip()
        if not daten["nummer"]:
            raise ApiFehler(422, "validierung", "Die Rechnungsnummer darf nicht leer sein.", {"feld": "nummer"})
    _betrag_pruefen(daten.get("betrag_netto"))
    _verweise_pruefen(
        sitzung, angemeldet,
        daten["firma_id"] if daten.get("firma_id") not in (None, r.firma_id) else None,
        daten["projekt_id"] if daten.get("projekt_id") not in (None, r.projekt_id) else None,
    )
    firma_id = daten.get("firma_id", r.firma_id)
    nummer = daten.get("nummer", r.nummer)
    bestellung_id = daten.get("bestellung_id", r.bestellung_id)
    if bestellung_id is not None and (bestellung_id != r.bestellung_id or firma_id != r.firma_id):
        bestellung = _bestellung_pruefen(sitzung, angemeldet, bestellung_id, r.art, firma_id)
        if bestellung_id != r.bestellung_id and "projekt_id" not in daten and r.projekt_id is None:
            daten["projekt_id"] = bestellung.projekt_id   # Vorschlag nur, wenn noch kein Projekt gesetzt ist
    _doppelt_pruefen(sitzung, r.art, firma_id, nummer, ausser=r.id)
    for feld, wert in daten.items():
        if getattr(r, feld) != wert:
            setattr(r, feld, wert)
    _speichern(sitzung, r.art, firma_id, nummer)
    sitzung.refresh(r)
    return rechnungen_ausgeben(sitzung, [r])[0]


@router.delete("/rechnungen/{rechnung_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Fehleingabe löschen", responses=FEHLER_SCHREIBEN)
def delete_rechnung(rechnung_id: int, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-10] [T-06] Nur für Fehleingaben; das Änderungsprotokoll behält die gelöschte Rechnung."""
    r = _holen(sitzung, angemeldet, rechnung_id)
    _art_pruefen(angemeldet, r.art)
    sitzung.delete(r)
    sitzung.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projekte/{projekt_id}/nachkalkulation",
    response_model=Nachkalkulation,
    response_model_exclude_unset=True,  # [R-02] §14.13 E1: EK-Schlüssel fehlen ohne Recht ganz
    summary="Nachkalkulation eines Projekts",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_nachkalkulation(projekt_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[P-10] Kundenrechnungen − Lieferantenrechnungen = Materialmarge, [P-11] Aufteilung je Verkäufer/Partner
    (ohne Provision 100 % an den Verantwortlichen). [R-02] Ohne preise.ek_sehen keine EK- und Margenwerte."""
    from app.routers.projekte import projekt_holen

    p = projekt_holen(sitzung, angemeldet, projekt_id)
    ek = ek_sichtbar(angemeldet)
    n = sitzung.execute(
        text("SELECT kundenrechnungen, lieferantenrechnungen, materialmarge FROM v_nachkalkulation WHERE projekt_id = :p"), {"p": p.id}
    ).mappings().one()
    zeilen = sitzung.execute(
        text(
            "SELECT benutzer_id, partner_firma_id, anteil_pct, materialmarge_anteil, zuordnung FROM v_nachkalkulation_verkaeufer "
            "WHERE projekt_id = :p ORDER BY anteil_pct DESC, benutzer_id NULLS LAST, partner_firma_id"
        ),
        {"p": p.id},
    ).mappings().all()
    bids = {z["benutzer_id"] for z in zeilen if z["benutzer_id"]}
    fids = {z["partner_firma_id"] for z in zeilen if z["partner_firma_id"]}
    benutzer = {b.id: b for b in sitzung.scalars(select(Benutzer).where(Benutzer.id.in_(bids)))} if bids else {}
    firmen = {f.id: f for f in sitzung.scalars(select(Firma).where(Firma.id.in_(fids)))} if fids else {}
    rechnungen = sitzung.scalars(
        select(Rechnung).where(Rechnung.projekt_id == p.id, *([] if ek else [Rechnung.art == "ausgang"])).order_by(Rechnung.rechnungsdatum, Rechnung.id)
    ).all()
    # [R-02] §14.13 E1: ohne preise.ek_sehen fehlen lieferantenrechnungen, materialmarge und materialmarge_anteil ganz
    ek_werte = {"lieferantenrechnungen": n["lieferantenrechnungen"], "materialmarge": n["materialmarge"]} if ek else {}
    return Nachkalkulation(
        projekt_id=p.id,
        nummer=p.nummer,
        kundenrechnungen=n["kundenrechnungen"],
        **ek_werte,
        ek_sichtbar=ek,
        aufteilung=[
            AufteilungZeile(
                benutzer=BenutzerKurz(id=z["benutzer_id"], kuerzel=benutzer[z["benutzer_id"]].kuerzel, name=benutzer[z["benutzer_id"]].name)
                if z["benutzer_id"]
                else None,
                partner_firma=FirmaKurz(id=z["partner_firma_id"], name=firmen[z["partner_firma_id"]].name) if z["partner_firma_id"] else None,
                anteil_pct=z["anteil_pct"],
                **({"materialmarge_anteil": z["materialmarge_anteil"]} if ek else {}),
                zuordnung=z["zuordnung"],
            )
            for z in zeilen
        ],
        rechnungen=rechnungen_ausgeben(sitzung, list(rechnungen)),
    )
