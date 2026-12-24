"""Lead-Quellen und Verlustgründe [W-04] [K-12] [P-07] [R-02] (§15.7, Vertrag W6, W7). Nur erfundene Testdaten."""

import json

import pytest

from tests.hilfen_w import (
    als, benutzer_id, bestellung, firma, get, lead, mitbewerber, nur_sichtbare, projekt_w, provision, rechnung, sql,
)

pytestmark = pytest.mark.anforderung("W-04")
GJ = 2026


def _zeile(d: dict, code: str | None) -> dict:
    return next(z for z in d["zeilen"] if (z.get("quelle") or {}).get("code") == code)


def _quellen(client, erwartet: int = 200, **p):
    return get(client, "/auswertungen/lead-quellen", erwartet, **({"gj": GJ} | p))


def _daten() -> dict:
    k = firma("Quelle Kunde Eigen", betreuer="TVK")
    f = firma("Quelle Kunde Fremd")
    l = firma("Quelle Lieferant")
    sql("UPDATE firma SET erstellt_am = '2025-01-01'")
    sql("UPDATE firma SET erstellt_am = '2026-08-01', lead_quelle_id = (SELECT id FROM auswahlwert WHERE liste = 'lead_quelle' AND code = 'messe') "
        "WHERE id = :i", i=k)
    for datum, status in (("2026-07-01 00:00", "neu"), ("2027-06-30 23:30", "in_bearbeitung"), ("2026-09-01", "umgewandelt"),
                          ("2026-09-02", "verworfen")):
        lead("messe", datum, status, firma_id=k)
    lead("messe", "2026-06-30 23:59", firma_id=k)      # davor
    lead("messe", "2027-07-01 00:00", firma_id=k)      # danach
    lead("website", "2026-10-01", "umgewandelt", firma_id=f)
    p = {
        "auftrag": projekt_w("Q Auftrag", phase="auftrag", quelle="messe", erstellt="2026-08-01", kunde_id=k),
        "fertig": projekt_w("Q Fertig", phase="abgeschlossen", quelle="messe", erstellt="2026-08-02", kunde_id=k),
        "verloren": projekt_w("Q Verloren", phase="verloren", grund="preis", quelle="messe", erstellt="2026-08-03", kunde_id=k),
        "offen": projekt_w("Q Offen", phase="angebot", quelle="messe", erstellt="2026-08-04", kunde_id=k),
        "alt": projekt_w("Q Alt", phase="lieferung", quelle="website", erstellt="2025-08-04", kunde_id=k),
        "ohne": projekt_w("Q Ohne", phase="anfrage", erstellt="2026-08-05", kunde_id=k),
        "fremd": projekt_w("Q Fremd", "TEA", phase="auftrag", quelle="messe", erstellt="2026-08-06", kunde_id=f),
    }
    return {"k": k, "f": f, "l": l, **p}


def test_w04_leads_firmen_und_projekte_je_quelle(client, testnutzer):
    _daten()
    als(client, "TGF")
    d = _quellen(client)
    assert d["zeitraum"] == {"von": "2026-07-01", "bis": "2027-06-30"} and d["ist_basis"] == "auftragseingang"
    m = _zeile(d, "messe")
    assert (m["leads"], m["leads_umgewandelt"], m["leads_verworfen"], m["leads_offen"]) == (4, 1, 1, 2)
    assert m["firmen_neu"] == 1 and m["quelle"] == {"code": "messe", "bezeichnung": "Messe", "aktiv": True}
    assert (m["projekte_neu"], m["projekte_gewonnen"], m["projekte_verloren"], m["projekte_offen"]) == (5, 3, 1, 1)
    assert m["gewinnquote_pct"] == 75.0
    w = _zeile(d, "website")
    assert w["leads"] == 1 and w["projekte_neu"] == 0 and w["gewinnquote_pct"] is None   # Projekt vor dem Zeitraum angelegt
    assert d["zeilen"][-1]["art"] == "ohne_quelle" and d["zeilen"][-1]["projekte_neu"] == 1 and "quelle" not in d["zeilen"][-1]
    assert [z["quelle"]["code"] for z in d["zeilen"][:-1]] == ["messe", "website", "planer", "telefonakquise", "partner", "kundentipp"]
    for k in ("leads", "firmen_neu", "projekte_neu", "projekte_gewonnen", "projekte_verloren", "projekte_offen", "ist"):
        assert sum(z[k] for z in d["zeilen"]) == d["summe"][k], k
    assert d["summe"]["gewinnquote_pct"] == 75.0
    # inaktive Quelle nur, wenn im Zeitraum benutzt (Systemwerte lassen sich nicht abschalten, R-03)
    for code in ("beilage", "plakat"):
        sql("INSERT INTO auswahlwert (liste, code, bezeichnung) VALUES ('lead_quelle', :c, :c)", c=code)
    lead("beilage", "2026-11-01")
    sql("UPDATE auswahlwert SET aktiv = false WHERE liste = 'lead_quelle' AND code IN ('beilage', 'plakat')")
    d = _quellen(client)
    codes = [z["quelle"]["code"] for z in d["zeilen"][:-1]]
    assert "beilage" in codes and "plakat" not in codes and _zeile(d, "beilage")["quelle"]["aktiv"] is False


