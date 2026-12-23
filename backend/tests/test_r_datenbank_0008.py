"""Regeln aus Migration 0008 direkt in der Datenbank (docs/architektur.md 14.2, 14.3, 14.4, 14.10)
[R-01] [R-02] [R-03] [T-06].

Die Datenbank ist die zweite Sicherung: Kein Weg (REST, MCP, Import, Worker) erzeugt ein Feld ohne feld_definition
oder sperrt EcoCan aus der Benutzerverwaltung aus. Nur synthetische Daten.
"""

import threading

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.db import neue_sitzung
from tests.conftest import TEST_DB
from tests.hilfen import feld_anlegen
from tests.hilfen_r import OBJEKTE, sieben_objekte, sql

# feste, geprüfte Tabellennamen (kein Nutzereingang)
UPDATE_ZUSATZ = {t: "UPDATE " + t + " SET zusatzfelder = CAST(:z AS jsonb) WHERE id = :i" for t in OBJEKTE}
KERN_AENDERN = {
    "datentyp": "UPDATE feld_definition SET datentyp = 'zahl' WHERE id = :i",
    "code": "UPDATE feld_definition SET code = 'rv' WHERE id = :i",
    "objekt": "UPDATE feld_definition SET objekt = 'projekt' WHERE id = :i",
    "auswahlliste": "UPDATE feld_definition SET auswahlliste = 'klassifizierung' WHERE id = :i",
}


def _fehler(befehl: str, **p) -> str:
    with pytest.raises(IntegrityError) as e:
        sql(befehl, **p)
    return str(e.value.orig)


@pytest.mark.anforderung("R-03")
def test_r03_db_unbekannter_schluessel_an_allen_sieben_tabellen_abgelehnt(client, testnutzer):
    ids = sieben_objekte(client)
    for objekt in OBJEKTE:
        meldung = _fehler(UPDATE_ZUSATZ[objekt], z='{"frei_erfunden": 1}', i=ids[objekt])
        assert meldung.startswith("zusatzfeld_unbekannt: frei_erfunden"), (objekt, meldung)
    # mit Definition geht es, ein Feld eines anderen Objekts zählt nicht
    feld_anlegen("projekt", "region")
    sql(UPDATE_ZUSATZ["projekt"], z='{"region": "Nord"}', i=ids["projekt"])
    assert _fehler(UPDATE_ZUSATZ["firma"], z='{"region": "Nord"}', i=ids["firma"]).startswith("zusatzfeld_unbekannt")
    # auch beim INSERT
    assert _fehler(
        "INSERT INTO lead (kanal, quelle_id, status, firmenname, zusatzfelder) VALUES ('manuell', "
        "(SELECT id FROM auswahlwert WHERE liste = 'lead_quelle' AND code = 'messe'), 'neu', 'X', '{\"x\": 1}')"
    ).startswith("zusatzfeld_unbekannt")


@pytest.mark.anforderung("R-03")
def test_r03_db_typ_null_und_inaktives_feld(client, testnutzer):
    ids = sieben_objekte(client)
    f = ids["firma"]
    for code, typ in (("t", "text"), ("z", "zahl"), ("d", "datum"), ("j", "ja_nein")):
        feld_anlegen("firma", code, typ)
    feld_anlegen("firma", "a", "auswahl", auswahlliste="klassifizierung")
    feld_anlegen("firma", "m", "mehrfachauswahl", auswahlliste="firmentyp")
    sql(UPDATE_ZUSATZ["firma"], z='{"t": "x", "z": 1.5, "d": "2026-01-31", "j": true, "a": "a", "m": ["kunde"]}', i=f)
    for falsch in ('{"t": 1}', '{"z": "1"}', '{"d": "31.01.2026"}', '{"j": "ja"}', '{"a": ["a"]}', '{"m": []}', '{"m": "kunde"}',
                   '{"t": null}', "[]"):
        meldung = _fehler(UPDATE_ZUSATZ["firma"], z=falsch, i=f)
        assert meldung.startswith("zusatzfeld_typ"), (falsch, meldung)
    # inaktives Feld: Wert bleibt, andere Felder änderbar, Entfernen geht, neuer Wert nicht
    sql("UPDATE feld_definition SET aktiv = false WHERE objekt = 'firma' AND code = 't'")
    sql("UPDATE firma SET zusatzfelder = zusatzfelder || '{\"z\": 2}' WHERE id = :i", i=f)
    assert _fehler("UPDATE firma SET zusatzfelder = zusatzfelder || '{\"t\": \"neu\"}' WHERE id = :i", i=f).startswith("zusatzfeld_inaktiv: t")
    sql("UPDATE firma SET zusatzfelder = zusatzfelder - 't' WHERE id = :i", i=f)
    assert sql("SELECT zusatzfelder ? 't' FROM firma WHERE id = :i", i=f) is False


