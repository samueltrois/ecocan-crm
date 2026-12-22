"""Textvorlagen und Textbausteine [A-07] [A-08] [K-19] [R-01] [T-06] (Architektur 12.1, 12.12).

Nur synthetische Testdaten.
"""

import pytest

from tests.hilfen import API, als, recht_entziehen
from tests.hilfen_angebote import angebot_anlegen, grunddaten, sql

pytestmark = pytest.mark.anforderung("A-07")


def test_a07_startvorlagen_aus_0005_sind_standard(client, testnutzer, startvorlagen):
    als(client, "TVK")   # Verkauf: angebot.bearbeiten, kein mailing.versenden -> darf lesen
    r = client.get(f"{API}/textvorlagen")
    assert r.status_code == 200, r.text
    je_art = {t["art"]: t for t in r.json()}
    assert je_art["email"]["name"] == "Angebot" and je_art["email"]["ist_standard"] is True
    assert je_art["nachfass"]["name"] == "Nachfass" and je_art["nachfass"]["ist_standard"] is True
    assert "{{angebot.annahme_link}}" in je_art["email"]["inhalt"]


@pytest.mark.anforderung("R-01")
def test_a07_r01_schreiben_nur_mit_textvorlagen_verwalten(client, testnutzer):
    neu = {"art": "textbaustein", "name": "Einleitung Halle", "inhalt": "{{briefanrede}}, gern bieten wir an:"}
    als(client, "TVK")   # angebot.bearbeiten reicht nur zum Lesen
    assert client.get(f"{API}/textvorlagen").status_code == 200
    assert client.post(f"{API}/textvorlagen", json=neu).status_code == 403
    als(client, "TEA")   # weder Lesen noch Schreiben
    assert client.get(f"{API}/textvorlagen").status_code == 403
    als(client, "TID")   # Innendienst: textvorlagen.verwalten (0005)
    r = client.post(f"{API}/textvorlagen", json=neu)
    assert r.status_code == 201, r.text
    # mailing.versenden allein erlaubt nur noch das Lesen (12.1)
    recht_entziehen(client, "TID", "textvorlagen.verwalten")
    als(client, "TID")
    assert client.get(f"{API}/textvorlagen").status_code == 200
    assert client.post(f"{API}/textvorlagen", json={**neu, "name": "Zweite"}).status_code == 403
    assert client.patch(f"{API}/textvorlagen/{r.json()['id']}", json={"name": "Neu"}).status_code == 403


def test_a07_platzhalter_je_art_beim_speichern(client, testnutzer):
    als(client, "TID")
    # email: Vereinigung aus Mailing- und Angebots-Platzhaltern
    r = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Mix", "inhalt": "{{angebot.nummer}} {{abmelde_link}}"})
    assert r.status_code == 201, r.text
    # textbaustein/nachfass: nur Angebot (kein Abmelde-Link)
    r = client.post(f"{API}/textvorlagen", json={"art": "textbaustein", "name": "B", "inhalt": "x {{abmelde_link}}"})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"
    assert r.json()["details"]["platzhalter"] == ["abmelde_link"]
    r = client.post(f"{API}/textvorlagen", json={"art": "nachfass", "name": "N", "betreff": "{{kunde.geheim}}", "inhalt": "x"})
    assert r.status_code == 422 and r.json()["details"]["platzhalter"] == ["kunde.geheim"]
    r = client.post(f"{API}/textvorlagen", json={"art": "nachfass", "name": "N", "inhalt": "{{verkaeufer.name}} {{projekt.name}}"})
    assert r.status_code == 201, r.text
    # PATCH prüft ebenso
    r = client.patch(f"{API}/textvorlagen/{r.json()['id']}", json={"inhalt": "{{firma.uid}}"})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"


@pytest.mark.anforderung("K-19")
def test_a07_k19_mailing_mit_angebots_platzhalter_wird_abgelehnt(client, testnutzer):
    als(client, "TID")
    t = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Angebot2", "betreff": "{{angebot.nummer}}",
                                                 "inhalt": "{{briefanrede}}"}).json()
    r = client.post(f"{API}/mailings", json={"name": "M", "textvorlage_id": t["id"], "zielgruppe": {}})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"
    assert r.json()["details"]["platzhalter"] == ["angebot.nummer"]


