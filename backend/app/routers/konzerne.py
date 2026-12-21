"""Konzerne [K-06] [R-02].

Jede Gesellschaft bleibt eine eigene Firma mit dem Feld konzern_id („gehört zu Konzern“,
gesetzt über PATCH /firmen/{id}). Der Konzernumsatz kommt mit den Auswertungen (W-02).
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.firmen_dienst import name_normalisieren
from app.modelle import Firma, Konzern
from app.rechte import Angemeldet, recht_erforderlich
from app.routers.firmen import firmen_ausgeben
from app.schemas import Fehler
from app.schemas_firmen import FirmaAusgabe, KonzernAenderung, KonzernAusgabe, KonzernNeu, Seite
from app.sichtbarkeit import firma_sichtbar

router = APIRouter(tags=["Konzerne"])
bearbeiten = recht_erforderlich("firma.bearbeiten")
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}}


def _ausgabe(sitzung: Session, angemeldet: Angemeldet, k: Konzern) -> KonzernAusgabe:
    anzahl = sitzung.scalar(select(func.count(Firma.id)).where(Firma.konzern_id == k.id, firma_sichtbar(angemeldet)))
    return KonzernAusgabe(
        id=k.id,
        name=k.name,
        name_normalisiert=k.name_normalisiert,
        notiz=k.notiz,
        anzahl_firmen=anzahl or 0,
        erstellt_am=k.erstellt_am,
        geaendert_am=k.geaendert_am,
    )


def _holen(sitzung: Session, konzern_id: int) -> Konzern:
    k = sitzung.get(Konzern, konzern_id)
    if k is None:
        raise ApiFehler(404, "nicht_gefunden", "Der Konzern wurde nicht gefunden.", {"konzern_id": konzern_id})
    return k


def _name_frei(sitzung: Session, name: str, ausser_id: int | None = None) -> None:
    norm = name_normalisieren(sitzung, name)
    if not norm:
        raise ApiFehler(422, "validierung", "Der Name ist ungültig.", {"feld": "name"})
    q = select(Konzern).where(Konzern.name_normalisiert == norm)
    if ausser_id is not None:
        q = q.where(Konzern.id != ausser_id)
    vorhanden = sitzung.scalars(q).first()
    if vorhanden:
        raise ApiFehler(
            409,
            "konzern_vorhanden",
            "Einen Konzern mit diesem Namen gibt es bereits.",
            {"treffer": [{"id": vorhanden.id, "name": vorhanden.name}]},
        )


@router.get("/konzerne", response_model=Seite[KonzernAusgabe], summary="Konzerne", responses=FEHLER)
def get_konzerne(
    suche: str | None = None,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-06] Alle Konzerne, alphabetisch. `anzahl_firmen` zählt die für Sie sichtbaren Gesellschaften."""
    q = select(Konzern)
    if suche and suche.strip():
        norm = name_normalisieren(sitzung, suche)
        q = q.where(Konzern.name_normalisiert.contains(norm) if norm else Konzern.name.ilike(f"%{suche.strip()}%"))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    konzerne = sitzung.scalars(q.order_by(Konzern.name, Konzern.id).offset((seite - 1) * pro_seite).limit(pro_seite))
    return Seite[KonzernAusgabe](
        eintraege=[_ausgabe(sitzung, angemeldet, k) for k in konzerne], gesamt=gesamt, seite=seite, pro_seite=pro_seite
    )


@router.post(
    "/konzerne",
    response_model=KonzernAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Konzern anlegen",
    responses={**FEHLER, 403: {"model": Fehler}, 409: {"model": Fehler, "description": "konzern_vorhanden"}},
)
def post_konzern(eingabe: KonzernNeu, angemeldet: Angemeldet = Depends(bearbeiten), sitzung: Session = Depends(db_sitzung)):
    """[K-06] Name (ohne Rechtsform verglichen) ist eindeutig."""
    _name_frei(sitzung, eingabe.name)
    k = Konzern(name=eingabe.name.strip(), notiz=eingabe.notiz)
    sitzung.add(k)
    sitzung.commit()
    sitzung.refresh(k)
    return _ausgabe(sitzung, angemeldet, k)


@router.get("/konzerne/{konzern_id}", response_model=KonzernAusgabe, summary="Ein Konzern", responses={**FEHLER, 404: {"model": Fehler}})
def get_konzern(konzern_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[K-06]"""
    return _ausgabe(sitzung, angemeldet, _holen(sitzung, konzern_id))


@router.patch(
    "/konzerne/{konzern_id}",
    response_model=KonzernAusgabe,
    summary="Konzern ändern",
    responses={**FEHLER, 403: {"model": Fehler}, 404: {"model": Fehler}, 409: {"model": Fehler}},
)
def patch_konzern(
    konzern_id: int,
    eingabe: KonzernAenderung,
    angemeldet: Angemeldet = Depends(bearbeiten),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-06]"""
    k = _holen(sitzung, konzern_id)
    daten = eingabe.model_dump(exclude_unset=True)
    if "name" in daten:
        if not daten["name"] or not daten["name"].strip():
            raise ApiFehler(422, "validierung", "Der Name darf nicht leer sein.", {"feld": "name"})
        _name_frei(sitzung, daten["name"], ausser_id=k.id)
        k.name = daten["name"].strip()
    if "notiz" in daten:
        k.notiz = daten["notiz"]
    sitzung.commit()
    sitzung.refresh(k)
    return _ausgabe(sitzung, angemeldet, k)


@router.get(
    "/konzerne/{konzern_id}/firmen",
    response_model=Seite[FirmaAusgabe],
    summary="Gesellschaften eines Konzerns",
    responses={**FEHLER, 404: {"model": Fehler}},
)
def get_konzern_firmen(
    konzern_id: int,
    seite: int = Query(default=1, ge=1),
    pro_seite: int = Query(default=50, ge=1, le=200),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[K-06] [R-02] Jede Gesellschaft ist eine eigene Firma; nur für Sie sichtbare."""
    _holen(sitzung, konzern_id)
    q = select(Firma).where(Firma.konzern_id == konzern_id, firma_sichtbar(angemeldet))
    gesamt = sitzung.scalar(select(func.count()).select_from(q.subquery()))
    firmen = sitzung.scalars(q.order_by(Firma.name, Firma.id).offset((seite - 1) * pro_seite).limit(pro_seite)).all()
    return Seite[FirmaAusgabe](eintraege=firmen_ausgeben(sitzung, list(firmen)), gesamt=gesamt, seite=seite, pro_seite=pro_seite)
