"""Referenzliste [P-16] [R-02]: GET /referenzliste?format=json|xlsx|pdf."""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import angemeldeter_benutzer
from app.db import db_sitzung
from app.referenzliste import als_pdf, als_xlsx, referenzliste
from app.rechte import Angemeldet
from app.schemas import Fehler
from app.schemas_personen import FirmaKurz
from app.schemas_projekte import Zahl

router = APIRouter(tags=["Projekte"])


class ReferenzEintrag(BaseModel):
    projekt_id: int
    nummer: str
    name: str
    auftraggeber: FirmaKurz | None
    ort: str | None
    umsetzung_bis: date | None
    einsparung_kwh_jahr: Zahl | None
    einsparung_co2_kg_jahr: Zahl | None
    co2_faktor_fehlt: bool


class ReferenzSumme(BaseModel):
    einsparung_kwh_jahr: Zahl
    einsparung_co2_kg_jahr: Zahl
    projekte: int
    projekte_mit_co2: int


class Referenzliste(BaseModel):
    erstellt_am: datetime
    eintraege: list[ReferenzEintrag]
    summe: ReferenzSumme


MEDIEN = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@router.get(
    "/referenzliste",
    response_model=Referenzliste,
    summary="Referenzliste (JSON, Excel oder PDF)",
    responses={
        200: {"content": {MEDIEN["xlsx"]: {}, MEDIEN["pdf"]: {}}, "description": "JSON oder Datei"},
        401: {"model": Fehler},
    },
)
def get_referenzliste(
    format: Literal["json", "xlsx", "pdf"] = Query(default="json"),
    angemeldet: Angemeldet = Depends(angemeldeter_benutzer),
    sitzung: Session = Depends(db_sitzung),
):
    """[P-16] Abgeschlossene, als Referenz freigegebene Projekte mit Auftraggeber, Ort und Einsparung
    (kWh immer, CO₂ nur mit Faktor, sonst „Faktor fehlt“), nur sichtbare Projekte (R-02)."""
    liste = referenzliste(sitzung, angemeldet)
    if format == "json":
        return liste
    inhalt = als_xlsx(liste) if format == "xlsx" else als_pdf(liste)
    return Response(
        content=inhalt,
        media_type=MEDIEN[format],
        headers={"Content-Disposition": f'attachment; filename="referenzliste.{format}"'},
    )
