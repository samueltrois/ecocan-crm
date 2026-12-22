"""EK-Schutz und MCP für Block B [R-02] [T-08] [B-01] [B-02] [B-03] [T-06] (Architektur 13.10, 13.12).

Nur synthetische Testdaten.
"""

import pytest

from app.db import neue_sitzung
from app.protokoll import eintraege, ohne_ek
from tests.hilfen import API, als, recht_entziehen
from tests.hilfen_bestellungen import bestellung_anlegen, ek_schluessel, grunddaten, lieferung_anlegen
from tests.test_t08_mcp import mcp, mcp_token, werkzeug  # noqa: F401 – Fixture

pytestmark = [pytest.mark.anforderung("R-02"), pytest.mark.anforderung("B-01")]


def _daten(client) -> dict:
    d = grunddaten(client)
    b = bestellung_anlegen(client, d, vk_netto=10000, ek_netto=7000)
    l = lieferung_anlegen(client, b["id"], vk_netto=4000, ek_netto=2800)
    return {**d, "bestellung": b, "lieferung": l}


def test_r02_b01_ohne_ek_recht_fehlen_ek_und_marge_ueberall(client, testnutzer):
    x = _daten(client)
    b, l = x["bestellung"], x["lieferung"]
    # mit Recht vorhanden
    det = client.get(f"{API}/bestellungen/{b['id']}").json()
    assert det["ek_netto"] == 7000.0 and det["marge_eur"] == 3000.0 and det["ek_aufgeteilt"] == 2800.0
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    antworten = {
        "liste": client.get(f"{API}/bestellungen").json(),
        "liste_projekt": client.get(f"{API}/bestellungen", params={"projekt_id": x["projekt"]["id"]}).json(),
        "detail": client.get(f"{API}/bestellungen/{b['id']}").json(),
        "lieferungen_bestellung": client.get(f"{API}/bestellungen/{b['id']}/lieferungen").json(),
        "lieferungen": client.get(f"{API}/lieferungen").json(),
        "lieferung": client.get(f"{API}/lieferungen/{l['id']}").json(),
        "vergleich": client.get(f"{API}/bestellungen/vergleich", params={"gj": 2026, "stichtag": "2026-12-31"}).json(),
    }
    for name, daten in antworten.items():
        assert ek_schluessel(daten) == [], name
    assert antworten["liste"]["gesamt"] == 1 and antworten["detail"]["vk_netto"] == 10000.0
    assert antworten["vergleich"]["aktuell"]["vk_netto"] == 10000.0 and antworten["vergleich"]["monate"]
    assert antworten["detail"]["projektwerte"] and antworten["lieferung"]["vk_netto"] == 4000.0
    # Sortierung nach EK/Marge: 403
    for s in ("-marge_eur", "-marge_pct", "ek_netto"):
        r = client.get(f"{API}/bestellungen", params={"sortierung": s})
        assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig", s
    # Eingabe ek_netto: 403 (Bestellung, Lieferung)
    r = client.post(f"{API}/bestellungen", json={"kunde_firma_id": x["kunde"]["id"], "lieferant_firma_id": x["lieferant"]["id"],
                                                 "vk_netto": 1, "ek_netto": 1})
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    assert client.patch(f"{API}/bestellungen/{b['id']}", json={"ek_netto": None}).status_code == 403
    assert client.post(f"{API}/bestellungen/{b['id']}/lieferungen", json={"lieferdatum": "2027-02-01", "ek_netto": 1}).status_code == 403
    assert client.patch(f"{API}/lieferungen/{l['id']}", json={"ek_netto": 1}).status_code == 403
    # PATCH lässt den verborgenen EK unverändert
    r = client.patch(f"{API}/bestellungen/{b['id']}", json={"vk_netto": 9000})
    assert r.status_code == 200 and ek_schluessel(r.json()) == []
    als(client, "TGF")
    assert client.get(f"{API}/bestellungen/{b['id']}").json()["ek_netto"] == 7000.0
    # [T-06] Protokoll: ek_netto fehlt in alt/neu ohne Recht (Hilfe für jede Ausgabe des Protokolls)
    with neue_sitzung() as s:
        for tabelle, id_ in (("bestellung", b["id"]), ("lieferung", l["id"])):
            for e in eintraege(s, tabelle, id_):
                gefiltert = ohne_ek(e, darf_ek=False)
                for seite in ("alt", "neu"):
                    assert "ek_netto" not in (gefiltert[seite] or {})
                assert "ek_netto" in (ohne_ek(e, darf_ek=True)["neu"] or e["alt"])


def test_r02_b02_anteil_zu_hoch_beim_ek_ohne_betraege(client, testnutzer):
    from app import bestellung_dienst as bd
    from app.fehler import ApiFehler

    x = _daten(client)
    with neue_sitzung() as s:
        b = s.get(bd.Bestellung, x["bestellung"]["id"])

        class OhneEk:
            def hat(self, _):
                return False

        with pytest.raises(ApiFehler) as f:
            bd.anteile_pruefen(s, OhneEk(), b, b.vk_netto, b.ek_netto, {"ek_netto": 5000})
    assert f.value.code == "anteil_zu_hoch" and f.value.details == {"feld": "ek_netto"}


@pytest.mark.anforderung("T-08")
@pytest.mark.anforderung("B-03")
def test_t08_b01_b03_mcp_lesen_mit_rechten_des_nutzers_schreiben_403(client, testnutzer, mcp):  # noqa: F811
    x = _daten(client)
    b = x["bestellung"]
    token = mcp_token(client, "TVK")
    fehler, daten = werkzeug(mcp, token, "bestellungen_suchen", {"text": b["nummer"]})
    assert not fehler and daten["gesamt"] == 1 and daten["treffer"][0]["ek_netto"] == 7000.0
    fehler, daten = werkzeug(mcp, token, "bestellung_lesen", {"bestellung_id": b["id"]})
    assert not fehler and daten["lieferungen"][0]["garantie_bis"] == "2029-01-10" and daten["marge_eur"] == 3000.0
    fehler, daten = werkzeug(mcp, token, "bestellungen_vergleich", {"gj": 2026})
    assert not fehler and daten["aktuell"]["anzahl"] == 1
    # schreibende Endpunkte des Blocks mit MCP-Token: 403 mcp_nur_ueber_entwurf
    h = {"Authorization": f"Bearer {token}"}
    versuche = [
        ("POST", "/bestellungen", {"kunde_firma_id": x["kunde"]["id"], "lieferant_firma_id": x["lieferant"]["id"], "vk_netto": 1}),
        ("PATCH", f"/bestellungen/{b['id']}", {"notiz": "x"}),
        ("POST", f"/bestellungen/{b['id']}/stornieren", {"grund": "x"}),
        ("POST", f"/bestellungen/{b['id']}/lieferungen", {"lieferdatum": "2027-02-01"}),
        ("PATCH", f"/lieferungen/{x['lieferung']['id']}", {"umfang": "x"}),
        ("DELETE", f"/lieferungen/{x['lieferung']['id']}", None),
    ]
    for methode, pfad, body in versuche:
        r = client.request(methode, f"{API}{pfad}", json=body, headers=h)
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf", pfad
    # ohne preise.ek_sehen: keine EK-Felder über MCP
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    token = mcp_token(client, "TVK")
    for name, arg in (("bestellungen_suchen", {}), ("bestellung_lesen", {"bestellung_id": b["id"]}), ("bestellungen_vergleich", {})):
        fehler, daten = werkzeug(mcp, token, name, arg)
        assert not fehler and ek_schluessel(daten) == [], name
