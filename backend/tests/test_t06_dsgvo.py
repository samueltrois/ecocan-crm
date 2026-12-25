"""DSGVO: Auskunft, Anonymisieren mit Schwärzen, Löschfristen (docs/architektur.md 14.11, 14.12 Teil 3, Vertrag R6)
[T-06] [R-01] [R-02]. Nur erfundene Testdaten.
"""

import json
import re

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import loeschfristen_entwuerfe
from tests.hilfen import API, als, benutzer_id, feld_anlegen, firma_anlegen, recht_entziehen
from tests.hilfen_r import sql

pytestmark = pytest.mark.anforderung("T-06")

VORNAME = "Quirin"
NACHNAME = "Zwackelmann"
MOBIL = "+436649876543"
MOBIL_ALT = "+436641111111"
DURCHWAHL = "+43122334455"
EMAIL = "q.zwackelmann@kunde-test.example"
ZUSATZ = "Segelflug-Verein Oberhuberdorf"
NOTIZ = "Bevorzugt Anrufe vormittags"
TABELLEN_PFLICHT = ("aenderungsprotokoll", "anruf", "email_nachricht", "mailing_empfaenger", "freigabe")
# Zeilen-Suche je Tabelle (feste Namen, keine Eingabe): ganze Zeile als Text bzw. nur ihre Ziffern
SUCHE_TEXT = {t: "SELECT count(*) FROM " + t + " x WHERE x::text ILIKE :v" for t in TABELLEN_PFLICHT}
SUCHE_ZIFFERN = {t: "SELECT count(*) FROM " + t + " x WHERE regexp_replace(x::text, '[^0-9]', '', 'g') LIKE :v"
                 for t in TABELLEN_PFLICHT}
KEINE = dict.fromkeys(TABELLEN_PFLICHT, 0)


