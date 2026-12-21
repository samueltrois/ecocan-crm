"""Auswahlwerte über ihren Code auflösen [R-03] [K-01] [K-08] [K-11] [K-12] [T-04].

Die API nimmt Codes entgegen (z. B. "angebot"), nicht IDs. So bleibt sie über Datenbanken
hinweg stabil, und ein falscher Wert gibt 422 statt eines Datenbankfehlers.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.fehler import ApiFehler
from app.modelle import Auswahlwert


def wert_id(sitzung: Session, liste: str, code: str | None, feld: str) -> int | None:
    """ID des aktiven Werts `code` der Liste `liste`; None bleibt None; unbekannt -> 422."""
    if code is None:
        return None
    wert = sitzung.scalars(
        select(Auswahlwert).where(Auswahlwert.liste == liste, Auswahlwert.code == code)
    ).first()
    if wert is None or not wert.aktiv:
        raise ApiFehler(
            422,
            "auswahlwert_unbekannt",
            "Dieser Wert ist in der Auswahlliste nicht vorhanden.",
            {"feld": feld, "liste": liste, "wert": code},
        )
    return wert.id


def werte_ids(sitzung: Session, liste: str, codes: list[str], feld: str) -> list[int]:
    return [wert_id(sitzung, liste, c, feld) for c in dict.fromkeys(codes)]  # Reihenfolge, ohne Doppelte


def wert_kurz(sitzung: Session, wert_id_: int | None) -> dict | None:
    """{code, bezeichnung} eines Auswahlwerts oder None."""
    if wert_id_ is None:
        return None
    w = sitzung.get(Auswahlwert, wert_id_)
    return {"code": w.code, "bezeichnung": w.bezeichnung} if w else None
