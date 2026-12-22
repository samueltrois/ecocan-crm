"""Lexware-Export als CSV/XLSX mit Profil [A-01] [A-03] [R-01] [R-02] [T-06] [T-08] (Architektur 12.11).

Nur synthetische Testdaten.
"""

import io

import pytest
from openpyxl import load_workbook

from tests.hilfen import API, als, benutzer_id
from tests.hilfen_angebote import angebot_anlegen, grunddaten, pos, positionen, rechte_entziehen, sql

pytestmark = pytest.mark.anforderung("A-01")

GUT = [pos("LED-Hallenleuchte 150 W – Größe „L“", 3, ek_einzel=100, vk_einzel=150.5),
       pos("Montage €-Pauschale", 1, ek_einzel=50, vk_einzel=80, rabatt_pct=10),
       pos("Option: Bewegungsmelder", 2, ek_einzel=20, vk_einzel=40, ist_optional=True)]


def _angebot(client, liste=GUT) -> dict:
    d = grunddaten(client)
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], liste)
    return a


def _export(client, angebot_id, **daten):
    return client.post(f"{API}/angebote/{angebot_id}/export", json=daten)


def test_a01_csv_im_beispielprofil_windows_1252_semikolon_dezimalkomma(client, testnutzer):
    a = _angebot(client)
    r = _export(client, a["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=windows-1252"
    assert r.headers["content-disposition"] == f'attachment; filename="{a["nummer"]}_lexware-standard-annahme.csv"'
    text_ = r.content.decode("cp1252")
    assert "€" in text_ and "Größe" in text_ and "„L“" in text_ and "–" in text_   # alles in windows-1252 vorhanden
    zeilen = text_.split("\r\n")
    assert zeilen[0] == "Pos;Artikelnummer;Bezeichnung;Menge;Einheit;Einzelpreis netto;Rabatt %;Gesamtpreis netto;Optional"
    assert zeilen[1] == "1;;LED-Hallenleuchte 150 W – Größe „L“;3,000;Stk;150,50;0,00;451,50;nein"
    assert zeilen[2] == "2;;Montage €-Pauschale;1,000;Stk;80,00;10,00;72,00;nein"
    assert zeilen[3].endswith(";ja") and zeilen[4] == ""
    # protokolliert, exportiert_am gesetzt, Positionen gesperrt
    export_id = int(r.headers["x-export-id"])
    assert sql("SELECT zeilen FROM lexware_export WHERE id = :i AND angebot_id = :a AND erstellt_von = :b",
               i=export_id, a=a["id"], b=benutzer_id("TVK")) == 3
    g = client.get(f"{API}/angebote/{a['id']}").json()
    assert g["exportiert_am"] is not None and g["bearbeitbar"] is False and g["status"] == "entwurf"   # Export ist kein Versand
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("neu", 1, ek_einzel=1, vk_einzel=2)]})
    assert r.status_code == 409 and r.json()["code"] == "angebot_gesperrt"