@pytest.mark.anforderung("R-03")
@pytest.mark.anforderung("R-02")
def test_r02_r03_db_felddefinition_regeln(client, testnutzer):
    ids = sieben_objekte(client)
    # reservierte Codes (EK, Marge, Faktor) [R-02]
    for code in ("ek_sonderpreis", "marge_x", "materialmarge", "faktor2"):
        assert "feld_definition_code_reserviert_ck" in _fehler(
            "INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp) VALUES ('angebot', :c, 'X', 'text')", c=code)
    # Liste genau bei Auswahl-Typen
    assert "feld_definition_liste_ck" in _fehler(
        "INSERT INTO feld_definition (objekt, code, bezeichnung, datentyp, auswahlliste) VALUES ('firma', 'x', 'X', 'text', 'klassifizierung')")
    # Kern unveränderlich, Bezeichnung änderbar
    fid = feld_anlegen("angebot", "rahmenvertrag")
    for befehl in KERN_AENDERN.values():
        assert _fehler(befehl, i=fid).startswith("feld_unveraenderlich")
    sql("UPDATE feld_definition SET bezeichnung = 'Rahmenvertrag Nr.', pflicht = true, sortierung = 5 WHERE id = :i", i=fid)
    # Löschen nur ohne Werte
    sql(UPDATE_ZUSATZ["angebot"], z='{"rahmenvertrag": "RV-1"}', i=ids["angebot"])
    assert _fehler("DELETE FROM feld_definition WHERE id = :i", i=fid).startswith("feld_in_verwendung: Feld rahmenvertrag")
    sql(UPDATE_ZUSATZ["angebot"], z="{}", i=ids["angebot"])
    sql("DELETE FROM feld_definition WHERE id = :i", i=fid)


@pytest.mark.anforderung("R-03")
def test_r03_db_auswahlwert_code_liste_fest_systemwert_aktiv():
    sys_id = sql("SELECT id FROM auswahlwert WHERE system AND aktiv ORDER BY id LIMIT 1")
    frei_id = sql("SELECT id FROM auswahlwert WHERE NOT system AND aktiv AND liste = 'verlustgrund' ORDER BY id LIMIT 1")
    assert sys_id and frei_id
    assert _fehler("UPDATE auswahlwert SET code = 'neu_code' WHERE id = :i", i=frei_id).startswith("auswahlwert_unveraenderlich")
    assert _fehler("UPDATE auswahlwert SET liste = 'firmentyp' WHERE id = :i", i=frei_id).startswith("auswahlwert_unveraenderlich")
    assert _fehler("UPDATE auswahlwert SET aktiv = false WHERE id = :i", i=sys_id).startswith("systemwert_gesperrt")
    sql("UPDATE auswahlwert SET bezeichnung = bezeichnung || ' (neu)' WHERE id = :i", i=sys_id)
    sql("UPDATE auswahlwert SET aktiv = false WHERE id = :i", i=frei_id)


# ---------------------------------------------------------------- Schutz des letzten Admins [R-01] (14.2)


def _admins() -> list[str]:
    with neue_sitzung() as s:
        return list(s.execute(text(
            "SELECT b.kuerzel FROM benutzer b WHERE b.aktiv AND b.passwort_hash IS NOT NULL AND EXISTS "
            "(SELECT 1 FROM v_benutzer_recht v WHERE v.benutzer_id = b.id AND v.recht_code = 'benutzer.verwalten') ORDER BY 1")).scalars())


