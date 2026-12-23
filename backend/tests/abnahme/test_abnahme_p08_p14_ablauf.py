"""Abnahme P-08 bis P-14: Wiedervorlagen, Pipeline-Ampel, Nachkalkulation, Provisionen, Ausschreibungen,
Projektdokumente, Aufgaben und Termine; dazu R-02 und T-06, soweit Block P sie berührt.
Abgeleitet aus dem Wortlaut von ANFORDERUNGEN.md, nur erfundene Testdaten [T-07].

Hintergrundjobs (Warnung P-08, Erinnerung P-12) werden mit festem Stichtag direkt aufgerufen
(`app.worker.jobs`, Signatur `(stichtag)` – nur als Auslöser, Erwartungen aus Anforderung und API-Vertrag)."""

import hashlib
from datetime import date, timedelta

from app.worker.jobs import fristen_erinnern, wiedervorlagen_benachrichtigen
from tests.abnahme._basis import (
    API,
    als,
    benachrichtigungen,
    benutzer,
    fehlercode,
    neue_firma,
    projekt_neu,
    protokoll,
    rechte_setzen,
    tag,
)

OFFENE = ["anfrage", "lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung"]


def einstellung(client, schluessel: str, wert):
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/{schluessel}", json={"wert": wert})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- P-08


def test_abnahme_p08_pflicht_wiedervorlage_je_offenem_projekt(client, testnutzer):
    als(client, "TVK")
    for phase in OFFENE:
        r = client.post(f"{API}/projekte", json={"name": f"Abnahme ohne WV {phase}", "phase": phase, "verantwortlich_id": benutzer("TVK")})
        assert r.status_code == 422 and fehlercode(r) == "wiedervorlage_fehlt", (phase, r.text)
    # ohne Verantwortlichen keine Liste 'je Verkäufer' möglich
    r = client.post(f"{API}/projekte", json={"name": "Abnahme ohne Verantwortlichen", "phase": "angebot", "wiedervorlage_am": tag(3)})
    assert r.status_code == 422 and fehlercode(r) == "verantwortlich_fehlt"
    # Wiedervorlage im offenen Projekt nicht entfernbar, auch nicht beim Phasenwechsel
    p = projekt_neu(client, "Abnahme WV Pflicht")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wiedervorlage_am": None})
    assert r.status_code == 422 and fehlercode(r) == "wiedervorlage_fehlt"
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "auftrag", "wiedervorlage_am": None})
    assert r.status_code == 422 and fehlercode(r) == "wiedervorlage_fehlt"
    # geschlossene Projekte brauchen keine
    r = client.post(f"{API}/projekte", json={"name": "Abnahme abgeschlossen ohne WV", "phase": "abgeschlossen"})
    assert r.status_code == 201, r.text
    # geschlossen -> wieder offen braucht wieder eine Wiedervorlage
    r = client.patch(f"{API}/projekte/{r.json()['id']}", json={"phase": "angebot", "verantwortlich_id": benutzer("TVK")})
    assert r.status_code == 422 and fehlercode(r) == "wiedervorlage_fehlt"


def test_abnahme_p08_taegliche_liste_je_verkaeufer(client, testnutzer):
    ueber = projekt_neu(client, "Abnahme WV ueberfaellig", wiedervorlage_am=tag(-3), wiedervorlage_notiz="Angebot nachfassen")
    heute_p = projekt_neu(client, "Abnahme WV heute", wiedervorlage_am=tag(0))
    projekt_neu(client, "Abnahme WV spaeter", wiedervorlage_am=tag(5))
    zu = projekt_neu(client, "Abnahme WV geschlossen", wiedervorlage_am=tag(-1))
    assert client.patch(f"{API}/projekte/{zu['id']}", json={"phase": "abgeschlossen"}).status_code == 200
    fremd = projekt_neu(client, "Abnahme WV Kollegin", kuerzel="TGF", verantwortlich="TGF", wiedervorlage_am=tag(-1))
    als(client, "TVK")
    r = client.get(f"{API}/wiedervorlagen")
    assert r.status_code == 200, r.text
    e = r.json()["eintraege"]
    assert [x["projekt_id"] for x in e] == [ueber["id"], heute_p["id"]]  # überfällige zuerst, nur heute fällig
    assert e[0]["ueberfaellig"] is True and e[0]["ueberfaellig_tage"] == 3 and e[0]["wiedervorlage_notiz"] == "Angebot nachfassen"
    assert e[1]["ueberfaellig"] is False
    assert all(x["verantwortlich"]["kuerzel"] == "TVK" for x in e)
    # Liste der Kollegin getrennt
    als(client, "TGF")
    assert [x["projekt_id"] for x in client.get(f"{API}/wiedervorlagen").json()["eintraege"]] == [fremd["id"]]
    # Vorschau auf spätere Tage
    als(client, "TVK")
    assert client.get(f"{API}/wiedervorlagen", params={"faellig_bis": tag(5)}).json()["gesamt"] == 3
    # erledigen = verschieben
    r = client.patch(f"{API}/projekte/{ueber['id']}", json={"wiedervorlage_am": tag(14)})
    assert r.status_code == 200
    assert [x["projekt_id"] for x in client.get(f"{API}/wiedervorlagen").json()["eintraege"]] == [heute_p["id"]]


