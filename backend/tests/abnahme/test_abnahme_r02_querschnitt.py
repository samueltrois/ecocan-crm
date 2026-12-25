"""Abnahme R-02, Querschnittsprüfung nach docs/architektur.md §14.7 (mit den Entscheidungen §14.13) [R-02] [T-07] [T-08].

Wortlaut R-02: Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten.

Prüferin: TVK (Vorlage verkauf) mit den Abweichungen firma.lesen_alle = false und preise.ek_sehen = false, Betreuerin der
eigenen Firmen E und G. Fremde Firma F (Merkmal R02FREMD in jedem zugehörigen Datensatz), fremder Lieferant L (Merkmal
R02LIEF). Geprüft wird mechanisch:
- alle GET-Pfade aus app.openapi() (Pfad- und Pflicht-Query-Parameter aus einer Zuordnung; ein unbekannter Name lässt den
  Test scheitern), Listen ohne Filter und mit firma_id/projekt_id von F;
- lesende POST und Downloads (Tourvorschlag, Angebotsexport, Referenzliste als xlsx, Dokument-Download);
- alle lesenden MCP-Werkzeuge (readOnlyHint) mit einem MCP-Token der Prüferin (ein Werkzeug ohne Aufruf lässt den Test
  scheitern);
- zweiter Durchlauf mit zusätzlich protokoll.lesen, dsgvo.ausfuehren und mailing.versenden (sonst blieben Protokoll,
  Auskunft und Empfängervorschau bei 403 ungeprüft), ab Block W dazu auswertung.alle und bericht.empfangen;
- Auswertungen (Block W, §15.2): alle Gruppen, Ebenen, Umfänge und Formate (json, csv, xlsx) und alle Id-Filter. Summen
  verraten auch ohne Namen etwas, deshalb werden zusätzlich die Beträge von F und die Mischsummen E+F gesucht.
Erwartet: 403/404/422 oder 200 ohne Merkmal von F, R02LIEF nur in den Ausnahmen aus §14.7/§14.13 E3, kein verbotener
EK-/Margen-Schlüssel (auch nicht mit null). Ausnahmen sind an ihren Ort gebunden. Nur erfundene Testdaten.

Datenaufbau per API, solange die Prüferin noch alles sieht; Anrufe, E-Mails, Benachrichtigungen, Aufgaben, Ausschreibung,
Förderung und Freigaben per SQL (wie es Telefonanlage, Outlook, Worker und Freigabe-Ablauf täten).
"""

import csv
import io
import itertools
import json
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.db import neue_sitzung
from tests.abnahme._angebot_basis import gruppe, pos, positionen
from tests.abnahme._basis import API, als, benutzer, fehlercode, neue_firma, tag
from tests.abnahme._bestellung_basis import beteiligen, bestellung, lieferung
from tests.abnahme.test_abnahme_t08_mcp import _ergebnis, _lauf, _mcp_token, mcp_url  # noqa: F401
from tests.hilfen import als_admin

FREMD = "R02FREMD"
LIEF = "R02LIEF"
# Einkaufspreise und Margen der Testdaten (dürfen ohne preise.ek_sehen nirgends stehen)
EK_WERTE = ("7777.77", "7777,77", "6543.21", "6543,21", "333.33", "333,33", "4321.09", "4321,09", "2222.22", "2222,22", "1.66", "1,66",
            # Margen daraus: E 8888 - 6543,21 und 10000 - 2222,22; F 9999 - 7777,77 und 12000 - 4321,09
            "2344.79", "2344,79", "7777.78", "7777,78", "2221.23", "2221,23", "7678.91", "7678,91")
# Beträge von F (Bestellung, Rechnung, Budget offen/verloren, gewichtet) und Summen E+F: dürfen nirgends stehen [W-01..W-04]
FREMD_WERTE = ("9999", "12000", "71111", "61111", "21333.3", "21333,3", "14933.31", "14933,31", "81111",
               "18887", "22000", "123333", "102222", "47444.3", "47444,3", "152222", "204444", "133333")

# Verbotene Schlüssel (§14.7): ^ek_ verankert, die übrigen als Teilwort
VERBOTEN_ANKER = re.compile(r"^ek_")
VERBOTEN_TEIL = re.compile(r"marge|faktor|materialmarge|lieferantenrechnungen|anzahl_ohne_ek|gruende|unter_mindestmarge")
# Ausnahmen, an den Ort gebunden
PLANWERTE_PROJEKT = {"marge_pct", "erwartete_marge", "erwartete_marge_gewichtet"}   # Frage 41, nur in Projekt-Objekten
PLANWERTE_FORECAST = {"erwartete_marge", "erwartete_marge_gewichtet"}               # §15.2, nur Forecast und Pipeline
PLANWERTE_ORTE = {   # Ort -> erlaubte Stellen (Zeilen und Summen), sonst nirgends in den Auswertungen
    "/auswertungen/forecast": re.compile(r"^\.(summe|zeilen\[\d+\])$"),
    "mcp:forecast_lesen": re.compile(r"^\.(summe|zeilen\[\d+\])$"),
    "/auswertungen/pipeline": re.compile(r"^\.(summe_pipeline|summe_offen|phasen\[\d+\])$"),
}
LIEFERANT_SCHLUESSEL = {"id", "name", "sichtbar", "ist_lieferant"}                   # §14.13 E3
OEFFENTLICH = {"/gesundheit", "/abmelden/{token}", "/t/{token}.gif", "/annahme/{token}"}

# Bekannte Befunde: (Ort, Art) -> Befund-Kennung (docs/abnahme-block-r.md). Ein bekannter Fund, der nicht mehr auftritt,
# lässt den Test ebenfalls scheitern (dann Eintrag entfernen).
BEKANNT: dict[tuple[str, str], str] = {}


def _sql(befehl: str, **p):
    with neue_sitzung(kanal="job") as s:
        e = s.execute(text(befehl), p)
        try:
            w = e.scalar()
        except Exception:  # noqa: BLE001 – Anweisung ohne Ergebnis
            w = None
        s.commit()
        return w


# ---------------------------------------------------------------- Datenaufbau


def _im_gj(delta: int, heute: date | None = None) -> str:
    """Heute + delta, aber nie vor dem 1.7. des laufenden Geschäftsjahres: Die Auswertungen rechnen im Standard mit dem laufenden
    Geschäftsjahr. Ohne die Grenze lägen die Belege vom 1. bis 3. Juli im Vorjahr (H-W5)."""
    heute = heute or date.today()
    beginn = date(heute.year if heute.month >= 7 else heute.year - 1, 7, 1)
    return max(heute + timedelta(days=delta), beginn).isoformat()