def test_a01_zweiter_export_nur_mit_erneut(client, testnutzer):
    a = _angebot(client)
    erst = _export(client, a["id"])
    zeitpunkt = sql("SELECT exportiert_am FROM angebot WHERE id = :a", a=a["id"])
    r = _export(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "bereits_exportiert"
    assert r.json()["details"]["exportiert_von"]["kuerzel"] == "TVK" and r.json()["details"]["exportiert_am"]
    r = _export(client, a["id"], erneut=True)
    assert r.status_code == 200 and r.content == erst.content   # gleicher Inhalt, Positionen gesperrt
    assert sql("SELECT count(*) FROM lexware_export WHERE angebot_id = :a", a=a["id"]) == 2
    assert sql("SELECT exportiert_am FROM angebot WHERE id = :a", a=a["id"]) == zeitpunkt   # nie zurückgesetzt/verschoben


def test_a01_zeichen_ausserhalb_windows_1252_ergibt_422_ohne_aenderung(client, testnutzer):
    a = _angebot(client, [pos("Abstand ≥ 2 m", 1, ek_einzel=10, vk_einzel=20), pos("Licht 💡", 1, ek_einzel=10, vk_einzel=20)])
    r = _export(client, a["id"])
    assert r.status_code == 422 and r.json()["code"] == "zeichen_nicht_darstellbar"
    assert r.json()["details"] == [{"pos_nr": 1, "spalte": "Bezeichnung", "zeichen": "≥"},
                                   {"pos_nr": 2, "spalte": "Bezeichnung", "zeichen": "💡"}]
    assert sql("SELECT exportiert_am FROM angebot WHERE id = :a", a=a["id"]) is None
    assert sql("SELECT count(*) FROM lexware_export WHERE angebot_id = :a", a=a["id"]) == 0
    # Text korrigieren, dann klappt es
    positionen(client, a["id"], [pos("Abstand mind. 2 m", 1, ek_einzel=10, vk_einzel=20)])
    assert _export(client, a["id"]).status_code == 200


def test_a01_formelschutz_nur_in_textzellen(client, testnutzer):
    a = _angebot(client, [pos("=SUMME(A1)", 1, ek_einzel=10, vk_einzel=20), pos("+43 Zubehör", 1, ek_einzel=10, vk_einzel=20),
                          pos("@Kabel", 1, ek_einzel=10, vk_einzel=20), pos("-Rest; mit \"Zoll\"\nzweite Zeile", 1, ek_einzel=10, vk_einzel=20)])
    zeilen = _export(client, a["id"]).content.decode("cp1252").split("\r\n")
    assert zeilen[1].split(";")[2] == "'=SUMME(A1)"
    assert zeilen[2].split(";")[2] == "'+43 Zubehör"
    assert zeilen[3].split(";")[2] == "'@Kabel"
    # Trennzeichen und Anführungszeichen -> gequotet; Zeilenumbruch -> Leerzeichen
    assert '"\'-Rest; mit ""Zoll"" zweite Zeile"' in zeilen[4]
    assert zeilen[1].split(";")[3] == "1,000" and zeilen[1].split(";")[7] == "20,00"   # Zahlen unverändert


def test_a01_xlsx_profil_mit_text_und_zahlen(client, testnutzer):
    a = _angebot(client, [pos("=HYPERLINK(\"x\")", 2, ek_einzel=10.5, vk_einzel=21.25), pos("Größe €", 1, ek_einzel=1, vk_einzel=2)])
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json={
        "name": "Lexware XLSX", "format": "xlsx",
        "spalten": [{"ueberschrift": "Text", "quelle": "position.text"},
                    {"ueberschrift": "Menge", "quelle": "position.menge", "format": "zahl:2"},
                    {"ueberschrift": "Datum", "quelle": "angebot.datum", "format": "datum"},
                    {"ueberschrift": "Nummer", "quelle": "angebot.nummer"}]})
    assert r.status_code == 201, r.text
    assert r.json()["enthaelt_ek"] is False and r.json()["ist_standard"] is False
    als(client, "TVK")
    x = _export(client, a["id"], profil_id=r.json()["id"])
    assert x.status_code == 200, x.text
    assert x.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert x.headers["content-disposition"].endswith('_lexware-xlsx.xlsx"')
    ws = load_workbook(io.BytesIO(x.content)).active
    assert [c.value for c in ws[1]] == ["Text", "Menge", "Datum", "Nummer"]
    assert ws["A2"].value == "'=HYPERLINK(\"x\")" and ws["A2"].data_type == "s"
    assert ws["B2"].value == 2 and ws["B2"].data_type == "n"
    assert ws["C2"].value.strftime("%d.%m.%Y") == "22.12.2026"
    assert ws["A3"].value == "Größe €"


@pytest.mark.anforderung("A-03")
def test_a01_a03_ohne_gueltige_freigabe_409(client, testnutzer):
    a = _angebot(client, [pos("Billig", 10, ek_einzel=100, vk_einzel=110)])
    r = _export(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "mindestmarge_freigabe_noetig"
    assert r.json()["details"]["gruende"] == ["marge_zu_niedrig"]
    assert sql("SELECT exportiert_am FROM angebot WHERE id = :a", a=a["id"]) is None
    # Freigabe anfordern und durch die GF freigeben -> Export geht
    f = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    assert client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    als(client, "TVK")
    assert _export(client, a["id"]).status_code == 200


@pytest.mark.anforderung("R-02")
def test_a01_r02_ohne_ek_recht_keine_gruende_und_kein_ek_profil(client, testnutzer):
    a = _angebot(client, [pos("Billig", 10, ek_einzel=100, vk_einzel=110)])
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json={"name": "Mit EK", "spalten": [
        {"ueberschrift": "Text", "quelle": "position.text"}, {"ueberschrift": "EK", "quelle": "position.ek_einzel", "format": "zahl:4"}]})
    assert r.status_code == 201 and r.json()["enthaelt_ek"] is True
    ek_profil = r.json()["id"]
    rechte_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    r = _export(client, a["id"])
    assert r.status_code == 409 and r.json()["code"] == "mindestmarge_freigabe_noetig" and "gruende" not in r.json()["details"]
    r = _export(client, a["id"], profil_id=ek_profil)
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    quellen = {q["quelle"]: q["ek"] for q in client.get(f"{API}/lexware-exportprofile/quellen").json()}
    assert quellen["position.ek_einzel"] is True and quellen["position.vk_einzel"] is False
    # mit EK-Recht: EK-Spalte mit 4 Nachkommastellen
    als(client, "TGF")
    positionen(client, a["id"], [pos("Gut", 1, ek_einzel=10.1234, vk_einzel=30)])
    r = _export(client, a["id"], profil_id=ek_profil)
    assert r.status_code == 200 and r.content.decode("cp1252").split("\r\n")[1] == "Gut;10,1234"


