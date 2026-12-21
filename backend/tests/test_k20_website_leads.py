"""Website-Anfragen landen automatisch als Lead; Umwandlung mit K-02/K-03/K-04 [K-20] [K-12]. Nur synthetische Daten."""

import hashlib
import hmac
import json

import pytest
from sqlalchemy import func, select, table

from app.config import einstellungen
from app.db import neue_sitzung
from tests.hilfen import API, als, firma_anlegen, firma_daten, heute

pytestmark = pytest.mark.anforderung("K-20")
GEHEIM = "website-test-geheimnis"


@pytest.fixture
def website(monkeypatch):
    monkeypatch.setenv("WEBSITE_SECRET", GEHEIM)
    einstellungen.cache_clear()
    yield
    monkeypatch.delenv("WEBSITE_SECRET", raising=False)
    monkeypatch.delenv("WEBSITE_FELDZUORDNUNG", raising=False)
    einstellungen.cache_clear()


def senden(client, daten, geheimnis: str = GEHEIM, signatur: str | None = None):
    koerper = json.dumps(daten).encode()
    sig = signatur or "sha256=" + hmac.new(geheimnis.encode(), koerper, hashlib.sha256).hexdigest()
    client.cookies.clear()
    return client.post(f"{API}/integrationen/website/anfrage", content=koerper,
                       headers={"Content-Type": "application/json", "X-Signatur": sig})


def anzahl_leads() -> int:
    with neue_sitzung() as s:
        return s.scalar(select(func.count()).select_from(table("lead")))


ANFRAGE = {"anfrage_id": "web-1001", "firma": "Neukunde Halle GmbH", "name": "Erika Beispiel",
           "email": "erika@neukunde-halle.example", "telefon": "+43 316 555 000", "nachricht": "Bitte Angebot für LED-Hallenlicht."}


def test_k20_signierte_anfrage_wird_lead_ohne_doppelte(client, testnutzer, website):
    r = senden(client, ANFRAGE)
    assert r.status_code == 201, r.text
    assert r.json()["neu"] is True and set(r.json()) == {"lead_id", "neu", "status"}  # keine internen Daten an die Website
    lead_id = r.json()["lead_id"]
    r2 = senden(client, ANFRAGE)
    assert r2.status_code == 200 and r2.json() == {"lead_id": lead_id, "neu": False, "status": "angenommen"}
    assert anzahl_leads() == 1
    als(client, "TID")
    lead = client.get(f"{API}/leads/{lead_id}").json()
    assert lead["kanal"] == "website" and lead["quelle"] == {"code": "website", "bezeichnung": "Website"}
    assert lead["firmenname"] == "Neukunde Halle GmbH" and lead["kontaktname"] == "Erika Beispiel"
    assert lead["email"] == "erika@neukunde-halle.example" and lead["status"] == "neu"
    assert lead["erstellt_von"] is None
    # Innendienst (firma.anlegen) wird benachrichtigt
    b = client.get(f"{API}/benachrichtigungen").json()["eintraege"]
    assert b[0]["art"] == "website_anfrage" and b[0]["bezug_tabelle"] == "lead" and b[0]["bezug_id"] == lead_id
    # Ohne anfrage_id: gleiche Daten = gleiche Anfrage
    ohne_id = {k: v for k, v in ANFRAGE.items() if k != "anfrage_id"}
    assert senden(client, ohne_id).status_code == 201
    assert senden(client, ohne_id).status_code == 200
    assert anzahl_leads() == 2


def test_k20_signatur_und_konfiguration(client, testnutzer, monkeypatch):
    r = senden(client, ANFRAGE)
    assert r.status_code == 503 and r.json()["code"] == "website_nicht_konfiguriert"
    monkeypatch.setenv("WEBSITE_SECRET", GEHEIM)
    einstellungen.cache_clear()
    try:
        assert senden(client, ANFRAGE, geheimnis="falsch").json()["code"] == "signatur_ungueltig"
        assert senden(client, ANFRAGE, signatur="sha256=").status_code == 401
        client.cookies.clear()
        r = client.post(f"{API}/integrationen/website/anfrage", json=ANFRAGE)  # ohne Signatur
        assert r.status_code == 401
        assert senden(client, ["keine", "anfrage"]).json()["code"] == "anfrage_ungueltig"
        assert senden(client, {"unbekannt": "x"}).json()["code"] == "inhalt_fehlt"
        assert anzahl_leads() == 0
    finally:
        monkeypatch.delenv("WEBSITE_SECRET")
        einstellungen.cache_clear()


