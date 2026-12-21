"""Firmen: Typen, Status, A/B/C, Lead-Quelle, Dublettenschutz, Ähnlichkeit, Rechte
[K-01] [K-02] [K-03] [K-04] [K-08] [K-11] [K-12] [R-02] [T-06]. Nur synthetische Daten."""

import pytest

from app import protokoll
from app.db import neue_sitzung
from tests.hilfen import (
    API,
    als,
    als_admin,
    benutzer_id,
    firma_anlegen,
    firma_daten,
    projekt_mit_beteiligung,
    recht_entziehen,
)

# ---------------------------------------------------------------- K-01 Firmentypen


@pytest.mark.anforderung("K-01")
def test_k01_mehrere_firmentypen_je_firma(client, testnutzer):
    f = firma_anlegen(client, "Typentest Leuchten", typen=["kunde", "lieferant"])
    assert [t["code"] for t in f["typen"]] == ["kunde", "lieferant"]
    r = client.patch(f"{API}/firmen/{f['id']}", json={"typen": ["partner_elektriker", "kunde"]})
    assert r.status_code == 200, r.text
    assert {t["code"] for t in r.json()["typen"]} == {"kunde", "partner_elektriker"}
    # Filter nach Typ
    ids = [x["id"] for x in client.get(f"{API}/firmen", params={"typ": "partner_elektriker"}).json()["eintraege"]]
    assert ids == [f["id"]]


@pytest.mark.anforderung("K-01")
def test_k01_alle_typen_aus_anforderung_vorhanden(client, testnutzer):
    als(client, "TVK")
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    codes = {w["code"] for w in listen["firmentyp"]["werte"]}
    assert {"kunde", "interessent", "lieferant", "partner_planer", "partner_architekt", "partner_elektriker"} <= codes