def _verlauf(client, firma_id: int, person_id: int, inhalt: str) -> int:
    r = client.post(f"{API}/verlauf", json={"firma_id": firma_id, "person_id": person_id, "text": inhalt, "art": "telefon"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def dsgvo_person(client) -> dict:
    """Person mit Mobilnummer, Durchwahl, E-Mail, Anruf, E-Mail-Nachricht, Mailing, Freigabe, Zusatzfeld, Verlauf, Lead."""
    feld_anlegen("person", "verein", "text")
    firma = firma_anlegen(client, "DSGVO Kunde Test GmbH")
    als(client, "TID")
    r = client.post(f"{API}/personen", json={
        "vorname": VORNAME, "nachname": NACHNAME, "titel": "Ing.", "mobil": MOBIL_ALT, "notiz": NOTIZ,
        "zusatzfelder": {"verein": ZUSATZ},
        "beschaeftigung": {"firma_id": firma["id"], "funktion": "Einkauf", "telefon": DURCHWAHL, "email": EMAIL},
    })
    assert r.status_code == 201, r.text
    person = r.json()
    pid = person["id"]
    bid = person["beschaeftigungen"][0]["id"]
    # Mobilnummer ändern: das Protokoll enthält danach beide Nummern
    r = client.patch(f"{API}/personen/{pid}", json={"mobil": MOBIL})
    assert r.status_code == 200, r.text
    v1 = _verlauf(client, firma["id"], pid, f"Telefonat mit {VORNAME} {NACHNAME}, erreichbar unter +43 664 9876543.")
    v2 = _verlauf(client, firma["id"], pid, f"Herr {NACHNAME} wünscht Rückruf, Mail an {EMAIL}.")
    tid = benutzer_id("TID")
    with neue_sitzung(kanal="integration") as s:
        anruf1 = s.execute(text(
            "INSERT INTO anruf (richtung, rufnummer, beginn, herkunft, erkannt_person_id, erkannt_firma_id) "
            "VALUES ('eingehend', :n, now(), 'ereignis', :p, :f) RETURNING id"), {"n": DURCHWAHL, "p": pid, "f": firma["id"]}).scalar_one()
        anruf2 = s.execute(text(
            "INSERT INTO anruf (richtung, rufnummer, beginn, herkunft) VALUES ('eingehend', :n, now(), 'ereignis') RETURNING id"),
            {"n": MOBIL}).scalar_one()
        mail = s.execute(text(
            "INSERT INTO email_nachricht (richtung, herkunft, absender, empfaenger, betreff, inhalt_text, gesendet_am) "
            "VALUES ('eingehend', 'outlook_sync', :a, CAST(:e AS jsonb), 'Anfrage Hallenbeleuchtung', 'Bitte um Angebot', now()) "
            "RETURNING id"), {"a": EMAIL, "e": '["vertrieb@ecocan.example"]'}).scalar_one()
        s.commit()
    daten = {"firma_id": firma["id"], "person_id": pid, "beschaeftigung_id": bid, "name": f"Ing. {VORNAME} {NACHNAME}",
             "aenderungen": {"telefon": DURCHWAHL, "email": EMAIL}, "vorher": {"telefon": DURCHWAHL}}
    with neue_sitzung(kanal="job") as s:
        mailing = s.execute(text(
            "INSERT INTO mailing (name, betreff, inhalt, zielgruppe, erstellt_von) VALUES ('Herbst', 'Neuheiten', 'Hallo', '{}', :b) "
            "RETURNING id"), {"b": tid}).scalar_one()
        s.execute(text(
            "INSERT INTO mailing_empfaenger (mailing_id, person_id, beschaeftigung_id, status, email_nachricht_id) "
            "VALUES (:m, :p, :b, 'gesendet', :e)"), {"m": mailing, "p": pid, "b": bid, "e": mail})
        freigabe = s.execute(text(
            "INSERT INTO freigabe (typ, erforderliches_recht, daten, bezug_tabelle, bezug_id, beantragt_von) "
            "VALUES ('person_aenderung', 'person.freigeben', CAST(:d AS jsonb), 'firma', :f, :b) RETURNING id"),
            {"d": json.dumps(daten), "f": firma["id"], "b": tid}).scalar_one()
        lead = s.execute(text(
            "INSERT INTO lead (kanal, quelle_id, kontaktname, email, tippgeber_person_id, firmenname) VALUES ('manuell', "
            "(SELECT id FROM auswahlwert WHERE liste = 'lead_quelle' AND code = 'messe'), :k, :e, :p, 'Nachbar Test KG') RETURNING id"),
            {"k": f"{VORNAME} {NACHNAME}", "e": EMAIL, "p": pid}).scalar_one()
        s.commit()
    norm = sql("SELECT name_normalisiert FROM person WHERE id = :p", p=pid)
    return {"firma": firma, "person_id": pid, "beschaeftigung_id": bid, "verlauf": [v1, v2], "anrufe": [anruf1, anruf2],
            "mail": mail, "mailing": mailing, "freigabe": freigabe, "lead": lead, "name_normalisiert": norm}


def _treffer_alle(vorschau: dict) -> list[dict]:
    return [{"tabelle": t["tabelle"], "id": t["id"], "feld": t["feld"]} for t in vorschau["freitext_treffer"] if t["schwaerzbar"]]


def _vorkommen(wert: str) -> dict[str, int]:
    with neue_sitzung() as s:
        return {t: s.execute(text(SUCHE_TEXT[t]), {"v": "%" + wert + "%"}).scalar_one() for t in TABELLEN_PFLICHT}


def _vorkommen_ziffern(nummer: str) -> dict[str, int]:
    ziffern = re.sub(r"\D", "", nummer)[2:]  # ohne Landesvorwahl: trifft auch „0664 …“ und „+43 664 …“
    with neue_sitzung() as s:
        return {t: s.execute(text(SUCHE_ZIFFERN[t]), {"v": "%" + ziffern + "%"}).scalar_one() for t in TABELLEN_PFLICHT}


# --------------------------------------------------------------------------- Pflicht-Test


def test_t06_nach_anonymisieren_kein_originalwert_in_protokoll_anruf_email_mailing_freigabe(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    # vorher stehen die Originalwerte wirklich in den Tabellen (sonst prüft der Test nichts)
    assert _vorkommen(NACHNAME)["aenderungsprotokoll"] > 0 and _vorkommen(ZUSATZ)["aenderungsprotokoll"] > 0
    assert _vorkommen(EMAIL)["email_nachricht"] > 0 and _vorkommen(EMAIL)["freigabe"] > 0
    assert _vorkommen_ziffern(DURCHWAHL)["anruf"] > 0 and _vorkommen_ziffern(MOBIL)["anruf"] > 0
    assert _vorkommen_ziffern(MOBIL_ALT)["aenderungsprotokoll"] > 0
    als(client, "TGF")
    v = client.get(f"{API}/personen/{pid}/anonymisieren/vorschau")
    assert v.status_code == 200, v.text
    vorschau = v.json()
    aend = vorschau["aenderungen"]
    assert (aend["person"], aend["beschaeftigungen"], aend["anrufe"], aend["emails"], aend["mailing_empfaenger"], aend["freigaben"]) \
        == (1, 1, 2, 1, 1, 1)
    assert aend["protokolleintraege"] > 0
    assert vorschau["bleibt_unveraendert"] == ["angebote", "bestellungen", "rechnungen", "email_inhalte"]
    gefunden = {(t["tabelle"], t["id"], t["feld"]): t for t in vorschau["freitext_treffer"]}
    assert ("verlaufseintrag", d["verlauf"][0], "text") in gefunden and ("verlaufseintrag", d["verlauf"][1], "text") in gefunden
    assert ("lead", d["lead"], "kontaktname") in gefunden and gefunden[("lead", d["lead"], "email")]["treffer"] == "email"
    assert "[" + VORNAME + " " + NACHNAME + "]" in gefunden[("verlaufseintrag", d["verlauf"][0], "text")]["ausschnitt"]
    assert all(t["tabelle"] != "person" or t["id"] != pid for t in vorschau["freitext_treffer"])

    r = client.post(f"{API}/personen/{pid}/anonymisieren",
                    json={"bestaetigung": NACHNAME, "freitext_schwaerzen": _treffer_alle(vorschau),
                          "notiz": f"Anfrage von {NACHNAME} per Mail"})
    assert r.status_code == 200, r.text
    vorgang = r.json()
    assert vorgang["art"] == "loeschung" and vorgang["person_id"] == pid and vorgang["erledigt_von"]["kuerzel"] == "TGF"
    assert "Protokolleinträge geschwärzt" in vorgang["ergebnis"] and NACHNAME not in vorgang["ergebnis"]
    assert vorgang["notiz"] == "Anfrage von [geschwärzt] per Mail" and vorgang["person_name"] == "Gelöschte Person"

    # kein ursprünglicher Wert in irgendeiner Spalte der fünf Tabellen
    for wert in (NACHNAME, VORNAME, EMAIL, MOBIL, MOBIL_ALT, DURCHWAHL, ZUSATZ, NOTIZ, d["name_normalisiert"]):
        assert _vorkommen(wert) == KEINE, wert
    for nummer in (MOBIL, MOBIL_ALT, DURCHWAHL):
        assert _vorkommen_ziffern(nummer) == KEINE, nummer

    # auch der Eintrag, den die Anonymisierung selbst geschrieben hat
    with neue_sitzung() as s:
        eigen = s.execute(text(
            "SELECT alt, neu FROM aenderungsprotokoll WHERE tabelle = 'person' AND datensatz_id = :p AND aktion = 'UPDATE' "
            "AND neu ->> 'anonymisiert_am' IS NOT NULL ORDER BY id DESC LIMIT 1"), {"p": str(pid)}).one()
    assert eigen.alt["nachname"] == "[geschwärzt]" and eigen.alt["mobil"] == "[geschwärzt]" and eigen.alt["titel"] == "[geschwärzt]"
    assert eigen.alt["zusatzfelder"] == {"verein": "[geschwärzt]"}
    assert eigen.neu["nachname"] == "Person" and eigen.neu["vorname"] == "Gelöschte" and eigen.neu["mobil"] is None

    # Datensätze: Person heißt „Gelöschte Person“, Verweise bleiben, Belege bleiben
    p = client.get(f"{API}/personen/{pid}").json()
    assert (p["vorname"], p["nachname"], p["mobil"], p["notiz"], p["titel"]) == ("Gelöschte", "Person", None, None, None)
    assert p["anonymisiert_am"] is not None and p["zusatzfelder"] == {}
    b = p["beschaeftigungen"][0]
    assert b["telefon"] is None and b["email"] is None and b["funktion"] == "Einkauf"
    assert sql("SELECT erkannt_person_id FROM anruf WHERE id = :i", i=d["anrufe"][0]) == pid
    assert sql("SELECT rufnummer FROM anruf WHERE id = :i", i=d["anrufe"][1]) == "[geschwärzt]"
    assert sql("SELECT absender FROM email_nachricht WHERE id = :i", i=d["mail"]) == "[geschwärzt]"
    assert sql("SELECT betreff FROM email_nachricht WHERE id = :i", i=d["mail"]) == "Anfrage Hallenbeleuchtung"
    assert sql("SELECT status FROM mailing_empfaenger WHERE mailing_id = :m", m=d["mailing"]) == "gesendet"
    assert sql("SELECT daten ->> 'person_id' FROM freigabe WHERE id = :i", i=d["freigabe"]) == str(pid)
    assert sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["verlauf"][0]) == \
        "Telefonat mit [geschwärzt], erreichbar unter [geschwärzt]."
    assert sql("SELECT kontaktname FROM lead WHERE id = :i", i=d["lead"]) == "[geschwärzt]"
    # GET /anrufe und /emails liefern die geschwärzten Werte ohne Fehler
    assert client.get(f"{API}/anrufe/{d['anrufe'][0]}").json()["rufnummer"] == "[geschwärzt]"


def test_t06_freitext_nur_ausgewaehlte_geschwaerzt(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TGF")
    vorschau = client.get(f"{API}/personen/{pid}/anonymisieren/vorschau").json()
    auswahl = [{"tabelle": "verlaufseintrag", "id": d["verlauf"][0], "feld": "text"}]
    assert auswahl[0] in _treffer_alle(vorschau)
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": auswahl})
    assert r.status_code == 200, r.text
    assert NACHNAME not in sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["verlauf"][0])
    # nicht ausgewählt: unverändert
    assert sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["verlauf"][1]) == f"Herr {NACHNAME} wünscht Rückruf, Mail an {EMAIL}."
    assert sql("SELECT kontaktname FROM lead WHERE id = :i", i=d["lead"]) == f"{VORNAME} {NACHNAME}"


def test_t06_freitext_auswahl_ausserhalb_der_vorschau_422_und_nichts_geaendert(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TGF")
    for falsch in ({"tabelle": "verlaufseintrag", "id": 999999, "feld": "text"},
                   {"tabelle": "email_nachricht", "id": d["mail"], "feld": "betreff"},
                   {"tabelle": "angebot", "id": 1, "feld": "einleitung"},
                   {"tabelle": "verlaufseintrag", "id": d["verlauf"][0], "feld": "erfasst_von"}):
        r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": [falsch]})
        assert r.status_code == 422 and r.json()["code"] == "validierung", r.text
        assert r.json()["details"]["feld"] == "freitext_schwaerzen[0]"
    doppelt = [{"tabelle": "verlaufseintrag", "id": d["verlauf"][0], "feld": "text"}] * 2
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": doppelt})
    assert r.status_code == 422 and r.json()["details"]["feld"] == "freitext_schwaerzen[1]"
    assert sql("SELECT nachname FROM person WHERE id = :p", p=pid) == NACHNAME
    assert sql("SELECT count(*) FROM dsgvo_vorgang") == 0


def test_t06_bestaetigung_falsch_422_zweiter_aufruf_409(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TGF")
    for falsch in ("Muster", NACHNAME.lower(), ""):
        r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": falsch})
        assert r.status_code == 422 and r.json()["code"] == "bestaetigung_falsch" and r.json()["details"]["feld"] == "bestaetigung"
    assert sql("SELECT nachname FROM person WHERE id = :p", p=pid) == NACHNAME
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "unbekannt": 1})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": f"  {NACHNAME} "})  # trim, sonst exakt
    assert r.status_code == 200, r.text
    # zweiter Aufruf: 409 vor der Bestätigung (der Nachname heißt jetzt „Person“)
    for bestaetigung in (NACHNAME, "Person"):
        r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": bestaetigung})
        assert r.status_code == 409 and r.json()["code"] == "bereits_anonymisiert"
    assert client.get(f"{API}/personen/{pid}/anonymisieren/vorschau").json()["code"] == "bereits_anonymisiert"
    assert sql("SELECT count(*) FROM dsgvo_vorgang WHERE art = 'loeschung'") == 1


def test_t06_protokoll_ohne_schalter_bleibt_auch_nach_anonymisieren_geschuetzt(client, testnutzer):
    """Der Schalter gilt nur in der Transaktion des Anonymisierens (SET LOCAL)."""
    d = dsgvo_person(client)
    als(client, "TGF")
    assert client.post(f"{API}/personen/{d['person_id']}/anonymisieren", json={"bestaetigung": NACHNAME}).status_code == 200
    with pytest.raises(Exception, match="protokoll_unveraenderlich"):
        sql("UPDATE aenderungsprotokoll SET neu = neu WHERE tabelle = 'person'")


# --------------------------------------------------------------------------- Auskunft


def test_t06_auskunft_enthaelt_alle_bereiche_und_legt_vorgang_an(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TGF")
    r = client.get(f"{API}/personen/{pid}/auskunft")
    assert r.status_code == 200, r.text
    assert "content-disposition" not in r.headers
    a = r.json()
    assert a["person"]["nachname"] == NACHNAME and a["person"]["zusatzfelder"] == {"verein": ZUSATZ}
    assert [b["email"] for b in a["beschaeftigungen"]] == [EMAIL]
    assert {v["id"] for v in a["verlauf"]} == set(d["verlauf"])
    assert {x["id"] for x in a["anrufe"]} == set(d["anrufe"])
    assert [m["id"] for m in a["emails"]] == [d["mail"]]
    assert [m["mailing_id"] for m in a["mailings"]] == [d["mailing"]]
    assert [f["id"] for f in a["freigaben"]] == [d["freigabe"]]
    assert [x["id"] for x in a["leads_als_tippgeber"]] == [d["lead"]]
    for teil in ("aufgaben", "projekte_als_ansprechpartner", "angebote_als_ansprechpartner", "veranstaltungen"):
        assert a[teil] == []
    assert [v["art"] for v in a["dsgvo_vorgaenge"]] == ["auskunft"]
    tabellen = {e["tabelle"] for e in a["protokoll"]}
    assert {"person", "beschaeftigung", "verlaufseintrag", "mailing_empfaenger", "freigabe", "lead", "dsgvo_vorgang",
            "anruf", "email_nachricht"} <= tabellen
    assert "noch nicht festgelegt" in a["hinweis_backups"] and a["vollstaendig"] is True
    # jeder Abruf legt genau einen Vorgang an
    assert sql("SELECT count(*) FROM dsgvo_vorgang WHERE art = 'auskunft' AND person_id = :p AND erledigt_am IS NOT NULL", p=pid) == 1
    sql("UPDATE einstellung SET wert = '30' WHERE schluessel = 'backup_aufbewahrung_tage'")
    r = client.get(f"{API}/personen/{pid}/auskunft", params={"download": "true"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "30 Tage" in r.json()["hinweis_backups"]
    assert len(r.json()["dsgvo_vorgaenge"]) == 2
    assert sql("SELECT count(*) FROM dsgvo_vorgang") == 2
    v = client.get(f"{API}/dsgvo-vorgaenge", params={"person_id": pid}).json()
    assert v["gesamt"] == 2 and v["eintraege"][0]["erledigt_von"]["kuerzel"] == "TGF"
    assert v["eintraege"][0]["person_name"] == f"Ing. {VORNAME} {NACHNAME}"
    assert client.get(f"{API}/dsgvo-vorgaenge", params={"art": "loeschung"}).json()["gesamt"] == 0


# --------------------------------------------------------------------------- Rechte


@pytest.mark.anforderung("R-01")
def test_r01_ohne_dsgvo_ausfuehren_403(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TVK")  # Verkauf: kein dsgvo.ausfuehren
    anfragen = [
        client.get(f"{API}/personen/{pid}/auskunft"),
        client.get(f"{API}/personen/{pid}/anonymisieren/vorschau"),
        client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME}),
        client.get(f"{API}/dsgvo-vorgaenge"),
        client.get(f"{API}/loeschregeln"),
        client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": 12}),
    ]
    for r in anfragen:
        assert r.status_code == 403 and r.json()["code"] == "keine_berechtigung", r.text
        assert r.json()["details"]["recht"] == "dsgvo.ausfuehren"
    assert sql("SELECT count(*) FROM dsgvo_vorgang") == 0
    assert sql("SELECT nachname FROM person WHERE id = :p", p=pid) == NACHNAME


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("T-08")
def test_r01_t08_mcp_token_keine_auskunft_kein_anonymisieren(client, testnutzer):
    d = dsgvo_person(client)
    als(client, "TGF")
    token = client.post(f"{API}/auth/token", json={"name": "Claude", "art": "mcp"}).json()["token"]
    client.cookies.clear()
    kopf = {"authorization": f"Bearer {token}"}
    for r in (client.get(f"{API}/personen/{d['person_id']}/auskunft", headers=kopf),
              client.get(f"{API}/personen/{d['person_id']}/anonymisieren/vorschau", headers=kopf),
              client.post(f"{API}/personen/{d['person_id']}/anonymisieren", json={"bestaetigung": NACHNAME}, headers=kopf),
              client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": 12}, headers=kopf)):
        assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf", r.text
    assert sql("SELECT count(*) FROM dsgvo_vorgang") == 0


@pytest.mark.anforderung("R-02")
def test_r02_person_einer_nicht_sichtbaren_firma_404(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TGF")
    assert client.get(f"{API}/personen/{pid}/auskunft").status_code == 200
    recht_entziehen(client, "TGF", "firma.lesen_alle")
    als(client, "TGF")
    for r in (client.get(f"{API}/personen/{pid}/auskunft"),
              client.get(f"{API}/personen/{pid}/anonymisieren/vorschau"),
              client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME})):
        assert r.status_code == 404 and r.json()["code"] == "nicht_gefunden", r.text
    assert client.get(f"{API}/personen/999999/auskunft").status_code == 404
    # Vorgänge nicht sichtbarer Personen fehlen in der Liste, auch mit ?person_id=
    assert client.get(f"{API}/dsgvo-vorgaenge").json()["gesamt"] == 0
    assert client.get(f"{API}/dsgvo-vorgaenge", params={"person_id": pid}).json()["eintraege"] == []
    assert sql("SELECT nachname FROM person WHERE id = :p", p=pid) == NACHNAME
    assert sql("SELECT count(*) FROM dsgvo_vorgang") == 1


@pytest.mark.anforderung("R-02")
def test_r02_auskunft_ohne_lesen_alle_ohne_daten_fremder_firmen(client, testnutzer):
    """Person bei einer eigenen und einer fremden Firma: Beschäftigung und Verlauf der fremden fehlen, vollstaendig false."""
    eigene = firma_anlegen(client, "Eigene Betreuung Test GmbH", betreuer_id=benutzer_id("TGF"))
    fremd = firma_anlegen(client, "Fremde Firma Test AG")
    als(client, "TID")
    p = client.post(f"{API}/personen", json={"nachname": "Doppelreiter", "beschaeftigung": {"firma_id": eigene["id"]}}).json()
    r = client.post(f"{API}/personen/{p['id']}/beschaeftigungen", json={"firma_id": fremd["id"], "email": "d@fremd-test.example"})
    assert r.status_code == 201, r.text
    _verlauf(client, fremd["id"], p["id"], "Gespräch bei der fremden Firma")
    recht_entziehen(client, "TGF", "firma.lesen_alle")
    als(client, "TGF")
    a = client.get(f"{API}/personen/{p['id']}/auskunft").json()
    assert [b["firma_id"] for b in a["beschaeftigungen"]] == [eigene["id"]]
    assert a["verlauf"] == [] and a["vollstaendig"] is False
    assert all(e["tabelle"] != "verlaufseintrag" for e in a["protokoll"])


# --------------------------------------------------------------------------- Löschfristen


def test_t06_loeschregeln_lesen_und_aendern(client, testnutzer):
    als(client, "TGF")
    regeln = client.get(f"{API}/loeschregeln").json()
    assert {r["objekt"] for r in regeln} == {"person_ohne_beziehung", "lead_verworfen", "erfassung_entwurf", "email_nachricht",
                                            "anruf", "aenderungsprotokoll"}
    assert all(r["frist_monate"] is None and r["aktiv"] is False for r in regeln)
    try:
        for body, feld in (({"aktiv": True}, "aktiv"), ({"frist_monate": 0}, None), ({"frist_monate": -3}, None), ({}, None),
                           ({"aktiv": None}, None), ({"frist_monate": 12, "x": 1}, None)):
            r = client.patch(f"{API}/loeschregeln/anruf", json=body)
            assert r.status_code == 422 and r.json()["code"] == "validierung", (body, r.text)
            if feld:
                assert r.json()["details"]["feld"] == feld
        assert client.patch(f"{API}/loeschregeln/gibtsnicht", json={"frist_monate": 3}).status_code == 404
        r = client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": 24, "aktiv": True})
        assert r.status_code == 200 and r.json() == {"objekt": "anruf", "frist_monate": 24, "bezugsdatum": "beginn",
                                                      "aktion": "loeschen", "aktiv": True}
        # Frist leeren, solange aktiv -> 422; mit aktiv false geht es
        r = client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": None})
        assert r.status_code == 422 and r.json()["details"]["feld"] == "frist_monate"
        r = client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": None, "aktiv": False})
        assert r.status_code == 200 and r.json()["frist_monate"] is None and r.json()["aktiv"] is False
        assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'loeschregel' AND benutzer_id = :b",
                   b=benutzer_id("TGF")) == 2
    finally:
        sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false")


def _alte_daten() -> dict:
    """Alte Anrufe, Mails, verworfene Leads, Entwürfe und Protokolleinträge (5 Jahre)."""
    tid = benutzer_id("TID")
    with neue_sitzung(kanal="job") as s:
        anruf = s.execute(text("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft) VALUES ('eingehend', '+43155555', "
                               "now() - interval '5 years', 'ereignis') RETURNING id")).scalar_one()
        mail = s.execute(text("INSERT INTO email_nachricht (richtung, herkunft, absender, betreff, gesendet_am) VALUES "
                              "('eingehend', 'outlook_sync', 'alt@test.example', 'Alt', now() - interval '5 years') RETURNING id")).scalar_one()
        firma = s.execute(text("INSERT INTO firma (name, status_id, naechster_kontakt) VALUES ('Alt Test GmbH', "
                               "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) "
                               "RETURNING id")).scalar_one()
        verlauf = s.execute(text("INSERT INTO verlaufseintrag (firma_id, art_id, zeitpunkt, email_nachricht_id) VALUES (:f, "
                                 "(SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'email'), now() - interval '5 years', :m) "
                                 "RETURNING id"), {"f": firma, "m": mail}).scalar_one()
        # geaendert_am gleich alt einfügen (der Zeitstempel-Trigger wirkt nur beim UPDATE)
        lead = s.execute(text("INSERT INTO lead (kanal, quelle_id, firmenname, status, geaendert_am) VALUES ('manuell', "
                              "(SELECT id FROM auswahlwert WHERE liste = 'lead_quelle' AND code = 'messe'), 'Verworfen Test', 'verworfen', "
                              "now() - interval '5 years') RETURNING id")).scalar_one()
        entwurf = s.execute(text("INSERT INTO erfassung_entwurf (benutzer_id, kanal, eingabe_text, zusammenfassung, erstellt_am, ablauf_am) "
                                 "VALUES (:b, 'app_sprachnotiz', 'altes Diktat', 'alt', now() - interval '5 years', "
                                 "now() - interval '5 years') RETURNING id"), {"b": tid}).scalar_one()
        s.commit()
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SELECT set_config('app.dsgvo', 'schwaerzen', true)"))  # Protokoll zurückdatieren (Schutz ab 0009)
        s.execute(text("UPDATE aenderungsprotokoll SET zeitpunkt = now() - interval '5 years'"))
        s.commit()
    return {"anruf": anruf, "mail": mail, "verlauf": verlauf, "lead": lead, "entwurf": entwurf}


def _bestand() -> tuple:
    return (sql("SELECT count(*) FROM anruf"), sql("SELECT count(*) FROM email_nachricht"), sql("SELECT count(*) FROM lead"),
            sql("SELECT count(*) FROM erfassung_entwurf"),
            sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle <> 'loeschregel'"),  # Regeln ändert der Test selbst
            sql("SELECT count(*) FROM person WHERE anonymisiert_am IS NOT NULL"))


def test_t06_loeschfrist_leer_job_loescht_nichts(client, testnutzer):
    dsgvo_person(client)
    sql("UPDATE person SET erstellt_am = now() - interval '5 years'")
    sql("UPDATE beschaeftigung SET bis = current_date - 2000, von = NULL")
    _alte_daten()
    vorher = _bestand()
    try:
        # Startwerte: Frist leer, inaktiv
        assert loeschfristen_entwuerfe()["loeschfristen"] == {}
        assert _bestand() == vorher
        # aktiv, aber Frist leer (per SQL, die API lässt das nicht zu) -> nichts
        sql("UPDATE loeschregel SET aktiv = true, frist_monate = NULL")
        assert loeschfristen_entwuerfe()["loeschfristen"] == {}
        assert _bestand() == vorher
        # Frist gesetzt, aber inaktiv -> nichts
        sql("UPDATE loeschregel SET aktiv = false, frist_monate = 1")
        assert loeschfristen_entwuerfe()["loeschfristen"] == {}
        assert _bestand() == vorher
        assert sql("SELECT count(*) FROM dsgvo_vorgang") == 0
    finally:
        sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false")


def test_t06_loeschfrist_gesetzt_job_loescht_alte_daten_mit_sammeleintrag(client, testnutzer):
    alt = _alte_daten()
    with neue_sitzung(kanal="integration") as s:
        neu = s.execute(text("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft) VALUES ('eingehend', '+43166666', now(), "
                             "'ereignis') RETURNING id")).scalar_one()
        s.commit()
    sql("UPDATE loeschregel SET aktiv = true, frist_monate = 12 WHERE objekt IN ('anruf', 'email_nachricht', 'lead_verworfen', "
        "'erfassung_entwurf', 'aenderungsprotokoll')")
    try:
        ergebnis = loeschfristen_entwuerfe()["loeschfristen"]
    finally:
        sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false")
    assert ergebnis["anruf"] == 1 and ergebnis["email_nachricht"] == 1 and ergebnis["lead_verworfen"] == 1
    assert ergebnis["erfassung_entwurf"] == 1 and ergebnis["aenderungsprotokoll"] > 0
    assert sql("SELECT count(*) FROM anruf WHERE id = :i", i=alt["anruf"]) == 0
    assert sql("SELECT count(*) FROM anruf WHERE id = :i", i=neu) == 1
    assert sql("SELECT count(*) FROM email_nachricht WHERE id = :i", i=alt["mail"]) == 0
    # Verlaufseintrag bleibt, ohne Verweis, mit Betreff als Nachweis
    assert sql("SELECT betreff FROM verlaufseintrag WHERE id = :i AND email_nachricht_id IS NULL", i=alt["verlauf"]) == \
        "E-Mail (nach Löschfrist gelöscht)"
    assert sql("SELECT count(*) FROM lead WHERE id = :i", i=alt["lead"]) == 0
    assert sql("SELECT count(*) FROM erfassung_entwurf WHERE id = :i", i=alt["entwurf"]) == 0
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE zeitpunkt < now() - interval '1 year'") == 0
    # Sammeleinträge je Objekt, ohne Person, ohne Benutzer
    with neue_sitzung() as s:
        vorgaenge = s.execute(text("SELECT person_id, erledigt_von, art, ergebnis FROM dsgvo_vorgang ORDER BY id")).all()
    assert len(vorgaenge) == 5 and all(v.person_id is None and v.erledigt_von is None and v.art == "loeschung" for v in vorgaenge)
    assert any(v.ergebnis == "Löschfrist anruf (12 Monate): 1 gelöscht" for v in vorgaenge)
    # Kanal job im Protokoll der Löschung
    assert sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'lead' AND aktion = 'DELETE' AND kanal = 'job'") == 1
    als(client, "TGF")
    liste = client.get(f"{API}/dsgvo-vorgaenge").json()
    assert liste["gesamt"] == 5 and all(e["person_id"] is None and e["person_name"] is None for e in liste["eintraege"])


def test_t06_loeschfrist_person_ohne_beziehung_wird_anonymisiert(client, testnutzer):
    d = dsgvo_person(client)
    pid = d["person_id"]
    als(client, "TID")
    aktiv = client.post(f"{API}/personen", json={"nachname": "Bleibtreu", "beschaeftigung": {"firma_id": d["firma"]["id"]}}).json()
    sql("UPDATE person SET erstellt_am = now() - interval '5 years'")
    sql("UPDATE beschaeftigung SET von = NULL, bis = current_date - 2000 WHERE person_id = :p", p=pid)
    sql("UPDATE verlaufseintrag SET zeitpunkt = now() - interval '5 years'")
    sql("UPDATE loeschregel SET aktiv = true, frist_monate = 24 WHERE objekt = 'person_ohne_beziehung'")
    try:
        assert loeschfristen_entwuerfe()["loeschfristen"] == {"person_ohne_beziehung": 1}
        # zweiter Lauf: nichts mehr zu tun
        assert loeschfristen_entwuerfe()["loeschfristen"] == {"person_ohne_beziehung": 0}
    finally:
        sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false")
    assert sql("SELECT nachname FROM person WHERE id = :p", p=pid) == "Person"
    assert sql("SELECT nachname FROM person WHERE id = :p", p=aktiv["id"]) == "Bleibtreu"
    # ohne Auswahl keine Freitexte (Verlauf, Lead bleiben); alles andere wie beim Knopfdruck
    for t in ("anruf", "email_nachricht", "mailing_empfaenger", "freigabe"):
        assert _vorkommen(EMAIL)[t] == 0 and _vorkommen_ziffern(DURCHWAHL)[t] == 0
    with neue_sitzung() as s:
        rest = s.execute(text("SELECT count(*) FROM aenderungsprotokoll x WHERE tabelle IN ('person', 'beschaeftigung', 'anruf', "
                              "'email_nachricht', 'freigabe', 'mailing_empfaenger', 'dsgvo_vorgang') AND (x::text ILIKE :e "
                              "OR x::text ILIKE :n)"), {"e": "%" + EMAIL + "%", "n": "%" + NACHNAME + "%"}).scalar_one()
    assert rest == 0
    assert NACHNAME in sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["verlauf"][1])
    with neue_sitzung() as s:
        v = s.execute(text("SELECT person_id, erledigt_von, ergebnis FROM dsgvo_vorgang")).one()
    assert v.person_id == pid and v.erledigt_von is None and "Löschfrist person_ohne_beziehung, 24 Monate" in v.ergebnis


@pytest.mark.anforderung("T-08")
def test_t08_job_schliesst_abgelaufene_entwuerfe(client, testnutzer):
    tid = benutzer_id("TID")
    sql("INSERT INTO erfassung_entwurf (benutzer_id, kanal, zusammenfassung, ablauf_am) VALUES (:b, 'mcp', 'alt', now() - interval '1 hour')",
        b=tid)
    sql("INSERT INTO erfassung_entwurf (benutzer_id, kanal, zusammenfassung) VALUES (:b, 'mcp', 'frisch')", b=tid)
    assert loeschfristen_entwuerfe()["entwuerfe_abgelaufen"] == 1
    assert sql("SELECT status FROM erfassung_entwurf WHERE zusammenfassung = 'alt'") == "abgelaufen"
    assert sql("SELECT status FROM erfassung_entwurf WHERE zusammenfassung = 'frisch'") == "entwurf"


def test_t06_person_ohne_nummer_und_adresse_vorschau_anonymisieren_auskunft(client, testnutzer):
    """Nur Nachname, keine Beschäftigung, keine Adresse, keine Nummer: leere Suchlisten dürfen nicht stören."""
    firma = firma_anlegen(client, "Minimal Test GmbH")
    als(client, "TID")
    p = client.post(f"{API}/personen", json={"nachname": "Einzelkind"}).json()
    vid = _verlauf(client, firma["id"], p["id"], "Frau Einzelkind kurz getroffen")
    als(client, "TGF")
    v = client.get(f"{API}/personen/{p['id']}/anonymisieren/vorschau")
    assert v.status_code == 200, v.text
    assert v.json()["aenderungen"]["beschaeftigungen"] == 0 and v.json()["aenderungen"]["anrufe"] == 0
    assert {"tabelle": "verlaufseintrag", "id": vid, "feld": "text"} in _treffer_alle(v.json())
    assert client.get(f"{API}/personen/{p['id']}/auskunft").status_code == 200
    r = client.post(f"{API}/personen/{p['id']}/anonymisieren",
                    json={"bestaetigung": "Einzelkind", "freitext_schwaerzen": [{"tabelle": "verlaufseintrag", "id": vid, "feld": "text"}]})
    assert r.status_code == 200, r.text
    assert sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=vid) == "Frau [geschwärzt] kurz getroffen"
    assert _vorkommen("Einzelkind") == KEINE


