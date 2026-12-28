"""[T-03] [K-09] Vorführung: überfällige Kontakte beim Start auf heute, nie ohne DEMO_DATEN=1."""

from datetime import date, timedelta

from sqlalchemy import text

from app import demo_auffrischen
from app.db import neue_sitzung


def _firma(s, name, tage, aktiv=True):
    s.execute(text("INSERT INTO firma (name, status_id, naechster_kontakt, aktiv) VALUES (:n, (SELECT id FROM auswahlwert "
                   "WHERE liste = 'kundenstatus' AND code = 'chance'), :d, :a)"),
              {"n": name, "d": date.today() + timedelta(days=tage), "a": aktiv})


def _tage():
    with neue_sitzung(kanal="job") as s:
        return dict(s.execute(text("SELECT name, naechster_kontakt - current_date FROM firma WHERE name LIKE 'Demo %'")).all())


def _anlegen():
    with neue_sitzung(kanal="job") as s:
        _firma(s, "Demo Alt", -4)
        _firma(s, "Demo Heute", 0)
        _firma(s, "Demo Morgen", 1)
        _firma(s, "Demo Inaktiv", -4, aktiv=False)
        s.commit()


def test_k09_vorfuehrung_setzt_nur_ueberfaellige_aktive_kontakte_auf_heute(client, monkeypatch):
    _anlegen()
    monkeypatch.setenv("DEMO_DATEN", "1")
    assert demo_auffrischen.main() == 0
    assert _tage() == {"Demo Alt": 0, "Demo Heute": 0, "Demo Morgen": 1, "Demo Inaktiv": -4}


def test_k09_ohne_demo_daten_bleibt_alles_unveraendert(client, monkeypatch):
    _anlegen()
    monkeypatch.delenv("DEMO_DATEN", raising=False)
    assert demo_auffrischen.main() == 1
    assert _tage()["Demo Alt"] == -4
