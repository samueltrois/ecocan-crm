"""Abnahme Block R, T-06: Änderungsprotokoll lesen (mit R-01/R-02-Filtern), DSGVO-Auskunft, Anonymisieren, Löschfristen [T-07].

Wortlaut T-06 (PLAN.md): DSGVO: tägliches Backup (Skript), Änderungsprotokoll (wer hat was wann geändert), Löschfristen,
Auskunft und Löschung je Person auf Knopfdruck. Dazu R-01 (Rechte je Person) und R-02 (Kunden und Einkaufspreise je
Person abschaltbar) für das Protokoll und die Auskunft.

Grundlage für Details: docs/architektur.md §14.6, §14.11; backend/API-VERTRAG.md R5, R6 mit Ergänzungen (Teil 2, Teil 3).
Auslöser außerhalb der API (siehe docs/abnahme-block-r.md): Anrufe, E-Mails, Mailing-Empfänger und eine Freigabe der
Testperson werden per SQL angelegt (wie es Telefonanlage, Outlook und Mailversand täten); der Worker-Job
`loeschfristen_entwuerfe()` wird direkt aufgerufen; die Suche nach Originalwerten läuft über alle Tabellen der Datenbank.
Nur erfundene Testdaten.
"""

import re

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import neue_sitzung
from app.worker.jobs import loeschfristen_entwuerfe
from tests.abnahme._angebot_basis import angebot, gruppe, pos, positionen
from tests.abnahme._basis import API, als, benutzer, fehlercode, neue_firma, projekt_neu, rechte_setzen, tag
from tests.abnahme._bestellung_basis import bestellung, kunde, lieferant, lieferung

# Werte der Testperson: erfunden und so gewählt, dass sie sonst nirgends vorkommen
NACHNAME = "Quastenbrink"
VORNAME = "Odalinde"
EMAIL = "odalinde.quastenbrink@privat-abnahme.example"
MOBIL = "+436649876543"
DURCHWAHL = "+43732123456789"
MUSTER = (NACHNAME, VORNAME, "odalinde.quastenbrink", "9876543", "123456789")

# Zählt je Tabelle die Zeilen, deren Text (row::text) das Muster enthält – parametrisiert, ohne dynamisches SQL im Test
SUCHE_ALLE_TABELLEN = text(
    "SELECT table_name, (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I t WHERE t::text ILIKE %L', "
    "table_name, '%' || :m || '%'), false, true, '')))[1]::text::int AS anzahl "
    "FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
)


def _sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


def _fundstellen(muster: str) -> dict[str, int]:
    with neue_sitzung() as s:
        return {t: n for t, n in s.execute(SUCHE_ALLE_TABELLEN, {"m": muster}).all() if n}


