"""Verlorene Projekte: Grund, Mitbewerber, Vergabepreis, Bemerkung; neue Mitbewerber nur über Freigabe
[P-07] [R-03] [W-04]. Nur synthetische Daten.
"""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, als_admin, benutzer_id, projekt_anlegen_api


def recht_geben(client, kuerzel: str, recht: str) -> None:
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte", json={"abweichungen": [{"recht_code": recht, "erlaubt": True}]})
    assert r.status_code == 200, r.text


def verlieren(client, projekt_id: int, **weitere):
    return client.patch(f"{API}/projekte/{projekt_id}", json={"phase": "verloren", **weitere})


def benachrichtigungen() -> list[tuple]:
    with neue_sitzung() as s:
        return s.execute(text("SELECT benutzer_id, art FROM benachrichtigung ORDER BY id")).all()


@pytest.mark.anforderung("P-07")
def test_p07_verlust_braucht_grund_dann_speicherbar(client, testnutzer):
    p = projekt_anlegen_api(client, "Verlustprojekt")
    r = verlieren(client, p["id"])
    assert r.status_code == 422 and r.json()["code"] == "verlustgrund_fehlt"
    r = verlieren(client, p["id"], verlustgrund="gibtsnicht")
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    r = verlieren(client, p["id"], verlustgrund="preis", vergabepreis=98000.5, verlust_bemerkung="  Mitbewerber war 15 % billiger  ")
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["phase"]["code"] == "verloren" and v["ist_offen"] is False
    assert v["verlustgrund"] == {"code": "preis", "bezeichnung": "Preis zu hoch"}
    assert v["vergabepreis"] == 98000.5 and v["mitbewerber"] is None
    verlauf = client.get(f"{API}/projekte/{p['id']}/verlauf").json()
    assert verlauf["gesamt"] == 1
    e = verlauf["eintraege"][0]
    assert e["projekt_id"] == p["id"] and e["betreff"] == "Projekt verloren" and e["text"] == "Mitbewerber war 15 % billiger"
    assert e["art"]["code"] == "notiz" and e["erfasst_von"]["kuerzel"] == "TVK"


@pytest.mark.anforderung("P-07")
def test_p07_bemerkung_nur_bei_verloren(client, testnutzer):
    p = projekt_anlegen_api(client, "Noch offen")
    r = client.patch(f"{API}/projekte/{p['id']}", json={"verlust_bemerkung": "zu früh"})
    assert r.status_code == 422 and r.json()["details"]["feld"] == "verlust_bemerkung"


@pytest.mark.anforderung("P-07")
@pytest.mark.anforderung("R-03")
def test_p07_r03_neuer_mitbewerber_wird_freigabe_ohne_doppelte(client, testnutzer):
    recht_geben(client, "TID", "felder.verwalten")
    a = projekt_anlegen_api(client, "Verloren A")
    b = projekt_anlegen_api(client, "Verloren B")
    r = verlieren(client, a["id"], verlustgrund="beziehung_mitbewerber", mitbewerber_vorschlag="Lichtwerk Müller")
    assert r.status_code == 200, r.text
    va = r.json()
    assert va["mitbewerber"] is None
    assert va["mitbewerber_vorschlag"]["bezeichnung"] == "Lichtwerk Müller"
    fid = va["mitbewerber_vorschlag"]["freigabe_id"]
    with neue_sitzung() as s:  # kein Auswahlwert angelegt (R-03)
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE liste = 'mitbewerber'")).scalar_one() == 0
    # gleicher Name (andere Schreibweise) beim zweiten Projekt -> keine zweite Freigabe
    r = verlieren(client, b["id"], verlustgrund="preis", mitbewerber_vorschlag="  lichtwerk  MÜLLER ")
    assert r.json()["mitbewerber_vorschlag"]["freigabe_id"] == fid
    als(client, "TID")
    offen = client.get(f"{API}/freigaben", params={"typ": "auswahlwert_anlage", "status": "offen"}).json()
    assert offen["gesamt"] == 1
    f = offen["eintraege"][0]
    assert f["erforderliches_recht"] == "felder.verwalten" and f["bezug_tabelle"] == "projekt" and f["bezug_id"] == a["id"]
    assert f["daten"] == {"liste": "mitbewerber", "bezeichnung": "Lichtwerk Müller", "ziel_spalte": "mitbewerber_id", "weitere_bezuege": [b["id"]]}
    assert (benutzer_id("TID"), "freigabe_offen") in benachrichtigungen()
    # Verkauf darf nicht entscheiden
    als(client, "TVK")
    assert client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 403
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "freigegeben" and r.json()["ergebnis_tabelle"] == "auswahlwert"
    for pid in (a["id"], b["id"]):
        p = client.get(f"{API}/projekte/{pid}").json()
        assert p["mitbewerber"]["bezeichnung"] == "Lichtwerk Müller" and p["mitbewerber_vorschlag"] is None
    with neue_sitzung() as s:
        werte = s.execute(text("SELECT id, code FROM auswahlwert WHERE liste = 'mitbewerber'")).all()
    assert len(werte) == 1 and werte[0][1] == "lichtwerk_mueller" and werte[0][0] == r.json()["ergebnis_id"]
    assert (benutzer_id("TVK"), "freigabe_entschieden") in benachrichtigungen()
    # Jetzt gibt es den Wert: gleicher Name wird direkt zugeordnet, keine Freigabe
    c = projekt_anlegen_api(client, "Verloren C")
    r = verlieren(client, c["id"], verlustgrund="preis", mitbewerber_vorschlag="LICHTWERK Müller")
    assert r.json()["mitbewerber"]["code"] == "lichtwerk_mueller" and r.json()["mitbewerber_vorschlag"] is None
    assert client.get(f"{API}/auswahllisten/mitbewerber/aehnliche", params={"text": "Lichtwerk Mül"}).json()[0]["code"] == "lichtwerk_mueller"


