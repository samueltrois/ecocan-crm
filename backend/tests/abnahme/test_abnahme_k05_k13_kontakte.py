"""Abnahme K-05 bis K-13: Ansprechpartner, Konzern, Firmenwechsel, Status, Heute anrufen, Verlauf,
Klassifizierung, Lead-Quelle, Dokumente. Abgeleitet aus ANFORDERUNGEN.md, nur synthetische Daten."""

import hashlib

from sqlalchemy import text

from app.db import neue_sitzung
from tests.abnahme._basis import API, als, fehlercode, firma_daten, heute, neue_firma, tag
from tests.hilfen import benutzer_id

# ---------------------------------------------------------------- K-05


def test_abnahme_k05_zwanzig_ansprechpartner_je_firma(client, testnutzer):
    f = neue_firma(client, "Abnahme Grosskunde Ansprech")
    for i in range(22):
        r = client.post(
            f"{API}/personen",
            json={"vorname": f"Vor{i}", "nachname": f"Kontakt{i:02d}", "beschaeftigung": {"firma_id": f["id"], "funktion": "Technik"}},
        )
        assert r.status_code == 201, r.text
    liste = client.get(f"{API}/firmen/{f['id']}/ansprechpartner").json()
    assert len(liste) == 22
    assert len({a["person"]["id"] for a in liste}) == 22


# ---------------------------------------------------------------- K-06


def test_abnahme_k06_gesellschaften_eigene_kunden_mit_konzernfeld(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/konzerne", json={"name": "Abnahme Holding AG"})
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    a = neue_firma(client, "Abnahme Tochter Wien GmbH")
    b = neue_firma(client, "Abnahme Tochter Graz GmbH")
    neue_firma(client, "Abnahme Konzernfrei GmbH")
    for f in (a, b):
        r = client.patch(f"{API}/firmen/{f['id']}", json={"konzern_id": kid})
        assert r.status_code == 200 and r.json()["konzern"]["id"] == kid
    assert a["id"] != b["id"]
    ids = {f["id"] for f in client.get(f"{API}/firmen", params={"konzern_id": kid}).json()["eintraege"]}
    assert ids == {a["id"], b["id"]}
    ids2 = {f["id"] for f in client.get(f"{API}/konzerne/{kid}/firmen").json()["eintraege"]}
    assert ids2 == {a["id"], b["id"]}
    assert client.get(f"{API}/konzerne/{kid}").json()["anzahl_firmen"] == 2


def test_abnahme_k06_konzern_doppelt_gesperrt(client, testnutzer):
    als(client, "TID")
    assert client.post(f"{API}/konzerne", json={"name": "Abnahme Gruppe GmbH"}).status_code == 201
    r = client.post(f"{API}/konzerne", json={"name": "Abnahme Gruppe AG"})
    assert r.status_code == 409


def test_abnahme_k06_konzernumsatz_auswertbar(client, testnutzer):
    """'Der Konzernumsatz ist auswertbar' – erwartet eine Auswertung Umsatz je Konzern (W-02)."""
    from tests.abnahme._bestellung_basis import bestellung, lieferant

    a, b, c = (neue_firma(client, n) for n in ("Umsatz Tochter Wien", "Umsatz Tochter Graz", "Umsatz Konzernfrei"))
    lief = lieferant(client, "Umsatz Lieferant")
    als(client, "TID")
    kid = client.post(f"{API}/konzerne", json={"name": "Umsatz Holding"}).json()["id"]
    for f in (a, b):
        assert client.patch(f"{API}/firmen/{f['id']}", json={"konzern_id": kid}).status_code == 200
    for f, vk in ((a, 1200.5), (a, 300), (b, 2000), (c, 9000)):
        bestellung(client, f["id"], lief["id"], vk=vk, bestelldatum="2026-10-05")
    als(client, "TGF")
    r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "konzern", "gj": 2026})
    assert r.status_code == 200, f"Konzernumsatz nicht auswertbar: {r.status_code} {r.text[:200]}"
    zeilen = {z["konzern"]["id"] if z["art"] == "eintrag" else z["art"]: z["auftragseingang"] for z in r.json()["eintraege"]}
    assert zeilen == {kid: 3500.5, "ohne_konzern": 9000.0}   # 1200,50 + 300 + 2000


# ---------------------------------------------------------------- K-07


