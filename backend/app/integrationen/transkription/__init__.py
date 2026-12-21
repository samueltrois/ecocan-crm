"""Transkriptions-Adapter: Audio -> Text für den Knopf „Sprachnotiz“ [K-21] [K-15].

Auswahl per TRANSKRIPTION_ADAPTER:
* `test` (Standard): deterministisch, ohne Netz. UTF-8-lesbare „Audio“-Daten gelten als bereits
  gesprochener Text (für Tests und Vorführung); echte Audiodaten liefern einen festen Beispielsatz.
* `whisper_lokal`: lokale Spracherkennung – Anbindung folgt mit der Entscheidung zum KI-Dienst (Phase 6).

Audio wird nie gespeichert und nie protokolliert: Es liegt nur im Speicher, bis der Adapter
den Text zurückgibt.
"""

from typing import Protocol

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert

BEISPIEL_TRANSKRIPT = (
    "War gerade bei Firma Beispiel Leuchten, kein Projekt, aber Tipp: Nachbarfirma Muster Logistik baut "
    "eine neue Halle, nächster Besuch im März."
)


class TranskriptionAdapter(Protocol):
    name: str

    def transkribieren(self, audio: bytes, mime_typ: str | None = None) -> str: ...


class TestTranskription:
    name = "test"

    def transkribieren(self, audio: bytes, mime_typ: str | None = None) -> str:
        try:
            text = audio.decode("utf-8").strip()
        except UnicodeDecodeError:
            return BEISPIEL_TRANSKRIPT
        if text and all(z.isprintable() or z.isspace() for z in text):
            return text
        return BEISPIEL_TRANSKRIPT


class WhisperLokal:
    name = "whisper_lokal"

    def transkribieren(self, audio: bytes, mime_typ: str | None = None) -> str:
        raise AdapterNichtKonfiguriert(
            "transkription",
            self.name,
            "Die Spracherkennung „Whisper lokal“ ist nicht konfiguriert. Die Anbindung folgt, sobald der "
            "KI-Dienst festgelegt ist (Phase 6). Bis dahin TRANSKRIPTION_ADAPTER=test verwenden.",
        )


def transkription_adapter() -> TranskriptionAdapter:
    wahl = (einstellungen().transkription_adapter or "test").strip().lower()
    if wahl == "test":
        return TestTranskription()
    if wahl in ("whisper_lokal", "whisper"):
        return WhisperLokal()
    raise AdapterNichtKonfiguriert(
        "transkription", wahl, f"Unbekannter Transkriptions-Adapter „{wahl}“ (erlaubt: test, whisper_lokal)."
    )