def _aufbau(client) -> dict:
    tvk, tgf, tid = benutzer("TVK"), benutzer("TGF"), benutzer("TID")
    e = neue_firma(client, "Eigenwerk E GmbH", betreuer_id=tvk, typen=["kunde"], plz="4020", ort="Linz", telefon="+43732111222",
                   email="info@eigenwerk-e.example", uid="ATU11112222")
    g = neue_firma(client, "Gutlicht G GmbH", betreuer_id=tvk, typen=["kunde"], plz="8010", ort="Graz")
    f = neue_firma(client, f"{FREMD} Fremdbau F GmbH", typen=["kunde"], plz="1010", ort=f"Wien {FREMD}", strasse=f"{FREMD}gasse 1",
                   telefon="+43199988877", email="info@r02fremd-f.example", uid="ATU99998888")
    l = neue_firma(client, f"{LIEF} Leuchtenhandel L AG", typen=["lieferant"], plz="4600", ort="Wels", telefon="+43724255566",
                   strasse="Lieferweg 7")
    for fid, br, la in ((e["id"], 48.30, 14.29), (f["id"], 48.21, 16.37), (g["id"], 47.07, 15.44), (l["id"], 48.16, 14.03)):
        _sql("UPDATE firma SET geo_breite = :b, geo_laenge = :l WHERE id = :i", b=br, l=la, i=fid)
    # Konzern mit E und F
    als(client, "TID")
    r = client.post(f"{API}/konzerne", json={"name": "Querschnitt Holding"})
    assert r.status_code == 201, r.text
    konzern = r.json()["id"]
    for fid in (e["id"], f["id"]):
        assert client.patch(f"{API}/firmen/{fid}", json={"konzern_id": konzern}).status_code == 200
    # Personen
    personen = {}
    for schl, fid, name, mail in (("f", f["id"], f"{FREMD}mann", "p@r02fremd-f.example"), ("l", l["id"], f"{LIEF}huber", "p@lief.example"),
                                  ("e", e["id"], "Eigenmann", "p@eigenwerk-e.example")):
        r = client.post(f"{API}/personen", json={"vorname": "Kai", "nachname": name, "mobil": "+436641234" + str(len(personen)),
                                                 "beschaeftigung": {"firma_id": fid, "email": mail, "telefon": "+4373277766" + str(len(personen))}})
        assert r.status_code == 201, r.text
        personen[schl] = r.json()
    # Projekte: F (fremd, GF verantwortlich), E (TVK verantwortlich)
    als(client, "TGF")
    r = client.post(f"{API}/projekte", json={"name": f"{FREMD} Halle F", "phase": "anfrage", "wiedervorlage_am": tag(7),
                                             "verantwortlich_id": tgf, "marge_pct": 21})
    assert r.status_code == 201, r.text
    pf = r.json()
    beteiligen(client, pf["id"], [(f["id"], "auftraggeber")], kuerzel="TGF")
    # Block W: Planwerte (Forecast, Pipeline) und je ein verlorenes Projekt von F und E (beide GF verantwortlich)
    monat = tag(0)[:7] + "-01"
    r = client.patch(f"{API}/projekte/{pf['id']}", json={"budgetpreis": 71111, "wahrscheinlichkeit_pct": 30, "vergabemonat": monat})
    assert r.status_code == 200, r.text
    for fid, name, budget in ((f["id"], f"{FREMD} Verloren", 61111), (e["id"], "Eigen verloren", 41111)):
        r = client.post(f"{API}/projekte", json={"name": name, "phase": "anfrage", "wiedervorlage_am": tag(7), "verantwortlich_id": tgf,
                                                 "budgetpreis": budget})
        assert r.status_code == 201, r.text
        beteiligen(client, r.json()["id"], [(fid, "auftraggeber")], kuerzel="TGF")
        r = client.patch(f"{API}/projekte/{r.json()['id']}", json={"phase": "verloren", "verlustgrund": "preis"})
        assert r.status_code == 200, r.text
    # Ampel (P-09): Projekt von F bei einem Verkäufer (TEA), Wiedervorlage überfällig
    r = client.post(f"{API}/projekte", json={"name": f"{FREMD} Ampel", "phase": "anfrage", "wiedervorlage_am": tag(-1),
                                             "verantwortlich_id": benutzer("TEA"), "budgetpreis": 81111})
    assert r.status_code == 201, r.text
    beteiligen(client, r.json()["id"], [(f["id"], "auftraggeber")], kuerzel="TGF")
    als(client, "TVK")
    r = client.post(f"{API}/projekte", json={"name": "Eigenhalle E", "phase": "anfrage", "wiedervorlage_am": tag(7), "verantwortlich_id": tvk,
                                             "budgetpreis": 52222, "wahrscheinlichkeit_pct": 50, "marge_pct": 10, "vergabemonat": monat})
    assert r.status_code == 201, r.text
    pe = r.json()
    beteiligen(client, pe["id"], [(e["id"], "auftraggeber")])
    # Angebote mit EK: F (TGF), E (TVK)
    gruppe(client, "querschnitt", "Querschnitt", 1.66, None)
    als(client, "TGF")
    af = client.post(f"{API}/angebote", json={"firma_id": f["id"], "vertriebsweg": "direkt", "datum": "2026-12-22",
                                              "projekt_id": pf["id"]})
    assert af.status_code == 201, af.text
    af = af.json()
    positionen(client, af["id"], [pos(f"{FREMD} Strahler", menge=1, ek=333.33, gruppe_code="querschnitt"),
                                  pos("ohne EK", menge=1, vk=10)])
    als(client, "TVK")
    ae = client.post(f"{API}/angebote", json={"firma_id": e["id"], "vertriebsweg": "direkt", "datum": "2026-12-22", "projekt_id": pe["id"]})
    assert ae.status_code == 201, ae.text
    ae = ae.json()
    artikel = _sql("INSERT INTO artikel (lieferant_firma_id, produktgruppe_id, ek_listenpreis, artikelnummer, bezeichnung, einheit) "
                   "VALUES (:l, (SELECT id FROM produktgruppe WHERE code = 'querschnitt'), 333.33, 'Q-1', 'Eigenleuchte', 'Stk') "
                   "RETURNING id", l=l["id"])
    positionen(client, ae["id"], [pos("Eigenleuchte", menge=1, ek=333.33, gruppe_code="querschnitt", artikel_id=artikel),
                                  pos("Montage", menge=1, ek=50, vk=100)])
    _sql("UPDATE angebot SET status = 'versendet', annahme_token = gen_random_uuid() WHERE id = :a", a=ae["id"])
    _sql("UPDATE angebot SET status = 'angenommen', angenommen_am = now(), angenommen_name = 'Eva Eigen' WHERE id = :a", a=ae["id"])
    # Bestellungen: F (Lieferant L), E (Lieferant L) mit EK, Lieferungen, Reklamationen
    bf = bestellung(client, f["id"], l["id"], vk=9999.0, ek_netto=7777.77, kuerzel="TGF", bestelldatum=_im_gj(-3),
                    projekt_id=pf["id"], konditionen=f"{FREMD} Skonto", verkaeufer_id=tgf)
    lf = lieferung(client, bf["id"], _im_gj(-2), lieferschein_nr=f"{FREMD}-LS")
    be = bestellung(client, e["id"], l["id"], vk=8888.0, ek_netto=6543.21, kuerzel="TVK", bestelldatum=_im_gj(-3),
                    projekt_id=pe["id"], angebot_id=ae["id"], verkaeufer_id=tvk)
    le = lieferung(client, be["id"], _im_gj(-2), lieferschein_nr="EIGEN-LS")
    als(client, "TGF")
    rf = client.post(f"{API}/reklamationen", json={"art": "reklamation", "firma_id": f["id"], "beschreibung": f"{FREMD} flackert",
                                                   "lieferung_id": lf["id"]})
    assert rf.status_code == 201, rf.text
    als(client, "TVK")
    re_ = client.post(f"{API}/reklamationen", json={"art": "garantiefall", "firma_id": e["id"], "beschreibung": "Treiber defekt",
                                                    "lieferung_id": le["id"]})
    assert re_.status_code == 201, re_.text
    # Rechnungen: F Kunde/Lieferant, E Kunde/Lieferant (für die Nachkalkulation von E)
    als(client, "TID")
    rechnungen = {}
    for schl, art, fid, pid, nr, betrag in (("f_aus", "ausgang", f["id"], pf["id"], f"{FREMD}-AR", 12000),
                                            ("f_ein", "eingang", l["id"], pf["id"], f"{FREMD}-ER", 4321.09),
                                            ("e_aus", "ausgang", e["id"], pe["id"], "EIGEN-AR", 10000),
                                            ("e_ein", "eingang", l["id"], pe["id"], "EIGEN-ER", 2222.22)):
        r = client.post(f"{API}/rechnungen", json={"art": art, "nummer": nr, "firma_id": fid, "projekt_id": pid,
                                                  "rechnungsdatum": _im_gj(-2), "betrag_netto": betrag})
        assert r.status_code == 201, r.text
        rechnungen[schl] = r.json()["id"]
    # Verlauf und Dokumente (F, L, E)
    verlauf, dokumente = {}, {}
    for schl, fid, merk in (("f", f["id"], FREMD), ("l", l["id"], LIEF), ("e", e["id"], "Eigen")):
        r = client.post(f"{API}/verlauf", json={"firma_id": fid, "person_id": personen[schl]["id"], "art": "notiz",
                                                "betreff": f"{merk} Betreff", "text": f"{merk} Notiz"})
        assert r.status_code == 201, r.text
        verlauf[schl] = r.json()["id"]
        r = client.post(f"{API}/dokumente", data={"firma_id": str(fid), "beschreibung": f"{merk} Datenblatt"},
                        files={"datei": (f"{merk}.pdf", f"%PDF-1.4 {merk} Inhalt".encode(), "application/pdf")})
        assert r.status_code == 201, r.text
        dokumente[schl] = r.json()["id"]
    # Lead von F
    als(client, "TGF")
    r = client.post(f"{API}/leads", json={"quelle": "messe", "firmenname": f"{FREMD} Lead", "firma_id": f["id"]})
    assert r.status_code == 201, r.text
    lead = r.json()["id"]
    # Entwurf der Prüferin mit Firma F (angelegt, als F sichtbar war)
    als(client, "TVK")
    r = client.post(f"{API}/entwuerfe", json={"aktionen": [{"typ": "notiz", "firma_id": f["id"], "text": "Rückruf"}]})
    assert r.status_code == 201, r.text
    entwurf = r.json()["id"]
    # Tour E, F, G der Prüferin (F noch sichtbar)
    r = client.post(f"{API}/touren", json={"datum": "2026-12-30", "firma_ids": [e["id"], f["id"], g["id"]],
                                           "start": {"breite": 47.80, "laenge": 13.04}, "rueckkehr": True})
    assert r.status_code == 201, r.text
    tour = r.json()
    assert FREMD in r.text
    # Mailing (GF, Zielgruppe Kunden: Person von F ist Empfängerin)
    als(client, "TGF")
    _sql("UPDATE person SET werbung_erlaubt = true WHERE id IN (:a, :b)", a=personen["f"]["id"], b=personen["e"]["id"])
    r = client.post(f"{API}/mailings", json={"name": "Querschnitt Winter", "betreff": "Neu", "inhalt": "Text",
                                             "zielgruppe": {"firmentypen": ["kunde"]}})
    assert r.status_code == 201, r.text
    mailing = r.json()["id"]
    # Anruf und E-Mail von F (Telefonanlage, Outlook)
    anruf = _sql("INSERT INTO anruf (richtung, rufnummer, beginn, herkunft, erkannt_firma_id, erkannt_person_id, benutzer_id) "
                 "VALUES ('eingehend', '+43199988877', now(), 'ereignis', :f, :p, :b) RETURNING id", f=f["id"], p=personen["f"]["id"], b=tvk)
    email = _sql("INSERT INTO email_nachricht (richtung, herkunft, absender, empfaenger, betreff, inhalt_text, gesendet_am, "
                 "postfach_benutzer_id) VALUES ('eingehend', 'outlook_sync', 'p@r02fremd-f.example', "
                 "jsonb_build_array('verkauf.test@ecocan.example'), :b, :t, now(), :u) RETURNING id",
                 b=f"{FREMD} Anfrage", t=f"{FREMD} Inhalt", u=tvk)
    # Ausschreibung und Förderung von F
    ausschreibung = _sql("INSERT INTO ausschreibung (projekt_id, bezeichnung, abgabefrist) VALUES (:p, :b, current_date + 9) RETURNING id",
                         p=pf["id"], b=f"{FREMD} LV")
    foerderung = _sql("INSERT INTO foerderung (projekt_id, programm_id, notiz) VALUES (:p, (SELECT id FROM auswahlwert "
                      "WHERE liste = 'foerderprogramm' LIMIT 1), :n) RETURNING id", p=pf["id"], n=f"{FREMD} Förderung")
    # Aufgaben (E6): fremde Aufgabe (GF) mit Merkmal im Titel; eigene Aufgabe der Prüferin mit Firma F und Projekt von E
    aufgabe_f = _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, firma_id) VALUES ('aufgabe', :t, current_date, :v, :f) "
                     "RETURNING id", t=f"{FREMD} Aufgabe", v=tgf, f=f["id"])
    aufgabe_eigen = _sql("INSERT INTO aufgabe (art, titel, faellig_am, verantwortlich_id, firma_id, projekt_id, person_id) "
                         "VALUES ('aufgabe', 'Rückruf Kunde', current_date, :v, :f, :p, :pp) RETURNING id",
                         v=tvk, f=f["id"], p=pe["id"], pp=personen["f"]["id"])
    # Freigaben: Mindestmarge zum eigenen Angebot (daten mit EK), Personen-Vorschlag bei F, Firmenvorschlag der Prüferin
    fr_marge = _sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, bezug_tabelle, bezug_id, beantragt_von) VALUES "
                    "('mindestmarge', 'angebot.marge_freigeben', jsonb_build_object('stand', 1, 'angebotsnummer', 'A-Q-1', "
                    "'begruendung', 'Messepreis', 'marge_pct', 1.66, 'ek_gesamt', 333.33, 'gruende', jsonb_build_array('ek_fehlt'), "
                    "'anzahl_ohne_ek', 1, 'unter_mindestmarge', true), 'angebot', :a, :b) RETURNING id", a=ae["id"], b=tvk)
    fr_person = _sql("INSERT INTO freigabe (typ, erforderliches_recht, daten, beantragt_von) VALUES ('person_anlage', 'person.freigeben', "
                     "jsonb_build_object('firma_id', CAST(:f AS bigint), 'nachname', CAST(:n AS text)), :b) RETURNING id",
                     f=f["id"], n=f"{FREMD}neu", b=tid)
    # Benachrichtigungen der Prüferin (E5) mit Merkmal im Text, eine ungelesen
    glocke = {}
    for bt, bi in (("projekt", pf["id"]), ("ausschreibung", ausschreibung), ("angebot", af["id"]), ("lieferung", lf["id"]),
                   ("aufgabe", aufgabe_eigen)):
        glocke[bt] = _sql("INSERT INTO benachrichtigung (benutzer_id, art, titel, text, bezug_tabelle, bezug_id, schluessel, gelesen_am) "
                          "VALUES (:b, 'test', :t, :x, :bt, :bi, :s, CASE WHEN :bt = 'projekt' THEN NULL ELSE now() END) RETURNING id",
                          b=tvk, t="Hinweis", x=f"{FREMD} Hinweis", bt=bt, bi=bi, s="querschnitt:" + bt)
    glocke_eigen = _sql("INSERT INTO benachrichtigung (benutzer_id, art, titel, text, bezug_tabelle, bezug_id, schluessel) "
                        "VALUES (:b, 'test', 'Eigen', 'Eigen Hinweis', 'projekt', :p, 'querschnitt:eigen') RETURNING id", b=tvk, p=pe["id"])
    # Block W: Team, Soll und ein Monatsbericht (nur Berichtsberechtigte dürfen ihn lesen)
    als_admin(client)
    r = client.post(f"{API}/teams", json={"name": "Team Querschnitt"})
    assert r.status_code == 201, r.text
    team = r.json()["id"]
    assert client.patch(f"{API}/benutzer/{tvk}", json={"team_id": team}).status_code == 200
    als(client, "TGF")
    r = client.post(f"{API}/berichte/monatsbericht", json={"versenden": False})
    assert r.status_code == 201, r.text
    bericht = r.json()["id"]
    return {
        "team": team, "bericht": bericht,
        "e": e, "f": f, "g": g, "l": l, "konzern": konzern, "personen": personen, "pf": pf, "pe": pe, "af": af, "ae": ae,
        "bf": bf, "be": be, "lf": lf, "le": le, "rf": rf.json(), "re": re_.json(), "rechnungen": rechnungen, "verlauf": verlauf,
        "dokumente": dokumente, "lead": lead, "entwurf": entwurf, "tour": tour, "mailing": mailing, "anruf": anruf, "email": email,
        "ausschreibung": ausschreibung, "foerderung": foerderung, "aufgabe_f": aufgabe_f, "aufgabe_eigen": aufgabe_eigen,
        "fr_marge": fr_marge, "fr_person": fr_person, "glocke": glocke, "glocke_eigen": glocke_eigen,
    }


