"""Mindestmarge: darunter braucht ein Angebot eine Freigabe der Geschäftsführung [A-03] [R-02] [T-06]
(Architektur 12.4, 12.5, 12.6, 12.10).

Versand und Export kommen in Scheibe B. Die Sperre wird hier dort geprüft, wo sie wirkt: in der Datenbank
(Trigger angebot_regeln_trg). Nur synthetische Testdaten.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import neue_sitzung
from tests.hilfen import API, als, benutzer_id, firma_anlegen, recht_entziehen
from tests.hilfen_angebote import angebot_anlegen, als_versendet, ek_schluessel_in, grunddaten, pos, positionen, sql

pytestmark = pytest.mark.anforderung("A-03")


def _versand_scheitert(angebot_id: int) -> None:
    with pytest.raises(IntegrityError, match="Mindestmarge"):
        als_versendet(angebot_id)


def _kalk(client, angebot_id: int) -> dict:
    return client.get(f"{API}/angebote/{angebot_id}").json()["kalkulation"]


def test_a03_unter_20_prozent_versand_gesperrt_in_der_datenbank(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=119)])   # 15,97 %
    k = _kalk(client, a["id"])
    assert (k["marge_pct"], k["unter_mindestmarge"], k["gruende"], k["mindestmarge_pct"]) == (15.97, True, ["marge_zu_niedrig"], 20.0)
    _versand_scheitert(a["id"])
    with pytest.raises(IntegrityError, match="Mindestmarge"):   # auch das erste Setzen von exportiert_am
        sql("UPDATE angebot SET exportiert_am = now() WHERE id = :a", a=a["id"])
    # genau an der Grenze ist ok
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=125)])
    assert _kalk(client, a["id"])["gruende"] == []
    als_versendet(a["id"])
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "versendet"


@pytest.mark.parametrize("fall, liste, grund", [
    ("pflicht_ohne_ek", [pos("A", 1, ek_einzel=10, vk_einzel=100), pos("B", 1, vk_einzel=1000)], "ek_fehlt"),
    ("option_ohne_ek", [pos("A", 1, ek_einzel=10, vk_einzel=100), pos("B", 1, vk_einzel=1000, ist_optional=True)], "ek_fehlt"),
    ("keine_pflichtposition", [pos("A", 1, ek_einzel=10, vk_einzel=100, ist_optional=True)], "keine_positionen"),
    ("keine_positionen", [], "keine_positionen"),
    ("option_mit_verlust", [pos("A", 10, ek_einzel=10, vk_einzel=100), pos("B", 1, ek_einzel=100, vk_einzel=90, ist_optional=True)],
     "option_unter_mindestmarge"),
    ("option_gratis", [pos("A", 10, ek_einzel=10, vk_einzel=100), pos("B", 1, ek_einzel=5, vk_einzel=0, ist_optional=True)],
     "option_unter_mindestmarge"),
])
def test_a03_fallen_erzwingen_eine_freigabe(client, testnutzer, fall, liste, grund):
    """Fehlender EK darf die Marge nicht schönrechnen; ohne Pflichtposition und bei einer Option mit
    Verlust ist eine Freigabe nötig, auch wenn die Summe gut aussieht (12.4)."""
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], liste)
    k = _kalk(client, a["id"])
    assert grund in k["gruende"] and k["unter_mindestmarge"] is True, k
    _versand_scheitert(a["id"])


def test_a03_optionen_zaehlen_nicht_in_die_summe(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("A", 2, ek_einzel=50, vk_einzel=100), pos("Option", 1, ek_einzel=60, vk_einzel=100, ist_optional=True)])
    k = _kalk(client, a["id"])
    assert (k["vk_netto"], k["ek_netto"], k["vk_optional"], k["marge_pct"], k["min_marge_pct_optional"]) == (200.0, 100.0, 100.0, 50.0, 40.0)
    assert k["gruende"] == [] and k["anzahl_pflicht"] == 1


def test_a03_ohne_mindestmarge_braucht_jedes_angebot_eine_freigabe(client, testnutzer):
    d = grunddaten(client)
    als(client, "TGF")
    r = client.patch(f"{API}/einstellungen/mindestmarge_pct", json={"wert": None})
    assert r.status_code == 422 and r.json()["code"] == "wert_pflicht"
    assert client.patch(f"{API}/einstellungen/mindestmarge_pct", json={"wert": -1}).status_code == 422
    assert client.patch(f"{API}/einstellungen/mindestmarge_pct", json={"wert": 101}).status_code == 422
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=1, ek_einzel=10, vk_einzel=100)])
    sql("UPDATE einstellung SET wert = NULL WHERE schluessel = 'mindestmarge_pct'")   # fail closed (12.4)
    assert "mindestmarge_fehlt" in _kalk(client, a["id"])["gruende"]
    _versand_scheitert(a["id"])


def test_a03_freigabe_anfordern_entscheiden_versand_ok(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "Großkunde"})
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["typ"] == "mindestmarge" and f["erforderliches_recht"] == "angebot.marge_freigeben" and f["status"] == "offen"
    assert f["daten"]["gruende"] == ["marge_zu_niedrig"] and f["daten"]["marge_pct"] == 9.09 and len(f["daten"]["stand"]) == 64
    assert f["bezug"] == {"tabelle": "angebot", "id": a["id"], "nummer": a["nummer"], "firma": {"id": d["firma"]["id"], "name": "Angebot Kunde GmbH"}}
    assert client.get(f"{API}/angebote/{a['id']}").json()["status"] == "freigabe_noetig"
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={})
    assert r.status_code == 409 and r.json()["code"] == "freigabe_offen" and r.json()["details"]["freigabe_id"] == f["id"]
    with pytest.raises(IntegrityError, match="freigabe_noetig -> versendet ist nicht erlaubt"):
        als_versendet(a["id"])
    # Verkauf darf nicht entscheiden; die GF wird benachrichtigt
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code in (403, 404)
    assert sql("SELECT count(*) FROM benachrichtigung WHERE art = 'freigabe_offen' AND benutzer_id = :b", b=benutzer_id("TGF")) == 1
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben", "kommentar": "ok für Rahmenvertrag"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "freigegeben"
    sicht = client.get(f"{API}/angebote/{a['id']}").json()
    assert sicht["status"] == "freigegeben" and sicht["freigabe"]["gilt_fuer_aktuellen_stand"] is True
    assert sicht["freigabe"]["entschieden_von"]["kuerzel"] == "TGF"
    assert sql("SELECT count(*) FROM benachrichtigung WHERE art = 'freigabe_entschieden' AND benutzer_id = :b", b=benutzer_id("TVK")) == 1
    als_versendet(a["id"])
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "versendet"


def test_a03_aenderung_nach_freigabe_macht_sie_wirkungslos(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    ps = positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])["positionen"]
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    als(client, "TVK")
    # nur die Menge ändert sich -> Stand anders -> zurück auf entwurf, alte Freigabe bleibt als Nachweis
    r = positionen(client, a["id"], [{"id": ps[0]["id"], "text": ps[0]["text"], "menge": 11, "ek_einzel": 100, "vk_einzel": 110}])
    assert r["status"] == "entwurf"
    assert r["freigabe"]["status"] == "freigegeben" and r["freigabe"]["gilt_fuer_aktuellen_stand"] is False
    _versand_scheitert(a["id"])
    # zurück zum alten Stand macht die Freigabe wieder passend (Bindung an den Inhalt, nicht an die Zeit)
    positionen(client, a["id"], [{"id": ps[0]["id"], "text": ps[0]["text"], "menge": 10, "ek_einzel": 100, "vk_einzel": 110}])
    assert client.get(f"{API}/angebote/{a['id']}").json()["freigabe"]["gilt_fuer_aktuellen_stand"] is True


def test_a03_aenderung_bei_offener_freigabe_zieht_sie_zurueck(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    r = positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=111)])
    assert r["status"] == "entwurf" and r["freigabe"]["status"] == "zurueckgezogen"
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 409 and r.json()["code"] == "freigabe_entschieden"
    # auch ein Wechsel des Vertriebswegs setzt zurück (12.5)
    als(client, "TVK")
    f2 = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    r = client.patch(f"{API}/angebote/{a['id']}", json={"vertriebsweg": "elektriker"})
    assert r.status_code == 200 and r.json()["status"] == "entwurf"
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f2["id"]) == "zurueckgezogen"


def test_a03_veralteter_stand_beim_entscheiden_ergibt_409(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    sql("UPDATE freigabe SET daten = jsonb_set(daten, '{stand}', '\"alt\"') WHERE id = :f", f=f["id"])
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 409 and r.json()["code"] == "freigabe_veraltet"
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f["id"]) == "zurueckgezogen"
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "freigabe_noetig"


def test_a03_ablehnen_setzt_auf_entwurf(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "Preis anheben"})
    assert r.status_code == 200 and r.json()["status"] == "abgelehnt"
    assert sql("SELECT status FROM angebot WHERE id = :a", a=a["id"]) == "entwurf"
    _versand_scheitert(a["id"])


def test_a03_selbstfreigabe_der_gf_bleibt_als_nachweis(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], kuerzel="TGF")
    positionen(client, a["id"], [pos(menge=1, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    assert client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    assert sql("SELECT beantragt_von = entschieden_von FROM freigabe WHERE id = :f", f=f["id"]) is True
    als_versendet(a["id"])


def test_a03_keine_freigabe_noetig_nur_mit_ek_recht(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=1, ek_einzel=100, vk_einzel=200)])
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={})
    assert r.status_code == 409 and r.json()["code"] == "keine_freigabe_noetig"
    # ohne preise.ek_sehen wird IMMER angelegt (kein Margen-Orakel, 12.10)
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={})
    assert r.status_code == 201, r.text
    assert r.json()["daten"] == {"angebot_nummer": a["nummer"], "begruendung": None}
    als(client, "TGF")
    gf = client.get(f"{API}/freigaben/{r.json()['id']}").json()
    assert gf["daten"]["gruende"] == [] and gf["daten"]["marge_pct"] == 50.0


@pytest.mark.anforderung("R-02")
def test_a03_r02_ohne_ek_recht_keine_marge_und_keine_gruende_irgendwo(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110), pos("Option", 1, ek_einzel=5, vk_einzel=6, ist_optional=True)])
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    antworten = [client.get(f"{API}/angebote/{a['id']}").json(), client.get(f"{API}/angebote").json()]
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={})
    antworten += [f.json(), client.get(f"{API}/freigaben").json(), client.get(f"{API}/freigaben/{f.json()['id']}").json(),
                  client.get(f"{API}/angebote/{a['id']}").json()]
    for antwort in antworten:
        assert ek_schluessel_in(antwort) == [], antwort
    # [R-02] §14.13 E2: anzahl_ohne_ek fehlt ohne Recht
    assert antworten[0]["kalkulation"] == {"vk_netto": 1100.0, "vk_optional": 6.0, "anzahl_pflicht": 1}


@pytest.mark.anforderung("R-02")
def test_a03_r02_freigabe_fremder_firma_unsichtbar(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    recht_entziehen(client, "TGF", "firma.lesen_alle")
    als(client, "TGF")
    assert client.get(f"{API}/freigaben").json()["gesamt"] == 0
    assert client.get(f"{API}/freigaben/{f['id']}").status_code == 404
    assert client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 404


def test_a03_datenbank_status_und_firma_nicht_gleichzeitig(client, testnutzer):
    d = grunddaten(client)
    andere = firma_anlegen(client, "Andere Firma GmbH")
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=1, ek_einzel=100, vk_einzel=200)])
    with neue_sitzung(kanal="web") as s:
        with pytest.raises(IntegrityError, match="nicht in derselben Änderung"):
            s.execute(text("UPDATE angebot SET status = 'storniert', firma_id = :f WHERE id = :a"), {"f": andere["id"], "a": a["id"]})
        s.rollback()
        with pytest.raises(IntegrityError, match="nicht erlaubt"):   # entwurf -> freigegeben nur über eine Freigabe
            s.execute(text("UPDATE angebot SET status = 'freigegeben' WHERE id = :a"), {"a": a["id"]})


@pytest.mark.anforderung("T-06")
def test_a03_t06_freigabe_und_entscheidung_im_protokoll(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"})
    with neue_sitzung() as s:
        aktionen = s.execute(text("SELECT aktion, benutzer_id, neu ->> 'status' FROM aenderungsprotokoll WHERE tabelle = 'freigabe' "
                                  "ORDER BY id")).all()
    assert aktionen == [("INSERT", benutzer_id("TVK"), "offen"), ("UPDATE", benutzer_id("TGF"), "freigegeben")]


def test_a03_begruendung_des_antrags_kommt_bei_der_gf_an(client, testnutzer):
    """Vertragslücke 2: Der Kommentar beim Anfordern steht als daten.begruendung in der Freigabe;
    freigabe.kommentar bleibt der Kommentar zur Entscheidung."""
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos(menge=10, ek_einzel=100, vk_einzel=110)])
    recht_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": " Rahmenvertrag Großkunde "}).json()
    assert f["daten"] == {"angebot_nummer": a["nummer"], "begruendung": "Rahmenvertrag Großkunde"} and f["kommentar"] is None
    als(client, "TGF")
    liste = client.get(f"{API}/freigaben", params={"typ": "mindestmarge"}).json()["eintraege"]
    assert liste[0]["daten"]["begruendung"] == "Rahmenvertrag Großkunde" and liste[0]["daten"]["gruende"] == ["marge_zu_niedrig"]
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben", "kommentar": "einmalig"})
    assert r.json()["kommentar"] == "einmalig" and r.json()["daten"]["begruendung"] == "Rahmenvertrag Großkunde"
