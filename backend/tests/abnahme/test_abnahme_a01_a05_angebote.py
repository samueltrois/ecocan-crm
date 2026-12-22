"""Abnahme A-01 bis A-05 (Prio 1): Lexware-Export, Aufschlagsfaktor, Mindestmarge mit Freigabe, ähnliche frühere
Positionen, Duplizieren. Kriterien aus dem Wortlaut von ANFORDERUNGEN.md; angesprochen wird nur die REST-API aus
backend/API-VERTRAG.md (Block A). Nur erfundene Testdaten [T-07]."""

import csv
import io
from decimal import Decimal

import openpyxl
import pytest

from tests.abnahme._angebot_basis import (
    API,
    als,
    angebot,
    code,
    einstellung,
    exportieren,
    gesendet_leeren,
    gruppe,
    kunde,
    lesen,
    pos,
    positionen,
    tag,
    versenden,
)
from tests.abnahme._basis import benachrichtigungen, neue_firma, projekt_neu, rechte_setzen


def _csv(r, zeichensatz="windows-1252", trenn=";") -> list[list[str]]:
    return list(csv.reader(io.StringIO(r.content.decode(zeichensatz)), delimiter=trenn))


# ---------------------------------------------------------------- A-01 Lexware-Export


def test_abnahme_a01_export_csv_standardprofil_ladbar_mit_umlauten_und_euro(client, testnutzer):
    """[A-01] Angebotspositionen als CSV zum Import: Datei ladbar, Format wie im Standardprofil, Umlaute und € korrekt."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, _ = kunde(client, "Müller & Söhne Großhandel GmbH")
    a = angebot(client, f["id"])
    positionen(client, a["id"], [
        pos("LED-Panel 60×60 Größe M, Preis in € – weiß", menge=12, ek=84.5, gruppe_code="leuchten"),
        pos("Montageschiene Alu „gebürstet“", menge=2.5, einheit="m", ek=4, vk=7.95),
        pos("Option: Bewegungsmelder", menge=1, ek=20, vk=40, ist_optional=True),
    ])
    als(client, "TVK")
    profile = client.get(f"{API}/lexware-exportprofile").json()
    std = [p for p in profile if p["ist_standard"]]
    assert len(std) == 1, profile
    std = std[0]
    r = exportieren(client, a["id"])
    assert r.headers["content-type"].startswith("text/csv"), r.headers
    assert "windows-1252" in r.headers["content-type"].lower()
    assert "attachment" in r.headers["content-disposition"] and ".csv" in r.headers["content-disposition"]
    assert r.headers.get("x-export-id")
    # ladbar im konfigurierten Zeichensatz und mit dem konfigurierten Trennzeichen
    zeilen = _csv(r, std["zeichensatz"], std["trennzeichen"])
    assert zeilen[0] == [s["ueberschrift"] for s in std["spalten"]]
    assert len(zeilen) == 4  # Kopf + 3 Positionen (auch die optionale, gekennzeichnet)
    kopf = zeilen[0]
    z1 = dict(zip(kopf, zeilen[1]))
    z2 = dict(zip(kopf, zeilen[2]))
    z3 = dict(zip(kopf, zeilen[3]))
    texte = " ".join(zeilen[1] + zeilen[2])
    assert "LED-Panel 60×60 Größe M, Preis in € – weiß" in texte  # × ist in windows-1252 enthalten
    assert "Alu „gebürstet“" in texte
    # Bytes prüfen: € = 0x80, ü = 0xFC in windows-1252
    assert b"\x80" in r.content and b"\xfc" in r.content
    # Zahlenformat laut Profil (Dezimalkomma); 84,5 × 1,45 = 122,525 -> 122,53
    werte1 = set(z1.values())
    assert "122,53" in werte1, z1
    assert "12,000" in werte1 or "12" in werte1, z1
    assert "2,500" in set(z2.values()), z2
    assert "ja" in set(z3.values()) and "nein" in werte1
    # Erster Export setzt exportiert_am und sperrt die Positionen
    a2 = lesen(client, a["id"])
    assert a2["exportiert_am"] and a2["bearbeitbar"] is False
    rp = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("neu", vk=1)]})
    assert rp.status_code == 409 and code(rp) == "angebot_gesperrt"
    # Zweiter Export nur ausdrücklich (keine Dublette in Lexware), dann gleicher Inhalt
    r2 = exportieren(client, a["id"], 409)
    assert code(r2) == "bereits_exportiert"
    r3 = exportieren(client, a["id"], erneut=True)
    assert r3.content == r.content


def test_abnahme_a01_format_konfigurierbar_csv_und_xlsx(client, testnutzer):
    """[A-01] Das Format ist konfigurierbar: eigenes CSV-Profil (Komma, Punkt, UTF-8) und XLSX-Profil, beide ladbar."""
    f, _ = kunde(client, "Österreichische Lichttechnik Ärztehaus GmbH")
    a = angebot(client, f["id"])
    positionen(client, a["id"], [pos("Pendelleuchte „Würfel“ – 230 €-Klasse", menge=3, ek=100, vk=150)])
    # Verkauf darf keine Profile anlegen
    als(client, "TVK")
    neu = {"name": "Testprofil CSV", "format": "csv", "trennzeichen": ",", "dezimaltrenner": ".",
           "zeichensatz": "utf-8", "kopfzeile": True, "ist_standard": False,
           "spalten": [{"ueberschrift": "Artikeltext", "quelle": "position.text"},
                       {"ueberschrift": "Anzahl", "quelle": "position.menge", "format": "zahl:0"},
                       {"ueberschrift": "Preis", "quelle": "position.vk_einzel", "format": "zahl:2"},
                       {"ueberschrift": "Angebot", "quelle": "angebot.nummer"}]}
    r = client.post(f"{API}/lexware-exportprofile", json=neu)
    assert r.status_code == 403
    als(client, "TGF")
    r = client.post(f"{API}/lexware-exportprofile", json=dict(neu, spalten=[{"ueberschrift": "X", "quelle": "position.geheim"}]))
    assert r.status_code == 422 and code(r) == "quelle_unbekannt"
    r = client.post(f"{API}/lexware-exportprofile", json=neu)
    assert r.status_code == 201, r.text
    p_csv = r.json()
    xl = dict(neu, name="Testprofil XLSX", format="xlsx", trennzeichen=";", dezimaltrenner=",")
    r = client.post(f"{API}/lexware-exportprofile", json=xl)
    assert r.status_code == 201, r.text
    p_xlsx = r.json()

    als(client, "TVK")
    r = exportieren(client, a["id"], profil_id=p_csv["id"])
    zeilen = _csv(r, "utf-8", ",")
    assert zeilen[0] == ["Artikeltext", "Anzahl", "Preis", "Angebot"]
    assert zeilen[1] == ["Pendelleuchte „Würfel“ – 230 €-Klasse", "3", "150.00", a["nummer"]]

    r = exportieren(client, a["id"], profil_id=p_xlsx["id"], erneut=True)
    assert "spreadsheet" in r.headers["content-type"] or "xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb.active
    werte = [[c.value for c in zeile] for zeile in ws.iter_rows()]
    assert werte[0] == ["Artikeltext", "Anzahl", "Preis", "Angebot"]
    assert werte[1][0] == "Pendelleuchte „Würfel“ – 230 €-Klasse"
    assert werte[1][3] == a["nummer"]


def test_abnahme_a01_nicht_darstellbare_zeichen_und_formelschutz(client, testnutzer):
    """[A-01] Keine stille Datenveränderung: Zeichen außerhalb des Zeichensatzes -> 422 ohne Export; Formeln entschärft."""
    f, _ = kunde(client, "Formel Test GmbH")
    a = angebot(client, f["id"])
    positionen(client, a["id"], [pos("Leuchtdichte ≥ 500 lx", ek=10, vk=20)])
    r = exportieren(client, a["id"], 422)
    assert code(r) == "zeichen_nicht_darstellbar"
    assert "≥" in r.text
    assert lesen(client, a["id"])["exportiert_am"] is None
    positionen(client, a["id"], [pos("=HYPERLINK(\"http://x\")", ek=10, vk=20), pos("-Rabattzeile", ek=1, vk=2)])
    r = exportieren(client, a["id"])
    text = r.content.decode("windows-1252")
    assert "'=HYPERLINK" in text and "'-Rabattzeile" in text


def test_abnahme_a01_export_ohne_positionen_und_im_falschen_status(client, testnutzer):
    """[A-01] Grenzfälle: leeres Angebot nicht exportierbar; storniertes nicht exportierbar."""
    f, _ = kunde(client, "Leer GmbH")
    a = angebot(client, f["id"])
    r = exportieren(client, a["id"], 422)
    assert code(r) == "keine_positionen"
    positionen(client, a["id"], [pos("Nur Option", ek=1, vk=2, ist_optional=True)])
    r = exportieren(client, a["id"], 422)
    assert code(r) == "keine_positionen"
    positionen(client, a["id"], [pos("Pflicht", ek=1, vk=2)])
    r = client.patch(f"{API}/angebote/{a['id']}", json={"status": "storniert"})
    assert r.status_code == 200, r.text
    r = exportieren(client, a["id"], 409)
    assert code(r) == "angebot_status"


# ---------------------------------------------------------------- A-02 Aufschlagsfaktor


def test_abnahme_a02_standard_je_gruppe_und_vertriebsweg_direkt_hoeher(client, testnutzer):
    """[A-02] Standardfaktor je Produktgruppe und Vertriebsweg; direkt höher als über Elektriker."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    gruppe(client, "zubehoer", "Zubehör", 1.50, 1.35)
    f, _ = kunde(client, "Faktor Kunde GmbH")
    a_dir = angebot(client, f["id"], vertriebsweg="direkt")
    a_el = angebot(client, f["id"], vertriebsweg="elektriker")
    liste = [pos("Panel", menge=10, ek=84.5, gruppe_code="leuchten"), pos("Schiene", menge=4, ek=10, gruppe_code="zubehoer")]
    d = positionen(client, a_dir["id"], liste)
    e = positionen(client, a_el["id"], liste)
    pd, pe = d["positionen"], e["positionen"]
    assert [p["vk_einzel"] for p in pd] == [122.53, 15.0]
    assert [p["vk_einzel"] for p in pe] == [109.85, 13.5]
    assert all(p["faktor_quelle"] == "standard" for p in pd + pe)
    assert [p["faktor"] for p in pd] == [1.45, 1.5] and [p["faktor"] for p in pe] == [1.3, 1.35]
    assert pd[0]["vk_einzel"] > pe[0]["vk_einzel"] and pd[1]["vk_einzel"] > pe[1]["vk_einzel"]
    assert d["kalkulation"]["vk_netto"] > e["kalkulation"]["vk_netto"]
    # Matrix lesbar
    als(client, "TVK")
    m = client.get(f"{API}/produktgruppen/faktoren")
    assert m.status_code == 200
    paare = {(x["produktgruppe"]["code"], x["vertriebsweg"]["code"]): x["faktor"] for x in m.json()}
    assert paare[("leuchten", "direkt")] == 1.45 and paare[("leuchten", "elektriker")] == 1.3


