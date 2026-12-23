"""Eigene Felder an den sieben Objekten über REST [R-03] [R-02] [K-04] [K-20] [A-05] (Vertrag Block R, R2).

Ein Feld gibt es nur mit Definition; Typ, Auswahl-Code, inaktive Felder, Pflicht (Formular ja, automatische Wege nein),
PATCH führt je Schlüssel zusammen, Duplizieren kopiert nur aktive Felder. Nur synthetische Daten.
"""

import pytest

from tests.hilfen import API, als, feld_anlegen, firma_daten, projekt_daten
from tests.hilfen_r import OBJEKTE, sieben_objekte, sql
from tests.test_k20_website_leads import ANFRAGE, senden, website  # noqa: F401

ANZAHL_GEFUELLT = {t: "SELECT count(*) FROM " + t + " WHERE zusatzfelder <> '{}'" for t in OBJEKTE}
WERT_ALT = {t: "SELECT zusatzfelder ->> 'kennung_alt' FROM " + t + " WHERE id = :i" for t in OBJEKTE}


def _wege(ids: dict, d: dict) -> list[tuple[str, str, str, dict, str]]:
    """(objekt, methode, pfad, body, kuerzel) für alle Endpunkte mit zusatzfelder (Vertrag R2)."""
    z = {"frei_erfunden": 1}
    lieferant = sql("SELECT id FROM firma WHERE name = 'Zusatzfeld Lieferant Test AG'")
    return [
        ("firma", "post", "/firmen", {**firma_daten("Neu Zusatz GmbH", aehnliche_bestaetigt=True), "zusatzfelder": z}, "TID"),
        ("firma", "patch", f"/firmen/{ids['firma']}", {"zusatzfelder": z}, "TID"),
        ("firma", "post", "/firmenvorschlaege", {**firma_daten("Vorschlag Zusatz GmbH", aehnliche_bestaetigt=True), "zusatzfelder": z}, "TVK"),
        ("person", "post", "/personen", {"nachname": "Neu", "zusatzfelder": z}, "TID"),
        ("person", "patch", f"/personen/{ids['person']}", {"zusatzfelder": z}, "TID"),
        ("beschaeftigung", "post", "/personen", {"nachname": "Neu2", "beschaeftigung": {"firma_id": ids["firma"], "zusatzfelder": z}}, "TID"),
        ("beschaeftigung", "post", f"/personen/{d['person2']}/beschaeftigungen", {"firma_id": ids["firma"], "zusatzfelder": z}, "TID"),
        ("beschaeftigung", "patch", f"/beschaeftigungen/{ids['beschaeftigung']}", {"zusatzfelder": z}, "TID"),
        ("beschaeftigung", "post", f"/personen/{ids['person']}/firmenwechsel", {"neue_firma_id": lieferant, "zusatzfelder": z}, "TID"),
        ("projekt", "post", "/projekte", {**projekt_daten("Neu Zusatz"), "zusatzfelder": z}, "TVK"),
        ("projekt", "patch", f"/projekte/{ids['projekt']}", {"zusatzfelder": z}, "TVK"),
        ("angebot", "post", "/angebote", {"firma_id": ids["firma"], "vertriebsweg": "direkt", "zusatzfelder": z}, "TVK"),
        ("angebot", "patch", f"/angebote/{ids['angebot']}", {"zusatzfelder": z}, "TVK"),
        ("bestellung", "post", "/bestellungen", {"kunde_firma_id": ids["firma"], "lieferant_firma_id": lieferant, "vk_netto": 10,
                                                 "zusatzfelder": z}, "TVK"),
        ("bestellung", "patch", f"/bestellungen/{ids['bestellung']}", {"zusatzfelder": z}, "TVK"),
        ("lead", "post", "/leads", {"quelle": "messe", "firmenname": "X", "zusatzfelder": z}, "TVK"),
        ("lead", "patch", f"/leads/{ids['lead']}", {"zusatzfelder": z}, "TVK"),
    ]


