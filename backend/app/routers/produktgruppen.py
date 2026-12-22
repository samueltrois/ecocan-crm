"""Produktgruppen, Standardfaktoren und Projektfaktoren [A-02] [R-01] [R-02] [T-06] (Architektur 12.1, 12.3).

* Produktgruppen lesen: angemeldet; anlegen/ändern: einstellungen.verwalten.
* Standardfaktoren je Produktgruppe und Vertriebsweg lesen: preise.ek_sehen; ändern: einstellungen.verwalten
  und preise.ek_sehen (VK geteilt durch Faktor ergibt den EK, 12.10).
* Projektfaktoren (A-02 „im Projekt anpassbar“): lesen bei sichtbarem Projekt, Faktor nur mit preise.ek_sehen;
  ändern: projekt.bearbeiten und preise.ek_sehen. Sie gelten nur für den Vertriebsweg des Projekts.
* Änderungen wirken nicht rückwirkend (POST /angebote/{id}/faktoren-anwenden).
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.angebot_dienst import ek_recht, produktgruppe_id, projekt_sichtbar_holen, speichern, zahl
from app.auswahl import wert_id, wert_kurz
from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.fehler import ApiFehler
from app.modelle import Aufschlagsfaktor, Auswahlwert, Produktgruppe, ProjektFaktor
from app.rechte import (
    RECHT_EINSTELLUNGEN_VERWALTEN,
    RECHT_PREISE_EK_SEHEN,
    RECHT_PROJEKT_BEARBEITEN,
    Angemeldet,
    recht_erforderlich,
)
from app.schemas import Fehler
from app.schemas_angebote import (
    FaktorAusgabe,
    FaktorEintrag,
    FaktorMatrixEintrag,
    ProduktgruppeAenderung,
    ProduktgruppeAusgabe,
    ProduktgruppeNeu,
    ProjektFaktorAusgabe,
    ProjektFaktorEintrag,
)

router = APIRouter(tags=["Produktgruppen und Faktoren"])
verwalten = recht_erforderlich(RECHT_EINSTELLUNGEN_VERWALTEN)
ek_sehen = recht_erforderlich(RECHT_PREISE_EK_SEHEN)
FEHLER = {401: {"model": Fehler, "description": "nicht angemeldet"}, 403: {"model": Fehler, "description": "Recht fehlt"}}


def _zusaetzlich(angemeldet: Angemeldet, recht: str) -> None:
    if not angemeldet.hat(recht):
        raise ApiFehler(403, "keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung.", {"recht": recht})


def _aus(pg: Produktgruppe) -> dict:
    return {"id": pg.id, "code": pg.code, "name": pg.name, "aktiv": pg.aktiv}


def _holen(sitzung: Session, pg_id: int) -> Produktgruppe:
    pg = sitzung.get(Produktgruppe, pg_id)
    if pg is None:
        raise ApiFehler(404, "nicht_gefunden", "Die Produktgruppe wurde nicht gefunden.", {"produktgruppe_id": pg_id})
    return pg


def _code_frei(sitzung: Session, code: str, ausser: int | None = None) -> None:
    q = select(Produktgruppe.id).where(Produktgruppe.code == code)
    if ausser is not None:
        q = q.where(Produktgruppe.id != ausser)
    if sitzung.scalar(q) is not None:
        raise ApiFehler(409, "code_doppelt", "Diesen Code gibt es schon.", {"feld": "code", "wert": code})


@router.get("/produktgruppen", response_model=list[ProduktgruppeAusgabe], summary="Produktgruppen", responses=FEHLER)
def get_produktgruppen(_: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[A-02]"""
    return [_aus(pg) for pg in sitzung.scalars(select(Produktgruppe).order_by(Produktgruppe.name, Produktgruppe.id))]


@router.post("/produktgruppen", response_model=ProduktgruppeAusgabe, status_code=status.HTTP_201_CREATED,
             summary="Produktgruppe anlegen", responses={**FEHLER, 409: {"model": Fehler, "description": "code_doppelt"}})