def test_a07_platzhalter_liste_je_verwendung(client, testnutzer):
    als(client, "TVK")
    angebot = client.get(f"{API}/textvorlagen/platzhalter", params={"verwendung": "angebot"}).json()
    mailing = client.get(f"{API}/textvorlagen/platzhalter", params={"verwendung": "mailing"}).json()
    assert {"angebot.annahme_link", "angebot.summe_netto", "verkaeufer.email", "projekt.name", "briefanrede"} <= set(angebot)
    assert "abmelde_link" not in angebot and "abmelde_link" in mailing and "angebot.nummer" not in mailing


def test_a07_ist_standard_nur_einmal_je_art_und_sprache(client, testnutzer, startvorlagen):
    als(client, "TID")
    r = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Angebot kurz", "inhalt": "{{angebot.annahme_link}}",
                                                 "ist_standard": True})
    assert r.status_code == 201, r.text
    neu = r.json()["id"]
    standard = [t for t in client.get(f"{API}/textvorlagen", params={"art": "email"}).json() if t["ist_standard"]]
    assert [t["id"] for t in standard] == [neu]
    # zurück auf die Startvorlage per PATCH
    r = client.patch(f"{API}/textvorlagen/{startvorlagen['email']}", json={"ist_standard": True})
    assert r.status_code == 200 and r.json()["ist_standard"] is True
    standard = [t["id"] for t in client.get(f"{API}/textvorlagen", params={"art": "email"}).json() if t["ist_standard"]]
    assert standard == [startvorlagen["email"]]
    # italienische Vorlage darf eigener Standard sein
    r = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Offerta", "inhalt": "x", "sprache": "it", "ist_standard": True})
    assert r.status_code == 201 and r.json()["ist_standard"] is True
    # inaktiv ist nie Standard
    r = client.patch(f"{API}/textvorlagen/{neu}", json={"aktiv": False, "ist_standard": True})
    assert r.status_code == 200 and r.json()["ist_standard"] is False and r.json()["aktiv"] is False
    assert neu not in [t["id"] for t in client.get(f"{API}/textvorlagen").json()]
    assert neu in [t["id"] for t in client.get(f"{API}/textvorlagen", params={"aktiv": False}).json()]


def test_a07_name_doppelt_ist_409_und_404(client, testnutzer):
    als(client, "TID")
    neu = {"art": "textbaustein", "name": "Schluss", "inhalt": "Mit freundlichen Grüßen"}
    assert client.post(f"{API}/textvorlagen", json=neu).status_code == 201
    r = client.post(f"{API}/textvorlagen", json=neu)
    assert r.status_code == 409 and r.json()["code"] == "name_doppelt"
    assert client.post(f"{API}/textvorlagen", json={**neu, "art": "email"}).status_code == 201   # andere art: erlaubt
    assert client.patch(f"{API}/textvorlagen/999999", json={"name": "x"}).status_code == 404


@pytest.mark.anforderung("T-06")
def test_a07_t06_aenderung_einer_vorlage_wird_protokolliert(client, testnutzer):
    als(client, "TID")
    t = client.post(f"{API}/textvorlagen", json={"art": "textbaustein", "name": "P", "inhalt": "alt"}).json()
    client.patch(f"{API}/textvorlagen/{t['id']}", json={"inhalt": "neu"})
    n = sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'textvorlage' AND datensatz_id = :i AND aktion = 'UPDATE' "
            "AND neu->>'inhalt' = 'neu' AND kanal = 'web'", i=str(t["id"]))
    assert n == 1


def test_a07_einleitung_und_schlusstext_mit_angebots_platzhaltern(client, testnutzer):
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"], einleitung="{{briefanrede}}, zu {{projekt.name}}:", schlusstext="{{verkaeufer.name}}")
    assert a["einleitung"].startswith("{{briefanrede}}")   # ersetzt erst beim Versand (12.12)
    r = client.post(f"{API}/angebote", json={"firma_id": d["firma"]["id"], "vertriebsweg": "direkt", "einleitung": "{{abmelde_link}}"})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"
    r = client.patch(f"{API}/angebote/{a['id']}", json={"schlusstext": "{{person.geburtstag}}"})
    assert r.status_code == 422 and r.json()["code"] == "platzhalter_unbekannt"
    # Textbaustein wird als Text eingefügt (keine Verknüpfung): PATCH mit dem Inhalt
    r = client.patch(f"{API}/angebote/{a['id']}", json={"schlusstext": "Gültig bis {{angebot.gueltig_bis}}."})
    assert r.status_code == 200 and r.json()["schlusstext"] == "Gültig bis {{angebot.gueltig_bis}}."