def _protokoll(client, **params) -> dict:
    params.setdefault("pro_seite", 200)
    r = client.get(f"{API}/protokoll", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- Änderungsprotokoll lesen (R5)


def test_abnahme_t06_protokoll_wer_was_wann_mit_filtern(client, testnutzer):
    f = neue_firma(client, "Abnahme Protokoll Filter GmbH")             # TID legt an
    als(client, "TVK")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Gmunden", "plz": "4810"}).status_code == 200
    # ohne protokoll.lesen: 403 (Verkauf, Innendienst, externe Akquise)
    for k in ("TVK", "TID", "TEA"):
        als(client, k)
        r = client.get(f"{API}/protokoll", params={"objekt": "firma", "objekt_id": f["id"]})
        assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung" and r.json()["details"]["recht"] == "protokoll.lesen", k
    als(client, "TGF")
    p = _protokoll(client, objekt="firma", objekt_id=f["id"])
    assert [e["aktion"] for e in p["eintraege"]] == ["UPDATE", "INSERT"]          # neueste zuerst
    upd, ins = p["eintraege"]
    assert upd["benutzer"]["kuerzel"] == "TVK" and ins["benutzer"]["kuerzel"] == "TID"   # wer
    assert upd["geaenderte_felder"] == ["ort", "plz"]                                  # was (ohne geaendert_am/-von)
    assert upd["alt"]["ort"] is None and upd["neu"]["ort"] == "Gmunden"
    assert upd["zeitpunkt"] >= ins["zeitpunkt"] and upd["kanal"] == "web"            # wann, Kanal
    # Gesamtliste mit Filtern
    assert {e["id"] for e in _protokoll(client, tabelle="firma", datensatz_id=f["id"])["eintraege"]} == {upd["id"], ins["id"]}
    assert [e["id"] for e in _protokoll(client, tabelle="firma", benutzer_id=benutzer("TVK"))["eintraege"]] == [upd["id"]]
    assert [e["id"] for e in _protokoll(client, tabelle="firma", aktion="INSERT")["eintraege"]] == [ins["id"]]
    assert _protokoll(client, tabelle="firma", kanal="api")["gesamt"] == 0
    assert _protokoll(client, tabelle="firma", von=tag(0), bis=tag(0))["gesamt"] == 2
    assert _protokoll(client, tabelle="firma", von=tag(1))["gesamt"] == 0
    seite = _protokoll(client, tabelle="firma", pro_seite=1, seite=2)
    assert seite["gesamt"] == 2 and [e["id"] for e in seite["eintraege"]] == [ins["id"]]
    for params in ({"objekt": "firma"}, {"objekt": "firma", "objekt_id": f["id"], "tabelle": "firma"}, {"kanal": "funk"},
                   {"von": tag(2), "bis": tag(1)}, {"pro_seite": 201}):
        r = client.get(f"{API}/protokoll", params=params)
        assert r.status_code == 422 and fehlercode(r) == "validierung", (params, r.text)
    # Protokoll ist unveränderlich (0009): weder UPDATE noch DELETE ohne DSGVO-Kontext
    for befehl in ("UPDATE aenderungsprotokoll SET neu = NULL WHERE id = :i", "DELETE FROM aenderungsprotokoll WHERE id = :i"):
        with neue_sitzung(kanal="web") as s:
            with pytest.raises(DBAPIError) as fehler:
                s.execute(text(befehl), {"i": upd["id"]})
            assert "protokoll_unveraenderlich" in str(fehler.value.orig)
    assert _protokoll(client, objekt="firma", objekt_id=f["id"])["eintraege"][0]["neu"]["ort"] == "Gmunden"


def test_abnahme_t06_protokoll_unterdaten_angebot_und_bestellung(client, testnutzer):
    k = kunde(client, "Abnahme Protokoll Unterdaten GmbH")
    lief = lieferant(client, "Abnahme Protokoll Lieferant AG")
    a = angebot(client, k["id"])
    positionen(client, a["id"], [pos("Abnahme Strahler", menge=2, ek=10, vk=20)])
    b = bestellung(client, k["id"], lief["id"], vk=500, bestelldatum="2026-12-01")
    li = lieferung(client, b["id"], "2026-12-10")
    als(client, "TGF")
    tab_a = {(e["tabelle"], e["aktion"]) for e in _protokoll(client, objekt="angebot", objekt_id=a["id"])["eintraege"]}
    assert ("angebot", "INSERT") in tab_a and ("angebot_position", "INSERT") in tab_a
    tab_b = {(e["tabelle"], e["datensatz_id"]) for e in _protokoll(client, objekt="bestellung", objekt_id=b["id"])["eintraege"]}
    assert ("bestellung", str(b["id"])) in tab_b and ("lieferung", str(li["id"])) in tab_b


def test_abnahme_t06_r02_protokoll_ohne_ek_recht_und_ohne_alle_kunden(client, testnutzer):
    """R-02: ohne preise.ek_sehen keine EK-Felder und keine Faktor-/Eingangsrechnungs-Einträge; ohne firma.lesen_alle nur der
    Reiter sichtbarer Datensätze. R-01: Einträge zu Benutzern und Rechten nur mit benutzer.verwalten."""
    k = kunde(client, "Abnahme Protokoll Ek Kunde GmbH")
    eigen = neue_firma(client, "Abnahme Protokoll Eigen GmbH", betreuer_id=benutzer("TID"))
    lief = lieferant(client, "Abnahme Protokoll Ek Lieferant AG")
    b = bestellung(client, k["id"], lief["id"], vk=4321.0, ek_netto=1234.56, bestelldatum="2026-12-01")
    gruppe(client, "abnahme_gr", "Abnahme Gruppe", 1.77, None)
    a = angebot(client, k["id"])
    positionen(client, a["id"], [pos("Abnahme Ek Strahler", menge=1, ek=98.76, faktor=1.77)])
    p = projekt_neu(client, "Abnahme Protokoll Ek Projekt")
    als(client, "TID")
    r = client.post(f"{API}/rechnungen", json={"art": "eingang", "nummer": "ER-PROT-1", "firma_id": lief["id"], "projekt_id": p["id"],
                                              "rechnungsdatum": tag(-1), "betrag_netto": 2468.0})
    assert r.status_code == 201, r.text
    # TID bekommt protokoll.lesen, verliert preise.ek_sehen
    rechte_setzen(client, "TID", {"protokoll.lesen": True, "preise.ek_sehen": False})
    als(client, "TID")
    voll = _protokoll(client)
    text_ = str(voll)
    for wert in ("1234.56", "98.76", "1.77", "2468", "ER-PROT-1"):   # mit Zifferngrenzen (Zeitstempel treffen sonst zufällig)
        assert re.search(rf"(?<![\d.,]){re.escape(wert)}(?!\d)", text_) is None, wert
    tabellen = {e["tabelle"] for e in voll["eintraege"]}
    assert not tabellen & {"aufschlagsfaktor", "projekt_faktor", "benutzer", "benutzer_recht", "rollenvorlage_recht"}, tabellen
    assert voll["gesamt"] == len(voll["eintraege"])
    for e in voll["eintraege"]:
        for teil in (e["alt"] or {}, e["neu"] or {}):
            assert not [s for s in teil if s.startswith("ek_") or s.startswith("faktor")], (e["tabelle"], teil.keys())
        assert not [s for s in e["geaenderte_felder"] or [] if s.startswith("ek_")]
    assert _protokoll(client, tabelle="aufschlagsfaktor")["gesamt"] == 0
    assert _protokoll(client, tabelle="bestellung", datensatz_id=b["id"])["gesamt"] == 1
    tabellen_liste = client.get(f"{API}/protokoll/tabellen").json()
    assert "aufschlagsfaktor" not in tabellen_liste and "benutzer_recht" not in tabellen_liste and "bestellung" in tabellen_liste
    # Gegenprobe GF: EK sichtbar, Faktor-Einträge da, Benutzer-Rechte-Einträge da
    als(client, "TGF")
    gf = _protokoll(client)
    assert "1234.56" in str(gf) and {"aufschlagsfaktor", "benutzer_recht"} <= {e["tabelle"] for e in gf["eintraege"]}
    assert gf["gesamt"] > voll["gesamt"]
    # ohne firma.lesen_alle: Gesamtliste 403 (details.recht), Reiter fremd 404, Reiter eigen 200
    rechte_setzen(client, "TID", {"protokoll.lesen": True, "firma.lesen_alle": False})
    als(client, "TID")
    r = client.get(f"{API}/protokoll")
    assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.lesen_alle", r.text
    assert client.get(f"{API}/protokoll/tabellen").status_code == 403
    r = client.get(f"{API}/protokoll", params={"objekt": "firma", "objekt_id": k["id"]})
    assert r.status_code == 404 and "Ek Kunde" not in r.text
    assert _protokoll(client, objekt="firma", objekt_id=eigen["id"])["gesamt"] == 1


# ---------------------------------------------------------------- DSGVO: Auskunft und Anonymisieren (R6)


def _testperson(client) -> dict:
    """Testperson mit Mobilnummer, Durchwahl, E-Mail, Anruf, E-Mail-Nachricht, Mailing, Freigabe, Zusatzfeld, Verlauf, Lead."""
    from tests.hilfen import feld_anlegen

    feld_anlegen("person", "hobby", "text")
    f = neue_firma(client, "Abnahme Dsgvo Arbeitgeber GmbH")
    als(client, "TID")
    r = client.post(f"{API}/personen", json={
        "anrede": "Frau", "titel": "Mag.", "vorname": VORNAME, "nachname": NACHNAME, "mobil": MOBIL,
        "notiz": f"Privat erreichbar unter {MOBIL}", "zusatzfelder": {"hobby": f"Segeln mit {VORNAME}"},
        "beschaeftigung": {"firma_id": f["id"], "funktion": "Einkauf", "telefon": DURCHWAHL, "email": EMAIL}})
    assert r.status_code == 201, r.text
    person = r.json()
    pid, bid = person["id"], person["beschaeftigungen"][0]["id"]
    # Verlauf: einer zur Person ohne Namen im Text, einer mit Namen (wird ausgewählt), einer mit Namen (bleibt)
    v_person = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "person_id": pid, "art": "notiz", "text": "Rückruf vereinbart"}).json()
    v_wahl = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz",
                                                 "text": f"Gespräch mit Frau {NACHNAME}, Handy 0664 / 987 65 43"}).json()
    v_bleibt = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz",
                                                   "text": f"Frau {NACHNAME} hat Urlaub (nicht schwärzen)"}).json()
    lead = client.post(f"{API}/leads", json={"quelle": "kundentipp", "kontaktname": f"{VORNAME} {NACHNAME}",
                                             "tippgeber_person_id": pid}).json()
    tid, tvk = benutzer("TID"), benutzer("TVK")
    anruf = _sql("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft, erkannt_person_id, erkannt_firma_id) "
                 "VALUES ('eingehend', :n, now(), 'ereignis', :p, :f) RETURNING id", n=MOBIL, p=pid, f=f["id"])
    anruf2 = _sql("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft) VALUES ('ausgehend', :n, now(), 'waehlen') RETURNING id",
                  n=DURCHWAHL)
    mail = _sql("INSERT INTO email_nachricht (richtung, herkunft, absender, empfaenger, betreff, inhalt_text, gesendet_am) "
                "VALUES ('eingehend', 'outlook_sync', :a, jsonb_build_array('verkauf@ecocan.example'), :b, 'Bitte um Rückruf', now()) RETURNING id",
                a=f"{VORNAME} {NACHNAME} <{EMAIL}>", b="Anfrage Halle")
    mailing = _sql("INSERT INTO mailing (name, betreff, inhalt, zielgruppe, erstellt_von) VALUES ('Abnahme Winter', 'Neu', 'Text', "
                   "'{}'::jsonb, :u) RETURNING id", u=tid)
    mmail = _sql("INSERT INTO email_nachricht (richtung, herkunft, absender, empfaenger, betreff, gesendet_am) "
                 "VALUES ('ausgehend', 'crm', 'verkauf@ecocan.example', jsonb_build_array(CAST(:e AS text)), 'Neu', now()) RETURNING id",
                 e=f"{VORNAME} {NACHNAME} <{EMAIL}>")
    _sql("INSERT INTO mailing_empfaenger (mailing_id, person_id, beschaeftigung_id, status, email_nachricht_id) "
         "VALUES (:m, :p, :b, 'gesendet', :e)", m=mailing, p=pid, b=bid, e=mmail)
    freigabe = _sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, beantragt_von) VALUES ('person_aenderung', 'person.freigeben', "
                    "jsonb_build_object('person_id', CAST(:p AS bigint), 'beschaeftigung_id', CAST(:b AS bigint), "
                    "'aenderungen', jsonb_build_object('telefon', CAST(:t AS text), 'email', CAST(:e AS text)), "
                    "'vorher', jsonb_build_object('telefon', CAST(:alt AS text))), :u) RETURNING id",
                    p=pid, b=bid, t=MOBIL, e=EMAIL, alt=DURCHWAHL, u=tvk)
    aufgabe = _sql("INSERT INTO aufgabe (art, titel, verantwortlich_id, person_id, firma_id) VALUES ('aufgabe', 'Rückruf', :u, :p, :f) "
                   "RETURNING id", u=tid, p=pid, f=f["id"])
    return {"firma": f, "person": pid, "besch": bid, "v_person": v_person["id"], "v_wahl": v_wahl["id"], "v_bleibt": v_bleibt["id"],
            "lead": lead["id"], "anruf": anruf, "anruf2": anruf2, "mail": mail, "mailing": mailing, "mmail": mmail,
            "freigabe": freigabe, "aufgabe": aufgabe}