def test_t06_freitext_einer_anderen_person_laesst_deren_verlauf_im_protokoll(client, testnutzer):
    """Die Notiz von Person B nennt A. Wird sie mitgeschwärzt, bleibt Bs eigener Verlauf (alte Mobilnummer) im Protokoll,
    nur As Name verschwindet aus Bs Einträgen."""
    d = dsgvo_person(client)
    als(client, "TID")
    b = client.post(f"{API}/personen", json={"nachname": "Nachbarin", "mobil": "+436647770001",
                                            "notiz": f"Kennt {NACHNAME} vom Verein"}).json()
    assert client.patch(f"{API}/personen/{b['id']}", json={"mobil": "+436647770002"}).status_code == 200
    als(client, "TGF")
    auswahl = [{"tabelle": "person", "id": b["id"], "feld": "notiz"}]
    assert auswahl[0] in _treffer_alle(client.get(f"{API}/personen/{d['person_id']}/anonymisieren/vorschau").json())
    r = client.post(f"{API}/personen/{d['person_id']}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": auswahl})
    assert r.status_code == 200, r.text
    assert sql("SELECT notiz FROM person WHERE id = :p", p=b["id"]) == "Kennt [geschwärzt] vom Verein"
    with neue_sitzung() as s:
        eintraege = s.execute(text("SELECT alt, neu FROM aenderungsprotokoll WHERE tabelle = 'person' AND datensatz_id = :p ORDER BY id"),
                              {"p": str(b["id"])}).all()
    alles = str([(e.alt, e.neu) for e in eintraege])
    assert "+436647770001" in alles and "Nachbarin" in alles   # Bs eigener Verlauf bleibt
    assert NACHNAME not in alles


