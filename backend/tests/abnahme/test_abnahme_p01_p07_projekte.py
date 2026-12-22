"""Abnahme P-01 bis P-07: Beteiligte und Rollen, Projekte je Firma, Phasen, Vertriebsweg, Forecast, gewichteter
Umsatz und Marge, Verlust. Abgeleitet aus dem Wortlaut von ANFORDERUNGEN.md, nur erfundene Testdaten [T-07]."""

from datetime import date

from tests.abnahme._basis import (
    API,
    als,
    auswahlwerte,
    benutzer,
    fehlercode,
    neue_firma,
    projekt_neu,
    rechte_setzen,
    tag,
)

ROLLEN = ["auftraggeber", "architekt", "planer", "elektriker", "lieferant"]
PHASEN = ["anfrage", "lichtplanung", "angebot", "verhandlung", "auftrag", "lieferung", "abgeschlossen", "verloren"]


def beteiligte_setzen(client, pid: int, liste: list[dict]):
    return client.put(f"{API}/projekte/{pid}/beteiligte", json={"beteiligte": liste})


# ---------------------------------------------------------------- P-01


def test_abnahme_p01_beteiligte_mit_allen_rollen(client, testnutzer):
    """'Beteiligte mit Rollen (Auftraggeber, Architekt, Planer, Elektriker, Lieferant)'."""
    als(client, "TVK")
    codes = [w["code"] for w in auswahlwerte(client, "projektrolle")]
    assert set(ROLLEN) <= set(codes)
    firmen = [neue_firma(client, f"Abnahme Beteiligt {r.title()} GmbH") for r in ROLLEN]
    p = projekt_neu(client, "Abnahme Beteiligtenprojekt")
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": rolle} for f, rolle in zip(firmen, ROLLEN)])
    assert r.status_code == 200, r.text
    gesehen = {(b["firma"]["id"], b["rolle"]["code"]) for b in r.json()["beteiligte"]}
    assert gesehen == {(f["id"], rolle) for f, rolle in zip(firmen, ROLLEN)}
    # im Detail erneut gelesen
    detail = client.get(f"{API}/projekte/{p['id']}").json()
    assert len(detail["beteiligte"]) == 5


def test_abnahme_p01_firma_mehrere_rollen_aber_keine_doppelte_rolle(client, testnutzer):
    f = neue_firma(client, "Abnahme Planer und Architekt GmbH")
    p = projekt_neu(client, "Abnahme Mehrfachrolle")
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": "planer"}, {"firma_id": f["id"], "rolle": "architekt"}])
    assert r.status_code == 200, r.text
    assert sorted(b["rolle"]["code"] for b in r.json()["beteiligte"]) == ["architekt", "planer"]
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": "planer"}, {"firma_id": f["id"], "rolle": "planer"}])
    assert r.status_code == 422 and fehlercode(r) == "beteiligung_doppelt"
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": "gibtsnicht"}])
    assert r.status_code == 422 and fehlercode(r) == "auswahlwert_unbekannt"
    # nichts kaputt gegangen: alter Stand bleibt
    assert len(client.get(f"{API}/projekte/{p['id']}").json()["beteiligte"]) == 2


