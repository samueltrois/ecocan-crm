"""Abnahme Block R: R-01 (Rechte je Person, Rollenvorlagen, Schutz des letzten Admins), R-02 (Schalter je Person),
R-03 (eigene Berechtigung für neue Felder und Auswahlwerte) [T-07].

Wortlaut:
- R-01 Rechte je Person, Rollenvorlagen: Geschäftsführung, Verkauf, Innendienst/Technik, externe Akquise
- R-02 Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten.
- R-03 Neue Felder und Auswahlwerte darf nur eine eigene Berechtigung anlegen. Wer sie bekommt, ist offen.

Grundlage für Details: docs/architektur.md §14.1–§14.5, backend/API-VERTRAG.md „# Block R“ (R1–R4) mit Ergänzungen.
Auslöser außerhalb der API (siehe docs/abnahme-block-r.md): direkte SQL-Anweisungen, um die zweite Sicherung in der
Datenbank (Trigger aus 0008) zu prüfen. Nur erfundene Testdaten.
"""

import threading

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.db import neue_sitzung
from tests.abnahme._basis import API, als, benutzer, fehlercode, firma_daten, neue_firma, projekt_neu, rechte_setzen, tag
from tests.abnahme._bestellung_basis import bestellung, kunde, lieferant
from tests.conftest import ADMIN, TEST_DB, TEST_PASSWORT, anmelden
from tests.hilfen import als_admin

VIER_VORLAGEN = {"geschaeftsfuehrung": "Geschäftsführung", "verkauf": "Verkauf", "innendienst": "Innendienst/Technik",
                 "externe_akquise": "Externe Akquise"}
SIEBEN = ("firma", "person", "beschaeftigung", "projekt", "angebot", "bestellung", "lead")
# feste Anweisungen je Tabelle (zweite Sicherung, Trigger zusatzfelder_pruefen aus 0008)
UNBEKANNT_PER_SQL = {
    "firma": "UPDATE firma SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "person": "UPDATE person SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "beschaeftigung": "UPDATE beschaeftigung SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "projekt": "UPDATE projekt SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "angebot": "UPDATE angebot SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "bestellung": "UPDATE bestellung SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
    "lead": "UPDATE lead SET zusatzfelder = '{\"geheimfeld\": \"x\"}'::jsonb WHERE id = :i",
}
GESPEICHERT = {
    "firma": "SELECT zusatzfelder::text FROM firma WHERE id = :i",
    "person": "SELECT zusatzfelder::text FROM person WHERE id = :i",
    "beschaeftigung": "SELECT zusatzfelder::text FROM beschaeftigung WHERE id = :i",
    "projekt": "SELECT zusatzfelder::text FROM projekt WHERE id = :i",
    "angebot": "SELECT zusatzfelder::text FROM angebot WHERE id = :i",
    "bestellung": "SELECT zusatzfelder::text FROM bestellung WHERE id = :i",
    "lead": "SELECT zusatzfelder::text FROM lead WHERE id = :i",
}


def _sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


def _sql_fehler(befehl: str, **p) -> str:
    """SQL-Anweisung, die die Datenbank ablehnen muss (auch erst beim COMMIT); liefert die Meldung."""
    with neue_sitzung(kanal="job") as s:
        with pytest.raises(DBAPIError) as fehler:
            s.execute(text(befehl), p)
            s.commit()
        s.rollback()
    return str(fehler.value.orig)