def test_w04_umsatz_je_quelle_anteile_der_lieferung_und_rechnungen(client, testnutzer):
    g = _daten()
    b = bestellung(g["k"], g["l"], "2026-09-01", 1000, 600, "TVK", projekt_id=g["auftrag"])
    # Teillieferung für ein anderes Projekt (Quelle website): 300 zählen dort [B-02]
    sql("INSERT INTO lieferung (bestellung_id, projekt_id, lieferdatum, vk_netto, garantie_monate) VALUES (:b, :p, '2026-09-20', 300, 24)",
        b=b, p=g["alt"])
    bestellung(g["k"], g["l"], "2026-09-02", 5000, None, "TVK")                                     # ohne Projekt: zählt nirgends
    bestellung(g["k"], g["l"], "2026-09-03", 7000, None, "TVK", projekt_id=g["auftrag"], storniert=True)
    bestellung(g["k"], g["l"], "2025-09-03", 8000, None, "TVK", projekt_id=g["auftrag"])            # anderes Geschäftsjahr
    provision(g["fertig"], [("TVK", 60), ("TEA", 40)])
    rechnung("ausgang", g["k"], "2026-10-01", 100.01, projekt_id=g["fertig"])                        # Aufteilung verdoppelt nichts
    rechnung("ausgang", g["k"], "2026-10-02", -10, projekt_id=g["fertig"])                           # Gutschrift
    rechnung("eingang", g["l"], "2026-10-02", 50, projekt_id=g["fertig"])
    rechnung("ausgang", g["k"], "2026-10-03", 900)                                                   # ohne Projekt
    als(client, "TGF")
    d = _quellen(client)
    assert _zeile(d, "messe")["auftragseingang"] == 700.0 and _zeile(d, "website")["auftragseingang"] == 300.0
    assert _zeile(d, "messe")["umsatz_rechnung"] == 90.01 and _zeile(d, "messe")["ist"] == 700.0
    assert d["summe"]["auftragseingang"] == 1000.0 and d["summe"]["umsatz_rechnung"] == 90.01
    sql("UPDATE einstellung SET wert = '\"rechnung\"' WHERE schluessel = 'auswertung_ist_basis'")
    assert _zeile(_quellen(client), "messe")["ist"] == 90.01