def test_abnahme_t06_dsgvo_auskunft_alle_bereiche_und_vorgang(client, testnutzer):
    d = _testperson(client)
    als(client, "TVK")   # ohne dsgvo.ausfuehren
    for pfad in (f"/personen/{d['person']}/auskunft", f"/personen/{d['person']}/anonymisieren/vorschau", "/dsgvo-vorgaenge", "/loeschregeln"):
        r = client.get(API + pfad)
        assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung", (pfad, r.text)
    als(client, "TGF")
    r = client.get(f"{API}/personen/{d['person']}/auskunft")
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["person"]["nachname"] == NACHNAME and a["person"]["mobil"] == MOBIL and a["person"]["zusatzfelder"]["hobby"]
    assert [x["id"] for x in a["beschaeftigungen"]] == [d["besch"]] and a["beschaeftigungen"][0]["email"] == EMAIL
    assert d["v_person"] in {x["id"] for x in a["verlauf"]}
    assert d["aufgabe"] in {x["id"] for x in a["aufgaben"]}
    assert {d["mail"], d["mmail"]} <= {x["id"] for x in a["emails"]}
    assert {d["anruf"], d["anruf2"]} <= {x["id"] for x in a["anrufe"]}
    assert len(a["mailings"]) == 1 and d["freigabe"] in {x["id"] for x in a["freigaben"]}
    assert d["lead"] in {x["id"] for x in a["leads_als_tippgeber"]}
    assert {e["tabelle"] for e in a["protokoll"]} >= {"person", "beschaeftigung"}
    assert "backup_aufbewahrung_tage" in a["hinweis_backups"] and a["vollstaendig"] is True
    assert [v["art"] for v in a["dsgvo_vorgaenge"]] == ["auskunft"]
    r = client.get(f"{API}/personen/{d['person']}/auskunft", params={"download": "true"})
    assert "attachment" in r.headers.get("content-disposition", "")
    vorgaenge = client.get(f"{API}/dsgvo-vorgaenge", params={"person_id": d["person"]}).json()
    assert [v["art"] for v in vorgaenge["eintraege"]] == ["auskunft", "auskunft"]
    assert vorgaenge["eintraege"][0]["erledigt_von"]["kuerzel"] == "TGF" and vorgaenge["eintraege"][0]["erledigt_am"]
    # R-02: Person einer nicht sichtbaren Firma -> 404, auch mit dsgvo.ausfuehren (TVK hat die Person nicht angelegt)
    rechte_setzen(client, "TVK", {"dsgvo.ausfuehren": True, "firma.lesen_alle": False})
    als(client, "TVK")
    r = client.get(f"{API}/personen/{d['person']}/auskunft")
    assert r.status_code == 404 and NACHNAME not in r.text