@pytest.mark.anforderung("K-01")
def test_k01_unbekannter_typ_422(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Typ unbekannt", typen=["gibtsnicht"]))
    assert r.status_code == 422
    assert r.json()["code"] == "auswahlwert_unbekannt"
    assert r.json()["details"]["feld"] == "typen"


# ---------------------------------------------------------------- K-08 Status und nächster Kontakt


@pytest.mark.anforderung("K-08")
def test_k08_status_und_naechster_kontakt_sind_pflicht(client, testnutzer):
    als(client, "TID")
    ohne_status = firma_daten("Pflichttest")
    del ohne_status["status"]
    assert client.post(f"{API}/firmen", json=ohne_status).status_code == 422
    ohne_datum = firma_daten("Pflichttest")
    del ohne_datum["naechster_kontakt"]
    r = client.post(f"{API}/firmen", json=ohne_datum)
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    f = firma_anlegen(client, "Pflichttest")
    for feld in ("status", "naechster_kontakt"):
        r = client.patch(f"{API}/firmen/{f['id']}", json={feld: None})
        assert r.status_code == 422, feld


@pytest.mark.anforderung("K-08")
def test_k08_alle_status_werte_und_aenderung(client, testnutzer):
    f = firma_anlegen(client, "Statustest", status="interesse")
    for code in ("angebot", "chance", "interesse", "kontakt_halten", "kein_bedarf"):
        r = client.patch(f"{API}/firmen/{f['id']}", json={"status": code, "naechster_kontakt": "2027-03-01"})
        assert r.status_code == 200, code
        assert r.json()["status"]["code"] == code
        assert r.json()["naechster_kontakt"] == "2027-03-01"
    assert client.patch(f"{API}/firmen/{f['id']}", json={"status": "a"}).status_code == 422


# ---------------------------------------------------------------- K-11 A/B/C, K-12 Lead-Quelle


@pytest.mark.anforderung("K-11")
def test_k11_klassifizierung_abc(client, testnutzer):
    a = firma_anlegen(client, "Klasse Alpha", klassifizierung="a")
    b = firma_anlegen(client, "Klasse Beta", klassifizierung="b")
    assert a["klassifizierung"] == {"code": "a", "bezeichnung": "A"}
    ids = [x["id"] for x in client.get(f"{API}/firmen", params={"klassifizierung": "b"}).json()["eintraege"]]
    assert ids == [b["id"]]
    r = client.patch(f"{API}/firmen/{a['id']}", json={"klassifizierung": "c"})
    assert r.json()["klassifizierung"]["code"] == "c"
    assert client.patch(f"{API}/firmen/{a['id']}", json={"klassifizierung": "d"}).status_code == 422


@pytest.mark.anforderung("K-12")
def test_k12_lead_quelle_je_firma(client, testnutzer):
    f = firma_anlegen(client, "Quelle Messe", lead_quelle="messe")
    assert f["lead_quelle"]["code"] == "messe"
    for code in ("website", "planer", "telefonakquise", "partner", "kundentipp"):
        assert client.patch(f"{API}/firmen/{f['id']}", json={"lead_quelle": code}).json()["lead_quelle"]["code"] == code
    ids = [x["id"] for x in client.get(f"{API}/firmen", params={"lead_quelle": "kundentipp"}).json()["eintraege"]]
    assert ids == [f["id"]]


# ---------------------------------------------------------------- K-02 Dublettenschutz


@pytest.mark.anforderung("K-02")
def test_k02_uid_normalisiert_und_eindeutig(client, testnutzer):
    f = firma_anlegen(client, "Erste Uid Firma", uid="ATU 123 45678")
    assert f["uid"] == "ATU12345678"
    for schreibweise in ("atu12345678", "ATU-123-45678", " ATU 12345678 "):
        r = client.post(f"{API}/firmen", json=firma_daten("Ganz Andere Firma", uid=schreibweise, aehnliche_bestaetigt=True))
        assert r.status_code == 409, schreibweise
        body = r.json()
        assert body["code"] == "dublette_uid"
        assert body["details"]["treffer"][0]["id"] == f["id"]
        assert body["meldung"]


@pytest.mark.anforderung("K-02")
def test_k02_firmenbuchnummer_normalisiert_und_eindeutig(client, testnutzer):
    f = firma_anlegen(client, "Firmenbuch Eins", firmenbuchnummer="FN 123456 a")
    assert f["firmenbuchnummer"] == "123456A"
    for schreibweise in ("123456A", "fn123456a", " FN 123456a "):
        r = client.post(f"{API}/firmen", json=firma_daten("Firmenbuch Zwei", firmenbuchnummer=schreibweise, aehnliche_bestaetigt=True))
        assert r.status_code == 409, schreibweise
        assert r.json()["code"] == "dublette_firmenbuchnummer"


@pytest.mark.anforderung("K-02")
def test_k02_ungueltige_nummern_422(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Falsche Uid", uid="12"))
    assert r.status_code == 422 and r.json()["code"] == "uid_ungueltig"
    r = client.post(f"{API}/firmen", json=firma_daten("Falsche Fn", firmenbuchnummer="FN abc"))
    assert r.status_code == 422 and r.json()["code"] == "firmenbuchnummer_ungueltig"


@pytest.mark.anforderung("K-02")
def test_k02_gemeinde_ohne_nummer_name_und_plz(client, testnutzer):
    g = firma_anlegen(client, "Marktgemeinde Beispielsdorf", ist_gemeinde=True, plz="1234")
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("MARKTGEMEINDE  Beispielsdorf", ist_gemeinde=True, plz="1234", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 409
    assert r.json()["code"] == "dublette_gemeinde"
    assert r.json()["details"]["treffer"][0]["id"] == g["id"]
    # andere PLZ: keine Dublette (nur ähnlicher Name, bestätigt)
    r = client.post(
        f"{API}/firmen",
        json=firma_daten("Marktgemeinde Beispielsdorf", ist_gemeinde=True, plz="5678", aehnliche_bestaetigt=True),
    )
    assert r.status_code == 201, r.text


@pytest.mark.anforderung("K-02")
def test_k02_aenderung_auf_vorhandene_nummer_409(client, testnutzer):
    firma_anlegen(client, "Nummer Eins", uid="ATU11111111")
    zwei = firma_anlegen(client, "Andere Zwei")
    r = client.patch(f"{API}/firmen/{zwei['id']}", json={"uid": "ATU 1111 1111"})
    assert r.status_code == 409 and r.json()["code"] == "dublette_uid"
    # eigene Nummer erneut setzen ist keine Dublette
    r = client.patch(f"{API}/firmen/{zwei['id']}", json={"uid": "ATU22222222"})
    assert r.status_code == 200
    assert client.patch(f"{API}/firmen/{zwei['id']}", json={"uid": "atu 2222 2222"}).status_code == 200


# ---------------------------------------------------------------- K-03 Ähnliche Firmen


@pytest.mark.anforderung("K-03")
def test_k03_aehnliche_firmen_ohne_rechtsform(client, testnutzer):
    f = firma_anlegen(client, "Muster Lichttechnik GmbH")
    for eingabe in ("Muster Lichttechnik AG", "muster lichttechnik", "Muster Lichttechnik Ges.m.b.H.", "Muster"):
        r = client.get(f"{API}/firmen/aehnliche", params={"name": eingabe})
        assert r.status_code == 200
        treffer = r.json()["treffer"]
        assert treffer and treffer[0]["id"] == f["id"], eingabe
    r = client.get(f"{API}/firmen/aehnliche", params={"name": "Muster Lichttechnik KG"})
    assert r.json()["suchbegriff_normalisiert"] == "muster lichttechnik"
    assert r.json()["treffer"][0]["aehnlichkeit"] == 1.0
    # nur Rechtsform -> keine Suche
    assert client.get(f"{API}/firmen/aehnliche", params={"name": "GmbH"}).json()["treffer"] == []
    # völlig anderer Name -> kein Treffer
    assert client.get(f"{API}/firmen/aehnliche", params={"name": "Zebra Kältetechnik"}).json()["treffer"] == []


@pytest.mark.anforderung("K-03")
def test_k03_neuanlage_bei_treffern_nur_mit_bestaetigung(client, testnutzer):
    vorhanden = firma_anlegen(client, "Beispiel Elektro GmbH")
    r = client.post(f"{API}/firmen", json=firma_daten("Beispiel Elektro KG"))
    assert r.status_code == 409
    assert r.json()["code"] == "aehnliche_firmen"
    assert r.json()["details"]["treffer"][0]["id"] == vorhanden["id"]
    r = client.post(f"{API}/firmen", json=firma_daten("Beispiel Elektro KG", aehnliche_bestaetigt=True))
    assert r.status_code == 201
    neu = r.json()
    assert neu["aehnliche_bestaetigt_von"] == benutzer_id("TID")
    assert neu["aehnliche_bestaetigt_am"] is not None


@pytest.mark.anforderung("K-03")
def test_k03_ohne_treffer_keine_bestaetigung_gespeichert(client, testnutzer):
    f = firma_anlegen(client, "Einzigartig Solar")
    assert f["aehnliche_bestaetigt_von"] is None and f["aehnliche_bestaetigt_am"] is None
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Völlig Neu Haustechnik"))
    assert r.status_code == 201


# ---------------------------------------------------------------- K-04 Anlage nur mit Recht


@pytest.mark.anforderung("K-04")
def test_k04_firma_anlegen_nur_mit_recht_firma_anlegen(client, testnutzer):
    for kuerzel in ("TVK", "TEA", "TGF"):
        als(client, kuerzel)
        r = client.post(f"{API}/firmen", json=firma_daten("Rechtetest"))
        assert r.status_code == 403, kuerzel
        assert r.json() == {
            "code": "keine_berechtigung",
            "meldung": "Dafür fehlt Ihnen die Berechtigung.",
            "details": {"recht": "firma.anlegen"},
        }
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Rechtetest"))
    assert r.status_code == 201
    assert r.json()["erstellt_von"] == benutzer_id("TID")


@pytest.mark.anforderung("K-04")
def test_k04_aendern_nur_mit_recht_firma_bearbeiten(client, testnutzer):
    f = firma_anlegen(client, "Bearbeitungstest")
    als(client, "TEA")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Testort"}).status_code == 403
    als(client, "TVK")
    r = client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Testort"})
    assert r.status_code == 200 and r.json()["ort"] == "Testort"


@pytest.mark.anforderung("K-04")
def test_k04_ohne_anmeldung_401(client):
    assert client.get(f"{API}/firmen").status_code == 401
    assert client.post(f"{API}/firmen", json=firma_daten("X")).status_code == 401


# ---------------------------------------------------------------- Liste, Detail


@pytest.mark.anforderung("K-01")
def test_k01_firmenliste_suche_und_seitenblaettern(client, testnutzer):
    for i in range(5):
        firma_anlegen(client, f"Seitentest {i} GmbH")
    firma_anlegen(client, "Anderer Name", uid="ATU99999999")
    r = client.get(f"{API}/firmen", params={"suche": "seitentest", "pro_seite": 2, "seite": 2})
    body = r.json()
    assert body["gesamt"] == 5 and body["seite"] == 2 and body["pro_seite"] == 2
    assert [x["name"] for x in body["eintraege"]] == ["Seitentest 2 GmbH", "Seitentest 3 GmbH"]
    assert client.get(f"{API}/firmen", params={"suche": "ATU 9999"}).json()["gesamt"] == 1
    r = client.get(f"{API}/firmen", params={"sortierung": "-name", "pro_seite": 1})
    assert r.json()["eintraege"][0]["name"] == "Seitentest 4 GmbH"
    assert client.get(f"{API}/firmen/999999").status_code == 404


# ---------------------------------------------------------------- R-02


@pytest.mark.anforderung("R-02")
def test_r02_ohne_lesen_alle_nur_eigene_und_beteiligte_firmen(client, testnutzer):
    eigene = firma_anlegen(client, "Eigene Kundin", betreuer_id=benutzer_id("TVK"))
    fremde = firma_anlegen(client, "Fremde Firma", betreuer_id=benutzer_id("TID"))
    beteiligt = firma_anlegen(client, "Projektfirma")
    projekt_mit_beteiligung(beteiligt["id"], "TVK")
    recht_entziehen(client, "TVK", "firma.lesen_alle")

    als(client, "TVK")
    ids = {x["id"] for x in client.get(f"{API}/firmen").json()["eintraege"]}
    assert ids == {eigene["id"], beteiligt["id"]}
    assert client.get(f"{API}/firmen/{fremde['id']}").status_code == 404
    assert client.patch(f"{API}/firmen/{fremde['id']}", json={"ort": "X"}).status_code == 404
    assert client.get(f"{API}/firmen/{eigene['id']}").status_code == 200
    # Ähnlichkeitssuche läuft über alle Firmen, verrät aber keine ID
    treffer = client.get(f"{API}/firmen/aehnliche", params={"name": "Fremde Firma"}).json()["treffer"]
    assert treffer[0]["id"] is None and treffer[0]["sichtbar"] is False and treffer[0]["name"] == "Fremde Firma"
    # andere Personen mit firma.lesen_alle sehen weiter alles
    als(client, "TID")
    assert client.get(f"{API}/firmen").json()["gesamt"] == 3


# ---------------------------------------------------------------- T-06


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("K-01")
def test_k01_t06_anlage_und_aenderung_im_protokoll(client, testnutzer):
    f = firma_anlegen(client, "Protokollfirma", typen=["kunde"])
    client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Neuort"})
    with neue_sitzung() as s:
        eintraege = protokoll.eintraege(s, "firma", f["id"])
        typ = protokoll.eintraege(s, "firma_typ")
    assert {e["aktion"] for e in eintraege} == {"INSERT", "UPDATE"}
    assert all(e["benutzer_id"] == benutzer_id("TID") and e["kanal"] == "web" for e in eintraege)
    assert typ and typ[0]["benutzer_id"] == benutzer_id("TID")


# ---------------------------------------------------------------- Auswahllisten


@pytest.mark.anforderung("K-08")
@pytest.mark.anforderung("K-09")
def test_k08_auswahllisten_status_angebote_zuerst(client, testnutzer):
    als_admin(client)
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    assert [w["code"] for w in listen["kundenstatus"]["werte"]] == [
        "angebot", "chance", "interesse", "kontakt_halten", "kein_bedarf"
    ]
    assert [w["code"] for w in listen["klassifizierung"]["werte"]] == ["a", "b", "c"]
    assert "kundentipp" in {w["code"] for w in listen["lead_quelle"]["werte"]}
