"""Abnahme K-14 bis K-20: Fremdsysteme im Testmodus (Adapter `test`), dazu je Dienst der Nachweis,
dass ein echter, nicht angebundener Adapter sauber mit 503 `*_nicht_konfiguriert` antwortet.
Abgeleitet aus ANFORDERUNGEN.md, nur synthetische Daten."""

import hashlib
import hmac
import json
import re

from tests.abnahme._basis import API, als, fehlercode, firma_daten, neue_firma, tag
from tests.hilfen import als_admin, benutzer_id

# ---------------------------------------------------------------- K-14


def _postfach(tmp_path, mails):
    datei = tmp_path / "postfach.json"
    datei.write_text(json.dumps(mails), encoding="utf-8")
    return str(datei)


def _verbinden_und_abgleichen(client, kuerzel="TVK"):
    als(client, kuerzel)
    r = client.post(f"{API}/integrationen/outlook/verbinden", json={})
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/integrationen/outlook/abgleichen")
    assert r.status_code == 200, r.text
    return r.json()


def _ansprechpartner(client, firma_id, nachname, email):
    r = client.post(f"{API}/personen", json={"nachname": nachname, "beschaeftigung": {"firma_id": firma_id, "email": email}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_abnahme_k14_empfangene_und_gesendete_mails_automatisch_zugeordnet(client, testnutzer, umgebung, tmp_path):
    mails = [
        {"internet_message_id": "<ein-1@kunde-a.example>", "richtung": "eingehend", "absender": "eva.ein@kunde-a.example",
         "empfaenger": ["verkauf.test@ecocan.example"], "betreff": "Anfrage Hallenlicht", "gesendet_am": "2026-12-20T10:00:00+01:00"},
        {"internet_message_id": "<aus-1@ecocan.example>", "richtung": "ausgehend", "absender": "verkauf.test@ecocan.example",
         "empfaenger": ["office@kunde-b.example"], "betreff": "Ihr Angebot", "gesendet_am": "2026-12-20T11:00:00+01:00"},
        {"internet_message_id": "<fremd-1@unbekannt.example>", "richtung": "eingehend", "absender": "x@unbekannt.example",
         "empfaenger": ["verkauf.test@ecocan.example"], "betreff": "Werbung", "gesendet_am": "2026-12-20T12:00:00+01:00"},
    ]
    umgebung(M365_ADAPTER="test", M365_TEST_DATEI=_postfach(tmp_path, mails), EMAIL_ABLAGE="alle")
    a = neue_firma(client, "Abnahme Mailkunde A")
    eva = _ansprechpartner(client, a["id"], "Ein", "eva.ein@kunde-a.example")
    b = neue_firma(client, "Abnahme Mailkunde B", email="office@kunde-b.example")
    ergebnis = _verbinden_und_abgleichen(client)
    assert ergebnis["neu"] == 2
    ma = client.get(f"{API}/emails", params={"firma_id": a["id"]}).json()["eintraege"]
    assert [m["betreff"] for m in ma] == ["Anfrage Hallenlicht"] and ma[0]["richtung"] == "eingehend"
    mb = client.get(f"{API}/emails", params={"firma_id": b["id"]}).json()["eintraege"]
    assert [m["betreff"] for m in mb] == ["Ihr Angebot"] and mb[0]["richtung"] == "ausgehend"
    va = client.get(f"{API}/firmen/{a['id']}/verlauf").json()["eintraege"]
    assert va[0]["art"]["code"] == "email" and va[0]["quelle"] == "outlook" and va[0]["person"]["id"] == eva
    # Mails ohne bekannte Firma werden nicht abgelegt
    alle = client.get(f"{API}/emails").json()
    assert alle["gesamt"] == 2


def test_abnahme_k14_keine_doppelten_mails_bei_erneutem_abgleich(client, testnutzer, umgebung, tmp_path):
    mails = [{"internet_message_id": "<d-1@kunde-c.example>", "richtung": "eingehend", "absender": "info@kunde-c.example",
              "empfaenger": ["verkauf.test@ecocan.example"], "betreff": "Doppelt?", "gesendet_am": "2026-12-20T10:00:00+01:00"}]
    umgebung(M365_ADAPTER="test", M365_TEST_DATEI=_postfach(tmp_path, mails), EMAIL_ABLAGE="alle")
    c = neue_firma(client, "Abnahme Mailkunde C", email="info@kunde-c.example")
    _verbinden_und_abgleichen(client, "TVK")
    _verbinden_und_abgleichen(client, "TID")  # dieselbe Mail in einem zweiten Postfach
    assert client.get(f"{API}/emails", params={"firma_id": c["id"]}).json()["gesamt"] == 1
    assert client.get(f"{API}/firmen/{c['id']}/verlauf").json()["gesamt"] == 1


def test_abnahme_k14_schalter_nur_crm_mails(client, testnutzer, umgebung, tmp_path):
    """Offene Frage 'alle Mails oder nur jene aus dem System' ist als Schalter gebaut: nur_crm legt fremde Mails nicht ab."""
    mails = [{"internet_message_id": "<n-1@kunde-d.example>", "richtung": "eingehend", "absender": "info@kunde-d.example",
              "empfaenger": ["verkauf.test@ecocan.example"], "betreff": "Nicht aus dem CRM", "gesendet_am": "2026-12-20T10:00:00+01:00"}]
    umgebung(M365_ADAPTER="test", M365_TEST_DATEI=_postfach(tmp_path, mails), EMAIL_ABLAGE="nur_crm")
    d = neue_firma(client, "Abnahme Mailkunde D", email="info@kunde-d.example")
    ergebnis = _verbinden_und_abgleichen(client)
    assert ergebnis["neu"] == 0 and ergebnis["nicht_aus_crm"] == 1
    assert client.get(f"{API}/emails", params={"firma_id": d["id"]}).json()["gesamt"] == 0


def test_abnahme_k14_echte_anbindung_nicht_konfiguriert(client, testnutzer, umgebung):
    umgebung(M365_ADAPTER="graph")
    als(client, "TVK")
    r = client.post(f"{API}/integrationen/outlook/verbinden", json={})
    assert r.status_code == 503 and fehlercode(r) == "m365_nicht_konfiguriert"


# ---------------------------------------------------------------- K-15


def test_abnahme_k15_ki_zusammenfassung_in_den_verlauf(client, testnutzer):
    f = neue_firma(client, "Abnahme Zusammenfassung")
    als(client, "TVK")
    v = client.post(f"{API}/verlauf", json={
        "firma_id": f["id"], "art": "besuch",
        "text": "Besuch bei Abnahme Zusammenfassung. Herr Lechner ist neuer Einkaufsleiter. Herr Lechner hatte im Herbst einen Herzinfarkt. Nächster Kontakt 15.3."})
    r = client.post(f"{API}/verlauf/{v.json()['id']}/zusammenfassen")
    assert r.status_code == 200, r.text
    z = r.json()["ki_zusammenfassung"]
    assert z and "Einkaufsleiter" in z
    assert "Herzinfarkt" not in z
    assert any(e["kategorie"] == "gesundheit" for e in r.json()["entfernt"])
    gespeichert = client.get(f"{API}/verlauf/{v.json()['id']}").json()
    assert gespeichert["ki_zusammenfassung"] == z


def test_abnahme_k15_sprachnotiz_landet_mit_zusammenfassung_im_verlauf(client, testnutzer):
    f = neue_firma(client, "Abnahme Sprachverlauf GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/sprachnotizen", data={"text": "Telefonat mit Abnahme Sprachverlauf, Angebot für Halle 3 besprochen.", "firma_id": str(f["id"])})
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/entwuerfe/{r.json()['id']}/bestaetigen")
    assert r.status_code == 200, r.text
    eintrag = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"][0]
    assert eintrag["quelle"] == "sprachnotiz" and eintrag["ki_zusammenfassung"]


def test_abnahme_k15_ki_dienst_nicht_konfiguriert(client, testnutzer, umgebung):
    f = neue_firma(client, "Abnahme Ohne KI")
    v = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "text": "Etwas Text."})
    umgebung(KI_ADAPTER="ollama")
    r = client.post(f"{API}/verlauf/{v.json()['id']}/zusammenfassen")
    assert r.status_code == 503 and fehlercode(r) == "ki_nicht_konfiguriert"