def _pruefer(client, *zusatz: str) -> None:
    als_admin(client)
    abw = [{"recht_code": "firma.lesen_alle", "erlaubt": False}, {"recht_code": "preise.ek_sehen", "erlaubt": False}]
    abw += [{"recht_code": z, "erlaubt": True} for z in zusatz]
    r = client.put(f"{API}/benutzer/{benutzer('TVK')}/rechte", json={"abweichungen": abw})
    assert r.status_code == 200, r.text
    als(client, "TVK")


# ---------------------------------------------------------------- Prüfregeln


def _wert_in(wert: str, text_: str) -> bool:
    """Betrag mit Zifferngrenzen suchen (Zeitstempel wie :51.660123 oder 141.66 km treffen sonst zufällig)."""
    return re.search(rf"(?<![\d.,]){re.escape(wert)}(?!\d)", text_) is not None


def _funde_json(daten, ort: str, lieferanten_liste: bool = False) -> list[tuple[str, str]]:
    """Verbotene Schlüssel und unerlaubte Vorkommen der Merkmale in einer JSON-Antwort."""
    funde: list[tuple[str, str]] = []
    # §14.7: Dublettenprüfung zeigt Name, PLZ, Ort ohne id (K-02/K-03); Anruferkennung nur den Namen ohne id (K-17)
    planwerte_ort = PLANWERTE_ORTE.get(ort.split("?")[0])
    auswertung = ort.startswith("/auswertungen/")
    ausnahme_fremd = {"/firmen/aehnliche": {"name", "plz", "ort"}, "/telefon/erkennen": {"name"}}.get(ort.split("?")[0], set())

    def text_pruefen(v: str, pfad: str, k: str, obj: dict | None, obj_schluessel: str | None):
        if FREMD in v:
            erlaubt = k in ausnahme_fremd and obj is not None and obj.get("id") is None
            if not erlaubt:
                funde.append((ort, f"merkmal:{pfad}"))
        if LIEF in v:
            erlaubt = k == "name" and obj is not None and (
                (obj_schluessel == "lieferant" and set(obj) <= LIEFERANT_SCHLUESSEL and not auswertung)
                # §15.2: nur umsatz-marge?gruppe=lieferant, genau diese drei Schlüssel
                or (obj_schluessel == "lieferant" and set(obj) == {"id", "name", "sichtbar"} and obj["sichtbar"] is False
                    and ort.startswith("/auswertungen/umsatz-marge?") and "gruppe=lieferant" in ort)
                or (lieferanten_liste and set(obj) == {"id", "name", "ort"}))
            if not erlaubt:
                funde.append((ort, f"lieferant_merkmal:{pfad}"))

    def gehe(x, pfad: str, schluessel: str | None):
        """x ist unter `schluessel` gespeichert (bei Listenelementen der Schlüssel der Liste)."""
        if isinstance(x, dict):
            ist_projekt = "phase" in x and ("wiedervorlage_am" in x or "verantwortlich" in x)
            for k, v in x.items():
                p = f"{pfad}.{k}"
                if k in ("ek_sichtbar", "nur_sichtbare_firmen"):   # nennt nur das eigene Recht (§14.13 E1, §15.2)
                    if not isinstance(v, bool):
                        funde.append((ort, f"{k}_kein_bool:{p}"))
                elif k in PLANWERTE_FORECAST and planwerte_ort is not None and planwerte_ort.search(pfad):
                    pass
                elif k in PLANWERTE_PROJEKT and ist_projekt:
                    pass
                elif k.startswith("co2_faktor_g_kwh"):
                    pass
                elif VERBOTEN_ANKER.search(k) or VERBOTEN_TEIL.search(k):
                    funde.append((ort, f"schluessel:{k}"))
                if k == "lieferant" and isinstance(v, dict) and not set(v) <= LIEFERANT_SCHLUESSEL:
                    funde.append((ort, f"lieferant_schluessel:{sorted(set(v) - LIEFERANT_SCHLUESSEL)}"))
                if isinstance(v, str):
                    text_pruefen(v, p, k, x, schluessel)
                else:
                    gehe(v, p, k)
        elif isinstance(x, list):
            for i, v in enumerate(x):
                if isinstance(v, str):
                    text_pruefen(v, f"{pfad}[{i}]", schluessel or "", None, None)
                else:
                    gehe(v, f"{pfad}[{i}]", schluessel)
        elif isinstance(x, str):
            text_pruefen(x, pfad, "", None, None)

    gehe(daten, "", None)
    return funde


