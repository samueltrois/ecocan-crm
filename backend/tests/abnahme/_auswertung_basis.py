"""Hilfen und Zahlenwelt der Abnahmetests Block W (nur erfundene Daten) [T-07] [W-01] bis [W-05] [K-06].

Die Erwartungswerte in den Tests sind von Hand gerechnet (Rechenweg im Kommentar), nicht aus dem Code übernommen.
"""

from sqlalchemy import text

from app.db import neue_sitzung
from tests.abnahme._basis import API, als, benutzer, neue_firma, projekt_neu
from tests.abnahme._bestellung_basis import beteiligen, bestellung, einstellung, kunde, lieferant  # noqa: F401
from tests.hilfen import als_admin

NAME = {"TVK": "Probst", "TEA": "Beispielmann"}


def sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        w = e.scalar() if e.returns_rows else None
        s.commit()
        return w


def auswertung(client, pfad: str, erwartet: int = 200, **p) -> dict:
    r = client.get(f"{API}/auswertungen/{pfad}", params=p)
    assert r.status_code == erwartet, (pfad, p, r.status_code, r.text)
    return r.json()


def felder(zeile: dict, *namen: str) -> tuple:
    return tuple(zeile[n] for n in namen)


def rechnung(client, art: str, nummer: str, firma_id: int, datum: str, betrag: float, **weitere) -> int:
    als(client, "TID")
    r = client.post(f"{API}/rechnungen", json={"art": art, "nummer": nummer, "firma_id": firma_id, "rechnungsdatum": datum,
                                              "betrag_netto": betrag, **weitere})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def provisionen(client, projekt_id: int, zeilen: list[dict]) -> None:
    als(client, "TGF")
    voll = [{"benutzer_id": None, "partner_firma_id": None, **z} for z in zeilen]
    r = client.put(f"{API}/projekte/{projekt_id}/provisionen", json={"provisionen": voll})
    assert r.status_code == 200, r.text


def team(client, name: str, *kuerzel: str) -> int:
    als_admin(client)
    r = client.post(f"{API}/teams", json={"name": name})
    assert r.status_code == 201, r.text
    for k in kuerzel:
        assert client.patch(f"{API}/benutzer/{benutzer(k)}", json={"team_id": r.json()["id"]}).status_code == 200
    return r.json()["id"]


def soll(client, gj: int, monate: dict[str, float | None], erwartet: int = 200, kuerzel: str = "TGF", **einheit):
    als(client, kuerzel)
    r = client.put(f"{API}/soll-werte", json={"gj": gj, **einheit, "monate": [{"monat": m, "betrag": b} for m, b in monate.items()]})
    assert r.status_code == erwartet, r.text
    return r.json()


def konzern(client, name: str, *firmen: dict) -> int:
    als(client, "TID")
    r = client.post(f"{API}/konzerne", json={"name": name})
    assert r.status_code == 201, r.text
    for f in firmen:
        assert client.patch(f"{API}/firmen/{f['id']}", json={"konzern_id": r.json()["id"]}).status_code == 200
    return r.json()["id"]