def _benutzer_neu(client, kuerzel: str, vorlage: str, passwort: str | None = TEST_PASSWORT) -> dict:
    als_admin(client)
    daten = {"kuerzel": kuerzel, "vorname": "Rita", "nachname": f"Rechte{kuerzel}", "email": f"{kuerzel.lower()}@abnahme.example",
             "passwort": passwort, "rollenvorlage": vorlage}
    r = client.post(f"{API}/benutzer", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def _detail(ausgabe: dict) -> dict[str, dict]:
    return {d["code"]: d for d in ausgabe["rechte_detail"]}


# ---------------------------------------------------------------- R-01 Rollenvorlagen und Rechte je Person


def test_abnahme_r01_vier_rollenvorlagen_mit_namen_aus_dem_wortlaut(client, testnutzer):
    als_admin(client)
    r = client.get(f"{API}/rollenvorlagen")
    assert r.status_code == 200, r.text
    vorlagen = {v["code"]: v for v in r.json()}
    assert {c: v["bezeichnung"] for c, v in vorlagen.items()} == VIER_VORLAGEN
    alle_rechte = {x["code"] for x in client.get(f"{API}/rechte").json()}
    for v in vorlagen.values():
        assert set(v["rechte"]) <= alle_rechte
    assert len({tuple(sorted(v["rechte"])) for v in vorlagen.values()}) == 4   # vier verschiedene Vorlagen
    # Nur lesend (Frage 38): kein Schreibweg für Vorlagen
    for methode in ("POST", "PUT", "PATCH", "DELETE"):
        pfad = f"{API}/rollenvorlagen" if methode == "POST" else f"{API}/rollenvorlagen/{vorlagen['verkauf']['id']}"
        assert client.request(methode, pfad, json={}).status_code in (404, 405), methode
    # Die vier Testpersonen: wirksame Rechte = Vorlage (ohne Abweichung), rechte_detail vollständig und stimmig
    for vorlage, kuerzel in testnutzer.items():
        b = client.get(f"{API}/benutzer/{benutzer(kuerzel)}").json()
        assert b["rollenvorlage"]["code"] == vorlage and b["abweichungen"] == []
        assert sorted(b["rechte"]) == sorted(vorlagen[vorlage]["rechte"])
        det = _detail(b)
        assert set(det) == alle_rechte
        for code, d in det.items():
            assert d["vorlage"] is (code in vorlagen[vorlage]["rechte"]) and d["abweichung"] is None
            assert d["wirksam"] is d["vorlage"]


def test_abnahme_r01_abweichung_je_person_wirkt_in_beide_richtungen(client, testnutzer):
    """Recht zusätzlich erteilen und entziehen wirkt im Verhalten der API, nur für diese Person."""
    f = neue_firma(client, "Abnahme Rechte je Person GmbH")
    als(client, "TEA")   # externe Akquise: kein firma.bearbeiten
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Linz"}).status_code == 403
    als(client, "TVK")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Linz"}).status_code == 200
    rechte_setzen(client, "TEA", {"firma.bearbeiten": True})
    rechte_setzen(client, "TVK", {"firma.bearbeiten": False})
    als(client, "TEA")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Wels"}).status_code == 200
    als(client, "TVK")
    r = client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Steyr"})
    assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung", r.text
    # andere Person derselben Vorlage bleibt unberührt
    neu = _benutzer_neu(client, "RVK", "verkauf")
    anmelden(client, neu["email"])
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Enns"}).status_code == 200
    als_admin(client)
    d = _detail(client.get(f"{API}/benutzer/{benutzer('TVK')}").json())["firma.bearbeiten"]
    assert (d["vorlage"], d["abweichung"], d["wirksam"]) == (True, False, False)
    d = _detail(client.get(f"{API}/benutzer/{benutzer('TEA')}").json())["firma.bearbeiten"]
    assert (d["vorlage"], d["abweichung"], d["wirksam"]) == (False, True, True)
    # leere Liste = genau die Vorlage
    rechte_setzen(client, "TVK", {})
    als(client, "TVK")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Ried"}).status_code == 200


def test_abnahme_r01_ueberfluessige_abweichungen_und_vorlagenwechsel(client, testnutzer):
    als_admin(client)
    bid = benutzer("TVK")
    r = client.put(f"{API}/benutzer/{bid}/rechte", json={"abweichungen": [
        {"recht_code": "firma.lesen_alle", "erlaubt": True},       # schon in der Vorlage -> überflüssig
        {"recht_code": "benutzer.verwalten", "erlaubt": False},    # nicht in der Vorlage -> überflüssig
        {"recht_code": "preise.ek_sehen", "erlaubt": False}]})     # echter Entzug
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["abweichungen"] == [{"recht_code": "preise.ek_sehen", "erlaubt": False}]
    assert set(b["hinweise"]) == {"abweichung_ueberfluessig:firma.lesen_alle", "abweichung_ueberfluessig:benutzer.verwalten"}
    for abw, code in (([{"recht_code": "gibt.es_nicht", "erlaubt": True}], "recht_unbekannt"),
                      ([{"recht_code": "preise.ek_sehen", "erlaubt": False}, {"recht_code": "preise.ek_sehen", "erlaubt": True}],
                       "recht_doppelt")):
        r = client.put(f"{API}/benutzer/{bid}/rechte", json={"abweichungen": abw})
        assert r.status_code == 422 and fehlercode(r) == code, r.text
    r = client.put(f"{API}/benutzer/{bid}/rechte", json={"abweichungen": [
        {"recht_code": "preise.ek_sehen", "erlaubt": False}, {"recht_code": "import.ausfuehren", "erlaubt": True}]})
    assert r.status_code == 200
    # Wechsel auf innendienst: Entzug von preise.ek_sehen bleibt; import.ausfuehren ist dort Vorlage -> bereinigt
    r = client.patch(f"{API}/benutzer/{bid}", json={"rollenvorlage": "innendienst"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["rollenvorlage"]["code"] == "innendienst"
    assert b["abweichungen"] == [{"recht_code": "preise.ek_sehen", "erlaubt": False}]
    assert any(h.startswith("abweichungen_bereinigt:") and "import.ausfuehren" in h for h in b["hinweise"]), b["hinweise"]
    assert "preise.ek_sehen" not in b["rechte"] and "import.ausfuehren" in b["rechte"]
    als(client, "TVK")
    assert client.get(f"{API}/produktgruppen/faktoren").status_code == 403   # Entzug wirkt nach dem Wechsel weiter
    # Filter der Liste; ohne benutzer.verwalten 403
    ohne_login = _benutzer_neu(client, "RXL", "verkauf", passwort=None)
    ids = {x["id"] for x in client.get(f"{API}/benutzer", params={"hat_login": "false"}).json()}
    assert ohne_login["id"] in ids and bid not in ids
    als(client, "TVK")
    r = client.get(f"{API}/benutzer")
    assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung"


def test_abnahme_r01_deaktivieren_und_passwort_widerrufen_alle_token(client, testnutzer):
    als(client, "TVK")
    tok = client.post(f"{API}/auth/token", json={"name": "Abnahme", "art": "api", "gueltig_tage": 1}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    client.cookies.clear()
    assert client.get(f"{API}/auth/ich", headers=h).status_code == 200
    als_admin(client)
    assert client.patch(f"{API}/benutzer/{benutzer('TVK')}", json={"aktiv": False}).status_code == 200
    client.cookies.clear()
    assert client.get(f"{API}/auth/ich", headers=h).status_code == 401
    als_admin(client)
    assert client.patch(f"{API}/benutzer/{benutzer('TVK')}", json={"aktiv": True}).status_code == 200
    client.cookies.clear()
    assert client.get(f"{API}/auth/ich", headers=h).status_code == 401   # Reaktivieren belebt alte Token nicht
    # Passwort durch den Admin: Token der Person widerrufen
    als(client, "TID")
    tok2 = client.post(f"{API}/auth/token", json={"art": "mcp", "gueltig_tage": 1}).json()["token"]
    als_admin(client)
    r = client.patch(f"{API}/benutzer/{benutzer('TID')}", json={"passwort": "Neu-Passwort-2026!"})
    assert r.status_code == 200, r.text
    client.cookies.clear()
    assert client.get(f"{API}/auth/ich", headers={"Authorization": f"Bearer {tok2}"}).status_code == 401
    # eigenes Passwort: altes falsch 422, zu kurz 422, sonst 204; die laufende Sitzung bleibt
    als(client, "TGF")
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": "falsch-falsch", "neues_passwort": "Langes-Passwort-1"})
    assert r.status_code == 422 and fehlercode(r) == "passwort_falsch"
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": TEST_PASSWORT, "neues_passwort": "kurz"})
    assert r.status_code == 422
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": TEST_PASSWORT, "neues_passwort": "Langes-Passwort-1"})
    assert r.status_code == 204, r.text
    assert client.get(f"{API}/auth/ich").status_code == 200


# ---------------------------------------------------------------- R-01 Schutz des letzten Admins (§14.2)


def _nur_ein_admin(client) -> int:
    """Ohne Testnutzer: ADM ist die einzige aktive Person mit Login und benutzer.verwalten."""
    me = anmelden(client, ADMIN["login"], ADMIN["passwort"])
    assert client.get(f"{API}/benutzer/{me['id']}").json()["ist_letzter_admin"] is True
    return me["id"]


def _letzter_admin(r, grund: str, bid: int) -> None:
    assert r.status_code == 409 and fehlercode(r) == "letzter_admin", r.text
    assert r.json()["details"]["grund"] == grund and r.json()["details"]["benutzer_id"] == bid


def test_abnahme_r01_letzter_admin_alle_vier_wege_409(client):
    adm = _nur_ein_admin(client)
    # Weg 1 (deaktivieren): nur die Person selbst könnte es -> selbst_deaktivieren greift zuerst; DB-Sicherung im Test unten
    r = client.patch(f"{API}/benutzer/{adm}", json={"aktiv": False})
    assert r.status_code == 409 and fehlercode(r) == "selbst_deaktivieren", r.text
    _letzter_admin(client.patch(f"{API}/benutzer/{adm}", json={"passwort": None}), "login_entfernen", adm)
    _letzter_admin(client.patch(f"{API}/benutzer/{adm}", json={"rollenvorlage": "verkauf"}), "rollenvorlage", adm)
    _letzter_admin(client.put(f"{API}/benutzer/{adm}/rechte", json={"abweichungen": [
        {"recht_code": "benutzer.verwalten", "erlaubt": False}]}), "recht_entzogen", adm)
    b = client.get(f"{API}/benutzer/{adm}").json()
    assert b["aktiv"] and b["hat_login"] and b["rollenvorlage"]["code"] == "geschaeftsfuehrung" and b["abweichungen"] == []
    # Weg 4b „Zusatz weglassen“: zweite Person (Verkauf + Zusatz benutzer.verwalten) wird einzige Admin
    neu = _benutzer_neu(client, "RAD", "verkauf")
    r = client.put(f"{API}/benutzer/{neu['id']}/rechte", json={"abweichungen": [{"recht_code": "benutzer.verwalten", "erlaubt": True}]})
    assert r.status_code == 200
    assert client.patch(f"{API}/benutzer/{adm}", json={"rollenvorlage": "verkauf"}).status_code == 200   # zwei Admins: geht
    anmelden(client, neu["email"])
    assert client.get(f"{API}/benutzer/{neu['id']}").json()["ist_letzter_admin"] is True
    _letzter_admin(client.put(f"{API}/benutzer/{neu['id']}/rechte", json={"abweichungen": []}), "recht_entzogen", neu["id"])
    # ADM bekommt die Vorlage zurück (zwei Admins), dann darf RAD das Zusatzrecht abgeben
    assert client.patch(f"{API}/benutzer/{adm}", json={"rollenvorlage": "geschaeftsfuehrung"}).status_code == 200
    r = client.put(f"{API}/benutzer/{neu['id']}/rechte", json={"abweichungen": []})   # mit zwei Admins geht der Entzug
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/benutzer").status_code == 403


def test_abnahme_r01_letzter_admin_datenbank_sichert_jeden_weg(client):
    """Zweite Sicherung (verzögerter Trigger): direkte SQL-Änderungen am letzten Admin scheitern beim COMMIT."""
    adm = _nur_ein_admin(client)
    for befehl in ("UPDATE benutzer SET aktiv = false WHERE id = :b",
                   "UPDATE benutzer SET passwort_hash = NULL WHERE id = :b",
                   "UPDATE benutzer SET rollenvorlage_id = (SELECT id FROM rollenvorlage WHERE code = 'verkauf') WHERE id = :b",
                   "INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) VALUES (:b, 'benutzer.verwalten', false)"):
        assert "letzter_admin" in _sql_fehler(befehl, b=adm), befehl
    assert "letzter_admin" in _sql_fehler(
        "DELETE FROM rollenvorlage_recht WHERE recht_code = 'benutzer.verwalten' "
        "AND rollenvorlage_id = (SELECT id FROM rollenvorlage WHERE code = 'geschaeftsfuehrung')")
    als_admin(client)
    assert client.get(f"{API}/benutzer/{adm}").json()["ist_letzter_admin"] is True


def test_abnahme_r01_letzter_admin_gleichzeitiger_entzug_genau_einer_scheitert(client):
    """Zwei Admins entziehen sich gleichzeitig gegenseitig das Recht: genau eine Transaktion scheitert (§14.2 Wettlauf)."""
    adm = _nur_ein_admin(client)
    zweit = _benutzer_neu(client, "RZW", "geschaeftsfuehrung")["id"]
    eng = create_engine(TEST_DB)
    barriere = threading.Barrier(2)
    ergebnis: dict[int, str] = {}

    def entziehen(ziel: int) -> None:
        with eng.connect() as v:
            try:
                v.execute(text("SELECT set_config('app.kanal', 'job', true)"))
                v.execute(text("INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) VALUES (:b, 'benutzer.verwalten', false)"),
                          {"b": ziel})
                barriere.wait(timeout=10)
                v.commit()
                ergebnis[ziel] = "ok"
            except DBAPIError as e:
                ergebnis[ziel] = "letzter_admin" if "letzter_admin" in str(e.orig) else str(e.orig)
                v.rollback()

    t = [threading.Thread(target=entziehen, args=(b,)) for b in (adm, zweit)]
    for x in t:
        x.start()
    for x in t:
        x.join(timeout=30)
    eng.dispose()
    assert sorted(ergebnis.values()) == ["letzter_admin", "ok"], ergebnis
    with neue_sitzung() as s:
        assert s.execute(text("SELECT admin_anzahl()")).scalar_one() == 1


# ---------------------------------------------------------------- R-02 beide Schalter je Person


def test_abnahme_r02_beide_rechte_in_allen_vorlagen_und_je_person_abschaltbar(client, testnutzer):
    als_admin(client)
    for v in client.get(f"{API}/rollenvorlagen").json():
        assert {"firma.lesen_alle", "preise.ek_sehen"} <= set(v["rechte"]), v["code"]   # „vorerst sehen alle alles“
    eigen = neue_firma(client, "Abnahme Schalter Eigen GmbH", betreuer_id=benutzer("TEA"))
    fremd = neue_firma(client, "Abnahme Schalter Fremd GmbH")
    for k in ("TGF", "TVK", "TID", "TEA"):   # alle vier sehen alles, auch die externe Akquise
        als(client, k)
        assert client.get(f"{API}/firmen/{fremd['id']}").status_code == 200, k
        assert client.get(f"{API}/produktgruppen/faktoren").status_code == 200, k
    rechte_setzen(client, "TEA", {"firma.lesen_alle": False, "preise.ek_sehen": False})
    als(client, "TEA")
    assert client.get(f"{API}/firmen/{fremd['id']}").status_code == 404
    assert client.get(f"{API}/firmen/{eigen['id']}").status_code == 200
    assert {f["id"] for f in client.get(f"{API}/firmen", params={"pro_seite": 200}).json()["eintraege"]} == {eigen["id"]}
    assert client.get(f"{API}/produktgruppen/faktoren").status_code == 403
    als(client, "TVK")   # andere unberührt
    assert client.get(f"{API}/firmen/{fremd['id']}").status_code == 200
    rechte_setzen(client, "TEA", {"preise.ek_sehen": False})   # einzeln wieder einschalten
    als(client, "TEA")
    assert client.get(f"{API}/firmen/{fremd['id']}").status_code == 200
    assert client.get(f"{API}/produktgruppen/faktoren").status_code == 403


# ---------------------------------------------------------------- R-03 eigene Berechtigung


def test_abnahme_r03_felder_verwalten_in_keiner_vorlage_und_ohne_recht_403(client, testnutzer):
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM rollenvorlage_recht WHERE recht_code = 'felder.verwalten'")).scalar_one() == 0
    als_admin(client)
    assert client.get(f"{API}/rechte/inhaber", params={"recht": "felder.verwalten"}).json() == []
    wert = next(l for l in client.get(f"{API}/auswahllisten").json() if l["code"] == "lead_quelle")["werte"][0]
    feld = {"objekt": "firma", "code": "region", "bezeichnung": "Region", "datentyp": "text"}
    versuche = [("POST", f"{API}/felddefinitionen", feld),
                ("POST", f"{API}/auswahllisten", {"code": "region", "bezeichnung": "Region"}),
                ("POST", f"{API}/auswahllisten/lead_quelle/werte", {"bezeichnung": "Abnahmemesse"}),
                ("PATCH", f"{API}/auswahllisten/lead_quelle/werte/{wert['id']}", {"bezeichnung": "Umbenannt"}),
                ("PATCH", f"{API}/auswahllisten/lead_quelle", {"bezeichnung": "Umbenannt"}),
                ("PUT", f"{API}/auswahllisten/lead_quelle/reihenfolge", {"ids": [wert["id"]]})]
    for wer in ("ADM", "TGF", "TVK", "TID", "TEA"):   # jede Vorlage, auch Geschäftsführung und Admin
        als_admin(client) if wer == "ADM" else als(client, wer)
        for methode, pfad, body in versuche:
            r = client.request(methode, pfad, json=body)
            assert r.status_code == 403 and fehlercode(r) == "keine_berechtigung", (wer, methode, pfad, r.text)
            assert r.json()["details"]["recht"] == "felder.verwalten"
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM feld_definition")).scalar_one() == 0
        assert s.execute(text("SELECT count(*) FROM auswahlliste WHERE code = 'region'")).scalar_one() == 0
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE bezeichnung IN ('Abnahmemesse', 'Umbenannt')")).scalar_one() == 0
    # Umweg Vorschlag: ohne das Recht nur vorschlagen; kein Wert, und niemand ohne das Recht kann freigeben
    als(client, "TVK")
    r = client.post(f"{API}/auswahllisten/lead_quelle/vorschlaege", json={"bezeichnung": "Abnahmemesse"})
    assert r.status_code == 200, r.text
    fid = r.json()["freigabe_id"]
    assert fid is not None
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE bezeichnung = 'Abnahmemesse'")).scalar_one() == 0
    for wer in ("TVK", "TGF", "TID"):
        als(client, wer)
        r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
        assert r.status_code in (403, 404), (wer, r.text)
    # „Wer sie bekommt, ist offen“: der Admin vergibt sie (hier an TID) -> jetzt geht alles
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als_admin(client)
    assert [x["kuerzel"] for x in client.get(f"{API}/rechte/inhaber", params={"recht": "felder.verwalten"}).json()] == ["TID"]
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/felddefinitionen", json=feld).status_code == 201
    assert client.post(f"{API}/auswahllisten", json={"code": "region", "bezeichnung": "Region"}).status_code == 201
    r = client.post(f"{API}/auswahllisten/region/werte", json={"bezeichnung": "Tirol"})
    assert r.status_code == 201, r.text
    assert client.patch(f"{API}/auswahllisten/region/werte/{r.json()['id']}", json={"bezeichnung": "Tirol Ost"}).status_code == 200
    # MCP-Token schreibt hier nie (auch mit dem Recht)
    tok = client.post(f"{API}/auth/token", json={"art": "mcp", "gueltig_tage": 1}).json()["token"]
    client.cookies.clear()
    r = client.post(f"{API}/felddefinitionen", headers={"Authorization": f"Bearer {tok}"}, json={**feld, "code": "region_mcp"})
    assert r.status_code == 403 and fehlercode(r) == "mcp_nur_ueber_entwurf", r.text


def _sieben_objekte(client) -> dict:
    """Je ein Datensatz der sieben Objekte über die API."""
    k = kunde(client, "Abnahme Zusatz Kunde GmbH")
    k2 = kunde(client, "Abnahme Zusatz Zweitfirma GmbH")
    lief = lieferant(client, "Abnahme Zusatz Lieferant AG")
    als(client, "TID")
    r = client.post(f"{API}/personen", json={"nachname": "Zusatzmann", "vorname": "Ute", "beschaeftigung": {"firma_id": k["id"]}})
    assert r.status_code == 201, r.text
    person = r.json()
    p = projekt_neu(client, "Abnahme Zusatz Projekt")
    als(client, "TVK")
    a = client.post(f"{API}/angebote", json={"firma_id": k["id"], "vertriebsweg": "direkt", "datum": "2026-12-22"})
    assert a.status_code == 201, a.text
    b = bestellung(client, k["id"], lief["id"], vk=100)
    als(client, "TVK")
    lead = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Abnahme Zusatz Lead KG"})
    assert lead.status_code == 201, lead.text
    return {"k": k, "k2": k2, "lief": lief, "person": person, "besch": person["beschaeftigungen"][0], "projekt": p,
            "angebot": a.json(), "bestellung": b, "lead": lead.json()}


def test_abnahme_r03_unbekannter_zusatzfeld_schluessel_an_allen_sieben_objekten_abgelehnt(client, testnutzer):
    """Kein Weg erzeugt ein neues Feld ohne Felddefinition: alle Schreib-Endpunkte der Tabelle R2 422, Datenbank lehnt ab."""
    d = _sieben_objekte(client)
    neu = {"geheimfeld": "x"}
    als(client, "TID")   # darf diese Objekte schreiben, hat aber kein felder.verwalten
    aufrufe = [
        ("firma", "POST", "/firmen", {**firma_daten("Abnahme Neu Zusatz GmbH", aehnliche_bestaetigt=True), "zusatzfelder": neu}),
        ("firma", "PATCH", f"/firmen/{d['k']['id']}", {"zusatzfelder": neu}),
        ("firma", "POST", "/firmenvorschlaege", {**firma_daten("Abnahme Vorschlag Zusatz GmbH", aehnliche_bestaetigt=True),
                                                 "zusatzfelder": neu}),
        ("person", "POST", "/personen", {"nachname": "Neumann", "beschaeftigung": {"firma_id": d["k"]["id"]}, "zusatzfelder": neu}),
        ("person", "PATCH", f"/personen/{d['person']['id']}", {"zusatzfelder": neu}),
        ("beschaeftigung", "POST", "/personen", {"nachname": "Neufrau", "beschaeftigung": {"firma_id": d["k"]["id"], "zusatzfelder": neu}}),
        ("beschaeftigung", "POST", f"/personen/{d['person']['id']}/beschaeftigungen", {"firma_id": d["k2"]["id"], "zusatzfelder": neu}),
        ("beschaeftigung", "PATCH", f"/beschaeftigungen/{d['besch']['id']}", {"zusatzfelder": neu}),
        ("beschaeftigung", "POST", f"/personen/{d['person']['id']}/firmenwechsel", {"neue_firma_id": d["k2"]["id"], "zusatzfelder": neu}),
        ("projekt", "POST", "/projekte", {"name": "Abnahme Neu", "phase": "anfrage", "wiedervorlage_am": tag(7),
                                          "verantwortlich_id": benutzer("TVK"), "zusatzfelder": neu}),
        ("projekt", "PATCH", f"/projekte/{d['projekt']['id']}", {"zusatzfelder": neu}),
        ("angebot", "POST", "/angebote", {"firma_id": d["k"]["id"], "vertriebsweg": "direkt", "datum": "2026-12-22", "zusatzfelder": neu}),
        ("angebot", "PATCH", f"/angebote/{d['angebot']['id']}", {"zusatzfelder": neu}),
        ("bestellung", "POST", "/bestellungen", {"kunde_firma_id": d["k"]["id"], "lieferant_firma_id": d["lief"]["id"], "vk_netto": 10,
                                                 "verkaeufer_id": benutzer("TVK"), "zusatzfelder": neu}),
        ("bestellung", "PATCH", f"/bestellungen/{d['bestellung']['id']}", {"zusatzfelder": neu}),
        ("lead", "POST", "/leads", {"quelle": "messe", "firmenname": "Abnahme Neu Lead", "zusatzfelder": neu}),
        ("lead", "PATCH", f"/leads/{d['lead']['id']}", {"zusatzfelder": neu}),
    ]
    assert {o for o, *_ in aufrufe} == set(SIEBEN)
    for objekt, methode, pfad, body in aufrufe:
        r = client.request(methode, API + pfad, json=body)
        assert r.status_code == 422 and fehlercode(r) == "zusatzfeld_unbekannt", (objekt, methode, pfad, r.status_code, r.text)
        assert r.json()["details"]["feld"].endswith("zusatzfelder.geheimfeld"), r.json()
    # zweite Sicherung: direktes UPDATE in jeder der sieben Tabellen
    ids = {"firma": d["k"]["id"], "person": d["person"]["id"], "beschaeftigung": d["besch"]["id"], "projekt": d["projekt"]["id"],
           "angebot": d["angebot"]["id"], "bestellung": d["bestellung"]["id"], "lead": d["lead"]["id"]}
    for objekt, i in ids.items():
        meldung = _sql_fehler(UNBEKANNT_PER_SQL[objekt], i=i)
        assert "zusatzfeld_unbekannt" in meldung, (objekt, meldung)
        assert _sql(GESPEICHERT[objekt], i=i) == "{}"
    # mit dem Recht angelegt: an allen sieben Objekten speicherbar, PATCH führt zusammen, null entfernt, Typ geprüft
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    for objekt in SIEBEN:
        for code, typ in (("kennung_alt", "text"), ("zweitwert", "zahl")):
            r = client.post(f"{API}/felddefinitionen", json={"objekt": objekt, "code": code, "bezeichnung": code, "datentyp": typ})
            assert r.status_code == 201, (objekt, r.text)
    patch = {"firma": f"/firmen/{d['k']['id']}", "person": f"/personen/{d['person']['id']}",
             "beschaeftigung": f"/beschaeftigungen/{d['besch']['id']}", "projekt": f"/projekte/{d['projekt']['id']}",
             "angebot": f"/angebote/{d['angebot']['id']}", "bestellung": f"/bestellungen/{d['bestellung']['id']}",
             "lead": f"/leads/{d['lead']['id']}"}
    for objekt, pfad in patch.items():
        r = client.patch(API + pfad, json={"zusatzfelder": {"kennung_alt": "K-17", "zweitwert": 3}})
        assert r.status_code == 200, (objekt, r.text)
        r = client.patch(API + pfad, json={"zusatzfelder": {"zweitwert": 4.5}})
        assert r.status_code == 200 and r.json()["zusatzfelder"] == {"kennung_alt": "K-17", "zweitwert": 4.5}, (objekt, r.text)
        r = client.patch(API + pfad, json={"zusatzfelder": {"kennung_alt": None}})
        assert r.status_code == 200 and r.json()["zusatzfelder"] == {"zweitwert": 4.5}, (objekt, r.text)
        for falsch in ("drei", True):
            r = client.patch(API + pfad, json={"zusatzfelder": {"zweitwert": falsch}})
            assert r.status_code == 422 and fehlercode(r) == "zusatzfeld_typ", (objekt, falsch, r.text)


def test_abnahme_r03_felder_typen_pflicht_unveraenderlich_reserviert(client, testnutzer):
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    # R-02 auch für eigene Felder: EK-/Marge-/Faktor-Codes reserviert, Spaltennamen ebenso
    for objekt, code in (("angebot", "ek_test"), ("angebot", "marge_sonder"), ("bestellung", "materialmarge_x"),
                         ("angebot", "faktor_neu"), ("firma", "name")):
        r = client.post(f"{API}/felddefinitionen", json={"objekt": objekt, "code": code, "bezeichnung": "X", "datentyp": "zahl"})
        assert r.status_code == 422 and fehlercode(r) == "feldcode_reserviert", (code, r.text)
    assert "feld_definition_code_reserviert" in _sql_fehler(
        "INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp) VALUES ('angebot', 'ek_sql', 'x', 'zahl')")
    # Liste und Auswahlfeld
    assert client.post(f"{API}/auswahllisten", json={"code": "region", "bezeichnung": "Region"}).status_code == 201
    r = client.post(f"{API}/auswahllisten", json={"code": "region", "bezeichnung": "Region"})
    assert r.status_code == 409 and fehlercode(r) == "liste_vorhanden"
    tirol = client.post(f"{API}/auswahllisten/region/werte", json={"bezeichnung": "Tirol"}).json()
    r = client.post(f"{API}/felddefinitionen", json={"objekt": "firma", "code": "region", "bezeichnung": "Region",
                                                      "datentyp": "auswahl", "auswahlliste": "region"})
    assert r.status_code == 201, r.text
    region = r.json()
    r = client.post(f"{API}/felddefinitionen", json={"objekt": "firma", "code": "region", "bezeichnung": "Doppelt", "datentyp": "text"})
    assert r.status_code == 409 and fehlercode(r) == "feld_vorhanden"
    datum = client.post(f"{API}/felddefinitionen", json={"objekt": "firma", "code": "erstkontakt", "bezeichnung": "Erstkontakt",
                                                          "datentyp": "datum"}).json()
    f = neue_firma(client, "Abnahme Felder Typen GmbH")
    als(client, "TID")
    for zf, code in (({"region": "atlantis"}, "auswahlwert_unbekannt"), ({"erstkontakt": "2026-02-30"}, "zusatzfeld_typ"),
                     ({"erstkontakt": "1899-12-31"}, "zusatzfeld_typ"), ({"region": ["tirol"]}, "zusatzfeld_typ")):
        r = client.patch(f"{API}/firmen/{f['id']}", json={"zusatzfelder": zf})
        assert r.status_code == 422 and fehlercode(r) == code, (zf, r.text)
    r = client.patch(f"{API}/firmen/{f['id']}", json={"zusatzfelder": {"region": tirol["code"], "erstkontakt": "2026-03-01"}})
    assert r.status_code == 200 and r.json()["zusatzfelder"] == {"region": tirol["code"], "erstkontakt": "2026-03-01"}, r.text
    # Kern unveränderlich (API und DB), Löschen mit Werten 409
    r = client.patch(f"{API}/felddefinitionen/{datum['id']}", json={"datentyp": "text"})
    assert r.status_code in (409, 422), r.text
    assert "feld_unveraenderlich" in _sql_fehler("UPDATE feld_definition SET datentyp = 'text' WHERE id = :i", i=datum["id"])
    r = client.delete(f"{API}/felddefinitionen/{region['id']}")
    assert r.status_code == 409 and fehlercode(r) == "feld_in_verwendung" and r.json()["details"]["anzahl"] == 1, r.text
    # Pflicht im Formular-Weg
    assert client.patch(f"{API}/felddefinitionen/{datum['id']}", json={"pflicht": True}).status_code == 200
    r = client.post(f"{API}/firmen", json={"name": "Abnahme Pflicht GmbH", "status": "interesse", "naechster_kontakt": tag(1),
                                          "aehnliche_bestaetigt": True})
    assert r.status_code == 422 and fehlercode(r) == "zusatzfeld_pflicht", r.text
    # Feld deaktivieren: Wert bleibt gespeichert, erscheint getrennt; neuer Wert 422; Reaktivieren bringt ihn zurück
    assert client.patch(f"{API}/felddefinitionen/{datum['id']}", json={"aktiv": False}).status_code == 200
    r = client.get(f"{API}/firmen/{f['id']}").json()
    assert r["zusatzfelder"] == {"region": tirol["code"]} and r["zusatzfelder_inaktiv"] == {"erstkontakt": "2026-03-01"}
    r = client.patch(f"{API}/firmen/{f['id']}", json={"zusatzfelder": {"erstkontakt": "2026-04-01"}})
    assert r.status_code == 422 and fehlercode(r) == "zusatzfeld_inaktiv", r.text
    assert client.patch(f"{API}/felddefinitionen/{datum['id']}", json={"aktiv": True, "pflicht": False}).status_code == 200
    assert client.get(f"{API}/firmen/{f['id']}").json()["zusatzfelder"]["erstkontakt"] == "2026-03-01"


def test_abnahme_r03_auswahllisten_verwalten_regeln(client, testnutzer):
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten", params={"nur_aktive": "false"}).json()}
    sys_wert = next(w for w in listen["kundenstatus"]["werte"] if w["system"])
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{sys_wert['id']}", json={"aktiv": False})
    assert r.status_code == 409 and fehlercode(r) == "systemwert_gesperrt", r.text
    f = neue_firma(client, "Abnahme Umbenennen GmbH", status=sys_wert["code"])
    als(client, "TID")
    r = client.patch(f"{API}/auswahllisten/kundenstatus/werte/{sys_wert['id']}", json={"bezeichnung": "Abnahme Umbenannt"})
    assert r.status_code == 200, r.text
    zeile = next(x for x in client.get(f"{API}/firmen", params={"pro_seite": 200}).json()["eintraege"] if x["id"] == f["id"])
    assert zeile["status"]["bezeichnung"] == "Abnahme Umbenannt"
    for liste in ("kundenstatus", "projektphase"):
        ids = [w["id"] for w in listen[liste]["werte"]]
        r = client.put(f"{API}/auswahllisten/{liste}/reihenfolge", json={"ids": list(reversed(ids))})
        assert r.status_code == 409 and fehlercode(r) == "reihenfolge_fest", (liste, r.text)
    ids = [w["id"] for w in listen["lead_quelle"]["werte"]]
    r = client.put(f"{API}/auswahllisten/lead_quelle/reihenfolge", json={"ids": list(reversed(ids))})
    assert r.status_code == 200, r.text
    w = listen["lead_quelle"]["werte"][0]
    assert "auswahlwert_unveraenderlich" in _sql_fehler("UPDATE auswahlwert SET code = 'neu_code' WHERE id = :i", i=w["id"])
    assert client.delete(f"{API}/auswahllisten/lead_quelle/werte/{w['id']}").status_code == 405
    # deaktivierter Wert: vorhandene behalten ihn, neu wählen 422
    neu = client.post(f"{API}/auswahllisten/lead_quelle/werte", json={"bezeichnung": "Abnahme Tagung"}).json()
    g = neue_firma(client, "Abnahme Deaktiviert GmbH", lead_quelle=neu["code"])
    als(client, "TID")
    r = client.patch(f"{API}/auswahllisten/lead_quelle/werte/{neu['id']}", json={"aktiv": False})
    assert r.status_code == 200 and r.json()["anzahl_verwendet"] == 1, r.text
    assert client.get(f"{API}/firmen/{g['id']}").json()["lead_quelle"]["code"] == neu["code"]
    r = client.post(f"{API}/firmen", json={"name": "Abnahme Neu Tagung GmbH", "status": "interesse", "naechster_kontakt": tag(1),
                                          "lead_quelle": neu["code"], "aehnliche_bestaetigt": True})
    assert r.status_code == 422 and fehlercode(r) == "auswahlwert_unbekannt", r.text


# ---------------------------------------------------------------- T-06 Kanal api (§14.5)


def test_abnahme_t06_r01_aenderung_mit_api_token_kanal_api_im_protokoll(client, testnutzer):
    f = neue_firma(client, "Abnahme Kanal Api GmbH")
    als(client, "TVK")
    tok = client.post(f"{API}/auth/token", json={"art": "api", "gueltig_tage": 1}).json()["token"]
    client.cookies.clear()
    r = client.patch(f"{API}/firmen/{f['id']}", json={"ort": "Kanaldorf"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200, r.text
    als(client, "TGF")
    e = client.get(f"{API}/protokoll", params={"objekt": "firma", "objekt_id": f["id"], "kanal": "api"}).json()["eintraege"]
    assert len(e) == 1 and e[0]["aktion"] == "UPDATE"
    assert e[0]["benutzer"]["kuerzel"] == "TVK" and e[0]["kanal"] == "api" and e[0]["geaenderte_felder"] == ["ort"]