def test_abnahme_p08_warnung_an_geschaeftsfuehrung_bei_ueberfaelligkeit(client, testnutzer):
    """'Warnung an die Geschäftsführung bei Überfälligkeit' – Warnfrist 0 = ab dem ersten überfälligen Tag."""
    einstellung(client, "wiedervorlage_warnung_tage", 0)
    p = projekt_neu(client, "Abnahme WV Warnung", wiedervorlage_am=tag(-1))
    projekt_neu(client, "Abnahme WV nicht ueberfaellig", wiedervorlage_am=tag(0))
    wiedervorlagen_benachrichtigen(date.today())
    wiedervorlagen_benachrichtigen(date.today())  # zweiter Lauf: keine Doppelten
    w = benachrichtigungen(client, "TGF", "wiedervorlage_ueberfaellig")
    assert len(w) == 1 and w[0]["bezug_tabelle"] == "projekt" and w[0]["bezug_id"] == p["id"]
    # Verkäufer bekommt seine tägliche Liste als Hinweis, aber keine GF-Warnung
    assert benachrichtigungen(client, "TVK", "wiedervorlage_ueberfaellig") == []
    assert len(benachrichtigungen(client, "TVK", "wiedervorlage_faellig")) == 1
    assert benachrichtigungen(client, "TID", "wiedervorlage_ueberfaellig") == []


def test_abnahme_p08_warnung_am_ersten_tag_mit_ausgeliefertem_startwert(client, testnutzer):
    """'Warnung an die Geschäftsführung bei Überfälligkeit' im Auslieferungszustand (ohne Einstellung zu ändern):
    Warnung am 1. überfälligen Tag, nicht bei heute fälligen. Die Warnfrist bleibt einstellbar (Nachprüfung B-1)."""
    als(client, "TGF")
    e = client.get(f"{API}/einstellungen/wiedervorlage_warnung_tage").json()
    assert e["wert"] == 0
    eins = projekt_neu(client, "Abnahme WV 1 Tag", wiedervorlage_am=tag(-1))
    projekt_neu(client, "Abnahme WV heute faellig", wiedervorlage_am=tag(0))
    wiedervorlagen_benachrichtigen(date.today())
    w = benachrichtigungen(client, "TGF", "wiedervorlage_ueberfaellig")
    assert [x["bezug_id"] for x in w] == [eins["id"]]
    assert benachrichtigungen(client, "TVK", "wiedervorlage_ueberfaellig") == []
    # einstellbar: Warnfrist 3 -> erst ab dem 4. Tag
    einstellung(client, "wiedervorlage_warnung_tage", 3)
    zwei = projekt_neu(client, "Abnahme WV 2 Tage", wiedervorlage_am=tag(-2))
    vier = projekt_neu(client, "Abnahme WV 4 Tage", wiedervorlage_am=tag(-4))
    wiedervorlagen_benachrichtigen(date.today())
    ids = {x["bezug_id"] for x in benachrichtigungen(client, "TGF", "wiedervorlage_ueberfaellig")}
    assert vier["id"] in ids and zwei["id"] not in ids


# ---------------------------------------------------------------- P-09


