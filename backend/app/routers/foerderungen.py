"""Förderungen je Projekt mit Fristen [P-17] [R-01] [R-02].

Schreiben mit projekt.bearbeiten (docs/architektur.md 11.9), nur für sichtbare Projekte. Programme aus der
erweiterbaren Liste foerderprogramm (Startwert nur „sonstiges“, 11.3). Aktive Frist (Startwert):
Antragsfrist bei Status geplant, Nachweisfrist bei beantragt/bewilligt. Erinnerung: Worker-Job „fristen“.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.auswahl import wert_id
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import auswahlwerte_je_id
from app.fristen_dienst import stichtag_oder_heute
from app.modelle import Foerderung, Projekt
from app.rechte import RECHT_PROJEKT_BEARBEITEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import Seite, WertKurz
from app.schemas_projekte_b import ProjektKurz
from app.schemas_projekte_c import FoerderStatus, FoerderungAenderung, FoerderungAusgabe, FoerderungNeu, NaechsteFrist
from app.sichtbarkeit import projekt_sichtbar

router = APIRouter(tags=["Förderungen"])
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}
FEHLER_SCHREIBEN = {
    **FEHLER,
    403: {"model": Fehler, "description": "projekt.bearbeiten fehlt"},
    404: {"model": Fehler, "description": "nicht vorhanden oder nicht sichtbar"},
    422: {"model": Fehler, "description": "projekt_unbekannt, auswahlwert_unbekannt, validierung"},
}
bearbeiten = recht_erforderlich(RECHT_PROJEKT_BEARBEITEN)

AKTIVE_FRIST = case(
    (Foerderung.status == "geplant", Foerderung.frist_antrag),
    (Foerderung.status.in_(("beantragt", "bewilligt")), Foerderung.frist_nachweis),
    else_=None,
)


def aktive_frist(status_: str, frist_antrag: date | None, frist_nachweis: date | None) -> tuple[str, date] | None:
    """[P-17] (art, datum) der Frist, die im Status gerade läuft (Startwert, siehe API-Vertrag)."""
    if status_ == "geplant" and frist_antrag:
        return "antrag", frist_antrag
    if status_ in ("beantragt", "bewilligt") and frist_nachweis:
        return "nachweis", frist_nachweis
    return None


def _ausgeben(sitzung: Session, liste: list[Foerderung]) -> list[FoerderungAusgabe]:
    if not liste:
        return []
    heute = stichtag_oder_heute(sitzung, None)
    werte = auswahlwerte_je_id(sitzung)
    projekte = {p.id: p for p in sitzung.scalars(select(Projekt).where(Projekt.id.in_({f.projekt_id for f in liste})))}
    aus = []
    for f in liste:
        p = projekte[f.projekt_id]
        w = werte[f.programm_id]
        frist = aktive_frist(f.status, f.frist_antrag, f.frist_nachweis)
        aus.append(
            FoerderungAusgabe(
                id=f.id, projekt=ProjektKurz(id=p.id, nummer=p.nummer, name=p.name),
                programm=WertKurz(code=w.code, bezeichnung=w.bezeichnung), status=f.status,
                frist_antrag=f.frist_antrag, frist_nachweis=f.frist_nachweis,
                betrag_beantragt=f.betrag_beantragt, betrag_bewilligt=f.betrag_bewilligt, notiz=f.notiz,
                naechste_frist=NaechsteFrist(art=frist[0], datum=frist[1], tage=(frist[1] - heute).days) if frist else None,
                erstellt_am=f.erstellt_am, geaendert_am=f.geaendert_am,
            )
        )
    return aus


def _holen(sitzung: Session, angemeldet: Angemeldet, fid: int) -> Foerderung:
    f = sitzung.scalars(select(Foerderung).where(Foerderung.id == fid, projekt_sichtbar(angemeldet, Foerderung.projekt_id))).first()
    if f is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Förderung wurde nicht gefunden.", {"foerderung_id": fid})
    return f


def _notiz(wert: str | None) -> str | None:
    return (wert or "").strip() or None


@router.get("/foerderungen", response_model=Seite[FoerderungAusgabe], summary="Förderungen", responses=FEHLER)
def get_foerderungen(
    projekt_id: int | None = None,
    status_: FoerderStatus | None = Query(default=None, alias="status"),
    frist_bis: date | None = Query(default=None, description="aktive Frist bis (Datum)"),
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-17] [R-02] Sortiert nach aktiver Frist (ohne Frist zuletzt)."""
    q = select(Foerderung).where(projekt_sichtbar(angemeldet, Foerderung.projekt_id))
    if projekt_id is not None:
        q = q.where(Foerderung.projekt_id == projekt_id)
    if status_ is not None:
        q = q.where(Foerderung.status == status_)
    if frist_bis is not None:
        q = q.where(AKTIVE_FRIST <= frist_bis)
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    zeilen = sitzung.scalars(q.order_by(AKTIVE_FRIST.asc().nulls_last(), Foerderung.id).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[FoerderungAusgabe](eintraege=_ausgeben(sitzung, list(zeilen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)


@router.get("/foerderungen/{foerderung_id}", response_model=FoerderungAusgabe, summary="Eine Förderung", responses={**FEHLER, 404: {"model": Fehler}})
def get_foerderung(foerderung_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    return _ausgeben(sitzung, [_holen(sitzung, angemeldet, foerderung_id)])[0]


@router.post("/foerderungen", response_model=FoerderungAusgabe, status_code=status.HTTP_201_CREATED, summary="Förderung anlegen", responses=FEHLER_SCHREIBEN)
def post_foerderung(eingabe: FoerderungNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[P-17] Programm, Status, Fristen für Antrag und Nachweis, Beträge."""
    if sitzung.scalar(select(Projekt.id).where(Projekt.id == eingabe.projekt_id, projekt_sichtbar(angemeldet, Projekt.id))) is None:
        raise ApiFehler(422, "projekt_unbekannt", "Dieses Projekt gibt es nicht.", {"feld": "projekt_id", "wert": eingabe.projekt_id})
    daten = eingabe.model_dump()
    f = Foerderung(
        projekt_id=daten["projekt_id"], programm_id=wert_id(sitzung, "foerderprogramm", daten["programm"], "programm"),
        status=daten["status"], frist_antrag=daten["frist_antrag"], frist_nachweis=daten["frist_nachweis"],
        betrag_beantragt=daten["betrag_beantragt"], betrag_bewilligt=daten["betrag_bewilligt"], notiz=_notiz(daten["notiz"]),
    )
    sitzung.add(f)
    sitzung.commit()
    sitzung.refresh(f)
    return _ausgeben(sitzung, [f])[0]


@router.patch("/foerderungen/{foerderung_id}", response_model=FoerderungAusgabe, summary="Förderung ändern", responses=FEHLER_SCHREIBEN)
def patch_foerderung(
    foerderung_id: int, eingabe: FoerderungAenderung, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)
):
    """[P-17] Nur gesendete Felder; programm und status dürfen nicht null sein."""
    f = _holen(sitzung, angemeldet, foerderung_id)
    daten = eingabe.model_dump(exclude_unset=True)
    for feld in ("programm", "status"):
        if feld in daten and daten[feld] is None:
            raise ApiFehler(422, "validierung", "Dieses Feld darf nicht leer sein.", {"feld": feld})
    if "programm" in daten:
        daten["programm_id"] = wert_id(sitzung, "foerderprogramm", daten.pop("programm"), "programm")
    if "notiz" in daten:
        daten["notiz"] = _notiz(daten["notiz"])
    for feld, wert in daten.items():
        if getattr(f, feld) != wert:
            setattr(f, feld, wert)
    sitzung.commit()
    sitzung.refresh(f)
    return _ausgeben(sitzung, [f])[0]
