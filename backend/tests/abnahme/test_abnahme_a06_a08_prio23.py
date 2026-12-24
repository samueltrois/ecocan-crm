"""Abnahme A-06 bis A-08 (Prio 2/3) und R-02 für Block A: KI liest Lieferanten-PDF (Testadapter), E-Mail-Vorlagen und
Textbausteine, Nachfass, Öffnung, digitale Annahme; Einkaufspreise ohne Recht in keiner Antwort.
Kriterien aus dem Wortlaut von ANFORDERUNGEN.md; angesprochen wird die REST-API aus backend/API-VERTRAG.md.
Nur erfundene Testdaten [T-07].

Auslöser außerhalb der API: der Worker-Job `nachfass_versenden(stichtag)` und `jobs_registrieren(planer)` aus
`app.worker.jobs` sowie der Mail-Testadapter (`TestVersand.GESENDET`), siehe docs/abnahme-block-a.md."""

import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.worker.jobs import jobs_registrieren, nachfass_versenden
from tests.abnahme._angebot_basis import (
    API,
    als,
    angebot,
    annahme_token,
    code,
    einstellung,
    exportieren,
    gesendet,
    gesendet_leeren,
    gruppe,
    kunde,
    lesen,
    pixel_token,
    pos,
    positionen,
    tag,
    versenden,
)
from tests.abnahme._basis import benachrichtigungen, neue_firma, projekt_neu, rechte_setzen

BEISPIEL_PDF = Path(__file__).resolve().parents[2] / "app" / "integrationen" / "beispieldaten" / "lieferantenangebot_beispiel.pdf"


def _stichtag(tage: int) -> date:
    return date.today() + timedelta(days=tage)


def _versandfertig(client, name="Annahme Kunde GmbH", kuerzel="TVK", **weitere) -> tuple[dict, dict]:
    """Angebot über der Mindestmarge mit Ansprechpartner (12 × 129 € = 1.548,00 €, EK 84,50)."""
    f, b = kunde(client, name)
    a = angebot(client, f["id"], kuerzel=kuerzel, ansprechpartner_id=b, **weitere)
    positionen(client, a["id"], [pos("LED-Panel 60×60, 4000 K", menge=12, ek=84.5, vk=129)])
    return a, f


def _pdf_hochladen(client, angebot_id, lieferant_id=None, inhalt=None, name="lieferant.pdf", mime="application/pdf"):
    daten = {"lieferant_firma_id": str(lieferant_id)} if lieferant_id else {}
    return client.post(
        f"{API}/angebote/{angebot_id}/lieferanten-pdf",
        files={"datei": (name, inhalt if inhalt is not None else BEISPIEL_PDF.read_bytes(), mime)},
        data=daten,
    )


# ---------------------------------------------------------------- A-06 KI liest Lieferanten-PDF


