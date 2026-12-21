"""Geocoding und Routing für Karte und Touren [K-18].

Auswahl per Umgebungsvariable:
* GEO_ADAPTER: `test` (feste Koordinaten je österreichischer PLZ, ohne Netz) | `nominatim` (GEO_URL, Phase 6)
* ROUTING_ADAPTER: `test` (Luftlinie mal Umwegfaktor, feste Geschwindigkeit) | `osrm` (ROUTING_URL, Phase 6)
"""

import math
from dataclasses import dataclass

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert

# Feste Testkoordinaten (Landeshauptstädte) und Regionsmitte je erster PLZ-Ziffer in Österreich
TEST_PLZ = {
    "1010": (48.2085, 16.3721), "8010": (47.0707, 15.4395), "4020": (48.3064, 14.2861), "5020": (47.8000, 13.0440),
    "6020": (47.2654, 11.3928), "9020": (46.6365, 14.3122), "3100": (48.2049, 15.6256), "7000": (47.8456, 16.5233),
    "6900": (47.5031, 9.7471),
}
TEST_REGION = {
    "1": (48.2082, 16.3738), "2": (48.0000, 16.5000), "3": (48.2047, 15.6256), "4": (48.3069, 14.2858), "5": (47.8095, 13.0550),
    "6": (47.2692, 11.4041), "7": (47.8456, 16.5233), "8": (47.0707, 15.4395), "9": (46.6247, 14.3053),
}


def luftlinie_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Großkreisentfernung (Haversine) in km."""
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


class TestGeo:
    name = "test"

    def geocodieren(self, strasse: str | None, plz: str | None, ort: str | None, land: str | None) -> tuple[float, float] | None:
        plz = (plz or "").strip()
        if (land or "AT").upper() != "AT" or not plz.isdigit() or len(plz) != 4:
            return None
        if plz in TEST_PLZ:
            return TEST_PLZ[plz]
        mitte = TEST_REGION[plz[0]]
        n = int(plz[1:])
        return (round(mitte[0] + ((n % 13) - 6) * 0.03, 6), round(mitte[1] + ((n // 13 % 13) - 6) * 0.04, 6))


@dataclass
class Strecke:
    km: float
    minuten: float


class TestRouting:
    """Luftlinie × 1,3 (Umwege), 60 km/h im Schnitt."""

    name = "test"
    UMWEG = 1.3
    KMH = 60.0

    def strecke(self, a: tuple[float, float], b: tuple[float, float]) -> Strecke:
        km = luftlinie_km(a, b) * self.UMWEG
        return Strecke(round(km, 1), round(km / self.KMH * 60, 1))


class _Fehlt:
    def __init__(self, dienst: str, name: str, meldung: str):
        self.dienst, self.name, self.meldung = dienst, name, meldung

    def _fehlt(self):
        raise AdapterNichtKonfiguriert(self.dienst, self.name, self.meldung)

    def geocodieren(self, *a, **k):
        self._fehlt()

    def strecke(self, *a, **k):
        self._fehlt()


def geo_adapter():
    wahl = (einstellungen().geo_adapter or "test").strip().lower()
    if wahl == "test":
        return TestGeo()
    if wahl == "nominatim":
        return _Fehlt("geo", "nominatim", "Das Geocoding (Nominatim) ist nicht konfiguriert. Die Anbindung folgt in Phase 6 "
                      "(GEO_URL). Bis dahin GEO_ADAPTER=test verwenden.")
    raise AdapterNichtKonfiguriert("geo", wahl, f"Unbekannter Geo-Adapter „{wahl}“ (erlaubt: test, nominatim).")


def routing_adapter():
    wahl = (einstellungen().routing_adapter or "test").strip().lower()
    if wahl == "test":
        return TestRouting()
    if wahl == "osrm":
        return _Fehlt("routing", "osrm", "Das Routing (OSRM) ist nicht konfiguriert. Die Anbindung folgt in Phase 6 "
                      "(ROUTING_URL). Bis dahin ROUTING_ADAPTER=test verwenden.")
    raise AdapterNichtKonfiguriert("routing", wahl, f"Unbekannter Routing-Adapter „{wahl}“ (erlaubt: test, osrm).")
