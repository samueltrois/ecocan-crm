"""Outlook / Microsoft 365: Postfach abgleichen [K-14] (Kalender P-15 folgt mit Block P).

Auswahl per M365_ADAPTER:
* `test` (Standard): Beispiel-Postfach ohne Netz (BEISPIEL_MAILS oder JSON-Datei M365_TEST_DATEI).
  Der Delta-Stand ist die Anzahl bereits gelieferter Mails.
* `graph`: Microsoft Graph (M365_TENANT_ID, M365_CLIENT_ID, M365_CLIENT_SECRET) – Phase 6, bis dahin 503.

Geliefert werden gesendete und empfangene Mails. Zuordnung und Ablage macht app/email_dienst.py.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert


@dataclass
class Mail:
    internet_message_id: str
    richtung: str               # eingehend | ausgehend (aus Sicht des Postfachs)
    absender: str
    empfaenger: list[str]
    betreff: str | None
    text: str | None
    gesendet_am: datetime
    graph_id: str | None = None
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    konto: str | None = None    # nur Test: Postfach, None = jedes


def _mail(d: dict) -> Mail:
    return Mail(
        internet_message_id=d["internet_message_id"], richtung=d["richtung"], absender=d["absender"],
        empfaenger=list(d.get("empfaenger") or []), betreff=d.get("betreff"), text=d.get("text"),
        gesendet_am=datetime.fromisoformat(d["gesendet_am"]), graph_id=d.get("graph_id"),
        in_reply_to=d.get("in_reply_to"), references=list(d.get("references") or []), konto=d.get("konto"),
    )


# Synthetische Beispielmails (Domains der Beispielfirmen aus dem Recherche-Test-Adapter)
BEISPIEL_MAILS: list[dict] = [
    {"internet_message_id": "<beispiel-1@beispiel-leuchten.example>", "richtung": "eingehend",
     "absender": "Anna Einkauf <einkauf@beispiel-leuchten.example>", "empfaenger": ["verkauf@ecocan.example"],
     "betreff": "Anfrage Hallenbeleuchtung", "text": "Wir brauchen ein Angebot für 40 LED-Hallenleuchten.",
     "gesendet_am": "2026-12-01T09:15:00+01:00"},
    {"internet_message_id": "<beispiel-2@ecocan.example>", "richtung": "ausgehend",
     "absender": "verkauf@ecocan.example", "empfaenger": ["einkauf@beispiel-leuchten.example"],
     "betreff": "AW: Anfrage Hallenbeleuchtung", "text": "Gerne, das Angebot folgt bis Freitag.",
     "gesendet_am": "2026-12-01T11:00:00+01:00", "in_reply_to": "<beispiel-1@beispiel-leuchten.example>"},
    {"internet_message_id": "<beispiel-3@musterhallen.example>", "richtung": "eingehend",
     "absender": "info@musterhallen.example", "empfaenger": ["verkauf@ecocan.example"],
     "betreff": "Neue Halle Graz", "text": "Können Sie nächste Woche vorbeikommen?",
     "gesendet_am": "2026-12-02T08:30:00+01:00"},
    {"internet_message_id": "<beispiel-4@privat.example>", "richtung": "eingehend",
     "absender": "jemand@gmail.com", "empfaenger": ["verkauf@ecocan.example"],
     "betreff": "Privat", "text": "Diese Mail gehört zu keiner Firma und wird nicht abgelegt.",
     "gesendet_am": "2026-12-03T18:00:00+01:00"},
]


class TestPostfach:
    name = "test"
    MAILS: list[dict] | None = None  # Tests können das Postfach ersetzen

    def _alle(self) -> list[Mail]:
        if self.MAILS is not None:
            roh = self.MAILS
        elif datei := einstellungen().m365_test_datei:
            roh = json.loads(Path(datei).read_text(encoding="utf-8"))
        else:
            roh = BEISPIEL_MAILS
        return [_mail(d) for d in roh]

    def verbinden(self, konto: str) -> None:
        return None

    def mails_abgleichen(self, konto: str, delta: str | None) -> tuple[list[Mail], str]:
        alle = [m for m in self._alle() if m.konto in (None, konto)]
        start = int(delta) if delta and delta.isdigit() else 0
        return alle[start:], str(len(alle))


class GraphPostfach:
    name = "graph"

    def _fehlt(self):
        raise AdapterNichtKonfiguriert(
            "m365", "graph",
            "Die Anbindung an Outlook / Microsoft 365 ist nicht konfiguriert. Sie folgt in Phase 6 "
            "(M365_TENANT_ID, M365_CLIENT_ID, M365_CLIENT_SECRET). Bis dahin M365_ADAPTER=test verwenden.",
        )

    def verbinden(self, konto: str) -> None:
        self._fehlt()

    def mails_abgleichen(self, konto: str, delta: str | None):
        self._fehlt()


def m365_adapter():
    wahl = (einstellungen().m365_adapter or "test").strip().lower()
    if wahl == "test":
        return TestPostfach()
    if wahl == "graph":
        return GraphPostfach()
    raise AdapterNichtKonfiguriert("m365", wahl, f"Unbekannter M365-Adapter „{wahl}“ (erlaubt: test, graph).")