def test_abnahme_p01_rollenliste_erweiterbar(client, testnutzer):
    """'Die Rollenliste ist erweiterbar' – mit felder.verwalten direkt (R-03), sonst per Vorschlag und Freigabe."""
    f = neue_firma(client, "Abnahme Lichtplaner Firma")
    p = projekt_neu(client, "Abnahme Erweiterte Rolle")
    # ohne felder.verwalten kein direktes Anlegen
    als(client, "TVK")
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "Abnahme Lichtplaner"})
    assert r.status_code == 403, r.text
    # mit felder.verwalten (R-03) direkt anlegen und sofort als Rolle nutzbar
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "Abnahme Lichtplaner"})
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    # gleicher Name nicht doppelt
    r = client.post(f"{API}/auswahllisten/projektrolle/werte", json={"bezeichnung": "abnahme lichtplaner"})
    assert r.status_code == 409 and fehlercode(r) == "auswahlwert_doppelt"
    als(client, "TVK")
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": code}])
    assert r.status_code == 200, r.text
    assert r.json()["beteiligte"][0]["rolle"]["bezeichnung"] == "Abnahme Lichtplaner"
    # Verkauf schlägt eine weitere Rolle vor -> Freigabe -> danach nutzbar
    r = client.post(f"{API}/auswahllisten/projektrolle/vorschlaege", json={"bezeichnung": "Abnahme Statiker"})
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis"] == "freigabe"
    fid = r.json()["freigabe_id"]
    assert "abnahme statiker" not in {w["bezeichnung"].lower() for w in auswahlwerte(client, "projektrolle")}
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    neu = [w for w in auswahlwerte(client, "projektrolle") if w["bezeichnung"] == "Abnahme Statiker"]
    assert len(neu) == 1
    als(client, "TVK")
    r = beteiligte_setzen(client, p["id"], [{"firma_id": f["id"], "rolle": code}, {"firma_id": f["id"], "rolle": neu[0]["code"]}])
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- P-02


def test_abnahme_p02_firma_zeigt_projekte_mit_rolle(client, testnutzer):
    """'In jeder Firma ist sichtbar, an welchen Projekten sie in welcher Rolle beteiligt war' – auch abgeschlossene."""
    elektriker = neue_firma(client, "Abnahme Elektro Sichtbar GmbH")
    anderer = neue_firma(client, "Abnahme Unbeteiligt GmbH")
    p1 = projekt_neu(client, "Abnahme Altprojekt")
    p2 = projekt_neu(client, "Abnahme Neuprojekt")
    assert beteiligte_setzen(client, p1["id"], [{"firma_id": elektriker["id"], "rolle": "elektriker"}]).status_code == 200
    assert beteiligte_setzen(
        client, p2["id"], [{"firma_id": elektriker["id"], "rolle": "planer"}, {"firma_id": elektriker["id"], "rolle": "lieferant"}]
    ).status_code == 200
    r = client.patch(f"{API}/projekte/{p1['id']}", json={"phase": "abgeschlossen"})
    assert r.status_code == 200, r.text
    r = client.get(f"{API}/firmen/{elektriker['id']}/projekte")
    assert r.status_code == 200, r.text
    zeilen = {(z["projekt_id"], z["rolle"]["code"], z["phase"]["code"]) for z in r.json()}
    assert zeilen == {
        (p1["id"], "elektriker", "abgeschlossen"),
        (p2["id"], "planer", "anfrage"),
        (p2["id"], "lieferant", "anfrage"),
    }
    assert all(z["nummer"] and z["name"] for z in r.json())
    assert client.get(f"{API}/firmen/{anderer['id']}/projekte").json() == []
    # Filter der Projektliste nach Firma
    ids = {p["id"] for p in client.get(f"{API}/projekte", params={"firma_id": elektriker["id"]}).json()["eintraege"]}
    assert ids == {p1["id"], p2["id"]}


# ---------------------------------------------------------------- P-03


def test_abnahme_p03_alle_phasen_in_reihenfolge(client, testnutzer):
    als(client, "TVK")
    werte = auswahlwerte(client, "projektphase")
    codes = [w["code"] for w in sorted(werte, key=lambda w: w["sortierung"]) if w["aktiv"]]
    assert codes == PHASEN
    bez = {w["code"]: w["bezeichnung"] for w in werte}
    assert [bez[c] for c in PHASEN] == [
        "Anfrage", "Lichtplanung", "Angebot", "Verhandlung", "Auftrag", "Lieferung", "Abgeschlossen", "Verloren"
    ]


