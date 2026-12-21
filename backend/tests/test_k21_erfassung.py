"""Erfassung per Sprache: Entwurf -> Zusammenfassung -> Bestätigung -> Verlauf, Freigabe, Lead,
nächster Kontakt [K-21] [T-08] [K-04]. Nur synthetische Namen."""

from datetime import date

import pytest
from sqlalchemy import func, literal_column, select, table, text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen

pytestmark = pytest.mark.anforderung("K-21")

BEISPIELSATZ = (
    "War gerade bei Firma Testbau Nord, kein Projekt, aber Tipp: Nachbarfirma Musterhallen GmbH baut neue Halle, "
    "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März. Er hatte übrigens eine Operation am Knie."
)
ERFASSUNGS_TABELLEN = (
    "erfassung_entwurf", "verlaufseintrag", "lead", "freigabe", "aenderungsprotokoll", "benachrichtigung", "person", "beschaeftigung",
)


def zaehlen(tabelle: str) -> int:
    with neue_sitzung() as s:
        return s.scalar(select(func.count()).select_from(table(tabelle)))


def sensibles_gespeichert(*woerter: str) -> list[str]:
    """Durchsucht alle Tabellen, in die die Erfassung schreibt (inkl. Änderungsprotokoll), als Text."""
    treffer = []
    with neue_sitzung() as s:
        for t in ERFASSUNGS_TABELLEN:
            x = table(t).alias("x")
            for w in woerter:
                n = s.scalar(select(func.count()).select_from(x).where(literal_column("x::text").ilike(f"%{w}%")))
                if n:
                    treffer.append(f"{t}:{w}")
    return treffer


def sprachnotiz(client, text_: str, **felder) -> dict:
    r = client.post(f"{API}/sprachnotizen", data={"text": text_, **{k: str(v) for k, v in felder.items()}})
    assert r.status_code == 201, r.text
    return r.json()


def bestaetigen(client, entwurf_id: int):
    return client.post(f"{API}/entwuerfe/{entwurf_id}/bestaetigen")