def test_a01_status_positionen_und_profil_fehlt(client, testnutzer):
    a = _angebot(client, [pos("nur Option", 1, ek_einzel=10, vk_einzel=20, ist_optional=True)])
    r = _export(client, a["id"])
    assert r.status_code == 422 and r.json()["code"] == "keine_positionen"
    b = angebot_anlegen(client, a["firma"]["id"])
    positionen(client, b["id"], GUT)
    assert client.patch(f"{API}/angebote/{b['id']}", json={"status": "storniert"}).status_code == 200
    r = _export(client, b["id"])
    assert r.status_code == 409 and r.json()["code"] == "angebot_status"
    c = angebot_anlegen(client, a["firma"]["id"])
    positionen(client, c["id"], GUT)
    sql("UPDATE lexware_exportprofil SET ist_standard = false")
    r = _export(client, c["id"])
    assert r.status_code == 422 and r.json()["code"] == "profil_fehlt"
    assert _export(client, c["id"], profil_id=999999).status_code == 404


@pytest.mark.anforderung("R-01")
def test_a01_r01_profile_verwalten_nur_mit_einstellungen_verwalten(client, testnutzer):
    neu = {"name": "Neu", "spalten": [{"ueberschrift": "Text", "quelle": "position.text"}]}
    als(client, "TVK")
    assert len(client.get(f"{API}/lexware-exportprofile").json()) == 1
    assert client.post(f"{API}/lexware-exportprofile", json=neu).status_code == 403
    als(client, "TEA")
    assert client.get(f"{API}/lexware-exportprofile").status_code == 403
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json={**neu, "ist_standard": True})
    assert r.status_code == 201, r.text
    neu_id = r.json()["id"]
    profile = client.get(f"{API}/lexware-exportprofile").json()
    assert [p["name"] for p in profile if p["ist_standard"]] == ["Neu"]   # bisheriger Standard zurückgenommen
    assert client.post(f"{API}/lexware-exportprofile", json=neu).json()["code"] == "name_doppelt"
    for falsch, code in (({"format": "pdf"}, "format_unbekannt"),
                         ({"spalten": [{"ueberschrift": "x", "quelle": "position.geheim"}]}, "quelle_unbekannt"),
                         ({"spalten": [{"ueberschrift": "x", "quelle": "position.menge", "format": "zahl:7"}]}, "format_unbekannt")):
        r = client.patch(f"{API}/lexware-exportprofile/{neu_id}", json=falsch)
        assert r.status_code == 422 and r.json()["code"] == code
    pid = [p["id"] for p in profile if p["id"] != neu_id][0]   # Beispielprofil aus 0005
    r = client.patch(f"{API}/lexware-exportprofile/{pid}", json={"trennzeichen": "\t", "dezimaltrenner": "."})
    assert r.status_code == 200 and r.json()["trennzeichen"] == "\t"
    assert client.delete(f"{API}/lexware-exportprofile/{pid}").status_code == 204


def test_a01_profil_nach_export_nicht_loeschbar(client, testnutzer):
    a = _angebot(client)
    assert _export(client, a["id"]).status_code == 200
    als(client, "TGF")
    pid = client.get(f"{API}/lexware-exportprofile").json()[0]["id"]
    r = client.delete(f"{API}/lexware-exportprofile/{pid}")
    assert r.status_code == 409 and r.json()["code"] == "profil_benutzt"


@pytest.mark.anforderung("T-06")
def test_a01_t06_export_im_protokoll(client, testnutzer):
    a = _angebot(client)
    _export(client, a["id"])
    n = sql("SELECT count(*) FROM aenderungsprotokoll WHERE tabelle = 'angebot' AND datensatz_id = :i AND aktion = 'UPDATE' "
            "AND neu->>'exportiert_am' IS NOT NULL AND alt->>'exportiert_am' IS NULL AND kanal = 'web'", i=str(a["id"]))
    assert n == 1
