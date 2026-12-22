"""System-Endpunkte [T-03] [T-05]."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text

from pydantic import BaseModel, Field

from app.adapter_status import adapter_status
from app.auth import angemeldeter_benutzer
from app.db import neue_sitzung
from app.rechte import Angemeldet
from app.schemas import Fehler, Gesundheit

router = APIRouter(tags=["System"])


@router.get(
    "/gesundheit",
    response_model=Gesundheit,
    summary="Gesundheitsprüfung (ohne Anmeldung)",
    responses={503: {"model": Gesundheit, "description": "Datenbank nicht erreichbar"}},
)
def gesundheit():
    """[T-03] Für Docker-Healthcheck und Betrieb. Prüft die Datenbankverbindung."""
    try:
        with neue_sitzung(kanal="job") as sitzung:
            sitzung.execute(text("SELECT 1"))
        return {"status": "ok", "datenbank": "ok"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "fehler", "datenbank": "fehler"})


class AdapterEintrag(BaseModel):
    dienst: str
    bezeichnung: str
    adapter: str
    testmodus: bool
    bereit: bool
    kennungen: str
    dokumente_extern: bool | None = Field(
        default=None, description="[A-06] nur bei ki: Lieferanten-PDFs dürfen an einen externen KI-Dienst (KI_DOKUMENTE_EXTERN)")


class AdapterStatus(BaseModel):
    adapter: list[AdapterEintrag]


@router.get("/system/adapter", response_model=AdapterStatus, response_model_exclude_none=True, summary="Aktive Adapter und Testmodus", responses={401: {"model": Fehler}})
def get_adapter(_: Angemeldet = Depends(angemeldeter_benutzer)):
    """[T-03] [K-14] bis [K-20] [P-15] [P-19] Welche Anbindung aktiv ist und ob sie im Testmodus läuft.
    Ohne Zugangsdaten, Schlüssel und URLs."""
    return {"adapter": adapter_status()}