@pytest.mark.anforderung("R-01")
def test_r01_db_letzter_admin_verzoegert_und_wartungsschalter(client, testnutzer):
    assert _admins() == ["ADM", "TGF"]
    # ein Admin darf gehen
    sql("UPDATE benutzer SET aktiv = false WHERE kuerzel = 'TGF'")
    # der letzte nicht, auf keinem Weg; die Prüfung kommt erst beim COMMIT (verzögert)
    for befehl in (
        "UPDATE benutzer SET aktiv = false WHERE kuerzel = 'ADM'",
        "UPDATE benutzer SET passwort_hash = NULL WHERE kuerzel = 'ADM'",
        "UPDATE benutzer SET rollenvorlage_id = (SELECT id FROM rollenvorlage WHERE code = 'verkauf') WHERE kuerzel = 'ADM'",
        "INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) SELECT id, 'benutzer.verwalten', false FROM benutzer WHERE kuerzel = 'ADM'",
        "DELETE FROM rollenvorlage_recht WHERE recht_code = 'benutzer.verwalten'",
        "DELETE FROM benutzer WHERE kuerzel = 'ADM'",
    ):
        with neue_sitzung(kanal="job") as s:
            s.execute(text(befehl))  # noch kein Fehler
            with pytest.raises(IntegrityError, match="letzter_admin"):
                s.commit()
    # Zwischenstand egal, Endstand zählt: Vorlage weg und Zusatzrecht in derselben Transaktion
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE benutzer SET rollenvorlage_id = (SELECT id FROM rollenvorlage WHERE code = 'verkauf') WHERE kuerzel = 'ADM'"))
        s.execute(text("INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) SELECT id, 'benutzer.verwalten', true FROM benutzer WHERE kuerzel = 'ADM'"))
        s.commit()
    assert _admins() == ["ADM"]
    # Änderungen ohne Admin-Bezug lösen nichts aus
    sql("UPDATE benutzer SET nebenstelle = '12' WHERE kuerzel = 'ADM'")
    sql("INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) SELECT id, 'preise.ek_sehen', false FROM benutzer WHERE kuerzel = 'ADM'")
    # Wartungsschalter (nur per psql): app.admin_schutz = 'aus'
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SELECT set_config('app.admin_schutz', 'aus', true)"))
        s.execute(text("UPDATE benutzer SET aktiv = false WHERE kuerzel = 'ADM'"))
        s.commit()
    assert _admins() == []
    # ohne jeden Admin (z. B. leere Testdatenbank) scheitern Änderungen ohne Admin-Bezug nicht
    sql("UPDATE benutzer SET nebenstelle = '13' WHERE kuerzel = 'TVK'")


@pytest.mark.anforderung("R-01")
def test_r01_db_zwei_gleichzeitige_entzuege_genau_einer_scheitert(client, testnutzer):
    """Zwei Admins entziehen sich gleichzeitig das Recht (zwei Verbindungen, Barriere vor dem COMMIT)."""
    assert _admins() == ["ADM", "TGF"]
    eng = create_engine(TEST_DB)
    barriere = threading.Barrier(2, timeout=30)
    ergebnis: dict[str, str] = {}

    def entziehen(kuerzel: str) -> None:
        with eng.connect() as v:
            v.execute(text("INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt) "
                           "SELECT id, 'benutzer.verwalten', false FROM benutzer WHERE kuerzel = :k"), {"k": kuerzel})
            barriere.wait()
            try:
                v.commit()
                ergebnis[kuerzel] = "ok"
            except IntegrityError as e:
                ergebnis[kuerzel] = str(e.orig)

    try:
        faeden = [threading.Thread(target=entziehen, args=(k,)) for k in ("ADM", "TGF")]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(60)
    finally:
        eng.dispose()
    assert sorted(ergebnis) == ["ADM", "TGF"]
    gescheitert = [k for k, v in ergebnis.items() if v != "ok"]
    assert len(gescheitert) == 1, ergebnis
    assert ergebnis[gescheitert[0]].startswith("letzter_admin")
    assert len(_admins()) == 1