def test_abnahme_k07_firmenwechsel_person_geht_mit_verlauf_bleibt(client, testnutzer):
    alt = neue_firma(client, "Abnahme Altfirma Wechsel")
    neu = neue_firma(client, "Abnahme Neufirma Wechsel")
    r = client.post(
        f"{API}/personen",
        json={"vorname": "Wanda", "nachname": "Wechsler", "mobil": "+436641112233",
              "beschaeftigung": {"firma_id": alt["id"], "funktion": "Einkauf", "telefon": "+4331612345"}},
    )
    pid = r.json()["id"]
    v = client.post(f"{API}/verlauf", json={"firma_id": alt["id"], "person_id": pid, "art": "notiz", "text": "Gespräch vor dem Wechsel"})
    assert v.status_code == 201
    vid = v.json()["id"]

    r = client.post(f"{API}/personen/{pid}/firmenwechsel", json={"neue_firma_id": neu["id"], "funktion": "Leitung Einkauf"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["id"] == pid  # dieselbe Person, keine Kopie
    assert p["mobil"] == "+436641112233"
    aktuell = [b for b in p["beschaeftigungen"] if b["aktuell"]]
    assert [b["firma"]["id"] for b in aktuell] == [neu["id"]]
    beendet = [b for b in p["beschaeftigungen"] if b["firma"]["id"] == alt["id"]]
    assert beendet and beendet[0]["bis"] is not None

    # Neue Firma zeigt die Person, alte nur unter ehemalige
    assert [a["person"]["id"] for a in client.get(f"{API}/firmen/{neu['id']}/ansprechpartner").json()] == [pid]
    assert client.get(f"{API}/firmen/{alt['id']}/ansprechpartner").json() == []
    ehem = client.get(f"{API}/firmen/{alt['id']}/ansprechpartner", params={"ehemalige": "true"}).json()
    assert [a["person"]["id"] for a in ehem] == [pid]

    # Verlauf bleibt bei der alten Firma
    verlauf_alt = client.get(f"{API}/firmen/{alt['id']}/verlauf").json()["eintraege"]
    assert [e["id"] for e in verlauf_alt] == [vid]
    assert verlauf_alt[0]["person"]["id"] == pid
    assert client.get(f"{API}/firmen/{neu['id']}/verlauf").json()["gesamt"] == 0
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM person")).scalar_one() == 1


# ---------------------------------------------------------------- K-08


def test_abnahme_k08_alle_status_vorhanden_und_speicherbar(client, testnutzer):
    codes = ["angebot", "chance", "interesse", "kontakt_halten", "kein_bedarf"]
    als(client, "TID")
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    bez = [w["bezeichnung"] for w in listen["kundenstatus"]["werte"]]
    for erwartet in ("Angebot", "Chance", "Interesse", "Kontakt halten", "derzeit kein Bedarf"):
        assert any(erwartet.lower() == b.lower() for b in bez), (erwartet, bez)
    for i, c in enumerate(codes):
        f = neue_firma(client, f"Abnahme Statusfirma {c}", status=c)
        assert f["status"]["code"] == c


def test_abnahme_k08_naechster_kontakt_und_status_pflicht(client, testnutzer):
    als(client, "TID")
    r = client.post(f"{API}/firmen", json={"name": "Abnahme Ohne Datum", "status": "interesse", "aehnliche_bestaetigt": True})
    assert r.status_code == 422
    r = client.post(f"{API}/firmen", json={"name": "Abnahme Ohne Status", "naechster_kontakt": heute(), "aehnliche_bestaetigt": True})
    assert r.status_code == 422
    f = neue_firma(client, "Abnahme Pflichtfeld")
    assert client.patch(f"{API}/firmen/{f['id']}", json={"naechster_kontakt": None}).status_code == 422
    assert client.patch(f"{API}/firmen/{f['id']}", json={"status": None}).status_code == 422
    r = client.patch(f"{API}/firmen/{f['id']}", json={"naechster_kontakt": tag(30), "status": "chance"})
    assert r.status_code == 200 and r.json()["naechster_kontakt"] == tag(30)


# ---------------------------------------------------------------- K-09


def test_abnahme_k09_heute_anrufen_faellige_angebote_zuerst(client, testnutzer):
    # absichtlich in "falscher" Reihenfolge angelegt
    neue_firma(client, "Abnahme H Keinbedarf", status="kein_bedarf", naechster_kontakt=tag(-1))
    neue_firma(client, "Abnahme H Interesse", status="interesse", naechster_kontakt=tag(0))
    neue_firma(client, "Abnahme H Kontakthalten", status="kontakt_halten", naechster_kontakt=tag(-3))
    neue_firma(client, "Abnahme H Angebot neu", status="angebot", naechster_kontakt=tag(0))
    neue_firma(client, "Abnahme H Chance", status="chance", naechster_kontakt=tag(-2))
    neue_firma(client, "Abnahme H Angebot alt", status="angebot", naechster_kontakt=tag(-5))
    neue_firma(client, "Abnahme H Zukunft", status="angebot", naechster_kontakt=tag(3))
    neue_firma(client, "Abnahme H Inaktiv", status="angebot", naechster_kontakt=tag(-1), aktiv=False)
    r = client.get(f"{API}/heute-anrufen")
    assert r.status_code == 200
    namen = [e["name"] for e in r.json()["eintraege"]]
    assert namen == [
        "Abnahme H Angebot alt",
        "Abnahme H Angebot neu",
        "Abnahme H Chance",
        "Abnahme H Interesse",
        "Abnahme H Kontakthalten",
        "Abnahme H Keinbedarf",
    ]


def test_abnahme_k09_heute_anrufen_je_betreuer(client, testnutzer):

    tvk = benutzer_id("TVK")
    neue_firma(client, "Abnahme H Meine", betreuer_id=tvk)
    neue_firma(client, "Abnahme H Fremde")
    als(client, "TVK")
    namen = [e["name"] for e in client.get(f"{API}/heute-anrufen", params={"benutzer": tvk}).json()["eintraege"]]
    assert namen == ["Abnahme H Meine"]


# ---------------------------------------------------------------- K-10


def test_abnahme_k10_manuelle_notiz_im_verlauf(client, testnutzer):
    f = neue_firma(client, "Abnahme Verlaufsfirma")
    als(client, "TVK")
    # Verkäufer sieht die Firma (R-02 Standard) und darf Notizen schreiben
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "text": "Erste Notiz"})
    assert r.status_code == 201, r.text
    r2 = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "telefon", "betreff": "Rückruf", "text": "Zweite Notiz",
                                             "zeitpunkt": "2030-01-01T10:00:00+01:00"})
    assert r2.status_code == 201
    e = r.json()
    assert e["quelle"] == "manuell" and e["erfasst_von"]["kuerzel"] == "TVK"
    liste = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert [x["text"] for x in liste] == ["Zweite Notiz", "Erste Notiz"]
    r = client.patch(f"{API}/verlauf/{e['id']}", json={"text": "Erste Notiz korrigiert"})
    assert r.status_code == 200 and r.json()["text"] == "Erste Notiz korrigiert"


