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
    auswertungen,
    auth,
    benachrichtigungen,
    berichte,
    dsgvo,
    benutzer,
    bestellungen,
    dokumente,
    emails,
    erfassung,
    felddefinitionen,
    firmen,
    foerderungen,
    freigaben,
    heute,
    karte,
    konzerne,
    leads,
    lexware,
    lieferungen,
    mailings,
    oeffentlich,
    produktgruppen,
    personen,
    projekte,
    protokoll,
    recherche,
    rechnungen,
    referenzliste,
    reklamationen,
    system,
    teams_soll,
    telefon,
    textvorlagen,
    verlauf,
    website,
    wiedervorlagen,
)
from app.routers import einstellungen as einstellungen_router
from app.start_admin import start_admin_anlegen

API_PREFIX = "/api/v1"
OHNE_ZUGRIFFSLOG = (f"{API_PREFIX}/t/", f"{API_PREFIX}/annahme/")


class OeffentlichOhneIp(logging.Filter):
    """[A-08] Datenschutz (12.12): Das Zugriffslog schreibt Aufrufe des Öffnungspixels und der Annahmeseite
    nicht mit IP-Adresse. Der Eintrag bleibt, die Client-Adresse wird durch "-" ersetzt."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and args[2].startswith(OHNE_ZUGRIFFSLOG):
            record.args = ("-", *args[1:])
        return True


def zugriffslog_filter_setzen() -> None:
    zugriff = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, OeffentlichOhneIp) for f in zugriff.filters):
        zugriff.addFilter(OeffentlichOhneIp())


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
    zugriffslog_filter_setzen()  # [A-08]
    api = APIRouter(prefix=API_PREFIX)
    api.include_router(system.router)
    api.include_router(auth.router)
    api.include_router(benutzer.router)
    api.include_router(auswahl.router)
    api.include_router(felddefinitionen.router)  # [R-03]
    api.include_router(protokoll.router)  # [T-06] [R-01] [R-02] GET /protokoll
    api.include_router(dsgvo.router)  # [T-06] Auskunft, Anonymisieren, Löschfristen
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
    api.include_router(oeffentlich.router)  # [A-08] ohne Login: /t/{token}.gif, /annahme/{token}
    api.include_router(bestellungen.router)  # [B-01] [B-02] [B-03] [A-01]
    api.include_router(lieferungen.router)  # [B-02] [P-18]
    api.include_router(berichte.router)  # [W-05]
    api.include_router(auswertungen.router)  # [W-01] [W-02] [K-06]
    api.include_router(teams_soll.router)  # [W-01] [W-03] Teams, Soll-Werte
    app.include_router(api)
    return app


app = app_erzeugen()