def test_abnahme_a06_pdf_auslesen_faktor_anwenden_texte_glaetten(client, testnutzer):
    """[A-06] KI liest das PDF aus, wendet den Faktor an, glättet Texte (Zahlen bleiben) – als Vorschlag zur Freigabe."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    lief = neue_firma(client, "Leuchten Muster GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/artikel", json={"lieferant_firma_id": lief["id"], "artikelnummer": "P6060-40", "bezeichnung": "LED-Panel 60x60 4000K",
                                            "produktgruppe": "leuchten", "ek_listenpreis": 80})
    assert r.status_code == 201, r.text
    art = r.json()
    f, _ = kunde(client, "PDF Kunde GmbH")
    a = angebot(client, f["id"])
    r = _pdf_hochladen(client, a["id"], lief["id"])
    assert r.status_code == 201, r.text
    fr = r.json()
    assert fr["typ"] == "ki_angebot" and fr["status"] == "offen"
    zeilen = fr["daten"]["positionen"]
    assert len(zeilen) == 5, zeilen
    z1 = zeilen[0]
    # Auslesen: Nummer, Menge, EK
    assert (z1["artikelnummer"], z1["menge"], z1["ek_einzel"]) == ("P6060-40", 12, 84.5)
    assert zeilen[4]["ek_einzel"] == 1250.0 and zeilen[3]["einheit"] == "m"
    # Faktor angewendet: Standardfaktor der Gruppe des Artikels, VK = 84,50 × 1,45
    assert (z1["artikel_id"], z1["produktgruppe"], z1["faktor"], z1["faktor_quelle"], z1["vk_einzel"]) == (art["id"], "leuchten", 1.45, "standard", 122.53)
    # Geglättet: anderer Text als das Original, keine Ziffern verloren
    for z in zeilen:
        assert z["text"] and z["text_original"]
        assert re.findall(r"\d+", z["text_original"]) == re.findall(r"\d+", z["text"]) or "glaettung_verworfen" in z["hinweise"]
    assert z1["text_original"].startswith("LED-PL. 60X60 4000K") and z1["text"] != z1["text_original"] and "LED-Panel" in z1["text"]
    assert sum(z["text"] != z["text_original"] for z in zeilen) == 5  # jede Zeile geglättet
    # Ohne menschliche Freigabe ist nichts im Angebot
    x = lesen(client, a["id"])
    assert x["positionen"] == []
    # Freigabe durch einen Menschen (dieselbe Person darf, A-06 verlangt einen Menschen)
    korrekturen = [{"zeile": 2, "produktgruppe": "leuchten"}, {"zeile": 3, "weglassen": True}, {"zeile": 4, "weglassen": True},
                   {"zeile": 5, "weglassen": True}]
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben", "positionen": korrekturen})
    assert r.status_code == 200, r.text
    ps = lesen(client, a["id"])["positionen"]
    assert len(ps) == 2
    assert (ps[0]["ek_einzel"], ps[0]["faktor"], ps[0]["vk_einzel"], ps[0]["artikel"]["id"]) == (84.5, 1.45, 122.53, art["id"])
    # Zeile 2 hatte keinen Artikel; nach Zuordnung der Gruppe wendet der Server den Faktor an: 189 × 1,45 = 274,05
    assert (ps[1]["ek_einzel"], ps[1]["faktor"], ps[1]["faktor_quelle"], ps[1]["vk_einzel"]) == (189.0, 1.45, "standard", 274.05)
    assert ps[0]["text"] == z1["text"]


def test_abnahme_a06_neue_produkte_gruppe_vorgeschlagen_faktor_angewendet(client, testnutzer):
    """[A-06] Ohne Artikel im Stamm schlägt die KI die Produktgruppe vor, der Server wendet den Faktor an; ohne passende
    Gruppe kein erfundener Preis (Nachprüfung Befund B-A1)."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, _ = kunde(client, "PDF Ohne Artikel GmbH")
    a = angebot(client, f["id"])
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 201, r.text
    fr = r.json()
    z = fr["daten"]["positionen"]
    # Zeile 1 (LED-Panel) und 2 (LED-Hallenstrahler): Vorschlag leuchten, Faktor 1,45 angewendet
    for zeile, vk in ((z[0], 122.53), (z[1], 274.05)):
        assert zeile["artikel_id"] is None
        assert (zeile["produktgruppe"], zeile["produktgruppe_quelle"], zeile["faktor"], zeile["faktor_quelle"], zeile["vk_einzel"]) == \
            ("leuchten", "vorschlag", 1.45, "standard", vk), zeile
        assert "gruppe_vorgeschlagen" in zeile["hinweise"] and "faktor_fehlt" not in zeile["hinweise"]
    # Zeilen 3-5: keine passende Gruppe -> kein Faktor, kein VK, kein geratener Preis
    for zeile in z[2:]:
        assert zeile["produktgruppe"] is None and zeile["produktgruppe_quelle"] is None
        assert zeile["faktor"] is None and zeile["vk_einzel"] is None and "faktor_fehlt" in zeile["hinweise"], zeile
    # Ohne Freigabe nichts im Angebot; Freigabe mit Zeilen ohne Preis -> 422, Freigabe bleibt offen
    assert lesen(client, a["id"])["positionen"] == []
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 422 and code(r) == "preis_fehlt"
    assert lesen(client, a["id"])["positionen"] == []
    # Mensch bestätigt den Vorschlag (ohne Korrektur) und lässt die Zeilen ohne Preis weg
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben", "positionen": [
        {"zeile": 3, "weglassen": True}, {"zeile": 4, "weglassen": True}, {"zeile": 5, "weglassen": True}]})
    assert r.status_code == 200, r.text
    ps = lesen(client, a["id"])["positionen"]
    assert [(p["produktgruppe"]["code"], p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in ps] == \
        [("leuchten", 1.45, "standard", 122.53), ("leuchten", 1.45, "standard", 274.05)]


def test_abnahme_a06_vorschlag_mit_drei_gruppen_mensch_korrigiert(client, testnutzer):
    """[A-06] Mit drei Gruppen: Lichtsteuerung wird erkannt; der Mensch kann jede vorgeschlagene Gruppe ändern oder
    entfernen, der Server rechnet dann neu (Korrektur > Artikel > Vorschlag)."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    gruppe(client, "lichtsteuerung", "Lichtsteuerung", 1.40, 1.25)
    gruppe(client, "zubehoer", "Zubehör", 1.50, 1.35)
    f, _ = kunde(client, "PDF Drei Gruppen GmbH")
    a = angebot(client, f["id"])
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 201, r.text
    fr = r.json()
    z = fr["daten"]["positionen"]
    assert [x["produktgruppe"] for x in z[:2]] == ["leuchten", "leuchten"]
    assert (z[4]["produktgruppe"], z[4]["produktgruppe_quelle"], z[4]["faktor"], z[4]["vk_einzel"]) == ("lichtsteuerung", "vorschlag", 1.4, 1750.0)
    for x in z:  # jede Zeile: entweder Gruppe mit Faktor und VK oder keine Gruppe und faktor_fehlt
        if x["produktgruppe"]:
            assert x["vk_einzel"] is not None and x["faktor_quelle"] == "standard"
        else:
            assert x["vk_einzel"] is None and "faktor_fehlt" in x["hinweise"]
    # Korrekturen: Zeile 1 andere Gruppe (Faktor/VK unverändert mitgesendet -> neu gerechnet), Zeile 2 Gruppe entfernt
    # mit direktem VK, Zeile 3 und 4 Gruppe zugeordnet, Zeile 5 wie vorgeschlagen
    korr = [dict(z[0], produktgruppe="zubehoer"),
            {"zeile": 2, "produktgruppe": None, "vk_einzel": 250},
            {"zeile": 3, "produktgruppe": "lichtsteuerung"},
            {"zeile": 4, "produktgruppe": "zubehoer"}]
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben", "positionen": korr})
    assert r.status_code == 200, r.text
    ps = lesen(client, a["id"])["positionen"]
    ist = [((p["produktgruppe"] or {}).get("code"), p["faktor"], p["faktor_quelle"], p["vk_einzel"]) for p in ps]
    assert ist == [("zubehoer", 1.5, "standard", 126.75),          # 84,50 × 1,50
                   (None, None, None, 250.0),                      # VK direkt, ohne Gruppe
                   ("lichtsteuerung", 1.4, "standard", 46.06),    # 32,90 × 1,40
                   ("zubehoer", 1.5, "standard", 11.18),          # 7,45 × 1,50 = 11,175
                   ("lichtsteuerung", 1.4, "standard", 1750.0)], ist
    # neu angelegte Artikel bekommen die bestätigte Gruppe in den Stamm
    arts = {x["artikelnummer"]: x for x in client.get(f"{API}/artikel", params={"pro_seite": 100}).json()["eintraege"]}
    assert arts["P6060-40"]["produktgruppe"]["code"] == "zubehoer"
    assert arts["LS-DALI-64"]["produktgruppe"]["code"] == "lichtsteuerung"


def test_abnahme_a06_vorschlag_projektfaktor_inaktive_gruppe_und_datenschutz(client, testnutzer, umgebung):
    """[A-06] [A-02] Vorgeschlagene Gruppe nutzt den Projektfaktor; inaktive Gruppen werden nicht vorgeschlagen;
    die Datenschutz-Sperre gilt auch für den Vorschlag."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    gid = gruppe(client, "lichtsteuerung", "Lichtsteuerung", 1.40, 1.25)
    als(client, "TGF")
    assert client.patch(f"{API}/produktgruppen/{gid}", json={"aktiv": False}).status_code == 200
    f, _ = kunde(client, "PDF Projekt GmbH")
    pr = projekt_neu(client, "Halle PDF A-06", vertriebsweg="direkt")
    als(client, "TVK")
    client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    a = angebot(client, f["id"], projekt_id=pr["id"])
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 201, r.text
    z = r.json()["daten"]["positionen"]
    assert (z[0]["produktgruppe"], z[0]["faktor"], z[0]["faktor_quelle"], z[0]["vk_einzel"]) == ("leuchten", 1.38, "projekt", 116.61)
    assert z[4]["produktgruppe"] is None and "faktor_fehlt" in z[4]["hinweise"]  # lichtsteuerung inaktiv
    a2 = angebot(client, f["id"])
    umgebung(KI_ADAPTER="anthropic", KI_DOKUMENTE_EXTERN="false")
    r = _pdf_hochladen(client, a2["id"])
    assert r.status_code == 503 and code(r) == "adapter_nicht_konfiguriert"


def test_abnahme_a06_ablehnung_rechte_und_grenzen(client, testnutzer):
    """[A-06] Ablehnung legt nichts an; ohne EK-Recht weder Upload noch Freigabe; kein PDF / doppeltes PDF abgelehnt."""
    f, _ = kunde(client, "PDF Grenzen GmbH")
    a = angebot(client, f["id"])
    r = _pdf_hochladen(client, a["id"], inhalt=b"kein pdf", name="x.pdf")
    assert r.status_code == 422 and code(r) == "kein_pdf"
    r = _pdf_hochladen(client, a["id"], inhalt=b"%PDF-1.4 nur Text", name="x.txt", mime="text/plain")
    assert r.status_code == 422
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 201, r.text
    fr = r.json()
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 409 and code(r) == "pdf_vorhanden"
    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 403
    f2, _ = kunde(client, "PDF Grenzen Zwei GmbH")
    a2 = angebot(client, f2["id"], kuerzel="TID")
    als(client, "TVK")
    assert _pdf_hochladen(client, a2["id"]).status_code == 403
    als(client, "TEA")
    assert _pdf_hochladen(client, a2["id"]).status_code in (403, 404)
    als(client, "TID")
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "falsches PDF"})
    assert r.status_code == 200, r.text
    assert lesen(client, a["id"])["positionen"] == []