def test_abnahme_p09_pipeline_ampel_je_verkaeufer(client, testnutzer):
    """'Pipeline-Ampel je Verkäufer: Anzahl, Volumen, rot ab einstellbarer Zahl überfälliger Wiedervorlagen'."""
    projekt_neu(client, "Abnahme Ampel 1", budgetpreis=100000, wahrscheinlichkeit_pct=50, wiedervorlage_am=tag(-2))
    projekt_neu(client, "Abnahme Ampel 2", budgetpreis=50000, wahrscheinlichkeit_pct=20, wiedervorlage_am=tag(-1), phase="angebot")
    projekt_neu(client, "Abnahme Ampel 3", budgetpreis=30000, wiedervorlage_am=tag(3), phase="auftrag")
    projekt_neu(client, "Abnahme Ampel TEA", verantwortlich="TEA", budgetpreis=7000)
    als(client, "TGF")
    r = client.get(f"{API}/auswertungen/pipeline-ampel")
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["schwelle_rot"] == 3
    zeilen = {z["benutzer"]["kuerzel"]: z for z in a["verkaeufer"]}
    tvk = zeilen["TVK"]
    assert (tvk["anzahl_pipeline"], tvk["volumen_pipeline"]) == (2, 150000.0)
    assert (tvk["anzahl_offen"], tvk["volumen"]) == (3, 180000.0)
    assert tvk["anzahl_ueberfaellig"] == 2 and tvk["rot"] is False
    assert zeilen["TEA"]["anzahl_pipeline"] == 1 and zeilen["TEA"]["rot"] is False
    # Schwelle einstellbar: genau ab der Zahl rot
    einstellung(client, "ampel_rot_ab_ueberfaellig", 2)
    z = {x["benutzer"]["kuerzel"]: x for x in client.get(f"{API}/auswertungen/pipeline-ampel").json()["verkaeufer"]}
    assert z["TVK"]["rot"] is True and z["TEA"]["rot"] is False
    # überfällige Wiedervorlage auch in Auftrag/Lieferung zählt (P-08 gilt für alle offenen)
    einstellung(client, "ampel_rot_ab_ueberfaellig", 3)
    projekt_neu(client, "Abnahme Ampel 4", wiedervorlage_am=tag(-1), phase="lieferung")
    als(client, "TGF")
    z = {x["benutzer"]["kuerzel"]: x for x in client.get(f"{API}/auswertungen/pipeline-ampel").json()["verkaeufer"]}
    assert z["TVK"]["anzahl_ueberfaellig"] == 3 and z["TVK"]["rot"] is True
    # Verkäufer sieht nur die eigene Zeile
    als(client, "TVK")
    r = client.get(f"{API}/auswertungen/pipeline-ampel")
    assert r.status_code == 200 and [x["benutzer"]["kuerzel"] for x in r.json()["verkaeufer"]] == ["TVK"]


def test_abnahme_p09_schwelle_nur_mit_recht_und_gueltig(client, testnutzer):
    als(client, "TVK")
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 1})
    assert r.status_code == 403
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": 0})
    assert r.status_code == 422
    r = client.patch(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig", json={"wert": "drei"})
    assert r.status_code == 422


# ---------------------------------------------------------------- P-10


def _rechnung(client, **daten):
    r = client.post(f"{API}/rechnungen", json=daten)
    assert r.status_code == 201, r.text
    return r.json()


def test_abnahme_p10_nachkalkulation_materialmarge_beim_verkaeufer(client, testnutzer):
    """'Kundenrechnung minus Lieferantenrechnungen ergibt die Materialmarge, zugeordnet zum Verkäufer'."""
    kunde = neue_firma(client, "Abnahme NK Kunde GmbH")
    lief1 = neue_firma(client, "Abnahme NK Leuchten AG")
    lief2 = neue_firma(client, "Abnahme NK Kabel KG")
    p = projekt_neu(client, "Abnahme Nachkalkulation")
    als(client, "TID")
    _rechnung(client, art="ausgang", nummer="AR-1", firma_id=kunde["id"], projekt_id=p["id"], rechnungsdatum=tag(-10), betrag_netto=20000)
    _rechnung(client, art="ausgang", nummer="GS-1", firma_id=kunde["id"], projekt_id=p["id"], rechnungsdatum=tag(-5), betrag_netto=-1000)
    _rechnung(client, art="eingang", nummer="L-77", firma_id=lief1["id"], projekt_id=p["id"], rechnungsdatum=tag(-20), betrag_netto=9000)
    _rechnung(client, art="eingang", nummer="L-77", firma_id=lief2["id"], projekt_id=p["id"], rechnungsdatum=tag(-20), betrag_netto=5000.5)
    r = client.get(f"{API}/projekte/{p['id']}/nachkalkulation")
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["kundenrechnungen"] == 19000.0 and n["lieferantenrechnungen"] == 14000.5
    assert n["materialmarge"] == 4999.5
    assert len(n["aufteilung"]) == 1
    a = n["aufteilung"][0]
    assert a["benutzer"]["kuerzel"] == "TVK" and a["anteil_pct"] == 100.0 and a["materialmarge_anteil"] == 4999.5
    # dieselbe Rechnung nicht doppelt
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "AR-1", "firma_id": kunde["id"], "projekt_id": p["id"],
                                               "rechnungsdatum": tag(-1), "betrag_netto": 1})
    assert r.status_code == 409 and fehlercode(r) == "rechnung_doppelt"
    r = client.post(f"{API}/rechnungen", json={"art": "ausgang", "nummer": "AR-0", "firma_id": kunde["id"], "rechnungsdatum": tag(-1), "betrag_netto": 0})
    assert r.status_code == 422


