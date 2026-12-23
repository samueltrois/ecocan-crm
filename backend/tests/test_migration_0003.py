"""Migration 0003 (docs/architektur.md 11.10) auf Datenbankebene [Z-01] [P-07] [P-09] [P-10] [P-11] [P-15] [P-17] [P-19] [R-01] [R-03] [T-06].

Nur synthetische Daten.
"""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import neue_sitzung
from tests.hilfen import alembic_head


def gj_kurz() -> str:
    d = date.today()
    gj = d.year if d.month >= 7 else d.year - 1
    return f"{gj % 100:02d}{(gj + 1) % 100:02d}"


def _projekt_einfuegen(s, nummer=None) -> str:
    return s.execute(
        text(
            "INSERT INTO projekt (nummer, name, phase_id) VALUES (:n, 'Migrationstest', "
            "(SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = 'abgeschlossen')) RETURNING nummer"
        ),
        {"n": nummer},
    ).scalar_one()


def _benutzer(s, kuerzel="MIG") -> int:
    return s.execute(
        text(
            "INSERT INTO benutzer (kuerzel, vorname, nachname, rollenvorlage_id, ist_verkaeufer) VALUES "
            "(:k, 'Mig', 'Test', (SELECT id FROM rollenvorlage WHERE code = 'verkauf'), true) RETURNING id"
        ),
        {"k": kuerzel},
    ).scalar_one()


@pytest.mark.anforderung("T-02")
def test_t02_0003_ist_in_der_kette():
    assert alembic_head() in ("0003", "0004", "0005", "0006", "0007", "0008", "0009", "0010")  # Kopf ab Block W: 0010 (test_migration_0010)


@pytest.mark.anforderung("Z-01")
def test_z01_projektnummer_p_jjjj_nnn_fortlaufend_import_bleibt():
    with neue_sitzung(kanal="job") as s:
        a = _projekt_einfuegen(s)
        b = _projekt_einfuegen(s)
        importiert = _projekt_einfuegen(s, "PN380")
        s.commit()
    assert a == f"P-{gj_kurz()}-001" and b == f"P-{gj_kurz()}-002"
    assert importiert == "PN380"


@pytest.mark.anforderung("Z-01")
def test_z01_reserviertes_format_wird_abgelehnt():
    with neue_sitzung(kanal="job") as s:
        with pytest.raises(IntegrityError, match="vergibt nur das System"):
            _projekt_einfuegen(s, "P-2627-555")
        s.rollback()
        _projekt_einfuegen(s, "381")
        s.commit()
        with pytest.raises(IntegrityError, match="vergibt nur das System"):
            s.execute(text("UPDATE projekt SET nummer = 'P-2627-777' WHERE nummer = '381'"))
        s.rollback()


@pytest.mark.anforderung("P-09")
def test_p09_p19_startwerte_der_einstellungen_unbestaetigt():
    with neue_sitzung() as s:
        werte = dict(s.execute(text("SELECT schluessel, wert FROM einstellung")).all())
        unbestaetigt = set(
            s.execute(text("SELECT schluessel FROM einstellung WHERE wert IS NOT NULL AND geaendert_von IS NULL")).scalars()
        )
    assert werte["ampel_rot_ab_ueberfaellig"] == 3
    assert werte["wiedervorlage_warnung_tage"] == 0  # 0003: 3, ab 0004: 0 (Befund B-1 Abnahme Block P)
    assert werte["garantie_monate_standard"] == 24
    assert werte["ki_bewertung_nachts"] is True
    assert werte["co2_faktor_g_kwh_standard"] is None  # Frage 19, kein erfundener Wert
    assert {"ampel_rot_ab_ueberfaellig", "wiedervorlage_warnung_tage", "garantie_monate_standard", "ki_bewertung_nachts"} <= unbestaetigt


@pytest.mark.anforderung("P-07")
def test_p07_p17_auswahlwerte_verlustgrund_und_foerderprogramm():
    with neue_sitzung() as s:
        verlust = list(s.execute(text("SELECT code FROM auswahlwert WHERE liste = 'verlustgrund' ORDER BY sortierung")).scalars())
        foerder = list(s.execute(text("SELECT code FROM auswahlwert WHERE liste = 'foerderprogramm'")).scalars())
    assert verlust == ["preis", "technik", "termin", "kein_bedarf", "beziehung_mitbewerber", "sonstiges"]
    assert foerder == ["sonstiges"]