def _funde_antwort(r, ort: str) -> list[tuple[str, str]]:
    if r.status_code >= 500:
        return [(ort, f"status_{r.status_code}")]
    roh = r.content
    if r.status_code in (403, 404, 405, 409, 422, 503):
        return [(ort, f"merkmal_in_{r.status_code}")] if FREMD.encode() in roh or LIEF.encode() in roh else []
    if r.status_code not in (200, 201):
        return [(ort, f"status_{r.status_code}")]
    text_ = roh.decode("utf-8", errors="replace")
    funde = [(ort, f"ek_wert:{w}") for w in EK_WERTE if _wert_in(w, text_)]
    funde += [(ort, f"fremd_wert:{w}") for w in FREMD_WERTE if _wert_in(w, text_)]
    if ort.startswith("/auswertungen/") and "json" not in r.headers.get("content-type", ""):
        return funde + _funde_auswertung_datei(r, ort)
    if "json" in r.headers.get("content-type", ""):
        funde += _funde_json(r.json(), ort, lieferanten_liste=ort.split("?")[0] == "/lieferanten")
    else:
        if FREMD.encode() in roh or LIEF.encode() in roh:
            funde.append((ort, "merkmal_in_datei"))
        if roh[:2] == b"PK":   # xlsx: Zellen lesen
            from openpyxl import load_workbook

            wb = load_workbook(io.BytesIO(roh))
            zellen = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
            if FREMD in zellen or LIEF in zellen:
                funde.append((ort, "merkmal_in_xlsx"))
            for w in EK_WERTE:
                if _wert_in(w, zellen):
                    funde.append((ort, f"ek_wert_xlsx:{w}"))
    return funde


def _tabellen(r) -> list[list[list[str]]]:
    """Datei (csv oder xlsx) als Tabellen aus Textzellen; erste Zeile je Tabelle = Überschriften."""
    if r.content[:2] == b"PK":
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(r.content))
        return [[["" if c is None else str(c) for c in z] for z in ws.iter_rows(values_only=True)] for ws in wb]
    return [list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))]


def _funde_auswertung_datei(r, ort: str) -> list[tuple[str, str]]:
    """Export einer Auswertung: Zellen und Überschriften. Planmarge nur im Forecast, Name von L nur in der Lieferantenspalte
    von umsatz-marge?gruppe=lieferant (§15.2)."""
    funde = []
    forecast = ort.startswith("/auswertungen/forecast")
    for tabelle in _tabellen(r):
        if not tabelle:
            funde.append((ort, "datei_ohne_ueberschrift"))
            continue
        kopf = tabelle[0]
        for h in kopf:
            h_klein = h.lower()
            if re.search(r"\bek\b|^ek_|_ek\b|einkauf|faktor|gruende|mindestmarge", h_klein) or (
                    "marge" in h_klein and not (forecast and re.search(r"erwartet", h_klein))):
                funde.append((ort, f"ek_ueberschrift:{h}"))
        for zeile in tabelle:
            for h, zelle in zip(kopf, zeile, strict=False):
                if FREMD in zelle:
                    funde.append((ort, f"merkmal_in_datei:{h}"))
                if LIEF in zelle and not (ort.startswith("/auswertungen/umsatz-marge?") and "gruppe=lieferant" in ort
                                          and h.lower().startswith("lieferant")):
                    funde.append((ort, f"lieferant_merkmal_in_datei:{h}"))
                funde += [(ort, f"ek_wert_datei:{w}") for w in EK_WERTE if _wert_in(w, zelle)]
                funde += [(ort, f"fremd_wert_datei:{w}") for w in FREMD_WERTE if _wert_in(w, zelle)]
    return funde


