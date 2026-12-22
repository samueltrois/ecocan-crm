"""KI liest Lieferanten-PDF, wendet den Faktor an, glättet die Texte; ein Mensch gibt frei [A-06] [A-04] [A-02] [R-02] [T-08]
(Architektur 12.8, 12.9, 12.13).

KI-Adapter `test` (regelbasiert, pypdf). Beispiel-PDF eines fiktiven Lieferanten, nur synthetische Daten.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.config import einstellungen
from app.integrationen import AdapterNichtKonfiguriert
from app.integrationen.beispieldaten.lieferantenangebot_erzeugen import ZEILEN, pdf_bytes
from app.integrationen.ki import ClaudeAdapter, KiKontext, PdfAuswertung, PdfZeile
from app.integrationen.ki.test import TestAdapter
from tests.hilfen import API, als, firma_anlegen
from tests.hilfen_angebote import (
    angebot_anlegen,
    als_versendet,
    ek_schluessel_in,
    grunddaten,
    pos,
    positionen,
    rechte_entziehen,
    sql,
)

pytestmark = pytest.mark.anforderung("A-06")

BEISPIEL = Path(__file__).resolve().parents[1] / "app" / "integrationen" / "beispieldaten" / "lieferantenangebot_beispiel.pdf"
KONTEXT = KiKontext(heute=date(2026, 12, 22))
ZAEHLEN = {
    "artikel": "SELECT count(*) FROM artikel",
    "dokument": "SELECT count(*) FROM dokument",
    "freigabe": "SELECT count(*) FROM freigabe",
    "ki_freigaben": "SELECT count(*) FROM freigabe WHERE typ = 'ki_angebot'",
    "positionen": "SELECT count(*) FROM angebot_position WHERE angebot_id = :a",
    "dokumente_angebot": "SELECT count(*) FROM dokument WHERE angebot_id = :a",
    "p6060": "SELECT count(*) FROM artikel WHERE upper(artikelnummer) = 'P6060-40'",
    "schiene_neu": "SELECT count(*) FROM artikel WHERE bezeichnung = 'Montageschiene Aluminium 3 M Lang'",
}


def _anzahl(name: str, **p) -> int:
    return sql(ZAEHLEN[name], **p)


def _hochladen(client, angebot_id, inhalt: bytes | None = None, mime="application/pdf", name="angebot_lieferant.pdf", **form):
    return client.post(f"{API}/angebote/{angebot_id}/lieferanten-pdf",
                       files={"datei": (name, BEISPIEL.read_bytes() if inhalt is None else inhalt, mime)},
                       data={k: str(v) for k, v in form.items()})


def _aufbau(client, mit_artikel: bool = True) -> dict:
    """Kunde, Lieferant (UID wie im PDF), Gruppen mit Faktoren, ein Artikel (Nummer in anderer Schreibung), Angebot."""
    d = grunddaten(client)
    lieferant = firma_anlegen(client, "Leuchten Muster GmbH", uid="ATU12345678")
    if mit_artikel:
        sql("INSERT INTO artikel (lieferant_firma_id, artikelnummer, bezeichnung, ek_listenpreis, einheit, produktgruppe_id) "
            "VALUES (:l, 'p6060-40', 'LED-Panel 60x60 4000K', 80, 'Stk', (SELECT id FROM produktgruppe WHERE code = 'leuchten'))",
            l=lieferant["id"])
    a = angebot_anlegen(client, d["firma"]["id"])
    positionen(client, a["id"], [pos("Planung Lichtberechnung", 1, vk_einzel=300, ek_einzel=100)])
    return {"kunde": d["firma"], "lieferant": lieferant, "angebot": a}


# ---------------------------------------------------------------- Adapter (12.13)


def test_a06_testadapter_liest_beispiel_pdf_lokal_mit_pypdf():
    a = TestAdapter().pdf_auslesen(BEISPIEL.read_bytes(), KONTEXT)
    assert a.lieferant_name == "Leuchten Muster GmbH" and a.lieferant_uid == "ATU12345678" and a.hinweise == []
    assert [(z.artikelnummer, z.menge, z.einheit, z.ek_einzel) for z in a.zeilen] == [
        ("P6060-40", Decimal("12"), "Stk", Decimal("84.50")), ("HB-150-840", Decimal("8"), "Stk", Decimal("189.00")),
        ("BM-360", Decimal("6"), "Stk", Decimal("32.90")), ("MS-ALU-3", Decimal("20"), "m", Decimal("7.45")),
        ("LS-DALI-64", Decimal("1"), "Stk", Decimal("1250.00"))]
    assert [z.bezeichnung for z in a.zeilen] == [z[1] for z in ZEILEN]
    # das Skript erzeugt dasselbe Ergebnis wie die abgelegte Datei
    assert [z.artikelnummer for z in TestAdapter().pdf_auslesen(pdf_bytes(), KONTEXT).zeilen] == [z.artikelnummer for z in a.zeilen]


def test_a06_testadapter_glaettet_deterministisch_ohne_zahlen_zu_aendern():
    roh = [z[1] for z in ZEILEN]
    g = TestAdapter().texte_glaetten(roh, KONTEXT)
    assert g == ["LED-Panel 60×60 4000K UGR<19", "LED-Hallenstrahler 150W 840 IP65", "Bewegungsmelder 360 Grad Deckenmontage",
                 "Montageschiene Aluminium 3M", "Lichtsteuerung DALI 64 Teilnehmer"]
    assert TestAdapter().texte_glaetten(roh, KONTEXT) == g and TestAdapter().texte_glaetten([], KONTEXT) == []
    from app.lieferanten_pdf import ziffern_gleich

    assert all(ziffern_gleich(r, x) for r, x in zip(roh, g))
    assert ziffern_gleich("LED 60X60", "LED 60×60")
    assert not ziffern_gleich("LED 60X60", "LED 6060") and not ziffern_gleich("150W 840", "150W 84")


def test_a06_testadapter_kaputtes_pdf_ergibt_hinweis():
    a = TestAdapter().pdf_auslesen(b"%PDF-1.4 kaputt", KONTEXT)
    assert a.zeilen == [] and a.hinweise


# ---------------------------------------------------------------- Hochladen


def test_a06_upload_liest_aus_wendet_faktor_an_und_legt_nur_freigabe_an(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["typ"] == "ki_angebot" and f["status"] == "offen" and f["bezug"]["id"] == x["angebot"]["id"]
    d = f["daten"]
    assert d["adapter"] == "test" and d["hinweise"] == []
    assert d["lieferant"] == {"firma_id": x["lieferant"]["id"], "name": "Leuchten Muster GmbH", "zuordnung": "uid",
                              "name_erkannt": "Leuchten Muster GmbH", "uid_erkannt": "ATU12345678"}
    p1, p2 = d["positionen"][0], d["positionen"][1]
    # Zeile 1: Artikel über Lieferant + Nummer (ohne Groß-/Kleinschreibung) gefunden, Produktgruppe aus dem Artikel, Faktor 1,45
    assert p1 == {**p1, "zeile": 1, "text_original": "LED-PL. 60X60 4000K UGR<19", "text": "LED-Panel 60×60 4000K UGR<19",
                  "artikelnummer": "P6060-40", "menge": 12.0, "einheit": "Stk", "ek_einzel": 84.5, "produktgruppe": "leuchten",
                  "faktor": 1.45, "faktor_quelle": "standard", "vk_einzel": 122.53, "artikel_aktion": "verknuepfen",
                  "hinweise": []}
    assert p1["artikel_id"] == sql("SELECT id FROM artikel WHERE artikelnummer = 'p6060-40'")
    assert p1["produktgruppe_quelle"] == "artikel"
    # Zeile 2: neuer Artikel; Produktgruppe als Vorschlag des KI-Adapters (12.16), damit Faktor und VK
    assert p2 == {**p2, "artikel_id": None, "artikel_aktion": "neu", "produktgruppe": "leuchten", "produktgruppe_quelle": "vorschlag",
                  "faktor": 1.45, "faktor_quelle": "standard", "vk_einzel": 274.05, "hinweise": ["gruppe_vorgeschlagen"]}
    # Zeilen 3 und 4: keine passende Gruppe, kein Faktor; Zeile 5 passt zur Gruppe lichtsteuerung (Name im Text)
    assert [(p["produktgruppe"], p["hinweise"]) for p in d["positionen"][2:]] == [
        (None, ["faktor_fehlt"]), (None, ["faktor_fehlt"]), ("lichtsteuerung", ["gruppe_vorgeschlagen"])]
    assert len(d["positionen"]) == 5
    # noch keine Positionen, aber das Dokument (Kategorie lieferanten_pdf) am Angebot
    assert _anzahl("positionen", a=x["angebot"]["id"]) == 1
    doc = sql("SELECT row_to_json(d) FROM (SELECT d.id, d.angebot_id, d.mime_typ, w.code AS kategorie FROM dokument d "
              "JOIN auswahlwert w ON w.id = d.kategorie_id) d")
    assert doc == {"id": d["dokument_id"], "angebot_id": x["angebot"]["id"], "mime_typ": "application/pdf", "kategorie": "lieferanten_pdf"}
    # dasselbe PDF noch einmal: 409 mit der offenen Freigabe
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 409 and r.json()["code"] == "pdf_vorhanden" and r.json()["details"]["freigabe_id"] == f["id"]
    assert _anzahl("ki_freigaben") == 1 and _anzahl("dokument") == 1


def test_a06_upload_rechte_und_sichtbarkeit(client, testnutzer):
    x = _aufbau(client)
    rechte_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    rechte_entziehen(client, "TVK", "angebot.bearbeiten")
    als(client, "TVK")
    assert _hochladen(client, x["angebot"]["id"]).status_code == 403
    als(client, "TGF")
    assert _hochladen(client, 999999).status_code == 404
    assert _anzahl("dokument") == 0 and _anzahl("freigabe") == 0


def test_a06_upload_nur_pdf_groesse_leer_gesperrt(client, testnutzer, monkeypatch):
    x = _aufbau(client)
    als(client, "TVK")
    aid = x["angebot"]["id"]
    r = _hochladen(client, aid, b"kein pdf", mime="application/pdf")
    assert r.status_code == 422 and r.json()["code"] == "kein_pdf"
    r = _hochladen(client, aid, mime="text/plain", name="x.txt")
    assert r.status_code == 422 and r.json()["code"] == "kein_pdf"
    r = _hochladen(client, aid, b"")
    assert r.status_code == 422 and r.json()["code"] == "pdf_leer"
    r = _hochladen(client, aid, pdf_bytes(zeilen=[]))   # PDF ohne erkennbare Positionen
    assert r.status_code == 422 and r.json()["code"] == "pdf_leer"
    import app.lieferanten_pdf as modul

    monkeypatch.setattr(modul, "MAX_BYTES", 100)
    r = _hochladen(client, aid)
    assert r.status_code == 413 and r.json()["code"] == "datei_zu_gross"
    monkeypatch.undo()
    als_versendet(aid)
    r = _hochladen(client, aid)
    assert r.status_code == 409 and r.json()["code"] == "angebot_gesperrt"
    assert _anzahl("dokument") == 0 and _anzahl("freigabe") == 0


def test_a06_lieferant_ueber_namen_oder_eingabe(client, testnutzer):
    x = _aufbau(client, mit_artikel=False)
    sql("UPDATE firma SET uid = NULL WHERE id = :f", f=x["lieferant"]["id"])
    als(client, "TVK")
    d = _hochladen(client, x["angebot"]["id"]).json()["daten"]
    assert d["lieferant"]["firma_id"] == x["lieferant"]["id"] and d["lieferant"]["zuordnung"] == "name"
    anderer = firma_anlegen(client, "Ganz Anderer Grosshandel KG")
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"], pdf_bytes(zeilen=ZEILEN[:2]), lieferant_firma_id=anderer["id"])
    assert r.status_code == 201, r.text
    assert r.json()["daten"]["lieferant"] == {**r.json()["daten"]["lieferant"], "firma_id": anderer["id"], "zuordnung": "eingabe"}


def test_a06_glaettung_mit_geaenderten_zahlen_wird_verworfen(client, testnutzer, monkeypatch):
    x = _aufbau(client)
    monkeypatch.setattr(TestAdapter, "texte_glaetten", lambda self, texte, k: [t.replace("60", "6O") for t in texte])
    als(client, "TVK")
    d = _hochladen(client, x["angebot"]["id"]).json()["daten"]
    assert d["positionen"][0]["text"] == "LED-PL. 60X60 4000K UGR<19" and "glaettung_verworfen" in d["positionen"][0]["hinweise"]
    assert "glaettung_verworfen" not in d["positionen"][1]["hinweise"]


# ---------------------------------------------------------------- Datenschutz KI_DOKUMENTE_EXTERN (12.8)


def test_a06_ohne_freigabe_geht_kein_pdf_an_externen_ki_dienst(client, testnutzer, monkeypatch):
    x = _aufbau(client)
    aufrufe: list[bytes] = []

    def spion(self, pdf, kontext):
        aufrufe.append(pdf)
        return PdfAuswertung(zeilen=[PdfZeile(bezeichnung="Testleuchte", menge=Decimal(1), ek_einzel=Decimal(10), artikelnummer="T-1")])

    monkeypatch.setattr(ClaudeAdapter, "pdf_auslesen", spion)
    monkeypatch.setattr(ClaudeAdapter, "texte_glaetten", lambda self, texte, k: list(texte))
    monkeypatch.setattr(ClaudeAdapter, "produktgruppe_vorschlagen", lambda self, texte, g, k: [None] * len(texte))
    e = einstellungen()
    monkeypatch.setattr(e, "ki_adapter", "anthropic")
    monkeypatch.setattr(e, "ki_dokumente_extern", False)
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 503 and r.json()["code"] == "adapter_nicht_konfiguriert"
    assert "KI_DOKUMENTE_EXTERN=true" in r.json()["meldung"]
    assert aufrufe == []                                        # das PDF hat den Adapter nie erreicht
    assert _anzahl("dokument") == 0 and _anzahl("freigabe") == 0
    # Gegenprobe: mit ausdrücklicher Freigabe geht es an den (hier simulierten) Dienst
    monkeypatch.setattr(e, "ki_dokumente_extern", True)
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 201 and len(aufrufe) == 1 and r.json()["daten"]["adapter"] == "anthropic"


def test_a06_externer_adapter_sperrt_dokumente_auch_selbst(monkeypatch):
    monkeypatch.setattr(einstellungen(), "ki_dokumente_extern", False)
    from app.integrationen.ki import GruppeAuswahl

    for methode, args in (("pdf_auslesen", (b"%PDF",)), ("texte_glaetten", (["x"],)),
                          ("produktgruppe_vorschlagen", (["x"], [GruppeAuswahl("leuchten", "Leuchten")]))):
        with pytest.raises(AdapterNichtKonfiguriert) as f:
            getattr(ClaudeAdapter(), methode)(*args, KONTEXT)
        assert "KI_DOKUMENTE_EXTERN" in f.value.meldung


def test_a06_lokale_ki_ist_nicht_betroffen_aber_noch_nicht_angebunden(client, testnutzer, monkeypatch):
    x = _aufbau(client)
    monkeypatch.setattr(einstellungen(), "ki_adapter", "ollama")
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 503 and r.json()["code"] == "adapter_nicht_konfiguriert"
    assert "KI_DOKUMENTE_EXTERN" not in r.json()["meldung"]


def test_a06_adapter_status_zeigt_dokumente_extern(client, testnutzer, monkeypatch):
    als(client, "TVK")
    ki = next(a for a in client.get(f"{API}/system/adapter").json()["adapter"] if a["dienst"] == "ki")
    assert ki["dokumente_extern"] is False and "A-06" in ki["kennungen"]
    monkeypatch.setattr(einstellungen(), "ki_dokumente_extern", True)
    ki = next(a for a in client.get(f"{API}/system/adapter").json()["adapter"] if a["dienst"] == "ki")
    assert ki["dokumente_extern"] is True


# ---------------------------------------------------------------- Entscheiden


def _entscheiden(client, fid, **daten):
    return client.post(f"{API}/freigaben/{fid}/entscheiden", json={"entscheidung": "freigeben", **daten})


KORREKTUR = [
    {"zeile": 2, "produktgruppe": "leuchten"},                                      # Faktor 1,45 aus der Gruppe
    {"zeile": 3, "vk_einzel": 55},                                                  # VK direkt
    {"zeile": 4, "weglassen": True},
    {"zeile": 5, "produktgruppe": "lichtsteuerung", "faktor": 1.5, "text": "DALI-Lichtsteuerung für 64 Teilnehmer"},
]


def test_a06_freigabe_haengt_positionen_an_und_legt_artikel_ohne_doppel_an(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    artikel_vorher = _anzahl("artikel")
    r = _entscheiden(client, f["id"], positionen=KORREKTUR, kommentar="geprüft")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "freigegeben" and r.json()["ergebnis_tabelle"] == "angebot" and r.json()["ergebnis_id"] == x["angebot"]["id"]
    g = client.get(f"{API}/angebote/{x['angebot']['id']}").json()
    ps = g["positionen"]
    assert [p["pos_nr"] for p in ps] == [1, 2, 3, 4, 5]                       # hinten angehängt
    neu = ps[1:]
    assert [(p["text"], p["menge"], p["ek_einzel"], p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in neu] == [
        ("LED-Panel 60×60 4000K UGR<19", 12.0, 84.5, 1.45, "standard", 122.53),
        ("LED-Hallenstrahler 150W 840 IP65", 8.0, 189.0, 1.45, "standard", 274.05),
        ("Bewegungsmelder 360 Grad Deckenmontage", 6.0, 32.9, None, None, 55.0),
        ("DALI-Lichtsteuerung für 64 Teilnehmer", 1.0, 1250.0, 1.5, "manuell", 1875.0)]
    # Artikel: Zeile 1 verknüpft (vorhanden), Zeilen 2, 3, 5 neu beim Lieferanten; Zeile 4 weggelassen
    assert _anzahl("artikel") == artikel_vorher + 3
    assert neu[0]["artikel"]["id"] == sql("SELECT id FROM artikel WHERE artikelnummer = 'p6060-40'")
    assert sql("SELECT string_agg(artikelnummer || '|' || bezeichnung || '|' || ek_listenpreis, ';' ORDER BY id) FROM artikel "
               "WHERE lieferant_firma_id = :l AND artikelnummer <> 'p6060-40'", l=x["lieferant"]["id"]) == (
        "HB-150-840|LED-Hallenstrahler 150W 840 IP65|189.0000;BM-360|Bewegungsmelder 360 Grad Deckenmontage|32.9000;"
        "LS-DALI-64|DALI-Lichtsteuerung für 64 Teilnehmer|1250.0000")
    # dasselbe PDF an einem zweiten Angebot: alle Artikel werden verknüpft, keiner doppelt angelegt
    a2 = angebot_anlegen(client, x["kunde"]["id"])
    f2 = _hochladen(client, a2["id"]).json()
    aktionen = [p["artikel_aktion"] for p in f2["daten"]["positionen"]]
    assert aktionen == ["verknuepfen", "verknuepfen", "verknuepfen", "neu", "verknuepfen"]
    r = _entscheiden(client, f2["id"], positionen=[{"zeile": 3, "vk_einzel": 55}, {"zeile": 4, "vk_einzel": 10.4}])
    assert r.status_code == 200, r.text
    assert _anzahl("artikel") == artikel_vorher + 4                        # nur MS-ALU-3 kam dazu
    assert _anzahl("p6060") == 1


def test_a06_ohne_preis_bleibt_freigabe_offen(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    r = _entscheiden(client, f["id"])                                     # Zeilen 3 und 4 ohne Faktor und ohne VK (12.16)
    assert r.status_code == 422 and r.json()["code"] == "preis_fehlt" and r.json()["details"]["pos_nr"] == 3
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f["id"]) == "offen"
    assert _anzahl("positionen", a=x["angebot"]["id"]) == 1 and _anzahl("artikel") == 1
    r = _entscheiden(client, f["id"], positionen=[{"zeile": 9}])
    assert r.status_code == 422 and r.json()["code"] == "validierung"


def test_a06_angebot_gesperrt_bleibt_offen_und_ablehnen_ohne_positionen(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    als_versendet(x["angebot"]["id"])
    r = _entscheiden(client, f["id"], positionen=KORREKTUR)
    assert r.status_code == 409 and r.json()["code"] == "angebot_gesperrt"
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f["id"]) == "offen"
    r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "falsches PDF"})
    assert r.status_code == 200 and r.json()["status"] == "abgelehnt"
    assert _anzahl("positionen", a=x["angebot"]["id"]) == 1
    assert _anzahl("dokumente_angebot", a=x["angebot"]["id"]) == 1          # Dokument bleibt


def test_a06_entscheiden_nur_mit_ek_recht_und_daten_ohne_ek(client, testnutzer):
    x = _aufbau(client)
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    rechte_entziehen(client, "TVK", "preise.ek_sehen")
    als(client, "TVK")
    g = client.get(f"{API}/freigaben/{f['id']}")
    assert g.status_code == 200 and ek_schluessel_in(g.json()) == []          # R-02: kein EK, Faktor, Marge
    assert g.json()["daten"]["positionen"][0]["text"] == "LED-Panel 60×60 4000K UGR<19"
    for entscheidung in ("freigeben", "ablehnen"):
        r = client.post(f"{API}/freigaben/{f['id']}/entscheiden", json={"entscheidung": entscheidung})
        assert r.status_code == 403 and r.json()["code"] == "ek_recht_noetig"
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f["id"]) == "offen"
    # TEA sieht die Firma nicht: 404
    als(client, "TEA")
    assert client.get(f"{API}/freigaben/{f['id']}").status_code == 404


def test_a06_artikel_ohne_nummer_aehnliche_und_doppelte(client, testnutzer, monkeypatch):
    x = _aufbau(client, mit_artikel=False)
    lid = x["lieferant"]["id"]
    sql("INSERT INTO artikel (lieferant_firma_id, bezeichnung, einheit) VALUES (:l, 'Montageschiene Aluminium 3 m', 'm'), "
        "(:l, 'Abdeckkappe Weiss', 'Stk')", l=lid)
    zeilen = [PdfZeile(bezeichnung="MONTAGESCHIENE ALU 3 M LANG", menge=Decimal(5), einheit="m", ek_einzel=Decimal("7.45")),
              PdfZeile(bezeichnung="ABDECKKAPPE WEISS", menge=Decimal(10), ek_einzel=Decimal("0.80"))]
    monkeypatch.setattr(TestAdapter, "pdf_auslesen", lambda self, pdf, k: PdfAuswertung(
        zeilen=zeilen, lieferant_name="Leuchten Muster GmbH", lieferant_uid="ATU12345678"))
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    p1, p2 = f["daten"]["positionen"]
    assert p1["artikel_aktion"] == "keiner" and p1["artikel_kandidaten"][0]["bezeichnung"] == "Montageschiene Aluminium 3 m"
    assert p2["artikel_aktion"] == "verknuepfen" and p2["artikel_id"] is not None          # gleiche Bezeichnung
    preise = [{"zeile": 1, "vk_einzel": 11}, {"zeile": 2, "vk_einzel": 1.5}]
    r = _entscheiden(client, f["id"], positionen=[{**preise[0], "artikel_aktion": "neu"}, preise[1]])
    assert r.status_code == 409 and r.json()["code"] == "aehnliche_artikel" and r.json()["details"]["zeile"] == 1
    r = _entscheiden(client, f["id"], positionen=[preise[0], {**preise[1], "artikel_aktion": "neu"}])
    assert r.status_code == 409 and r.json()["code"] == "artikel_doppelt" and r.json()["details"]["zeile"] == 2
    assert sql("SELECT status FROM freigabe WHERE id = :f", f=f["id"]) == "offen" and _anzahl("artikel") == 2
    r = _entscheiden(client, f["id"], positionen=[{**preise[0], "artikel_aktion": "neu"}, preise[1]], aehnliche_bestaetigt=True)
    assert r.status_code == 200, r.text
    assert _anzahl("artikel") == 3 and _anzahl("schiene_neu") == 1


@pytest.mark.anforderung("T-08")
def test_a06_t08_mcp_token_darf_kein_pdf_hochladen(client, testnutzer):
    x = _aufbau(client)
    als(client, "TGF")
    h = {"Authorization": f"Bearer {client.post(f'{API}/auth/token', json={'name': 'Claude Desktop', 'art': 'mcp'}).json()['token']}"}
    client.cookies.clear()
    r = client.post(f"{API}/angebote/{x['angebot']['id']}/lieferanten-pdf", headers=h,
                    files={"datei": ("a.pdf", BEISPIEL.read_bytes(), "application/pdf")})
    assert r.status_code == 403 and r.json()["code"] == "mcp_nur_ueber_entwurf"
    assert _anzahl("dokument") == 0


# ---------------------------------------------------------------- Produktgruppe als Vorschlag der KI (12.16, Befund B-A1)


def _nur_leuchten_aktiv():
    sql("UPDATE produktgruppe SET aktiv = (code = 'leuchten')")


def test_a06_testadapter_schlaegt_gruppe_nur_bei_genau_einem_treffer_vor():
    from app.integrationen.ki import GruppeAuswahl as G

    texte = ["LED-Panel 60×60 4000K", "LED-Hallenstrahler 150W", "Bewegungsmelder 360 Grad", "Montageschiene Aluminium 3M",
             "Lichtsteuerung DALI 64 Teilnehmer", "Ledertasche", "Spot mit Dimmer"]
    assert TestAdapter().produktgruppe_vorschlagen(texte, [G("leuchten", "Leuchten")], KONTEXT) == [
        "leuchten", "leuchten", None, None, None, None, "leuchten"]
    # Stichwortliste steuerung gilt nur, wenn die Gruppe übergeben wird; mehrere Treffer ergeben None
    assert TestAdapter().produktgruppe_vorschlagen(texte, [G("leuchten", "Leuchten"), G("steuerung", "Steuerung")], KONTEXT) == [
        "leuchten", "leuchten", "steuerung", None, "steuerung", None, None]
    # Name der Gruppe als Teilwort
    assert TestAdapter().produktgruppe_vorschlagen(["Kabelzubehör Set"], [G("zubehoer", "Zubehör")], KONTEXT) == ["zubehoer"]
    assert TestAdapter().produktgruppe_vorschlagen([], [G("leuchten", "Leuchten")], KONTEXT) == []


def test_a06_beispiel_pdf_ohne_artikel_gruppe_als_vorschlag_mit_faktor(client, testnutzer, monkeypatch):
    x = _aufbau(client, mit_artikel=False)
    _nur_leuchten_aktiv()
    aufrufe = []
    echt = TestAdapter.produktgruppe_vorschlagen

    def spion(self, texte, gruppen, kontext):
        aufrufe.append((list(texte), [(g.code, g.name) for g in gruppen]))
        return echt(self, texte, gruppen, kontext)

    monkeypatch.setattr(TestAdapter, "produktgruppe_vorschlagen", spion)
    als(client, "TVK")
    d = _hochladen(client, x["angebot"]["id"]).json()["daten"]
    # an den Adapter gehen nur die geglätteten Texte und Code/Name der aktiven Gruppen
    assert aufrufe == [([p["text"] for p in d["positionen"]], [("leuchten", "Leuchten")])]
    assert d["hinweise"] == []
    werte = [(p["produktgruppe"], p["produktgruppe_quelle"], p["faktor"], p["faktor_quelle"], p["vk_einzel"], p["hinweise"])
             for p in d["positionen"]]
    assert werte == [
        ("leuchten", "vorschlag", 1.45, "standard", 122.53, ["gruppe_vorgeschlagen"]),
        ("leuchten", "vorschlag", 1.45, "standard", 274.05, ["gruppe_vorgeschlagen"]),
        (None, None, None, None, None, ["faktor_fehlt"]),
        (None, None, None, None, None, ["faktor_fehlt"]),
        (None, None, None, None, None, ["faktor_fehlt"])]


def test_a06_gruppe_aus_artikel_hat_vorrang_und_wird_nicht_vorgeschlagen(client, testnutzer, monkeypatch):
    x = _aufbau(client)                                    # Zeile 1 hat einen Artikel mit Gruppe leuchten
    aufrufe = []
    echt = TestAdapter.produktgruppe_vorschlagen
    monkeypatch.setattr(TestAdapter, "produktgruppe_vorschlagen",
                        lambda self, t, g, k: aufrufe.append(list(t)) or echt(self, t, g, k))
    als(client, "TVK")
    d = _hochladen(client, x["angebot"]["id"]).json()["daten"]
    assert len(aufrufe) == 1 and len(aufrufe[0]) == 4 and "LED-Panel 60×60 4000K UGR<19" not in aufrufe[0]
    p1 = d["positionen"][0]
    assert (p1["produktgruppe"], p1["produktgruppe_quelle"], p1["hinweise"]) == ("leuchten", "artikel", [])


def test_a06_kein_aufruf_ohne_aktive_gruppen(client, testnutzer, monkeypatch):
    x = _aufbau(client, mit_artikel=False)
    sql("UPDATE produktgruppe SET aktiv = false")
    aufrufe = []
    monkeypatch.setattr(TestAdapter, "produktgruppe_vorschlagen", lambda self, t, g, k: aufrufe.append(t) or [None] * len(t))
    als(client, "TVK")
    d = _hochladen(client, x["angebot"]["id"]).json()["daten"]
    assert aufrufe == [] and all(p["produktgruppe"] is None and p["produktgruppe_quelle"] is None for p in d["positionen"])


@pytest.mark.parametrize("antwort", ["unbekannt", "laenge", "keine_liste"])
def test_a06_unbrauchbarer_gruppenvorschlag_wird_verworfen(client, testnutzer, monkeypatch, antwort):
    x = _aufbau(client, mit_artikel=False)

    def falsch(self, texte, gruppen, kontext):
        if antwort == "unbekannt":
            return ["gibt_es_nicht"] + ["leuchten"] * (len(texte) - 1)
        if antwort == "laenge":
            return ["leuchten"]
        return "leuchten"

    monkeypatch.setattr(TestAdapter, "produktgruppe_vorschlagen", falsch)
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 201, r.text
    d = r.json()["daten"]
    p1 = d["positionen"][0]
    assert (p1["produktgruppe"], p1["produktgruppe_quelle"], p1["faktor"], p1["vk_einzel"]) == (None, None, None, None)
    if antwort == "unbekannt":
        assert p1["hinweise"] == ["gruppe_vorschlag_verworfen", "faktor_fehlt"] and d["hinweise"] == []
        assert d["positionen"][1]["produktgruppe"] == "leuchten" and d["positionen"][1]["hinweise"] == ["gruppe_vorgeschlagen"]
    else:
        assert d["hinweise"] == ["gruppe_vorschlag_verworfen"]
        assert all(p["produktgruppe"] is None and p["hinweise"] == ["faktor_fehlt"] for p in d["positionen"])


def test_a06_gruppenvorschlag_hinter_der_datenschutz_sperre(client, testnutzer, monkeypatch):
    x = _aufbau(client, mit_artikel=False)
    aufrufe = []
    monkeypatch.setattr(ClaudeAdapter, "pdf_auslesen", lambda self, pdf, k: PdfAuswertung(
        zeilen=[PdfZeile(bezeichnung="LED Testleuchte", menge=Decimal(1), ek_einzel=Decimal(10), artikelnummer="T-1")]))
    monkeypatch.setattr(ClaudeAdapter, "texte_glaetten", lambda self, texte, k: list(texte))
    monkeypatch.setattr(ClaudeAdapter, "produktgruppe_vorschlagen", lambda self, t, g, k: aufrufe.append(t) or ["leuchten"])
    e = einstellungen()
    monkeypatch.setattr(e, "ki_adapter", "anthropic")
    monkeypatch.setattr(e, "ki_dokumente_extern", False)
    als(client, "TVK")
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 503 and r.json()["code"] == "adapter_nicht_konfiguriert" and aufrufe == []
    monkeypatch.setattr(e, "ki_dokumente_extern", True)
    r = _hochladen(client, x["angebot"]["id"])
    assert r.status_code == 201 and aufrufe == [["LED Testleuchte"]]
    assert r.json()["daten"]["positionen"][0]["produktgruppe_quelle"] == "vorschlag"


def test_a06_entscheiden_vorrang_korrektur_artikel_vorschlag(client, testnutzer):
    x = _aufbau(client, mit_artikel=False)
    _nur_leuchten_aktiv()
    zub = sql("INSERT INTO artikel (lieferant_firma_id, artikelnummer, bezeichnung, ek_listenpreis, produktgruppe_id) VALUES "
              "(:l, 'Z-1', 'Zubehörteil', 5, (SELECT id FROM produktgruppe WHERE code = 'zubehoer')) RETURNING id",
              l=x["lieferant"]["id"])
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    v = {p["zeile"]: p for p in f["daten"]["positionen"]}
    r = _entscheiden(client, f["id"], positionen=[
        # Zeile 1: Korrektur null gewinnt gegen den Vorschlag (VK direkt, sonst fehlt der Preis)
        {"zeile": 1, "produktgruppe": None, "vk_einzel": 100},
        # Zeile 2: anders gewählter Artikel mit Gruppe gewinnt gegen den Vorschlag (ohne Korrektur der Gruppe)
        {"zeile": 2, "artikel_aktion": "verknuepfen", "artikel_id": zub, "faktor": v[2]["faktor"], "vk_einzel": v[2]["vk_einzel"]},
        # Zeile 3: nur die Gruppe geändert, Faktor/VK unverändert aus dem Vorschlag mitgesendet -> Faktor der neuen Gruppe
        {"zeile": 3, "produktgruppe": "zubehoer", "faktor": v[3]["faktor"], "vk_einzel": v[3]["vk_einzel"]},
        {"zeile": 4, "weglassen": True}, {"zeile": 5, "weglassen": True}])
    assert r.status_code == 200, r.text
    ps = client.get(f"{API}/angebote/{x['angebot']['id']}").json()["positionen"][1:]
    assert [((p["produktgruppe"] or {}).get("code"), p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in ps] == [
        (None, None, None, 100.0), ("zubehoer", 1.5, "standard", 283.5), ("zubehoer", 1.5, "standard", 49.35)]
    # neu angelegte Artikel tragen die bestätigte Gruppe (Zeile 3: Korrektur); Zeile 1 ohne Gruppe
    assert sql("SELECT string_agg(artikelnummer || '|' || coalesce(g.code, '-'), ';' ORDER BY a.id) FROM artikel a "
               "LEFT JOIN produktgruppe g ON g.id = a.produktgruppe_id WHERE a.lieferant_firma_id = :l AND artikelnummer <> 'Z-1'",
               l=x["lieferant"]["id"]) == "P6060-40|-;BM-360|zubehoer"


def test_a06_entscheiden_ohne_korrektur_neuer_artikel_bekommt_vorgeschlagene_gruppe(client, testnutzer):
    x = _aufbau(client, mit_artikel=False)
    _nur_leuchten_aktiv()
    als(client, "TVK")
    f = _hochladen(client, x["angebot"]["id"]).json()
    r = _entscheiden(client, f["id"], positionen=[{"zeile": 1}, {"zeile": 3, "weglassen": True}, {"zeile": 4, "weglassen": True},
                                                  {"zeile": 5, "weglassen": True}])
    assert r.status_code == 200, r.text
    ps = client.get(f"{API}/angebote/{x['angebot']['id']}").json()["positionen"][1:]
    assert [(p["produktgruppe"]["code"], p["faktor"], p["faktor_quelle"]) for p in ps] == [
        ("leuchten", 1.45, "standard"), ("leuchten", 1.45, "standard")]
    assert sql("SELECT string_agg(a.artikelnummer || '|' || g.code, ';' ORDER BY a.id) FROM artikel a "
               "JOIN produktgruppe g ON g.id = a.produktgruppe_id WHERE a.lieferant_firma_id = :l",
               l=x["lieferant"]["id"]) == "P6060-40|leuchten;HB-150-840|leuchten"