def test_abnahme_p03_phasenwechsel_durch_alle_phasen(client, testnutzer):
    p = projekt_neu(client, "Abnahme Phasenlauf")
    assert p["phase"]["code"] == "anfrage" and p["ist_offen"] is True
    assert p["phase_seit"] == date.today().isoformat()
    for phase in PHASEN[1:7]:
        r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": phase})
        assert r.status_code == 200, r.text
        assert r.json()["phase"]["code"] == phase
        assert r.json()["phase_seit"] == date.today().isoformat()
    assert r.json()["ist_offen"] is False
    # verloren (mit Grund, P-07)
    q = projekt_neu(client, "Abnahme Phasenlauf Verlust")
    r = client.patch(f"{API}/projekte/{q['id']}", json={"phase": "verloren", "verlustgrund": "preis"})
    assert r.status_code == 200 and r.json()["phase"]["code"] == "verloren"
    # Filter nach Phase und offen/geschlossen
    ids = {x["id"] for x in client.get(f"{API}/projekte", params={"phase": "abgeschlossen"}).json()["eintraege"]}
    assert ids == {p["id"]}
    ids = {x["id"] for x in client.get(f"{API}/projekte", params={"offen": "false"}).json()["eintraege"]}
    assert ids == {p["id"], q["id"]}


def test_abnahme_p03_phase_pflicht_und_nur_bekannte(client, testnutzer):
    als(client, "TVK")
    basis = {"name": "Abnahme ohne Phase", "verantwortlich_id": benutzer("TVK"), "wiedervorlage_am": tag(5)}
    r = client.post(f"{API}/projekte", json=basis)
    assert r.status_code == 422
    r = client.post(f"{API}/projekte", json={**basis, "phase": "irgendwas"})
    assert r.status_code == 422 and fehlercode(r) == "auswahlwert_unbekannt"
    p = projekt_neu(client, "Abnahme Phase null")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": None})
    assert r.status_code == 422
    # Nummer wird vom System vergeben (nicht vom Nutzer)
    assert p["nummer"]
    r = client.patch(f"{API}/projekte/{p['id']}", json={"nummer": "4711"})
    assert r.status_code == 422


# ---------------------------------------------------------------- P-04