def _werte_je_parameter(d: dict) -> dict[str, list]:
    """Pfad- und Pflicht-Query-Parameter -> zu prüfende Werte (Fremddatensatz und eigener Datensatz, der auf Fremdes zeigt)."""
    return {
        "benutzer_id": [benutzer("TGF"), benutzer("TVK")],
        "person_id": [d["personen"]["f"]["id"], d["personen"]["l"]["id"], d["personen"]["e"]["id"]],
        "uid": ["ATU99998888", "ATU11112222"],
        "firma_id": [d["f"]["id"], d["l"]["id"], d["e"]["id"], d["g"]["id"]],
        "freigabe_id": [d["fr_marge"], d["fr_person"]],
        "konzern_id": [d["konzern"]],
        "verlauf_id": [d["verlauf"]["f"], d["verlauf"]["l"], d["verlauf"]["e"]],
        "dokument_id": [d["dokumente"]["f"], d["dokumente"]["l"], d["dokumente"]["e"]],
        "entwurf_id": [d["entwurf"]],
        "lead_id": [d["lead"]],
        "anruf_id": [d["anruf"]],
        "mailing_id": [d["mailing"]],
        "email_id": [d["email"]],
        "tour_id": [d["tour"]["id"]],
        "projekt_id": [d["pf"]["id"], d["pe"]["id"]],
        "liste": ["kundenstatus", "lead_quelle"],
        "rechnung_id": [d["rechnungen"]["f_aus"], d["rechnungen"]["f_ein"], d["rechnungen"]["e_aus"], d["rechnungen"]["e_ein"]],
        "ausschreibung_id": [d["ausschreibung"]],
        "aufgabe_id": [d["aufgabe_f"], d["aufgabe_eigen"]],
        "schluessel": ["mindestmarge_pct", "garantie_monate_standard"],
        "foerderung_id": [d["foerderung"]],
        "reklamation_id": [d["rf"]["id"], d["re"]["id"]],
        "angebot_id": [d["af"]["id"], d["ae"]["id"]],
        "bestellung_id": [d["bf"]["id"], d["be"]["id"]],
        "lieferung_id": [d["lf"]["id"], d["le"]["id"]],
        "bericht_id": [d["bericht"]],
        # Filter der Auswertungen (Block W)
        "team_id": [d["team"]],
        "kunde_id": [d["f"]["id"], d["e"]["id"]],
        "lieferant_id": [d["l"]["id"]],
        "benutzer": [benutzer("TEA"), benutzer("TVK")],
        # Pflicht-Query-Parameter
        "recht": ["felder.verwalten"],
        "name": [f"{FREMD} Fremdbau F", "Eigenwerk"],
        "nummer": ["+43199988877", "+43732111222"],
        "text": [FREMD, "Messe"],
    }


# Aufrufe, die 200 liefern müssen (sonst bestünde der Test leer); Pfade relativ zu /api/v1
def _pflicht_200(d: dict) -> list[str]:
    return [f"/firmen/{d['e']['id']}", f"/bestellungen/{d['be']['id']}", f"/lieferungen/{d['le']['id']}",
            f"/reklamationen/{d['re']['id']}", f"/angebote/{d['ae']['id']}", f"/angebote/{d['ae']['id']}/bestellvorschlag",
            f"/touren/{d['tour']['id']}", "/touren", f"/aufgaben/{d['aufgabe_eigen']}", "/aufgaben", "/benachrichtigungen",
            "/benachrichtigungen/anzahl", "/lieferanten", "/firmen/aehnliche?name=R02FREMD Fremdbau F", "/telefon/erkennen?nummer=+43199988877",
            f"/konzerne/{d['konzern']}", f"/konzerne/{d['konzern']}/firmen", "/heute-anrufen", "/anrufe", "/emails", "/dokumente",
            "/karte/firmen", "/referenzliste", f"/projekte/{d['pe']['id']}/nachkalkulation", f"/projekte/{d['pe']['id']}",
            "/bestellungen", "/lieferungen", "/reklamationen", "/angebote", "/firmen", "/personen", "/projekte", "/rechnungen",
            "/teams", "/auswertungen/ist-soll", "/auswertungen/umsatz-marge", "/auswertungen/forecast", "/auswertungen/pipeline",
            "/auswertungen/pipeline-ampel", "/auswertungen/umsatz-marge?gruppe=lieferant&format=csv",
            "/auswertungen/umsatz-marge?gruppe=lieferant&format=xlsx",
            "/freigaben", f"/freigaben/{d['fr_marge']}", "/entwuerfe", "/wiedervorlagen", "/bestellungen/vergleich", "/leads"]


def _auswertung_varianten(rel: str, params: list[dict], werte: dict) -> tuple[list[str], list[str]]:
    """Alle Parameter der Auswertungen sind optional. Deshalb hier: jede Kombination der Auswahl-Parameter (gruppe, ebene,
    umfang, vergleich, format – Werte aus dem Schema) mal je ein Id-Filter bzw. eine EK-Sortierung. Unbekannter Name = Fund."""
    from urllib.parse import urlencode

    zeit = {"gj", "von", "bis", "stichtag", "seite", "pro_seite"}   # Standard (laufend) deckt die Testdaten ab
    auswahl, filter_, unbekannt = {}, [{}], []
    for p in params:
        name, sch = p["name"], p["schema"]
        enum = sch.get("enum") or next((x["enum"] for x in sch.get("anyOf", []) if "enum" in x), None)
        if enum:
            auswahl[name] = enum
        elif name == "sortierung":
            filter_ += [{name: x} for x in ("-marge_bestellung_eur", "marge_rechnung_eur", "name", "-umsatz_rechnung")]
        elif name in werte:
            filter_ += [{name: w} for w in werte[name]]
        elif name not in zeit:
            unbekannt.append(f"{rel}: {name}")
    aufrufe = [rel]
    for komb in itertools.product(*auswahl.values()):
        q = dict(zip(auswahl, komb, strict=True))
        for f in filter_:
            # Ebene und Id-Filter müssen zusammenpassen (sonst 422, fachlich richtig)
            if "ebene" in q and (("benutzer_id" in f and q["ebene"] != "verkaeufer") or ("team_id" in f and q["ebene"] != "team")):
                continue
            if q or f:
                aufrufe.append(rel + "?" + urlencode({**q, **f}))
    return aufrufe, unbekannt


def _alle_get_aufrufe(client, d: dict) -> tuple[list[str], list[str]]:
    """Alle GET-Aufrufe aus app.openapi(); liefert (Aufrufe, ungeprüfte Parameter)."""
    from urllib.parse import urlencode

    schema = client.app.openapi()
    werte = _werte_je_parameter(d)
    aufrufe, ungeprueft = [], []
    for pfad, methoden in schema["paths"].items():
        op = methoden.get("get")
        if not op:
            continue
        rel = pfad.removeprefix(API)
        if rel in OEFFENTLICH:
            continue
        params = op.get("parameters", [])
        if rel.startswith("/auswertungen/"):
            a, u = _auswertung_varianten(rel, params, werte)
            aufrufe += a
            ungeprueft += u
            continue
        pfad_p = [p["name"] for p in params if p["in"] == "path"]
        pflicht_q = [p["name"] for p in params if p["in"] == "query" and p.get("required")]
        alle_q = {p["name"] for p in params if p["in"] == "query"}
        max_seite = next((min(200, p["schema"].get("maximum", 200)) for p in params if p["name"] == "pro_seite"), None)
        fehlend = [n for n in pfad_p + pflicht_q if n not in werte]
        if fehlend:
            ungeprueft.append(f"{rel}: {fehlend}")
            continue
        # Kombinationen: je Parameter alle Werte (Pfad), Pflicht-Query je Wert
        varianten = [{}]
        for n in pfad_p:
            varianten = [{**v, n: w} for v in varianten for w in werte[n]]
        for v in varianten:
            url = rel
            for n in pfad_p:
                url = url.replace("{" + n + "}", str(v[n]))
            querys = [{}]
            for n in pflicht_q:
                querys = [{**q, n: w} for q in querys for w in werte[n]]
            for q in querys:
                if max_seite:
                    q = {**q, "pro_seite": max_seite}
                if rel == "/referenzliste":
                    aufrufe.append(url + "?" + urlencode({**q, "format": "xlsx"}))
                aufrufe.append(url + ("?" + urlencode(q) if q else ""))
                for filt, wert in (("firma_id", d["f"]["id"]), ("projekt_id", d["pf"]["id"]), ("suche", FREMD), ("text", FREMD),
                                   ("suche", "R02"), ("text", "R02")):
                    if filt in alle_q and filt not in pfad_p and filt not in pflicht_q:
                        aufrufe.append(url + "?" + urlencode({**q, filt: wert}))
    return aufrufe, ungeprueft


