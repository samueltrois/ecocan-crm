"""Website-Anfragen idempotent über lead.extern_ref (Migration 0002, docs/architektur.md 10.4) [K-20].

Nur synthetische Daten.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.db import kontext_setzen, neue_sitzung
from app.routers.website import felder_abbilden, lead_idempotent_anlegen
from tests.test_k20_website_leads import ANFRAGE, anzahl_leads, senden, website  # noqa: F401

pytestmark = pytest.mark.anforderung("K-20")


def _benachrichtigungen() -> list[tuple[int, int]]:
    with neue_sitzung() as s:
        return [tuple(z) for z in s.execute(text("SELECT benutzer_id, bezug_id FROM benachrichtigung WHERE art = 'website_anfrage'"))]


def _empfaenger() -> set[int]:
    with neue_sitzung() as s:
        return set(
            s.execute(
                text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id "
                     "WHERE r.recht_code = 'firma.anlegen' AND b.aktiv")
            ).scalars()
        )


def _extern_ref(lead_id: int) -> str:
    with neue_sitzung() as s:
        return s.execute(text("SELECT extern_ref FROM lead WHERE id = :i"), {"i": lead_id}).scalar_one()


def _warten_bis_blockiert(timeout: float = 10.0) -> None:
    """Wartet, bis eine andere Verbindung dieser Datenbank auf eine Sperre wartet."""
    ende = time.monotonic() + timeout
    while time.monotonic() < ende:
        with neue_sitzung() as s:
            if s.execute(
                text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                     "AND wait_event_type = 'Lock' AND pid <> pg_backend_pid()")
            ).scalar():
                return
        time.sleep(0.05)
    raise AssertionError("Die zweite Anfrage wartet nicht auf die erste")


def test_k20_extern_ref_aus_anfrage_id_ungekuerzt_und_hash_ohne_id(client, testnutzer, website):
    lang = "web-" + "x" * 6000  # länger als MAX_FELD: extern_ref nutzt die ungekürzte ID
    r = senden(client, {**ANFRAGE, "anfrage_id": lang})
    assert r.status_code == 201
    assert _extern_ref(r.json()["lead_id"]) == "id:" + lang
    ohne_id = {k: v for k, v in ANFRAGE.items() if k != "anfrage_id"}
    r = senden(client, ohne_id)
    assert r.status_code == 201
    with neue_sitzung() as s:
        erwartet = s.execute(
            text("SELECT 'sha256:' || encode(sha256(convert_to(CAST(:d AS jsonb)::text, 'UTF8')), 'hex')"),
            {"d": json.dumps(ohne_id)},
        ).scalar_one()
    assert _extern_ref(r.json()["lead_id"]) == erwartet
    # gleiche Daten in anderer Reihenfolge der Schlüssel = dieselbe Anfrage
    umgedreht = dict(reversed(list(ohne_id.items())))
    r2 = senden(client, umgedreht)
    assert r2.status_code == 200 and r2.json()["lead_id"] == r.json()["lead_id"]
    assert anzahl_leads() == 2


def test_k20_submission_id_gross_klein_und_gleiche_id_anderer_inhalt(client, testnutzer, website):
    erste = {"Submission_ID": "sub-77", "firma": "Formular Test GmbH", "nachricht": "Erste Fassung"}
    r = senden(client, erste)
    assert r.status_code == 201 and _extern_ref(r.json()["lead_id"]) == "id:sub-77"
    # gleiche ID, anderer Inhalt (z. B. erneut gesendet) -> derselbe Lead, nichts überschrieben
    r2 = senden(client, {"submission_id": "sub-77", "firma": "Formular Test GmbH", "nachricht": "Zweite Fassung"})
    assert r2.status_code == 200 and r2.json() == {"lead_id": r.json()["lead_id"], "neu": False, "status": "angenommen"}
    # Zahl als ID
    r3 = senden(client, {"id": 4711, "firma": "Zahl ID GmbH"})
    assert r3.status_code == 201 and _extern_ref(r3.json()["lead_id"]) == "id:4711"
    assert anzahl_leads() == 2
    with neue_sitzung() as s:
        assert s.execute(text("SELECT nachricht FROM lead WHERE id = :i"), {"i": r.json()["lead_id"]}).scalar_one() == "Erste Fassung"


def test_k20_zweite_anfrage_wartet_auf_erste_und_findet_deren_lead(client, testnutzer, website):
    """Deterministisch nebenläufig: A legt an (offen), B kommt dazu und wartet; nach A-Commit: ein Lead."""
    a = neue_sitzung(kanal="integration")
    try:
        kontext_setzen(a, None, "integration")
        lead_a, neu_a = lead_idempotent_anlegen(a, ANFRAGE, felder_abbilden(ANFRAGE))
        assert neu_a
        with ThreadPoolExecutor(1) as pool:
            zukunft = pool.submit(senden, client, ANFRAGE)
            _warten_bis_blockiert()
            a.commit()
            r = zukunft.result(timeout=30)
    finally:
        a.close()
    assert r.status_code == 200 and r.json() == {"lead_id": lead_a, "neu": False, "status": "angenommen"}
    assert anzahl_leads() == 1
    assert _benachrichtigungen() == []  # B hat den Lead nicht angelegt -> keine Benachrichtigung von B


def test_k20_erste_anfrage_bricht_ab_zweite_legt_an_mit_benachrichtigung(client, testnutzer, website):
    a = neue_sitzung(kanal="integration")
    try:
        kontext_setzen(a, None, "integration")
        lead_idempotent_anlegen(a, ANFRAGE, felder_abbilden(ANFRAGE))
        with ThreadPoolExecutor(1) as pool:
            zukunft = pool.submit(senden, client, ANFRAGE)
            _warten_bis_blockiert()
            a.rollback()
            r = zukunft.result(timeout=30)
    finally:
        a.close()
    assert r.status_code == 201 and r.json()["neu"] is True
    assert anzahl_leads() == 1
    b = _benachrichtigungen()
    assert sorted(x[0] for x in b) == sorted(_empfaenger()) and {x[1] for x in b} == {r.json()["lead_id"]}


def test_k20_gleichzeitige_identische_anfragen_ein_lead_eine_benachrichtigung_je_empfaenger(client, testnutzer, website):
    for daten in (ANFRAGE, {k: v for k, v in ANFRAGE.items() if k != "anfrage_id"}):
        start = threading.Barrier(6)

        def schicken(d=daten, s=start):
            s.wait()
            return senden(client, d)

        with ThreadPoolExecutor(6) as pool:
            antworten = list(pool.map(lambda _: schicken(), range(6)))
        assert sorted(r.status_code for r in antworten) == [200] * 5 + [201], [r.text for r in antworten]
        assert len({r.json()["lead_id"] for r in antworten}) == 1
    assert anzahl_leads() == 2
    b = _benachrichtigungen()
    empfaenger = _empfaenger()
    assert empfaenger
    assert len(b) == 2 * len(empfaenger) and len(set(b)) == len(b)  # je Lead und Empfänger genau eine