def test_abnahme_a02_faktor_pflege_nur_mit_recht_und_nicht_rueckwirkend(client, testnutzer):
    """[A-02] Standard ist pflegbar (nur einstellungen.verwalten), wirkt erst über „Faktoren anwenden“, manuell bleibt."""
    gid = gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, _ = kunde(client, "Pflege Kunde GmbH")
    a = angebot(client, f["id"])
    positionen(client, a["id"], [pos("Std", ek=100, gruppe_code="leuchten"), pos("Manuell", ek=100, faktor=2.0, gruppe_code="leuchten"),
                                 pos("VK direkt", ek=100, vk=199, gruppe_code="leuchten")])
    als(client, "TVK")
    r = client.put(f"{API}/produktgruppen/{gid}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 1.6}])
    assert r.status_code == 403
    als(client, "TGF")
    r = client.put(f"{API}/produktgruppen/{gid}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": 1.6}, {"vertriebsweg": "elektriker", "faktor": 1.3}])
    assert r.status_code == 200, r.text
    for falsch in (0, -1.2, 1.2345):
        r = client.put(f"{API}/produktgruppen/{gid}/faktoren", json=[{"vertriebsweg": "direkt", "faktor": falsch}])
        assert r.status_code == 422, (falsch, r.text)
    als(client, "TVK")
    assert [p["vk_einzel"] for p in lesen(client, a["id"])["positionen"]] == [145.0, 200.0, 199.0]
    r = client.post(f"{API}/angebote/{a['id']}/faktoren-anwenden")
    assert r.status_code == 200, r.text
    ps = r.json()["positionen"]
    assert [p["vk_einzel"] for p in ps] == [160.0, 200.0, 199.0]
    assert [p["faktor_quelle"] for p in ps] == ["standard", "manuell", None]