def post_produktgruppe(eingabe: ProduktgruppeNeu, _: Angemeldet = Depends(verwalten), sitzung: Session = Depends(db_sitzung)):
    """[A-02] Recht einstellungen.verwalten."""
    _code_frei(sitzung, eingabe.code)
    pg = Produktgruppe(code=eingabe.code, name=eingabe.name.strip(), aktiv=eingabe.aktiv)
    sitzung.add(pg)
    speichern(sitzung)
    return _aus(pg)


@router.patch("/produktgruppen/{pg_id}", response_model=ProduktgruppeAusgabe, summary="Produktgruppe ändern",
              responses={**FEHLER, 404: {"model": Fehler}, 409: {"model": Fehler, "description": "code_doppelt"}})
def patch_produktgruppe(pg_id: int, eingabe: ProduktgruppeAenderung, _: Angemeldet = Depends(verwalten),
                        sitzung: Session = Depends(db_sitzung)):
    """[A-02] Recht einstellungen.verwalten."""
    pg = _holen(sitzung, pg_id)
    daten = eingabe.model_dump(exclude_unset=True)
    if daten.get("code") is not None and daten["code"] != pg.code:
        _code_frei(sitzung, daten["code"], pg.id)
        pg.code = daten["code"]
    if daten.get("name") is not None and daten["name"].strip() != pg.name:
        pg.name = daten["name"].strip()
    if daten.get("aktiv") is not None and daten["aktiv"] != pg.aktiv:
        pg.aktiv = daten["aktiv"]
    speichern(sitzung)
    return _aus(pg)


@router.get("/produktgruppen/faktoren", response_model=list[FaktorMatrixEintrag], summary="Standardfaktoren (Matrix)", responses=FEHLER)
def get_faktoren(_: Angemeldet = Depends(ek_sehen), sitzung: Session = Depends(db_sitzung)):
    """[A-02] [R-02] Faktor je Produktgruppe und Vertriebsweg; nur mit preise.ek_sehen."""
    zeilen = sitzung.execute(
        select(Produktgruppe, Auswahlwert, Aufschlagsfaktor.faktor)
        .join(Aufschlagsfaktor, Aufschlagsfaktor.produktgruppe_id == Produktgruppe.id)
        .join(Auswahlwert, Auswahlwert.id == Aufschlagsfaktor.vertriebsweg_id)
        .order_by(Produktgruppe.name, Auswahlwert.sortierung)
    ).all()
    return [
        {"produktgruppe": {"code": pg.code, "name": pg.name}, "vertriebsweg": {"code": vw.code, "bezeichnung": vw.bezeichnung},
         "faktor": zahl(f)}
        for pg, vw, f in zeilen
    ]


@router.put("/produktgruppen/{pg_id}/faktoren", response_model=list[FaktorAusgabe], summary="Standardfaktoren einer Produktgruppe setzen",
            responses={**FEHLER, 404: {"model": Fehler}, 422: {"model": Fehler}})
def put_faktoren(pg_id: int, eingabe: list[FaktorEintrag], angemeldet: Angemeldet = Depends(verwalten),
                 sitzung: Session = Depends(db_sitzung)):
    """[A-02] Ersetzt die Faktoren dieser Produktgruppe (fehlende Vertriebswege werden gelöscht). Recht
    einstellungen.verwalten und preise.ek_sehen. Wirkt nicht rückwirkend auf vorhandene Angebote."""
    _zusaetzlich(angemeldet, RECHT_PREISE_EK_SEHEN)
    pg = _holen(sitzung, pg_id)
    soll: dict[int, object] = {}
    for i, e in enumerate(eingabe):
        vw = wert_id(sitzung, "vertriebsweg", e.vertriebsweg, f"{i}.vertriebsweg")
        if vw in soll:
            raise ApiFehler(422, "validierung", "Ein Vertriebsweg kommt doppelt vor.",
                            [{"feld": f"{i}.vertriebsweg", "fehler": "doppelt", "hinweis": "Vertriebsweg doppelt."}])
        soll[vw] = e.faktor
    vorhanden = {f.vertriebsweg_id: f for f in sitzung.scalars(select(Aufschlagsfaktor).where(Aufschlagsfaktor.produktgruppe_id == pg.id))}
    for vw, f in vorhanden.items():
        if vw not in soll:
            sitzung.delete(f)
        elif f.faktor != soll[vw]:
            f.faktor = soll[vw]
    for vw, faktor in soll.items():
        if vw not in vorhanden:
            sitzung.add(Aufschlagsfaktor(produktgruppe_id=pg.id, vertriebsweg_id=vw, faktor=faktor))
    speichern(sitzung)
    return [{"vertriebsweg": wert_kurz(sitzung, f.vertriebsweg_id), "faktor": zahl(f.faktor)}
            for f in sitzung.scalars(select(Aufschlagsfaktor).where(Aufschlagsfaktor.produktgruppe_id == pg.id))]