def test_k20_feldzuordnung_konfigurierbar(client, testnutzer, website, monkeypatch):
    monkeypatch.setenv("WEBSITE_FELDZUORDNUNG", json.dumps({"firmenname": "org", "nachricht": ["msg", "kommentar"]}))
    einstellungen.cache_clear()
    r = senden(client, {"org": "Zuordnung KG", "vorname": "Max", "nachname": "Probe", "kommentar": "Rückruf bitte"})
    assert r.status_code == 201, r.text
    als(client, "TID")
    lead = client.get(f"{API}/leads/{r.json()['lead_id']}").json()
    assert (lead["firmenname"], lead["kontaktname"], lead["nachricht"]) == ("Zuordnung KG", "Max Probe", "Rückruf bitte")


@pytest.mark.anforderung("K-03")
def test_k20_dublettenhinweis_auf_bestehende_firma(client, testnutzer, website):
    f = firma_anlegen(client, "Bestandskunde Licht GmbH", website="https://www.bestand-licht.example")
    als(client, "TID")
    p = client.post(f"{API}/personen", json={"nachname": "Kontakt", "beschaeftigung": {"firma_id": f["id"], "email": "Kontakt@Bestand-Licht.example"}})
    assert p.status_code == 201
    # 1) Adresse eines Ansprechpartners
    l1 = senden(client, {"name": "K. Kontakt", "email": "kontakt@bestand-licht.example", "nachricht": "Nachbestellung"}).json()["lead_id"]
    # 2) gleiche Domain, andere Person
    l2 = senden(client, {"name": "Neu", "email": "neu@bestand-licht.example", "nachricht": "Frage"}).json()["lead_id"]
    # 3) nur ähnlicher Name, Freemail
    l3 = senden(client, {"firma": "Bestandskunde Licht", "email": "jemand@gmail.com", "nachricht": "Hallo"}).json()["lead_id"]
    # 4) nichts Bekanntes
    l4 = senden(client, {"firma": "Völlig Neu OG", "email": "a@voellig-neu.example", "nachricht": "Hallo"}).json()["lead_id"]
    als(client, "TID")
    h = {lid: client.get(f"{API}/leads/{lid}").json()["dubletten_hinweis"] for lid in (l1, l2, l3, l4)}
    assert [(x["id"], x["grund"]) for x in h[l1]] == [(f["id"], "email_ansprechpartner")]
    assert [(x["id"], x["grund"]) for x in h[l2]] == [(f["id"], "email_domain")]
    assert [(x["id"], x["grund"]) for x in h[l3]] == [(f["id"], "name")] and h[l3][0]["aehnlichkeit"] > 0.4
    assert h[l4] == []
    liste = client.get(f"{API}/leads", params={"quelle": "website"}).json()["eintraege"]
    assert {x["id"]: len(x["dubletten_hinweis"]) for x in liste} == {l1: 1, l2: 1, l3: 1, l4: 0}


@pytest.mark.anforderung("K-12")
def test_k20_umwandeln_in_bestehende_firma_mit_verlauf(client, testnutzer, website):
    f = firma_anlegen(client, "Zuordnungsziel GmbH")
    lead_id = senden(client, ANFRAGE).json()["lead_id"]
    als(client, "TVK")
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": f["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ergebnis"] == "umgewandelt" and body["lead"]["status"] == "umgewandelt" and body["lead"]["firma"]["id"] == f["id"]
    v = client.get(f"{API}/verlauf/{body['verlauf_id']}").json()
    assert v["quelle"] == "website" and v["betreff"] == "Website-Anfrage" and "LED-Hallenlicht" in v["text"]
    assert "erika@neukunde-halle.example" in v["text"]
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma_id": f["id"]})
    assert r.status_code == 409 and r.json()["code"] == "lead_umgewandelt"
    assert client.post(f"{API}/leads/{lead_id}/umwandeln", json={}).status_code in (409, 422)