def test_abnahme_a06_externe_ki_nur_mit_freigabe_datenschutz(client, testnutzer, umgebung):
    """[A-06] Echte KI konfigurierbar; ein externer Dienst bekommt Lieferanten-PDFs nur mit KI_DOKUMENTE_EXTERN=true (503)."""
    f, _ = kunde(client, "PDF Extern GmbH")
    a = angebot(client, f["id"])
    umgebung(KI_ADAPTER="anthropic", KI_DOKUMENTE_EXTERN="false")
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 503 and code(r) == "adapter_nicht_konfiguriert"
    assert "KI_DOKUMENTE_EXTERN" in r.text
    als(client, "TVK")
    doks = client.get(f"{API}/dokumente", params={"angebot_id": a["id"]}).json()
    assert (doks if isinstance(doks, list) else doks["eintraege"]) == []  # nichts gespeichert
    umgebung(KI_ADAPTER="anthropic", KI_DOKUMENTE_EXTERN="true", KI_API_KEY="")
    r = _pdf_hochladen(client, a["id"])
    assert r.status_code == 503  # ohne Zugangsdaten nicht konfiguriert


# ---------------------------------------------------------------- A-07 E-Mail-Vorlagen und Textbausteine


def test_abnahme_a07_vorlagen_und_textbausteine_pflegen(client, testnutzer):
    """[A-07] E-Mail-Vorlagen, Nachfass-Vorlagen und Textbausteine anlegen, ändern, listen; nur mit eigenem Recht."""
    als(client, "TVK")
    neu = {"art": "textbaustein", "name": "Einleitung Hallen", "betreff": None,
           "inhalt": "{{briefanrede}}, gerne bieten wir für {{firma.name}} an:"}
    r = client.post(f"{API}/textvorlagen", json=neu)
    assert r.status_code == 403
    als(client, "TID")
    r = client.post(f"{API}/textvorlagen", json=neu)
    assert r.status_code == 201, r.text
    tb = r.json()
    r = client.post(f"{API}/textvorlagen", json=neu)
    assert r.status_code == 409 and code(r) == "name_doppelt"
    r = client.post(f"{API}/textvorlagen", json=dict(neu, name="Kaputt", inhalt="{{gibt.es.nicht}}"))
    assert r.status_code == 422 and code(r) == "platzhalter_unbekannt"
    r = client.post(f"{API}/textvorlagen", json=dict(neu, name="Mailing-Platzhalter", inhalt="{{abmelde_link}}"))
    assert r.status_code == 422  # Textbaustein nur mit Platzhaltern der Verwendung angebot
    for art, name in (("email", "Angebot Hallen"), ("nachfass", "Nachfass freundlich")):
        r = client.post(f"{API}/textvorlagen", json={"art": art, "name": name, "betreff": "Ihr Angebot {{angebot.nummer}}",
                                                    "inhalt": "{{briefanrede}}, anbei {{angebot.nummer}}.", "ist_standard": True})
        assert r.status_code == 201, r.text
    r = client.patch(f"{API}/textvorlagen/{tb['id']}", json={"inhalt": "{{briefanrede}}, wie besprochen:"})
    assert r.status_code == 200 and r.json()["inhalt"] == "{{briefanrede}}, wie besprochen:"
    als(client, "TVK")  # lesen darf, wer Angebote bearbeitet
    alle = client.get(f"{API}/textvorlagen").json()
    arten = {v["art"] for v in alle}
    assert {"email", "nachfass", "textbaustein"} <= arten
    nur_tb = client.get(f"{API}/textvorlagen", params={"art": "textbaustein"}).json()
    assert [v["name"] for v in nur_tb] == ["Einleitung Hallen"]
    p = client.get(f"{API}/textvorlagen/platzhalter", params={"verwendung": "angebot"})
    assert p.status_code == 200 and "angebot.annahme_link" in p.json() and "angebot.summe_netto" in p.json()