def test_abnahme_a02_projektfaktor_gilt(client, testnutzer):
    """[A-02] Im Projekt anpassbar: der Projektfaktor gilt vor dem Standard; Änderung über „Faktoren anwenden“."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, _ = kunde(client, "Projekt Kunde GmbH")
    pr = projekt_neu(client, "Halle Abnahme A-02", vertriebsweg="direkt")
    als(client, "TVK")
    r = client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    assert r.status_code == 200, r.text
    a = angebot(client, f["id"], projekt_id=pr["id"])
    assert a["vertriebsweg"]["code"] == "direkt"
    d = positionen(client, a["id"], [pos("Panel", menge=10, ek=84.5, gruppe_code="leuchten")])
    p = d["positionen"][0]
    assert (p["faktor"], p["faktor_quelle"], p["vk_einzel"]) == (1.38, "projekt", 116.61)
    # Projektfaktor ändern -> nach „Faktoren anwenden“ neu gerechnet
    r = client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.4}])
    assert r.status_code == 200
    r = client.post(f"{API}/angebote/{a['id']}/faktoren-anwenden")
    p = r.json()["positionen"][0]
    assert (p["faktor"], p["faktor_quelle"], p["vk_einzel"]) == (1.4, "projekt", 118.3)
    # Projektfaktor entfernen -> zurück auf Standard
    client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[])
    p = client.post(f"{API}/angebote/{a['id']}/faktoren-anwenden").json()["positionen"][0]
    assert (p["faktor"], p["faktor_quelle"], p["vk_einzel"]) == (1.45, "standard", 122.53)


def test_abnahme_a02_projektfaktor_bei_anderem_vertriebsweg(client, testnutzer):
    """[A-02] Auslegung §12.3: Projektfaktor gilt nur für den Vertriebsweg des Projekts (Hinweis H-A2 in der Abnahme)."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, _ = kunde(client, "Elektro Partner GmbH")
    pr = projekt_neu(client, "Halle Vergleich A-02", vertriebsweg="direkt")
    als(client, "TVK")
    client.put(f"{API}/projekte/{pr['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    a = angebot(client, f["id"], projekt_id=pr["id"], vertriebsweg="elektriker")
    p = positionen(client, a["id"], [pos("Panel", ek=100, gruppe_code="leuchten")])["positionen"][0]
    assert (p["faktor"], p["faktor_quelle"]) == (1.3, "standard")
    # Projekt ohne Vertriebsweg: Projektfaktor gilt für beide Wege
    pr2 = projekt_neu(client, "Halle ohne Weg A-02")
    als(client, "TVK")
    client.put(f"{API}/projekte/{pr2['id']}/faktoren", json=[{"produktgruppe": "leuchten", "faktor": 1.38}])
    a2 = angebot(client, f["id"], projekt_id=pr2["id"], vertriebsweg="elektriker")
    p = positionen(client, a2["id"], [pos("Panel", ek=100, gruppe_code="leuchten")])["positionen"][0]
    assert (p["faktor"], p["faktor_quelle"]) == (1.38, "projekt")


def test_abnahme_a02_kein_faktor_kein_stiller_rueckfall(client, testnutzer):
    """[A-02] Ohne Faktor wird kein Preis erfunden (kein Faktor 1,0): VK direkt nötig, sonst 422."""
    gruppe(client, "sonder", "Sonderbau", None, None)
    f, _ = kunde(client, "Ohne Faktor GmbH")
    a = angebot(client, f["id"])
    als(client, "TVK")
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", ek=50, gruppe_code="sonder")]})
    assert r.status_code == 422 and code(r) == "preis_fehlt"
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("Ohne Gruppe", ek=50)]})
    assert r.status_code == 422 and code(r) == "preis_fehlt"
    r = client.put(f"{API}/angebote/{a['id']}/positionen", json={"positionen": [pos("X", faktor=1.5)]})
    assert r.status_code == 422 and code(r) == "faktor_ohne_ek"
    r = client.post(f"{API}/angebote", json={"firma_id": f["id"]})
    assert r.status_code == 422 and code(r) == "vertriebsweg_fehlt"


