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


def auswertung_beispiele_anlegen() -> list[str]:
    """[W-01] [W-02] [K-06] Vorführdaten für Auswertungen (erfundene Namen): zwei Teams, Soll für das laufende GJ,
    ein Konzern mit zwei Gesellschaften, Bestellungen in diesem und im Vorjahr, Rechnungen mit Gutschrift.
    Idempotent über den Teamnamen „Team Beispiel Nord“; setzt die Testnutzer voraus."""
    from datetime import date, timedelta

    from sqlalchemy import text

    with neue_sitzung(kanal="job") as s:
        if s.execute(text("SELECT 1 FROM team WHERE name = 'Team Beispiel Nord'")).first():
            return []
        if s.execute(text("SELECT count(*) FROM benutzer WHERE kuerzel IN ('TVK', 'TEA')")).scalar() < 2:
            return []
        heute = s.execute(text("SELECT current_date")).scalar()
        gj = heute.year if heute.month >= 7 else heute.year - 1

        def eins(sql: str, **p):
            return s.execute(text(sql), p).scalar()

        nord = eins("INSERT INTO team (name) VALUES ('Team Beispiel Nord') RETURNING id")
        eins("INSERT INTO team (name) VALUES ('Team Beispiel Süd') RETURNING id")
        s.execute(text("UPDATE benutzer SET team_id = :t WHERE kuerzel IN ('TVK', 'TEA')"), {"t": nord})
        status = "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1)"
        konzern = eins("INSERT INTO konzern (name) VALUES ('Beispiel Sonnenschein Holding') RETURNING id")
        firmen = {}
        for schl, name, k in (("k1", "Beispiel Sonnenschein Wien GmbH", konzern), ("k2", "Beispiel Sonnenschein Linz GmbH", konzern),
                              ("k3", "Beispiel Mondlicht KG", None), ("l", "Beispiel Leuchtenhandel AG", None)):
            firmen[schl] = eins(f"INSERT INTO firma (name, status_id, naechster_kontakt, konzern_id) VALUES (:n, {status}, current_date, :k) "
                                "RETURNING id", n=name, k=k)
        nr = 900
        for jahr in (gj - 1, gj):
            for i, (kunde, vk, ek, wer) in enumerate((("k1", 12000, 8400, "TVK"), ("k2", 8000, None, "TEA"), ("k3", 5000, 3500, "TVK"))):
                nr += 1
                tag = date(jahr, 7, 15) + timedelta(days=40 * i)
                if tag > heute:
                    tag = heute
                b = eins("INSERT INTO bestellung (nummer, kunde_firma_id, lieferant_firma_id, bestelldatum, vk_netto, ek_netto, verkaeufer_id) "
                         "VALUES (:nr, :k, :l, :d, :vk, :ek, (SELECT id FROM benutzer WHERE kuerzel = :w)) RETURNING id",
                         nr=f"B-{tag.year}-{nr}", k=firmen[kunde], l=firmen["l"], d=tag, vk=vk, ek=ek, w=wer)
                if jahr == gj:
                    eins("INSERT INTO rechnung (art, nummer, firma_id, bestellung_id, rechnungsdatum, betrag_netto) "
                         "VALUES ('ausgang', :nr, :f, :b, :d, :betrag) RETURNING id", nr=f"BSP-{nr}", f=firmen[kunde], b=b, d=tag, betrag=vk)
        eins("INSERT INTO rechnung (art, nummer, firma_id, rechnungsdatum, betrag_netto) VALUES ('ausgang', 'BSP-GS-1', :f, :d, -500) "
             "RETURNING id", f=firmen["k1"], d=heute)
        for m in (7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6):
            s.execute(text("INSERT INTO soll_wert (geschaeftsjahr, monat, betrag) VALUES (:g, :m, 5000)"), {"g": gj, "m": m})
            s.execute(text("INSERT INTO soll_wert (geschaeftsjahr, monat, benutzer_id, betrag) VALUES (:g, :m, "
                           "(SELECT id FROM benutzer WHERE kuerzel = 'TVK'), 3000)"), {"g": gj, "m": m})
        s.commit()
    return ["auswertung:beispiele"]


def main() -> int:
    passwort = os.environ.get("TEST_PASSWORT")
    if not passwort:
        print("TEST_PASSWORT ist nicht gesetzt (siehe .env.example).", file=sys.stderr)
        return 1
    angelegt = testnutzer_anlegen(passwort)
    angelegt += beispiel_felder_anlegen()
    angelegt += auswertung_beispiele_anlegen()
    print("Angelegt:", ", ".join(angelegt) if angelegt else "nichts (alle vorhanden)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