def test_abnahme_a07_versand_aus_vorlage_mit_platzhaltern(client, testnutzer, startvorlagen):
    """[A-07] Angebotsmail aus einer Vorlage: Platzhalter ersetzt (Betrag 1.548,00 €), Link zur Annahme, Verlauf, Reply-To."""
    gesendet_leeren()
    als(client, "TID")
    r = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Angebot persönlich",
                                                "betreff": "Angebot {{angebot.nummer}} für {{firma.name}}",
                                                "inhalt": "{{briefanrede}},\nSumme {{angebot.summe_netto}}, gültig bis {{angebot.gueltig_bis}}.\n{{verkaeufer.name}}"})
    assert r.status_code == 201, r.text
    vid = r.json()["id"]
    a, f = _versandfertig(client, "Vorlage Kunde GmbH", gueltig_bis=tag(10))
    als(client, "TVK")
    vs = client.get(f"{API}/angebote/{a['id']}/versand-vorschau", params={"textvorlage_id": vid})
    assert vs.status_code == 200, vs.text
    assert "1.548,00 €" in vs.json()["text"]
    versenden(client, a["id"], textvorlage_id=vid)
    m = gesendet()
    assert len(m) == 1
    m = m[0]
    assert m.an == "einkauf@kunde.example"
    assert m.betreff == f"Angebot {a['nummer']} für Vorlage Kunde GmbH"
    assert "1.548,00 €" in m.text and "Beispiel" in m.text and "Viktor Probst" in m.text
    gb = date.fromisoformat(tag(10)).strftime("%d.%m.%Y")
    assert gb in m.text
    assert "{{" not in m.text and "{{" not in (m.html or "")
    assert "/annahme/" in m.text  # Link angehängt, obwohl die Vorlage ihn nicht enthält
    assert m.antwort_an and "verkauf.test@ecocan.example" in m.antwort_an
    verlauf = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert any(v["art"]["code"] == "email" for v in verlauf)
    x = lesen(client, a["id"])
    assert x["status"] == "versendet" and len(x["mails"]) == 1


def test_abnahme_a07_textbaustein_in_einleitung_und_allgemeine_mail(client, testnutzer, startvorlagen):
    """[A-07] Textbaustein-Text in Einleitung/Schlusstext wird mit aktuellen Werten ersetzt; Mail aus Vorlage an Kontakt."""
    gesendet_leeren()
    als(client, "TID")
    tb = client.post(f"{API}/textvorlagen", json={"art": "textbaustein", "name": "Schluss", "inhalt": "Ihr Ansprechpartner: {{verkaeufer.name}}"}).json()
    ev = client.post(f"{API}/textvorlagen", json={"art": "email", "name": "Kurz", "betreff": "Grüße an {{firma.name}}", "inhalt": "{{briefanrede}}, kurze Info."}).json()
    a, f = _versandfertig(client, "Baustein Kunde GmbH", einleitung="{{briefanrede}}, Angebot {{angebot.nummer}}:", schlusstext=tb["inhalt"])
    als(client, "TVK")
    r = client.post(f"{API}/angebote", json={"firma_id": f["id"], "vertriebsweg": "direkt", "einleitung": "{{gibt.es.nicht}}"})
    assert r.status_code == 422 and code(r) == "platzhalter_unbekannt"
    versenden(client, a["id"])
    t = annahme_token(gesendet()[-1].text)
    client.cookies.clear()
    seite = client.get(f"{API}/annahme/{t}").json()
    assert seite["einleitung"].endswith(f"Angebot {a['nummer']}:") and "{{" not in seite["einleitung"] and "Beispiel" in seite["einleitung"]
    assert seite["schlusstext"] == "Ihr Ansprechpartner: Viktor Probst"
    # allgemeine Mail aus Vorlage
    als(client, "TVK")
    bid = lesen(client, a["id"])["ansprechpartner"]["id"]
    r = client.post(f"{API}/emails", json={"beschaeftigung_id": bid, "textvorlage_id": ev["id"]})
    assert r.status_code == 201, r.text
    assert gesendet()[-1].betreff == "Grüße an Baustein Kunde GmbH"
    r = client.post(f"{API}/emails", json={"beschaeftigung_id": bid, "betreff": "X", "inhalt": "{{angebot.nummer}}"})
    assert r.status_code == 422 and code(r) == "platzhalter_unbekannt"


# ---------------------------------------------------------------- A-08 Nachfass, Öffnung, Annahme