# ---------------------------------------------------------------- A-03 Mindestmarge


def _unter_marge(client, name="Knapp GmbH", **pos_weitere) -> tuple[dict, int]:
    f, b = kunde(client, name)
    a = angebot(client, f["id"], ansprechpartner_id=b)
    positionen(client, a["id"], [pos("Panel knapp", menge=10, ek=100, vk=110, **pos_weitere)])  # Marge 9,09 % < 20 %
    return a, b


def test_abnahme_a03_unter_mindestmarge_sperrt_versand_und_export(client, testnutzer, startvorlagen):
    """[A-03] Unter der Mindestmarge: Versand und Export ohne Freigabe gesperrt, Gründe sichtbar."""
    gesendet_leeren()
    a, _ = _unter_marge(client)
    k = lesen(client, a["id"])["kalkulation"]
    assert k["unter_mindestmarge"] is True and "marge_zu_niedrig" in k["gruende"]
    assert round(k["marge_pct"], 2) == 9.09 and k["mindestmarge_pct"] == 20
    r = versenden(client, a["id"], 409)
    assert code(r) == "mindestmarge_freigabe_noetig"
    r = exportieren(client, a["id"], 409)
    assert code(r) == "mindestmarge_freigabe_noetig"
    x = lesen(client, a["id"])
    assert x["status"] == "entwurf" and x["exportiert_am"] is None and x["versendet_am"] is None
    from tests.abnahme._angebot_basis import gesendet
    assert gesendet() == []
    # Status nicht von Hand auf freigegeben/versendet setzbar
    for s in ("freigegeben", "versendet"):
        r = client.patch(f"{API}/angebote/{a['id']}", json={"status": s})
        assert r.status_code in (409, 422), (s, r.text)
        assert lesen(client, a["id"])["status"] == "entwurf"