def test_t06_benachrichtigung_und_annahme_name_werden_geschwaerzt(client, testnutzer):
    """Befund B-R2: Benachrichtigungen (Titel, Text) und angebot.angenommen_name nennen den Namen -> geschwärzt."""
    from tests.hilfen_angebote import als_versendet, angebot_anlegen, gruppen_und_faktoren, pos, positionen

    d = dsgvo_person(client)
    pid = d["person_id"]
    tid = benutzer_id("TID")
    n1 = sql("INSERT INTO benachrichtigung (benutzer_id, art, titel, text, schluessel) VALUES (:b, 'test', 'Neuer Ansprechpartner', "
             ":t, 'brt:1') RETURNING id", b=tid, t=f"TVK: Ing. {VORNAME} {NACHNAME} bei DSGVO Kunde Test GmbH (Vorschlag)")
    n2 = sql("INSERT INTO benachrichtigung (benutzer_id, art, titel, text, schluessel) VALUES (:b, 'test', 'Anderes', 'Frau Huber', "
             "'brt:2') RETURNING id", b=tid)
    gruppen_und_faktoren(client)
    angebot = angebot_anlegen(client, d["firma"]["id"], kuerzel="TGF")
    positionen(client, angebot["id"], [pos(menge=1, ek_einzel=100, produktgruppe="leuchten")])
    als_versendet(angebot["id"])
    als(client, "TGF")
    r = client.patch(f"{API}/angebote/{angebot['id']}", json={"status": "angenommen", "angenommen_name": f"{VORNAME} {NACHNAME}"})
    assert r.status_code == 200, r.text
    als(client, "TGF")
    v = client.get(f"{API}/personen/{pid}/anonymisieren/vorschau").json()
    assert v["aenderungen"]["benachrichtigungen"] == 1 and v["aenderungen"]["angebote_annahme_name"] == 1
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": _treffer_alle(v)})
    assert r.status_code == 200, r.text
    assert "1 Benachrichtigungen" in r.json()["ergebnis"]
    assert sql("SELECT text FROM benachrichtigung WHERE id = :i", i=n1) == "TVK: Ing. [geschwärzt] bei DSGVO Kunde Test GmbH (Vorschlag)"
    assert sql("SELECT text FROM benachrichtigung WHERE id = :i", i=n2) == "Frau Huber"
    assert sql("SELECT angenommen_name FROM angebot WHERE id = :a", a=angebot["id"]) == "[geschwärzt]"
    with neue_sitzung() as s:
        for t in ("benachrichtigung", "angebot", "aenderungsprotokoll"):
            assert s.execute(text("SELECT count(*) FROM " + t + " x WHERE x::text ILIKE :v"), {"v": "%" + NACHNAME + "%"}).scalar_one() == 0, t