def test_abnahme_k10_leere_notiz_abgelehnt(client, testnutzer):
    f = neue_firma(client, "Abnahme Leere Notiz")
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz"})
    assert r.status_code == 422 and fehlercode(r) == "inhalt_fehlt"


# ---------------------------------------------------------------- K-11


def test_abnahme_k11_klassifizierung_abc(client, testnutzer):
    for k in ("a", "b", "c"):
        f = neue_firma(client, f"Abnahme Klasse {k} Firma", klassifizierung=k)
        assert f["klassifizierung"]["code"] == k
    r = client.post(f"{API}/firmen", json=firma_daten("Abnahme Klasse D", klassifizierung="d", aehnliche_bestaetigt=True))
    assert r.status_code == 422
    namen = [f["name"] for f in client.get(f"{API}/firmen", params={"klassifizierung": "b"}).json()["eintraege"]]
    assert namen == ["Abnahme Klasse b Firma"]


# ---------------------------------------------------------------- K-12


def test_abnahme_k12_lead_quelle_je_firma(client, testnutzer):
    for q in ("messe", "website", "planer", "telefonakquise", "partner"):
        f = neue_firma(client, f"Abnahme Quelle {q} Firma", lead_quelle=q)
        assert f["lead_quelle"]["code"] == q
    namen = [f["name"] for f in client.get(f"{API}/firmen", params={"lead_quelle": "messe"}).json()["eintraege"]]
    assert namen == ["Abnahme Quelle messe Firma"]


