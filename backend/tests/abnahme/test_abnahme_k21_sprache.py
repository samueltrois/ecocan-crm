"""Abnahme K-21: Erfassung per Sprache unterwegs (REST-Seite; MCP-Seite in test_abnahme_t08_mcp.py).

Jeder Teilsatz des Wortlauts ist ein eigenes Kriterium. Test-Adapter für KI und Transkription (ohne Netz).
Nur synthetische Daten.
"""

from datetime import date

from sqlalchemy import text

from app.db import neue_sitzung
from tests.abnahme._basis import API, als, fehlercode, heute, neue_firma, tag

BEISPIEL = (
    "War gerade bei Firma Testbau Nord, kein Projekt, aber Tipp: Nachbarfirma Musterhallen baut neue Halle, "
    "Herr Beispielmann ist neuer Einkaufsleiter, nächster Besuch im März"
)

# feste Abfragen (keine zusammengesetzten SQL-Texte)
ZAEHLEN = {
    "verlaufseintrag": "SELECT count(*) FROM verlaufseintrag",
    "lead": "SELECT count(*) FROM lead",
    "freigabe": "SELECT count(*) FROM freigabe",
    "person": "SELECT count(*) FROM person",
    "dokument": "SELECT count(*) FROM dokument",
    "person_anlage": "SELECT count(*) FROM freigabe WHERE typ = 'person_anlage'",
}
SUCHE_SENSIBEL = {
    "erfassung_entwurf": "SELECT count(*) FROM erfassung_entwurf t WHERE t::text ILIKE :m",
    "verlaufseintrag": "SELECT count(*) FROM verlaufseintrag t WHERE t::text ILIKE :m",
    "lead": "SELECT count(*) FROM lead t WHERE t::text ILIKE :m",
    "freigabe": "SELECT count(*) FROM freigabe t WHERE t::text ILIKE :m",
    "person": "SELECT count(*) FROM person t WHERE t::text ILIKE :m",
    "firma": "SELECT count(*) FROM firma t WHERE t::text ILIKE :m",
    "aenderungsprotokoll": "SELECT count(*) FROM aenderungsprotokoll t WHERE t::text ILIKE :m",
}


def _zaehlen(was: str) -> int:
    with neue_sitzung() as s:
        return s.execute(text(ZAEHLEN[was])).scalar_one()


def _sprachnotiz(client, kuerzel="TVK", **felder):
    als(client, kuerzel)
    r = client.post(f"{API}/sprachnotizen", data=felder)
    assert r.status_code == 201, r.text
    return r.json()


def _typen(entwurf):
    return {a["typ"]: a for a in entwurf["aktionen"]}


def _maerz(d: str) -> bool:
    x = date.fromisoformat(d)
    return x.month == 3 and x > date.today()


