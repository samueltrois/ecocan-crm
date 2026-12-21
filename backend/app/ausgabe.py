"""Kleine Ausgabe-Hilfen für mehrere Router."""

from sqlalchemy.orm import Session

from app.modelle import Benutzer
from app.schemas_firmen import BenutzerKurz


def benutzer_kurz(sitzung: Session, benutzer_id: int | None) -> BenutzerKurz | None:
    if benutzer_id is None:
        return None
    b = sitzung.get(Benutzer, benutzer_id)
    return BenutzerKurz(id=b.id, kuerzel=b.kuerzel, name=b.name) if b else None


def personenname(anrede_titel_vor_nach: tuple) -> str:
    """'Dr. Anna Beispiel' aus (titel, vorname, nachname)."""
    return " ".join(t for t in anrede_titel_vor_nach if t).strip()
