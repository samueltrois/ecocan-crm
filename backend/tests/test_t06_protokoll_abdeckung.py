"""Änderungsprotokoll ab Migration 0002: Abdeckung aller Tabellen, ausgeblendete Spalten, Kanal-CHECK [T-06].

Vorgabe: docs/architektur.md 10.1 und 10.2. Nur synthetische Daten.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import neue_sitzung
from app.protokoll import KANAELE

pytestmark = pytest.mark.anforderung("T-06")

# docs/architektur.md 10.1 „Tabellen ohne Protokoll-Trigger (vollständige Liste, Stand 0002)“
OHNE_PROTOKOLL = {
    "aenderungsprotokoll",
    "benachrichtigung",
    "zugangstoken",
    "nummernkreis",
    "lexware_export",
    "import_lauf",
    "import_zeile",
    "import_zuordnung",
    "erfassung_entwurf",
    "bericht",
    "alembic_version",
}

# docs/architektur.md 10.1: neue Trigger aus 0002 mit ausgeblendeten Spalten
NEU_MIT_AUSBLENDUNG = {
    "email_nachricht": ["inhalt_text", "oeffnungen", "erste_oeffnung_am"],
    "anruf": [],
    "mailing_empfaenger": [],
    "uid_pruefung": ["antwort"],
    "tour": ["route"],
    "tour_stopp": [],
    "benutzer_verbindung": ["token_verschluesselt", "delta_mail", "delta_kalender", "kalender_nachgeholt_bis"],  # 0004 (11.11)
    # 0003 (11.7): Abgleich mit Outlook ohne Protokoll-Rauschen [P-15]
    "aufgabe": ["outlook_sync_am", "outlook_aenderung", "geaendert_am", "geaendert_von"],
}


def _protokoll_trigger() -> dict[str, list[str]]:
    """Tabelle -> Argumente des Protokoll-Triggers (aus pg_trigger, nur Schema public)."""
    with neue_sitzung() as s:
        zeilen = s.execute(
            text(
                "SELECT c.relname, g.tgname, g.tgnargs, g.tgargs FROM pg_trigger g "
                "JOIN pg_class c ON c.oid = g.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
                "JOIN pg_proc p ON p.oid = g.tgfoid "
                "WHERE n.nspname = 'public' AND NOT g.tgisinternal AND p.proname = 'protokoll_schreiben'"
            )
        ).all()
    ergebnis: dict[str, list[str]] = {}
    for tabelle, name, nargs, args in zeilen:
        assert name == f"{tabelle}_protokoll_trg", name
        assert tabelle not in ergebnis, f"{tabelle}: mehr als ein Protokoll-Trigger"
        teile = bytes(args).split(b"\x00")[:nargs] if nargs else []
        ergebnis[tabelle] = [t.decode() for t in teile]
    return ergebnis


def _tabellen() -> set[str]:
    with neue_sitzung() as s:
        return set(
            s.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")
            ).scalars()
        )


def test_t06_jede_tabelle_hat_protokoll_trigger_oder_steht_in_ausnahmeliste():
    trigger = _protokoll_trigger()
    tabellen = _tabellen()
    ohne_entscheidung = tabellen - set(trigger) - OHNE_PROTOKOLL
    assert not ohne_entscheidung, f"Tabellen ohne Protokoll-Trigger und ohne Eintrag in der Ausnahmeliste (10.1): {sorted(ohne_entscheidung)}"
    assert not (set(trigger) & OHNE_PROTOKOLL), "Tabelle aus der Ausnahmeliste hat doch einen Protokoll-Trigger"
    assert OHNE_PROTOKOLL <= tabellen, f"Ausnahmeliste nennt unbekannte Tabellen: {sorted(OHNE_PROTOKOLL - tabellen)}"


def test_t06_neue_trigger_blenden_die_spalten_aus_10_1_aus():
    trigger = _protokoll_trigger()
    for tabelle, ohne in NEU_MIT_AUSBLENDUNG.items():
        assert trigger.get(tabelle) == ohne, tabelle
    assert "benachrichtigung" not in trigger
    # bestehende Trigger aus 0001 bleiben ohne Argumente (Verhalten unverändert)
    assert all(args == [] for t, args in trigger.items() if t not in NEU_MIT_AUSBLENDUNG)


def _benutzer() -> int:
    with neue_sitzung(kanal="job") as s:
        bid = s.execute(
            text("INSERT INTO benutzer (kuerzel, vorname, nachname, email, passwort_hash, rollenvorlage_id) VALUES ('TSECHS', 'T', 'Sechs', "
                 "'t06@test.example', 'geheimer-hash', (SELECT id FROM rollenvorlage ORDER BY id LIMIT 1)) RETURNING id")
        ).scalar_one()
        s.commit()
        return bid


def _eintraege(tabelle: str) -> list[dict]:
    with neue_sitzung() as s:
        return [
            dict(z._mapping)
            for z in s.execute(
                text("SELECT aktion, kanal, datensatz_id, alt, neu FROM aenderungsprotokoll WHERE tabelle = :t ORDER BY id"),
                {"t": tabelle},
            )
        ]


def test_t06_token_von_benutzer_verbindung_nie_im_protokoll():
    bid = _benutzer()
    geheim = b"GEHEIMES-TOKEN-t06"
    with neue_sitzung(kanal="job") as s:
        s.execute(
            text("INSERT INTO benutzer_verbindung (benutzer_id, dienst, konto, token_verschluesselt, delta_mail) "
                 "VALUES (:b, 'microsoft365', 'konto@test.example', :t, 'delta-1')"),
            {"b": bid, "t": geheim},
        )
        s.commit()
        # nur ausgeblendete Spalten ändern -> kein Eintrag
        s.execute(text("UPDATE benutzer_verbindung SET delta_mail = 'delta-2', delta_kalender = 'k-1' WHERE benutzer_id = :b"), {"b": bid})
        s.execute(text("UPDATE benutzer_verbindung SET token_verschluesselt = :t WHERE benutzer_id = :b"), {"b": bid, "t": geheim + b"-neu"})
        s.commit()
        # Kontowechsel -> Eintrag
        s.execute(text("UPDATE benutzer_verbindung SET konto = 'neu@test.example' WHERE benutzer_id = :b"), {"b": bid})
        s.execute(text("DELETE FROM benutzer_verbindung WHERE benutzer_id = :b"), {"b": bid})
        s.commit()
    e = _eintraege("benutzer_verbindung")
    assert [x["aktion"] for x in e] == ["INSERT", "UPDATE", "DELETE"]
    assert e[1]["alt"]["konto"] == "konto@test.example" and e[1]["neu"]["konto"] == "neu@test.example"
    assert e[0]["datensatz_id"] is None and e[0]["neu"]["benutzer_id"] == bid  # keine Spalte id (10.1)
    for x in e:
        for teil in (x["alt"], x["neu"]):
            if teil is not None:
                assert not {"token_verschluesselt", "delta_mail", "delta_kalender"} & set(teil)
        assert "GEHEIM" not in str(x) and geheim.hex() not in str(x)


def test_t06_email_ohne_inhalt_text_und_oeffnung_ohne_eintrag():
    with neue_sitzung(kanal="job") as s:
        eid = s.execute(
            text("INSERT INTO email_nachricht (internet_message_id, richtung, herkunft, absender, betreff, inhalt_text, gesendet_am, "
                 "tracking_token) VALUES ('<t06@test.example>', 'ausgehend', 'crm', 'a@test.example', 'Betreff T06', "
                 "'Vertraulicher Mailtext', now(), gen_random_uuid()) RETURNING id")
        ).scalar_one()
        s.commit()
        s.execute(text("UPDATE email_nachricht SET oeffnungen = oeffnungen + 1, erste_oeffnung_am = now() WHERE id = :i"), {"i": eid})
        s.execute(text("UPDATE email_nachricht SET inhalt_text = 'anderer Text' WHERE id = :i"), {"i": eid})
        s.commit()
    e = _eintraege("email_nachricht")
    assert [x["aktion"] for x in e] == ["INSERT"]
    assert e[0]["datensatz_id"] == str(eid) and e[0]["kanal"] == "job"
    assert e[0]["neu"]["betreff"] == "Betreff T06"
    assert not {"inhalt_text", "oeffnungen", "erste_oeffnung_am"} & set(e[0]["neu"])


def test_t06_uid_antwort_und_tour_route_ausgeblendet_tour_stopp_protokolliert():
    bid = _benutzer()
    with neue_sitzung(kanal="job") as s:
        s.execute(text("INSERT INTO uid_pruefung (uid, gueltig, antwort) VALUES ('ATU12345678', true, '{\"roh\": \"VIES\"}')"))
        tid = s.execute(
            text("INSERT INTO tour (benutzer_id, datum, route) VALUES (:b, current_date, '{\"km\": 12}') RETURNING id"), {"b": bid}
        ).scalar_one()
        s.execute(text("UPDATE tour SET route = '{\"km\": 13}' WHERE id = :t"), {"t": tid})
        fid = s.execute(text("INSERT INTO firma (name, status_id, naechster_kontakt) VALUES ('T06 Stopp GmbH', "
                 "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) RETURNING id")).scalar_one()
        s.execute(text("INSERT INTO tour_stopp (tour_id, reihenfolge, firma_id) VALUES (:t, 1, :f)"), {"t": tid, "f": fid})
        s.commit()
    uid = _eintraege("uid_pruefung")
    assert len(uid) == 1 and "antwort" not in uid[0]["neu"] and uid[0]["neu"]["uid"] == "ATU12345678"
    tour = _eintraege("tour")
    assert [x["aktion"] for x in tour] == ["INSERT"] and "route" not in tour[0]["neu"]
    stopp = _eintraege("tour_stopp")
    assert len(stopp) == 1 and stopp[0]["neu"] == {"tour_id": tid, "reihenfolge": 1, "firma_id": fid}


def test_t06_bestehende_trigger_unveraendert():
    """Tabellen aus 0001 protokollieren wie bisher; nur passwort_hash/token_hash fehlen."""
    bid = _benutzer()
    e = _eintraege("benutzer")
    assert len(e) == 1 and e[0]["neu"]["id"] == bid and "passwort_hash" not in e[0]["neu"]
    assert e[0]["neu"]["kuerzel"] == "TSECHS" and "geaendert_am" in e[0]["neu"]
    assert "geheimer-hash" not in str(e[0])


def test_t06_kanal_check_unbekannter_kanal_scheitert():
    assert KANAELE == ("web", "api", "mcp", "job", "import", "integration", "abmeldung", "kunde")  # kunde ab 0005 [A-08]
    with neue_sitzung(kanal="tippfehler") as s:
        with pytest.raises(IntegrityError, match="aenderungsprotokoll_kanal_ck"):
            s.execute(text("INSERT INTO konzern (name) VALUES ('T06 Konzern')"))
            s.flush()
        s.rollback()
    for kanal in (*KANAELE, None):
        with neue_sitzung(kanal=kanal) as s:
            s.execute(text("INSERT INTO konzern (name) VALUES (:n)"), {"n": f"T06 Konzern {kanal}"})
            s.commit()
    with neue_sitzung() as s:
        kommentar = s.execute(text("SELECT col_description('aenderungsprotokoll'::regclass, 4)")).scalar_one()
    assert kommentar and "integration" in kommentar


# ---------------------------------------------------------------- Block P: Projekttabellen [P-01] [P-03] [P-11]

PROJEKT_TABELLEN = ("projekt", "projekt_beteiligung", "projekt_provision")


def test_t06_projekttabellen_haben_protokoll_trigger():
    trigger = _protokoll_trigger()
    for tabelle in PROJEKT_TABELLEN:
        assert trigger.get(tabelle) == [], tabelle  # Trigger aus 0001, ohne ausgeblendete Spalten


def test_t06_projekt_aenderungen_ueber_die_api_im_protokoll(client, testnutzer):
    """POST/PATCH /projekte, PUT beteiligte, PUT provisionen: je Änderung ein Eintrag mit Kanal web und Benutzer;
    unverändert erneut gesendete Listen erzeugen keinen Eintrag."""
    from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api

    f = firma_anlegen(client, "Protokollfirma GmbH")
    p = projekt_anlegen_api(client, "Protokollprojekt")
    client.patch(f"{API}/projekte/{p['id']}", json={"budgetpreis": 1000})
    als(client, "TGF")
    assert client.put(f"{API}/projekte/{p['id']}/beteiligte", json={"beteiligte": [{"firma_id": f["id"], "rolle": "planer"}]}).status_code == 200
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]})
    assert r.status_code == 200, r.text
    # unverändert erneut senden -> kein neuer Eintrag
    client.put(f"{API}/projekte/{p['id']}/beteiligte", json={"beteiligte": [{"firma_id": f["id"], "rolle": "planer"}]})
    client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer_id("TVK"), "anteil_pct": 100}]})
    with neue_sitzung() as s:
        zeilen = s.execute(
            text(
                "SELECT tabelle, aktion, kanal, benutzer_id FROM aenderungsprotokoll "
                "WHERE tabelle IN ('projekt', 'projekt_beteiligung', 'projekt_provision') ORDER BY id"
            )
        ).all()
    assert [(z[0], z[1]) for z in zeilen] == [
        ("projekt", "INSERT"),
        ("projekt", "UPDATE"),
        ("projekt_beteiligung", "INSERT"),
        ("projekt_provision", "INSERT"),
    ]
    assert all(z[2] == "web" for z in zeilen)
    assert [z[3] for z in zeilen] == [benutzer_id("TVK")] * 2 + [benutzer_id("TGF")] * 2


# ---------------------------------------------------------------- Block P, Scheibe B: Rechnung, Ausschreibung, Aufgabe [P-10] [P-12] [P-14]

SCHEIBE_B_TABELLEN = {"rechnung": [], "ausschreibung": [], "aufgabe": ["outlook_sync_am", "outlook_aenderung", "geaendert_am", "geaendert_von"]}


def test_t06_rechnung_ausschreibung_aufgabe_haben_protokoll_trigger():
    trigger = _protokoll_trigger()
    for tabelle, ohne in SCHEIBE_B_TABELLEN.items():
        assert trigger.get(tabelle) == ohne, tabelle


def test_t06_rechnung_ausschreibung_aufgabe_ueber_die_api_im_protokoll(client, testnutzer):
    """POST/PATCH/DELETE /rechnungen, POST/PATCH /ausschreibungen, POST/PATCH /aufgaben und erledigt:
    je Änderung ein Eintrag mit Kanal web und Benutzer; ein reiner Outlook-Abgleich erzeugt keinen Eintrag."""
    from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api

    f = firma_anlegen(client, "Protokoll Scheibe B GmbH")
    p = projekt_anlegen_api(client, "Protokoll Scheibe B")
    als(client, "TID")
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "PR-1", "firma_id": f["id"], "projekt_id": p["id"], "rechnungsdatum": "2026-12-01", "betrag_netto": 100})
    rid = r.json()["id"]
    client.patch(f"{API}/rechnungen/{rid}", json={"betrag_netto": 120})
    client.patch(f"{API}/rechnungen/{rid}", json={"betrag_netto": 120})  # unverändert -> kein Eintrag
    assert client.delete(f"{API}/rechnungen/{rid}").status_code == 204
    aid = client.post(f"{API}/ausschreibungen", json={"projekt_id": p["id"], "bezeichnung": "LV", "abgabefrist": "2027-01-20T12:00:00+01:00"}).json()["id"]
    client.patch(f"{API}/ausschreibungen/{aid}", json={"abgegeben_am": "2027-01-19T12:00:00+01:00"})
    gid = client.post(f"{API}/aufgaben", json={"titel": "Protokollaufgabe", "projekt_id": p["id"]}).json()["id"]
    client.patch(f"{API}/aufgaben/{gid}", json={"titel": "Protokollaufgabe neu"})
    client.post(f"{API}/aufgaben/{gid}/erledigt")
    client.post(f"{API}/aufgaben/{gid}/erledigt")  # zweites Mal -> keine Änderung
    with neue_sitzung(kanal="integration") as s:  # reiner Abgleich (P-15): nur ausgeblendete Spalten
        s.execute(text("UPDATE aufgabe SET outlook_sync_am = now(), outlook_aenderung = 'ck-1' WHERE id = :i"), {"i": gid})
        s.commit()
    with neue_sitzung() as s:
        zeilen = s.execute(
            text(
                "SELECT tabelle, aktion, kanal, benutzer_id, alt, neu FROM aenderungsprotokoll "
                "WHERE tabelle IN ('rechnung', 'ausschreibung', 'aufgabe') ORDER BY id"
            )
        ).all()
    assert [(z[0], z[1]) for z in zeilen] == [
        ("rechnung", "INSERT"),
        ("rechnung", "UPDATE"),
        ("rechnung", "DELETE"),
        ("ausschreibung", "INSERT"),
        ("ausschreibung", "UPDATE"),
        ("aufgabe", "INSERT"),
        ("aufgabe", "UPDATE"),
        ("aufgabe", "UPDATE"),
    ]
    assert all(z[2] == "web" and z[3] == benutzer_id("TID") for z in zeilen)
    assert zeilen[2][4]["nummer"] == "PR-1" and float(zeilen[2][4]["betrag_netto"]) == 120.0  # gelöschte Rechnung bleibt nachvollziehbar
    assert zeilen[7][4]["erledigt_am"] is None and zeilen[7][5]["erledigt_am"] is not None


# ---------------------------------------------------------------- Block P, Scheibe C: Förderung, Reklamation, Aufgabe löschen [P-14] [P-17] [P-18]


def test_t06_foerderung_reklamation_haben_protokoll_trigger():
    trigger = _protokoll_trigger()
    assert trigger.get("foerderung") == [] and trigger.get("reklamation") == []


def test_t06_foerderung_reklamation_und_aufgabe_loeschen_ueber_die_api_im_protokoll(client, testnutzer):
    """POST/PATCH /foerderungen, POST/PATCH /reklamationen, DELETE /aufgaben: je Änderung ein Eintrag mit Kanal web
    und Benutzer; unverändert gesendete Werte erzeugen keinen Eintrag; die gelöschte Aufgabe bleibt nachvollziehbar."""
    from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api

    f = firma_anlegen(client, "Protokoll Scheibe C GmbH")
    p = projekt_anlegen_api(client, "Protokoll Scheibe C")
    als(client, "TID")
    fid = client.post(f"{API}/foerderungen", json={"projekt_id": p["id"], "programm": "sonstiges", "frist_antrag": "2027-03-01"}).json()["id"]
    client.patch(f"{API}/foerderungen/{fid}", json={"status": "beantragt"})
    client.patch(f"{API}/foerderungen/{fid}", json={"status": "beantragt"})  # unverändert
    rid = client.post(f"{API}/reklamationen", json={"art": "garantiefall", "firma_id": f["id"], "projekt_id": p["id"], "beschreibung": "Flackern"}).json()["id"]
    client.patch(f"{API}/reklamationen/{rid}", json={"status": "erledigt"})
    client.patch(f"{API}/reklamationen/{rid}", json={"status": "erledigt"})  # unverändert
    gid = client.post(f"{API}/aufgaben", json={"titel": "Wird gelöscht", "projekt_id": p["id"]}).json()["id"]
    assert client.delete(f"{API}/aufgaben/{gid}").status_code == 204
    with neue_sitzung() as s:
        zeilen = s.execute(
            text(
                "SELECT tabelle, aktion, kanal, benutzer_id, alt, neu FROM aenderungsprotokoll "
                "WHERE tabelle IN ('foerderung', 'reklamation', 'aufgabe') ORDER BY id"
            )
        ).all()
    assert [(z[0], z[1]) for z in zeilen] == [
        ("foerderung", "INSERT"),
        ("foerderung", "UPDATE"),
        ("reklamation", "INSERT"),
        ("reklamation", "UPDATE"),
        ("aufgabe", "INSERT"),
        ("aufgabe", "DELETE"),
    ]
    assert all(z[2] == "web" and z[3] == benutzer_id("TID") for z in zeilen)
    assert zeilen[1][4]["status"] == "geplant" and zeilen[1][5]["status"] == "beantragt"
    assert zeilen[3][5]["status"] == "erledigt" and zeilen[3][5]["erledigt_am"] is not None
    assert zeilen[5][4]["titel"] == "Wird gelöscht"