def test_abnahme_p10_r02_ohne_ek_recht_keine_lieferantenrechnungen(client, testnutzer):
    """R-02: Einkaufspreise lassen sich je Person abschalten – dann keine Lieferantenrechnungen und keine Marge."""
    kunde = neue_firma(client, "Abnahme EK Kunde GmbH")
    lief = neue_firma(client, "Abnahme EK Lieferant GmbH")
    p = projekt_neu(client, "Abnahme EK verborgen")
    als(client, "TID")
    _rechnung(client, art="ausgang", nummer="AR-9", firma_id=kunde["id"], projekt_id=p["id"], rechnungsdatum=tag(-3), betrag_netto=10000)
    ein = _rechnung(client, art="eingang", nummer="ER-9", firma_id=lief["id"], projekt_id=p["id"], rechnungsdatum=tag(-3), betrag_netto=6000)
    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    n = client.get(f"{API}/projekte/{p['id']}/nachkalkulation").json()
    assert n["kundenrechnungen"] == 10000.0
    # [R-02] §14.13 E1: ohne Recht fehlen die Schlüssel ganz (kein null)
    assert "lieferantenrechnungen" not in n and "materialmarge" not in n and n["ek_sichtbar"] is False
    assert n["aufteilung"] and all("materialmarge_anteil" not in a for a in n["aufteilung"])
    assert all(x["art"] == "ausgang" for x in n["rechnungen"])
    assert client.get(f"{API}/rechnungen/{ein['id']}").status_code == 404
    arten = {x["art"] for x in client.get(f"{API}/rechnungen", params={"projekt_id": p["id"]}).json()["eintraege"]}
    assert arten == {"ausgang"}
    roh = client.get(f"{API}/projekte/{p['id']}/nachkalkulation").text
    assert "6000" not in roh
    assert "4000.0" not in roh   # Materialmarge 10000 − 6000 (mit .0, Zeitstempel wie .584000 treffen sonst zufällig)


# ---------------------------------------------------------------- P-11


def test_abnahme_p11_mehrere_verkaeufer_und_partner_mit_aufteilung(client, testnutzer):
    kunde = neue_firma(client, "Abnahme Prov Kunde GmbH")
    partner = neue_firma(client, "Abnahme Prov Partner Planung")
    p = projekt_neu(client, "Abnahme Provisionen")
    als(client, "TGF")
    auft = [
        {"benutzer_id": benutzer("TVK"), "partner_firma_id": None, "anteil_pct": 50},
        {"benutzer_id": benutzer("TEA"), "partner_firma_id": None, "anteil_pct": 20},
        {"benutzer_id": None, "partner_firma_id": partner["id"], "anteil_pct": 30},
    ]
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": auft})
    assert r.status_code == 200, r.text
    pr = r.json()["provisionen"]
    assert sorted(x["anteil_pct"] for x in pr) == [20.0, 30.0, 50.0]
    assert {x["partner_firma"]["id"] for x in pr if x["partner_firma"]} == {partner["id"]}
    # Aufteilung wirkt auf die Materialmarge (P-10)
    _rechnung(client, art="ausgang", nummer="AR-P", firma_id=kunde["id"], projekt_id=p["id"], rechnungsdatum=tag(-2), betrag_netto=10000)
    n = client.get(f"{API}/projekte/{p['id']}/nachkalkulation").json()
    anteile = {(a["benutzer"] or {}).get("kuerzel") or a["partner_firma"]["name"]: a["materialmarge_anteil"] for a in n["aufteilung"]}
    assert anteile == {"TVK": 5000.0, "TEA": 2000.0, "Abnahme Prov Partner Planung": 3000.0}
    # Summe ungleich 100 -> nichts gespeichert
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": auft[:2]})
    assert r.status_code == 422 and fehlercode(r) == "provision_summe_ungueltig"
    assert len(client.get(f"{API}/projekte/{p['id']}").json()["provisionen"]) == 3
    # doppelt
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [auft[0], {**auft[0], "anteil_pct": 50}]})
    assert r.status_code == 422 and fehlercode(r) == "provision_doppelt"
    # Verkäufer legt seine eigene Provision nicht selbst fest (Startwert §11.9)
    als(client, "TVK")
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer("TVK"), "anteil_pct": 100}]})
    assert r.status_code == 403