def test_abnahme_a08_nachfass_automatisch_und_nicht_doppelt(client, testnutzer, startvorlagen):
    """[A-08] Nachfass-Mails gehen automatisch an den Kunden, je Stufe genau eine, auch bei doppeltem Joblauf."""
    gesendet_leeren()
    a, _ = _versandfertig(client, "Nachfass Kunde GmbH")
    als(client, "TVK")
    versenden(client, a["id"])
    assert lesen(client, a["id"])["nachfass"]["naechstes_am"] == tag(7)
    gesendet_leeren()
    nachfass_versenden(_stichtag(6))
    assert gesendet() == []
    nachfass_versenden(_stichtag(7))
    nachfass_versenden(_stichtag(7))
    nachfass_versenden(_stichtag(8))
    m = gesendet()
    assert len(m) == 1 and m[0].an == "einkauf@kunde.example"
    assert "{{" not in m[0].text and a["nummer"] in (m[0].betreff + m[0].text)
    x = lesen(client, a["id"])
    assert x["nachfass"]["stufe"] == 1 and x["nachfass"]["naechstes_am"] == tag(14) and len(x["mails"]) == 2
    nachfass_versenden(_stichtag(14))
    nachfass_versenden(_stichtag(14))
    nachfass_versenden(_stichtag(21))
    assert len(gesendet()) == 2
    x = lesen(client, a["id"])
    assert x["nachfass"]["stufe"] == 2 and x["nachfass"]["naechstes_am"] is None and x["nachfass"]["gestoppt_grund"] == "alle_stufen"
    assert len(benachrichtigungen(client, "TVK", "angebot_nachfass_ende")) == 1


def test_abnahme_a08_nachfass_job_ist_eingeplant(client):
    """[A-08] „Automatisch“: der Nachfass-Job ist im Worker täglich eingeplant (nicht nur aufrufbar)."""
    aufrufe = []

    class Planer:
        def add_job(self, funktion, ausloeser, **kw):
            aufrufe.append((funktion, ausloeser, kw))

    jobs_registrieren(Planer())
    treffer = [x for x in aufrufe if "nachfass" in (x[2].get("id") or "") or getattr(x[0], "__name__", "") == "nachfass_versenden"]
    assert len(treffer) == 1, aufrufe
    beschreibung = f"{treffer[0][1]} {treffer[0][2]}"
    assert "cron" in beschreibung.lower() and re.search(r"'hour': '?8'?\b", beschreibung), beschreibung


def test_abnahme_a08_nachfass_stoppt_bei_annahme_ablehnung_und_von_hand(client, testnutzer, startvorlagen):
    """[A-08] Kein Nachfass nach Annahme, Ablehnung, von Hand gestoppt oder nach Ablauf."""
    gesendet_leeren()
    angebote = []
    for i in range(3):
        a, _ = _versandfertig(client, f"Stopp Kunde {i} GmbH")
        als(client, "TVK")
        versenden(client, a["id"])
        angebote.append(a)
    t = annahme_token(gesendet()[0].text)
    client.cookies.clear()
    assert client.post(f"{API}/annahme/{t}", json={"name": "Maria Beispiel", "bestaetigt": True}).status_code == 200
    als(client, "TVK")
    assert client.patch(f"{API}/angebote/{angebote[1]['id']}", json={"status": "abgelehnt"}).status_code == 200
    r = client.post(f"{API}/angebote/{angebote[2]['id']}/nachfass-stoppen")
    assert r.status_code == 200 and r.json()["nachfass"]["naechstes_am"] is None
    gesendet_leeren()
    for d in (7, 14, 21):
        nachfass_versenden(_stichtag(d))
    assert gesendet() == []
    # fortsetzen plant wieder ein, dann genau eine Mail
    r = client.post(f"{API}/angebote/{angebote[2]['id']}/nachfass-fortsetzen")
    assert r.status_code == 200, r.text
    naechst = date.fromisoformat(r.json()["nachfass"]["naechstes_am"])
    nachfass_versenden(naechst)
    nachfass_versenden(naechst)
    assert len(gesendet()) == 1


def test_abnahme_a08_oeffnung_wird_gezaehlt(client, testnutzer, startvorlagen):
    """[A-08] Öffnung verfolgen: Pixel ohne Login zählt, erste Öffnung meldet dem Ersteller, unbekannt verrät nichts."""
    gesendet_leeren()
    # [T-06] Startwert ist aus (Art. 25 DSGVO); der Test schaltet die Verfolgung bewusst ein
    als(client, "TGF")
    assert client.get(f"{API}/einstellungen/angebot_oeffnung_verfolgen").json()["wert"] is False
    einstellung(client, "angebot_oeffnung_verfolgen", True)
    a, _ = _versandfertig(client, "Öffnung Kunde GmbH")
    als(client, "TVK")
    versenden(client, a["id"])
    tok = pixel_token(gesendet()[-1].html)
    client.cookies.clear()
    r1 = client.get(f"{API}/t/{tok}.gif")
    assert r1.status_code == 200 and r1.headers["content-type"].startswith("image/gif") and "no-store" in r1.headers["cache-control"]
    client.get(f"{API}/t/{tok}.gif")
    r_unbekannt = client.get(f"{API}/t/00000000-0000-4000-8000-000000000000.gif")
    r_kaputt = client.get(f"{API}/t/kein-token.gif")
    assert r_unbekannt.status_code == 200 and r_unbekannt.content == r1.content == r_kaputt.content
    als(client, "TVK")
    x = lesen(client, a["id"])
    assert x["oeffnung"]["oeffnungen"] == 2 and x["oeffnung"]["erste_oeffnung_am"]
    assert x["mails"][0]["oeffnungen"] == 2
    assert len(benachrichtigungen(client, "TVK", "angebot_geoeffnet")) == 1
    # abschaltbar: ohne Verfolgung kein Pixel in der Mail
    einstellung(client, "angebot_oeffnung_verfolgen", False)
    a2, _ = _versandfertig(client, "Ohne Pixel GmbH")
    als(client, "TVK")
    versenden(client, a2["id"])
    assert "/t/" not in (gesendet()[-1].html or "")