# ---------------------------------------------------------------- K-16


def test_abnahme_k16_vorschlag_aus_dem_internet_mit_uid_pruefung(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen/recherche", json={"name": "Leuchten"})
    assert r.status_code == 200, r.text
    v = next(x for x in r.json()["vorschlaege"] if x["daten"]["uid"] == "ATU99000001")
    assert v["uid_pruefung"]["gueltig"] is True and v["uebernahme"] == "anlegen"
    # es wird nichts angelegt, bevor ein Mensch bestätigt
    assert client.get(f"{API}/firmen").json()["gesamt"] == 0
    daten = dict(v["daten"], status="interesse", naechster_kontakt=tag(7), uid_pruefung_id=v["uid_pruefung"]["id"], aehnliche_bestaetigt=True)
    r = client.post(f"{API}/firmen", json=daten)
    assert r.status_code == 201, r.text
    assert r.json()["uid"] == "ATU99000001"


def test_abnahme_k16_suche_nach_website(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen/recherche", json={"website": "https://musterhallen.example"})
    assert r.status_code == 200
    assert any(x["daten"]["uid"] == "ATU99000002" for x in r.json()["vorschlaege"])


def test_abnahme_k16_vorhandene_uid_wird_als_dublette_gemeldet(client, testnutzer):
    neue_firma(client, "Schon Da Leuchten", uid="ATU99000001")
    r = client.post(f"{API}/firmen/recherche", json={"name": "Beispiel Leuchten"})
    v = next(x for x in r.json()["vorschlaege"] if x["daten"]["uid"] == "ATU99000001")
    assert v["dublette"] and v["dublette"]["code"] == "dublette_uid"


def test_abnahme_k16_verkauf_reicht_vorschlag_ein(client, testnutzer):
    als(client, "TVK")
    r = client.post(f"{API}/firmen/recherche", json={"name": "Probe Elektrotechnik"})
    v = next(x for x in r.json()["vorschlaege"] if x["daten"]["uid"] == "ATU99000004")
    assert v["uebernahme"] == "vorschlagen"
    daten = dict(v["daten"], status="interesse", naechster_kontakt=tag(7), uid_pruefung_id=v["uid_pruefung"]["id"], aehnliche_bestaetigt=True)
    r = client.post(f"{API}/firmenvorschlaege", json=daten)
    assert r.status_code == 201, r.text
    assert r.json()["daten"]["vies"]["gueltig"] is True


def test_abnahme_k16_eu_uid_pruefung(client, testnutzer):
    als(client, "TVK")
    assert client.get(f"{API}/uid/ATU99000001/pruefung").json()["gueltig"] is True
    assert client.get(f"{API}/uid/ATU12312312/pruefung").json()["gueltig"] is False


def test_abnahme_k16_echte_dienste_nicht_konfiguriert(client, testnutzer, umgebung):
    als(client, "TID")
    umgebung(VIES_ADAPTER="vies")
    r = client.get(f"{API}/uid/ATU99000001/pruefung")
    assert r.status_code == 503 and fehlercode(r) == "vies_nicht_konfiguriert"
    umgebung(VIES_ADAPTER="test", RECHERCHE_ADAPTER="web")
    r = client.post(f"{API}/firmen/recherche", json={"name": "Leuchten"})
    assert r.status_code == 503 and fehlercode(r) == "recherche_nicht_konfiguriert"


# ---------------------------------------------------------------- K-17

GEHEIM = "abnahme-telefon-geheimnis"


def _telefon_setup(client):
    f = neue_firma(client, "Abnahme Telefonkunde", telefon="+43316123456")
    r = client.post(f"{API}/personen", json={"vorname": "Toni", "nachname": "Telefon", "mobil": "+436641234567",
                                             "beschaeftigung": {"firma_id": f["id"]}})
    return f, r.json()["id"]


def test_abnahme_k17_anrufer_wird_erkannt(client, testnutzer, umgebung):
    umgebung(TELEFON_EREIGNIS_GEHEIMNIS=GEHEIM, TELEFON_ADAPTER="test")
    f, pid = _telefon_setup(client)
    als_admin(client)
    assert client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"nebenstelle": "22"}).status_code == 200
    client.cookies.clear()
    r = client.post(f"{API}/integrationen/telefon/ereignis", headers={"X-Telefon-Geheimnis": GEHEIM},
                    json={"richtung": "eingehend", "rufnummer": "0664 / 123 45 67", "nebenstelle": "22", "anlage_ref": "abn-1"})
    assert r.status_code == 201, r.text
    t = r.json()["treffer"][0]
    assert t["art"] == "person" and t["person"]["id"] == pid and t["firma"]["id"] == f["id"]
    assert r.json()["benutzer_id"] == benutzer_id("TVK")
    # Zentrale mit unbekannter Durchwahl
    r = client.post(f"{API}/integrationen/telefon/ereignis", headers={"X-Telefon-Geheimnis": GEHEIM},
                    json={"richtung": "eingehend", "rufnummer": "0316 123456 99", "anlage_ref": "abn-2"})
    assert r.json()["treffer"][0]["firma"]["id"] == f["id"]
    # Verkäufer sieht seinen Anruf mit erkanntem Anrufer
    als(client, "TVK")
    anrufe = client.get(f"{API}/anrufe").json()["eintraege"]
    assert anrufe and anrufe[0]["erkannt_person"]["id"] == pid
    e = client.get(f"{API}/telefon/erkennen", params={"nummer": "+43 316 123456"}).json()
    assert e["erkannt"]["firma"]["id"] == f["id"]


