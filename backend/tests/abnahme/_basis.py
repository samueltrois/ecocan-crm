"""Gemeinsame Hilfen der Abnahmetests (nur synthetische Daten) [T-07]."""

import os
from datetime import date, timedelta

import pytest

from app.config import einstellungen
from tests.hilfen import API, als, firma_daten, heute  # noqa: F401

__all__ = ["API", "als", "firma_daten", "heute", "tag", "neue_firma", "umgebung", "fehlercode"]


def tag(delta: int) -> str:
    return (date.today() + timedelta(days=delta)).isoformat()


def fehlercode(r) -> str | None:
    try:
        return r.json().get("code")
    except Exception:
        return None


def neue_firma(client, name: str, kuerzel: str = "TID", **weitere) -> dict:
    """Firma als berechtigte Person (Innendienst) anlegen, Ähnlichkeitswarnung bewusst bestätigt."""
    als(client, kuerzel)
    daten = firma_daten(name, aehnliche_bestaetigt=True)
    daten.update(weitere)
    r = client.post(f"{API}/firmen", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def umgebung():
    """Umgebungsvariablen für einen Test setzen (Adapter, Geheimnisse); danach zurück und Cache leeren."""
    alt: dict[str, str | None] = {}

    def setzen(**werte: str) -> None:
        for k, v in werte.items():
            alt.setdefault(k, os.environ.get(k))
            os.environ[k] = v
        einstellungen.cache_clear()

    yield setzen
    for k, v in alt.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    einstellungen.cache_clear()


# ---------------------------------------------------------------- Block P [T-07]


def benutzer(kuerzel: str) -> int:
    from tests.hilfen import benutzer_id

    return benutzer_id(kuerzel)


def projekt_neu(client, name: str, kuerzel: str = "TVK", verantwortlich: str | None = "TVK", **weitere) -> dict:
    """Offenes Projekt über die API (Phase Anfrage, Verantwortlicher, Wiedervorlage in 7 Tagen) – Pflichtfelder P-03/P-08."""
    als(client, kuerzel)
    daten = {"name": name, "phase": "anfrage", "wiedervorlage_am": tag(7)}
    if verantwortlich:
        daten["verantwortlich_id"] = benutzer(verantwortlich)
    daten.update(weitere)
    r = client.post(f"{API}/projekte", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def rechte_setzen(client, kuerzel: str, rechte: dict[str, bool]) -> None:
    """Abweichungen von der Rollenvorlage setzen (ersetzt alle), z. B. rechte_setzen(c, "TEA", {"firma.lesen_alle": False})."""
    from tests.hilfen import als_admin

    als_admin(client)
    abw = [{"recht_code": k, "erlaubt": v} for k, v in rechte.items()]
    r = client.put(f"{API}/benutzer/{benutzer(kuerzel)}/rechte", json={"abweichungen": abw})
    assert r.status_code == 200, r.text


def auswahlwerte(client, liste: str) -> list[dict]:
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    return listen[liste]["werte"]


def benachrichtigungen(client, kuerzel: str, art: str | None = None) -> list[dict]:
    als(client, kuerzel)
    e = client.get(f"{API}/benachrichtigungen", params={"filter": "alle", "pro_seite": 200}).json()["eintraege"]
    return [b for b in e if art is None or b["art"] == art]


def protokoll(tabelle: str, datensatz_id) -> list[dict]:
    """Änderungsprotokoll (T-06) direkt aus der Datenbank – es gibt keinen Lese-Endpunkt."""
    from sqlalchemy import text

    from app.db import neue_sitzung

    with neue_sitzung() as s:
        zeilen = s.execute(
            text("SELECT aktion, alt, neu, benutzer_id FROM aenderungsprotokoll WHERE tabelle = :t AND datensatz_id = :i ORDER BY id"),
            {"t": tabelle, "i": str(datensatz_id)},
        ).mappings().all()
    return [dict(z) for z in zeilen]