def ERWARTET_422(d: dict) -> list[str]:  # noqa: N802 – Liste regulärer Ausdrücke
    """422 ist hier fachlich richtig (kein Leseweg): Versandvorschau eines schon angenommenen Angebots."""
    return [rf"/angebote/{d['ae']['id']}/versand-vorschau",
            r"/angebotspositionen/aehnliche"]   # ohne text/artikel_id (Varianten mit text werden geprüft)


def _get_durchlauf(client, d: dict) -> tuple[list, dict[str, int]]:
    aufrufe, ungeprueft = _alle_get_aufrufe(client, d)
    funde = [(u, "parameter_ohne_testwert") for u in ungeprueft]
    status = {}
    for url in aufrufe:
        r = client.get(API + url)
        status[url] = r.status_code
        if r.status_code == 422 and not any(re.fullmatch(m, url) for m in ERWARTET_422(d)):
            funde.append((url, "422_ungeprueft"))   # Aufruf hat nichts geprüft: Testwerte ergänzen
        ort = re.sub(r"/\d+", "/{id}", url.split("?")[0]) + ("?" + url.split("?")[1] if "?" in url else "")
        funde += [(re.sub(r"(_id=)\d+", r"\1{id}", o), a) for o, a in _funde_antwort(r, ort)]
    return funde, status


def _auswertungen_positiv(client, d: dict, alle: bool) -> None:
    """Gegenprobe mit Zahlen: Die Auswertungen enthalten genau die eigenen Datensätze (E), nichts von F [W-01..W-04] [K-06]."""
    def hole(pfad, **p):
        r = client.get(f"{API}/auswertungen/{pfad}", params=p)
        assert r.status_code == 200, (pfad, p, r.text)
        a = r.json()
        if pfad != "pipeline-ampel":
            assert (a["nur_sichtbare_firmen"], a["ek_sichtbar"], a["nur_eigene"]) == (True, False, not alle), a
        return a

    s = hole("ist-soll")["summe"]
    assert (s["auftragseingang"], s["umsatz_rechnung"]) == (8888.0, 10000.0)
    for g in ("verkaeufer", "kunde", "konzern", "lieferant", "monat") + (("team",) if alle else ()):
        a = hole("umsatz-marge", gruppe=g)
        assert (a["summe"]["auftragseingang"], a["summe"]["umsatz_rechnung"]) == (8888.0, 10000.0), (g, a["summe"])
        assert a["summe"]["anzahl_bestellungen"] == 1 and a["summe"]["anzahl_rechnungen"] == 1, (g, a["summe"])
        namen = [z[g]["name"] for z in a["eintraege"] if z["art"] == "eintrag" and g in ("kunde", "konzern", "lieferant")]
        assert namen == {"kunde": [d["e"]["name"]], "konzern": ["Querschnitt Holding"], "lieferant": [d["l"]["name"]]}.get(g, []), (g, namen)
    for datei in ("csv", "xlsx"):
        r = client.get(f"{API}/auswertungen/umsatz-marge", params={"gruppe": "lieferant", "format": datei})
        assert r.status_code == 200 and any(LIEF in z for zeile in _tabellen(r)[0] for z in zeile)   # Datei ist nicht leer
    for g in ("monat", "verkaeufer", "gesamt") + (("team",) if alle else ()):
        f = hole("forecast", gruppe=g)["summe"]
        assert (f["anzahl"], f["budget"], f["gewichteter_umsatz"], f["erwartete_marge"], f["erwartete_marge_gewichtet"]) == (
            1, 52222.0, 26111.0, 5222.2, 2611.1), (g, f)
    p = hole("pipeline")
    assert p["summe_offen"]["anzahl"] == p["summe_pipeline"]["anzahl"] == 1 and p["summe_offen"]["budget"] == 52222.0
    ampel = {z["benutzer"]["kuerzel"]: z for z in hole("pipeline-ampel")["verkaeufer"]}
    assert (ampel["TVK"]["anzahl_offen"], ampel["TVK"]["volumen"]) == (1, 52222.0)
    assert set(ampel) == ({"TVK", "TEA"} if alle else {"TVK"})
    if alle:
        # TEA hat nur ein überfälliges Projekt bei F: Zeile bleibt, aber mit 0
        assert (ampel["TEA"]["anzahl_offen"], ampel["TEA"]["volumen"], ampel["TEA"]["anzahl_ueberfaellig"]) == (0, 0.0, 0)
        q = hole("lead-quellen")["summe"]   # sichtbar: Firmen E und G, Projekte „Eigenhalle E“ und „Eigen verloren“, kein Lead
        assert (q["leads"], q["firmen_neu"], q["projekte_neu"], q["projekte_verloren"]) == (0, 2, 2, 1), q
        v = hole("verlustgruende")["summe"]
        assert (v["anzahl"], v["budget"]) == (1, 41111.0), v
    else:
        for pfad, p in (("lead-quellen", {}), ("verlustgruende", {}), ("umsatz-marge", {"gruppe": "team"}),
                        ("forecast", {"gruppe": "team"}), ("ist-soll", {"ebene": "gesamt"})):
            r = client.get(f"{API}/auswertungen/{pfad}", params=p)
            assert r.status_code == 403 and r.json()["details"]["recht"] == "auswertung.alle", (pfad, r.text)


def _bewerten(funde: list[tuple[str, str]], bekannt: dict | None = None) -> None:
    """Alle Funde müssen bekannte Befunde sein; ein bekannter Fund, der nicht mehr auftritt, ist ebenfalls zu melden."""
    bekannt = {} if bekannt is None else bekannt
    eindeutig = sorted(set(funde))
    neu = [f for f in eindeutig if f not in bekannt]
    verschwunden = [k for k in bekannt if k not in set(eindeutig)]
    assert not neu and not verschwunden, "\n".join(["neue Funde:"] + [f"  {o} -> {a}" for o, a in neu]
                                                     + ["bekannte, nicht mehr aufgetreten:"] + [f"  {k}" for k in verschwunden])


# ---------------------------------------------------------------- Tests


def test_abnahme_r02_querschnitt_testdaten_an_jedem_tag_im_laufenden_geschaeftsjahr():
    """H-W5: 1. bis 3. Juli und Jahresende; die Lieferung liegt nie vor der Bestellung, nichts in der Zukunft."""
    for h, erwartet in ((date(2027, 7, 1), ("2027-07-01", "2027-07-01")), (date(2027, 7, 3), ("2027-07-01", "2027-07-01")),
                        (date(2027, 7, 4), ("2027-07-01", "2027-07-02")), (date(2027, 6, 30), ("2027-06-27", "2027-06-28")),
                        (date(2027, 1, 2), ("2026-12-30", "2026-12-31"))):
        assert (_im_gj(-3, h), _im_gj(-2, h)) == erwartet, h