def test_abnahme_k17_ereignis_ohne_geheimnis_abgelehnt(client, testnutzer, umgebung):
    umgebung(TELEFON_EREIGNIS_GEHEIMNIS=GEHEIM)
    r = client.post(f"{API}/integrationen/telefon/ereignis", headers={"X-Telefon-Geheimnis": "falsch"},
                    json={"richtung": "eingehend", "rufnummer": "+43316123456"})
    assert r.status_code == 401


def test_abnahme_k17_klick_zum_waehlen(client, testnutzer, umgebung):
    umgebung(TELEFON_ADAPTER="test")
    f, pid = _telefon_setup(client)
    als(client, "TVK")
    r = client.post(f"{API}/telefon/waehlen", json={"nummer": "0316 123456", "firma_id": f["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["tel_link"] == "tel:+43316123456" and r.json()["status"] == "gewaehlt"
    umgebung(TELEFON_ADAPTER="tel_link")
    r = client.post(f"{API}/telefon/waehlen", json={"nummer": "0316 123456"})
    assert r.status_code == 200 and r.json()["tel_link"] == "tel:+43316123456"
    umgebung(TELEFON_ADAPTER="echte_anlage")
    r = client.post(f"{API}/telefon/waehlen", json={"nummer": "0316 123456"})
    assert r.status_code == 503 and fehlercode(r) == "telefon_nicht_konfiguriert"


def test_abnahme_k17_telefonnotiz_im_verlauf(client, testnutzer, umgebung):
    umgebung(TELEFON_ADAPTER="test")
    f, pid = _telefon_setup(client)
    als(client, "TVK")
    r = client.post(f"{API}/telefon/testanruf", json={"rufnummer": "+436641234567"})
    assert r.status_code == 201, r.text
    anruf = r.json()
    r = client.post(f"{API}/anrufe/{anruf['id']}/notiz", json={"text": "Rückruf wegen Angebot vereinbart"})
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["art"]["code"] == "telefon" and v["firma"]["id"] == f["id"] and v["anruf_id"] == anruf["id"]
    assert client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"][0]["text"] == "Rückruf wegen Angebot vereinbart"


# ---------------------------------------------------------------- K-18


def test_abnahme_k18_karte_mit_faehnchen_je_kunde(client, testnutzer):
    a = neue_firma(client, "Abnahme Karte Aktiv", geo_breite=48.2, geo_laenge=16.37)
    fa = neue_firma(client, "Abnahme Karte Faellig", geo_breite=47.07, geo_laenge=15.44, besuchsintervall_tage=30)
    i = neue_firma(client, "Abnahme Karte Inaktiv", geo_breite=48.3, geo_laenge=14.29, aktiv=False)
    b = neue_firma(client, "Abnahme Karte Besucht", geo_breite=47.8, geo_laenge=13.04, besuchsintervall_tage=30)
    client.post(f"{API}/verlauf", json={"firma_id": b["id"], "art": "besuch", "text": "Besuch vor Ort"})
    als(client, "TVK")
    r = client.get(f"{API}/karte/firmen")
    assert r.status_code == 200, r.text
    fahnen = {x["id"]: x["fahne"] for x in r.json()["firmen"]}
    assert fahnen[a["id"]] == "aktiv"
    assert fahnen[fa["id"]] == "faellig"
    assert fahnen[i["id"]] == "inaktiv"
    assert fahnen[b["id"]] == "aktiv"
    nur = client.get(f"{API}/karte/firmen", params={"fahne": "faellig"}).json()["firmen"]
    assert [x["id"] for x in nur] == [fa["id"]]


def test_abnahme_k18_routenvorschlag(client, testnutzer):
    wien = neue_firma(client, "Abnahme Route Wien", geo_breite=48.2085, geo_laenge=16.3721)
    graz = neue_firma(client, "Abnahme Route Graz", geo_breite=47.0707, geo_laenge=15.4395)
    stp = neue_firma(client, "Abnahme Route StPoelten", geo_breite=48.2047, geo_laenge=15.6256)
    linz = neue_firma(client, "Abnahme Route Linz", geo_breite=48.3069, geo_laenge=14.2858)
    als(client, "TVK")
    eingabe = {"firma_ids": [graz["id"], linz["id"], stp["id"]], "start": {"breite": 48.2085, "laenge": 16.3721}, "rueckkehr": True}
    r = client.post(f"{API}/touren/vorschlag", json=eingabe)
    assert r.status_code == 200, r.text
    v = r.json()
    reihenfolge = [s["firma"]["id"] for s in v["stopps"]]
    assert sorted(reihenfolge) == sorted(eingabe["firma_ids"])
    # sinnvolle Route ab Wien: St. Pölten und Linz liegen hintereinander, Graz nicht zwischen ihnen
    assert reihenfolge in ([stp["id"], linz["id"], graz["id"]], [graz["id"], linz["id"], stp["id"]])
    assert v["gesamt_km"] > 0
    assert client.post(f"{API}/touren/vorschlag", json=eingabe).json()["stopps"] == v["stopps"]
    r = client.post(f"{API}/touren", json={"datum": tag(5), "firma_ids": eingabe["firma_ids"], "rueckkehr": True, "optimieren": True,
                                           "start": eingabe["start"]})
    assert r.status_code == 201, r.text
    assert any(t["id"] == r.json()["id"] for t in client.get(f"{API}/touren").json())
    assert wien  # Start = Wien


def test_abnahme_k18_routing_nicht_konfiguriert(client, testnutzer, umgebung):
    a = neue_firma(client, "Abnahme Osrm A", geo_breite=48.2, geo_laenge=16.37)
    b = neue_firma(client, "Abnahme Osrm B", geo_breite=47.07, geo_laenge=15.44)
    umgebung(ROUTING_ADAPTER="osrm")
    als(client, "TVK")
    r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [a["id"], b["id"]]})
    assert r.status_code == 503 and fehlercode(r) == "routing_nicht_konfiguriert"


# ---------------------------------------------------------------- K-19


def _mailing_setup(client):
    k = neue_firma(client, "Abnahme Mailing Kunde", typen=["kunde"], ort="Graz")
    l = neue_firma(client, "Abnahme Mailing Lieferant", typen=["lieferant"])
    ja = client.post(f"{API}/personen", json={"anrede": "Frau", "titel": "Dr.", "nachname": "Muster",
                                              "beschaeftigung": {"firma_id": k["id"], "email": "muster@mk.example"}}).json()["id"]
    nein = client.post(f"{API}/personen", json={"anrede": "Herr", "nachname": "Ohnezustimmung",
                                                "beschaeftigung": {"firma_id": k["id"], "email": "ohne@mk.example"}}).json()["id"]
    lief = client.post(f"{API}/personen", json={"nachname": "Liefer", "beschaeftigung": {"firma_id": l["id"], "email": "l@ml.example"}}).json()["id"]
    for p in (ja, lief):
        assert client.patch(f"{API}/personen/{p}", json={"werbung_erlaubt": True}).status_code == 200
    return k, ja, nein


def test_abnahme_k19_serienmail_an_zielgruppe(client, testnutzer, umgebung):
    umgebung(MAIL_ADAPTER="test")
    k, ja, nein = _mailing_setup(client)
    als(client, "TGF")
    r = client.post(f"{API}/mailings", json={"name": "Abnahme Frühjahr", "betreff": "Neuheiten für {{firma.name}}",
                                             "inhalt": "{{briefanrede}},\nwir haben Neues.", "zielgruppe": {"firmentypen": ["kunde"]}})
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    vs = client.get(f"{API}/mailings/{mid}/empfaenger-vorschau").json()
    assert vs["anzahl_empfaenger"] == 1 and vs["anzahl_ausgeschlossen"] == 1
    assert {e["person"]["id"]: e["status"] for e in vs["empfaenger"]} == {ja: "offen", nein: "ausgeschlossen"}
    assert vs["beispiel"]["betreff"] == "Neuheiten für Abnahme Mailing Kunde"
    assert vs["beispiel"]["text"].startswith("Sehr geehrte Frau Dr. Muster")
    assert "/abmelden/" in vs["beispiel"]["text"]
    r = client.post(f"{API}/mailings/{mid}/senden")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "versendet" and r.json()["zaehler"]["gesendet"] == 1
    assert client.post(f"{API}/mailings/{mid}/senden").status_code == 409
    verlauf = client.get(f"{API}/firmen/{k['id']}/verlauf").json()["eintraege"]
    assert verlauf[0]["art"]["code"] == "email" and "Abnahme Frühjahr" in verlauf[0]["betreff"]


def test_abnahme_k19_abmeldung_und_platzhalter(client, testnutzer, umgebung):
    umgebung(MAIL_ADAPTER="test")
    k, ja, nein = _mailing_setup(client)
    als(client, "TGF")
    r = client.post(f"{API}/mailings", json={"name": "Falsch", "betreff": "x", "inhalt": "{{gibt.es.nicht}}", "zielgruppe": {}})
    assert r.status_code == 422 and fehlercode(r) == "platzhalter_unbekannt", r.text
    mid = client.post(f"{API}/mailings", json={"name": "Abnahme Abmelden", "betreff": "Info", "inhalt": "Hallo",
                                               "zielgruppe": {"firmentypen": ["kunde"]}}).json()["id"]
    text = client.get(f"{API}/mailings/{mid}/empfaenger-vorschau").json()["beispiel"]["text"]
    token = re.search(r"/abmelden/([A-Za-z0-9_\-]+)", text).group(1)
    client.cookies.clear()
    assert client.get(f"{API}/abmelden/{token}").status_code == 200
    als(client, "TGF")
    assert client.get(f"{API}/personen/{ja}").json()["werbung_erlaubt"] is False
    assert client.get(f"{API}/mailings/{mid}/empfaenger-vorschau").json()["anzahl_empfaenger"] == 0


def test_abnahme_k19_mailversand_nicht_konfiguriert(client, testnutzer, umgebung):
    k, ja, nein = _mailing_setup(client)
    umgebung(MAIL_ADAPTER="graph")
    als(client, "TGF")
    mid = client.post(f"{API}/mailings", json={"name": "Graph", "betreff": "x", "inhalt": "y", "zielgruppe": {"firmentypen": ["kunde"]}}).json()["id"]
    r = client.post(f"{API}/mailings/{mid}/senden")
    assert r.status_code == 503 and fehlercode(r) == "mailversand_nicht_konfiguriert"


# ---------------------------------------------------------------- K-20

WEB_GEHEIM = "abnahme-website-geheimnis"


def _website(client, daten: dict, geheim=WEB_GEHEIM):
    koerper = json.dumps(daten).encode()
    sig = "sha256=" + hmac.new(geheim.encode(), koerper, hashlib.sha256).hexdigest()
    client.cookies.clear()
    return client.post(f"{API}/integrationen/website/anfrage", content=koerper,
                       headers={"Content-Type": "application/json", "X-Signatur": sig})


def test_abnahme_k20_website_anfrage_wird_automatisch_lead(client, testnutzer, umgebung):
    umgebung(WEBSITE_SECRET=WEB_GEHEIM)
    anfrage = {"anfrage_id": "web-abn-1", "firma": "Abnahme Hallenbau GmbH", "name": "Hanna Hall",
               "email": "hanna@hallenbau.example", "telefon": "0316 555", "nachricht": "Bitte um Angebot LED-Halle"}
    r = _website(client, anfrage)
    assert r.status_code == 201, r.text
    lid = r.json()["lead_id"]
    r2 = _website(client, anfrage)
    assert r2.status_code == 200 and r2.json()["lead_id"] == lid and r2.json()["neu"] is False
    als(client, "TID")
    lead = client.get(f"{API}/leads/{lid}").json()
    assert lead["kanal"] == "website" and lead["quelle"]["code"] == "website" and lead["status"] == "neu"
    assert lead["firmenname"] == "Abnahme Hallenbau GmbH" and lead["kontaktname"] == "Hanna Hall"
    assert client.get(f"{API}/leads").json()["gesamt"] == 1
    arten = [b["art"] for b in client.get(f"{API}/benachrichtigungen").json()["eintraege"]]
    assert "website_anfrage" in arten


def test_abnahme_k20_falsche_signatur_abgelehnt(client, testnutzer, umgebung):
    umgebung(WEBSITE_SECRET=WEB_GEHEIM)
    r = _website(client, {"firma": "Boese", "nachricht": "x"}, geheim="falsch")
    assert r.status_code == 401
    als(client, "TID")
    assert client.get(f"{API}/leads").json()["gesamt"] == 0


def test_abnahme_k20_lead_wird_firma(client, testnutzer, umgebung):
    umgebung(WEBSITE_SECRET=WEB_GEHEIM)
    lid = _website(client, {"anfrage_id": "web-abn-2", "firma": "Abnahme Neukunde Web", "nachricht": "Anfrage Büroleuchten"}).json()["lead_id"]
    als(client, "TID")
    r = client.post(f"{API}/leads/{lid}/umwandeln", json={"firma": firma_daten("Abnahme Neukunde Web", aehnliche_bestaetigt=True), "notiz_uebernehmen": True})
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis"] == "umgewandelt"
    fid = r.json()["firma"]["id"]
    f = client.get(f"{API}/firmen/{fid}").json()
    assert f["lead_quelle"]["code"] == "website"
    assert "Büroleuchten" in client.get(f"{API}/firmen/{fid}/verlauf").json()["eintraege"][0]["text"]


def test_abnahme_k20_ohne_geheimnis_nicht_konfiguriert(client, testnutzer, umgebung):
    umgebung(WEBSITE_SECRET="")
    r = _website(client, {"firma": "X", "nachricht": "y"})
    assert r.status_code == 503 and fehlercode(r) == "website_nicht_konfiguriert"


def test_abnahme_k14_nur_crm_legt_antwort_auf_crm_mail_ab(client, testnutzer, umgebung, tmp_path):
    """nur_crm: Antwort auf eine aus dem CRM gesendete Mail wird abgelegt (In-Reply-To)."""
    umgebung(MAIL_ADAPTER="test")
    k, ja, nein = _mailing_setup(client)
    als(client, "TGF")
    mid = client.post(f"{API}/mailings", json={"name": "Abnahme Ausgang", "betreff": "Info", "inhalt": "Hallo",
                                               "zielgruppe": {"firmentypen": ["kunde"]}}).json()["id"]
    assert client.post(f"{API}/mailings/{mid}/senden").status_code == 200
    gesendet = client.get(f"{API}/emails", params={"firma_id": k["id"]}).json()["eintraege"]
    assert len(gesendet) == 1 and gesendet[0]["herkunft"] == "crm"
    msgid = gesendet[0]["internet_message_id"]
    mails = [{"internet_message_id": "<antwort-1@mk.example>", "richtung": "eingehend", "absender": "muster@mk.example",
              "empfaenger": ["gf.test@ecocan.example"], "betreff": "AW: Info", "gesendet_am": "2026-12-21T10:00:00+01:00",
              "in_reply_to": msgid, "references": [msgid]}]
    umgebung(M365_ADAPTER="test", M365_TEST_DATEI=_postfach(tmp_path, mails), EMAIL_ABLAGE="nur_crm")
    ergebnis = _verbinden_und_abgleichen(client, "TGF")
    assert ergebnis["neu"] == 1, ergebnis
    betreffe = [m["betreff"] for m in client.get(f"{API}/emails", params={"firma_id": k["id"]}).json()["eintraege"]]
    assert "AW: Info" in betreffe
