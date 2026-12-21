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
