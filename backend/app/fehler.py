"""Einheitliches Fehlerformat {code, meldung, details} mit deutschen Meldungen [T-05] [T-04]."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiFehler(Exception):
    """Fachlicher Fehler mit HTTP-Status, Code und deutscher Meldung."""

    def __init__(self, status: int, code: str, meldung: str, details: Any = None, headers: dict[str, str] | None = None):
        super().__init__(meldung)
        self.headers = headers
        self.status = status
        self.code = code
        self.meldung = meldung
        self.details = details


STANDARD_MELDUNGEN = {
    400: ("ungueltige_anfrage", "Die Anfrage ist ungültig."),
    401: ("nicht_angemeldet", "Bitte melden Sie sich an."),
    403: ("keine_berechtigung", "Dafür fehlt Ihnen die Berechtigung."),
    404: ("nicht_gefunden", "Der Eintrag wurde nicht gefunden."),
    405: ("methode_nicht_erlaubt", "Diese Methode ist hier nicht erlaubt."),
    409: ("konflikt", "Der Eintrag steht im Konflikt mit vorhandenen Daten."),
    422: ("validierung", "Die Eingaben sind unvollständig oder ungültig."),
    429: ("zu_viele_versuche", "Zu viele Anfragen. Bitte später erneut versuchen."),
    500: ("serverfehler", "Ein unerwarteter Fehler ist aufgetreten."),
}


def fehler_antwort(status: int, code: str, meldung: str, details: Any = None, headers=None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": code, "meldung": meldung, "details": details},
        headers=headers,
    )


HINWEISE = {
    "missing": "Pflichtfeld fehlt.",
    "string_too_short": "Der Text ist zu kurz.",
    "string_too_long": "Der Text ist zu lang.",
    "string_pattern_mismatch": "Das Format ist ungültig.",
    "string_type": "Hier wird ein Text erwartet.",
    "literal_error": "Dieser Wert ist nicht erlaubt.",
    "int_parsing": "Hier wird eine ganze Zahl erwartet.",
    "int_type": "Hier wird eine ganze Zahl erwartet.",
    "bool_parsing": "Hier wird ja/nein erwartet.",
    "bool_type": "Hier wird ja/nein erwartet.",
    "greater_than_equal": "Der Wert ist zu klein.",
    "less_than_equal": "Der Wert ist zu groß.",
    "json_invalid": "Die Anfrage ist kein gültiges JSON.",
    "model_attributes_type": "Hier wird ein Objekt erwartet.",
    "list_type": "Hier wird eine Liste erwartet.",
    "value_error": "Der Wert ist ungültig.",
    "extra_forbidden": "Dieses Feld ist hier nicht erlaubt.",
    "date_from_datetime_parsing": "Hier wird ein Datum erwartet (JJJJ-MM-TT).",
    "date_parsing": "Hier wird ein Datum erwartet (JJJJ-MM-TT).",
    "datetime_parsing": "Hier wird ein Zeitpunkt erwartet (ISO 8601).",
    "datetime_from_date_parsing": "Hier wird ein Zeitpunkt erwartet (ISO 8601).",
}


def _validierungsdetails(exc: RequestValidationError) -> list[dict]:
    details = []
    for f in exc.errors():
        typ = f.get("type")
        details.append(
            {
                "feld": ".".join(str(t) for t in f.get("loc", ()) if t != "body"),
                "fehler": typ,
                "hinweis": HINWEISE.get(typ, "Der Wert ist ungültig."),
            }
        )
    return details


# [R-01] [R-03] [T-06] Meldungen der Trigger aus 0008/0009 beginnen mit dem Code (Vertrag Block R, „Datenbankfehler“)
TRIGGER_CODES = {
    "zusatzfeld_unbekannt": (422, "zusatzfeld_unbekannt", "Dieses Feld gibt es nicht."),
    "zusatzfeld_inaktiv": (422, "zusatzfeld_inaktiv", "Dieses Feld ist deaktiviert und kann nur entfernt werden."),
    "zusatzfeld_typ": (422, "zusatzfeld_typ", "Der Wert passt nicht zum Datentyp des Feldes."),
    "feld_unveraenderlich": (409, "feld_unveraenderlich", "Objekt, Code, Datentyp und Auswahlliste eines Feldes bleiben nach der Anlage gleich."),
    "feld_in_verwendung": (409, "feld_in_verwendung", "Das Feld hat Werte und kann nur deaktiviert werden."),
    "auswahlwert_unveraenderlich": (422, "validierung", "Code und Liste eines Auswahlwerts sind nicht änderbar."),
    "systemwert_gesperrt": (409, "systemwert_gesperrt", "Systemwerte können nicht deaktiviert werden."),
    "letzter_admin": (409, "letzter_admin", "Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können."),
    "protokoll_unveraenderlich": (409, "konflikt", "Das Änderungsprotokoll kann nicht geändert werden."),
}


def trigger_fehler(e: Exception, details: Any = None) -> "ApiFehler | None":
    """[R-01] [R-03] Datenbankfehler eines Block-R-Triggers (check_violation, Meldung „<code>: …“) als ApiFehler, sonst None."""
    orig = getattr(e, "orig", e)
    diag = getattr(orig, "diag", None)
    meldung = (getattr(diag, "message_primary", None) or str(orig) or "").strip()
    praefix, _, rest = meldung.partition(":")
    if praefix not in TRIGGER_CODES:
        return None
    status, code, text_ = TRIGGER_CODES[praefix]
    if details is None and praefix.startswith("zusatzfeld_"):
        schluessel = rest.strip().split(" ")[0]
        details = {"feld": f"zusatzfelder.{schluessel}"} if schluessel else None
    return ApiFehler(status, code, text_, details)


def registrieren(app: FastAPI) -> None:
    @app.exception_handler(ApiFehler)
    async def _api_fehler(_: Request, exc: ApiFehler):
        return fehler_antwort(exc.status, exc.code, exc.meldung, exc.details, headers=getattr(exc, "headers", None))

    from app.integrationen import AdapterNichtKonfiguriert

    @app.exception_handler(AdapterNichtKonfiguriert)
    async def _adapter_fehlt(_: Request, exc: AdapterNichtKonfiguriert):
        # [K-14] bis [K-21]: echte Anbindungen folgen in Phase 6, bis dahin 503 mit klarer Meldung
        return fehler_antwort(503, f"{exc.dienst}_nicht_konfiguriert", exc.meldung, {"adapter": exc.adapter})

    @app.exception_handler(StarletteHTTPException)
    async def _http_fehler(_: Request, exc: StarletteHTTPException):
        code, meldung = STANDARD_MELDUNGEN.get(exc.status_code, ("fehler", "Fehler."))
        details = exc.detail if isinstance(exc.detail, (dict, list)) else None
        return fehler_antwort(exc.status_code, code, meldung, details, getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validierung(_: Request, exc: RequestValidationError):
        code, meldung = STANDARD_MELDUNGEN[422]
        return fehler_antwort(422, code, meldung, _validierungsdetails(exc))

    @app.exception_handler(IntegrityError)
    async def _integritaet(_: Request, exc: IntegrityError):
        bekannt = trigger_fehler(exc)
        if bekannt is not None:
            return fehler_antwort(bekannt.status, bekannt.code, bekannt.meldung, bekannt.details)
        diag = getattr(getattr(exc, "orig", None), "diag", None)
        details = {"constraint": getattr(diag, "constraint_name", None)} if diag else None
        return fehler_antwort(
            409, "konflikt", "Der Eintrag verletzt eine Regel der Datenbank (z. B. doppelter Wert).", details
        )

    @app.exception_handler(Exception)
    async def _unerwartet(_: Request, exc: Exception):
        code, meldung = STANDARD_MELDUNGEN[500]
        return fehler_antwort(500, code, meldung, None)
