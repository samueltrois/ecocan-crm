"""Hilfen der Abnahmetests Block B (nur synthetische Daten) [T-07] [B-01] [B-02] [B-03] [P-18].

Alles läuft über die REST-API aus backend/API-VERTRAG.md, Abschnitt „# Block B“. Ausnahmen (Job-Funktion
`fristen_erinnern`, Protokoll direkt aus der Datenbank) stehen in docs/abnahme-block-b.md.
"""

from tests.abnahme._basis import API, als, benutzer, fehlercode, neue_firma  # noqa: F401
from tests.hilfen import als_admin  # noqa: F401


def lieferant(client, name: str) -> dict:
    """Firma mit Typ lieferant (als Innendienst)."""
    return neue_firma(client, name, typen=["lieferant"])


def kunde(client, name: str, **weitere) -> dict:
    weitere.setdefault("typen", ["kunde"])
    return neue_firma(client, name, **weitere)


def bestellung(client, kunde_id: int | None, lieferant_id: int, vk: float | None = 1000.0, kuerzel: str = "TVK",
               erwartet: int = 201, **weitere) -> dict:
    als(client, kuerzel)
    daten = {"lieferant_firma_id": lieferant_id}
    if kunde_id is not None:
        daten["kunde_firma_id"] = kunde_id
    if vk is not None:
        daten["vk_netto"] = vk
    daten.update(weitere)
    r = client.post(f"{API}/bestellungen", json=daten)
    assert r.status_code == erwartet, r.text
    return r.json()


def lieferung(client, bestellung_id: int, lieferdatum: str, erwartet: int = 201, **weitere) -> dict:
    daten = {"lieferdatum": lieferdatum}
    daten.update(weitere)
    r = client.post(f"{API}/bestellungen/{bestellung_id}/lieferungen", json=daten)
    assert r.status_code == erwartet, r.text
    return r.json()


def lesen(client, bestellung_id: int) -> dict:
    r = client.get(f"{API}/bestellungen/{bestellung_id}")
    assert r.status_code == 200, r.text
    return r.json()


def liste(client, **filter) -> list[dict]:
    filter.setdefault("pro_seite", 200)
    r = client.get(f"{API}/bestellungen", params=filter)
    assert r.status_code == 200, r.text
    return r.json()["eintraege"]


def vergleich(client, **filter) -> dict:
    r = client.get(f"{API}/bestellungen/vergleich", params=filter)
    assert r.status_code == 200, r.text
    return r.json()


def beteiligen(client, projekt_id: int, beteiligte: list[tuple[int, str]], kuerzel: str = "TVK") -> None:
    """Beteiligte eines Projekts setzen (ersetzt die Liste) [P-01]."""
    als(client, kuerzel)
    r = client.put(f"{API}/projekte/{projekt_id}/beteiligte",
                   json={"beteiligte": [{"firma_id": f, "rolle": rolle} for f, rolle in beteiligte]})
    assert r.status_code == 200, r.text


def einstellung(client, schluessel: str, wert, erwartet: int = 200):
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/{schluessel}", json={"wert": wert})
    assert r.status_code == erwartet, r.text
    return r


def nie_500(r) -> None:
    assert r.status_code < 500, (r.status_code, r.text)