def test_abnahme_p11_r02_provision_macht_projekt_sichtbar(client, testnutzer):
    """R-02 abgeschaltet: Projekt nur sichtbar, wenn verantwortlich, mit Provision oder über eine sichtbare Firma."""
    kunde = neue_firma(client, "Abnahme Sicht Kunde GmbH")
    p = projekt_neu(client, "Abnahme Sichtbarkeit", firma_id=kunde["id"])
    rechte_setzen(client, "TEA", {"firma.lesen_alle": False})
    als(client, "TEA")
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 404
    assert client.get(f"{API}/projekte").json()["gesamt"] == 0
    assert client.get(f"{API}/firmen/{kunde['id']}/projekte").status_code == 404
    assert client.get(f"{API}/wiedervorlagen", params={"alle": "true", "faellig_bis": tag(30)}).json()["gesamt"] == 0
    als(client, "TGF")
    r = client.put(f"{API}/projekte/{p['id']}/provisionen", json={"provisionen": [{"benutzer_id": benutzer("TEA"), "anteil_pct": 100}]})
    assert r.status_code == 200, r.text
    als(client, "TEA")
    assert client.get(f"{API}/projekte/{p['id']}").status_code == 200
    assert client.get(f"{API}/firmen/{kunde['id']}").status_code == 200


# ---------------------------------------------------------------- P-12


def test_abnahme_p12_ausschreibung_mit_abgabefrist_und_erinnerung(client, testnutzer):
    p = projekt_neu(client, "Abnahme Ausschreibung")
    frist_tag = date.today() + timedelta(days=20)
    r = client.post(
        f"{API}/ausschreibungen",
        json={"projekt_id": p["id"], "bezeichnung": "LV Beleuchtung Halle 3", "abgabefrist": f"{frist_tag.isoformat()}T12:00:00+01:00",
              "erinnerung_tage_vorher": [7, 2]},
    )
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["status"] == "offen" and a["tage_bis_frist"] == 20 and a["abgabefrist"].startswith(frist_tag.isoformat())
    assert [x["id"] for x in client.get(f"{API}/ausschreibungen", params={"projekt_id": p["id"]}).json()["eintraege"]] == [a["id"]]
    # Erinnerung an den Verantwortlichen 7 und 2 Tage vorher, nicht früher, nicht doppelt
    fristen_erinnern(frist_tag - timedelta(days=8))
    assert benachrichtigungen(client, "TVK", "ausschreibung_frist") == []
    fristen_erinnern(frist_tag - timedelta(days=7))
    fristen_erinnern(frist_tag - timedelta(days=7))
    e = benachrichtigungen(client, "TVK", "ausschreibung_frist")
    assert len(e) == 1 and e[0]["bezug_tabelle"] == "ausschreibung" and e[0]["bezug_id"] == a["id"]
    assert e[0]["projekt_id"] == p["id"]
    fristen_erinnern(frist_tag - timedelta(days=2))
    assert len(benachrichtigungen(client, "TVK", "ausschreibung_frist")) == 2
    # nach Abgabe keine Erinnerung mehr
    als(client, "TVK")
    r = client.patch(f"{API}/ausschreibungen/{a['id']}", json={"abgegeben_am": f"{tag(0)}T10:00:00+01:00"})
    assert r.status_code == 200 and r.json()["status"] == "abgegeben"
    fristen_erinnern(frist_tag)
    assert len(benachrichtigungen(client, "TVK", "ausschreibung_frist")) == 2