# --------------------------------------------------------------------------- Ansprechpartner = Beschäftigung, nicht Person (16.7)


def _ohne_trigger(befehl: str, **p) -> None:
    """Bestand herstellen, den Trigger sonst verhindern oder überschreiben (Statuswechsel, geaendert_am)."""
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SET LOCAL session_replication_role = replica"))
        s.execute(text(befehl), p)
        s.commit()


def _verschobene_ids(client) -> dict:
    """Personen X und Y (gleicher Nachname, verschiedene Firmen) mit je zwei Beschäftigungen. Vorab Personen ohne Beschäftigung, damit
    person.id nie die eigene beschaeftigung.id ist und X.person_id auf eine Beschäftigung von Y trifft."""
    from tests.hilfen_angebote import angebot_anlegen

    f1, f2, f3 = (firma_anlegen(client, n)["id"] for n in ("Ansprech Eins GmbH", "Ansprech Zwei GmbH", "Ansprech Drei GmbH"))

    def person(vorname):
        return sql("INSERT INTO person (vorname, nachname) VALUES (:v, 'Doppelnam') RETURNING id", v=vorname)

    def besch(p, f, bis=None):
        return sql("INSERT INTO beschaeftigung (person_id, firma_id, bis) VALUES (:p, :f, :b) RETURNING id", p=p, f=f, b=bis)

    for i in range(3):
        person(f"Ohne{i}")
    x, y = person("Xaver"), person("Yvonne")
    bx = [besch(x, f1, "2026-01-31"), besch(x, f2)]
    by = [besch(y, f3, "2026-01-31"), besch(y, f3)]
    assert (x, y) == (4, 5) and bx == [1, 2] and by == [3, 4]   # X.person_id = 4 = Beschäftigung von Y
    rolle = sql("SELECT id FROM auswahlwert WHERE liste = 'projektrolle' ORDER BY id LIMIT 1")
    d = {"x": x, "y": y, "firmen": (f1, f2, f3), "angebote": {}, "projekte": {}}
    for b, f in ((bx[0], f1), (bx[1], f2), (by[0], f3), (by[1], f3)):
        a = angebot_anlegen(client, f)["id"]
        sql("UPDATE angebot SET ansprechpartner_id = :b WHERE id = :a", b=b, a=a)
        p = sql("INSERT INTO projekt (nummer, name, phase_id, verantwortlich_id, wiedervorlage_am) VALUES (:n, :n, (SELECT id FROM auswahlwert "
                "WHERE liste = 'projektphase' AND code = 'anfrage'), :v, '2099-01-01') RETURNING id", n=f"ANS-{b}", v=benutzer_id("TVK"))
        sql("INSERT INTO projekt_beteiligung (projekt_id, firma_id, rolle_id, ansprechpartner_id) VALUES (:p, :f, :r, :b)", p=p, f=f, r=rolle, b=b)
        d["angebote"][b], d["projekte"][b] = a, p
    return d


