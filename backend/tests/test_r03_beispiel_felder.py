"""Beispiel-Felder aus seed_test [R-03] (docs/architektur.md 14.12). Nur ausgedachte Namen."""

import pytest

from app.seed_test import beispiel_felder_anlegen
from tests.hilfen import API, als, firma_anlegen


@pytest.mark.anforderung("R-03")
def test_r03_beispiel_felder_firma_und_projekt(client, testnutzer):
    assert beispiel_felder_anlegen() == ["auswahlliste:messe_kontakt", "firma.messe_kontakt", "projekt.foerderantrag_bis"]
    assert beispiel_felder_anlegen() == []  # idempotent
    als(client, "TVK")
    felder = {(f["objekt"], f["code"]): f for f in client.get(f"{API}/felddefinitionen").json()}
    assert felder[("firma", "messe_kontakt")]["datentyp"] == "auswahl"
    assert felder[("projekt", "foerderantrag_bis")]["datentyp"] == "datum"
    firma = firma_anlegen(client, "Beispielfeld Leuchten GmbH")
    r = client.patch(f"{API}/firmen/{firma['id']}", json={"zusatzfelder": {"messe_kontakt": "lichtforum_sued"}})
    assert r.status_code == 200 and r.json()["zusatzfelder"] == {"messe_kontakt": "lichtforum_sued"}, r.text
