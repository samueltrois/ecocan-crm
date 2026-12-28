"""[T-03] [K-09] Nur für die Vorführung: überfällige „nächste Kontakte“ auf heute setzen.

Läuft bei jedem Start der Vorführ-Installation (start-api.sh, nur mit DEMO_DATEN=1), damit „Heute anrufen“
auch Tage nach dem Anlegen der Beispieldaten aktuell aussieht. Künftige Termine bleiben unverändert.
Ohne DEMO_DATEN=1 bricht das Skript ab: Echte Wiedervorlagen dürfen nie verschoben werden.
"""

import os
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import neue_sitzung


def anrufe_auf_heute(sitzung: Session) -> int:
    ergebnis = sitzung.execute(text(
        "UPDATE firma SET naechster_kontakt = current_date WHERE aktiv AND naechster_kontakt < current_date"))
    return ergebnis.rowcount


def main() -> int:
    if os.environ.get("DEMO_DATEN") != "1":
        print("Abbruch: nur für die Vorführung (DEMO_DATEN=1).", file=sys.stderr)
        return 1
    with neue_sitzung(kanal="job") as sitzung:
        anzahl = anrufe_auf_heute(sitzung)
        sitzung.commit()
    print(f"Heute anrufen: {anzahl} überfällige Kontakte auf heute gesetzt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
