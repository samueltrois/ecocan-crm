"""Personen, Ansprechpartner und Firmenwechsel [K-05] [K-07] [R-02]. Nur synthetische Daten."""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen


def person_anlegen(client, nachname: str, firma_id: int | None = None, **weitere) -> dict:
    daten = {"vorname": "Test", "nachname": nachname, **weitere}
    if firma_id is not None:
        daten["beschaeftigung"] = {"firma_id": firma_id, "funktion": "Einkauf"}
    r = client.post(f"{API}/personen", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.anforderung("K-05")
def test_k05_beliebig_viele_ansprechpartner_je_firma(client, testnutzer):
    f = firma_anlegen(client, "Grosskunde Beispiel")
    als(client, "TVK")
    for i in range(20):
        person_anlegen(client, f"Kontakt{i:02d}", f["id"])
    haupt = client.post(
        f"{API}/personen",
        json={"vorname": "Hanna", "nachname": "Zuletzt", "beschaeftigung": {"firma_id": f["id"], "ist_hauptkontakt": True}},
    ).json()
    liste = client.get(f"{API}/firmen/{f['id']}/ansprechpartner").json()
    assert len(liste) == 21
    assert liste[0]["person"]["id"] == haupt["id"] and liste[0]["ist_hauptkontakt"] is True
    assert liste[1]["nachname"] == "Kontakt00"
    assert all(a["aktuell"] for a in liste)


@pytest.mark.anforderung("K-05")
def test_k05_person_anlegen_lesen_aendern_loeschen(client, testnutzer):
    f = firma_anlegen(client, "Personenfirma")
    als(client, "TVK")
    p = person_anlegen(client, "Muster", f["id"], titel="Dr.", mobil="+436641234567")
    assert p["name"] == "Dr. Test Muster"
    assert p["beschaeftigungen"][0]["firma"] == {"id": f["id"], "name": "Personenfirma"}
    r = client.patch(f"{API}/personen/{p['id']}", json={"vorname": "Toni", "notiz": "geht 2027 in Pension"})
    assert r.status_code == 200 and r.json()["name"] == "Dr. Toni Muster"
    assert client.patch(f"{API}/personen/{p['id']}", json={"mobil": "0664"}).status_code == 422
    assert client.get(f"{API}/personen", params={"suche": "toni"}).json()["gesamt"] == 1
    assert client.delete(f"{API}/personen/{p['id']}").status_code == 204
    assert client.get(f"{API}/personen/{p['id']}").status_code == 404
    assert client.get(f"{API}/firmen/{f['id']}/ansprechpartner").json() == []


@pytest.mark.anforderung("K-05")
def test_k05_person_mit_verlauf_nicht_loeschbar(client, testnutzer):
    f = firma_anlegen(client, "Verlaufsfirma")
    als(client, "TVK")
    p = person_anlegen(client, "Bleibt", f["id"])
    assert client.post(f"{API}/verlauf", json={"firma_id": f["id"], "person_id": p["id"], "text": "Telefonat"}).status_code == 201
    r = client.delete(f"{API}/personen/{p['id']}")
    assert r.status_code == 409 and r.json()["code"] == "person_in_verwendung"


@pytest.mark.anforderung("K-05")
def test_k05_person_bei_mehreren_firmen_aber_nicht_doppelt(client, testnutzer):
    a = firma_anlegen(client, "Erste Arbeitgeberin")
    b = firma_anlegen(client, "Zweite Arbeitgeberin")
    als(client, "TVK")
    p = person_anlegen(client, "Doppelrolle", a["id"])
    r = client.post(f"{API}/personen/{p['id']}/beschaeftigungen", json={"firma_id": b["id"], "funktion": "Beirat"})
    assert r.status_code == 201
    r = client.post(f"{API}/personen/{p['id']}/beschaeftigungen", json={"firma_id": a["id"]})
    assert r.status_code == 409 and r.json()["code"] == "beschaeftigung_vorhanden"
    assert len(client.get(f"{API}/personen/{p['id']}").json()["beschaeftigungen"]) == 2


@pytest.mark.anforderung("K-05")
def test_k05_beschaeftigung_aendern_und_beenden(client, testnutzer):
    f = firma_anlegen(client, "Durchwahlfirma")
    als(client, "TVK")
    p = person_anlegen(client, "Durchwahl", f["id"])
    bid = p["beschaeftigungen"][0]["id"]
    r = client.patch(f"{API}/beschaeftigungen/{bid}", json={"telefon": "+43123456789", "funktion": "Leitung"})
    assert r.status_code == 200 and r.json()["telefon"] == "+43123456789"
    r = client.patch(f"{API}/beschaeftigungen/{bid}", json={"von": "2026-05-01", "bis": "2026-01-01"})
    assert r.status_code == 422 and r.json()["code"] == "zeitraum_ungueltig"
    r = client.patch(f"{API}/beschaeftigungen/{bid}", json={"bis": "2026-12-01"})
    assert r.json()["aktuell"] is False
    assert client.get(f"{API}/firmen/{f['id']}/ansprechpartner").json() == []
    assert len(client.get(f"{API}/firmen/{f['id']}/ansprechpartner", params={"ehemalige": True}).json()) == 1


@pytest.mark.anforderung("K-05")
def test_k05_anlegen_nur_mit_recht_firma_bearbeiten(client, testnutzer):
    f = firma_anlegen(client, "Rechtefirma Personen")
    als(client, "TEA")
    r = client.post(f"{API}/personen", json={"nachname": "Ohne", "beschaeftigung": {"firma_id": f["id"]}})
    assert r.status_code == 403 and r.json()["details"] == {"recht": "firma.bearbeiten"}
    # lesen darf jede angemeldete Person
    assert client.get(f"{API}/firmen/{f['id']}/ansprechpartner").status_code == 200


# ---------------------------------------------------------------- K-07 Firmenwechsel


@pytest.mark.anforderung("K-07")
def test_k07_firmenwechsel_verlauf_bleibt_bei_alter_firma(client, testnutzer):
    alt = firma_anlegen(client, "Alte Arbeitgeberin")
    neu = firma_anlegen(client, "Neue Arbeitgeberin")
    als(client, "TVK")
    p = person_anlegen(client, "Wechsler", alt["id"], mobil="+436601112233")
    v1 = client.post(f"{API}/verlauf", json={"firma_id": alt["id"], "person_id": p["id"], "text": "Angebot besprochen"}).json()
    v2 = client.post(f"{API}/verlauf", json={"firma_id": alt["id"], "person_id": p["id"], "art": "besuch", "text": "Besuch"}).json()

    wechsel = (date.today() - timedelta(days=1)).isoformat()
    r = client.post(
        f"{API}/personen/{p['id']}/firmenwechsel",
        json={"neue_firma_id": neu["id"], "datum": wechsel, "funktion": "Einkaufsleiter"},
    )
    assert r.status_code == 200, r.text
    person = r.json()
    assert person["id"] == p["id"] and person["mobil"] == "+436601112233"  # dieselbe Person, Mobilnummer wandert mit
    aktuell = [b for b in person["beschaeftigungen"] if b["aktuell"]]
    frueher = [b for b in person["beschaeftigungen"] if not b["aktuell"]]
    assert [b["firma"]["id"] for b in aktuell] == [neu["id"]]
    assert aktuell[0]["von"] == wechsel and aktuell[0]["funktion"] == "Einkaufsleiter"
    assert [b["firma"]["id"] for b in frueher] == [alt["id"]] and frueher[0]["bis"] == wechsel

    # Verlauf bleibt bei der alten Firma, mit der Person
    verlauf_alt = client.get(f"{API}/firmen/{alt['id']}/verlauf").json()
    assert {e["id"] for e in verlauf_alt["eintraege"]} == {v1["id"], v2["id"]}
    assert all(e["firma"]["id"] == alt["id"] and e["person"]["id"] == p["id"] for e in verlauf_alt["eintraege"])
    assert client.get(f"{API}/firmen/{neu['id']}/verlauf").json()["gesamt"] == 0
    with neue_sitzung() as s:
        firmen = s.execute(text("SELECT DISTINCT firma_id FROM verlaufseintrag WHERE person_id = :p"), {"p": p["id"]}).scalars().all()
    assert firmen == [alt["id"]]

    # Ansprechpartner: bei der neuen Firma aktuell, bei der alten nur als ehemalig
    assert [a["person"]["id"] for a in client.get(f"{API}/firmen/{neu['id']}/ansprechpartner").json()] == [p["id"]]
    assert client.get(f"{API}/firmen/{alt['id']}/ansprechpartner").json() == []
    ehemalig = client.get(f"{API}/firmen/{alt['id']}/ansprechpartner", params={"ehemalige": True}).json()
    assert ehemalig[0]["person"]["id"] == p["id"] and ehemalig[0]["bis"] == wechsel
    # keine zweite Person entstanden
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM person")).scalar_one() == 1


@pytest.mark.anforderung("K-07")
def test_k07_firmenwechsel_fehlerfaelle(client, testnutzer):
    a = firma_anlegen(client, "Wechsel A")
    b = firma_anlegen(client, "Wechsel B")
    c = firma_anlegen(client, "Wechsel C")
    als(client, "TVK")
    p = person_anlegen(client, "Fehlerfall", a["id"])
    r = client.post(f"{API}/personen/{p['id']}/firmenwechsel", json={"neue_firma_id": a["id"]})
    assert r.status_code == 422 and r.json()["code"] == "gleiche_firma"
    client.post(f"{API}/personen/{p['id']}/beschaeftigungen", json={"firma_id": b["id"]})
    r = client.post(f"{API}/personen/{p['id']}/firmenwechsel", json={"neue_firma_id": c["id"]})
    assert r.status_code == 422 and r.json()["code"] == "beschaeftigung_angeben"
    ohne = person_anlegen(client, "Ohne Firma")
    r = client.post(f"{API}/personen/{ohne['id']}/firmenwechsel", json={"neue_firma_id": c["id"]})
    assert r.status_code == 422 and r.json()["code"] == "keine_aktuelle_beschaeftigung"
    # Wechsel zu einer Firma, bei der die Person schon aktuell ist
    bid_a = next(x["id"] for x in client.get(f"{API}/personen/{p['id']}").json()["beschaeftigungen"] if x["firma"]["id"] == a["id"])
    r = client.post(f"{API}/personen/{p['id']}/firmenwechsel", json={"neue_firma_id": b["id"], "beschaeftigung_id": bid_a})
    assert r.status_code == 409 and r.json()["code"] == "beschaeftigung_vorhanden"
    # nichts wurde beendet
    assert all(x["aktuell"] for x in client.get(f"{API}/personen/{p['id']}").json()["beschaeftigungen"])


@pytest.mark.anforderung("K-07")
@pytest.mark.anforderung("K-10")
def test_k07_k10_firma_eines_verlaufseintrags_nicht_aenderbar(client, testnutzer):
    a = firma_anlegen(client, "Verlauf fest A")
    b = firma_anlegen(client, "Verlauf fest B")
    als(client, "TVK")
    v = client.post(f"{API}/verlauf", json={"firma_id": a["id"], "text": "Notiz"}).json()
    r = client.patch(f"{API}/verlauf/{v['id']}", json={"firma_id": b["id"]})
    assert r.status_code == 422 and r.json()["details"][0]["fehler"] == "extra_forbidden"
    assert client.get(f"{API}/verlauf/{v['id']}").json()["firma"]["id"] == a["id"]


# ---------------------------------------------------------------- R-02


@pytest.mark.anforderung("R-02")
@pytest.mark.anforderung("K-05")
def test_r02_k05_personen_nur_bei_sichtbaren_firmen(client, testnutzer):
    eigene = firma_anlegen(client, "Eigene Firma P", betreuer_id=benutzer_id("TVK"))
    fremde = firma_anlegen(client, "Fremde Firma P")
    p_eigen = person_anlegen(client, "Sichtbar", eigene["id"])
    p_fremd = person_anlegen(client, "Unsichtbar", fremde["id"])
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    assert {p["id"] for p in client.get(f"{API}/personen").json()["eintraege"]} == {p_eigen["id"]}
    assert client.get(f"{API}/personen/{p_fremd['id']}").status_code == 404
    assert client.get(f"{API}/firmen/{fremde['id']}/ansprechpartner").status_code == 404
    r = client.post(f"{API}/personen", json={"nachname": "Neu", "beschaeftigung": {"firma_id": fremde["id"]}})
    assert r.status_code == 404
