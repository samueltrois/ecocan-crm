"""Hilfen für die Tests zu Block B [B-01] [B-02] [B-03] [P-18] (nur synthetische Testdaten) [T-07]."""

from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api

# R-02: diese Schlüssel dürfen ohne preise.ek_sehen in keiner Antwort zu Bestellungen stehen (Vertrag Block B)
EK_SCHLUESSEL_B = {"ek_netto", "marge_eur", "marge_pct", "ek_aufgeteilt", "anzahl_ohne_ek", "ek_gesamt", "ek_pct",
                   "marge_eur_pct", "marge_pct_punkte", "ek_einzel"}


def ek_schluessel(daten, pfad="") -> list[str]:
    gefunden = []
    if isinstance(daten, dict):
        for k, v in daten.items():
            if k in EK_SCHLUESSEL_B:
                gefunden.append(f"{pfad}.{k}")
            gefunden += ek_schluessel(v, f"{pfad}.{k}")
    elif isinstance(daten, list):
        for i, v in enumerate(daten):
            gefunden += ek_schluessel(v, f"{pfad}[{i}]")
    return gefunden


def sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        ergebnis = s.execute(text(befehl), p)
        try:
            wert = ergebnis.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            wert = None
        s.commit()
        return wert


def lieferant_anlegen(client, name: str = "Leuchten Lieferant Test AG") -> dict:
    return firma_anlegen(client, name, typen=["lieferant"])


def grunddaten(client) -> dict:
    """Kunde, Lieferant, Projekt (TVK verantwortlich, Kunde als Auftraggeber beteiligt)."""
    kunde = firma_anlegen(client, "Halle Nord Test GmbH")
    lieferant = lieferant_anlegen(client)
    projekt = projekt_anlegen_api(client, "Hallenbeleuchtung Test", firma_id=kunde["id"])
    return {"kunde": kunde, "lieferant": lieferant, "projekt": projekt}


def bestellung_daten(d: dict, **weitere) -> dict:
    daten = {"kunde_firma_id": d["kunde"]["id"], "lieferant_firma_id": d["lieferant"]["id"], "projekt_id": d["projekt"]["id"],
             "bestelldatum": "2026-12-22", "vk_netto": 18450.00, "ek_netto": 12900.00, "konditionen": "30 Tage netto"}
    daten.update(weitere)
    return {k: v for k, v in daten.items() if v is not ...}


def bestellung_anlegen(client, d: dict, kuerzel: str = "TVK", **weitere) -> dict:
    als(client, kuerzel)
    r = client.post(f"{API}/bestellungen", json=bestellung_daten(d, **weitere))
    assert r.status_code == 201, r.text
    return r.json()


def lieferung_anlegen(client, bestellung_id: int, **weitere) -> dict:
    daten = {"lieferdatum": "2027-01-10"}
    daten.update(weitere)
    r = client.post(f"{API}/bestellungen/{bestellung_id}/lieferungen", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


__all__ = ["API", "als", "benutzer_id", "firma_anlegen", "projekt_anlegen_api"]
