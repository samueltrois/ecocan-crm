"""Rechte je Person, Rollenvorlagen, Entzug und Zusatz [R-01] [R-02] [R-03]."""

import pytest

from tests.conftest import anmelden

VORLAGEN = {"geschaeftsfuehrung", "verkauf", "innendienst", "externe_akquise"}


@pytest.mark.anforderung("R-01")
def test_R01_vier_rollenvorlagen(admin_client):
    r = admin_client.get("/api/v1/rollenvorlagen")
    assert r.status_code == 200
    vorlagen = {v["code"]: v for v in r.json()}
    assert set(vorlagen) == VORLAGEN
    assert vorlagen["innendienst"]["bezeichnung"] == "Innendienst/Technik"
    assert "benutzer.verwalten" in vorlagen["geschaeftsfuehrung"]["rechte"]
    assert "firma.anlegen" in vorlagen["innendienst"]["rechte"]


@pytest.mark.anforderung("R-01")
def test_R01_rechte_kommen_aus_der_rollenvorlage(client, testnutzer):
    tea = anmelden(client, "TEA")
    assert sorted(tea["rechte"]) == ["firma.lesen_alle", "firma.vorschlagen", "preise.ek_sehen"]
    tvk = anmelden(client, "TVK")
    assert "projekt.bearbeiten" in tvk["rechte"]
    assert "benutzer.verwalten" not in tvk["rechte"]


@pytest.mark.anforderung("R-01")
def test_R01_verwaltung_nur_mit_benutzer_verwalten(client, testnutzer):
    anmelden(client, "TVK")
    for pfad in ("/api/v1/benutzer", "/api/v1/rollenvorlagen", "/api/v1/rechte"):
        r = client.get(pfad)
        assert r.status_code == 403, pfad
        assert r.json()["code"] == "keine_berechtigung"
        assert r.json()["details"] == {"recht": "benutzer.verwalten"}
    assert client.post("/api/v1/benutzer", json={}).status_code in (403, 422)
    assert client.put("/api/v1/benutzer/1/rechte", json={"abweichungen": []}).status_code == 403
    assert client.patch("/api/v1/benutzer/1", json={"vorname": "X"}).status_code == 403


@pytest.mark.anforderung("R-01")
def test_R01_verwaltung_ohne_anmeldung_401(client):
    assert client.get("/api/v1/benutzer").status_code == 401


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("R-02")
def test_R01_R02_ek_preise_je_person_abschalten(admin_client, testnutzer):
    tvk = next(b for b in admin_client.get("/api/v1/benutzer").json() if b["kuerzel"] == "TVK")
    assert "preise.ek_sehen" in tvk["rechte"]
    r = admin_client.put(
        f"/api/v1/benutzer/{tvk['id']}/rechte",
        json={"abweichungen": [{"recht_code": "preise.ek_sehen", "erlaubt": False}]},
    )
    assert r.status_code == 200
    assert "preise.ek_sehen" not in r.json()["rechte"]
    assert r.json()["abweichungen"] == [{"recht_code": "preise.ek_sehen", "erlaubt": False}]
    # Die Person selbst sieht das Recht nicht mehr, andere mit gleicher Vorlage schon
    ich = anmelden(admin_client, "TVK")
    assert "preise.ek_sehen" not in ich["rechte"]
    assert "projekt.bearbeiten" in ich["rechte"]


@pytest.mark.anforderung("R-02")
def test_R02_alle_vorlagen_sehen_alle_firmen_und_ek_preise(admin_client):
    for v in admin_client.get("/api/v1/rollenvorlagen").json():
        assert "firma.lesen_alle" in v["rechte"], v["code"]
        assert "preise.ek_sehen" in v["rechte"], v["code"]


@pytest.mark.anforderung("R-02")
def test_R02_lesen_aller_firmen_je_person_abschalten(admin_client, testnutzer):
    tea = next(b for b in admin_client.get("/api/v1/benutzer").json() if b["kuerzel"] == "TEA")
    r = admin_client.put(
        f"/api/v1/benutzer/{tea['id']}/rechte",
        json={"abweichungen": [{"recht_code": "firma.lesen_alle", "erlaubt": False}]},
    )
    assert "firma.lesen_alle" not in r.json()["rechte"]
    assert "firma.lesen_alle" not in anmelden(admin_client, "TEA")["rechte"]