def test_abnahme_a03_freigabe_durch_geschaeftsfuehrung(client, testnutzer, startvorlagen):
    """[A-03] Freigabe nur durch die Geschäftsführung; danach Versand und Export möglich."""
    gesendet_leeren()
    a, _ = _unter_marge(client)
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "Großkunde, strategisch"})
    assert r.status_code == 201, r.text
    fr = r.json()
    assert fr["typ"] == "mindestmarge" and fr["erforderliches_recht"] == "angebot.marge_freigeben"
    assert lesen(client, a["id"])["status"] == "freigabe_noetig"
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={})
    assert r.status_code == 409 and code(r) in ("freigabe_offen", "angebot_status")
    # weder Antragsteller (Verkauf) noch Innendienst dürfen freigeben
    for k in ("TVK", "TID"):
        als(client, k)
        r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"})
        assert r.status_code in (403, 404), (k, r.text)
    # Während offen: kein Versand
    als(client, "TVK")
    r = versenden(client, a["id"], 409)
    assert code(r) in ("mindestmarge_freigabe_noetig", "angebot_status")
    assert benachrichtigungen(client, "TGF", "freigabe_offen")
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben", "kommentar": "ok"})
    assert r.status_code == 200, r.text
    als(client, "TVK")
    x = lesen(client, a["id"])
    assert x["status"] == "freigegeben" and x["freigabe"]["gilt_fuer_aktuellen_stand"] is True
    assert x["freigabe"]["entschieden_von"]["kuerzel"] == "TGF"
    assert benachrichtigungen(client, "TVK", "freigabe_entschieden")
    exportieren(client, a["id"])
    versenden(client, a["id"])
    assert lesen(client, a["id"])["status"] == "versendet"


