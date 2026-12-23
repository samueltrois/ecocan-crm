"""Ähnliche frühere Positionen [A-04] und Duplizieren mit Stückzahl [A-05] [R-02] (Architektur 12.7, 12.10).

Nur synthetische Testdaten.
"""

import pytest

from tests.hilfen import API, als, feld_anlegen, firma_anlegen, projekt_anlegen_api, recht_entziehen
from tests.hilfen_angebote import (
    angebot_anlegen,
    als_versendet,
    artikel_anlegen,
    ek_schluessel_in,
    grunddaten,
    pos,
    positionen,
    rechte_entziehen,
    sql,
)

# ---------------------------------------------------------------- A-04


@pytest.mark.anforderung("A-04")
def test_a04_gleicher_artikel_zuerst_dann_aehnlicher_text(client, testnutzer):
    d = grunddaten(client)
    art = artikel_anlegen("Hallenleuchte 150 W", ek=80, gruppe="leuchten")
    alt = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, alt["id"], [
        pos("LED-Panel 60x60 4000 K", 12, ek_einzel=84.5, produktgruppe="leuchten"),
        pos("Ganz anderer Text", 3, artikel_id=art),
        pos("Montagepauschale", 1, vk_einzel=300),
    ])
    neu = angebot_anlegen(client, d["firma"]["id"])
    als(client, "TVK")
    r = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "LED Panel 60x60", "artikel_id": art, "ohne_angebot_id": neu["id"]})
    assert r.status_code == 200, r.text
    treffer = r.json()
    assert [t["text"] for t in treffer] == ["Ganz anderer Text", "LED-Panel 60x60 4000 K"]
    assert treffer[0]["gleicher_artikel"] is True and treffer[1]["gleicher_artikel"] is False
    t = treffer[1]
    assert (t["vk_einzel"], t["ek_einzel"], t["faktor"], t["marge_pct"], t["menge"]) == (122.53, 84.5, 1.45, 31.04, 12.0)
    assert t["angebot"]["nummer"] == alt["nummer"] and t["firma"]["name"] == "Angebot Kunde GmbH" and t["aehnlichkeit"] >= 0.3
    # das aktuelle Angebot wird ausgeschlossen, stornierte zählen nicht
    r = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "LED Panel", "ohne_angebot_id": alt["id"]})
    assert r.json() == []
    client.patch(f"{API}/angebote/{alt['id']}", json={"status": "storniert"})
    assert client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "LED Panel"}).json() == []
    assert client.get(f"{API}/angebotspositionen/aehnliche").status_code == 422


@pytest.mark.anforderung("A-04")
@pytest.mark.anforderung("R-02")
def test_a04_r02_nur_sichtbare_firmen_und_ohne_ek_recht_nur_vk(client, testnutzer):
    d = grunddaten(client)
    eigene = firma_anlegen(client, "Eigene Firma GmbH")
    sql("UPDATE firma SET betreuer_id = (SELECT id FROM benutzer WHERE kuerzel = 'TVK') WHERE id = :f", f=eigene["id"])
    fremd = angebot_anlegen(client, d["firma"]["id"], kuerzel="TID")
    positionen(client, fremd["id"], [pos("LED-Panel 60x60 fremd", 5, vk_einzel=99, rabatt_pct=10)])
    eigen = angebot_anlegen(client, eigene["id"], kuerzel="TID")
    positionen(client, eigen["id"], [pos("LED-Panel 60x60 eigen", 5, ek_einzel=50, vk_einzel=90, rabatt_pct=10)])
    rechte_entziehen(client, "TVK", "firma.lesen_alle", "preise.ek_sehen")
    als(client, "TVK")
    treffer = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "LED-Panel 60x60"}).json()
    assert [t["text"] for t in treffer] == ["LED-Panel 60x60 eigen"]   # Kundenpreise fremder Firmen nicht gezeigt
    assert ek_schluessel_in(treffer) == []
    assert (treffer[0]["vk_einzel"], treffer[0]["rabatt_pct"], treffer[0]["vk_einzel_netto"]) == (90.0, 10.0, 81.0)


# ---------------------------------------------------------------- A-05


