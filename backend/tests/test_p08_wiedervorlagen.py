"""Wiedervorlagen: tägliche Liste je Verkäufer und Warnung bei Überfälligkeit [P-08] [R-02].

Vertrag: backend/API-VERTRAG.md „Block P, Scheibe B“, Worker-Job nach docs/architektur.md §7 und §11.2.
Nur erfundene Testdaten.
"""

from datetime import date

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from app.worker.jobs import wiedervorlagen_benachrichtigen
from tests.hilfen import API, als, benutzer_id, firma_anlegen, projekt_anlegen_api, recht_entziehen, tag

pytestmark = pytest.mark.anforderung("P-08")


def _benachrichtigungen(art: str | None = None) -> list[dict]:
    with neue_sitzung() as s:
        sql = "SELECT b.benutzer_id, u.kuerzel, b.art, b.titel, b.bezug_tabelle, b.bezug_id, b.schluessel FROM benachrichtigung b JOIN benutzer u ON u.id = b.benutzer_id"
        if art:
            sql += " WHERE b.art = :a"
        return [dict(z._mapping) for z in s.execute(text(sql + " ORDER BY b.id"), {"a": art})]


def test_p08_liste_standard_eigene_faellig_bis_heute_ueberfaellige_zuerst(client, testnutzer):
    a = projekt_anlegen_api(client, "WV heute", wiedervorlage_am=tag(0))
    b = projekt_anlegen_api(client, "WV ueberfaellig", wiedervorlage_am=tag(-5), wiedervorlage_notiz="nachfassen")
    projekt_anlegen_api(client, "WV spaeter", wiedervorlage_am=tag(3))
    projekt_anlegen_api(client, "WV anderer Verkaeufer", kuerzel="TID", verantwortlich_kuerzel="TID", wiedervorlage_am=tag(-1))
    als(client, "TVK")
    r = client.get(f"{API}/wiedervorlagen")
    assert r.status_code == 200, r.text
    daten = r.json()
    assert daten["gesamt"] == 2
    e = daten["eintraege"]
    assert [x["projekt_id"] for x in e] == [b["id"], a["id"]]
    assert e[0]["ueberfaellig"] is True and e[0]["ueberfaellig_tage"] == 5 and e[0]["wiedervorlage_notiz"] == "nachfassen"
    assert e[1]["ueberfaellig"] is False and e[1]["ueberfaellig_tage"] == 0
    assert e[0]["verantwortlich"]["kuerzel"] == "TVK" and e[0]["phase"]["code"] == "anfrage"
    # faellig_bis in die Zukunft: auch spätere
    r = client.get(f"{API}/wiedervorlagen", params={"faellig_bis": tag(3)})
    assert r.json()["gesamt"] == 3 and r.json()["eintraege"][-1]["ueberfaellig_tage"] == -3


def test_p08_geschlossene_projekte_erscheinen_nicht_und_andere_benutzer(client, testnutzer):
    p = projekt_anlegen_api(client, "WV wird verloren", wiedervorlage_am=tag(-2))
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "verloren", "verlustgrund": "preis"})
    assert r.status_code == 200, r.text
    projekt_anlegen_api(client, "WV TID", kuerzel="TID", verantwortlich_kuerzel="TID", wiedervorlage_am=tag(-1))
    als(client, "TVK")
    assert client.get(f"{API}/wiedervorlagen").json()["gesamt"] == 0
    # fremde Liste (mit firma.lesen_alle sichtbar), alle=true
    r = client.get(f"{API}/wiedervorlagen", params={"benutzer": benutzer_id("TID")})
    assert r.json()["gesamt"] == 1 and r.json()["eintraege"][0]["verantwortlich"]["kuerzel"] == "TID"
    assert client.get(f"{API}/wiedervorlagen", params={"alle": True}).json()["gesamt"] == 1


@pytest.mark.anforderung("R-02")
def test_p08_r02_ohne_lesen_alle_nur_sichtbare_projekte(client, testnutzer):
    projekt_anlegen_api(client, "WV fremd", kuerzel="TID", verantwortlich_kuerzel="TID", wiedervorlage_am=tag(-1))
    eigen = projekt_anlegen_api(client, "WV eigen", wiedervorlage_am=tag(-1))
    recht_entziehen(client, "TVK", "firma.lesen_alle")
    als(client, "TVK")
    r = client.get(f"{API}/wiedervorlagen", params={"alle": True})
    assert [x["projekt_id"] for x in r.json()["eintraege"]] == [eigen["id"]]
    assert client.get(f"{API}/wiedervorlagen", params={"benutzer": benutzer_id("TID")}).json()["gesamt"] == 0


def test_p08_auftraggeber_in_der_liste(client, testnutzer):
    f = firma_anlegen(client, "WV Auftraggeber GmbH")
    p = projekt_anlegen_api(client, "WV mit Firma", wiedervorlage_am=tag(0), firma_id=f["id"])
    als(client, "TVK")
    e = client.get(f"{API}/wiedervorlagen").json()["eintraege"]
    assert e[0]["projekt_id"] == p["id"] and e[0]["auftraggeber"] == {"id": f["id"], "name": "WV Auftraggeber GmbH"}


# ---------------------------------------------------------------- Worker-Job


