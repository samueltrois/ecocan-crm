"""Benutzer und Rechte je Person, Schutz des letzten Admins, Token-Widerruf, eigenes Passwort, Kanal api
[R-01] [R-02] [R-03] [T-06] (docs/architektur.md 14.1, 14.2, 14.5; Vertrag Block R, R1 und R4).

Nur synthetische Daten.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.auth import token_anlegen
from app.db import neue_sitzung
from app.modelle import Benutzer, Rollenvorlage
from tests.conftest import TEST_PASSWORT, anmelden
from tests.hilfen import API, als, als_admin, benutzer_id, firma_anlegen
from tests.hilfen_angebote import angebot_anlegen, ek_schluessel_in, grunddaten, positionen, pos
from tests.hilfen_r import sql


def _rechte(client, kuerzel: str, abweichungen: list[dict], status: int = 200) -> dict:
    r = client.put(f"{API}/benutzer/{benutzer_id(kuerzel)}/rechte", json={"abweichungen": abweichungen})
    assert r.status_code == status, r.text
    return r.json()


def _detail(daten: dict, code: str) -> dict:
    return next(d for d in daten["rechte_detail"] if d["code"] == code)


def _token(client, art: str = "api") -> str:
    r = client.post(f"{API}/auth/token", json={"art": art})
    assert r.status_code == 201, r.text
    return r.json()["token"]


def _mit_token(client, token: str):
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("R-03")
def test_r01_anlegen_liste_filter_und_rechte_detail(client, testnutzer):
    als_admin(client)
    r = client.post(f"{API}/benutzer", json={"kuerzel": "NEU", "vorname": "Nora", "nachname": "Neuling", "rollenvorlage": "verkauf"})
    assert r.status_code == 201, r.text
    neu = r.json()
    alle_rechte = [x["code"] for x in client.get(f"{API}/rechte").json()]
    assert [d["code"] for d in neu["rechte_detail"]] == sorted(alle_rechte)
    d = _detail(neu, "preise.ek_sehen")
    assert d == {**d, "vorlage": True, "abweichung": None, "wirksam": True} and d["bezeichnung"]
    assert _detail(neu, "felder.verwalten") == {**_detail(neu, "felder.verwalten"), "vorlage": False, "abweichung": None, "wirksam": False}
    assert neu["hat_login"] is False and neu["ist_letzter_admin"] is False and neu["hinweise"] == []
    # Bezeichnungen aus 0008
    rechte = {x["code"]: x for x in client.get(f"{API}/rechte").json()}
    assert rechte["felder.verwalten"]["bezeichnung"] == "Eigene Felder und Auswahllisten anlegen und ändern"
    assert rechte["benutzer.verwalten"]["kennungen"] == "R-01, R-02, R-03"
    # Filter aktiv / ohne Login
    client.patch(f"{API}/benutzer/{benutzer_id('TEA')}", json={"aktiv": False})
    kuerzel = lambda **p: sorted(b["kuerzel"] for b in client.get(f"{API}/benutzer", params=p).json())  # noqa: E731
    assert kuerzel(hat_login=False) == ["NEU"]
    assert kuerzel(aktiv=False) == ["TEA"]
    assert kuerzel(aktiv=True, hat_login=True) == ["ADM", "TGF", "TID", "TVK"]
    # Zusatz: rechte_detail zeigt die Abweichung
    d = _rechte(client, "NEU", [{"recht_code": "felder.verwalten", "erlaubt": True}, {"recht_code": "preise.ek_sehen", "erlaubt": False}])
    assert _detail(d, "felder.verwalten")["abweichung"] is True and _detail(d, "felder.verwalten")["wirksam"] is True
    assert _detail(d, "preise.ek_sehen")["abweichung"] is False and _detail(d, "preise.ek_sehen")["wirksam"] is False


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("R-02")
def test_r01_ueberfluessige_abweichungen_und_vorlagenwechsel(client, testnutzer):
    with neue_sitzung() as s:
        def vorlage(code):
            return set(s.execute(sql_text("SELECT recht_code FROM rollenvorlage_recht rr JOIN rollenvorlage v ON v.id = rr.rollenvorlage_id "
                                          "WHERE v.code = :c"), {"c": code}).scalars())
        alt_v, neu_v = vorlage("innendienst"), vorlage("geschaeftsfuehrung")
    nur_neu = sorted(neu_v - alt_v)[0]
    nur_alt = sorted(alt_v - neu_v)[0]
    als_admin(client)
    # PUT verwirft überflüssige Einträge mit Hinweis
    d = _rechte(client, "TID", [
        {"recht_code": "preise.ek_sehen", "erlaubt": False},          # echter Entzug (R-02)
        {"recht_code": "felder.verwalten", "erlaubt": True},          # echter Zusatz (R-03)
        {"recht_code": "firma.lesen_alle", "erlaubt": True},          # steht schon in der Vorlage
        {"recht_code": nur_neu, "erlaubt": False},            # nicht in der Vorlage, Entzug sinnlos
    ])
    assert d["hinweise"] == ["abweichung_ueberfluessig:firma.lesen_alle", f"abweichung_ueberfluessig:{nur_neu}"]
    assert {(a["recht_code"], a["erlaubt"]) for a in d["abweichungen"]} == {("preise.ek_sehen", False), ("felder.verwalten", True)}
    # Zusatz für ein Recht, das nach dem Wechsel in der Vorlage steht, und Entzug eines Rechts, das dann fehlt
    d = _rechte(client, "TID", [{"recht_code": "preise.ek_sehen", "erlaubt": False}, {"recht_code": "felder.verwalten", "erlaubt": True},
                                {"recht_code": nur_neu, "erlaubt": True}, {"recht_code": nur_alt, "erlaubt": False}])
    vorher = set(d["rechte"])
    r = client.patch(f"{API}/benutzer/{benutzer_id('TID')}", json={"rollenvorlage": "geschaeftsfuehrung"})
    assert r.status_code == 200, r.text
    nachher = r.json()
    assert nachher["rollenvorlage"]["code"] == "geschaeftsfuehrung"
    assert nachher["hinweise"] == ["abweichungen_bereinigt:" + ",".join(sorted([nur_neu, nur_alt]))]
    # Entzug von preise.ek_sehen und Zusatz felder.verwalten bleiben (Entscheidung über die Person, nicht über die Vorlage)
    assert {(a["recht_code"], a["erlaubt"]) for a in nachher["abweichungen"]} == {("preise.ek_sehen", False), ("felder.verwalten", True)}
    assert "preise.ek_sehen" not in nachher["rechte"] and "felder.verwalten" in nachher["rechte"]
    assert nur_neu in nachher["rechte"] and nur_alt not in nachher["rechte"]
    assert vorher - set(nachher["rechte"]) <= alt_v - neu_v  # nur die Vorlage hat sich ausgewirkt
    # GET liefert keine Hinweise
    assert client.get(f"{API}/benutzer/{benutzer_id('TID')}").json()["hinweise"] == []


def sql_text(s: str):
    from sqlalchemy import text

    return text(s)


@pytest.mark.anforderung("R-01")
def test_r01_deaktivieren_widerruft_token(client, testnutzer):
    als(client, "TVK")
    api_token, mcp_token = _token(client, "api"), _token(client, "mcp")
    kopf = _mit_token(client, api_token)
    assert client.get(f"{API}/auth/ich", headers=kopf).status_code == 200
    als_admin(client)
    r = client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"aktiv": False})
    assert r.status_code == 200 and r.json()["aktiv"] is False
    assert sql("SELECT count(*) FROM zugangstoken WHERE benutzer_id = :b AND widerrufen_am IS NULL", b=benutzer_id("TVK")) == 0
    # Reaktivieren belebt keine alten Token
    als_admin(client)
    client.patch(f"{API}/benutzer/{benutzer_id('TVK')}", json={"aktiv": True})
    for t in (api_token, mcp_token):
        assert client.get(f"{API}/auth/ich", headers=_mit_token(client, t)).status_code == 401
    # Login entfernen und Passwort setzen durch den Admin widerrufen ebenso
    for aenderung in ({"passwort": "Neues-Passwort-1"}, {"passwort": None}):
        als(client, "TID")
        t = _token(client)
        als_admin(client)
        assert client.patch(f"{API}/benutzer/{benutzer_id('TID')}", json=aenderung).status_code == 200
        assert client.get(f"{API}/auth/ich", headers=_mit_token(client, t)).status_code == 401
        if aenderung["passwort"]:
            anmelden(client, "TID", "Neues-Passwort-1")
            als_admin(client)
            client.patch(f"{API}/benutzer/{benutzer_id('TID')}", json={"passwort": TEST_PASSWORT})
    # eigenes Passwort durch den Admin: laufende Sitzung bleibt, andere Token weg
    als_admin(client)
    t = _token(client)
    sitzung = client.cookies.get("ecocan_sitzung")
    assert client.patch(f"{API}/benutzer/{benutzer_id('ADM')}", json={"passwort": "Admin-Neu-2026!"}).status_code == 200
    assert client.get(f"{API}/auth/ich").status_code == 200 and client.cookies.get("ecocan_sitzung") == sitzung
    assert client.get(f"{API}/auth/ich", headers=_mit_token(client, t)).status_code == 401


@pytest.mark.anforderung("R-01")
def test_r01_eigenes_passwort_aendern(client, testnutzer):
    als(client, "TVK")
    andere = _token(client)
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": "falsch", "neues_passwort": "Neu-Passwort-2026"})
    assert r.status_code == 422 and r.json()["code"] == "passwort_falsch"
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": TEST_PASSWORT, "neues_passwort": "kurz"})
    assert r.status_code == 422 and r.json()["code"] == "validierung"
    r = client.post(f"{API}/auth/passwort", json={"altes_passwort": TEST_PASSWORT, "neues_passwort": "Neu-Passwort-2026"})
    assert r.status_code == 204, r.text
    assert client.get(f"{API}/auth/ich").status_code == 200  # laufende Sitzung bleibt
    assert client.get(f"{API}/auth/ich", headers=_mit_token(client, andere)).status_code == 401
    anmelden(client, "TVK", "Neu-Passwort-2026")
    client.cookies.clear()
    r = client.post(f"{API}/auth/anmelden", json={"login": "TVK", "passwort": TEST_PASSWORT})
    assert r.status_code == 401
    # über MCP nicht
    anmelden(client, "TVK", "Neu-Passwort-2026")
    mcp = _token(client, "mcp")
    r = client.post(f"{API}/auth/passwort", headers=_mit_token(client, mcp),
                    json={"altes_passwort": "Neu-Passwort-2026", "neues_passwort": "Noch-Neuer-2026"})
    assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"


def _nur_adm_ist_admin(client) -> None:
    als_admin(client)
    r = client.patch(f"{API}/benutzer/{benutzer_id('TGF')}", json={"aktiv": False})  # zwei Admins: das geht
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/benutzer/{benutzer_id('ADM')}").json()["ist_letzter_admin"] is True


@pytest.mark.anforderung("R-01")
def test_r01_letzter_admin_alle_vier_wege_auch_selbst(client, testnutzer):
    als_admin(client)
    assert client.get(f"{API}/benutzer/{benutzer_id('ADM')}").json()["ist_letzter_admin"] is False
    _nur_adm_ist_admin(client)
    adm = benutzer_id("ADM")
    # als die Person selbst: Login entfernen, Vorlage ohne Recht, Recht entziehen
    for methode, pfad, body, grund in (
        ("patch", f"/benutzer/{adm}", {"passwort": None}, "login_entfernen"),
        ("patch", f"/benutzer/{adm}", {"rollenvorlage": "verkauf"}, "rollenvorlage"),
        ("put", f"/benutzer/{adm}/rechte", {"abweichungen": [{"recht_code": "benutzer.verwalten", "erlaubt": False}]}, "recht_entzogen"),
    ):
        r = getattr(client, methode)(f"{API}{pfad}", json=body)
        assert r.status_code == 409 and r.json()["code"] == "letzter_admin", (grund, r.text)
        assert r.json()["details"] == {"grund": grund, "benutzer_id": adm}
        assert r.json()["meldung"] == "Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können."
    # selbst deaktivieren: selbst_deaktivieren greift zuerst
    assert client.patch(f"{API}/benutzer/{adm}", json={"aktiv": False}).json()["code"] == "selbst_deaktivieren"
    # Deaktivieren durch eine andere Person: eine Person mit dem Recht, aber ohne Login (zählt nicht als Admin), mit API-Token
    with neue_sitzung(kanal="job") as s:
        gf = s.query(Rollenvorlage).filter_by(code="geschaeftsfuehrung").one()
        y = Benutzer(kuerzel="YOH", vorname="Yara", nachname="Ohnelogin", rollenvorlage_id=gf.id, aktiv=True)
        s.add(y)
        s.flush()
        _, klartext = token_anlegen(s, y.id, "api", datetime.now(UTC) + timedelta(days=1))
        s.commit()
    kopf = _mit_token(client, klartext)
    r = client.patch(f"{API}/benutzer/{adm}", headers=kopf, json={"aktiv": False})
    assert r.status_code == 409 and r.json()["details"] == {"grund": "deaktivieren", "benutzer_id": adm}, r.text
    # Zusatz weglassen: ADM mit Vorlage verkauf + Zusatz benutzer.verwalten; PUT ohne den Zusatz entzieht
    with neue_sitzung(kanal="job") as s:
        s.execute(sql_text("INSERT INTO benutzer_recht VALUES (:b, 'benutzer.verwalten', true)"), {"b": adm})
        s.execute(sql_text("UPDATE benutzer SET rollenvorlage_id = (SELECT id FROM rollenvorlage WHERE code = 'verkauf') WHERE id = :b"), {"b": adm})
        s.commit()
    als_admin(client)
    r = client.put(f"{API}/benutzer/{adm}/rechte", json={"abweichungen": []})
    assert r.status_code == 409 and r.json()["details"]["grund"] == "recht_entzogen"
    # alles unverändert, ADM ist weiter Admin
    assert client.get(f"{API}/benutzer/{adm}").json()["ist_letzter_admin"] is True


@pytest.mark.anforderung("R-01")
def test_r01_mit_zwei_admins_geht_der_entzug(client, testnutzer):
    als_admin(client)
    assert client.get(f"{API}/benutzer/{benutzer_id('ADM')}").json()["ist_letzter_admin"] is False
    d = _rechte(client, "TGF", [{"recht_code": "benutzer.verwalten", "erlaubt": False}])
    assert "benutzer.verwalten" not in d["rechte"]
    assert client.get(f"{API}/benutzer/{benutzer_id('ADM')}").json()["ist_letzter_admin"] is True
    # TGF darf die Benutzerverwaltung danach nicht mehr öffnen
    als(client, "TGF")
    assert client.get(f"{API}/benutzer").status_code == 403


@pytest.mark.anforderung("R-01")
@pytest.mark.anforderung("R-03")
def test_r01_r03_rechte_inhaber(client, testnutzer):
    als_admin(client)
    assert client.get(f"{API}/rechte/inhaber", params={"recht": "felder.verwalten"}).json() == []
    _rechte(client, "TGF", [{"recht_code": "felder.verwalten", "erlaubt": True}])
    r = client.get(f"{API}/rechte/inhaber", params={"recht": "felder.verwalten"})
    assert r.status_code == 200 and r.json() == [{"id": benutzer_id("TGF"), "kuerzel": "TGF", "name": "Greta Testfeld"}]
    assert [b["kuerzel"] for b in client.get(f"{API}/rechte/inhaber", params={"recht": "benutzer.verwalten"}).json()] == ["ADM", "TGF"]
    r = client.get(f"{API}/rechte/inhaber", params={"recht": "gibt.es_nicht"})
    assert r.status_code == 422 and r.json()["code"] == "recht_unbekannt"
    als(client, "TVK")
    assert client.get(f"{API}/rechte/inhaber", params={"recht": "felder.verwalten"}).status_code == 403


@pytest.mark.anforderung("R-02")
def test_r02_schalter_alle_kunden_und_ek_je_person(client, testnutzer):
    d = grunddaten(client)  # Firma der Angebote, Betreuer leer
    eigene = firma_anlegen(client, "Eigene Betreuung GmbH", betreuer_id=benutzer_id("TVK"))
    a = angebot_anlegen(client, eigene["id"])
    positionen(client, a["id"], [pos("Panel", 2, ek_einzel=50, produktgruppe="leuchten")])
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{d['firma']['id']}").status_code == 200
    assert ek_schluessel_in(client.get(f"{API}/angebote/{a['id']}").json())
    als_admin(client)
    _rechte(client, "TVK", [{"recht_code": "firma.lesen_alle", "erlaubt": False}, {"recht_code": "preise.ek_sehen", "erlaubt": False}])
    als(client, "TVK")
    assert client.get(f"{API}/firmen/{d['firma']['id']}").status_code == 404
    assert client.get(f"{API}/firmen/{eigene['id']}").status_code == 200
    assert ek_schluessel_in(client.get(f"{API}/angebote/{a['id']}").json()) == []


@pytest.mark.anforderung("T-06")
@pytest.mark.anforderung("R-01")
def test_t06_aenderung_mit_api_token_hat_kanal_api(client, testnutzer):
    firma = firma_anlegen(client, "Kanal Api GmbH")
    als(client, "TID")
    t = _token(client, "api")
    r = client.patch(f"{API}/firmen/{firma['id']}", headers=_mit_token(client, t), json={"ort": "Graz"})
    assert r.status_code == 200, r.text
    with neue_sitzung() as s:
        zeile = s.execute(sql_text(
            "SELECT kanal, benutzer_id FROM aenderungsprotokoll WHERE tabelle = 'firma' AND datensatz_id = :i AND aktion = 'UPDATE' "
            "ORDER BY id DESC LIMIT 1"), {"i": str(firma["id"])}).one()
    assert (zeile.kanal, zeile.benutzer_id) == ("api", benutzer_id("TID"))


@pytest.mark.anforderung("R-01")
def test_r01_letzter_admin_erst_beim_commit_als_409(client, testnutzer, monkeypatch):
    """Übersieht die Vorprüfung den letzten Admin, meldet der verzögerte Trigger ihn beim commit() als 409 mit details.grund."""
    from app.routers import benutzer as benutzer_router

    _nur_adm_ist_admin(client)
    adm = benutzer_id("ADM")
    monkeypatch.setattr(benutzer_router, "_andere_admins", lambda sitzung, b: 1)
    r = client.put(f"{API}/benutzer/{adm}/rechte", json={"abweichungen": [{"recht_code": "benutzer.verwalten", "erlaubt": False}]})
    assert r.status_code == 409 and r.json()["code"] == "letzter_admin", r.text
    assert r.json()["details"] == {"grund": "recht_entzogen", "benutzer_id": adm}
    assert r.json()["meldung"] == "Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können."
    r = client.patch(f"{API}/benutzer/{adm}", json={"rollenvorlage": "verkauf"})
    assert r.status_code == 409 and r.json()["details"] == {"grund": "rollenvorlage", "benutzer_id": adm}, r.text
    monkeypatch.undo()
    d = client.get(f"{API}/benutzer/{adm}").json()
    assert d["ist_letzter_admin"] is True and d["abweichungen"] == [] and d["rollenvorlage"]["code"] == "geschaeftsfuehrung"
