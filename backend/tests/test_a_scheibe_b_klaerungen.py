"""Klärungen aus dem Frontend zu Block A, Scheibe B [A-01] [A-03] [A-04] [A-07] [R-01] [R-02].

Nur synthetische Testdaten.
"""

import pytest

from app.integrationen.mailversand import TestVersand
from tests.hilfen import API, als, recht_entziehen
from tests.hilfen_angebote import angebot_anlegen, artikel_anlegen, grunddaten, pos, positionen, sql

pytestmark = pytest.mark.anforderung("A-07")


@pytest.mark.anforderung("R-01")
def test_a07_r01_verkauf_ohne_mailing_versenden_liest_vorlagen_und_platzhalter(client, testnutzer, startvorlagen):
    recht_entziehen(client, "TVK", "mailing.versenden")   # Verkauf hat es nach Rollenvorlage ohnehin nicht
    als(client, "TVK")
    rechte = client.get(f"{API}/auth/ich").json()["rechte"]
    assert "mailing.versenden" not in rechte and "textvorlagen.verwalten" not in rechte and "angebot.bearbeiten" in rechte
    for pfad, params in (("/textvorlagen", {"art": "email"}), ("/textvorlagen", {"art": "textbaustein"}),
                         ("/textvorlagen/platzhalter", {"verwendung": "angebot"})):
        r = client.get(f"{API}{pfad}", params=params)
        assert r.status_code == 200, (pfad, r.text)


@pytest.mark.anforderung("A-03")
def test_a03_angebot_freigabe_mit_antragsteller_zeit_und_begruendung(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("Billig", 10, ek_einzel=100, vk_einzel=110)])
    assert client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "Rahmenvertrag"}).status_code == 201
    f = client.get(f"{API}/angebote/{a['id']}").json()["freigabe"]
    assert f["beantragt_von"]["kuerzel"] == "TVK" and f["beantragt_am"] and f["begruendung"] == "Rahmenvertrag"
    assert f["status"] == "offen" and f["entschieden_von"] is None and f["gilt_fuer_aktuellen_stand"] is True


def test_a07_mails_im_angebot(client, testnutzer, startvorlagen):
    TestVersand.GESENDET.clear()
    d = grunddaten(client)
    p = sql("INSERT INTO person (anrede, vorname, nachname) VALUES ('Frau', 'Maria', 'Beispiel') RETURNING id")
    bs = sql("INSERT INTO beschaeftigung (person_id, firma_id, email) VALUES (:p, :f, 'maria@kunde-beispiel.test') RETURNING id",
             p=p, f=d["firma"]["id"])
    a = angebot_anlegen(client, d["firma"]["id"], ansprechpartner_id=bs, gueltig_bis="2099-12-31")
    positionen(client, a["id"], [pos("Gut", 10, ek_einzel=100, vk_einzel=150)])
    assert client.post(f"{API}/angebote/{a['id']}/versenden", json={}).status_code == 200
    # Vorlage mit Betreff UND Text überschrieben -> textvorlage_id null (Text stammt nicht aus der Vorlage)
    r = client.post(f"{API}/angebote/{a['id']}/versenden", json={"betreff": "Eigener", "inhalt": "Eigener Text", "erneut": True})
    assert r.status_code == 200, r.text
    mails = r.json()["mails"]
    assert [set(m) for m in mails] == [{"id", "betreff", "gesendet_am", "empfaenger", "erste_oeffnung_am", "oeffnungen"}] * 2
    assert mails[0]["empfaenger"] == ["maria@kunde-beispiel.test"] and mails[0]["oeffnungen"] == 0
    vorlagen = sql("SELECT json_agg(textvorlage_id ORDER BY id) FROM email_nachricht WHERE angebot_id = :a", a=a["id"])
    assert vorlagen == [startvorlagen["email"], None]


@pytest.mark.anforderung("A-04")
def test_a04_ek_null_mit_neuem_artikel_nimmt_listen_ek(client, testnutzer):
    """Festlegung: Bei einem NEU gewählten Artikel gilt ek_einzel = null als „nicht angegeben“ – der Listen-EK des
    Artikels wird übernommen. Bei einer Position, deren Artikel gleich bleibt, löscht ek_einzel = null den EK."""
    d = grunddaten(client)
    art = artikel_anlegen("Panel 60x60", ek=84.5, gruppe="leuchten", nummer="P6060")
    a = angebot_anlegen(client, d["firma"]["id"])
    g = positionen(client, a["id"], [pos("Panel", 2, artikel_id=art, ek_einzel=None)])
    p = g["positionen"][0]
    assert p["ek_einzel"] == 84.5 and p["faktor"] == 1.45 and p["vk_einzel"] == 122.53
    g = positionen(client, a["id"], [{"id": p["id"], "text": "Panel", "menge": 2, "artikel_id": art, "ek_einzel": None, "vk_einzel": 130}])
    assert g["positionen"][0]["ek_einzel"] is None and g["positionen"][0]["vk_einzel"] == 130.0


@pytest.mark.anforderung("A-01")
def test_a01_exportprofil_tab_punkt_und_spalten_ersetzen(client, testnutzer):
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json={"name": "Tab", "trennzeichen": "\t", "dezimaltrenner": ".", "spalten": [
        {"ueberschrift": "A", "quelle": "position.text"}, {"ueberschrift": "B", "quelle": "position.menge", "format": "zahl:1"}]})
    assert r.status_code == 201 and r.json()["trennzeichen"] == "\t" and r.json()["dezimaltrenner"] == "."
    pid = r.json()["id"]
    for falsch in ({"dezimaltrenner": ";"}, {"trennzeichen": "Tab"}, {"trennzeichen": "\\t"}):
        assert client.patch(f"{API}/lexware-exportprofile/{pid}", json=falsch).status_code == 422, falsch
    r = client.patch(f"{API}/lexware-exportprofile/{pid}", json={"spalten": [{"ueberschrift": "Nur", "quelle": "position.pos_nr"}]})
    assert r.status_code == 200 and r.json()["spalten"] == [{"ueberschrift": "Nur", "quelle": "position.pos_nr", "format": "text"}]
    # Export mit Tab und Punkt
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], kuerzel="TGF")
    positionen(client, a["id"], [pos("X", 1.5, einheit="m", ek_einzel=10, vk_einzel=20)])
    client.patch(f"{API}/lexware-exportprofile/{pid}", json={"spalten": [
        {"ueberschrift": "A", "quelle": "position.text"}, {"ueberschrift": "B", "quelle": "position.menge", "format": "zahl:1"}]})
    r = client.post(f"{API}/angebote/{a['id']}/export", json={"profil_id": pid})
    assert r.status_code == 200 and r.content.decode("cp1252").split("\r\n")[:2] == ["A\tB", "X\t1.5"]
