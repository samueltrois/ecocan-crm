"""Outlook / Microsoft 365: Postfach [K-14] und Kalender [P-15] abgleichen.

Auswahl per M365_ADAPTER:
* `test` (Standard): Beispiel-Postfach ohne Netz (BEISPIEL_MAILS oder JSON-Datei M365_TEST_DATEI).
  Der Delta-Stand ist die Anzahl bereits gelieferter Mails.
* `graph`: Microsoft Graph (M365_TENANT_ID, M365_CLIENT_ID, M365_CLIENT_SECRET) – Phase 6, bis dahin 503.

Geliefert werden gesendete und empfangene Mails. Zuordnung und Ablage macht app/email_dienst.py.

Kalender [P-15] (docs/architektur.md 11.7): `kalender_abgleichen(konto, delta)` liefert geänderte und
gelöschte Einträge seit dem Delta-Stand, `termin_schreiben(konto, event_id, daten)` legt an bzw. ändert,
`termin_loeschen(konto, event_id)` löscht (False = gab es nicht mehr, gilt als erledigt). Der Test-Adapter
führt einen JSON-Kalender je Konto (M365_TEST_KALENDER) mit simuliertem changeKey, Änderungszeit und
Löschung; den Abgleich macht app/kalender_dienst.py.
"""

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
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


# --------------------------------------------------------------------------- Kalender [P-15]


class OutlookNichtErreichbar(Exception):
    """Outlook antwortet nicht (Netz, Dienst). Der Abgleich-Job holt die Aktion später nach."""


@dataclass
class TerminDaten:
    """Was das CRM in den Kalender schreibt (Termin: beginn/ende; Aufgabe: ganztägig am datum)."""

    titel: str
    beschreibung: str | None
    ort: str | None
    ganztaegig: bool
    beginn: datetime | None = None
    ende: datetime | None = None
    datum: date | None = None
    crm_ref: str | None = None


@dataclass
class Termin:
    """Ein Kalendereintrag aus Outlook (bei geloescht=True nur event_id gesetzt)."""

    event_id: str
    change_key: str | None = None
    geaendert_am: datetime | None = None   # lastModifiedDateTime
    titel: str | None = None
    beschreibung: str | None = None
    ort: str | None = None
    ganztaegig: bool = False
    beginn: datetime | None = None
    ende: datetime | None = None
    datum: date | None = None
    geloescht: bool = False


def _iso(wert):
    return wert.isoformat() if isinstance(wert, (date, datetime)) else wert


def _termin(event_id: str, d: dict) -> Termin:
    return Termin(
        event_id=event_id, change_key=d.get("change_key"),
        geaendert_am=datetime.fromisoformat(d["geaendert_am"]) if d.get("geaendert_am") else None,
        titel=d.get("titel"), beschreibung=d.get("beschreibung"), ort=d.get("ort"), ganztaegig=bool(d.get("ganztaegig")),
        beginn=datetime.fromisoformat(d["beginn"]) if d.get("beginn") else None,
        ende=datetime.fromisoformat(d["ende"]) if d.get("ende") else None,
        datum=date.fromisoformat(d["datum"]) if d.get("datum") else None,
        geloescht=bool(d.get("geloescht")),
    )


