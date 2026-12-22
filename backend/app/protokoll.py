"""Änderungsprotokoll [T-06].

Geschrieben wird ausschließlich per Datenbank-Trigger protokoll_schreiben()
(backend/schema.sql, Abschnitt 17/18). Die API sorgt nur dafür, dass je Transaktion
app.benutzer_id und app.kanal gesetzt sind (siehe app.db.kontext_setzen).

Kanäle: web (Browser-Sitzung), api (persönliches API-Token), mcp (MCP-Token),
job (Worker, Start-Admin), import (Excel-Import), integration (Telefonanlage, Website-Formular,
ohne Benutzer), abmeldung (Person meldet sich über den Link im Mailing ab, ohne Benutzer).
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

KANAELE = ("web", "api", "mcp", "job", "import", "integration", "abmeldung", "kunde")


def eintraege(sitzung: Session, tabelle: str, datensatz_id: int | str | None = None) -> list[dict[str, Any]]:
    """Protokolleinträge zu einer Tabelle (optional einem Datensatz), neueste zuerst."""
    sql = (
        "SELECT id, zeitpunkt, benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu "
        "FROM aenderungsprotokoll WHERE tabelle = :t"
    )
    werte: dict[str, Any] = {"t": tabelle}
    if datensatz_id is not None:
        sql += " AND datensatz_id = :d"
        werte["d"] = str(datensatz_id)
    sql += " ORDER BY id DESC"
    return [dict(z._mapping) for z in sitzung.execute(text(sql), werte)]


# [R-02] (Architektur 13.10) EK-Felder, die ohne preise.ek_sehen aus alt/neu entfernt werden. Gilt für jede Ausgabe
# des Protokolls (ein Lese-Endpunkt GET /protokoll ist noch nicht gebaut, siehe Architektur §5).
EK_FELDER_JE_TABELLE: dict[str, tuple[str, ...]] = {
    "bestellung": ("ek_netto",),
    "lieferung": ("ek_netto",),
}


def ohne_ek(eintrag: dict[str, Any], darf_ek: bool) -> dict[str, Any]:
    """Protokolleintrag für die Ausgabe: ohne preise.ek_sehen fehlen die EK-Felder in alt und neu ganz [R-02]."""
    felder = EK_FELDER_JE_TABELLE.get(eintrag.get("tabelle"), ())
    if darf_ek or not felder:
        return eintrag
    aus = dict(eintrag)
    for seite in ("alt", "neu"):
        if isinstance(aus.get(seite), dict):
            aus[seite] = {k: v for k, v in aus[seite].items() if k not in felder}
    return aus
