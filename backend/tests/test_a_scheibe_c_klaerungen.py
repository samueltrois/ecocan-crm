"""Klärungen aus dem Frontend zu Block A, Scheibe C [A-06] [A-08] (Vertrag „Ergänzungen aus Block A, Scheibe C“).

Nur synthetische Testdaten.
"""

import pytest

from app.integrationen.mailversand import TestVersand
from app.worker.jobs import nachfass_versenden
from tests.hilfen import API, als, tag
from tests.hilfen_angebote import angebot_anlegen, sql
from tests.test_a06_lieferanten_pdf import _aufbau, _entscheiden, _hochladen
from tests.test_a08_nachfass import tag as stichtag
from tests.test_a08_oeffnung_annahme import versendet


@pytest.fixture(autouse=True)
def postausgang():
    TestVersand.GESENDET.clear()
    yield


def _grund(client, aid):
    als(client, "TVK")
    return client.get(f"{API}/angebote/{aid}").json()["nachfass"]["gestoppt_grund"]


# ---------------------------------------------------------------- 1. gestoppt_grund [A-08]


@pytest.mark.anforderung("A-08")
def test_a08_nachfass_gestoppt_grund_unterscheidet_hand_und_fehler(client, testnutzer, startvorlagen):
    a = versendet(client)
    assert _grund(client, a["id"]) is None                                    # Nachfass geplant
    assert client.post(f"{API}/angebote/{a['id']}/nachfass-stoppen").status_code == 200
    assert _grund(client, a["id"]) == "von_hand"
    assert client.post(f"{API}/angebote/{a['id']}/nachfass-fortsetzen").status_code == 200
    assert _grund(client, a["id"]) is None
    # kein Versand möglich (anonymisiert): keine_email
    sql("UPDATE person SET anonymisiert_am = now() WHERE id = (SELECT person_id FROM beschaeftigung WHERE id = :b)",
        b=a["ansprechpartner"]["id"])
    assert nachfass_versenden(stichtag(7))["fehler_empfaenger"] == 1
    assert _grund(client, a["id"]) == "keine_email"
    # danach von Hand fortgesetzt und wieder gestoppt: das jüngere Ereignis zählt
    client.post(f"{API}/angebote/{a['id']}/nachfass-fortsetzen")
    client.post(f"{API}/angebote/{a['id']}/nachfass-stoppen")
    assert _grund(client, a["id"]) == "von_hand"


@pytest.mark.anforderung("A-08")
def test_a08_nachfass_gestoppt_grund_abgelaufen(client, testnutzer, startvorlagen):
    a = versendet(client)
    sql("UPDATE angebot SET gueltig_bis = current_date + 3 WHERE id = :a", a=a["id"])
    assert nachfass_versenden(stichtag(7))["abgelaufen"] == 1
    assert _grund(client, a["id"]) == "abgelaufen"
    d = angebot_anlegen(client, a["firma"]["id"])                              # vor dem Versand: null
    assert d["nachfass"]["gestoppt_grund"] is None


@pytest.mark.anforderung("A-08")
@pytest.mark.parametrize("status", ["angenommen", "abgelehnt", "storniert"])
def test_a08_nachfass_gestoppt_grund_aus_status(client, testnutzer, startvorlagen, status):
    a = versendet(client)
    if status == "angenommen":
        client.cookies.clear()
        assert client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True}).status_code == 200
    else:
        sql("UPDATE angebot SET status = :s WHERE id = :a", s=status, a=a["id"])
    assert _grund(client, a["id"]) == status


# ---------------------------------------------------------------- 4., 8., 9. Annahme [A-08]


@pytest.mark.anforderung("A-08")
def test_a08_annahme_bemerkung_benachrichtigung_bezug_und_projekt_auf_auftrag(client, testnutzer, startvorlagen):
    a = versendet(client, mit_projekt=True)
    client.cookies.clear()
    r = client.post(f"{API}/annahme/{a['token']}", json={"name": "Maria Beispiel", "bestaetigt": True, "bemerkung": "mit Option 2"})
    assert r.status_code == 200
    als(client, "TVK")
    assert client.get(f"{API}/angebote/{a['id']}").json()["annahme"]["bemerkung"] == "mit Option 2"
    # Benachrichtigung an den Projektverantwortlichen: bezug angebot und projekt_id für „Projekt auf Auftrag setzen“
    als(client, "TID")
    n = [x for x in client.get(f"{API}/benachrichtigungen").json()["eintraege"] if x["art"] == "angebot_angenommen"]
    assert len(n) == 1
    assert n[0]["bezug_tabelle"] == "angebot" and n[0]["bezug_id"] == a["id"] and n[0]["projekt_id"] == a["projekt"]["id"]
    # die Aktion ist PATCH /projekte/{id} (P-03/P-08: Wiedervorlage und Verantwortlicher), die Phase ändert sich nicht von selbst
    assert sql("SELECT w.code FROM projekt p JOIN auswahlwert w ON w.id = p.phase_id WHERE p.id = :p", p=a["projekt"]["id"]) == "anfrage"
    als(client, "TVK")
    r = client.patch(f"{API}/projekte/{a['projekt']['id']}", json={"phase": "auftrag", "wiedervorlage_am": tag(3)})
    assert r.status_code == 200, r.text
    # alle angebot_*-Benachrichtigungen haben bezug_tabelle = angebot
    assert sql("SELECT count(*) FROM benachrichtigung WHERE art LIKE 'angebot\\_%' AND bezug_tabelle IS DISTINCT FROM 'angebot'") == 0