def test_t06_auskunft_ansprechpartner_ueber_alle_beschaeftigungen_und_nichts_fremdes(client, testnutzer):
    d = _verschobene_ids(client)
    als(client, "TGF")
    for person, besch in ((d["x"], (1, 2)), (d["y"], (3, 4))):
        a = client.get(f"{API}/personen/{person}/auskunft").json()
        assert [z["id"] for z in a["angebote_als_ansprechpartner"]] == [d["angebote"][b] for b in besch]
        assert [z["projekt_id"] for z in a["projekte_als_ansprechpartner"]] == [d["projekte"][b] for b in besch]


def test_t06_annahme_name_fremder_person_mit_gleichem_nachnamen_bleibt(client, testnutzer):
    d = _verschobene_ids(client)
    # Angebote der Beschäftigungen 2 (X) und 4 (Y); 4 ist zugleich die person.id von X
    for b in (2, 4):
        _ohne_trigger("UPDATE angebot SET status = 'angenommen', annahme_token = gen_random_uuid(), gueltig_bis = '2099-01-01', angenommen_am = now(), angenommen_name = 'Doppelnam' WHERE id = :a", a=d["angebote"][b])
    als(client, "TGF")
    v = client.get(f"{API}/personen/{d['x']}/anonymisieren/vorschau").json()
    assert v["aenderungen"]["angebote_annahme_name"] == 1
    r = client.post(f"{API}/personen/{d['x']}/anonymisieren", json={"bestaetigung": "Doppelnam", "freitext_schwaerzen": []})
    assert r.status_code == 200, r.text
    namen = [sql("SELECT angenommen_name FROM angebot WHERE id = :a", a=d["angebote"][b]) for b in (2, 4)]
    assert namen == ["[geschwärzt]", "Doppelnam"]
    # Firma des Angebots passt nicht mehr zur Beschäftigung: der Weg über den Ansprechpartner findet das Angebot trotzdem
    _ohne_trigger("UPDATE angebot SET firma_id = :f WHERE id = :a", f=d["firmen"][0], a=d["angebote"][4])
    v = client.get(f"{API}/personen/{d['y']}/anonymisieren/vorschau").json()
    assert v["aenderungen"]["angebote_annahme_name"] == 1