@pytest.mark.anforderung("K-02")
@pytest.mark.anforderung("K-03")
def test_k20_k02_k03_umwandeln_neue_firma_direkt_mit_pruefungen(client, testnutzer, website):
    firma_anlegen(client, "Vorhanden UID GmbH", uid="ATU99000002")
    firma_anlegen(client, "Neukunde Halle Süd GmbH")
    lead_id = senden(client, ANFRAGE).json()["lead_id"]
    als(client, "TID")  # Innendienst: firma.anlegen
    neue = firma_daten("Neukunde Halle GmbH", uid="ATU99000002")
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": neue})
    assert r.status_code == 409 and r.json()["code"] == "dublette_uid"  # K-02 harte Sperre
    neue = firma_daten("Neukunde Halle GmbH")
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": neue})
    assert r.status_code == 409 and r.json()["code"] == "aehnliche_firmen"  # K-03 Bestätigung nötig
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": {**neue, "aehnliche_bestaetigt": True}})
    assert r.status_code == 200, r.text
    firma = client.get(f"{API}/firmen/{r.json()['firma']['id']}").json()
    assert firma["lead_quelle"]["code"] == "website"
    assert client.get(f"{API}/leads/{lead_id}").json()["status"] == "umgewandelt"


@pytest.mark.anforderung("K-04")
def test_k20_k04_verkaeufer_neue_firma_nur_ueber_freigabe(client, testnutzer, website):
    lead_id = senden(client, {**ANFRAGE, "firma": "Freigabe Neu GmbH"}).json()["lead_id"]
    als(client, "TVK")  # Verkauf: kein firma.anlegen
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": firma_daten("Freigabe Neu GmbH")})
    assert r.status_code == 200, r.text
    assert r.json()["ergebnis"] == "freigabe_beantragt" and r.json()["firma"] is None
    assert r.json()["lead"]["status"] == "in_bearbeitung"
    freigabe_id = r.json()["freigabe_id"]
    with neue_sitzung() as s:
        assert s.scalar(select(func.count()).select_from(table("firma"))) == 0
    r = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": firma_daten("Freigabe Neu GmbH")})
    assert r.status_code == 409 and r.json()["code"] == "freigabe_offen"
    als(client, "TID")
    f = client.get(f"{API}/freigaben/{freigabe_id}").json()
    assert f["bezug_tabelle"] == "lead" and f["bezug_id"] == lead_id
    r = client.post(f"{API}/freigaben/{freigabe_id}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 200, r.text
    lead = client.get(f"{API}/leads/{lead_id}").json()
    assert lead["status"] == "umgewandelt" and lead["firma"]["id"] == r.json()["ergebnis_id"]
    verlauf = client.get(f"{API}/firmen/{lead['firma']['id']}/verlauf").json()["eintraege"]
    assert len(verlauf) == 1 and verlauf[0]["quelle"] == "website"


@pytest.mark.anforderung("K-04")
def test_k20_abgelehnter_vorschlag_macht_lead_wieder_neu(client, testnutzer, website):
    lead_id = senden(client, {**ANFRAGE, "firma": "Abgelehnt Neu GmbH"}).json()["lead_id"]
    als(client, "TVK")
    freigabe_id = client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": firma_daten("Abgelehnt Neu GmbH")}).json()["freigabe_id"]
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{freigabe_id}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "Privatperson"})
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/leads/{lead_id}").json()["status"] == "neu"


def test_k20_umwandeln_braucht_recht(client, testnutzer, website):
    lead_id = senden(client, ANFRAGE).json()["lead_id"]
    als(client, "TEA")  # ohne firma.bearbeiten
    assert client.post(f"{API}/leads/{lead_id}/umwandeln", json={"firma": firma_daten("X GmbH"), "notiz_uebernehmen": False}).status_code == 403
    assert heute()
