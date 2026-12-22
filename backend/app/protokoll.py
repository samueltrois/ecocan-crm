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