def test_p08_job_benachrichtigt_je_verkaeufer_und_warnt_gf_genau_einmal(client, testnutzer):
    # fester Stichtag: 14.11.2026; Warnung ab dem 1. überfälligen Tag (Startwert 0, 11.2, Befund B-1 Abnahme Block P)
    p3 = projekt_anlegen_api(client, "WV heute", wiedervorlage_am="2026-11-14")       # fällig, nicht überfällig -> keine Warnung
    p4 = projekt_anlegen_api(client, "WV ein Tag", wiedervorlage_am="2026-11-13")     # 1 Tag überfällig -> Warnung
    projekt_anlegen_api(client, "WV spaeter", wiedervorlage_am="2026-11-20")
    projekt_anlegen_api(client, "WV TID", kuerzel="TID", verantwortlich_kuerzel="TID", wiedervorlage_am="2026-11-14")
    stichtag = date(2026, 11, 14)
    erg1 = wiedervorlagen_benachrichtigen(stichtag)
    erg2 = wiedervorlagen_benachrichtigen(stichtag)  # zweimal -> keine Dubletten
    assert erg2 == {"faellig": 0, "warnungen": 0}
    faellig = _benachrichtigungen("wiedervorlage_faellig")
    assert sorted(x["kuerzel"] for x in faellig) == ["TID", "TVK"]
    tvk = next(x for x in faellig if x["kuerzel"] == "TVK")
    assert tvk["schluessel"] == f"wv_faellig:{benutzer_id('TVK')}:2026-11-14" and "2 Wiedervorlagen" in tvk["titel"]
    warnungen = _benachrichtigungen("wiedervorlage_ueberfaellig")
    # bericht.empfangen hat nur die Geschäftsführung (TGF); Admin hat eine eigene Vorlage -> prüfen über die Sicht
    with neue_sitzung() as s:
        empfaenger = set(s.execute(text("SELECT b.id FROM v_benutzer_recht r JOIN benutzer b ON b.id = r.benutzer_id WHERE r.recht_code = 'bericht.empfangen' AND b.aktiv")).scalars())
    assert benutzer_id("TGF") in empfaenger
    assert {x["benutzer_id"] for x in warnungen} == empfaenger
    assert {x["bezug_id"] for x in warnungen} == {p4["id"]} and all(x["bezug_tabelle"] == "projekt" for x in warnungen)
    assert f"wv_warnung:{p4['id']}:2026-11-13:{benutzer_id('TGF')}" in {x["schluessel"] for x in warnungen}
    assert p3["id"] not in {x["bezug_id"] for x in warnungen}
    assert erg1["warnungen"] == len(warnungen) and erg1["faellig"] == 2
    # am nächsten Tag: p3 jetzt 1 Tag überfällig -> neue Warnung, p4 nicht noch einmal
    wiedervorlagen_benachrichtigen(date(2026, 11, 15))
    warnungen = _benachrichtigungen("wiedervorlage_ueberfaellig")
    je_projekt = {}
    for x in warnungen:
        je_projekt.setdefault(x["bezug_id"], []).append(x["benutzer_id"])
    assert sorted(je_projekt[p4["id"]]) == sorted(empfaenger) and sorted(je_projekt[p3["id"]]) == sorted(empfaenger)


def test_p08_verschobene_wiedervorlage_ergibt_neue_warnung(client, testnutzer):
    p = projekt_anlegen_api(client, "WV verschoben", wiedervorlage_am="2026-11-01")
    wiedervorlagen_benachrichtigen(date(2026, 11, 10))
    vorher = len(_benachrichtigungen("wiedervorlage_ueberfaellig"))
    assert vorher >= 1
    als(client, "TVK")
    assert client.patch(f"{API}/projekte/{p['id']}", json={"wiedervorlage_am": "2026-11-14"}).status_code == 200
    wiedervorlagen_benachrichtigen(date(2026, 11, 14))  # fällig, nicht überfällig -> noch keine
    assert len(_benachrichtigungen("wiedervorlage_ueberfaellig")) == vorher
    wiedervorlagen_benachrichtigen(date(2026, 11, 15))  # 1 Tag überfällig -> neue Warnung
    assert len(_benachrichtigungen("wiedervorlage_ueberfaellig")) == 2 * vorher


def test_p08_warnfrist_aus_einstellung_null_keine_warnung(client, testnutzer):
    projekt_anlegen_api(client, "WV Einstellung", wiedervorlage_am="2026-11-10")
    with neue_sitzung(kanal="job") as s:
        s.execute(text("UPDATE einstellung SET wert = '3'::jsonb WHERE schluessel = 'wiedervorlage_warnung_tage'"))
        s.commit()
    wiedervorlagen_benachrichtigen(date(2026, 11, 13))  # 3 Tage, nicht > 3 -> keine Warnung
    assert _benachrichtigungen("wiedervorlage_ueberfaellig") == []
    with neue_sitzung(kanal="job") as s:
        s.execute(text("TRUNCATE benachrichtigung"))
        s.execute(text("UPDATE einstellung SET wert = '0'::jsonb WHERE schluessel = 'wiedervorlage_warnung_tage'"))
        s.commit()
    wiedervorlagen_benachrichtigen(date(2026, 11, 11))  # 1 Tag > 0 -> Warnung
    assert len(_benachrichtigungen("wiedervorlage_ueberfaellig")) >= 1
    with neue_sitzung(kanal="job") as s:
        s.execute(text("TRUNCATE benachrichtigung"))
        s.execute(text("UPDATE einstellung SET wert = NULL WHERE schluessel = 'wiedervorlage_warnung_tage'"))
        s.commit()
    wiedervorlagen_benachrichtigen(date(2026, 11, 30))
    assert _benachrichtigungen("wiedervorlage_ueberfaellig") == []
    assert len(_benachrichtigungen("wiedervorlage_faellig")) == 1


def test_p08_benachrichtigung_ueber_api_lesbar(client, testnutzer):
    projekt_anlegen_api(client, "WV API", wiedervorlage_am=tag(0))
    wiedervorlagen_benachrichtigen()
    als(client, "TVK")
    r = client.get(f"{API}/benachrichtigungen")
    assert any(b["art"] == "wiedervorlage_faellig" for b in r.json()["eintraege"])