def test_abnahme_t06_dsgvo_anonymisieren_kein_originalwert_mehr_auffindbar(client, testnutzer):
    d = _testperson(client)
    for m in MUSTER:   # Vorbedingung: alle Werte stehen in Daten und Protokoll
        assert "aenderungsprotokoll" in _fundstellen(m), m
    als(client, "TGF")
    r = client.get(f"{API}/personen/{d['person']}/anonymisieren/vorschau")
    assert r.status_code == 200, r.text
    v = r.json()
    treffer = {(t["tabelle"], t["id"], t["feld"]): t for t in v["freitext_treffer"]}
    assert ("verlaufseintrag", d["v_wahl"], "text") in treffer and ("verlaufseintrag", d["v_bleibt"], "text") in treffer
    assert ("lead", d["lead"], "kontaktname") in treffer
    assert v["aenderungen"]["person"] == 1 and v["aenderungen"]["anrufe"] == 2 and v["aenderungen"]["emails"] >= 2
    auswahl = [{"tabelle": "verlaufseintrag", "id": d["v_wahl"], "feld": "text"}, {"tabelle": "lead", "id": d["lead"], "feld": "kontaktname"}]
    r = client.post(f"{API}/personen/{d['person']}/anonymisieren", json={"bestaetigung": "Falsch", "freitext_schwaerzen": auswahl})
    assert r.status_code == 422 and fehlercode(r) == "bestaetigung_falsch"
    r = client.post(f"{API}/personen/{d['person']}/anonymisieren", json={
        "bestaetigung": NACHNAME, "freitext_schwaerzen": auswahl, "notiz": f"Anfrage von {VORNAME} {NACHNAME} per Mail {EMAIL}"})
    assert r.status_code == 200, r.text
    vorgang = r.json()
    assert vorgang["art"] == "loeschung" and vorgang["erledigt_von"]["kuerzel"] == "TGF"
    # Kein ursprünglicher Wert mehr in irgendeiner Tabelle – begründete Ausnahmen:
    # - der nicht ausgewählte Freitext v_bleibt (und dessen eigene Protokolleinträge) bleibt unverändert;
    # - Betreff/Inhalt von E-Mails (Frage 44) enthalten hier keinen Originalwert.
    bleibt = _sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["v_bleibt"])
    assert NACHNAME in bleibt
    with neue_sitzung() as s:
        for m in MUSTER:
            rest = {t: n for t, n in s.execute(SUCHE_ALLE_TABELLEN, {"m": m}).all() if n}
            if "verlaufseintrag" in rest and m == NACHNAME:
                rest["verlaufseintrag"] -= 1
            prot_bleibt = s.execute(text(
                "SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'verlaufseintrag' AND datensatz_id = :i "
                "AND (alt::text ILIKE :m OR neu::text ILIKE :m)"), {"i": str(d["v_bleibt"]), "m": f"%{m}%"}).scalar_one()
            if prot_bleibt:
                rest["aenderungsprotokoll"] -= prot_bleibt
            rest = {t: n for t, n in rest.items() if n}
            assert rest == {}, (m, rest)
    als(client, "TGF")
    p = client.get(f"{API}/personen/{d['person']}").json()
    assert (p["vorname"], p["nachname"], p["mobil"], p["notiz"]) == ("Gelöschte", "Person", None, None)
    assert p["zusatzfelder"] == {} and p["beschaeftigungen"][0]["funktion"] == "Einkauf"
    gewaehlt = _sql("SELECT text FROM verlaufseintrag WHERE id = :i", i=d["v_wahl"])
    assert "[geschwärzt]" in gewaehlt and "9876543" not in re.sub(r"\D", "", gewaehlt), gewaehlt   # „0664 / 987 65 43“
    assert NACHNAME not in (_sql("SELECT kontaktname FROM lead WHERE id = :i", i=d["lead"]) or "")
    assert _sql("SELECT rufnummer FROM anruf WHERE id = :i", i=d["anruf"]) == "[geschwärzt]"
    assert _sql("SELECT erkannt_person_id FROM anruf WHERE id = :i", i=d["anruf"]) == d["person"]   # Zuordnung bleibt
    assert _sql("SELECT betreff FROM email_nachricht WHERE id = :i", i=d["mail"]) == "Anfrage Halle"  # Beleg bleibt (Frage 44)
    assert _sql("SELECT status FROM mailing_empfaenger WHERE mailing_id = :i", i=d["mailing"]) == "gesendet"
    # zweiter Aufruf 409, auch Vorschau
    r = client.post(f"{API}/personen/{d['person']}/anonymisieren", json={"bestaetigung": NACHNAME})
    assert r.status_code == 409 and fehlercode(r) == "bereits_anonymisiert"
    assert client.get(f"{API}/personen/{d['person']}/anonymisieren/vorschau").status_code == 409
    vg = client.get(f"{API}/dsgvo-vorgaenge", params={"person_id": d["person"], "art": "loeschung"}).json()["eintraege"]
    assert len(vg) == 1 and vg[0]["person_name"] == "Gelöschte Person" and NACHNAME not in str(vg)