def test_abnahme_a08_digitale_annahme_ohne_login_genau_einmal(client, testnutzer, startvorlagen):
    """[A-08] Digitale Annahme ohne Login, genau einmal; Ersteller und Projektverantwortlicher werden benachrichtigt."""
    gesendet_leeren()
    pr = projekt_neu(client, "Annahme Projekt", verantwortlich="TID")
    a, f = _versandfertig(client, "Digital Kunde GmbH", projekt_id=pr["id"], vertriebsweg="direkt")
    als(client, "TVK")
    versenden(client, a["id"])
    t = annahme_token(gesendet()[-1].text)
    client.cookies.clear()
    r = client.get(f"{API}/annahme/{t}")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "offen" and s["angebot"]["nummer"] == a["nummer"] and s["summe_netto"] == 1548.0
    assert [p["vk_einzel"] for p in s["positionen"]] == [129.0]
    for falsch in ({"name": "", "bestaetigt": True}, {"name": "   ", "bestaetigt": True}, {"name": "Maria", "bestaetigt": False},
                   {"name": "Maria"}, {"name": "Maria", "bestaetigt": True, "status": "abgelehnt"}):
        r = client.post(f"{API}/annahme/{t}", json=falsch)
        assert r.status_code == 422, (falsch, r.text)
    r = client.post(f"{API}/annahme/{t}", json={"name": " Maria Beispiel ", "bestaetigt": True, "bemerkung": "inkl. Option"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "angenommen" and r.json()["angenommen_name"] == "Maria Beispiel"
    r = client.post(f"{API}/annahme/{t}", json={"name": "Max Zweiter", "bestaetigt": True})
    assert r.status_code == 409 and code(r) == "bereits_angenommen"
    assert client.get(f"{API}/annahme/{t}").json()["angenommen_name"] == "Maria Beispiel"
    als(client, "TVK")
    x = lesen(client, a["id"])
    assert x["status"] == "angenommen" and x["annahme"]["angenommen_name"] == "Maria Beispiel" and x["annahme"]["bemerkung"] == "inkl. Option"
    assert len(benachrichtigungen(client, "TVK", "angebot_angenommen")) == 1
    assert len(benachrichtigungen(client, "TID", "angebot_angenommen")) == 1
    verlauf = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert any(v["quelle"] == "kunde" for v in verlauf)
    # von Hand nicht noch einmal annehmen / umstellen
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "abgelehnt"})
    assert r.status_code == 409


def test_abnahme_a08_annahme_nur_innerhalb_der_gueltigkeit(client, testnutzer, startvorlagen):
    """[A-08] Annahme bis einschließlich gueltig_bis; danach 409 abgelaufen; storniert 409; unbekannter Token 404."""
    gesendet_leeren()
    # Grenzfall: am letzten Gültigkeitstag möglich
    a, _ = _versandfertig(client, "Grenztag Kunde GmbH", datum=tag(-5), gueltig_bis=tag(0))
    als(client, "TVK")
    versenden(client, a["id"])
    t = annahme_token(gesendet()[-1].text)
    client.cookies.clear()
    assert client.post(f"{API}/annahme/{t}", json={"name": "Maria Beispiel", "bestaetigt": True}).status_code == 200
    # abgelaufen
    b, _ = _versandfertig(client, "Abgelaufen Kunde GmbH", datum=tag(-5), gueltig_bis=tag(0))
    als(client, "TVK")
    versenden(client, b["id"])
    tb = annahme_token(gesendet()[-1].text)
    r = client.patch(f"{API}/angebote/{b['id']}", json={"gueltig_bis": tag(-1)})
    assert r.status_code == 200, r.text  # Ablauf über die API simuliert (gueltig_bis auf gestern, nach datum)
    client.cookies.clear()
    assert client.get(f"{API}/annahme/{tb}").json()["status"] == "abgelaufen"
    r = client.post(f"{API}/annahme/{tb}", json={"name": "Maria Beispiel", "bestaetigt": True})
    assert r.status_code == 409 and code(r) == "abgelaufen"
    als(client, "TVK")
    assert lesen(client, b["id"])["status"] == "versendet"
    r = client.patch(f"{API}/angebote/{b['id']}", json={"status": "angenommen", "angenommen_name": "Telefonisch"})
    assert r.status_code == 409  # auch von Hand nicht nach Ablauf
    # storniert
    c, _ = _versandfertig(client, "Storno Kunde GmbH")
    als(client, "TVK")
    versenden(client, c["id"])
    tc = annahme_token(gesendet()[-1].text)
    client.patch(f"{API}/angebote/{c['id']}", json={"status": "storniert"})
    client.cookies.clear()
    r = client.post(f"{API}/annahme/{tc}", json={"name": "Maria Beispiel", "bestaetigt": True})
    assert r.status_code == 409 and code(r) == "nicht_annehmbar"
    # unbekannt / kein Token
    for tok in ("00000000-0000-4000-8000-000000000000", "abc"):
        assert client.get(f"{API}/annahme/{tok}").status_code == 404
        assert client.post(f"{API}/annahme/{tok}", json={"name": "X", "bestaetigt": True}).status_code == 404
    # Entwurf hat keinen Link
    d, _ = _versandfertig(client, "Entwurf Kunde GmbH")
    assert lesen(client, d["id"])["annahme"]["link"] is None


# ---------------------------------------------------------------- R-02 Einkaufspreise in Block A


EK_SCHLUESSEL = {"ek_einzel", "ek_gesamt", "faktor", "faktor_quelle", "ek_netto", "marge_eur", "marge_pct", "min_marge_pct_optional",
                 "unter_mindestmarge", "gruende", "mindestmarge_pct", "ek_listenpreis", "stand",
                 "anzahl_ohne_ek"}  # [R-02] [A-03] §14.13 E2: fehlt ohne preise.ek_sehen (H-A4 erledigt)
EK_WERTE = ("73.1234", "73,1234", "73.12", "73,12", "61.4321", "1.437", "1,437", "1.389", "1,389", "84.5", "84,5")