@pytest.mark.anforderung("P-07")
@pytest.mark.anforderung("R-03")
def test_p07_freigabe_ordnet_vorhandenen_wert_zu_und_setzt_nur_leere(client, testnutzer):
    recht_geben(client, "TGF", "felder.verwalten")
    als(client, "TGF")
    # GF hat felder.verwalten -> legt direkt an
    x = projekt_anlegen_api(client, "Direkt", kuerzel="TGF")
    r = verlieren(client, x["id"], verlustgrund="technik", mitbewerber_vorschlag="Beispiel Leuchten AG")
    vorhanden = r.json()["mitbewerber"]
    assert vorhanden["code"] == "beispiel_leuchten_ag" and r.json()["mitbewerber_vorschlag"] is None
    # Verkäufer schlägt eine Variante vor; GF ordnet den vorhandenen Wert zu
    a = projekt_anlegen_api(client, "Variante")
    r = verlieren(client, a["id"], verlustgrund="preis", mitbewerber_vorschlag="Bsp. Leuchten")
    fid = r.json()["mitbewerber_vorschlag"]["freigabe_id"]
    als(client, "TGF")
    with neue_sitzung() as s:
        wid = s.execute(text("SELECT id FROM auswahlwert WHERE liste = 'mitbewerber'")).scalar_one()
        anderer = s.execute(text("SELECT id FROM auswahlwert WHERE liste = 'verlustgrund' AND code = 'preis'")).scalar_one()
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "auswahlwert_id": anderer})
    assert r.status_code == 422 and r.json()["code"] == "auswahlwert_unbekannt"
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", "auswahlwert_id": wid})
    assert r.status_code == 200 and r.json()["ergebnis_id"] == wid
    assert client.get(f"{API}/projekte/{a['id']}").json()["mitbewerber"] == vorhanden
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE liste = 'mitbewerber'")).scalar_one() == 1


@pytest.mark.anforderung("P-07")
@pytest.mark.anforderung("R-03")
def test_p07_ohne_felder_verwalten_hinweis_an_benutzerverwaltung_und_ablehnen(client, testnutzer):
    a = projekt_anlegen_api(client, "Niemand darf")
    r = verlieren(client, a["id"], verlustgrund="preis", mitbewerber_vorschlag="Neu Licht KG")
    fid = r.json()["mitbewerber_vorschlag"]["freigabe_id"]
    zeilen = benachrichtigungen()
    assert (benutzer_id("TGF"), "recht_vergeben") in zeilen  # GF hat benutzer.verwalten
    assert not any(art == "freigabe_offen" for _, art in zeilen)
    als(client, "TGF")
    assert client.get(f"{API}/freigaben/{fid}").status_code == 404  # erst mit felder.verwalten sichtbar
    recht_geben(client, "TGF", "felder.verwalten")
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "Tippfehler"})
    assert r.status_code == 200 and r.json()["status"] == "abgelehnt"
    p = client.get(f"{API}/projekte/{a['id']}").json()
    assert p["mitbewerber"] is None and p["mitbewerber_vorschlag"] is None
    with neue_sitzung() as s:
        assert s.execute(text("SELECT count(*) FROM auswahlwert WHERE liste = 'mitbewerber'")).scalar_one() == 0


@pytest.mark.anforderung("P-07")
def test_p07_mitbewerber_und_vorschlag_nicht_gleichzeitig(client, testnutzer):
    p = projekt_anlegen_api(client, "Doppelt")
    r = verlieren(client, p["id"], verlustgrund="preis", mitbewerber="x", mitbewerber_vorschlag="y")
    assert r.status_code == 422 and r.json()["code"] == "validierung"