def test_abnahme_a03_aenderung_nach_freigabe_macht_freigabe_ungueltig(client, testnutzer, startvorlagen):
    """[A-03] Eine Änderung nach der Freigabe (Menge, Vertriebsweg) macht sie ungültig; Versand/Export wieder gesperrt."""
    a, _ = _unter_marge(client)
    als(client, "TVK")
    fr = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    assert client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    als(client, "TVK")
    x = lesen(client, a["id"])
    p = x["positionen"][0]
    # Menge erhöhen (Marge bleibt 9 %, Betrag höher) -> Freigabe passt nicht mehr
    neu = {k: p[k] for k in ("id", "text", "einheit", "vk_einzel", "ek_einzel", "rabatt_pct", "ist_optional")}
    neu["menge"] = 100
    d = positionen(client, a["id"], [neu])
    assert d["status"] == "entwurf"
    assert d["freigabe"]["gilt_fuer_aktuellen_stand"] is False
    assert code(versenden(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    assert code(exportieren(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    # Zurück auf den alten Stand gilt die alte Freigabe nicht als Umgehung neuer Änderungen – neue Freigabe nötig
    fr2 = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    assert client.post(f"{API}/freigaben/{fr2['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    # Vertriebsweg-Änderung nach Freigabe -> wieder ungültig
    als(client, "TVK")
    r = client.patch(f"{API}/angebote/{a['id']}", json={"vertriebsweg": "elektriker"})
    assert r.status_code == 200, r.text
    x = lesen(client, a["id"])
    assert x["status"] == "entwurf" and x["freigabe"]["gilt_fuer_aktuellen_stand"] is False
    assert code(versenden(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"


def test_abnahme_a03_aenderung_waehrend_offener_freigabe(client, testnutzer):
    """[A-03] Ändert jemand das Angebot, während die Freigabe offen ist, kann die GF den alten Stand nicht freigeben."""
    a, _ = _unter_marge(client)
    als(client, "TVK")
    fr = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    p = lesen(client, a["id"])["positionen"][0]
    positionen(client, a["id"], [{"id": p["id"], "text": p["text"], "menge": 10, "einheit": "Stk", "ek_einzel": 100, "vk_einzel": 101}])
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"})
    assert r.status_code == 409, r.text
    als(client, "TVK")
    x = lesen(client, a["id"])
    assert x["status"] == "entwurf"
    assert code(exportieren(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"


def test_abnahme_a03_position_ohne_ek_umgeht_mindestmarge_nicht(client, testnutzer, startvorlagen):
    """[A-03] Eine Position ohne EK (Pflicht oder optional) und eine verlustreiche Option lösen die Freigabepflicht aus."""
    f, b = kunde(client, "Ohne EK GmbH")
    a = angebot(client, f["id"], ansprechpartner_id=b)
    # gute Pflichtposition + Position ohne EK
    d = positionen(client, a["id"], [pos("Gut", ek=100, vk=200), pos("Dienstleistung ohne EK", vk=500)])
    k = d["kalkulation"]
    assert k["unter_mindestmarge"] is True and "ek_fehlt" in k["gruende"] and k["anzahl_ohne_ek"] == 1
    assert code(versenden(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    assert code(exportieren(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    # optionale Position ohne EK
    d = positionen(client, a["id"], [pos("Gut", ek=100, vk=200), pos("Option ohne EK", vk=50, ist_optional=True)])
    assert d["kalkulation"]["unter_mindestmarge"] is True and "ek_fehlt" in d["kalkulation"]["gruende"]
    assert code(versenden(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    # Option mit Verlust neben hoher Pflichtmarge
    d = positionen(client, a["id"], [pos("Gut", ek=100, vk=200), pos("Option Verlust", ek=100, vk=90, ist_optional=True)])
    assert d["kalkulation"]["unter_mindestmarge"] is True and "option_unter_mindestmarge" in d["kalkulation"]["gruende"]
    assert code(versenden(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    # Rabatt drückt die Marge unter die Grenze
    d = positionen(client, a["id"], [pos("Gut mit Rabatt", ek=100, vk=120, rabatt_pct=10)])
    assert d["kalkulation"]["unter_mindestmarge"] is True
    # EK 0 ist eine bewusste Angabe und keine Lücke
    d = positionen(client, a["id"], [pos("Gratis-Muster", ek=0, vk=10)])
    assert d["kalkulation"]["unter_mindestmarge"] is False
    # Genau auf der Grenze (20 %) ist nicht darunter
    d = positionen(client, a["id"], [pos("Grenze", ek=80, vk=100)])
    assert d["kalkulation"]["marge_pct"] == 20 and d["kalkulation"]["unter_mindestmarge"] is False
    versenden(client, a["id"])


def test_abnahme_a03_mindestmarge_einstellbar_nicht_abschaltbar(client, testnutzer):
    """[A-03] Die Grenze ist einstellbar (GF), nicht leer setzbar; die Prüfung folgt dem neuen Wert."""
    a, _ = _unter_marge(client)
    als(client, "TVK")
    r = client.patch(f"{API}/einstellungen/mindestmarge_pct", json={"wert": 0})
    assert r.status_code == 403
    r = einstellung(client, "mindestmarge_pct", None, 422)
    for falsch in (-1, 101):
        einstellung(client, "mindestmarge_pct", falsch, 422)
    einstellung(client, "mindestmarge_pct", 5)
    als(client, "TVK")
    assert lesen(client, a["id"])["kalkulation"]["unter_mindestmarge"] is False
    exportieren(client, a["id"])


def test_abnahme_a03_ablehnung_durch_gf(client, testnutzer):
    """[A-03] Lehnt die GF ab, bleibt das Angebot gesperrt; der Verkäufer erfährt es."""
    a, _ = _unter_marge(client)
    als(client, "TVK")
    fr = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "bitte"}).json()
    als(client, "TGF")
    r = client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "ablehnen", "kommentar": "zu billig"})
    assert r.status_code == 200, r.text
    als(client, "TVK")
    assert lesen(client, a["id"])["status"] == "entwurf"
    assert code(exportieren(client, a["id"], 409)) == "mindestmarge_freigabe_noetig"
    assert benachrichtigungen(client, "TVK", "freigabe_entschieden")


def test_abnahme_a03_verkaeufer_ohne_ek_recht_kann_a03_befolgen(client, testnutzer, startvorlagen):
    """[A-03] [R-02] Ohne EK-Recht kein Margen-Anzeiger, aber Sperre greift, Freigabe anforderbar, danach Versand."""
    gesendet_leeren()
    a, _ = _unter_marge(client)
    rechte_setzen(client, "TVK", {"preise.ek_sehen": False})
    als(client, "TVK")
    x = lesen(client, a["id"])
    assert "unter_mindestmarge" not in x["kalkulation"] and "gruende" not in x["kalkulation"]
    r = versenden(client, a["id"], 409)
    assert code(r) == "mindestmarge_freigabe_noetig" and "marge_zu_niedrig" not in r.text
    r = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={"kommentar": "bitte prüfen"})
    assert r.status_code == 201, r.text
    als(client, "TGF")
    fr = client.get(f"{API}/freigaben", params={"typ": "mindestmarge", "status": "offen"}).json()["eintraege"]
    assert len(fr) == 1 and "marge_zu_niedrig" in fr[0]["daten"]["gruende"]  # die GF sieht die Gründe
    assert client.post(f"{API}/freigaben/{fr[0]['id']}/entscheiden", json={"entscheidung": "freigeben"}).status_code == 200
    als(client, "TVK")
    versenden(client, a["id"])


# ---------------------------------------------------------------- A-04 Ähnliche frühere Positionen


def test_abnahme_a04_aehnliche_produkte_mit_preis_aus_frueheren_angeboten(client, testnutzer):
    """[A-04] Gleiche (Artikel) und ähnliche (Text) Produkte aus früheren Angeboten mit dem dort angebotenen Preis."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    als(client, "TVK")
    r = client.post(f"{API}/artikel", json={"artikelnummer": "P6060-40", "hersteller": "Muster", "bezeichnung": "LED-Panel 60x60 4000K",
                                            "produktgruppe": "leuchten", "ek_listenpreis": 70.0})
    assert r.status_code == 201, r.text
    art = r.json()
    f1, _ = kunde(client, "Früher Kunde Eins GmbH")
    f2, _ = kunde(client, "Früher Kunde Zwei GmbH")
    alt1 = angebot(client, f1["id"])
    positionen(client, alt1["id"], [pos("LED-Panel 60x60 4000K weiß", menge=12, ek=84.5, vk=129.0, rabatt_pct=5),
                                    pos("Hallenstrahler 150W", menge=2, ek=150, vk=240)])
    alt2 = angebot(client, f2["id"])
    positionen(client, alt2["id"], [pos("Panel mit Artikel", menge=3, artikel_id=art["id"], vk=111.11)])
    storno = angebot(client, f2["id"])
    positionen(client, storno["id"], [pos("LED-Panel 60x60 4000K storniert", ek=1, vk=99.99)])
    client.patch(f"{API}/angebote/{storno['id']}", json={"status": "storniert"})
    neu = angebot(client, f1["id"])
    positionen(client, neu["id"], [pos("LED-Panel 60x60 4000K weiß", ek=1, vk=5.55)])

    r = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "LED Panel 60x60 4000 K", "artikel_id": art["id"], "ohne_angebot_id": neu["id"]})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t, "keine Treffer"
    assert t[0]["gleicher_artikel"] is True and t[0]["angebot"]["nummer"] == alt2["nummer"] and t[0]["vk_einzel"] == 111.11
    treffer1 = [x for x in t if x["angebot"]["id"] == alt1["id"]]
    assert len(treffer1) == 1, t
    x = treffer1[0]
    # Preis stammt aus dem früheren Angebot, nicht aus dem Artikelstamm
    assert (x["vk_einzel"], x["rabatt_pct"], x["menge"]) == (129.0, 5, 12)
    assert x["vk_einzel_netto"] == pytest.approx(122.55)
    assert x["firma"]["name"] == "Früher Kunde Eins GmbH" and x["angebot"]["datum"]
    nummern = {y["angebot"]["nummer"] for y in t}
    assert storno["nummer"] not in nummern and neu["nummer"] not in nummern
    assert all("Hallenstrahler" not in y["text"] for y in t)
    # Grenzfall: ganz anderer Text -> keine Treffer; weder Text noch Artikel -> 422
    r = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "Wärmepumpe Sole-Wasser"})
    assert r.status_code == 200 and r.json() == []
    assert client.get(f"{API}/angebotspositionen/aehnliche").status_code == 422


def test_abnahme_a04_nur_preise_sichtbarer_firmen(client, testnutzer):
    """[A-04] [R-02] Wer eine Firma nicht sieht, bekommt deren frühere Preise auch nicht als ähnliche Position."""
    f, _ = kunde(client, "Verborgen Kunde GmbH")
    alt = angebot(client, f["id"], kuerzel="TID")
    positionen(client, alt["id"], [pos("Lichtband 1500 mm DALI", ek=40, vk=88)])
    rechte_setzen(client, "TVK", {"firma.lesen_alle": False})
    als(client, "TVK")
    r = client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "Lichtband 1500 mm DALI"})
    assert r.status_code == 200 and r.json() == []
    als(client, "TID")
    assert len(client.get(f"{API}/angebotspositionen/aehnliche", params={"text": "Lichtband 1500 mm DALI"}).json()) == 1


# ---------------------------------------------------------------- A-05 Duplizieren


def test_abnahme_a05_duplizieren_mit_geaenderter_stueckzahl(client, testnutzer):
    """[A-05] Duplizieren, Stückzahlen anpassen (je Position und per Faktor), Preise bleiben, Vorlage unverändert."""
    gruppe(client, "leuchten", "Leuchten", 1.45, 1.30)
    f, b = kunde(client, "Großkunde Standard AG")
    a = angebot(client, f["id"], ansprechpartner_id=b, einleitung="Standardset", schlusstext="Danke")
    vorlage = positionen(client, a["id"], [
        pos("Panel", menge=10, ek=84.5, gruppe_code="leuchten"),
        pos("Treiber", menge=10, ek=20, vk=35),
        pos("Schiene", menge=2.5, einheit="m", ek=4, vk=7.95),
        pos("Option Sensor", menge=3, ek=10, vk=25, ist_optional=True),
    ])
    pid = [p["id"] for p in vorlage["positionen"]]
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengenfaktor": 1.5, "mengen": {str(pid[0]): 30, str(pid[1]): 0}})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["id"] != a["id"] and d["nummer"] != a["nummer"] and d["status"] == "entwurf"
    assert d["vorlage_angebot"]["id"] == a["id"] and d["ansprechpartner"]["id"] == b
    assert d["einleitung"] == "Standardset" and d["schlusstext"] == "Danke"
    ps = d["positionen"]
    assert [p["text"] for p in ps] == ["Panel", "Schiene", "Option Sensor"]
    assert [p["pos_nr"] for p in ps] == [1, 2, 3]
    assert [p["menge"] for p in ps] == [30, 3.75, 5]  # 3 Stk × 1,5 = 4,5 -> 5 (kaufmännisch)
    assert [p["vk_einzel"] for p in ps] == [122.53, 7.95, 25.0]
    assert ps[0]["faktor_quelle"] == "standard" and ps[2]["ist_optional"] is True
    assert d["kalkulation"]["vk_netto"] == pytest.approx(30 * 122.53 + 3.75 * 7.95)
    # Vorlage unverändert
    v = lesen(client, a["id"])
    assert [p["menge"] for p in v["positionen"]] == [10, 10, 2.5, 3]
    # Duplikat ist bearbeitbar
    positionen(client, d["id"], [pos("Panel", menge=31, ek=84.5, gruppe_code="leuchten")])


def test_abnahme_a05_duplizieren_aus_versendetem_angebot_und_grenzen(client, testnutzer, startvorlagen):
    """[A-05] Auch aus versendet/exportiert; Freigabe der Vorlage gilt nicht fürs Duplikat; ungültige Mengen abgelehnt."""
    gesendet_leeren()
    a, b = _unter_marge(client, "Dupli Freigabe GmbH")
    als(client, "TVK")
    fr = client.post(f"{API}/angebote/{a['id']}/freigabe-anfordern", json={}).json()
    als(client, "TGF")
    client.post(f"{API}/freigaben/{fr['id']}/entscheiden", json={"entscheidung": "freigeben"})
    als(client, "TVK")
    versenden(client, a["id"])
    exportieren(client, a["id"])
    client.patch(f"{API}/angebote/{a['id']}", json={"lexware_nummer": "AG9001"})
    pid = lesen(client, a["id"])["positionen"][0]["id"]
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengen": {str(pid): 20}})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "entwurf" and d["exportiert_am"] is None and d["lexware_nummer"] is None
    assert d["annahme"]["link"] is None and d["mails"] == [] and d["freigabe"] is None
    assert d["positionen"][0]["menge"] == 20 and d["bearbeitbar"] is True
    assert code(versenden(client, d["id"], 409)) == "mindestmarge_freigabe_noetig"
    # ungültige Eingaben
    for body, erwartet in (({"mengen": {str(pid): -1}}, 422), ({"mengen": {"999999": 5}}, 422), ({"mengenfaktor": 0}, 422),
                           ({"mengen": {str(pid): 0}}, 422)):
        r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json=body)
        assert r.status_code == erwartet, (body, r.text)
    assert code(client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"mengen": {str(pid): 0}})) == "keine_positionen"
    # andere Firma (weitere Gesellschaft des Kunden): Ansprechpartner wird nicht mitgenommen
    f2 = neue_firma(client, "Dupli Tochter GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": f2["id"]})
    assert r.status_code == 201, r.text
    assert r.json()["firma"]["id"] == f2["id"] and r.json()["ansprechpartner"] is None
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={"firma_id": f2["id"], "ansprechpartner_id": b})
    assert r.status_code == 422 and code(r) == "ansprechpartner_falsche_firma"


def test_abnahme_a05_duplizieren_nur_mit_recht(client, testnutzer):
    """[A-05] Ohne angebot.bearbeiten kein Duplizieren."""
    a, _ = _unter_marge(client, "Recht Dupli GmbH")
    als(client, "TEA")
    r = client.post(f"{API}/angebote/{a['id']}/duplizieren", json={})
    assert r.status_code == 403