def _schluessel(obj, pfad=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, f"{pfad}.{k}"
            yield from _schluessel(v, f"{pfad}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _schluessel(v, f"{pfad}[{i}]")


def _ohne_ek(r, wo: str):
    assert r.status_code < 500, (wo, r.text)
    roh = r.text
    for w in EK_WERTE:
        assert w not in roh, (wo, w, roh)
    try:
        j = r.json()
    except Exception:
        return None
    verboten = [p for k, p in _schluessel(j) if k in EK_SCHLUESSEL]
    assert not verboten, (wo, verboten)
    return j


def _eintraege(j):
    return j["eintraege"] if isinstance(j, dict) and "eintraege" in j else j


def test_abnahme_r02_block_a_kein_ek_ohne_recht_in_keiner_antwort(client, testnutzer, startvorlagen):
    """[R-02] [A-01] [A-02] [A-03] [A-04] [A-05] [A-06] [A-08] Ohne preise.ek_sehen erscheint der EK (auch über Faktor/Marge)
    in keiner Antwort; Eingabe von EK/Faktor 403."""
    gesendet_leeren()
    gid = gruppe(client, "leuchten", "Leuchten", 1.437, 1.3)
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json={"name": "Mit EK", "format": "csv", "trennzeichen": ";", "dezimaltrenner": ",",
                                                          "zeichensatz": "utf-8", "kopfzeile": True,
                                                          "spalten": [{"ueberschrift": "EK", "quelle": "position.ek_einzel"}]})
    assert r.status_code == 201, r.text
    ek_profil = r.json()["id"]
    lief = neue_firma(client, "Lieferant Geheim GmbH")
    als(client, "TVK")
    art = client.post(f"{API}/artikel", json={"lieferant_firma_id": lief["id"], "artikelnummer": "GEH-1", "bezeichnung": "Geheimleuchte",
                                              "produktgruppe": "leuchten", "ek_listenpreis": 61.4321}).json()
    pr = projekt_neu(client, "Projekt Geheim", vertriebsweg="direkt")
    als(client, "TVK")
    client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.389}])
    f, b = kunde(client, "Kunde Geheim GmbH")
    gut = angebot(client, f["id"], ansprechpartner_id=b)
    positionen(client, gut["id"], [pos("Geheimleuchte Standard", menge=10, ek=73.1234, gruppe_code="leuchten"),
                                   pos("Geheimleuchte Artikel", menge=2, artikel_id=art["id"])])
    knapp = angebot(client, f["id"], ansprechpartner_id=b, projekt_id=pr["id"])
    positionen(client, knapp["id"], [pos("Geheimleuchte knapp", menge=1, ek=73.1234, vk=80)])
    pdf_angebot = angebot(client, f["id"])
    assert _pdf_hochladen(client, pdf_angebot["id"]).status_code == 201

    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    _ohne_ek(client.get(f"{API}/angebote/{gut['id']}"), "Angebot")
    liste = _eintraege(_ohne_ek(client.get(f"{API}/angebote", params={"firma_id": f["id"]}), "Liste"))
    assert gut["id"] in {x["id"] for x in liste}
    p = lesen(client, gut["id"])["positionen"]
    zurueck = [{"id": x["id"], "text": x["text"], "menge": x["menge"], "einheit": x["einheit"],
                "artikel_id": (x["artikel"] or {}).get("id")} for x in p]
    zurueck[0]["menge"] = 11
    _ohne_ek(client.put(f"{API}/angebote/{gut['id']}/positionen", json={"positionen": zurueck}), "Positionen speichern")
    r = client.put(f"{API}/angebote/{gut['id']}/positionen", json={"positionen": [dict(zurueck[0], ek_einzel=1)]})
    assert r.status_code == 403 and code(r) == "ek_recht_noetig"
    r = client.put(f"{API}/angebote/{gut['id']}/positionen", json={"positionen": [dict(zurueck[0], faktor=3)]})
    assert r.status_code == 403
    _ohne_ek(client.post(f"{API}/angebote/{gut['id']}/faktoren-anwenden"), "Faktoren anwenden")
    assert len(_ohne_ek(client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "Geheimleuchte"}), "Ähnliche")) >= 1
    assert len(_ohne_ek(client.get(f"{API}/angebotspositionen/aehnliche", params={"artikel_id": art["id"]}), "Ähnliche Artikel")) >= 1
    _ohne_ek(client.post(f"{API}/angebote/{gut['id']}/duplizieren", json={}), "Duplizieren")
    assert client.post(f"{API}/angebote/{gut['id']}/duplizieren", json={"preise": "neu_berechnen"}).status_code == 403
    assert "GEH-1" in {x["artikelnummer"] for x in _eintraege(_ohne_ek(client.get(f"{API}/artikel"), "Artikel"))}
    assert client.patch(f"{API}/artikel/{art['id']}", json={"ek_listenpreis": 1}).status_code == 403
    pf = _ohne_ek(client.get(f"{API}/projekte/{pr['id']}/faktoren"), "Projektfaktoren")
    assert len(pf) == 1 and pf[0]["produktgruppe"]["code"] == "leuchten" and "faktor" not in pf[0]
    assert client.get(f"{API}/produktgruppen/faktoren").status_code == 403
    assert client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 2}]).status_code == 403
    _ohne_ek(client.get(f"{API}/produktgruppen"), "Produktgruppen")
    _ohne_ek(client.get(f"{API}/angebote/{gut['id']}/versand-vorschau"), "Vorschau")
    r = versenden(client, knapp["id"], 409)
    _ohne_ek(r, "409 Mindestmarge")
    r = exportieren(client, knapp["id"], 409)
    _ohne_ek(r, "409 Export")
    fr = client.post(f"{API}/angebote/{knapp['id']}/freigabe-anfordern", json={"kommentar": "bitte"})
    assert fr.status_code == 201
    _ohne_ek(fr, "Freigabe anfordern")
    offen = _eintraege(_ohne_ek(client.get(f"{API}/freigaben", params={"status": "offen"}), "Freigaben"))
    assert fr.json()["id"] in {x["id"] for x in offen}
    _ohne_ek(client.get(f"{API}/freigaben/{fr.json()['id']}"), "Freigabe")
    ki = _eintraege(_ohne_ek(client.get(f"{API}/freigaben", params={"typ": "ki_angebot"}), "KI-Freigaben"))
    assert len(ki) == 1 and ki[0]["daten"]["positionen"], ki  # §12.8: mit angebot.bearbeiten sichtbar, ohne EK-Felder
    assert exportieren(client, gut["id"], 403, profil_id=ek_profil).status_code == 403
    assert _pdf_hochladen(client, gut["id"]).status_code == 403
    # Versand und Annahmeseite
    versenden(client, gut["id"])
    m = gesendet()[-1]
    for w in EK_WERTE:
        assert w not in m.text and w not in (m.html or "")
    t = annahme_token(m.text)
    _ohne_ek(exportieren(client, gut["id"]), "Export Standardprofil")
    client.cookies.clear()
    _ohne_ek(client.get(f"{API}/annahme/{t}"), "Annahmeseite")
    s = client.get(f"{API}/annahme/{t}").json()
    assert not ({"artikel", "artikel_id", "projekt", "marge_pct"} & {k for k, _ in _schluessel(s)})
    # Der verborgene EK blieb beim Speichern ohne Recht erhalten
    als(client, "TGF")
    ps = lesen(client, gut["id"])["positionen"]
    assert ps[0]["ek_einzel"] == 73.1234 and ps[0]["menge"] == 11 and ps[1]["ek_einzel"] == 61.4321


