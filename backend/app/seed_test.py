"""Fiktive Testnutzer, je Rollenvorlage einer [R-01].

Aufruf: python -m app.seed_test
Alle Namen sind ausgedacht. Passwort aus TEST_PASSWORT (Testwert, siehe .env.example).
Vorhandene Kürzel werden übersprungen (idempotent).
"""

import os
import sys

from sqlalchemy import select

from app.db import neue_sitzung
from app.modelle import Benutzer, Rollenvorlage
from app.sicherheit import passwort_hashen

TESTNUTZER = [
    # kuerzel, vorname, nachname, email, rollenvorlage, ist_verkaeufer
    ("TGF", "Greta", "Testfeld", "gf.test@ecocan.example", "geschaeftsfuehrung", False),
    ("TVK", "Viktor", "Probst", "verkauf.test@ecocan.example", "verkauf", True),
    ("TID", "Ida", "Musterlein", "innendienst.test@ecocan.example", "innendienst", False),
    ("TEA", "Emil", "Beispielmann", "akquise.test@ecocan.example", "externe_akquise", True),
]


def testnutzer_anlegen(passwort: str) -> list[str]:
    angelegt = []
    with neue_sitzung(kanal="job") as sitzung:
        vorlagen = {v.code: v.id for v in sitzung.scalars(select(Rollenvorlage))}
        for kuerzel, vorname, nachname, email, vorlage, verkaeufer in TESTNUTZER:
            if sitzung.scalars(select(Benutzer).where(Benutzer.kuerzel == kuerzel)).first():
                continue
            sitzung.add(
                Benutzer(
                    kuerzel=kuerzel,
                    vorname=vorname,
                    nachname=nachname,
                    email=email,
                    passwort_hash=passwort_hashen(passwort),
                    rollenvorlage_id=vorlagen[vorlage],
                    ist_verkaeufer=verkaeufer,
                    aktiv=True,
                )
            )
            angelegt.append(kuerzel)
        sitzung.commit()
    return angelegt


def main() -> int:
    passwort = os.environ.get("TEST_PASSWORT")
    if not passwort:
        print("TEST_PASSWORT ist nicht gesetzt (siehe .env.example).", file=sys.stderr)
        return 1
    angelegt = testnutzer_anlegen(passwort)
    print("Angelegt:", ", ".join(angelegt) if angelegt else "nichts (alle vorhanden)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