@pytest.mark.parametrize("bezug", ["angebot", "projekt"])
def test_t06_loeschfrist_verschont_ansprechpartner_mit_laufender_beziehung(client, testnutzer, bezug):
    """Y ist über Beschäftigung 4 Ansprechpartnerin in einem jungen Angebot bzw. Projekt und bleibt. X (person.id 4) hat nur alte."""
    d = _verschobene_ids(client)
    sql("DELETE FROM person WHERE id < 4")
    sql("UPDATE person SET erstellt_am = now() - interval '5 years'")
    sql("UPDATE beschaeftigung SET von = NULL, bis = current_date - 2000")
    tabellen = {"angebot": "angebote", "projekt": "projekte"}
    for t in tabellen:
        _ohne_trigger("UPDATE " + t + " SET geaendert_am = now() - interval '5 years'")
    _ohne_trigger("UPDATE " + bezug + " SET geaendert_am = now() WHERE id = :i", i=d[tabellen[bezug]][4])
    sql("UPDATE loeschregel SET aktiv = true, frist_monate = 24 WHERE objekt = 'person_ohne_beziehung'")
    try:
        assert loeschfristen_entwuerfe()["loeschfristen"] == {"person_ohne_beziehung": 1}
    finally:
        sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false")
    assert sql("SELECT anonymisiert_am IS NOT NULL FROM person WHERE id = :p", p=d["x"]) is True
    assert sql("SELECT vorname FROM person WHERE id = :p", p=d["y"]) == "Yvonne"