def test_abnahme_t06_dsgvo_rechte_mcp_und_ohne_firma_lesen_alle(client, testnutzer):
    d = _testperson(client)
    als(client, "TGF")
    tok = client.post(f"{API}/auth/token", json={"art": "mcp", "gueltig_tage": 1}).json()["token"]
    client.cookies.clear()
    h = {"Authorization": f"Bearer {tok}"}
    for methode, pfad, body in (("GET", f"/personen/{d['person']}/auskunft", None),
                                ("GET", f"/personen/{d['person']}/anonymisieren/vorschau", None),
                                ("POST", f"/personen/{d['person']}/anonymisieren", {"bestaetigung": NACHNAME})):
        r = client.request(methode, API + pfad, json=body, headers=h)
        assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", (pfad, r.text)
    als(client, "TVK")   # ohne dsgvo.ausfuehren
    r = client.post(f"{API}/personen/{d['person']}/anonymisieren", json={"bestaetigung": NACHNAME})
    assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung"
    rechte_setzen(client, "TVK", {"dsgvo.ausfuehren": True, "firma.lesen_alle": False})
    als(client, "TVK")
    r = client.post(f"{API}/personen/{d['person']}/anonymisieren", json={"bestaetigung": NACHNAME})
    assert r.status_code == 404
    assert _sql("SELECT nachname FROM person WHERE id = :i", i=d["person"]) == NACHNAME


