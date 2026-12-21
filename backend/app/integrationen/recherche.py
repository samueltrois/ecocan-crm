"""Firmenrecherche im Internet und EU-UID-Prüfung (VIES) [K-16] [K-02].

Auswahl per Umgebungsvariable:
* RECHERCHE_ADAPTER: `test` (Beispielfirmen, ohne Netz) | `web` (Impressum der Website auslesen, Phase 6)
* VIES_ADAPTER: `test` (feste Beispielantworten) | `vies` (EU-Dienst VIES, VIES_URL, Phase 6)

Die Adapter liefern nur Vorschläge. Gespeichert wird eine Firma erst, wenn ein Mensch bestätigt
(POST /firmen bzw. POST /firmenvorschlaege, mit Prüfung K-02/K-03).
"""

import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlparse

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert


@dataclass
class FirmenVorschlag:
    name: str
    strasse: str | None = None
    plz: str | None = None
    ort: str | None = None
    land: str = "AT"
    uid: str | None = None
    firmenbuchnummer: str | None = None
    telefon: str | None = None
    email: str | None = None
    website: str | None = None
    quelle: str | None = None  # z. B. URL des Impressums

    def daten(self) -> dict:
        d = asdict(self)
        d.pop("quelle")
        return d


@dataclass
class UidErgebnis:
    uid: str
    gueltig: bool | None          # None = Dienst konnte nicht prüfen
    name: str | None = None
    adresse: str | None = None
    antwort: dict = field(default_factory=dict)


def domain(url_oder_mail: str | None) -> str | None:
    """'https://www.beispiel.example/impressum' -> 'beispiel.example'; 'a@b.example' -> 'b.example'."""
    if not url_oder_mail:
        return None
    s = url_oder_mail.strip().lower()
    if "@" in s and "/" not in s:
        s = s.rsplit("@", 1)[1]
    else:
        if "://" not in s:
            s = "http://" + s
        s = urlparse(s).hostname or ""
    s = s.removeprefix("www.").strip(".")
    return s or None


# ---------------------------------------------------------------- Testdaten (synthetisch)

BEISPIELFIRMEN = [
    FirmenVorschlag("Beispiel Leuchten GmbH", "Lichtgasse 1", "1010", "Wien", "AT", "ATU99000001", "999001A",
                    "+43199900001", "office@beispiel-leuchten.example", "https://www.beispiel-leuchten.example",
                    "https://www.beispiel-leuchten.example/impressum"),
    FirmenVorschlag("Musterhallen Bau GmbH", "Hallenweg 7", "8010", "Graz", "AT", "ATU99000002", "999002B",
                    "+4331699900002", "info@musterhallen.example", "https://musterhallen.example",
                    "https://musterhallen.example/impressum"),
    FirmenVorschlag("Probe Elektrotechnik e.U.", "Stromstraße 12", "4020", "Linz", "AT", "ATU99000004", None,
                    "+4373299900004", "kontakt@probe-elektro.example", "https://probe-elektro.example",
                    "https://probe-elektro.example/impressum"),
    FirmenVorschlag("Testwerk Licht AG", "Beispielallee 3", "80331", "München", "DE", "DE999000003", None,
                    "+4989999000003", "info@testwerk-licht.example", "https://testwerk-licht.example",
                    "https://testwerk-licht.example/impressum"),
]

BEISPIEL_UIDS = {
    f.uid: UidErgebnis(f.uid, True, f.name.upper(), f"{f.strasse}, {f.plz} {f.ort}", {"valid": True, "countryCode": f.uid[:2]})
    for f in BEISPIELFIRMEN
    if f.uid
}


def _woerter(s: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9äöüß]+", s.lower()) if len(w) >= 3 and w not in {"gmbh", "ag", "kg", "og"}}


class TestRecherche:
    name = "test"

    def recherchieren(self, name: str | None, website: str | None) -> list[FirmenVorschlag]:
        d = domain(website)
        if d:
            return [f for f in BEISPIELFIRMEN if domain(f.website) == d]
        w = _woerter(name or "")
        return [f for f in BEISPIELFIRMEN if w and w & _woerter(f.name)]


class TestVies:
    name = "test"

    def uid_pruefen(self, uid: str) -> UidErgebnis:
        if uid in BEISPIEL_UIDS:
            return BEISPIEL_UIDS[uid]
        return UidErgebnis(uid, False, None, None, {"valid": False, "countryCode": uid[:2]})


class _NichtKonfiguriert:
    dienst = "?"
    name = "?"
    meldung = "?"

    def _fehlt(self):
        raise AdapterNichtKonfiguriert(self.dienst, self.name, self.meldung)

    def recherchieren(self, name, website):
        self._fehlt()

    def uid_pruefen(self, uid):
        self._fehlt()


class WebRecherche(_NichtKonfiguriert):
    dienst, name = "recherche", "web"
    meldung = ("Die Firmenrecherche im Internet ist nicht konfiguriert. Die Anbindung folgt in Phase 6. "
               "Bis dahin RECHERCHE_ADAPTER=test verwenden oder die Daten selbst eingeben.")


class ViesDienst(_NichtKonfiguriert):
    dienst, name = "vies", "vies"
    meldung = ("Die EU-UID-Prüfung (VIES) ist nicht konfiguriert. Die Anbindung folgt in Phase 6. "
               "Bis dahin VIES_ADAPTER=test verwenden.")


def recherche_adapter():
    wahl = (einstellungen().recherche_adapter or "test").strip().lower()
    if wahl == "test":
        return TestRecherche()
    if wahl == "web":
        return WebRecherche()
    raise AdapterNichtKonfiguriert("recherche", wahl, f"Unbekannter Recherche-Adapter „{wahl}“ (erlaubt: test, web).")


def vies_adapter():
    wahl = (einstellungen().vies_adapter or "test").strip().lower()
    if wahl == "test":
        return TestVies()
    if wahl == "vies":
        return ViesDienst()
    raise AdapterNichtKonfiguriert("vies", wahl, f"Unbekannter VIES-Adapter „{wahl}“ (erlaubt: test, vies).")