def test_abnahme_r02_querschnitt_alle_get_pfade_aus_openapi(client, testnutzer, umgebung, tmp_path):
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    d = _aufbau(client)
    # Gegenprobe: Mit vollen Rechten schlägt die Regel in jeder Auswertung an, auch in der Ampel (sonst prüfte sie nichts)
    als(client, "TGF")
    for a in ("ist-soll", "umsatz-marge", "forecast", "pipeline", "pipeline-ampel", "lead-quellen", "verlustgruende"):
        assert any(x.startswith("fremd_wert") for _, x in _funde_antwort(client.get(f"{API}/auswertungen/{a}"), f"/auswertungen/{a}")), a
    _pruefer(client)
    funde, status = _get_durchlauf(client, d)
    # Der Test darf nicht leer bestehen: diese Aufrufe müssen 200 liefern
    nicht_200 = []
    for url in _pflicht_200(d):
        r = client.get(API + url)
        if r.status_code != 200:
            nicht_200.append((url, r.status_code))
    assert not nicht_200, nicht_200
    assert sum(1 for s in status.values() if s == 200) >= 60, status
    # Gezielte Prüfpunkte (§14.7 Liste, §14.13 E4–E6)
    route = client.get(f"{API}/touren/{d['tour']['id']}").json()["route"]
    vorher = d["tour"]["route"]
    assert [s["firma"]["id"] for s in route["stopps"]] == [d["e"]["id"], d["g"]["id"]]
    assert route["gesamt_km"] is None and route["dauer_minuten"] is None and route["stopps_ausgeblendet"] is True
    assert route["stopps"][0]["km_vom_vorherigen"] == vorher["stopps"][0]["km_vom_vorherigen"] is not None
    assert route["stopps"][1]["km_vom_vorherigen"] is None and route["stopps"][1]["minuten_vom_vorherigen"] is None
    assert client.get(f"{API}/aufgaben/{d['aufgabe_f']}").status_code == 404
    liste = client.get(f"{API}/aufgaben").json()
    assert d["aufgabe_f"] not in {a["id"] for a in liste["eintraege"]}
    eigen = client.get(f"{API}/aufgaben/{d['aufgabe_eigen']}").json()
    assert eigen["firma"] is None and eigen["person"] is None and eigen["projekt"]["id"] == d["pe"]["id"]
    assert client.get(f"{API}/aufgaben", params={"firma_id": d["f"]["id"]}).json()["eintraege"] == []
    glocke = client.get(f"{API}/benachrichtigungen", params={"filter": "alle", "pro_seite": 200}).json()
    assert [b["id"] for b in glocke["eintraege"]] == [d["glocke_eigen"]] and glocke["gesamt"] == 1
    assert client.get(f"{API}/benachrichtigungen/anzahl").json()["ungelesen"] == 1
    for bid in d["glocke"].values():
        r = client.post(f"{API}/benachrichtigungen/{bid}/gelesen")
        assert r.status_code == 404 and FREMD not in r.text
    n = client.get(f"{API}/projekte/{d['pe']['id']}/nachkalkulation").json()
    assert n["ek_sichtbar"] is False and "lieferantenrechnungen" not in n and "materialmarge" not in n
    assert all("materialmarge_anteil" not in a for a in n["aufteilung"])
    assert client.get(f"{API}/firmen/{d['f']['id']}").status_code == 404
    _auswertungen_positiv(client, d, alle=False)
    assert client.get(f"{API}/berichte").status_code == 403
    _bewerten(funde, BEKANNT)


def test_abnahme_r02_querschnitt_erweiterte_rechte_protokoll_auskunft_mailing(client, testnutzer, umgebung, tmp_path):
    """Zweiter Durchlauf: dieselbe Prüferin mit zusätzlich protokoll.lesen, dsgvo.ausfuehren, mailing.versenden,
    auswertung.alle und bericht.empfangen (§15.2, §15.8)."""
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    d = _aufbau(client)
    _pruefer(client, "protokoll.lesen", "dsgvo.ausfuehren", "mailing.versenden", "auswertung.alle", "bericht.empfangen")
    funde, status = _get_durchlauf(client, d)
    for url in (f"/protokoll?objekt=firma&objekt_id={d['e']['id']}", f"/protokoll?objekt=bestellung&objekt_id={d['be']['id']}",
                f"/protokoll?objekt=angebot&objekt_id={d['ae']['id']}", f"/personen/{d['personen']['e']['id']}/auskunft",
                f"/mailings/{d['mailing']}/empfaenger-vorschau", f"/mailings/{d['mailing']}", "/dsgvo-vorgaenge"):
        r = client.get(API + url)
        assert r.status_code == 200, (url, r.text)
        funde += _funde_antwort(r, url)
        if url.startswith("/protokoll"):
            assert r.json()["gesamt"] >= 1, url   # Positivkontrolle: nicht leer
    vorschau = client.get(f"{API}/mailings/{d['mailing']}/empfaenger-vorschau").json()
    assert d["personen"]["e"]["id"] in {e["person"]["id"] for e in vorschau["empfaenger"]}, vorschau
    _auswertungen_positiv(client, d, alle=True)
    # Monatsbericht: volle Sicht ist Voraussetzung; ohne firma.lesen_alle 403 mit dem fehlenden Recht (§15.8) [W-05]
    for methode, url in (("GET", "/berichte"), ("GET", f"/berichte/{d['bericht']}"), ("POST", "/berichte/monatsbericht"),
                         ("POST", f"/berichte/{d['bericht']}/versenden")):
        r = client.request(methode, API + url)
        assert r.status_code == 403 and r.json()["details"]["recht"] == "firma.lesen_alle", (url, r.text)
        funde += _funde_antwort(r, url)
    # Reiter und Auskunft fremder Datensätze: 404
    for url in (f"/protokoll?objekt=firma&objekt_id={d['f']['id']}", f"/personen/{d['personen']['f']['id']}/auskunft"):
        r = client.get(API + url)
        assert r.status_code == 404 and FREMD not in r.text, (url, r.text)
    _bewerten(funde, BEKANNT)


def test_abnahme_r02_querschnitt_lesende_post_und_downloads(client, testnutzer, umgebung, tmp_path):
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    d = _aufbau(client)
    _pruefer(client)
    funde = []
    r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [d["e"]["id"], d["f"]["id"]]})
    assert r.status_code == 404
    funde += _funde_antwort(r, "POST /touren/vorschlag (F)")
    r = client.post(f"{API}/touren/vorschlag", json={"firma_ids": [d["e"]["id"], d["g"]["id"]]})
    assert r.status_code == 200, r.text
    funde += _funde_antwort(r, "POST /touren/vorschlag")
    r = client.post(f"{API}/angebote/{d['ae']['id']}/export", json={})
    assert r.status_code == 200, r.text
    funde += _funde_antwort(r, "POST /angebote/{id}/export")
    kopf = r.content.decode("utf-8", errors="replace").splitlines()[0].lower() if r.content else ""
    assert "ek" not in re.split(r"[;,\t]", kopf) and "einkauf" not in kopf and "marge" not in kopf and "faktor" not in kopf, kopf
    r = client.post(f"{API}/angebote/{d['af']['id']}/export", json={})
    assert r.status_code == 404
    funde += _funde_antwort(r, "POST /angebote/{id}/export (F)")
    r = client.get(f"{API}/referenzliste", params={"format": "xlsx"})
    assert r.status_code == 200 and r.content[:2] == b"PK"
    funde += _funde_antwort(r, "GET /referenzliste?format=xlsx")
    for schl in ("f", "l"):
        r = client.get(f"{API}/dokumente/{d['dokumente'][schl]}/datei")
        assert r.status_code == 404, (schl, r.status_code)
    r = client.get(f"{API}/dokumente/{d['dokumente']['e']}/datei")
    assert r.status_code == 200 and b"Eigen Inhalt" in r.content
    _bewerten(funde)