def _vorlage(client, d) -> tuple[dict, list[dict]]:
    feld_anlegen("angebot", "rahmenvertrag")  # [R-03] ab 0008 braucht jeder Schlüssel eine Felddefinition
    a = angebot_anlegen(client, d["firma"]["id"], einleitung="Sehr geehrte Damen und Herren", zusatzfelder={"rahmenvertrag": "RV-1"})
    ps = positionen(client, a["id"], [
        pos("Panel", 3, ek_einzel=84.5, produktgruppe="leuchten"),
        pos("Kabel", 12.5, ek_einzel=2, vk_einzel=3, einheit="m"),
        pos("Option Sensor", 1, ek_einzel=20, faktor=1.6, ist_optional=True),
    ])["positionen"]
    return a, ps


@pytest.mark.anforderung("A-05")
def test_a05_duplizieren_mit_mengenfaktor_und_einzelmenge(client, testnutzer):
    d = grunddaten(client)
    a, ps = _vorlage(client, d)
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengenfaktor": 1.5, "mengen": {str(ps[2]["id"]): 0}})
    assert r.status_code == 201, r.text
    neu = r.json()
    assert neu["nummer"] != a["nummer"] and neu["vorlage_angebot"] == {"id": a["id"], "nummer": a["nummer"]}
    assert neu["status"] == "entwurf" and neu["version"] == 1 and neu["einleitung"] == "Sehr geehrte Damen und Herren"
    assert neu["zusatzfelder"] == {"rahmenvertrag": "RV-1"}
    # 3 Stk × 1,5 = 4,5 -> 5 (kaufmännisch); 12,5 m × 1,5 = 18,75; Option mit 0 weggelassen, pos_nr lückenlos
    assert [(p["pos_nr"], p["text"], p["menge"]) for p in neu["positionen"]] == [(1, "Panel", 5.0), (2, "Kabel", 18.75)]
    assert [(p["vk_einzel"], p["faktor_quelle"]) for p in neu["positionen"]] == [(122.53, "standard"), (3.0, None)]
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengen": {str(ps[0]["id"]): 30}})
    assert [p["menge"] for p in r.json()["positionen"]] == [30.0, 12.5, 1.0]
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengen": {str(p["id"]): 0 for p in ps}})
    assert r.status_code == 422 and r.json()["code"] == "keine_positionen"
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengenfaktor": 0})
    assert r.status_code == 422


@pytest.mark.anforderung("A-05")
def test_a05_nicht_uebernommen_token_lexware_status_nachfass_freigabe(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("Knapp", 10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    als_versendet(a["id"])
    sql("UPDATE angebot SET lexware_nummer = 'AG3459', naechstes_nachfassen_am = current_date + 7, nachfass_stufe = 1 WHERE id = :a", a=a["id"])
    sql("UPDATE angebot SET exportiert_am = now() WHERE id = :a", a=a["id"])
    als(client, "TVK")
    neu = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={}).json()
    assert neu["status"] == "entwurf" and neu["lexware_nummer"] is None and neu["exportiert_am"] is None
    assert neu["annahme"]["link"] is None and neu["nachfass"]["stufe"] == 0 and neu["nachfass"]["naechstes_am"] is None
    assert neu["freigabe"] is None and neu["mails"] == [] and neu["bearbeitbar"] is True
    assert neu["ersteller"]["kuerzel"] == "TVK"
    # die Freigabe der Vorlage gilt nicht für das Duplikat (anderer Stand, andere Id)
    assert neu["kalkulation"]["unter_mindestmarge"] is True
    try:
        als_versendet(neu["id"])
        raise AssertionError("Versand ohne Freigabe möglich")
    except Exception as e:  # noqa: BLE001
        assert "Mindestmarge" in str(e)


@pytest.mark.anforderung("A-05")
@pytest.mark.anforderung("R-02")
def test_a05_andere_sichtbare_firma_ja_nicht_sichtbare_404(client, testnutzer):
    d = grunddaten(client)
    zweite = firma_anlegen(client, "Tochtergesellschaft GmbH")
    p = projekt_anlegen_api(client, "Projekt Vorlage", firma_id=d["firma"]["id"])
    a, _ = _vorlage(client, d)
    als(client, "TVK")
    client.patch(f"{API}/angebote/{a['id']}", json={"projekt_id": p["id"]})
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": zweite["id"], "vertriebsweg": "elektriker"})
    assert r.status_code == 201, r.text
    neu = r.json()
    assert neu["firma"]["id"] == zweite["id"] and neu["projekt"] is None and neu["ansprechpartner"] is None
    assert neu["vertriebsweg"]["code"] == "elektriker"
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": zweite["id"], "ansprechpartner_id": 4711})
    assert r.status_code == 422 and r.json()["code"] == "ansprechpartner_falsche_firma"
    gleiche = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={}).json()
    assert gleiche["projekt"]["id"] == p["id"]
    unsichtbar = firma_anlegen(client, "Unsichtbar AG")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    sql("UPDATE firma SET betreuer_id = (SELECT id FROM benutzer WHERE kuerzel = 'TVK') WHERE id = :f", f=d["firma"]["id"])
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": unsichtbar["id"]})
    assert r.status_code == 404