def test_abnahme_k21_beispielsatz_wird_vollstaendig_zugeordnet(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    neue_firma(client, "Ganz Andere Firma Süd")
    e = _sprachnotiz(client, text=BEISPIEL)
    assert e["status"] == "entwurf"
    assert e["erkannte_firma"]["id"] == x["id"]  # erkennt die Firma
    a = _typen(e)
    assert {"notiz", "lead", "person_vorschlag", "naechster_kontakt"} <= set(a), e["aktionen"]
    # Notiz im Verlauf der besuchten Firma
    assert a["notiz"].get("firma_id") in (None, x["id"])
    # Tipp als neuer Lead mit Lead-Quelle Kundentipp und Verweis auf den Tippgeber
    assert "Musterhallen" in (a["lead"]["firmenname"] or "")
    assert "Halle" in (a["lead"]["nachricht"] or "")
    assert a["lead"].get("quelle", "kundentipp") == "kundentipp"
    assert a["lead"].get("tippgeber_firma_id") in (None, x["id"])
    # neuer Ansprechpartner
    assert a["person_vorschlag"]["nachname"] == "Beispielmann"
    assert a["person_vorschlag"]["anrede"] == "Herr"
    assert "einkaufsleit" in (a["person_vorschlag"]["funktion"] or "").lower()
    # nächster Kontakt im März
    assert _maerz(a["naechster_kontakt"]["datum"])


def test_abnahme_k21_vor_dem_speichern_zusammenfassung_und_nichts_gespeichert(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH", naechster_kontakt=heute())
    e = _sprachnotiz(client, text=BEISPIEL)
    z = e["zusammenfassung"]
    for teil in ("Testbau Nord", "Musterhallen", "Beispielmann"):
        assert teil in z, (teil, z)
    assert "?" in z  # fragt nach Bestätigung
    # nichts gespeichert außer dem Entwurf
    for was in ("verlaufseintrag", "lead", "freigabe", "person"):
        assert _zaehlen(was) == 0, was
    assert client.get(f"{API}/firmen/{x['id']}").json()["naechster_kontakt"] == heute()


def test_abnahme_k21_nach_bestaetigung_alles_zugeordnet(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text=BEISPIEL)
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ausgefuehrt"

    verlauf = client.get(f"{API}/firmen/{x['id']}/verlauf").json()["eintraege"]
    assert len(verlauf) == 1
    assert verlauf[0]["quelle"] == "sprachnotiz" and verlauf[0]["erfasst_von"]["kuerzel"] == "TVK"

    leads = client.get(f"{API}/leads", params={"tippgeber_firma_id": x["id"]}).json()["eintraege"]
    assert len(leads) == 1
    assert leads[0]["quelle"]["code"] == "kundentipp"
    assert leads[0]["tippgeber_firma"]["id"] == x["id"]
    assert "Musterhallen" in leads[0]["firmenname"]
    assert leads[0]["status"] == "neu"

    # neuer Ansprechpartner nur als Vorschlag zur Freigabe (K-04)
    assert _zaehlen("person") == 0
    assert client.get(f"{API}/firmen/{x['id']}/ansprechpartner").json() == []
    assert _maerz(client.get(f"{API}/firmen/{x['id']}").json()["naechster_kontakt"])

    als(client, "TID")
    offen = client.get(f"{API}/freigaben", params={"status": "offen", "typ": "person_anlage"}).json()["eintraege"]
    assert len(offen) == 1 and offen[0]["daten"]["nachname"] == "Beispielmann" and offen[0]["daten"]["firma_id"] == x["id"]
    r = client.post(f"{API}/freigaben/{offen[0]['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    ap = client.get(f"{API}/firmen/{x['id']}/ansprechpartner").json()
    assert [a["nachname"] for a in ap] == ["Beispielmann"]
    assert "einkaufsleit" in ap[0]["funktion"].lower()


def test_abnahme_k21_geaenderter_ansprechpartner_als_aenderungsvorschlag(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    r = client.post(f"{API}/personen", json={"anrede": "Frau", "nachname": "Altmann",
                                             "beschaeftigung": {"firma_id": x["id"], "funktion": "Einkauf"}})
    pid = r.json()["id"]
    e = _sprachnotiz(client, text="War gerade bei Firma Testbau Nord. Frau Altmann geht im Juni in Pension, Nachfolger ist Herr Neumann.")
    a = _typen(e)
    assert "person_aenderung_vorschlag" in a, e["aktionen"]
    assert a["person_aenderung_vorschlag"]["person_id"] == pid
    assert "pension" in str(a["person_aenderung_vorschlag"]["aenderungen"]).lower()
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 200, r.text
    # Änderung erst nach Freigabe
    assert "pension" not in (client.get(f"{API}/personen/{pid}").json()["notiz"] or "").lower()
    als(client, "TID")
    fr = client.get(f"{API}/freigaben", params={"status": "offen", "typ": "person_aenderung"}).json()["eintraege"]
    assert len(fr) == 1
    assert client.post(f"{API}/freigaben/{fr[0]['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    notiz = client.get(f"{API}/personen/{pid}").json()["notiz"] or ""
    assert "pension" in notiz.lower()  # geschäftlich relevante Privatangabe bleibt


def test_abnahme_k21_geschaeftlich_relevante_privatangaben_bleiben(client, testnutzer):
    neue_firma(client, "Testbau Nord GmbH")
    satz = ("War gerade bei Firma Testbau Nord. Herr Beispielmann ist neuer Einkaufsleiter, er geht nächstes Jahr in Pension, "
            "sein Nachfolger wird Herr Jung.")
    e = _sprachnotiz(client, text=satz)
    assert "Pension" in e["eingabe_text"] and "Nachfolger" in e["eingabe_text"]
    assert e["entfernt"] == []


def test_abnahme_k21_gesundheit_wird_nicht_gespeichert(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    satz = ("War gerade bei Firma Testbau Nord, Angebot für LED-Halle besprochen. Herr Beispielmann ist schwer an Krebs erkrankt. "
            "Nächster Besuch im März.")
    e = _sprachnotiz(client, text=satz)
    assert "Krebs" not in (e["eingabe_text"] or "")
    assert "Krebs" not in e["zusammenfassung"]
    assert "Krebs" not in str(e["aktionen"])
    assert [k["kategorie"] for k in e["entfernt"]] == ["gesundheit"]
    assert "Krebs" not in str(e["entfernt"])  # nur Kategorie, nie der Text
    assert "LED-Halle" in e["eingabe_text"]  # Geschäftliches bleibt
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 200
    # nirgends in der Datenbank
    with neue_sitzung() as s:
        for tabelle, sql in SUCHE_SENSIBEL.items():
            n = s.execute(text(sql), {"m": "%krebs%"}).scalar_one()
            assert n == 0, f"sensible Angabe in {tabelle}"
    assert client.get(f"{API}/firmen/{x['id']}/verlauf").json()["gesamt"] == 1


def test_abnahme_k21_andere_sensible_daten_nicht_gespeichert(client, testnutzer):
    neue_firma(client, "Testbau Nord GmbH")
    satz = "War gerade bei Firma Testbau Nord. Herr Beispielmann ist Mitglied der Gewerkschaft. Angebot nachfassen."
    e = _sprachnotiz(client, text=satz)
    assert "Gewerkschaft" not in (e["eingabe_text"] or "")
    assert "gewerkschaft" in [k["kategorie"] for k in e["entfernt"]]


def test_abnahme_k21_nutzer_korrigiert_vor_dem_speichern(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text=BEISPIEL)
    aktionen = [{"typ": "notiz", "firma_id": x["id"], "art": "besuch", "text": "Korrigierte Notiz"},
                {"typ": "naechster_kontakt", "firma_id": x["id"], "datum": tag(10)}]
    r = client.patch(f"{API}/entwuerfe/{e['id']}", json={"aktionen": aktionen})
    assert r.status_code == 200, r.text
    assert "Korrigierte Notiz" in r.json()["zusammenfassung"]
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 200
    v = client.get(f"{API}/firmen/{x['id']}/verlauf").json()["eintraege"]
    assert [i["text"] for i in v] == ["Korrigierte Notiz"]
    assert client.get(f"{API}/firmen/{x['id']}").json()["naechster_kontakt"] == tag(10)
    assert _zaehlen("lead") == 0 and _zaehlen("freigabe") == 0


def test_abnahme_k21_firma_nicht_erkannt_nutzer_waehlt(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text="Besuch erledigt, Angebot besprochen, nächster Besuch im März.")
    assert e["erkannte_firma"] is None and e["hinweise"]
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 422 and fehlercode(r) == "firma_fehlt"
    r = client.patch(f"{API}/entwuerfe/{e['id']}", json={"firma_id": x["id"]})
    assert r.status_code == 200 and r.json()["erkannte_firma"]["id"] == x["id"]
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 200
    assert client.get(f"{API}/firmen/{x['id']}/verlauf").json()["gesamt"] == 1


def test_abnahme_k21_verwerfen_speichert_nichts(client, testnutzer):
    neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text=BEISPIEL)
    assert client.post(f"{API}/entwuerfe/{e['id']}/verwerfen").status_code == 200
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 409
    assert _zaehlen("verlaufseintrag") == 0 and _zaehlen("lead") == 0 and _zaehlen("freigabe") == 0


def test_abnahme_k21_doppelt_bestaetigen_speichert_nicht_doppelt(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text=BEISPIEL)
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 200
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 409
    assert client.get(f"{API}/firmen/{x['id']}/verlauf").json()["gesamt"] == 1
    # derselbe Tipp ein zweites Mal erzählt → kein zweiter Lead, kein zweiter Personenvorschlag
    e2 = _sprachnotiz(client, text=BEISPIEL)
    assert client.post(f"{API}/entwuerfe/{e2['id']}/bestaetigen").status_code == 200
    assert _zaehlen("lead") == 1
    assert _zaehlen("person_anlage") == 1


def test_abnahme_k21_abgelaufener_entwurf(client, testnutzer):
    neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text=BEISPIEL)
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE erfassung_entwurf SET ablauf_am = now() - interval '1 minute' WHERE id = :i"), {"i": e["id"]})
        s.commit()
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 409 and fehlercode(r) == "entwurf_abgelaufen"
    assert _zaehlen("verlaufseintrag") == 0


def test_abnahme_k21_fremder_entwurf_unsichtbar(client, testnutzer):
    neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, "TVK", text=BEISPIEL)
    als(client, "TID")
    assert client.get(f"{API}/entwuerfe/{e['id']}").status_code == 404
    assert client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen").status_code == 404


def test_abnahme_k21_rechte_des_nutzers_gelten(client, testnutzer):
    """Externe Akquise hat kein firma.bearbeiten: Notiz-Entwurf lässt sich nicht ausführen, nichts wird gespeichert."""
    neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, "TEA", text=BEISPIEL)
    r = client.post(f"{API}/entwuerfe/{e['id']}/bestaetigen")
    assert r.status_code == 403, r.text
    assert _zaehlen("verlaufseintrag") == 0 and _zaehlen("lead") == 0 and _zaehlen("freigabe") == 0
    assert client.get(f"{API}/entwuerfe/{e['id']}").json()["status"] == "entwurf"


def test_abnahme_k21_knopf_sprachnotiz_mit_audio_gleiche_auswertung(client, testnutzer):
    """Mobile Oberfläche schickt eine Aufnahme; Transkriptions-Test-Adapter: UTF-8-Inhalt = gesprochener Text."""
    x = neue_firma(client, "Testbau Nord GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/sprachnotizen", files={"audio": ("aufnahme.webm", BEISPIEL.encode(), "audio/webm")})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["kanal"] == "app_sprachnotiz"
    assert e["erkannte_firma"]["id"] == x["id"]
    assert {"notiz", "lead", "person_vorschlag", "naechster_kontakt"} <= set(_typen(e))
    assert _zaehlen("dokument") == 0  # Audio wird nicht abgelegt


def test_abnahme_k21_sprachnotiz_auf_der_firmenseite(client, testnutzer):
    x = neue_firma(client, "Testbau Nord GmbH")
    e = _sprachnotiz(client, text="Kurzer Besuch, alles bestens, nächster Besuch im März.", firma_id=str(x["id"]))
    assert e["erkannte_firma"]["id"] == x["id"]


def test_abnahme_k21_ki_dienst_nicht_konfiguriert(client, testnutzer, umgebung):
    neue_firma(client, "Testbau Nord GmbH")
    umgebung(KI_ADAPTER="anthropic")
    als(client, "TVK")
    r = client.post(f"{API}/sprachnotizen", data={"text": BEISPIEL})
    assert r.status_code == 503 and fehlercode(r) == "ki_nicht_konfiguriert"
    umgebung(KI_ADAPTER="test", TRANSKRIPTION_ADAPTER="whisper_lokal")
    r = client.post(f"{API}/sprachnotizen", files={"audio": ("a.webm", b"\x00\x01", "audio/webm")})
    assert r.status_code == 503 and fehlercode(r) == "transkription_nicht_konfiguriert"