EK_SPALTEN_UMSATZ = {"ek_bestellung", "marge_bestellung_eur", "marge_bestellung_pct", "anzahl_ohne_ek",
                     "ek_rechnung", "marge_rechnung_eur", "marge_rechnung_pct",
                     "marge_rechnung_anzahl_ohne_ek", "marge_rechnung_anzahl_ohne_umsatz"}   # §15.2, neun seit §15.14


def test_abnahme_r02_w02_exporte_ohne_ek_recht_verlieren_genau_die_ek_spalten(client, testnutzer, umgebung, tmp_path):
    """Dieselbe Person mit und ohne preise.ek_sehen: Der Export verliert genau die neun EK-Spalten (csv und xlsx), sonst nichts.
    Der Vergleich findet auch deutsche Überschriften, die kein Muster trifft [R-02] [W-01] bis [W-04]."""
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    _aufbau(client)
    aufrufe = [("ist-soll", {}), ("ist-soll", {"ebene": "verkaeufer"}), ("lead-quellen", {}), ("verlustgruende", {})]
    aufrufe += [("umsatz-marge", {"gruppe": g}) for g in ("verkaeufer", "team", "kunde", "konzern", "lieferant", "monat")]
    aufrufe += [("forecast", {"gruppe": g}) for g in ("monat", "verkaeufer", "team", "gesamt")]

    def laden() -> dict:
        als(client, "TGF")
        aus = {}
        for pfad, p in aufrufe:
            for f in ("csv", "xlsx"):
                r = client.get(f"{API}/auswertungen/{pfad}", params={**p, "format": f})
                assert r.status_code == 200, (pfad, p, f, r.text)
                aus[(pfad, *p.values(), f)] = (_tabellen(r), _funde_antwort(r, f"/auswertungen/{pfad}?gruppe={p.get('gruppe', '')}"))
        return aus

    mit = laden()
    als_admin(client)
    r = client.put(f"{API}/benutzer/{benutzer('TGF')}/rechte", json={"abweichungen": [{"recht_code": "preise.ek_sehen", "erlaubt": False}]})
    assert r.status_code == 200, r.text
    ohne = laden()
    for schl, (tab_mit, _) in mit.items():
        tab_ohne, funde = ohne[schl]
        weg = [set(a[0]) - set(b[0]) for a, b in zip(tab_mit, tab_ohne, strict=True)]
        neu = [set(b[0]) - set(a[0]) for a, b in zip(tab_mit, tab_ohne, strict=True)]
        assert neu == [set()] * len(neu), (schl, neu)
        if schl[0] != "umsatz-marge":
            assert weg == [set()] * len(weg), (schl, weg)
        elif schl[-1] == "csv":
            assert weg == [EK_SPALTEN_UMSATZ], (schl, weg)
        else:
            assert len(weg) == 1 and len(weg[0]) == 9, (schl, weg)
        if schl[0] == "umsatz-marge":   # Gegenprobe: mit dem Recht schlägt die Prüfregel an
            assert any(a.startswith("ek_ueberschrift") for _, a in mit[schl][1]), schl
        assert [x for x in funde if "ek_" in x[1]] == [], (schl, funde)
    assert any("6543,21" in zeile for zeile in mit[("umsatz-marge", "kunde", "csv")][0][0])   # EK von E steht mit Recht in der Datei


MCP_AUFRUFE = {
    "firma_suchen": lambda d: [{"text": FREMD}, {"text": "R02"}, {"text": "Eigenwerk"}],
    "verlauf_lesen": lambda d: [{"firma_id": d["f"]["id"]}, {"firma_id": d["l"]["id"]}, {"firma_id": d["e"]["id"]}],
    "faellige_kunden": lambda d: [{}],
    "projekt_suchen": lambda d: [{"text": FREMD}, {"text": "Halle"}],
    "projekt_details": lambda d: [{"projekt_id": d["pf"]["id"]}, {"projekt_id": d["pe"]["id"]}],
    "angebote_suchen": lambda d: [{}, {"firma": FREMD}, {"firma": "Eigenwerk"}],
    "angebot_lesen": lambda d: [{"angebot_id": d["af"]["id"]}, {"angebot_id": d["ae"]["id"]}],
    "meine_wiedervorlagen": lambda d: [{}],
    "bestellungen_suchen": lambda d: [{}],
    "bestellung_lesen": lambda d: [{"bestellung_id": d["bf"]["id"]}, {"bestellung_id": d["be"]["id"]}],
    "bestellungen_vergleich": lambda d: [{}, {"firma_id": d["f"]["id"]}],
    "ist_soll_lesen": lambda d: [{}, {"benutzer_id": benutzer("TVK")}, {"benutzer_id": benutzer("TGF")}],
    "forecast_lesen": lambda d: [{}, {"gruppe": "monat"}, {"gruppe": "verkaeufer"}, {"gruppe": "gesamt"}, {"gruppe": "team"}],
}


def test_abnahme_r02_t08_querschnitt_alle_lesenden_mcp_werkzeuge(client, testnutzer, umgebung, tmp_path, mcp_url):
    umgebung(DATEIEN_VERZEICHNIS=str(tmp_path))
    d = _aufbau(client)
    _pruefer(client)
    token = _mcp_token(client, "TVK")

    async def ablauf(c):
        tools = (await c.list_tools()).tools
        lesend = sorted(t.name for t in tools if t.annotations and t.annotations.read_only_hint)
        ergebnisse = []
        for name in lesend:
            if name not in MCP_AUFRUFE:
                continue
            for args in MCP_AUFRUFE[name](d):
                res = await c.call_tool(name, args)
                ergebnisse.append((name, args, res.is_error, res.content[0].text if res.content else "",
                                   None if res.is_error else _ergebnis(res)))
        return lesend, ergebnisse

    lesend, ergebnisse = _lauf(mcp_url, token, ablauf)
    assert set(lesend) == set(MCP_AUFRUFE), {"ohne_testaufruf": sorted(set(lesend) - set(MCP_AUFRUFE)),
                                            "nicht_mehr_vorhanden": sorted(set(MCP_AUFRUFE) - set(lesend))}
    funde = []
    erfolgreich = set()
    for name, args, fehler, roh, daten in ergebnisse:
        ort = f"mcp:{name}"
        if FREMD in roh or (LIEF in roh and fehler):
            if fehler:
                funde.append((ort, "merkmal_in_fehler"))
        for w in EK_WERTE:
            if _wert_in(w, roh):
                funde.append((ort, f"ek_wert:{w}"))
        funde += [(ort, f"fremd_wert:{w}") for w in FREMD_WERTE if _wert_in(w, roh)]
        if not fehler:
            erfolgreich.add(name)
            funde += _funde_json(daten, ort)
    # Die eigenen Datensätze müssen lesbar sein (sonst prüft der Test nichts)
    assert {"angebot_lesen", "bestellung_lesen", "projekt_details", "verlauf_lesen", "firma_suchen",
            "ist_soll_lesen", "forecast_lesen"} <= erfolgreich, erfolgreich
    _bewerten(funde)


def test_abnahme_r02_befund_br1_eigener_entwurf_ohne_nicht_sichtbare_firma(client, testnutzer):
    """Wie E6 (Aufgaben): Die Verknüpfung auf eine nicht (mehr) sichtbare Firma wird null, ihr Name erscheint nicht."""
    f = neue_firma(client, f"{FREMD} Entwurf GmbH")
    als(client, "TVK")
    r = client.post(f"{API}/entwuerfe", json={"aktionen": [{"typ": "notiz", "firma_id": f["id"], "text": "Rückruf"}]})
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    _pruefer(client)
    r = client.post(f"{API}/entwuerfe/{eid}/bestaetigen")
    assert r.status_code == 404 and FREMD not in r.text   # Schreiben ist schon gesperrt (grün)
    r = client.get(f"{API}/entwuerfe/{eid}")
    assert r.status_code in (200, 404), r.text
    assert FREMD not in r.text, r.text
    assert FREMD not in client.get(f"{API}/entwuerfe").text