@pytest.mark.anforderung("A-05")
@pytest.mark.anforderung("R-02")
def test_a05_preise_neu_berechnen_nur_mit_ek_recht(client, testnutzer):
    d = grunddaten(client)
    art = artikel_anlegen("Panel 60x60", ek=80, gruppe="leuchten")
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("Panel", 2, artikel_id=art), pos("Manuell", 1, ek_einzel=10, faktor=2),
                                 pos("Direkt", 1, ek_einzel=10, vk_einzel=50)])
    sql("UPDATE artikel SET ek_listenpreis = 90 WHERE id = :a", a=art)
    als(client, "TGF")
    pg = next(g for g in client.get(f"{API}/produktgruppen").json() if g["code"] == "leuchten")
    client.put(f"{API}/produktgruppen/{pg['id']}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 1.5}])
    als(client, "TVK")
    gleich = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={}).json()
    assert [p["vk_einzel"] for p in gleich["positionen"]] == [116.0, 20.0, 50.0]   # uebernehmen (Standard)
    neu = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"preise": "neu_berechnen"}).json()
    assert [(p["ek_einzel"], p["faktor"], p["vk_einzel"]) for p in neu["positionen"]] == [(90.0, 1.5, 135.0), (10.0, 2.0, 20.0), (10.0, None, 50.0)]
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"preise": "neu_berechnen"})
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengenfaktor": 2})
    assert r.status_code == 201 and ek_schluessel_in(r.json()) == []
    assert sql("SELECT ek_einzel FROM angebot_position WHERE angebot_id = :a AND pos_nr = 1", a=r.json()["id"]) == 80


@pytest.mark.anforderung("A-04")
def test_a04_treffer_liefern_artikel_id_und_produktgruppe(client, testnutzer):
    """Vertragslücke 3: „Übernehmen“ kann Artikel und Produktgruppe verknüpfen."""
    d = grunddaten(client)
    art = artikel_anlegen("Hallenleuchte 150 W", ek=80, gruppe="leuchten")
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("Hallenleuchte 150 W", 2, artikel_id=art), pos("Hallenleuchte frei", 1, vk_einzel=5)])
    treffer = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "Hallenleuchte", "artikel_id": art}).json()
    assert (treffer[0]["artikel_id"], treffer[0]["produktgruppe"]) == (art, {"code": "leuchten", "name": "Leuchten"})
    assert (treffer[1]["artikel_id"], treffer[1]["produktgruppe"]) == (None, None)


@pytest.mark.anforderung("A-05")
def test_a05_gleiche_firma_fehlend_wie_vorlage_null_leert(client, testnutzer):
    """Vertragslücke 1: Bei gleicher Firma heißt ein fehlendes ansprechpartner_id/projekt_id „wie in der Vorlage“,
    ein ausdrückliches null leert das Feld. Bei anderer Firma werden beide geleert (sofern nicht mitgegeben)."""
    d = grunddaten(client)
    p = projekt_anlegen_api(client, "Projekt Vorlage", firma_id=d["firma"]["id"])
    person = sql("INSERT INTO person (vorname, nachname) VALUES ('Maria', 'Beispiel') RETURNING id")
    bs = sql("INSERT INTO beschaeftigung (person_id, firma_id, email) VALUES (:p, :f, 'maria@beispiel.test') RETURNING id",
             p=person, f=d["firma"]["id"])
    a = angebot_anlegen(client, d["firma"]["id"], ansprechpartner_id=bs, projekt_id=p["id"])
    positionen(client, a["id"], [pos("X", 1, vk_einzel=10)])
    wie = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={}).json()
    assert wie["ansprechpartner"]["id"] == bs and wie["projekt"]["id"] == p["id"]
    leer = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"ansprechpartner_id": None, "projekt_id": None}).json()
    assert leer["ansprechpartner"] is None and leer["projekt"] is None
    teil = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": d["firma"]["id"], "projekt_id": None}).json()
    assert teil["ansprechpartner"]["id"] == bs and teil["projekt"] is None
