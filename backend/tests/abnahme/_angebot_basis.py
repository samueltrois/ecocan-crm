"""Hilfen der Abnahmetests Block A (nur synthetische Daten) [T-07] [A-01] bis [A-08].

Alles läuft über die REST-API aus backend/API-VERTRAG.md, Abschnitt Block A. Ausnahmen (Mail-Testadapter,
Job-Funktion) stehen in docs/abnahme-block-a.md unter „Gelesen außerhalb von Vertrag und Anforderungen“.
"""

import re

from app.integrationen.mailversand import TestVersand
from tests.abnahme._basis import API, als, benutzer, neue_firma, tag  # noqa: F401
from tests.hilfen import als_admin  # noqa: F401


def gruppe(client, code: str, name: str, direkt: float | None, elektriker: float | None) -> int:
    """Produktgruppe mit Standardfaktoren je Vertriebsweg anlegen (als GF: einstellungen.verwalten + preise.ek_sehen)."""
    als(client, "TGF")
    r = client.post(f"{API}/produktgruppen", json={"code": code, "name": name})
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    faktoren = []
    if direkt is not None:
        faktoren.append({"vertriebsweg": "direkt", "faktor": direkt})
    if elektriker is not None:
        faktoren.append({"vertriebsweg": "elektriker", "faktor": elektriker})
    if faktoren:
        r = client.put(f"{API}/produktgruppen/{gid}/faktoren", json=faktoren)
        assert r.status_code == 200, r.text
    return gid


def kunde(client, name: str, email: str | None = "einkauf@kunde.example", **weitere) -> tuple[dict, int]:
    """Firma (als Innendienst) mit einem Ansprechpartner; liefert (firma, beschaeftigung_id)."""
    f = neue_firma(client, name, **weitere)
    als(client, "TID")
    r = client.post(
        f"{API}/personen",
        json={"anrede": "Frau", "vorname": "Maria", "nachname": "Beispiel",
              "beschaeftigung": {"firma_id": f["id"], "funktion": "Einkauf", "email": email}},
    )
    assert r.status_code == 201, r.text
    return f, r.json()["beschaeftigungen"][0]["id"]


def angebot(client, firma_id: int, kuerzel: str = "TVK", **weitere) -> dict:
    als(client, kuerzel)
    daten = {"firma_id": firma_id}
    if "projekt_id" not in weitere:
        daten["vertriebsweg"] = "direkt"
    daten.update(weitere)
    r = client.post(f"{API}/angebote", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def positionen(client, angebot_id: int, liste: list[dict], erwartet: int = 200):
    r = client.put(f"{API}/angebote/{angebot_id}/positionen", json={"positionen": liste})
    assert r.status_code == erwartet, r.text
    return r.json()


def lesen(client, angebot_id: int) -> dict:
    r = client.get(f"{API}/angebote/{angebot_id}")
    assert r.status_code == 200, r.text
    return r.json()


def pos(text: str, menge=1, ek=None, vk=None, faktor=None, gruppe_code=None, einheit="Stk", **weitere) -> dict:
    p = {"text": text, "menge": menge, "einheit": einheit}
    if ek is not None:
        p["ek_einzel"] = ek
    if vk is not None:
        p["vk_einzel"] = vk
    if faktor is not None:
        p["faktor"] = faktor
    if gruppe_code is not None:
        p["produktgruppe"] = gruppe_code
    p.update(weitere)
    return p


def gesendet() -> list:
    """Vom Mail-Testadapter (MAIL_ADAPTER=test) gemerkte Nachrichten."""
    return list(TestVersand.GESENDET)


def gesendet_leeren() -> None:
    TestVersand.GESENDET.clear()


def versenden(client, angebot_id: int, erwartet: int = 200, **daten):
    r = client.post(f"{API}/angebote/{angebot_id}/versenden", json=daten)
    assert r.status_code == erwartet, r.text
    return r


def exportieren(client, angebot_id: int, erwartet: int = 200, **daten):
    r = client.post(f"{API}/angebote/{angebot_id}/export", json=daten)
    assert r.status_code == erwartet, r.text
    return r


def pixel_token(html: str) -> str:
    m = re.search(r"/api/v1/t/([0-9a-fA-F-]{36})\.gif", html or "")
    assert m, f"kein Öffnungspixel im HTML-Teil: {html!r}"
    return m.group(1)


def annahme_token(text: str) -> str:
    m = re.search(r"/annahme/([0-9a-fA-F-]{36})", text or "")
    assert m, f"kein Annahme-Link im Text: {text!r}"
    return m.group(1)


def einstellung(client, schluessel: str, wert, erwartet: int = 200):
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/{schluessel}", json={"wert": wert})
    assert r.status_code == erwartet, r.text
    return r


def code(r) -> str | None:
    try:
        return r.json().get("code")
    except Exception:
        return None
