"""Telefon-Adapter: Klick zum Wählen [K-17] (docs/architektur.md, Abschnitt 2).

Auswahl per TELEFON_ADAPTER:
* `test` (Standard): wählt nicht wirklich, merkt sich den Auftrag (PROTOKOLL) und liefert eine
  Anlagen-Referenz `test-…`, damit Anruf und Telefonnotiz durchgespielt werden können.
* `tel_link`: die API wählt nicht selbst; die Oberfläche öffnet `tel:+43…` (Handy, Softphone am PC).
* jeder andere Name (z. B. die Telefonanlage von EcoCan): Anbindung in Phase 6, bis dahin 503.

Eingehende Ereignisse kommen unabhängig vom Adapter über POST /integrationen/telefon/ereignis.
"""

import logging
from collections import deque
import uuid
from dataclasses import dataclass

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert

log = logging.getLogger("ecocan.telefon")


@dataclass
class WahlErgebnis:
    status: str               # gewaehlt | tel_link
    anlage_ref: str | None    # Referenz der Anlage (für das spätere Ereignis), falls bekannt


class TestAdapter:
    name = "test"
    PROTOKOLL: deque[dict] = deque(maxlen=1000)  # nur Test/Vorführung: was gewählt worden wäre (begrenzt)

    def waehlen(self, nebenstelle: str | None, rufnummer: str) -> WahlErgebnis:
        ref = f"test-{uuid.uuid4()}"
        self.PROTOKOLL.append({"nebenstelle": nebenstelle, "rufnummer": rufnummer, "anlage_ref": ref})
        log.info("Testanruf: Nebenstelle %s wählt %s (%s)", nebenstelle, rufnummer, ref)
        return WahlErgebnis("gewaehlt", ref)


class TelLinkAdapter:
    name = "tel_link"

    def waehlen(self, nebenstelle: str | None, rufnummer: str) -> WahlErgebnis:
        return WahlErgebnis("tel_link", None)


class AnlagenAdapter:
    """Platzhalter für die konkrete Telefonanlage (TELEFON_URL, TELEFON_TOKEN). Anbindung in Phase 6."""

    def __init__(self, name: str):
        self.name = name

    def waehlen(self, nebenstelle: str | None, rufnummer: str) -> WahlErgebnis:
        raise AdapterNichtKonfiguriert(
            "telefon",
            self.name,
            f"Die Telefonanlage „{self.name}“ ist nicht konfiguriert. Die Anbindung folgt, sobald die Anlage "
            "feststeht (Phase 6). Bis dahin TELEFON_ADAPTER=test oder tel_link verwenden.",
        )


def telefon_adapter():
    wahl = (einstellungen().telefon_adapter or "test").strip().lower()
    if wahl == "test":
        return TestAdapter()
    if wahl == "tel_link":
        return TelLinkAdapter()
    return AnlagenAdapter(wahl)