# ---------------------------------------------------------------- Löschfristen


@pytest.fixture
def loeschregeln_zurueck():
    """Die Fixture `sauber` setzt loeschregel nicht zurück: nach dem Test wieder auf den Startwert (leer, inaktiv)."""
    yield
    _sql("UPDATE loeschregel SET frist_monate = NULL, aktiv = false WHERE frist_monate IS NOT NULL OR aktiv")


def test_abnahme_t06_loeschfrist_leer_loescht_nichts(client, testnutzer, loeschregeln_zurueck):
    d = _testperson(client)
    # alles sehr alt machen (10 Jahre), Lead verworfen
    _sql("UPDATE anruf SET beginn = now() - interval '10 years'")
    _sql("UPDATE email_nachricht SET gesendet_am = now() - interval '10 years'")
    _sql("UPDATE lead SET status = 'verworfen'")
    vorher = {t: _sql("SELECT count(*) FROM " + t) for t in ("anruf", "email_nachricht", "lead", "aenderungsprotokoll", "person")}
    als(client, "TGF")
    regeln = client.get(f"{API}/loeschregeln").json()
    assert regeln and all(r["frist_monate"] is None and r["aktiv"] is False for r in regeln), regeln   # Startwert: leer (Frage 7)
    loeschfristen_entwuerfe()
    nachher = {t: _sql("SELECT count(*) FROM " + t) for t in vorher}
    assert nachher["anruf"] == vorher["anruf"] and nachher["email_nachricht"] == vorher["email_nachricht"]
    assert nachher["lead"] == vorher["lead"] and nachher["person"] == vorher["person"]
    assert nachher["aenderungsprotokoll"] >= vorher["aenderungsprotokoll"]
    assert _sql("SELECT nachname FROM person WHERE id = :i", i=d["person"]) == NACHNAME
    assert _sql("SELECT count(*) FROM dsgvo_vorgang") == 0
    # aktiv nur mit Frist; inaktiv mit Frist wirkt ebenfalls nicht
    r = client.patch(f"{API}/loeschregeln/anruf", json={"aktiv": True})
    assert r.status_code == 422 and fehlercode(r) == "validierung", r.text
    assert client.patch(f"{API}/loeschregeln/anruf", json={"frist_monate": 12}).status_code == 200
    loeschfristen_entwuerfe()
    assert _sql("SELECT count(*) FROM anruf") == vorher["anruf"]
    # aktiv mit Frist: alte Anrufe werden gelöscht, ein Sammeleintrag entsteht
    assert client.patch(f"{API}/loeschregeln/anruf", json={"aktiv": True}).status_code == 200
    loeschfristen_entwuerfe()
    assert _sql("SELECT count(*) FROM anruf") == 0
    assert _sql("SELECT count(*) FROM email_nachricht") == vorher["email_nachricht"]   # andere Regeln weiter leer
    assert _sql("SELECT count(*) FROM dsgvo_vorgang WHERE person_id IS NULL") == 1
    assert client.patch(f"{API}/loeschregeln/gibt_es_nicht", json={"frist_monate": 1}).status_code == 404


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="Befund B-R2 (docs/abnahme-block-r.md): benachrichtigung.text behält den Namen nach dem Anonymisieren")
def test_abnahme_t06_befund_br2_benachrichtigung_mit_namen_wird_geschwaerzt(client, testnutzer):
    """Echter Weg: Ansprechpartner-Vorschlag (Entwurf, K-21) -> Freigabe person_anlage -> Benachrichtigung an alle mit
    person.freigeben (Text nennt den Namen) -> Freigabe -> Person. Nach dem Anonymisieren darf der Name nirgends mehr stehen."""
    f = neue_firma(client, "Abnahme Dsgvo Vorschlag GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/entwuerfe", json={"aktionen": [{"typ": "person_vorschlag", "firma_id": f["id"], "vorname": VORNAME,
                                                             "nachname": NACHNAME, "email": EMAIL, "mobil": MOBIL}]})
    if r.status_code != 201:
        raise RuntimeError(r.text)
    r = client.post(f"{API}/entwuerfe/{r.json()['id']}/bestaetigen")
    if r.status_code != 200:
        raise RuntimeError(r.text)
    fid = _sql("SELECT id FROM freigabe WHERE typ = 'person_anlage' ORDER BY id DESC LIMIT 1")
    vorher = _fundstellen(NACHNAME)
    if "benachrichtigung" not in vorher:   # Vorbedingung: der Weg erzeugt wirklich eine Benachrichtigung mit dem Namen
        raise RuntimeError(f"keine Benachrichtigung mit dem Namen: {vorher}")
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
    if r.status_code != 200:
        raise RuntimeError(r.text)
    pid = _sql("SELECT id FROM person WHERE nachname = :n", n=NACHNAME)
    als(client, "TGF")
    # alle schwärzbaren Freitext-Treffer auswählen (auch den Entwurf), damit nur die Benachrichtigung offen bleiben kann
    treffer = client.get(f"{API}/personen/{pid}/anonymisieren/vorschau").json()["freitext_treffer"]
    auswahl = [{"tabelle": t["tabelle"], "id": t["id"], "feld": t["feld"]} for t in treffer if t.get("schwaerzbar", True)]
    r = client.post(f"{API}/personen/{pid}/anonymisieren", json={"bestaetigung": NACHNAME, "freitext_schwaerzen": auswahl})
    if r.status_code != 200:
        raise RuntimeError(r.text)
    rest = _fundstellen(NACHNAME)
    if set(rest) - {"benachrichtigung"}:   # andere Reste wären ein anderer Fehler, nicht B-R2
        raise RuntimeError(f"unerwartete Reste: {rest}")
    assert rest == {}, rest