def test_abnahme_p04_vermerk_direkt_oder_ueber_elektriker(client, testnutzer):
    """'Vermerk: direkt fakturiert oder über einen Elektriker'."""
    als(client, "TVK")
    codes = {w["code"] for w in auswahlwerte(client, "vertriebsweg")}
    assert codes == {"direkt", "elektriker"}
    d = projekt_neu(client, "Abnahme Direkt", vertriebsweg="direkt")
    assert d["vertriebsweg"]["code"] == "direkt"
    e = projekt_neu(client, "Abnahme Elektrikerweg", vertriebsweg="elektriker")
    assert e["vertriebsweg"]["code"] == "elektriker"
    r = client.patch(f"{API}/projekte/{d['id']}", json={"vertriebsweg": "elektriker"})
    assert r.status_code == 200 and r.json()["vertriebsweg"]["code"] == "elektriker"
    r = client.patch(f"{API}/projekte/{d['id']}", json={"vertriebsweg": "grosshandel"})
    assert r.status_code == 422
    # über welchen Elektriker: Rechnungsempfänger unter den Beteiligten, höchstens einer
    kunde = neue_firma(client, "Abnahme Endkunde Halle GmbH")
    el1 = neue_firma(client, "Abnahme Elektro Eins GmbH")
    el2 = neue_firma(client, "Abnahme Elektro Zwei GmbH")
    als(client, "TVK")
    r = beteiligte_setzen(client, e["id"], [
        {"firma_id": kunde["id"], "rolle": "auftraggeber"},
        {"firma_id": el1["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True},
    ])
    assert r.status_code == 200, r.text
    assert r.json()["rechnungsempfaenger"]["id"] == el1["id"]
    r = beteiligte_setzen(client, e["id"], [
        {"firma_id": el1["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True},
        {"firma_id": el2["id"], "rolle": "elektriker", "ist_rechnungsempfaenger": True},
    ])
    assert r.status_code == 422 and fehlercode(r) == "rechnungsempfaenger_mehrfach"
    # Filter/Anzeige in der Firma: Rechnungsempfänger markiert
    zeile = client.get(f"{API}/firmen/{el1['id']}/projekte").json()[0]
    assert zeile["ist_rechnungsempfaenger"] is True


# ---------------------------------------------------------------- P-05


def test_abnahme_p05_forecast_felder(client, testnutzer):
    """'Budgetpreis, Wahrscheinlichkeit %, Marge %, geplanter Vergabemonat, geplanter Umsetzungszeitraum'."""
    p = projekt_neu(
        client, "Abnahme Forecast",
        budgetpreis=125000, wahrscheinlichkeit_pct=40, marge_pct=22.5,
        vergabemonat="2027-03-17", umsetzung_von="2027-05-01", umsetzung_bis="2027-08-31",
    )
    assert p["budgetpreis"] == 125000.0
    assert p["wahrscheinlichkeit_pct"] == 40
    assert p["marge_pct"] == 22.5
    assert p["vergabemonat"] == "2027-03-01"  # Monat
    assert (p["umsetzung_von"], p["umsetzung_bis"]) == ("2027-05-01", "2027-08-31")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"budgetpreis": 99000.5, "wahrscheinlichkeit_pct": 60, "vergabemonat": "2027-04-30"})
    assert r.status_code == 200, r.text
    assert (r.json()["budgetpreis"], r.json()["wahrscheinlichkeit_pct"], r.json()["vergabemonat"]) == (99000.5, 60, "2027-04-01")


def test_abnahme_p05_forecast_ungueltige_werte_abgelehnt(client, testnutzer):
    p = projekt_neu(client, "Abnahme Forecast Grenzen")
    for feld, wert in (("wahrscheinlichkeit_pct", 101), ("wahrscheinlichkeit_pct", -1), ("budgetpreis", -5), ("marge_pct", 150)):
        r = client.patch(f"{API}/projekte/{p['id']}", json={feld: wert})
        assert r.status_code == 422, (feld, wert, r.text)
    r = client.patch(f"{API}/projekte/{p['id']}", json={"umsetzung_von": "2027-06-01", "umsetzung_bis": "2027-05-01"})
    assert r.status_code == 422
    # Grenzwerte erlaubt
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 0})
    assert r.status_code == 200
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 100})
    assert r.status_code == 200


# ---------------------------------------------------------------- P-06


def test_abnahme_p06_gewichteter_umsatz_und_marge_getrennt(client, testnutzer):
    """'Gewichteter Umsatz (Budget × Wahrscheinlichkeit) und erwartete Marge werden getrennt angezeigt'."""
    p = projekt_neu(client, "Abnahme Gewichtung", budgetpreis=125000, wahrscheinlichkeit_pct=40, marge_pct=22.5)
    assert p["gewichteter_umsatz"] == 50000.0  # 125000 × 40 %
    assert p["erwartete_marge"] == 28125.0  # 125000 × 22,5 %
    assert p["erwartete_marge_gewichtet"] == 11250.0
    # getrennt: Änderung der Marge ändert den gewichteten Umsatz nicht und umgekehrt
    r = client.patch(f"{API}/projekte/{p['id']}", json={"marge_pct": 10})
    assert r.json()["gewichteter_umsatz"] == 50000.0 and r.json()["erwartete_marge"] == 12500.0
    r = client.patch(f"{API}/projekte/{p['id']}", json={"wahrscheinlichkeit_pct": 80})
    assert r.json()["gewichteter_umsatz"] == 100000.0 and r.json()["erwartete_marge"] == 12500.0
    # in der Liste dieselben Werte
    zeile = next(x for x in client.get(f"{API}/projekte").json()["eintraege"] if x["id"] == p["id"])
    assert zeile["gewichteter_umsatz"] == 100000.0 and zeile["erwartete_marge"] == 12500.0
    # ohne Budget keine erfundenen Werte
    q = projekt_neu(client, "Abnahme ohne Budget", wahrscheinlichkeit_pct=50, marge_pct=20)
    assert q["gewichteter_umsatz"] is None and q["erwartete_marge"] is None


