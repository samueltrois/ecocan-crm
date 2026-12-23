"""Fiktive Testnutzer, je Rollenvorlage einer [R-01], und Beispiel-Felder [R-03] (docs/architektur.md 14.12).

Aufruf: python -m app.seed_test
Alle Namen sind ausgedacht. Passwort aus TEST_PASSWORT (Testwert, siehe .env.example).
Vorhandene Kürzel werden übersprungen (idempotent).
"""

import os
import sys

from sqlalchemy import select

from app.db import neue_sitzung
from app.modelle import Auswahlliste, Auswahlwert, Benutzer, FeldDefinition, Rollenvorlage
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


# [R-03] je ein eigenes Feld an Firma (Auswahl) und Projekt (Datum); Namen und Werte ausgedacht
BEISPIEL_LISTE = ("messe_kontakt", "Messe des Erstkontakts", [("lichtforum_sued", "Lichtforum Süd"), ("energietage_nord", "Energietage Nord")])
BEISPIEL_FELDER = [
    # objekt, code, bezeichnung, datentyp, auswahlliste
    ("firma", "messe_kontakt", "Messe des Erstkontakts", "auswahl", "messe_kontakt"),
    ("projekt", "foerderantrag_bis", "Förderantrag einreichen bis", "datum", None),
]


def beispiel_felder_anlegen() -> list[str]:
    """[R-03] Idempotent: legt nur an, was fehlt."""
    angelegt = []
    with neue_sitzung(kanal="job") as sitzung:
        code, bezeichnung, werte = BEISPIEL_LISTE
        if sitzung.get(Auswahlliste, code) is None:
            sitzung.add(Auswahlliste(code=code, bezeichnung=bezeichnung, erweiterbar=True, system=False))
            sitzung.flush()
            for i, (wcode, wname) in enumerate(werte, start=1):
                sitzung.add(Auswahlwert(liste=code, code=wcode, bezeichnung=wname, sortierung=i * 10))
            angelegt.append(f"auswahlliste:{code}")
        for objekt, fcode, fname, typ, liste in BEISPIEL_FELDER:
            vorhanden = sitzung.scalars(select(FeldDefinition).where(FeldDefinition.objekt == objekt, FeldDefinition.code == fcode)).first()
            if vorhanden is None:
                sitzung.add(FeldDefinition(objekt=objekt, code=fcode, bezeichnung=fname, datentyp=typ, auswahlliste=liste))
                angelegt.append(f"{objekt}.{fcode}")
        sitzung.commit()
    return angelegt


def main() -> int:
    passwort = os.environ.get("TEST_PASSWORT")
    if not passwort:
        print("TEST_PASSWORT ist nicht gesetzt (siehe .env.example).", file=sys.stderr)
        return 1
    angelegt = testnutzer_anlegen(passwort)
    angelegt += beispiel_felder_anlegen()
    print("Angelegt:", ", ".join(angelegt) if angelegt else "nichts (alle vorhanden)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