@pytest.mark.anforderung("R-03")
def test_r03_freigabe_typ_auswahlwert_anlage_erlaubt():
    with neue_sitzung() as s:
        definition = s.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'freigabe_typ_check'")
        ).scalar_one()
    assert "auswahlwert_anlage" in definition


@pytest.mark.anforderung("R-01")
def test_r01_neue_rechte_mit_rollenzuordnung():
    with neue_sitzung() as s:
        zuordnung = set(
            s.execute(
                text(
                    "SELECT v.code, r.recht_code FROM rollenvorlage_recht r JOIN rollenvorlage v ON v.id = r.rollenvorlage_id "
                    "WHERE r.recht_code IN ('rechnung.bearbeiten', 'provision.bearbeiten')"
                )
            ).all()
        )
    assert zuordnung == {
        ("geschaeftsfuehrung", "rechnung.bearbeiten"),
        ("geschaeftsfuehrung", "provision.bearbeiten"),
        ("innendienst", "rechnung.bearbeiten"),
    }


@pytest.mark.anforderung("P-09")
def test_p09_ampel_hat_pipeline_spalten_am_ende():
    with neue_sitzung() as s:
        spalten = list(
            s.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'v_pipeline_ampel' "
                    "ORDER BY ordinal_position"
                )
            ).scalars()
        )
    assert spalten == [
        "benutzer_id", "kuerzel", "anzahl_offen", "volumen", "volumen_gewichtet", "volumen_pipeline",
        "anzahl_ueberfaellig", "rot", "anzahl_pipeline", "volumen_pipeline_gewichtet",
    ]


@pytest.mark.anforderung("P-10")
def test_p10_nachkalkulation_ohne_provision_beim_verantwortlichen():
    with neue_sitzung(kanal="job") as s:
        bid = _benutzer(s)
        pid = s.execute(
            text(
                "INSERT INTO projekt (name, phase_id, verantwortlich_id) VALUES ('Nachkalkulation', "
                "(SELECT id FROM auswahlwert WHERE liste = 'projektphase' AND code = 'abgeschlossen'), :b) RETURNING id"
            ),
            {"b": bid},
        ).scalar_one()
        s.commit()
        zeilen = s.execute(
            text("SELECT benutzer_id, anteil_pct, zuordnung FROM v_nachkalkulation_verkaeufer WHERE projekt_id = :p"), {"p": pid}
        ).all()
    assert [(z[0], float(z[1]), z[2]) for z in zeilen] == [(bid, 100.0, "verantwortlich")]


@pytest.mark.anforderung("T-06")
def test_t06_p15_aufgabe_reiner_abgleich_ohne_protokoll():
    with neue_sitzung(kanal="job") as s:
        bid = _benutzer(s, "MIGA")
        fid = s.execute(
            text(
                "INSERT INTO firma (name, status_id, naechster_kontakt) VALUES ('Aufgabe Migration GmbH', "
                "(SELECT id FROM auswahlwert WHERE liste = 'kundenstatus' ORDER BY sortierung LIMIT 1), current_date) RETURNING id"
            )
        ).scalar_one()
        aid = s.execute(
            text("INSERT INTO aufgabe (art, titel, verantwortlich_id, firma_id) VALUES ('aufgabe', 'Rückruf', :b, :f) RETURNING id"),
            {"b": bid, "f": fid},
        ).scalar_one()
        s.commit()
        s.execute(text("UPDATE aufgabe SET outlook_sync_am = now(), outlook_aenderung = 'ck-1' WHERE id = :a"), {"a": aid})
        s.commit()
        s.execute(text("UPDATE aufgabe SET titel = 'Rückruf morgen' WHERE id = :a"), {"a": aid})
        s.commit()
        aktionen = list(
            s.execute(
                text("SELECT aktion FROM aenderungsprotokoll WHERE tabelle = 'aufgabe' AND datensatz_id = :a ORDER BY id"),
                {"a": str(aid)},
            ).scalars()
        )
    assert aktionen == ["INSERT", "UPDATE"]