@pytest.mark.anforderung("P-07")
def test_w04_verlust_je_grund_und_mitbewerber(client, testnutzer):
    mitbewerber("lichtblitz", "Lichtblitz Beispiel GmbH")
    projekt_w("V1", phase="verloren", grund="preis", mitbewerber="lichtblitz", budget=1000, vergabepreis=900, seit="2026-07-01")
    projekt_w("V2", phase="verloren", grund="preis", budget=500, seit="2027-06-30")
    projekt_w("V3", "TEA", phase="verloren", grund="termin", mitbewerber="lichtblitz", budget=300, vergabepreis=250.5, seit="2026-10-01")
    projekt_w("V4", phase="verloren", grund="preis", budget=7777, seit="2026-06-30")   # davor
    projekt_w("V5", phase="anfrage", budget=8888)
    als(client, "TGF")
    d = get(client, "/auswertungen/verlustgruende", gj=GJ)
    assert d["summe"] == {"anzahl": 3, "budget": 1800.0, "vergabepreis_summe": 1150.5, "anzahl_mit_vergabepreis": 2}
    assert [(z["art"], z["grund"]["code"], z["anzahl"], z["anteil_pct"]) for z in d["je_grund"]] == [
        ("eintrag", "preis", 2, 66.67), ("eintrag", "termin", 1, 33.33)]
    assert d["je_grund"][0]["vergabepreis_summe"] == 900.0 and d["je_grund"][0]["anzahl_mit_vergabepreis"] == 1
    assert [(z["art"], z.get("mitbewerber", {}).get("bezeichnung"), z["anzahl"]) for z in d["je_mitbewerber"]] == [
        ("eintrag", "Lichtblitz Beispiel GmbH", 2), ("unbekannt", None, 1)]
    assert "gruende" not in json.dumps(d)
    d = get(client, "/auswertungen/verlustgruende", von="2026-10-01", bis="2026-10-31")
    assert d["summe"]["anzahl"] == 1
    assert get(client, "/auswertungen/verlustgruende", gj=GJ, benutzer_id=benutzer_id("TEA"))["summe"]["anzahl"] == 1
    assert get(client, "/auswertungen/verlustgruende", 422, gj=GJ, von="2026-10-01")["code"] == "validierung"


@pytest.mark.anforderung("R-02")
def test_w04_nur_mit_auswertung_alle(client, testnutzer):
    for k in ("TVK", "TEA"):
        als(client, k)
        for pfad in ("/auswertungen/lead-quellen", "/auswertungen/verlustgruende"):
            f = get(client, pfad, 403)
            assert f["code"] == "keine_berechtigung" and f["details"]["recht"] == "auswertung.alle"


@pytest.mark.anforderung("R-02")
def test_w04_nur_sichtbare_datensaetze(client, testnutzer):
    g = _daten()
    mitbewerber("fremdlicht", "Fremdlicht Beispiel")
    projekt_w("V fremd", "TEA", phase="verloren", grund="termin", mitbewerber="fremdlicht", budget=4321, seit="2026-10-01", kunde_id=g["f"])
    bestellung(g["f"], g["l"], "2026-09-01", 6543, None, "TEA", projekt_id=g["fremd"])
    # eigene Bestellung am sichtbaren Projekt, aber mit nicht sichtbarem Kunden: zählt nicht (Basisfilter 15.2)
    bestellung(g["f"], g["l"], "2026-09-02", 1234, None, "TVK", projekt_id=g["auftrag"])
    nur_sichtbare(client)
    d = _quellen(client)
    m, w = _zeile(d, "messe"), _zeile(d, "website")
    assert d["nur_sichtbare_firmen"] is True and m["projekte_neu"] == 4 and w["leads"] == 0
    assert d["summe"]["auftragseingang"] == 0.0
    # Firmen ohne Quelle zählen nur sichtbar
    assert d["summe"]["firmen_neu"] == 1
    v = get(client, "/auswertungen/verlustgruende", gj=GJ)
    assert v["summe"]["budget"] == 0.0 and "Fremdlicht" not in json.dumps(v) and "termin" not in json.dumps(v)


@pytest.mark.anforderung("P-07")
def test_w04_altdaten_ohne_grund_als_sonderzeile(client, testnutzer):
    """P-07 verlangt den Grund; nur importierte Altdaten können ohne sein (hier ohne Trigger angelegt)."""
    from sqlalchemy import text

    from app.db import neue_sitzung

    projekt_w("V mit", phase="verloren", grund="preis", seit="2026-10-01")
    p = projekt_w("V alt", phase="verloren", grund="preis", seit="2026-10-01")
    with neue_sitzung(kanal="job") as s:
        s.execute(text("SET LOCAL session_replication_role = replica"))
        s.execute(text("UPDATE projekt SET verlustgrund_id = NULL WHERE id = :p"), {"p": p})
        s.commit()
    als(client, "TGF")
    d = get(client, "/auswertungen/verlustgruende", gj=GJ)
    assert [(z["art"], z["anzahl"], z["anteil_pct"]) for z in d["je_grund"]] == [("eintrag", 1, 50.0), ("ohne_grund", 1, 50.0)]
    assert "grund" not in d["je_grund"][1]