class TestKalender:
    """JSON-Kalender je Konto: {"seq": n, "konten": {konto: {"events": {id: {...}}, "log": [[seq, id], ...]}}}.
    Delta = höchste gelieferte Folgenummer. Tests können Outlook-Änderungen mit `outlook_aendern` /
    `outlook_loeschen` simulieren und mit NICHT_ERREICHBAR einen Ausfall."""

    NICHT_ERREICHBAR = False
    _sperre = threading.Lock()

    @staticmethod
    def datei() -> Path:
        e = einstellungen()
        return Path(e.m365_test_kalender or (Path(e.dateien_verzeichnis) / "m365_test_kalender.json"))

    def _laden(self) -> dict:
        d = self.datei()
        return json.loads(d.read_text(encoding="utf-8")) if d.exists() else {"seq": 0, "konten": {}}

    def _speichern(self, daten: dict) -> None:
        d = self.datei()
        d.parent.mkdir(parents=True, exist_ok=True)
        tmp = d.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(d)

    def _erreichbar(self) -> None:
        if self.NICHT_ERREICHBAR:
            raise OutlookNichtErreichbar("Test-Kalender: Outlook nicht erreichbar (simuliert)")

    @staticmethod
    def _merken(daten: dict, konto: str, event_id: str) -> None:
        daten["seq"] += 1
        daten["konten"].setdefault(konto, {"events": {}, "log": []})["log"].append([daten["seq"], event_id])

    def kalender_abgleichen(self, konto: str, delta: str | None) -> tuple[list[Termin], str]:
        self._erreichbar()
        with self._sperre:
            daten = self._laden()
        k = daten["konten"].get(konto, {"events": {}, "log": []})
        start = int(delta) if delta and delta.isdigit() else 0
        ids: list[str] = []
        for seq, eid in k["log"]:
            if seq > start and eid not in ids:
                ids.append(eid)
        termine = [_termin(eid, k["events"].get(eid, {"geloescht": True})) for eid in ids]
        return termine, str(max([start, *(s for s, _ in k["log"])]))

    def termin_schreiben(self, konto: str, event_id: str | None, d: TerminDaten) -> Termin:
        self._erreichbar()
        with self._sperre:
            daten = self._laden()
            events = daten["konten"].setdefault(konto, {"events": {}, "log": []})["events"]
            if event_id is None or event_id not in events or events[event_id].get("geloescht"):
                event_id = f"test-evt-{uuid.uuid4().hex[:12]}"
            events[event_id] = {**{k: _iso(v) for k, v in asdict(d).items()},
                                "change_key": f"ck-{uuid.uuid4().hex[:8]}", "geaendert_am": datetime.now(UTC).isoformat()}
            self._merken(daten, konto, event_id)
            self._speichern(daten)
            return _termin(event_id, events[event_id])

    def termin_loeschen(self, konto: str, event_id: str) -> bool:
        self._erreichbar()
        with self._sperre:
            daten = self._laden()
            events = daten["konten"].get(konto, {}).get("events", {})
            if event_id not in events or events[event_id].get("geloescht"):
                return False
            events[event_id] = {"geloescht": True}
            self._merken(daten, konto, event_id)
            self._speichern(daten)
            return True

    # ---- Simulation von Änderungen in Outlook (Tests, Vorführung)

    def outlook_aendern(self, konto: str, event_id: str, geaendert_am: datetime | None = None, **felder) -> Termin:
        with self._sperre:
            daten = self._laden()
            ev = daten["konten"][konto]["events"][event_id]
            ev.update({k: _iso(v) for k, v in felder.items()})
            ev["change_key"] = f"ck-{uuid.uuid4().hex[:8]}"
            ev["geaendert_am"] = (geaendert_am or datetime.now(UTC)).isoformat()
            self._merken(daten, konto, event_id)
            self._speichern(daten)
            return _termin(event_id, ev)

    def outlook_loeschen(self, konto: str, event_id: str) -> bool:
        return self.termin_loeschen(konto, event_id)

    def eintrag(self, konto: str, event_id: str) -> Termin | None:
        with self._sperre:
            ev = self._laden()["konten"].get(konto, {}).get("events", {}).get(event_id)
        return None if ev is None or ev.get("geloescht") else _termin(event_id, ev)

    def eintraege(self, konto: str) -> list[Termin]:
        with self._sperre:
            events = self._laden()["konten"].get(konto, {}).get("events", {})
        return [_termin(eid, ev) for eid, ev in events.items() if not ev.get("geloescht")]


class TestM365(TestPostfach, TestKalender):
    """Test-Adapter: Beispiel-Postfach (K-14) und JSON-Kalender (P-15)."""

    name = "test"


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

    def kalender_abgleichen(self, konto: str, delta: str | None):
        self._fehlt()

    def termin_schreiben(self, konto: str, event_id: str | None, daten: TerminDaten):
        self._fehlt()

    def termin_loeschen(self, konto: str, event_id: str):
        self._fehlt()


def m365_adapter():
    wahl = (einstellungen().m365_adapter or "test").strip().lower()
    if wahl == "test":
        return TestM365()
    if wahl == "graph":
        return GraphPostfach()
    raise AdapterNichtKonfiguriert("m365", wahl, f"Unbekannter M365-Adapter „{wahl}“ (erlaubt: test, graph).")