# ---------------------------------------------------------------- 2., 5., 6., 7. KI-Freigabe [A-06]


@pytest.mark.anforderung("A-06")
def test_a06_freigaben_filter_nach_bezug_und_pdf_vorhanden_details(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    andere = angebot_anlegen(client, x["kunde"]["id"])
    r = client.get(f"{API}/freigaben", params={"bezug_tabelle": "angebot", "bezug_id": x["angebot"]["id"], "typ": "ki_angebot",
                                               "status": "offen"})
    assert r.status_code == 200 and [e["id"] for e in r.json()["eintraege"]] == [f["id"]]
    r = client.get(f"{API}/freigaben", params={"bezug_tabelle": "angebot", "bezug_id": andere["id"]})
    assert r.json()["eintraege"] == []
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 409 and r.json()["details"] == {"dokument_id": f["daten"]["dokument_id"], "freigabe_id": f["id"]}


@pytest.mark.anforderung("A-06")
def test_a06_entscheiden_mit_ganzen_zeilen_faktor_und_vk_regeln(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    zeilen = [dict(z) for z in f["daten"]["positionen"]]                      # ganze Zeilen mit allen Feldern
    for z in zeilen:
        z.update(weglassen=False, artikel_preis_aktualisieren=False)
    zeilen[0].update(faktor=1.6, vk_einzel=999)                               # geänderter Faktor: VK = EK × Faktor, VK ignoriert
    zeilen[1].update(faktor=None, vk_einzel=250)                              # direkter VK leert den Faktor
    zeilen[2].update(produktgruppe="leuchten")                                # Faktor aus der Gruppe
    # Zeile 4: faktor_fehlt und kein VK (Zeile 5 hat seit 12.16 die vorgeschlagene Gruppe lichtsteuerung)
    r = _entscheiden(client, f["id"], positionen=zeilen)
    assert r.status_code == 422 and r.json()["code"] == "preis_fehlt" and r.json()["details"]["pos_nr"] == 4   # Zeile des PDFs
    zeilen[3].update(vk_einzel=9)
    r = _entscheiden(client, f["id"], positionen=zeilen)
    assert r.status_code == 200, r.text
    ps = client.get(f"{API}/angebote/{x['angebot']['id']}").json()["positionen"][1:]
    assert [(p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in ps] == [
        (1.6, "manuell", 135.2), (None, None, 250.0), (1.45, "standard", 47.71), (None, None, 9.0), (1.4, "standard", 1750.0)]


@pytest.mark.anforderung("A-06")
def test_a06_lieferant_beim_entscheiden_wenn_keiner_erkannt(client, testnutzer):
    x = _aufbau(client, mit_artikel=False)
    sql("UPDATE firma SET uid = NULL, name = 'Völlig Unbekannt AG' WHERE id = :f",
        f=x["lieferant"]["id"])
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    assert f["daten"]["lieferant"]["firma_id"] is None
    zeilen = [{"zeile": i, "vk_einzel": 10} for i in range(1, 6)]
    r = _entscheiden(client, f["id"], positionen=zeilen, lieferant_firma_id=x["lieferant"]["id"])
    assert r.status_code == 200, r.text
    assert sql("SELECT count(*) FROM artikel WHERE lieferant_firma_id = :l", l=x["lieferant"]["id"]) == 5
    # nicht sichtbarer bzw. unbekannter Lieferant: 404
    g = _hochladen(client, angebot_anlegen(client, x["kunde"]["id"])["id"]).json()
    r = _entscheiden(client, g["id"], positionen=zeilen, lieferant_firma_id=999999)
    assert r.status_code == 404