# ---------------------------------------------------------------- P-07


def test_abnahme_p07_verlust_braucht_grund(client, testnutzer):
    als(client, "TVK")
    codes = {w["code"] for w in auswahlwerte(client, "verlustgrund")}
    assert codes, "Verlustgründe müssen auswählbar sein"
    p = projekt_neu(client, "Abnahme Verlust ohne Grund")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "verloren"})
    assert r.status_code == 422 and fehlercode(r) == "verlustgrund_fehlt"
    # nur Grund reicht: Mitbewerber und Vergabepreis sind 'wenn bekannt'
    r = client.patch(f"{API}/projekte/{p['id']}", json={"phase": "verloren", "verlustgrund": "preis"})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["verlustgrund"]["code"] == "preis" and v["mitbewerber"] is None and v["vergabepreis"] is None
    # jeder Grund der Liste speicherbar
    for c in codes:
        r = client.patch(f"{API}/projekte/{p['id']}", json={"verlustgrund": c})
        assert r.status_code == 200 and r.json()["verlustgrund"]["code"] == c


def test_abnahme_p07_verlust_mit_mitbewerber_und_vergabepreis(client, testnutzer):
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    r = client.post(f"{API}/auswahllisten/mitbewerber/werte", json={"bezeichnung": "Abnahme Leuchten Konkurrenz"})
    assert r.status_code == 201, r.text
    mb = r.json()["code"]
    p = projekt_neu(client, "Abnahme Verlust komplett")
    r = client.patch(
        f"{API}/projekte/{p['id']}",
        json={"phase": "verloren", "verlustgrund": "preis", "mitbewerber": mb, "vergabepreis": 98000,
              "verlust_bemerkung": "Mitbewerber 8 % billiger"},
    )
    assert r.status_code == 200, r.text
    v = r.json()
    assert (v["verlustgrund"]["code"], v["mitbewerber"]["code"], v["vergabepreis"]) == ("preis", mb, 98000.0)
    verlauf = client.get(f"{API}/projekte/{p['id']}/verlauf").json()["eintraege"]
    assert any("8 % billiger" in (e.get("text") or "") for e in verlauf)


def test_abnahme_p07_neuer_mitbewerber_ohne_doppeleintrag(client, testnutzer):
    """Verkauf nennt einen unbekannten Mitbewerber (R-03: Freigabe), zweimal derselbe Name -> eine Freigabe, ein Wert."""
    p1 = projekt_neu(client, "Abnahme Verlust A")
    p2 = projekt_neu(client, "Abnahme Verlust B")
    for p in (p1, p2):
        r = client.patch(
            f"{API}/projekte/{p['id']}",
            json={"phase": "verloren", "verlustgrund": "preis", "mitbewerber_vorschlag": "Abnahme Lichtwerk Süd"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["mitbewerber"] is None
        assert r.json()["mitbewerber_vorschlag"]["bezeichnung"] == "Abnahme Lichtwerk Süd"
    fids = {client.get(f"{API}/projekte/{p['id']}").json()["mitbewerber_vorschlag"]["freigabe_id"] for p in (p1, p2)}
    assert len(fids) == 1
    rechte_setzen(client, "TID", {"felder.verwalten": True})
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fids.pop()}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    werte = [w for w in auswahlwerte(client, "mitbewerber") if w["bezeichnung"] == "Abnahme Lichtwerk Süd"]
    assert len(werte) == 1
    for p in (p1, p2):
        d = client.get(f"{API}/projekte/{p['id']}").json()
        assert d["mitbewerber"]["code"] == werte[0]["code"] and d["mitbewerber_vorschlag"] is None