def _person_ohne_beschaeftigung(client) -> int:
    als(client, "TID")
    r = client.post(f"{API}/personen", json={"nachname": "Ohnefirma"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.anforderung("R-03")
def test_r03_unbekannter_schluessel_an_allen_sieben_objekten_422(client, testnutzer):
    ids = sieben_objekte(client)
    d = {"person2": _person_ohne_beschaeftigung(client)}
    wege = _wege(ids, d)
    assert {w[0] for w in wege} == set(OBJEKTE)
    for objekt, methode, pfad, body, kuerzel in wege:
        als(client, kuerzel)
        r = getattr(client, methode)(f"{API}{pfad}", json=body)
        assert r.status_code == 422, (objekt, methode, pfad, r.text)
        erwartet = "beschaeftigung.zusatzfelder.frei_erfunden" if "beschaeftigung" in body else "zusatzfelder.frei_erfunden"
        assert r.json()["code"] == "zusatzfeld_unbekannt" and r.json()["details"]["feld"] == erwartet, (pfad, r.text)
    # nichts gespeichert
    for objekt in OBJEKTE:
        assert sql(ANZAHL_GEFUELLT[objekt]) == 0, objekt
    # ein Feld eines anderen Objekts gilt nicht
    feld_anlegen("projekt", "region")
    als(client, "TID")
    r = client.patch(f"{API}/firmen/{ids['firma']}", json={"zusatzfelder": {"region": "Nord"}})
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_unbekannt"


@pytest.mark.anforderung("R-03")
def test_r03_mit_definition_an_allen_sieben_objekten_gespeichert_und_ausgegeben(client, testnutzer):
    ids = sieben_objekte(client)
    for objekt in OBJEKTE:
        feld_anlegen(objekt, "kennung_alt")
    d = {"person2": _person_ohne_beschaeftigung(client)}
    for objekt, methode, pfad, _body, kuerzel in _wege(ids, d):
        if methode != "patch":
            continue
        als(client, kuerzel)
        r = client.patch(f"{API}{pfad}", json={"zusatzfelder": {"kennung_alt": f" {objekt}-1 "}})
        assert r.status_code == 200, (pfad, r.text)
        assert r.json()["zusatzfelder"] == {"kennung_alt": f"{objekt}-1"}, (pfad, r.json().get("zusatzfelder"))
        assert r.json()["zusatzfelder_inaktiv"] == {} and r.json()["zusatzfelder_fehlend"] == []
    for objekt in OBJEKTE:
        assert sql(WERT_ALT[objekt], i=ids[objekt]) == f"{objekt}-1"
    # Detail-Antworten (GET) zeigen die Werte
    als(client, "TVK")
    for objekt, pfad in (("firma", "/firmen/"), ("person", "/personen/"), ("projekt", "/projekte/"), ("angebot", "/angebote/"),
                         ("bestellung", "/bestellungen/"), ("lead", "/leads/")):
        r = client.get(f"{API}{pfad}{ids[objekt]}")
        assert r.json()["zusatzfelder"] == {"kennung_alt": f"{objekt}-1"}, (objekt, r.text)
    p = client.get(f"{API}/personen/{ids['person']}").json()
    assert p["beschaeftigungen"][0]["zusatzfelder"] == {"kennung_alt": "beschaeftigung-1"}
    ap = client.get(f"{API}/firmen/{ids['firma']}/ansprechpartner").json()
    assert ap[0]["zusatzfelder"] == {"kennung_alt": "beschaeftigung-1"}
    # Listen tragen zusatzfelder
    assert client.get(f"{API}/firmen", params={"suche": "Zusatzfeld Kunde"}).json()["eintraege"][0]["zusatzfelder"] == {"kennung_alt": "firma-1"}


@pytest.mark.anforderung("R-03")
def test_r03_datentypen_und_auswahlcodes(client, testnutzer):
    ids = sieben_objekte(client)
    sql("INSERT INTO auswahlliste (code, bezeichnung) VALUES ('farbe', 'Farbe')")
    sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('farbe', 'b', 'Blau'), ('farbe', 'c', 'Cyan')")
    for code, typ, liste in (("t", "text", None), ("z", "zahl", None), ("d", "datum", None), ("j", "ja_nein", None),
                             ("a", "auswahl", "farbe"), ("m", "mehrfachauswahl", "firmentyp")):
        feld_anlegen("projekt", code, typ, auswahlliste=liste)
    als(client, "TVK")
    pfad = f"{API}/projekte/{ids['projekt']}"
    gut = {"t": "  Text  ", "z": 12.5, "d": "2026-03-01", "j": False, "a": "b", "m": ["kunde", "lieferant"]}
    r = client.patch(pfad, json={"zusatzfelder": gut})
    assert r.status_code == 200, r.text
    assert r.json()["zusatzfelder"] == {**gut, "t": "Text"}
    falsch = [("t", 5), ("t", "x" * 2001), ("z", True), ("z", "12"), ("d", "2026-02-30"), ("d", "01.03.2026"), ("d", "1899-12-31"),
              ("d", "2100-01-01"), ("j", "ja"), ("j", 1), ("a", ["b"]), ("a", 3), ("m", "kunde"), ("m", ["kunde", "kunde"]), ("m", [1])]
    for code, wert in falsch:
        r = client.patch(pfad, json={"zusatzfelder": {code: wert}})
        assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_typ", (code, wert, r.text)
        assert r.json()["details"]["feld"] == f"zusatzfelder.{code}" and r.json()["details"]["datentyp"]
    for code, wert in (("a", "x_gibts_nicht"), ("m", ["kunde", "x_gibts_nicht"])):
        r = client.patch(pfad, json={"zusatzfelder": {code: wert}})
        assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt", r.text
        assert r.json()["details"]["liste"] in ("farbe", "firmentyp") and r.json()["details"]["wert"] == "x_gibts_nicht"
    # inaktiver Auswahlwert: neu wählen 422, bereits gespeicherter bleibt (die Oberfläche schickt alles zurück)
    sql("UPDATE auswahlwert SET aktiv = false WHERE liste = 'farbe' AND code = 'b'")
    r = client.patch(pfad, json={"zusatzfelder": gut})
    assert r.status_code == 200, r.text
    sql("UPDATE auswahlwert SET aktiv = false WHERE liste = 'farbe' AND code = 'c'")
    r = client.patch(pfad, json={"zusatzfelder": {"a": "c"}})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"


@pytest.mark.anforderung("R-03")
def test_r03_patch_fuehrt_zusammen_null_und_leer_entfernen(client, testnutzer):
    ids = sieben_objekte(client)
    for code in ("a", "b", "c"):
        feld_anlegen("angebot", code)
    feld_anlegen("bestellung", "a")
    feld_anlegen("bestellung", "b")
    als(client, "TVK")
    pfad = f"{API}/angebote/{ids['angebot']}"
    assert client.patch(pfad, json={"zusatzfelder": {"a": "1", "b": "2"}}).json()["zusatzfelder"] == {"a": "1", "b": "2"}
    # nicht gesendete bleiben (Angebot ersetzt nicht mehr)
    assert client.patch(pfad, json={"zusatzfelder": {"c": "3"}}).json()["zusatzfelder"] == {"a": "1", "b": "2", "c": "3"}
    # null und "" entfernen
    assert client.patch(pfad, json={"zusatzfelder": {"a": None, "b": "  "}}).json()["zusatzfelder"] == {"c": "3"}
    # PATCH ohne zusatzfelder bzw. mit null ändert nichts
    assert client.patch(pfad, json={"einleitung": "Hallo"}).json()["zusatzfelder"] == {"c": "3"}
    assert client.patch(pfad, json={"zusatzfelder": None}).json()["zusatzfelder"] == {"c": "3"}
    # Bestellung genauso, auch nach Storno
    pfad = f"{API}/bestellungen/{ids['bestellung']}"
    client.patch(pfad, json={"zusatzfelder": {"a": "1"}})
    assert client.post(f"{pfad}/stornieren", json={"grund": "Test"}).status_code == 200
    r = client.patch(pfad, json={"zusatzfelder": {"b": "2"}})
    assert r.status_code == 200 and r.json()["zusatzfelder"] == {"a": "1", "b": "2"}, r.text


@pytest.mark.anforderung("R-03")
def test_r03_inaktives_feld_lesend_und_nur_entfernen(client, testnutzer):
    ids = sieben_objekte(client)
    feld_anlegen("firma", "alt")
    feld_anlegen("firma", "neu")
    als(client, "TID")
    pfad = f"{API}/firmen/{ids['firma']}"
    client.patch(pfad, json={"zusatzfelder": {"alt": "X-17", "neu": "1"}})
    sql("UPDATE feld_definition SET aktiv = false WHERE code = 'alt'")
    r = client.get(pfad).json()
    assert r["zusatzfelder"] == {"neu": "1"} and r["zusatzfelder_inaktiv"] == {"alt": "X-17"}
    # anderes Feld ändern lässt den inaktiven Wert unberührt
    r = client.patch(pfad, json={"zusatzfelder": {"neu": "2"}})
    assert r.status_code == 200 and r.json()["zusatzfelder_inaktiv"] == {"alt": "X-17"}
    assert client.patch(pfad, json={"zusatzfelder": {"alt": "X-17"}}).status_code == 200  # unverändert mitgeschickt
    r = client.patch(pfad, json={"zusatzfelder": {"alt": "X-18"}})
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_inaktiv" and r.json()["details"]["feld"] == "zusatzfelder.alt"
    r = client.post(f"{API}/firmen", json={**firma_daten("Inaktiv Neu GmbH", aehnliche_bestaetigt=True), "zusatzfelder": {"alt": "1"}})
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_inaktiv"
    # Reaktivieren bringt den Wert zurück
    sql("UPDATE feld_definition SET aktiv = true WHERE code = 'alt'")
    assert client.get(pfad).json()["zusatzfelder"] == {"alt": "X-17", "neu": "2"}
    sql("UPDATE feld_definition SET aktiv = false WHERE code = 'alt'")
    r = client.patch(pfad, json={"zusatzfelder": {"alt": None}})
    assert r.status_code == 200 and r.json()["zusatzfelder_inaktiv"] == {}


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("K-20")
def test_r03_k20_pflicht_nur_im_formular_website_lead_geht(client, testnutzer, website):  # noqa: F811
    ids = sieben_objekte(client)
    feld_anlegen("lead", "budget", "zahl", pflicht=True)
    feld_anlegen("firma", "region", "text", pflicht=True)
    # Formular: POST /leads ohne Pflichtfeld 422, mit 201
    als(client, "TVK")
    r = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Pflicht KG"})
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_pflicht" and r.json()["details"]["feld"] == "zusatzfelder.budget"
    r = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Pflicht KG", "zusatzfelder": {"budget": 5000}})
    assert r.status_code == 201, r.text
    # Website-Anfrage (K-20) geht trotz Pflichtfeld
    assert senden(client, ANFRAGE).status_code in (200, 201, 202)
    assert sql("SELECT count(*) FROM lead WHERE kanal = 'website'") == 1
    # alter Datensatz ohne Wert: PATCH ohne zusatzfelder geht, Ausgabe nennt das fehlende Feld
    als(client, "TVK")
    r = client.patch(f"{API}/leads/{ids['lead']}", json={"nachricht": "neu"})
    assert r.status_code == 200 and r.json()["zusatzfelder_fehlend"] == ["budget"]
    # PATCH mit zusatzfeldern prüft den zusammengeführten Stand
    feld_anlegen("lead", "notiz2")
    r = client.patch(f"{API}/leads/{ids['lead']}", json={"zusatzfelder": {"notiz2": "x"}})
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_pflicht"
    r = client.patch(f"{API}/leads/{ids['lead']}", json={"zusatzfelder": {"notiz2": "x", "budget": 1}})
    assert r.status_code == 200 and r.json()["zusatzfelder_fehlend"] == []
    # Firma: Formular (POST /firmen, /firmenvorschlaege) mit Pflicht
    als(client, "TID")
    r = client.post(f"{API}/firmen", json=firma_daten("Pflicht Firma GmbH", aehnliche_bestaetigt=True))
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_pflicht"
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Pflicht Vorschlag GmbH", aehnliche_bestaetigt=True))
    assert r.status_code == 422 and r.json()["code"] == "zusatzfeld_pflicht"
    # Lead-Umwandlung legt die Firma ohne Pflichtprüfung an
    als(client, "TID")
    lead_web = sql("SELECT id FROM lead WHERE kanal = 'website'")
    r = client.post(f"{API}/leads/{lead_web}/umwandeln", json={"firma": firma_daten("Web Neu Halle GmbH", aehnliche_bestaetigt=True)})
    assert r.status_code == 200, r.text
    f = client.get(f"{API}/firmen/{r.json()['firma']['id']}").json()
    assert f["zusatzfelder_fehlend"] == ["region"]


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("K-04")
def test_r03_k04_firmenvorschlag_werte_reisen_mit_und_werden_bei_freigabe_verworfen(client, testnutzer):
    feld_anlegen("firma", "region", "auswahl", auswahlliste="klassifizierung")
    feld_anlegen("firma", "notiz_alt")
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json={**firma_daten("Vorschlag Feld GmbH", aehnliche_bestaetigt=True),
                                                      "zusatzfelder": {"region": "a", "notiz_alt": "bleibt nicht"}})
    assert r.status_code == 201, r.text
    assert r.json()["daten"]["zusatzfelder"] == {"region": "a", "notiz_alt": "bleibt nicht"}
    fid = r.json()["id"]
    sql("UPDATE feld_definition SET aktiv = false WHERE code = 'notiz_alt'")
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 200, r.text
    assert r.json()["hinweise"] == ["zusatzfeld_verworfen:notiz_alt"]
    firma = client.get(f"{API}/firmen/{r.json()['ergebnis_id']}").json()
    assert firma["zusatzfelder"] == {"region": "a"} and firma["zusatzfelder_inaktiv"] == {}


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("A-05")
def test_r03_a05_duplizieren_kopiert_nur_aktive_felder_ohne_pflicht(client, testnutzer):
    ids = sieben_objekte(client)
    feld_anlegen("angebot", "rahmenvertrag")
    feld_anlegen("angebot", "alt")
    als(client, "TVK")
    client.patch(f"{API}/angebote/{ids['angebot']}", json={"zusatzfelder": {"rahmenvertrag": "RV-9", "alt": "weg"}})
    r = client.put(f"{API}/angebote/{ids['angebot']}/positionen", json={"positionen": [{"text": "Panel", "menge": 1, "vk_einzel": 10}]})
    assert r.status_code == 200, r.text
    sql("UPDATE feld_definition SET aktiv = false WHERE code = 'alt'")
    feld_anlegen("angebot", "pflichtfeld", pflicht=True)  # Duplizieren prüft keine Pflicht
    r = client.post(f"{API}/angebote/{ids['angebot']}/duplizieren", json={})
    assert r.status_code == 201, r.text
    assert r.json()["zusatzfelder"] == {"rahmenvertrag": "RV-9"} and r.json()["zusatzfelder_inaktiv"] == {}
    assert r.json()["zusatzfelder_fehlend"] == ["pflichtfeld"]
    # Vorlage behält den inaktiven Wert
    assert client.get(f"{API}/angebote/{ids['angebot']}").json()["zusatzfelder_inaktiv"] == {"alt": "weg"}


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("R-01")
def test_r03_r01_datenbankfehler_werden_codes_nicht_500():
    """Läuft die Definition zwischen Prüfung und Speichern weg, meldet der Trigger; die API antwortet mit dem Code."""
    from app.fehler import trigger_fehler

    class Diag:
        message_primary = "zusatzfeld_unbekannt: weg [R-03]"

    class Orig(Exception):
        diag = Diag()

    class E(Exception):
        orig = Orig()

    f = trigger_fehler(E())
    assert (f.status, f.code, f.details) == (422, "zusatzfeld_unbekannt", {"feld": "zusatzfelder.weg"})
    Diag.message_primary = "letzter_admin: Mindestens eine aktive Person [R-01]"
    assert trigger_fehler(E()).code == "letzter_admin" and trigger_fehler(E()).status == 409
    Diag.message_primary = "irgendwas anderes"
    assert trigger_fehler(E()) is None
