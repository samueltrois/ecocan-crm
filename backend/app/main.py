"""FastAPI-Anwendung EcoCan CRM [T-05].

REST-API unter /api/v1, OpenAPI unter /api/v1/openapi.json, Doku unter /api/v1/docs.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app import fehler
from app.db import engine_schliessen
from app.routers import (
    angebote,
    artikel,
    aufgaben,
    ausschreibungen,
    auswahl,
    auth,
    benachrichtigungen,
    benutzer,
    dokumente,
    emails,
    erfassung,
    firmen,
    foerderungen,
    freigaben,
    heute,
    karte,
    konzerne,
    leads,
    lexware,
    mailings,
    produktgruppen,
    personen,
    projekte,
    recherche,
    rechnungen,
    referenzliste,
    reklamationen,
    system,
    telefon,
    textvorlagen,
    verlauf,
    website,
    wiedervorlagen,
)
from app.routers import einstellungen as einstellungen_router
from app.start_admin import start_admin_anlegen

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lebenszyklus(_: FastAPI):
    logging.basicConfig(level=logging.INFO)
    start_admin_anlegen()  # [R-01]
    yield
    engine_schliessen()


def app_erzeugen() -> FastAPI:
    app = FastAPI(
        title="EcoCan CRM API",
        version="0.1.0",
        description=(
            "REST-API des EcoCan CRM [T-05]. Anmeldung per Sitzungs-Cookie `ecocan_sitzung` "
            "oder `Authorization: Bearer <persönliches Token>`. Fehler kommen immer als "
            "`{code, meldung, details}`."
        ),
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        lifespan=lebenszyklus,
    )
    fehler.registrieren(app)
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(system.router)
    api.include_router(auth.router)
    api.include_router(benutzer.router)
    api.include_router(auswahl.router)
    api.include_router(recherche.router)
    api.include_router(firmen.router)
    api.include_router(freigaben.router)
    api.include_router(personen.router)
    api.include_router(konzerne.router)
    api.include_router(verlauf.router)
    api.include_router(heute.router)
    api.include_router(dokumente.router)
    api.include_router(erfassung.router)
    api.include_router(leads.router)
    api.include_router(benachrichtigungen.router)
    api.include_router(telefon.router)
    api.include_router(website.router)
    api.include_router(mailings.router)
    api.include_router(emails.router)
    api.include_router(karte.router)
    api.include_router(projekte.router)
    api.include_router(wiedervorlagen.router)
    api.include_router(rechnungen.router)
    api.include_router(ausschreibungen.router)
    api.include_router(aufgaben.router)
    api.include_router(einstellungen_router.router)
    api.include_router(referenzliste.router)
    api.include_router(foerderungen.router)
    api.include_router(reklamationen.router)
    api.include_router(angebote.router)  # [A-01] bis [A-05]
    api.include_router(produktgruppen.router)  # [A-02]
    api.include_router(textvorlagen.router)  # [A-07] [K-19]
    api.include_router(lexware.router)  # [A-01]
    api.include_router(artikel.router)  # [A-04] [A-06]
    app.include_router(api)
    return app


app = app_erzeugen()