def test_abnahme_p12_frist_abgelaufen_erkennbar(client, testnutzer):
    p = projekt_neu(client, "Abnahme Ausschreibung alt")
    r = client.post(f"{API}/ausschreibungen", json={"projekt_id": p["id"], "bezeichnung": "LV alt", "abgabefrist": f"{tag(-1)}T12:00:00+01:00"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "frist_abgelaufen" and r.json()["tage_bis_frist"] == -1
    assert r.json()["erinnerung_tage_vorher"], "Standard-Erinnerung muss gesetzt sein"


# ---------------------------------------------------------------- P-13


def test_abnahme_p13_dokumente_je_projekt(client, testnutzer, umgebung, tmp_path):
    """'Dokumentenablage je Projekt (Pläne, Lichtberechnungen, Fotos, Datenblätter)'."""
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    p = projekt_neu(client, "Abnahme Dokumentprojekt")
    q = projekt_neu(client, "Abnahme Anderes Projekt")
    ids = {}
    for kat, name, mime in (("plan", "Grundriss.pdf", "application/pdf"), ("lichtberechnung", "Dialux.pdf", "application/pdf"),
                            ("foto", "Halle.jpg", "image/jpeg"), ("datenblatt", "Leuchte.pdf", "application/pdf")):
        inhalt = f"synthetisch {kat} \u00e4".encode()
        r = client.post(f"{API}/dokumente", data={"projekt_id": str(p["id"]), "kategorie": kat}, files={"datei": (name, inhalt, mime)})
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["projekt_id"] == p["id"] and d["kategorie"]["code"] == kat and d["sha256"] == hashlib.sha256(inhalt).hexdigest()
        ids[kat] = (d["id"], inhalt)
    liste = client.get(f"{API}/dokumente", params={"projekt_id": p["id"]}).json()
    assert liste["gesamt"] == 4
    assert client.get(f"{API}/dokumente", params={"projekt_id": q["id"]}).json()["gesamt"] == 0
    did, inhalt = ids["foto"]
    assert client.get(f"{API}/dokumente/{did}/datei").content == inhalt
    # dieselbe Datei nicht doppelt im Projekt
    r = client.post(f"{API}/dokumente", data={"projekt_id": str(p["id"])}, files={"datei": ("kopie.pdf", inhalt, "image/jpeg")})
    assert r.status_code == 409 and fehlercode(r) == "dokument_doppelt"
    # R-02 / Rechte: externe Akquise ohne Sicht sieht nichts und legt nichts ab
    rechte_setzen(client, "TEA", {"firma.lesen_alle": False})
    als(client, "TEA")
    assert client.get(f"{API}/dokumente", params={"projekt_id": p["id"]}).status_code == 404
    assert client.get(f"{API}/dokumente/{did}").status_code == 404
    r = client.post(f"{API}/dokumente", data={"projekt_id": str(p["id"])}, files={"datei": ("x.pdf", b"x1", "application/pdf")})
    assert r.status_code in (403, 404)


# ---------------------------------------------------------------- P-14


def test_abnahme_p14_aufgaben_und_termine_je_projekt_und_firma(client, testnutzer):
    f = neue_firma(client, "Abnahme Aufgaben Firma GmbH")
    p = projekt_neu(client, "Abnahme Aufgabenprojekt")
    als(client, "TVK")
    a1 = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "Lichtberechnung schicken", "faellig_am": tag(2), "projekt_id": p["id"]})
    t1 = client.post(f"{API}/aufgaben", json={"art": "termin", "titel": "Baubesprechung", "beginn": f"{tag(4)}T09:00:00+01:00",
                                              "ende": f"{tag(4)}T10:00:00+01:00", "ort": "Baustelle", "projekt_id": p["id"]})
    a2 = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "Katalog senden", "faellig_am": tag(-1), "firma_id": f["id"]})
    t2 = client.post(f"{API}/aufgaben", json={"art": "termin", "titel": "Besuch", "beginn": f"{tag(1)}T14:00:00+01:00", "firma_id": f["id"]})
    for r in (a1, t1, a2, t2):
        assert r.status_code == 201, r.text
    assert t1.json()["faellig"] == tag(4) and a2.json()["ueberfaellig"] is True
    assert a1.json()["verantwortlich"]["kuerzel"] == "TVK"
    je_projekt = {x["id"] for x in client.get(f"{API}/aufgaben", params={"projekt_id": p["id"]}).json()["eintraege"]}
    assert je_projekt == {a1.json()["id"], t1.json()["id"]}
    je_firma = {x["id"] for x in client.get(f"{API}/aufgaben", params={"firma_id": f["id"]}).json()["eintraege"]}
    assert je_firma == {a2.json()["id"], t2.json()["id"]}
    termine = {x["id"] for x in client.get(f"{API}/aufgaben", params={"art": "termin", "meine": "true"}).json()["eintraege"]}
    assert termine == {t1.json()["id"], t2.json()["id"]}
    # erledigen und wieder öffnen
    r = client.post(f"{API}/aufgaben/{a2.json()['id']}/erledigt")
    assert r.status_code == 200 and r.json()["erledigt"] is True
    offen = {x["id"] for x in client.get(f"{API}/aufgaben", params={"offen": "true", "meine": "true"}).json()["eintraege"]}
    assert a2.json()["id"] not in offen and len(offen) == 3
    r = client.patch(f"{API}/aufgaben/{a2.json()['id']}", json={"erledigt": False})
    assert r.status_code == 200 and r.json()["erledigt"] is False
    # Pflichtangaben
    r = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "ohne Bezug"})
    assert r.status_code == 422 and fehlercode(r) == "bezug_fehlt"
    r = client.post(f"{API}/aufgaben", json={"art": "termin", "titel": "ohne Beginn", "projekt_id": p["id"]})
    assert r.status_code == 422 and fehlercode(r) == "beginn_fehlt"
    # für eine andere Person
    r = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "für Innendienst", "projekt_id": p["id"], "verantwortlich_id": benutzer("TID")})
    assert r.status_code == 201 and r.json()["verantwortlich"]["kuerzel"] == "TID"


