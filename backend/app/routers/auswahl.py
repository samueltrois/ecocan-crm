"""Auswahllisten lesen [R-03] [T-04] [K-01] [K-08] [K-11] [K-12].

Die Oberfläche braucht die Werte für Firmentyp, Kundenstatus, A/B/C, Lead-Quelle usw.
Neue Werte (R-03, docs/architektur.md 11.3): direkt nur mit felder.verwalten
(POST /auswahllisten/{liste}/werte); alle anderen schlagen vor (POST /auswahllisten/{liste}/vorschlaege),
daraus wird eine Freigabe vom Typ auswahlwert_anlage.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Auswahlliste, Auswahlwert
from app.rechte import RECHT_FELDER_VERWALTEN, Angemeldet, recht_erforderlich
from app.schemas import Fehler
from app.schemas_firmen import AuswahllisteAusgabe, AuswahlwertAusgabe, WertKurz

router = APIRouter(tags=["Auswahllisten"])


@router.get(
    "/auswahllisten",
    response_model=list[AuswahllisteAusgabe],
    summary="Alle Auswahllisten mit Werten",
    responses={401: {"model": Fehler}},
)
def get_auswahllisten(
    nur_aktive: bool = Query(default=True, description="inaktive Werte ausblenden"),
    _: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [T-04] Listen (code, bezeichnung) mit Werten, sortiert nach `sortierung`.
    `uebersetzungen` enthält weitere Sprachen, z. B. {"it": "..."}."""
    q = select(Auswahlwert).order_by(Auswahlwert.liste, Auswahlwert.sortierung, Auswahlwert.code)
    if nur_aktive:
        q = q.where(Auswahlwert.aktiv.is_(True))
    werte: dict[str, list[AuswahlwertAusgabe]] = {}
    for w in sitzung.scalars(q):
        werte.setdefault(w.liste, []).append(
            AuswahlwertAusgabe(
                id=w.id,
                code=w.code,
                bezeichnung=w.bezeichnung,
                uebersetzungen=w.uebersetzungen or {},
                sortierung=w.sortierung,
                aktiv=w.aktiv,
                system=w.system,
                merkmale=w.merkmale or {},
            )
        )
    return [
        AuswahllisteAusgabe(
            code=l.code, bezeichnung=l.bezeichnung, erweiterbar=l.erweiterbar, system=l.system, werte=werte.get(l.code, [])
        )
        for l in sitzung.scalars(select(Auswahlliste).order_by(Auswahlliste.code))
    ]


class WertNeu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str = Field(min_length=1, max_length=200)
    sortierung: int | None = None


class WertVorschlag(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bezeichnung: str = Field(min_length=1, max_length=200)


class WertMitId(WertKurz):
    id: int


class WertVorschlagErgebnis(BaseModel):
    ergebnis: Literal["vorhanden", "angelegt", "freigabe"]
    wert: WertMitId | None
    freigabe_id: int | None


def _erweiterbare_liste(sitzung: Session, liste: str) -> Auswahlliste:
    l = sitzung.get(Auswahlliste, liste)
    if l is None:
        raise ApiFehler(404, "nicht_gefunden", "Diese Auswahlliste gibt es nicht.", {"liste": liste})
    if not l.erweiterbar:
        raise ApiFehler(422, "liste_nicht_erweiterbar", "Diese Auswahlliste lässt keine neuen Werte zu.", {"liste": liste})
    return l


def _name(roh: str) -> str:
    name = " ".join(roh.split())
    if not name:
        raise ApiFehler(422, "validierung", "Die Bezeichnung darf nicht leer sein.", {"feld": "bezeichnung"})
    return name


@router.post(
    "/auswahllisten/{liste}/werte",
    response_model=AuswahlwertAusgabe,
    status_code=status.HTTP_201_CREATED,
    summary="Neuen Auswahlwert anlegen",
    responses={
        401: {"model": Fehler}, 403: {"model": Fehler, "description": "felder.verwalten fehlt"}, 404: {"model": Fehler},
        409: {"model": Fehler, "description": "auswahlwert_doppelt"}, 422: {"model": Fehler, "description": "liste_nicht_erweiterbar, validierung"},
    },
)
def post_wert(
    liste: str,
    eingabe: WertNeu,
    _: Angemeldet = Depends(recht_erforderlich(RECHT_FELDER_VERWALTEN)),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [P-01] [P-07] [P-17] Nur mit felder.verwalten. Gleicher Name (Groß/Klein, Akzente, Leerzeichen
    egal) -> 409 auswahlwert_doppelt."""
    from app.projekt_dienst import _norm_sql, auswahlwert_anlegen, wert_gleichen_namens

    _erweiterbare_liste(sitzung, liste)
    name = _name(eingabe.bezeichnung)
    sitzung.execute(select(func.pg_advisory_xact_lock(func.hashtext(func.concat("auswahlwert:", liste, ":", _norm_sql(name))))))
    vorhanden = wert_gleichen_namens(sitzung, liste, name)
    if vorhanden is not None:
        raise ApiFehler(409, "auswahlwert_doppelt", "Diesen Wert gibt es in der Liste schon.", {"auswahlwert_id": vorhanden.id, "code": vorhanden.code})
    w = auswahlwert_anlegen(sitzung, liste, name)
    if eingabe.sortierung is not None:
        w.sortierung = eingabe.sortierung
    sitzung.commit()
    sitzung.refresh(w)
    return AuswahlwertAusgabe(id=w.id, code=w.code, bezeichnung=w.bezeichnung, uebersetzungen=w.uebersetzungen or {},
                              sortierung=w.sortierung, aktiv=w.aktiv, system=w.system, merkmale=w.merkmale or {})


@router.post(
    "/auswahllisten/{liste}/vorschlaege",
    response_model=WertVorschlagErgebnis,
    summary="Neuen Auswahlwert vorschlagen",
    responses={401: {"model": Fehler}, 404: {"model": Fehler}, 422: {"model": Fehler, "description": "liste_nicht_erweiterbar, validierung"}},
)
def post_vorschlag(
    liste: str,
    eingabe: WertVorschlag,
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[R-03] [P-01] (11.3, Punkt 5) Vorhandener Wert gleichen Namens -> „vorhanden“; mit felder.verwalten
    -> „angelegt“; sonst Freigabe auswahlwert_anlage (je Liste und Name nur eine offene) -> „freigabe“."""
    from app.projekt_dienst import wert_vorschlagen

    _erweiterbare_liste(sitzung, liste)
    ergebnis, wert, freigabe = wert_vorschlagen(sitzung, angemeldet, liste, _name(eingabe.bezeichnung))
    sitzung.commit()
    return WertVorschlagErgebnis(
        ergebnis=ergebnis,
        wert=WertMitId(id=wert.id, code=wert.code, bezeichnung=wert.bezeichnung) if wert else None,
        freigabe_id=freigabe.id if freigabe else None,
    )
