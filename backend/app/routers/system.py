"""System-Endpunkte [T-03] [T-05]."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import neue_sitzung
from app.schemas import Gesundheit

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