@pytest.mark.anforderung("R-03")
def test_R03_felder_verwalten_in_keiner_rollenvorlage(admin_client):
    rechte = {r["code"] for r in admin_client.get("/api/v1/rechte").json()}
    assert "felder.verwalten" in rechte
    for v in admin_client.get("/api/v1/rollenvorlagen").json():
        assert "felder.verwalten" not in v["rechte"], v["code"]


@pytest.mark.anforderung("R-03")
def test_R03_felder_verwalten_je_person_vergeben(admin_client, testnutzer):
    tid = next(b for b in admin_client.get("/api/v1/benutzer").json() if b["kuerzel"] == "TID")
    assert "felder.verwalten" not in tid["rechte"]
    r = admin_client.put(
        f"/api/v1/benutzer/{tid['id']}/rechte",
        json={"abweichungen": [{"recht_code": "felder.verwalten", "erlaubt": True}]},
    )
    assert "felder.verwalten" in r.json()["rechte"]
    assert "felder.verwalten" in anmelden(admin_client, "TID")["rechte"]


@pytest.mark.anforderung("R-01")
def test_R01_unbekanntes_recht_422(admin_client):
    r = admin_client.put("/api/v1/benutzer/1/rechte", json={"abweichungen": [{"recht_code": "gibt.esnicht", "erlaubt": True}]})
    assert r.status_code == 422
    assert r.json()["code"] == "recht_unbekannt"


@pytest.mark.anforderung("R-01")
def test_R01_benutzer_anlegen_aendern_und_rolle_wechseln(admin_client):
    r = admin_client.post(
        "/api/v1/benutzer",
        json={
            "kuerzel": "nv",
            "vorname": "Nora",
            "nachname": "Verkaufstest",
            "email": "Nora.V@ecocan.example",
            "passwort": "geheim-genug",
            "rollenvorlage": "verkauf",
            "ist_verkaeufer": True,
        },
    )
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["kuerzel"] == "NV" and b["email"] == "nora.v@ecocan.example" and b["name"] == "Nora Verkaufstest"
    assert "benutzer.verwalten" not in b["rechte"]
    r = admin_client.patch(f"/api/v1/benutzer/{b['id']}", json={"rollenvorlage": "innendienst", "nebenstelle": "21"})
    assert r.status_code == 200
    assert r.json()["rollenvorlage"]["code"] == "innendienst"
    assert "firma.anlegen" in r.json()["rechte"]
    # doppeltes Kürzel / E-Mail
    dup = admin_client.post(
        "/api/v1/benutzer", json={"kuerzel": "NV", "vorname": "A", "nachname": "B", "rollenvorlage": "verkauf"}
    )
    assert dup.status_code == 409 and dup.json()["code"] == "kuerzel_vergeben"
    dup = admin_client.post(
        "/api/v1/benutzer",
        json={"kuerzel": "NX", "vorname": "A", "nachname": "B", "email": "nora.v@ECOCAN.example", "rollenvorlage": "verkauf"},
    )
    assert dup.status_code == 409 and dup.json()["code"] == "email_vergeben"
    # neues Passwort gilt
    anmelden(admin_client, "NV", "geheim-genug")


@pytest.mark.anforderung("R-01")
def test_R01_validierungsfehler_im_fehlerformat(admin_client):
    r = admin_client.post("/api/v1/benutzer", json={"kuerzel": "Z1", "vorname": "", "nachname": "B", "rollenvorlage": "x"})
    assert r.status_code == 422
    assert r.json()["code"] == "validierung"
    assert r.json()["meldung"]
    assert isinstance(r.json()["details"], list)


@pytest.mark.anforderung("R-01")
def test_R01_selbst_deaktivieren_verboten(admin_client):
    ich = admin_client.get("/api/v1/auth/ich").json()
    r = admin_client.patch(f"/api/v1/benutzer/{ich['id']}", json={"aktiv": False})
    assert r.status_code == 409