def ansprechpartner_anlegen(client, firma_id: int, nachname: str, funktion: str, kuerzel: str = "TID") -> dict:
    als(client, kuerzel)
    r = client.post(
        f"{API}/personen",
        json={"anrede": "Herr", "nachname": nachname, "beschaeftigung": {"firma_id": firma_id, "funktion": funktion}},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_k21_beispielsatz_abnahme_entwurf_bestaetigung_verlauf_freigabe_lead_naechster_kontakt(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")  # Verkauf: firma.bearbeiten + firma.vorschlagen, nicht person.freigeben
    e = sprachnotiz(client, BEISPIELSATZ)

    # Entwurf mit Zusammenfassung zum Vorlesen
    assert e["status"] == "entwurf" and e["kanal"] == "app_sprachnotiz"
    assert e["erkannte_firma"] == {"id": firma["id"], "name": "Testbau Nord GmbH"}
    assert [a["typ"] for a in e["aktionen"]] == ["notiz", "person_vorschlag", "lead", "naechster_kontakt"]
    z = e["zusammenfassung"]
    for teil in ("Testbau Nord", "Beispielmann", "Einkaufsleiter", "Musterhallen GmbH", "Kundentipp", "März", "Datenschutz", "speichern"):
        assert teil in z, (teil, z)
    assert e["entfernt"] == [{"kategorie": "gesundheit", "hinweis": "Angabe zur Gesundheit", "anzahl": 1}]
    assert "Knie" not in str(e) and "Operation" not in str(e)

    # vor der Bestätigung ist nichts gespeichert
    assert zaehlen("verlaufseintrag") == 0 and zaehlen("freigabe") == 0 and zaehlen("lead") == 0
    assert client.get(f"{API}/firmen/{firma['id']}").json()["naechster_kontakt"] == firma["naechster_kontakt"]

    r = bestaetigen(client, e["id"])
    assert r.status_code == 200, r.text
    fertig = r.json()
    assert fertig["status"] == "ausgefuehrt" and fertig["bestaetigt_am"] and fertig["ausgefuehrt_am"]
    assert {x["tabelle"] for x in fertig["ergebnis"]} == {"verlaufseintrag", "freigabe", "lead", "firma"}

    # Notiz im Verlauf
    verlauf = client.get(f"{API}/firmen/{firma['id']}/verlauf").json()["eintraege"]
    assert len(verlauf) == 1
    assert verlauf[0]["quelle"] == "sprachnotiz" and verlauf[0]["art"]["code"] == "besuch"
    assert "Tipp" in verlauf[0]["text"] and verlauf[0]["erfasst_von"]["kuerzel"] == "TVK"

    # neuer Ansprechpartner nur als Freigabe (K-04), noch keine Person
    freigaben = client.get(f"{API}/freigaben", params={"status": "offen"}).json()["eintraege"]
    assert len(freigaben) == 1
    f = freigaben[0]
    assert f["typ"] == "person_anlage" and f["erforderliches_recht"] == "person.freigeben" and f["entwurf_id"] == e["id"]
    assert (f["daten"]["nachname"], f["daten"]["funktion"], f["daten"]["firma_id"]) == ("Beispielmann", "Einkaufsleiter", firma["id"])
    assert zaehlen("person") == 0
    assert client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 403

    # Tipp als Lead mit Quelle Kundentipp und Tippgeber
    leads = client.get(f"{API}/leads").json()["eintraege"]
    assert len(leads) == 1
    lead = leads[0]
    assert lead["quelle"]["code"] == "kundentipp" and lead["kanal"] == "sprachnotiz"
    assert lead["tippgeber_firma"] == {"id": firma["id"], "name": "Testbau Nord GmbH"}
    assert lead["firmenname"] == "Musterhallen GmbH" and lead["nachricht"] == "baut neue Halle"
    assert lead["status"] == "neu" and lead["erstellt_von"]["kuerzel"] == "TVK"

    # nächster Kontakt im März
    nk = date.fromisoformat(client.get(f"{API}/firmen/{firma['id']}").json()["naechster_kontakt"])
    assert nk.month == 3 and nk > date.today()

    # Gesundheitsangabe nirgends gespeichert (auch nicht im Entwurf oder im Änderungsprotokoll)
    assert sensibles_gespeichert("Knie", "Operation") == []

    # Freigabe durch den Innendienst legt Person und Beschäftigung an
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "freigegeben" and r.json()["ergebnis_tabelle"] == "beschaeftigung"
    ap = client.get(f"{API}/firmen/{firma['id']}/ansprechpartner").json()
    assert [(x["anrede"], x["nachname"], x["funktion"]) for x in ap] == [("Herr", "Beispielmann", "Einkaufsleiter")]


def test_k21_geaenderter_ansprechpartner_wird_freigabe(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    person = ansprechpartner_anlegen(client, firma["id"], "Beispielmann", "Einkauf")
    als(client, "TVK")
    e = sprachnotiz(client, "Telefonat mit Firma Testbau Nord, Herr Beispielmann ist neuer Einkaufsleiter, Herr Beispielmann geht im Juni in Pension.")
    aktionen = [a for a in e["aktionen"] if a["typ"].startswith("person")]
    assert len(aktionen) == 1 and aktionen[0]["typ"] == "person_aenderung_vorschlag"
    assert aktionen[0]["person_id"] == person["id"]
    assert bestaetigen(client, e["id"]).status_code == 200

    # noch unverändert, nur Freigabe person_aenderung offen
    ap = client.get(f"{API}/firmen/{firma['id']}/ansprechpartner").json()
    assert ap[0]["funktion"] == "Einkauf"
    f = client.get(f"{API}/freigaben", params={"status": "offen", "typ": "person_aenderung"}).json()["eintraege"]
    assert len(f) == 1 and f[0]["erforderliches_recht"] == "person.freigeben"
    assert f[0]["daten"]["aenderungen"]["funktion"] == "Einkaufsleiter"
    assert f[0]["daten"]["vorher"]["funktion"] == "Einkauf"

    als(client, "TID")
    r = client.post(f"{API}/freigaben/{f[0]['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    ap = client.get(f"{API}/firmen/{firma['id']}/ansprechpartner").json()
    assert ap[0]["funktion"] == "Einkaufsleiter"
    # geschäftlich relevante Privatangabe (Pensionierung) bleibt als Notiz der Person
    assert "Pension" in client.get(f"{API}/personen/{person['id']}").json()["notiz"]
    assert zaehlen("person") == 1  # keine Doppeleinträge


def test_k21_ausgeschiedener_ansprechpartner_endet_erst_nach_freigabe(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    ansprechpartner_anlegen(client, firma["id"], "Altmann", "Technik")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Testbau Nord, Herr Altmann ist nicht mehr bei der Firma.")
    a = next(x for x in e["aktionen"] if x["typ"] == "person_aenderung_vorschlag")
    assert a["aenderungen"]["bis"]
    assert bestaetigen(client, e["id"]).status_code == 200
    assert len(client.get(f"{API}/firmen/{firma['id']}/ansprechpartner").json()) == 1
    als(client, "TID")
    f = client.get(f"{API}/freigaben", params={"status": "offen"}).json()["eintraege"][0]
    assert client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    assert client.get(f"{API}/firmen/{firma['id']}/ansprechpartner").json() == []


def test_k21_abgelaufener_entwurf_nicht_bestaetigbar(client, testnutzer):
    firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Testbau Nord, nächster Kontakt nächste Woche.")
    with neue_sitzung() as s:
        s.execute(text("UPDATE erfassung_entwurf SET ablauf_am = now() - interval '1 minute' WHERE id = :i"), {"i": e["id"]})
        s.commit()
    r = bestaetigen(client, e["id"])
    assert r.status_code == 409 and r.json()["code"] == "entwurf_abgelaufen"
    assert client.get(f"{API}/entwuerfe/{e['id']}").json()["status"] == "abgelaufen"
    assert client.patch(f"{API}/entwuerfe/{e['id']}", json={"text": "neu"}).status_code == 409
    assert zaehlen("verlaufseintrag") == 0


def test_k21_entwurf_laeuft_nach_30_minuten_ab(client, testnutzer):
    als(client, "TVK")
    e = sprachnotiz(client, "Kurze Notiz ohne Firma.")
    with neue_sitzung() as s:
        minuten = s.execute(
            text("SELECT extract(epoch FROM ablauf_am - erstellt_am) / 60 FROM erfassung_entwurf WHERE id = :i"), {"i": e["id"]}
        ).scalar_one()
    assert round(float(minuten)) == 30


def test_k21_fremder_nutzer_kann_nicht_bestaetigen(client, testnutzer):
    firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Testbau Nord, alles gut.")
    als(client, "TGF")  # Geschäftsführung, alle Rechte, aber nicht Ersteller
    assert bestaetigen(client, e["id"]).status_code == 404
    assert client.get(f"{API}/entwuerfe/{e['id']}").status_code == 404
    assert client.patch(f"{API}/entwuerfe/{e['id']}", json={"text": "x"}).status_code == 404
    assert client.post(f"{API}/entwuerfe/{e['id']}/verwerfen").status_code == 404
    assert client.get(f"{API}/entwuerfe").json()["gesamt"] == 0
    als(client, "TVK")
    assert client.get(f"{API}/entwuerfe/{e['id']}").json()["status"] == "entwurf"
    assert zaehlen("verlaufseintrag") == 0


def test_k21_bestaetigen_mit_rechten_des_nutzers(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TEA")  # Externe Akquise: kein firma.bearbeiten
    e = sprachnotiz(client, "Besuch bei Firma Testbau Nord, Interesse an LED-Umrüstung.")
    r = bestaetigen(client, e["id"])
    assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.bearbeiten"
    assert client.get(f"{API}/entwuerfe/{e['id']}").json()["status"] == "entwurf"
    assert zaehlen("verlaufseintrag") == 0
    # nur der Tipp (Lead) ist mit firma.vorschlagen erlaubt
    r = client.patch(f"{API}/entwuerfe/{e['id']}", json={"aktionen": [{"typ": "lead", "firmenname": "Hallenbau Ost", "nachricht": "plant Halle"}]})
    assert r.status_code == 200, r.text
    assert r.json()["aktionen"][0]["tippgeber_firma_id"] == firma["id"]
    assert bestaetigen(client, e["id"]).status_code == 200
    assert zaehlen("lead") == 1


def test_k21_r02_nicht_sichtbare_firma_wird_nicht_erkannt(client, testnutzer):
    firma = firma_anlegen(client, "Geheimbau Süd GmbH")
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Geheimbau Süd, alles gut.")
    assert e["erkannte_firma"] is None and e["hinweise"]
    r = bestaetigen(client, e["id"])
    assert r.status_code == 422 and r.json()["code"] == "firma_fehlt"
    r = client.post(f"{API}/sprachnotizen", data={"text": "Notiz", "firma_id": str(firma["id"])})
    assert r.status_code == 404
    assert client.patch(f"{API}/entwuerfe/{e['id']}", json={"firma_id": firma["id"]}).status_code == 404


def test_k21_doppelt_bestaetigen_speichert_nur_einmal(client, testnutzer):
    firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    e = sprachnotiz(client, BEISPIELSATZ)
    assert bestaetigen(client, e["id"]).status_code == 200
    r = bestaetigen(client, e["id"])
    assert r.status_code == 409 and r.json()["code"] == "entwurf_nicht_offen"
    assert zaehlen("verlaufseintrag") == 1 and zaehlen("lead") == 1 and zaehlen("freigabe") == 1
    # derselbe Tipp und Vorschlag noch einmal: keine Doppeleinträge
    e2 = sprachnotiz(client, BEISPIELSATZ)
    ergebnis = bestaetigen(client, e2["id"]).json()["ergebnis"]
    assert zaehlen("lead") == 1 and zaehlen("freigabe") == 1
    assert sum(1 for x in ergebnis if x.get("bereits_offen")) == 2


def test_k21_korrigieren_firma_waehlen_und_datenschutz_bei_korrektur(client, testnutzer):
    firma = firma_anlegen(client, "Lichtwerk Pichler KG")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Unbekannt, Frau Huber ist neue Technikerin, wieder melden nächste Woche.")
    assert e["erkannte_firma"] is None
    assert bestaetigen(client, e["id"]).json()["code"] == "firma_fehlt"
    r = client.patch(f"{API}/entwuerfe/{e['id']}", json={"firma_id": firma["id"]})
    assert r.status_code == 200, r.text
    k = r.json()
    assert k["erkannte_firma"]["id"] == firma["id"]
    assert {a["typ"] for a in k["aktionen"]} == {"notiz", "person_vorschlag", "naechster_kontakt"}
    assert all(a.get("firma_id") == firma["id"] for a in k["aktionen"])
    assert "Lichtwerk Pichler KG" in k["zusammenfassung"]
    # Korrektur per Text: sensible Angabe wird auch hier entfernt
    r = client.patch(f"{API}/entwuerfe/{e['id']}", json={"text": "Besuch bei Firma Lichtwerk Pichler. Frau Huber ist schwanger."})
    k = r.json()
    assert "schwanger" not in str(k) and k["entfernt"][0]["kategorie"] == "gesundheit"
    # Korrektur per Aktion mit sensibler Angabe
    r = client.patch(
        f"{API}/entwuerfe/{e['id']}",
        json={"aktionen": [{"typ": "notiz", "text": "Angebot besprochen. Er ist Parteimitglied bei der ÖVP."}]},
    )
    k = r.json()
    assert k["aktionen"][0]["text"] == "Angebot besprochen."
    assert {x["kategorie"] for x in k["entfernt"]} == {"gesundheit", "politik"}
    assert bestaetigen(client, e["id"]).status_code == 200
    assert sensibles_gespeichert("schwanger", "ÖVP", "Parteimitglied") == []


def test_k21_verwerfen_speichert_nichts(client, testnutzer):
    firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    e = sprachnotiz(client, BEISPIELSATZ)
    r = client.post(f"{API}/entwuerfe/{e['id']}/verwerfen")
    assert r.status_code == 200 and r.json()["status"] == "verworfen"
    assert bestaetigen(client, e["id"]).status_code == 409
    assert zaehlen("verlaufseintrag") == 0 and zaehlen("lead") == 0 and zaehlen("freigabe") == 0


def test_k21_audio_wird_transkribiert_und_nicht_gespeichert(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    gesprochen = "Besuch bei Firma Testbau Nord, nächster Besuch im März."
    r = client.post(f"{API}/sprachnotizen", files={"audio": ("aufnahme.webm", gesprochen.encode(), "audio/webm")})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["eingabe_text"] == gesprochen and e["erkannte_firma"]["id"] == firma["id"]
    with neue_sitzung() as s:
        spalten = s.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = 'erfassung_entwurf' AND data_type = 'bytea'")
        ).all()
    assert spalten == []  # es gibt keinen Ort für Audio
    assert client.post(f"{API}/sprachnotizen", data={}).json()["code"] == "eingabe_fehlt"


def test_k21_ki_dienst_nicht_konfiguriert_503(client, testnutzer, monkeypatch):
    from app.config import einstellungen

    monkeypatch.setenv("KI_ADAPTER", "ollama")
    einstellungen.cache_clear()
    try:
        als(client, "TVK")
        r = client.post(f"{API}/sprachnotizen", data={"text": "Besuch bei Firma X."})
        assert r.status_code == 503 and r.json()["code"] == "ki_nicht_konfiguriert"
        assert "nicht konfiguriert" in r.json()["meldung"]
    finally:
        monkeypatch.undo()
        einstellungen.cache_clear()
    assert zaehlen("erfassung_entwurf") == 0


@pytest.mark.anforderung("T-08")
def test_k21_t08_einzelaktion_als_entwurf(client, testnutzer):
    firma = firma_anlegen(client, "Testbau Nord GmbH")
    als(client, "TVK")
    r = client.post(
        f"{API}/entwuerfe",
        json={
            "werkzeug": "naechsten_kontakt_setzen",
            "firma_id": firma["id"],
            "aktionen": [{"typ": "naechster_kontakt", "datum": "2027-02-01"}, {"typ": "notiz", "text": "Rückruf vereinbart"}],
        },
    )
    assert r.status_code == 201, r.text
    e = r.json()
    assert "1. Februar 2027" in e["zusammenfassung"]
    assert client.get(f"{API}/firmen/{firma['id']}").json()["naechster_kontakt"] == firma["naechster_kontakt"]
    assert bestaetigen(client, e["id"]).status_code == 200
    assert client.get(f"{API}/firmen/{firma['id']}").json()["naechster_kontakt"] == "2027-02-01"
    r = client.post(f"{API}/entwuerfe", json={"aktionen": [{"typ": "unbekannt"}]})
    assert r.status_code == 422


@pytest.mark.anforderung("K-12")
def test_k21_k12_leads_anlegen_lesen_aendern_mit_r02(client, testnutzer):
    tippgeber = firma_anlegen(client, "Tippgeber Bau GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/leads", json={"quelle": "kundentipp", "firmenname": "Hallen Neu KG", "tippgeber_firma_id": tippgeber["id"]})
    assert r.status_code == 201, r.text
    lead = r.json()
    assert lead["kanal"] == "manuell" and lead["quelle"]["code"] == "kundentipp"
    assert client.post(f"{API}/leads", json={"quelle": "kundentipp"}).json()["code"] == "inhalt_fehlt"
    assert client.post(f"{API}/leads", json={"quelle": "gibtsnicht", "firmenname": "x"}).json()["code"] == "auswahlwert_unbekannt"
    r = client.patch(f"{API}/leads/{lead['id']}", json={"status": "in_bearbeitung", "zugewiesen_an": benutzer_id("TVK")})
    assert r.status_code == 200 and r.json()["status"] == "in_bearbeitung"
    assert client.patch(f"{API}/leads/{lead['id']}", json={"status": "umgewandelt"}).status_code == 422
    assert client.get(f"{API}/leads", params={"quelle": "kundentipp"}).json()["gesamt"] == 1
    # R-02: ohne firma.lesen_alle sieht TEA den fremden Lead nicht
    recht_entziehen(client, "TEA", "firma.lesen_alle")
    als(client, "TEA")
    assert client.get(f"{API}/leads").json()["gesamt"] == 0
    assert client.get(f"{API}/leads/{lead['id']}").status_code == 404
    # TEA hat kein firma.bearbeiten
    assert client.patch(f"{API}/leads/{lead['id']}", json={"status": "verworfen"}).status_code == 403


def test_k21_einrichtungen_des_gesundheitswesens_sind_kunden_und_bleiben(client, testnutzer):
    """[K-21] Der Datenschutz-Filter entfernt Angaben über Personen, nicht Krankenhäuser als Kunden."""
    firma = firma_anlegen(client, "Krankenhaus Nord")
    als(client, "TVK")
    e = sprachnotiz(client, "Besuch bei Firma Krankenhaus Nord, Tipp: Klinikum Süd plant neue OP-Beleuchtung, nächster Besuch im April.")
    assert e["entfernt"] == []
    assert e["erkannte_firma"]["id"] == firma["id"]
    lead = next(a for a in e["aktionen"] if a["typ"] == "lead")
    assert (lead["firmenname"], lead["nachricht"]) == ("Klinikum Süd", "plant neue OP-Beleuchtung")
    assert bestaetigen(client, e["id"]).status_code == 200
    assert client.get(f"{API}/leads").json()["eintraege"][0]["firmenname"] == "Klinikum Süd"


def test_k21_audio_nur_erlaubte_formate_und_grenze_in_details(client, testnutzer, monkeypatch):
    als(client, "TVK")
    r = client.post(f"{API}/sprachnotizen", files={"audio": ("a.txt", b"Hallo", "text/plain")})
    assert r.status_code == 415 and r.json()["code"] == "audio_format_unbekannt"
    assert {"audio/webm", "audio/mp4", "audio/m4a", "audio/ogg", "audio/wav"} <= set(r.json()["details"]["erlaubt"])
    r = client.post(f"{API}/sprachnotizen", files={"audio": ("a.webm", "War bei Firma X.".encode(), "audio/webm;codecs=opus")})
    assert r.status_code == 201, r.text
    from app.config import einstellungen

    monkeypatch.setenv("AUDIO_MAX_BYTES", "10")
    einstellungen.cache_clear()
    try:
        r = client.post(f"{API}/sprachnotizen", files={"audio": ("a.m4a", b"x" * 11, "audio/m4a")})
    finally:
        monkeypatch.delenv("AUDIO_MAX_BYTES")
        einstellungen.cache_clear()
    assert r.status_code == 413 and r.json()["code"] == "audio_zu_gross" and r.json()["details"]["max_bytes"] == 10