def test_abnahme_k12_lead_quelle_je_projekt(client, testnutzer):
    """'Lead-Quelle je … Projekt'. Seit Block P verlangen P-03 (Phase) und P-08 (Pflicht-Wiedervorlage je offenem
    Projekt, Liste je Verkäufer) Phase, Verantwortlichen und Wiedervorlage bei jedem offenen Projekt. Der Test sendet
    diese Pflichtfelder mit; geprüft wird weiter die volle Lead-Quelle je Projekt (K-12 unverändert)."""
    als(client, "TID")
    r = client.get(f"{API}/projekte")
    assert r.status_code == 200, f"Projekt-API fehlt: {r.status_code}"
    listen = {l["code"]: l for l in client.get(f"{API}/auswahllisten").json()}
    codes = {w["code"] for w in listen["lead_quelle"]["werte"]}
    assert {"messe", "website", "planer", "telefonakquise", "partner"} <= codes

    f = neue_firma(client, "Abnahme Projektquelle Firma")
    pflicht = {"phase": "anfrage", "verantwortlich_id": benutzer_id("TVK"), "wiedervorlage_am": tag(7)}
    ids = {}
    for q in ("messe", "website", "planer", "telefonakquise", "partner"):
        r = client.post(f"{API}/projekte", json={"name": f"Abnahme Halle {q}", "lead_quelle": q, "firma_id": f["id"], **pflicht})
        assert r.status_code == 201, r.text
        assert r.json()["lead_quelle"]["code"] == q
        ids[q] = r.json()["id"]
    # je Projekt änderbar und filterbar
    r = client.patch(f"{API}/projekte/{ids['partner']}", json={"lead_quelle": "messe"})
    assert r.status_code == 200 and r.json()["lead_quelle"]["code"] == "messe"
    treffer = {p["id"] for p in client.get(f"{API}/projekte", params={"lead_quelle": "messe"}).json()["eintraege"]}
    assert treffer == {ids["messe"], ids["partner"]}
    # unbekannte Quelle abgelehnt
    r = client.post(f"{API}/projekte", json={"name": "Abnahme Halle x", "lead_quelle": "gibtsnicht", **pflicht})
    assert r.status_code == 422 and fehlercode(r) == "auswahlwert_unbekannt"
    # Lead -> Projekt: Quelle des Leads geht auf das Projekt über
    r = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": "Abnahme Projektquelle Firma", "nachricht": "Halle 2"})
    assert r.status_code == 201, r.text
    lead = r.json()
    r = client.post(
        f"{API}/leads/{lead['id']}/umwandeln",
        json={"firma_id": f["id"], "notiz_uebernehmen": False, "projekt": {"name": "Abnahme Halle aus Lead", **pflicht}},
    )
    assert r.status_code == 200, r.text
    pid = r.json()["projekt_id"]
    assert pid
    assert client.get(f"{API}/projekte/{pid}").json()["lead_quelle"]["code"] == "messe"


# ---------------------------------------------------------------- K-13


def test_abnahme_k13_dokumentenablage_je_firma(client, testnutzer):
    f = neue_firma(client, "Abnahme Dokumentfirma")
    g = neue_firma(client, "Abnahme Andere Dokumentfirma")
    inhalt = b"%PDF-1.4 synthetisches Abnahmedokument \xc3\xa4"
    r = client.post(
        f"{API}/dokumente",
        data={"firma_id": str(f["id"]), "kategorie": "datenblatt", "beschreibung": "Datenblatt Test"},
        files={"datei": ("Prüfbericht.pdf", inhalt, "application/pdf")},
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["firma_id"] == f["id"] and d["sha256"] == hashlib.sha256(inhalt).hexdigest()
    liste = client.get(f"{API}/dokumente", params={"firma_id": f["id"]}).json()["eintraege"]
    assert [x["id"] for x in liste] == [d["id"]]
    assert client.get(f"{API}/dokumente", params={"firma_id": g["id"]}).json()["gesamt"] == 0
    dl = client.get(f"{API}/dokumente/{d['id']}/datei")
    assert dl.status_code == 200 and dl.content == inhalt
    # dieselbe Datei nicht doppelt
    r = client.post(f"{API}/dokumente", data={"firma_id": str(f["id"])}, files={"datei": ("kopie.pdf", inhalt, "application/pdf")})
    assert r.status_code == 409 and fehlercode(r) == "dokument_doppelt"