def welt(client) -> dict:
    """Geschäftsjahr 2026 (1.7.2026–30.6.2027) mit Vorjahr.

    Kunden: KA und KB im Konzern, KC ohne Konzern. Lieferanten L1, L2. Verkäufer TVK und TEA (Team Nord).

    Bestellungen (VK / EK):                              Rechnungen:
      10.07. KA L1 TVK 10000 / 7000                        05.08. AR1 KA Projekt P1 100,01  (Provision TVK 60 / TEA 40)
      20.08. KB L1 TVK 20000 / 15000                       10.09. AR2 KB Projekt P2 1000    (Provision TEA 70 / Partner 30)
      05.09. KC L2 TEA  5000 / ohne EK                     01.10. AR3 KC Projekt P3 2000    (Verantwortlich TEA)
      01.10. KC L1 TVK 99999 storniert                     05.11. GS3 KC Projekt P3 -500    (Gutschrift)
      02.10. KC L2 –    1000 / 400 (ohne Verkäufer)        10.10. AR4 KA ohne Projekt 3000, Bestellung 10.07. (TVK, L1)
      10.11. KA L2 TEA  8000 / 6000                        10.11. AR5 KC 400 ohne Projekt und Bestellung
      20.11. KB L1 TVK  4000 / 3000                        Eingang: 01.08. L1 P1 40; 11.10. L1 Bestellung 10.07. 1200;
    Vorjahr: 15.07.25 KA TVK 9000, 12.11.25 KB TEA 6000,            12.10. L2 250 ohne Bezug
      20.11.25 KB TVK 7000, 01.03.26 KC TVK 11000          Vorjahr: 10.08.25 KA 800
    """
    ka, kb, kc = (kunde(client, n) for n in ("Sonnwend Werk Alpha GmbH", "Birkenhof Logistik KG", "Ziegelau Druckerei OG"))
    l1, l2 = lieferant(client, "Lumenta Leuchten AG"), lieferant(client, "Kabelquelle Nord GmbH")
    partner = neue_firma(client, "Partnerbüro Quendel")
    kz = konzern(client, "Holding Abnahme Morgenrot", ka, kb)
    nord = team(client, "Team Nord", "TVK", "TEA")
    tvk, tea = benutzer("TVK"), benutzer("TEA")

    def b(k, lief, vk, datum, verk, ek=None):
        extra = {} if ek is None else {"ek_netto": ek}
        return bestellung(client, k["id"], lief["id"], vk=vk, kuerzel="TGF", bestelldatum=datum, verkaeufer_id=verk, **extra)["id"]

    b1 = b(ka, l1, 10000, "2026-07-10", tvk, 7000)
    b(kb, l1, 20000, "2026-08-20", tvk, 15000)
    b(kc, l2, 5000, "2026-09-05", tea)
    storno = b(kc, l1, 99999, "2026-10-01", tvk, 1)
    r = client.post(f"{API}/bestellungen/{storno}/stornieren", json={"grund": "Kunde hat abgesagt"})
    assert r.status_code == 200, r.text
    ohne = b(kc, l2, 1000, "2026-10-02", tvk, 400)
    sql("UPDATE bestellung SET verkaeufer_id = NULL WHERE id = :i", i=ohne)   # Altbestand ohne Verkäufer (Import)
    b(ka, l2, 8000, "2026-11-10", tea, 6000)
    b(kb, l1, 4000, "2026-11-20", tvk, 3000)
    b(ka, l1, 9000, "2025-07-15", tvk, 5000)
    b(kb, l1, 6000, "2025-11-12", tea, 5000)
    b(kb, l1, 7000, "2025-11-20", tvk, 5000)
    b(kc, l1, 11000, "2026-03-01", tvk, 5000)

    p1 = projekt_neu(client, "Projekt Eins")["id"]
    p2 = projekt_neu(client, "Projekt Zwei")["id"]
    p3 = projekt_neu(client, "Projekt Drei", verantwortlich="TEA")["id"]
    for p, f in ((p1, ka), (p2, kb), (p3, kc)):
        beteiligen(client, p, [(f["id"], "auftraggeber")], kuerzel="TGF")
    provisionen(client, p1, [{"benutzer_id": tvk, "anteil_pct": 60}, {"benutzer_id": tea, "anteil_pct": 40}])
    provisionen(client, p2, [{"benutzer_id": tea, "anteil_pct": 70}, {"partner_firma_id": partner["id"], "anteil_pct": 30}])
    rechnung(client, "ausgang", "AR1", ka["id"], "2026-08-05", 100.01, projekt_id=p1)
    rechnung(client, "ausgang", "AR2", kb["id"], "2026-09-10", 1000, projekt_id=p2)
    rechnung(client, "ausgang", "AR3", kc["id"], "2026-10-01", 2000, projekt_id=p3)
    rechnung(client, "ausgang", "GS3", kc["id"], "2026-11-05", -500, projekt_id=p3)
    rechnung(client, "ausgang", "AR4", ka["id"], "2026-10-10", 3000, bestellung_id=b1)
    rechnung(client, "ausgang", "AR5", kc["id"], "2026-11-10", 400)
    rechnung(client, "ausgang", "AR0", ka["id"], "2025-08-10", 800)
    rechnung(client, "eingang", "ER1", l1["id"], "2026-08-01", 40, projekt_id=p1)
    rechnung(client, "eingang", "ER2", l1["id"], "2026-10-11", 1200, bestellung_id=b1)
    rechnung(client, "eingang", "ER3", l2["id"], "2026-10-12", 250)
    return {"ka": ka, "kb": kb, "kc": kc, "l1": l1, "l2": l2, "partner": partner, "konzern": kz, "team": nord, "p1": p1, "p2": p2, "p3": p3}
