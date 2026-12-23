"""Hilfen für die Tests von Block R (nur synthetische Testdaten) [R-01] [R-02] [R-03] [T-06]."""

from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen, projekt_anlegen_api
from tests.hilfen_angebote import angebot_anlegen
from tests.hilfen_bestellungen import bestellung_anlegen, lieferant_anlegen

OBJEKTE = ("firma", "person", "beschaeftigung", "projekt", "angebot", "bestellung", "lead")


def sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        ergebnis = s.execute(text(befehl), p)
        try:
            wert = ergebnis.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            wert = None
        s.commit()
        return wert


def sieben_objekte(client) -> dict[str, int]:
    """Je ein Datensatz der sieben Objekte mit Zusatzfeldern, über die API angelegt (Ids je Objekt)."""
    kunde = firma_anlegen(client, "Zusatzfeld Kunde Test GmbH")
    lieferant = lieferant_anlegen(client, "Zusatzfeld Lieferant Test AG")
    als(client, "TID")
    r = client.post(f"{API}/personen", json={"nachname": "Feldmann", "vorname": "Uta", "beschaeftigung": {"firma_id": kunde["id"]}})
    assert r.status_code == 201, r.text
    person = r.json()
    projekt = projekt_anlegen_api(client, "Zusatzfeld Projekt Test", firma_id=kunde["id"])
    angebot = angebot_anlegen(client, kunde["id"])
    bestellung = bestellung_anlegen(client, {"kunde": kunde, "lieferant": lieferant, "projekt": projekt})
    als(client, "TVK")
    r = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Messe Kontakt Test KG"})
    assert r.status_code == 201, r.text
    return {
        "firma": kunde["id"], "person": person["id"], "beschaeftigung": person["beschaeftigungen"][0]["id"],
        "projekt": projekt["id"], "angebot": angebot["id"], "bestellung": bestellung["id"], "lead": r.json()["id"],
    }


def feld_api(client, objekt: str, code: str, datentyp: str = "text", status: int = 201, **weitere) -> dict:
    """Feld über POST /felddefinitionen anlegen (angemeldete Person braucht felder.verwalten)."""
    daten = {"objekt": objekt, "code": code, "bezeichnung": weitere.pop("bezeichnung", code.replace("_", " ").capitalize()),
             "datentyp": datentyp}
    daten.update(weitere)
    r = client.post(f"{API}/felddefinitionen", json=daten)
    assert r.status_code == status, r.text
    return r.json()


def felder_recht_geben(client, kuerzel: str = "TGF") -> None:
    """[R-03] felder.verwalten als Zusatzrecht vergeben (steht in keiner Vorlage)."""
    from tests.hilfen import als_admin, benutzer_id

    als_admin(client)
    bid = benutzer_id(kuerzel)
    vorhanden = client.get(f"{API}/benutzer/{bid}").json()["abweichungen"]
    abw = [a for a in vorhanden if a["recht_code"] != "felder.verwalten"] + [{"recht_code": "felder.verwalten", "erlaubt": True}]
    r = client.put(f"{API}/benutzer/{bid}/rechte", json={"abweichungen": abw})
    assert r.status_code == 200, r.text
