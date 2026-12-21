"""Firmenvorschläge und Freigaben [K-04] mit denselben Prüfungen wie die Direktanlage [K-02] [K-03]."""

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, firma_daten


def vorschlagen(client, name: str, kuerzel: str = "TVK", **weitere) -> dict:
    als(client, kuerzel)
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten(name, **weitere))
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.anforderung("K-04")
def test_k04_verkauf_schlaegt_vor_innendienst_gibt_frei(client, testnutzer):
    v = vorschlagen(client, "Vorschlag Leuchten GmbH", uid="ATU 765 43210", typen=["interessent"])
    assert v["typ"] == "firma_anlage" and v["status"] == "offen"
    assert v["erforderliches_recht"] == "firma.anlegen"
    assert v["daten"]["uid"] == "ATU76543210"
    assert v["beantragt_von"]["kuerzel"] == "TVK"
    # noch keine Firma angelegt
    assert client.get(f"{API}/firmen", params={"suche": "Vorschlag"}).json()["gesamt"] == 0
    # Antragsteller sieht seinen Vorschlag, darf aber nicht entscheiden
    assert [f["id"] for f in client.get(f"{API}/freigaben", params={"status": "offen"}).json()["eintraege"]] == [v["id"]]
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 403 and r.json()["details"] == {"recht": "firma.anlegen"}

    als(client, "TID")
    offen = client.get(f"{API}/freigaben", params={"status": "offen"}).json()
    assert offen["gesamt"] == 1
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben", "kommentar": "passt"})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["status"] == "freigegeben" and f["ergebnis_tabelle"] == "firma"
    assert f["entschieden_von"]["kuerzel"] == "TID" and f["entschieden_am"]
    firma = client.get(f"{API}/firmen/{f['ergebnis_id']}").json()
    assert firma["name"] == "Vorschlag Leuchten GmbH" and firma["uid"] == "ATU76543210"
    assert firma["erstellt_von"] == benutzer_id("TID")
    assert [t["code"] for t in firma["typen"]] == ["interessent"]
    # nicht ein zweites Mal entscheidbar
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 409 and r.json()["code"] == "freigabe_entschieden"
    assert client.get(f"{API}/freigaben", params={"status": "offen"}).json()["gesamt"] == 0
    # Benachrichtigungen: Entscheider beim Einreichen, Antragsteller nach der Entscheidung
    with neue_sitzung() as s:
        zeilen = s.execute(text("SELECT benutzer_id, art FROM benachrichtigung ORDER BY id")).all()
    assert (benutzer_id("TID"), "freigabe_offen") in zeilen
    assert (benutzer_id("TVK"), "freigabe_entschieden") in zeilen


@pytest.mark.anforderung("K-04")
def test_k04_vorschlag_nur_mit_recht_firma_vorschlagen(client, testnutzer):
    from tests.hilfen import recht_entziehen

    recht_entziehen(client, "TEA", "firma.vorschlagen")
    als(client, "TEA")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Ohne Recht"))
    assert r.status_code == 403 and r.json()["details"] == {"recht": "firma.vorschlagen"}


@pytest.mark.anforderung("K-04")
def test_k04_ablehnen_legt_keine_firma_an(client, testnutzer):
    v = vorschlagen(client, "Abgelehnte Firma")
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "gibt es schon"})
    assert r.status_code == 200
    assert r.json()["status"] == "abgelehnt" and r.json()["ergebnis_id"] is None
    assert r.json()["kommentar"] == "gibt es schon"
    assert client.get(f"{API}/firmen").json()["gesamt"] == 0


@pytest.mark.anforderung("K-04")
@pytest.mark.anforderung("K-02")
def test_k04_k02_vorschlag_mit_vorhandener_uid_sofort_409(client, testnutzer):
    firma_anlegen(client, "Bestehende Uid", uid="ATU12121212")
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Neuer Name", uid="atu 1212 1212", aehnliche_bestaetigt=True))
    assert r.status_code == 409 and r.json()["code"] == "dublette_uid"


@pytest.mark.anforderung("K-04")
@pytest.mark.anforderung("K-02")
def test_k04_k02_freigabe_prueft_dubletten_erneut(client, testnutzer):
    v = vorschlagen(client, "Spaeter Doppelt", firmenbuchnummer="FN 4711 x")
    # inzwischen legt der Innendienst dieselbe Firma direkt an
    firma_anlegen(client, "Ganz anderer Name", firmenbuchnummer="4711X")
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 409 and r.json()["code"] == "dublette_firmenbuchnummer"
    # Freigabe bleibt offen, keine zweite Firma
    assert client.get(f"{API}/freigaben/{v['id']}").json()["status"] == "offen"
    assert client.get(f"{API}/firmen").json()["gesamt"] == 1


@pytest.mark.anforderung("K-04")
@pytest.mark.anforderung("K-03")
def test_k04_k03_freigabe_verlangt_bestaetigung_bei_aehnlichen(client, testnutzer):
    v = vorschlagen(client, "Alpenblick Bau")
    firma_anlegen(client, "Alpenblick Bau GmbH")
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 409 and r.json()["code"] == "aehnliche_firmen"
    assert client.get(f"{API}/freigaben/{v['id']}").json()["status"] == "offen"
    r = client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "freigeben", "aehnliche_bestaetigt": True})
    assert r.status_code == 200
    firma = client.get(f"{API}/firmen/{r.json()['ergebnis_id']}").json()
    assert firma["aehnliche_bestaetigt_von"] == benutzer_id("TID")


@pytest.mark.anforderung("K-04")
@pytest.mark.anforderung("K-03")
def test_k04_k03_vorschlag_mit_aehnlichen_braucht_bestaetigung(client, testnutzer):
    firma_anlegen(client, "Sonnenschein Elektro GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Sonnenschein Elektro OG"))
    assert r.status_code == 409 and r.json()["code"] == "aehnliche_firmen"
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Sonnenschein Elektro OG", aehnliche_bestaetigt=True))
    assert r.status_code == 201


@pytest.mark.anforderung("K-04")
def test_k04_gleicher_vorschlag_nicht_zweimal_offen(client, testnutzer):
    v = vorschlagen(client, "Doppelvorschlag GmbH")
    als(client, "TEA")
    r = client.post(f"{API}/firmenvorschlaege", json=firma_daten("Doppelvorschlag KG"))
    assert r.status_code == 409 and r.json()["code"] == "vorschlag_vorhanden"
    assert r.json()["details"]["freigabe_id"] == v["id"]


@pytest.mark.anforderung("K-04")
def test_k04_fremde_freigaben_nicht_sichtbar(client, testnutzer):
    v = vorschlagen(client, "Sichtbarkeit Vorschlag", kuerzel="TVK")
    als(client, "TEA")  # weder Antragsteller noch Entscheider
    assert client.get(f"{API}/freigaben").json()["gesamt"] == 0
    assert client.get(f"{API}/freigaben/{v['id']}").status_code == 404
    assert client.post(f"{API}/freigaben/{v['id']}/entscheiden", json={"entscheidung": "ablehnen"}).status_code == 404