def _projektfaktoren(sitzung: Session, projekt_id: int, darf_ek: bool) -> list[dict]:
    zeilen = sitzung.execute(
        select(Produktgruppe, ProjektFaktor.faktor)
        .join(ProjektFaktor, ProjektFaktor.produktgruppe_id == Produktgruppe.id)
        .where(ProjektFaktor.projekt_id == projekt_id)
        .order_by(Produktgruppe.name)
    ).all()
    aus = []
    for pg, faktor in zeilen:
        eintrag = {"produktgruppe": {"code": pg.code, "name": pg.name}}
        if darf_ek:
            eintrag["faktor"] = zahl(faktor)
        aus.append(eintrag)
    return aus


@router.get("/projekte/{projekt_id}/faktoren", response_model=list[ProjektFaktorAusgabe], response_model_exclude_unset=True,
            summary="Projektfaktoren", responses={**FEHLER, 404: {"model": Fehler}})
def get_projektfaktoren(projekt_id: int, angemeldet: Angemeldet = Depends(angemeldeter_benutzer), sitzung: Session = Depends(db_sitzung)):
    """[A-02] [R-02] Im Projekt angepasste Faktoren; `faktor` nur mit preise.ek_sehen."""
    projekt_sichtbar_holen(sitzung, angemeldet, projekt_id)
    return _projektfaktoren(sitzung, projekt_id, ek_recht(angemeldet))


@router.put("/projekte/{projekt_id}/faktoren", response_model=list[ProjektFaktorAusgabe], response_model_exclude_unset=True,
            summary="Projektfaktoren setzen", responses={**FEHLER, 404: {"model": Fehler}, 422: {"model": Fehler}})
def put_projektfaktoren(projekt_id: int, eingabe: list[ProjektFaktorEintrag],
                        angemeldet: Angemeldet = Depends(recht_erforderlich(RECHT_PROJEKT_BEARBEITEN)),
                        sitzung: Session = Depends(db_sitzung)):
    """[A-02] Ersetzt alle Projektfaktoren. Recht projekt.bearbeiten und preise.ek_sehen. Gilt für Angebote mit
    dem Vertriebsweg des Projekts (oder Projekt ohne Vertriebsweg), nicht rückwirkend."""
    _zusaetzlich(angemeldet, RECHT_PREISE_EK_SEHEN)
    projekt_sichtbar_holen(sitzung, angemeldet, projekt_id)
    soll: dict[int, object] = {}
    for i, e in enumerate(eingabe):
        pg_id = produktgruppe_id(sitzung, e.produktgruppe, f"{i}.produktgruppe")
        if pg_id in soll:
            raise ApiFehler(422, "validierung", "Eine Produktgruppe kommt doppelt vor.",
                            [{"feld": f"{i}.produktgruppe", "fehler": "doppelt", "hinweis": "Produktgruppe doppelt."}])
        soll[pg_id] = e.faktor
    vorhanden = {f.produktgruppe_id: f for f in sitzung.scalars(select(ProjektFaktor).where(ProjektFaktor.projekt_id == projekt_id))}
    for pg_id, f in vorhanden.items():
        if pg_id not in soll:
            sitzung.delete(f)
        elif f.faktor != soll[pg_id]:
            f.faktor = soll[pg_id]
    for pg_id, faktor in soll.items():
        if pg_id not in vorhanden:
            sitzung.add(ProjektFaktor(projekt_id=projekt_id, produktgruppe_id=pg_id, faktor=faktor))
    speichern(sitzung)
    return _projektfaktoren(sitzung, projekt_id, True)