# ---------------------------------------------------------------- T-06 (Block P)


def test_abnahme_t06_block_p_aenderungen_im_protokoll(client, testnutzer):
    """T-06 'Änderungsprotokoll (wer hat was wann geändert)' für Projekt, Einstellung, gelöschte Ausschreibung/Aufgabe."""
    p = projekt_neu(client, "Abnahme Protokoll")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "angebot", "budgetpreis": 5000})
    assert r.status_code == 200
    eintraege = protokoll("projekt", p["id"])
    assert eintraege[0]["aktion"] == "INSERT"
    upd = [e for e in eintraege if e["aktion"] == "UPDATE"]
    assert upd and upd[-1]["benutzer_id"] == benutzer("TVK")
    a = client.post(f"{API}/ausschreibungen", json={"projekt_id": p["id"], "bezeichnung": "LV Protokoll", "abgabefrist": f"{tag(9)}T12:00:00+01:00"}).json()
    assert client.delete(f"{API}/ausschreibungen/{a['id']}").status_code == 204
    geloescht = [e for e in protokoll("ausschreibung", a["id"]) if e["aktion"] == "DELETE"]
    assert len(geloescht) == 1 and geloescht[0]["alt"]["bezeichnung"] == "LV Protokoll"
    t = client.post(f"{API}/aufgaben", json={"art": "aufgabe", "titel": "Protokollaufgabe", "projekt_id": p["id"]}).json()
    assert client.delete(f"{API}/aufgaben/{t['id']}").status_code == 204
    assert [e["aktion"] for e in protokoll("aufgabe", t["id"])][-1] == "DELETE"
    # Bestätigung eines Startwerts wird festgehalten
    einstellung(client, "ampel_rot_ab_ueberfaellig", 3)
    als(client, "TGF")
    e = client.get(f"{API}/einstellungen/ampel_rot_ab_ueberfaellig").json()
    assert e["startwert_unbestaetigt"] is False and e["geaendert_von"]["kuerzel"] == "TGF"
    # Hinweis: einstellung hat einen Textschlüssel, datensatz_id bleibt im Protokoll leer -> Suche über neu.schluessel
    from sqlalchemy import text

    from app.db import neue_sitzung

    with neue_sitzung() as s:
        z = s.execute(
            text("SELECT benutzer_id, neu FROM aenderungsprotokoll WHERE tabelle = 'einstellung' AND neu->>'schluessel' = :k"),
            {"k": "ampel_rot_ab_ueberfaellig"},
        ).all()
    assert len(z) == 1 and z[0][0] == benutzer("TGF") and z[0][1]["wert"] == 3
