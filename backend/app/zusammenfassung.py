"""KI-Zusammenfassung von Gesprächen und Notizen für den Verlauf [K-15] [K-21].

Der Text wird vor dem KI-Adapter und die Antwort danach mit dem Datenschutz-Filter
(app/datenschutz.py, Art. 9 DSGVO) bereinigt. Gespeichert wird nur die bereinigte Kurzfassung in
verlaufseintrag.ki_zusammenfassung.
"""

from dataclasses import dataclass
from datetime import date

from app import datenschutz
from app.integrationen.ki import KiKontext, ki_adapter


@dataclass
class Kurzfassung:
    text: str | None
    entfernt: list[dict]


def zusammenfassen(text: str | None, heute: date) -> Kurzfassung:
    """Bereinigen -> KI-Adapter -> erneut bereinigen. Leerer Text -> None. Fehlt der Adapter:
    AdapterNichtKonfiguriert (die API antwortet 503 ki_nicht_konfiguriert)."""
    vorher = datenschutz.bereinigen(text or "")
    if not vorher.text.strip():
        return Kurzfassung(None, vorher.entfernt)
    roh = ki_adapter().zusammenfassen(vorher.text, KiKontext(heute=heute))
    # Zeilenweise bereinigen, damit die Aufzählung erhalten bleibt
    zeilen, entfernt = [], [vorher.entfernt]
    for zeile in (roh or "").splitlines():
        b = datenschutz.bereinigen(zeile)
        entfernt.append(b.entfernt)
        if b.text.strip() and b.text.strip() not in ("•", "-"):
            zeilen.append(b.text)
    return Kurzfassung("\n".join(zeilen) or None, datenschutz.entfernt_zusammenfuehren(*entfernt))