def test_abnahme_r02_mcp_token_block_a_lesen_ohne_ek_schreiben_gesperrt(client, testnutzer):
    """[R-02] [T-08] Mit MCP-Token (Rechte der Person ohne preise.ek_sehen) kein EK beim Lesen; Block A schreibt nicht direkt."""
    gruppe(client, "leuchten", "Leuchten", 1.437, 1.3)
    f, b = kunde(client, "Kunde Mcp Geheim GmbH")
    a = angebot(client, f["id"], ansprechpartner_id=b)
    positionen(client, a["id"], [pos("Geheimleuchte", menge=3, ek=73.1234, gruppe_code="leuchten")])
    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    r = client.post(f"{API}/auth/token", json={"name": "Abnahme Block A", "art": "mcp", "gueltig_tage": 1})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    _ohne_ek(client.get(f"{API}/angebote/{a['id']}", headers=h), "MCP Angebot")
    assert a["id"] in {x["id"] for x in _eintraege(_ohne_ek(client.get(f"{API}/angebote", headers=h), "MCP Liste"))}
    for methode, pfad, body in (("POST", f"{API}/angebote", {"firma_id": f["id"], "vertriebsweg": "direkt"}),
                                ("PUT", f"{API}/angebote/{a['id']}/positionen", {"positionen": []}),
                                ("POST", f"{API}/angebote/{a['id']}/versenden", {}),
                                ("POST", f"{API}/angebote/{a['id']}/export", {})):
        r = client.request(methode, pfad, json=body, headers=h)
        assert r.status_code == 403 and code(r) == "mcp_nur_ueber_entwurf", (pfad, r.text)


def test_abnahme_k14_a08_nachfass_mail_der_firma_zugeordnet(client, testnutzer, startvorlagen, umgebung):
    """[K-14] [A-08] [K-10] Eine automatisch gesendete Nachfass-Mail ist der Firma zugeordnet (Mails der Firma und
    Verlauf), genau einmal, als automatisch gekennzeichnet und nicht als manuelle Notiz (Nachprüfung Befund B-A2)."""
    gesendet_leeren()
    pr = projekt_neu(client, "Nachvollzug Projekt", verantwortlich="TVK")
    a, f = _versandfertig(client, "Nachvollzug Kunde GmbH", projekt_id=pr["id"], vertriebsweg="direkt")
    als(client, "TVK")
    versenden(client, a["id"])
    # ohne Mail-Adapter ändert der Lauf nichts: weder Mail noch Eintrag
    umgebung(MAIL_ADAPTER="graph")
    nachfass_versenden(_stichtag(7))
    umgebung(MAIL_ADAPTER="test")
    assert len(client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]) == 1
    nachfass_versenden(_stichtag(7))
    nachfass_versenden(_stichtag(7))
    assert len(gesendet()) == 2
    mails = client.get(f"{API}/emails", params={"firma_id": f["id"]}).json()["eintraege"]
    verlauf = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    assert len(mails) == 2 and len(verlauf) == 2
    nf = [v for v in verlauf if v["quelle"] == "system"]
    assert len(nf) == 1, verlauf
    nf = nf[0]
    assert nf["art"]["code"] == "email" and nf["betreff"].startswith(f"Angebot {a['nummer']} Nachfass (Stufe 1)")
    assert nf["person"]["name"] == "Maria Beispiel" and nf["erfasst_von"]["kuerzel"] == "TVK"
    assert nf["email_nachricht_id"] in {m["id"] for m in mails} and nf["projekt_id"] == pr["id"]
    pv = client.get(f"{API}/projekte/{pr['id']}/verlauf").json()["eintraege"]
    assert any(v["id"] == nf["id"] for v in pv)
    # K-10: manuelle Notizen bleiben „manuell“; „system“ lässt sich von Hand nicht vortäuschen
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "text": "Rückruf", "quelle": "system"})
    if r.status_code == 201:
        assert r.json()["quelle"] == "manuell"
    else:
        assert r.status_code == 422, r.text
    r = client.post(f"{API}/verlauf", json={"firma_id": f["id"], "art": "notiz", "text": "Rückruf vereinbart"})
    assert r.status_code == 201 and r.json()["quelle"] == "manuell"
    # Stufe 2: genau ein weiterer Eintrag
    nachfass_versenden(_stichtag(14))
    verlauf = client.get(f"{API}/firmen/{f['id']}/verlauf").json()["eintraege"]
    stufen = sorted(v["betreff"].split(":")[0] for v in verlauf if v["quelle"] == "system")
    assert stufen == [f"Angebot {a['nummer']} Nachfass (Stufe 1)", f"Angebot {a['nummer']} Nachfass (Stufe 2)"], stufen
