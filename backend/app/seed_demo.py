"""Vorführdaten für die Präsentation (Gesellschafter-Demo).

Aufruf (nach `alembic upgrade head` und `python -m app.seed_test`):
    python -m app.seed_demo

* Alle Firmen, Personen, Projekte und Beträge sind **frei erfunden**. Keine Daten aus `daten/`
  oder `ergebnis_*.jsonl`.
* Läuft über die echte REST-API (in-process), damit jede Geschäftsregel greift: Dublettenprüfung,
  Mindestmarge, Freigaben, Garantie, Änderungsprotokoll.
* Idempotent: Ist die Firma „Alpenhof Logistik GmbH“ schon da, passiert nichts.
* Gedacht für eine eigene Datenbank (z. B. `ecocan_demo`), nicht für den Echtbetrieb.
* Das Datum der Vorführung ist egal: Alle Termine werden relativ zu heute gesetzt.
"""

import os
import sys
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app

API = "/api/v1"
HEUTE = date.today()


def tag(tage: int) -> str:
    return (HEUTE + timedelta(days=tage)).isoformat()


def gj_start(d: date) -> date:
    return date(d.year if d.month >= 7 else d.year - 1, 7, 1)


class Sitzung:
    def __init__(self, login: str, passwort: str):
        self.c = TestClient(app, base_url="https://testserver")  # https: sonst kein Secure-Cookie
        self.req("POST", "/auth/anmelden", {"login": login, "passwort": passwort})

    def req(self, methode: str, pfad: str, body=None, ok=(200, 201)):
        r = self.c.request(methode, API + pfad, json=body)
        if r.status_code not in ok:
            raise SystemExit(f"{methode} {pfad} -> {r.status_code}: {r.text[:600]}")
        return r.json() if r.content else None


def main() -> None:
    pw = os.environ.get("TEST_PASSWORT")
    if not pw:
        raise SystemExit("TEST_PASSWORT fehlt (Testwert aus .env.example).")
    gf = Sitzung("gf.test@ecocan.example", pw)          # TGF Geschäftsführung
    vk = Sitzung("verkauf.test@ecocan.example", pw)     # TVK Verkauf
    idn = Sitzung("innendienst.test@ecocan.example", pw)  # TID Innendienst

    vorhanden = idn.req("GET", "/firmen?suche=Alpenhof%20Logistik")
    if (vorhanden.get("gesamt") if isinstance(vorhanden, dict) else len(vorhanden)):
        print("Vorführdaten sind bereits eingespielt – nichts zu tun.")
        return

    ich = {b["kuerzel"]: b["id"] for b in gf.req("GET", "/benutzer")}
    tvk, tea = ich["TVK"], ich["TEA"]

    # Produktgruppen (Beispielwerte, A-02)
    for code, name in [("hallenstrahler", "Hallenstrahler"), ("lichtband", "Lichtbandsysteme"),
                       ("aussen", "Außen- und Straßenleuchten"), ("steuerung", "Lichtsteuerung"),
                       ("montage", "Montage und Dienstleistung")]:
        gf.req("POST", "/produktgruppen", {"code": code, "name": name}, ok=(200, 201, 409))

    # Konzern (K-06)
    konzern = idn.req("POST", "/konzerne", {"name": "Alpenhof Gruppe", "notiz": "Logistik und Kühllager, Entscheidungen in Linz"})

    def firma(name, status, typen, ort, plz, kontakt_tage, **x):
        f = {"name": name, "status": status, "typen": typen, "ort": ort, "plz": plz, "land": "AT",
             "naechster_kontakt": tag(kontakt_tage), "aehnliche_bestaetigt": True, **x}
        return idn.req("POST", "/firmen", f)["id"]

    alpen = firma("Alpenhof Logistik GmbH", "angebot", ["kunde"], "Linz", "4020", 5, strasse="Hafenstraße 12",
                  klassifizierung="a", konzern_id=konzern["id"], betreuer_id=tvk, telefon="+43732123450",
                  lead_quelle="messe")
    kuehl = firma("Alpenhof Kühllager GmbH", "chance", ["kunde"], "Wels", "4600", 12, strasse="Kühlweg 3",
                  klassifizierung="a", konzern_id=konzern["id"], betreuer_id=tvk, lead_quelle="kundentipp")
    gemeinde = firma("Marktgemeinde Probenau", "interesse", ["interessent"], "Probenau", "4870", -4,
                     ist_gemeinde=True, klassifizierung="b", betreuer_id=tvk, lead_quelle="planer")
    gruber = firma("Tischlerei Gruber Holzbau", "kontakt_halten", ["kunde"], "Vöcklabruck", "4840", 60,
                   klassifizierung="b", betreuer_id=tea, lead_quelle="telefonakquise")
    steiner = firma("Hallenbau Steiner KG", "kein_bedarf", ["interessent"], "Steyr", "4400", 120,
                    klassifizierung="c", betreuer_id=tvk, lead_quelle="website")
    sonnleitner = firma("Bäckerei Sonnleitner", "interesse", ["interessent"], "Gmunden", "4810", 2,
                        klassifizierung="c", betreuer_id=tea, lead_quelle="kundentipp", tippgeber_firma_id=gruber)
    elektro = firma("Elektro Huber & Söhne OG", "kontakt_halten", ["partner_elektriker"], "Linz", "4030", 30)
    planer = firma("Lichtplan Studio Ennstal", "kontakt_halten", ["partner_planer"], "Liezen", "8940", 45)
    lumen = firma("Lumenwerk Leuchten GmbH", "kontakt_halten", ["lieferant"], "Dornbirn", "6850", 90)
    bright = firma("Brightline Industrielicht GmbH", "kontakt_halten", ["lieferant"], "Graz", "8020", 90)

    # Ansprechpartner (K-05)
    def bid(p):
        return p["beschaeftigungen"][0]["id"] if p.get("beschaeftigungen") else None

    def person(anrede, vorname, nachname, firma_id, funktion, haupt=True, **x):
        return idn.req("POST", "/personen", {"anrede": anrede, "vorname": vorname, "nachname": nachname,
                       "beschaeftigung": {"firma_id": firma_id, "funktion": funktion, "ist_hauptkontakt": haupt, **x}})

    p_alpen = person("Frau", "Sabine", "Leitner", alpen, "Leiterin Technik", telefon="+43732123451",
                     email="s.leitner@alpenhof.example")
    person("Herr", "Thomas", "Aigner", alpen, "Einkauf", haupt=False, email="t.aigner@alpenhof.example")
    p_kuehl = person("Herr", "Markus", "Pichler", kuehl, "Betriebsleiter", email="m.pichler@alpenhof.example")
    person("Herr", "Johann", "Wimmer", gemeinde, "Bürgermeister")
    p_gruber = person("Frau", "Anna", "Gruber", gruber, "Geschäftsführerin", email="office@gruber-holzbau.example")
    person("Herr", "Peter", "Steiner", steiner, "Geschäftsführer")
    person("Herr", "Florian", "Huber", elektro, "Projektleiter")
    person("Frau", "Julia", "Moser", planer, "Lichtplanerin")

    # Projekte (P-03 Phasen, P-04 Beteiligte, P-06 Forecast, P-09 Ampel)
    def projekt(name, firma_id, phase, budget, pct, marge, wv_tage, **x):
        p = {"name": name, "firma_id": firma_id, "firma_rolle": "auftraggeber", "phase": phase,
             "budgetpreis": budget, "wahrscheinlichkeit_pct": pct, "marge_pct": marge,
             "verantwortlich_id": x.pop("verantwortlich_id", tvk), **x}
        if wv_tage is not None:
            p["wiedervorlage_am"] = tag(wv_tage)
        return vk.req("POST", "/projekte", p)

    pr_halle = projekt("Hallenbeleuchtung Lager Nord", alpen, "verhandlung", 86000, 70, 28, 3,
                       vertriebsweg="elektriker", lead_quelle="messe", vergabemonat=tag(45)[:7] + "-01",
                       wiedervorlage_notiz="Rückmeldung Einkauf zum Angebot", verbrauch_alt_kwh_jahr=412000,
                       verbrauch_neu_kwh_jahr=168000, beschreibung="Umrüstung von 240 HQL-Strahlern auf LED, Tageslichtsteuerung")
    pr_kuehl = projekt("LED-Umrüstung Kühlhalle 2", kuehl, "angebot", 42000, 50, 24, 7, lead_quelle="kundentipp",
                       tippgeber_firma_id=alpen, vergabemonat=tag(75)[:7] + "-01",
                       beschreibung="Feuchtraumleuchten -25 °C, Bewegungsmelder")
    pr_gem = projekt("Straßenbeleuchtung Ortskern", gemeinde, "lichtplanung", 120000, 30, 22, -6, lead_quelle="planer",
                     wiedervorlage_notiz="Gemeinderatsbeschluss nachfragen", vergabemonat=tag(150)[:7] + "-01")
    pr_gruber = projekt("Werkstatt- und Hallenlicht", gruber, "abgeschlossen", 18500, 100, 31, None,
                        lead_quelle="telefonakquise", verantwortlich_id=tea, verbrauch_alt_kwh_jahr=46000,
                        verbrauch_neu_kwh_jahr=17500, als_referenz_freigegeben=True)
    projekt("Neubau Halle 3", steiner, "verloren", 64000, 0, 25, None, lead_quelle="website",
            verlustgrund="preis", mitbewerber_vorschlag="Mitbewerber Nord", vergabepreis=55800,
            verlust_bemerkung="Mitbewerber rund 13 % günstiger, ohne Lichtplanung")
    projekt("Backstube und Verkauf", sonnleitner, "anfrage", 9500, 20, 30, 2, lead_quelle="kundentipp",
            tippgeber_firma_id=gruber, verantwortlich_id=tea)

    vk.req("PUT", f"/projekte/{pr_halle['id']}/beteiligte", {"beteiligte": [
        {"firma_id": alpen, "rolle": "auftraggeber"},
        {"firma_id": elektro, "rolle": "elektriker", "ist_rechnungsempfaenger": True},
        {"firma_id": planer, "rolle": "planer"}]})
    gf.req("PUT", f"/projekte/{pr_halle['id']}/provisionen", {"provisionen": [
        {"benutzer_id": tvk, "anteil_pct": 70}, {"benutzer_id": tea, "anteil_pct": 30}]})

    # Verlauf (K-10)
    for firma_id, art, tage, betreff, text in [
        (alpen, "besuch", -20, "Begehung Lager Nord", "Hallenhöhe 11 m, Wunsch nach Tageslichtsteuerung, Entscheidung im Februar."),
        (alpen, "telefon", -6, "Rückfrage Einkauf", "Herr Aigner fragt nach Lieferzeit und Förderung."),
        (gemeinde, "email", -15, "Unterlagen Lichtplanung", "Lichtberechnung an den Bürgermeister geschickt."),
        (kuehl, "notiz", -3, "Tipp aus Linz", "Frau Leitner empfiehlt uns für die Kühlhalle in Wels."),
    ]:
        vk.req("POST", "/verlauf", {"firma_id": firma_id, "art": art, "betreff": betreff, "text": text,
                                     "zeitpunkt": tag(tage) + "T10:00:00+01:00"})

    # Angebot 1: über Mindestmarge, versendet, wartet auf Annahme (A-01, A-07, A-08)
    a1 = vk.req("POST", "/angebote", {"firma_id": alpen, "projekt_id": pr_halle["id"], "vertriebsweg": "elektriker",
                                       "ansprechpartner_id": bid(p_alpen),
                                       "einleitung": "Vielen Dank für die Begehung. Gerne bieten wir Ihnen an:"})
    vk.req("PUT", f"/angebote/{a1['id']}/positionen", {"positionen": [
        {"produktgruppe": "hallenstrahler", "text": "LED-Hallenstrahler 150 W, 160 lm/W, 5000 K, IP65", "menge": 240,
         "einheit": "Stk", "ek_einzel": 168, "vk_einzel": 249},
        {"produktgruppe": "steuerung", "text": "Tageslicht- und Präsenzsteuerung, DALI, je Hallenschiff", "menge": 6,
         "einheit": "Stk", "ek_einzel": 620, "vk_einzel": 890},
        {"produktgruppe": "montage", "text": "Lichtplanung und Inbetriebnahme", "menge": 1, "einheit": "psch",
         "ek_einzel": 1800, "vk_einzel": 3200},
    ]})
    vk.req("POST", f"/angebote/{a1['id']}/versenden", {"betreff": "Ihr Angebot LED-Hallenbeleuchtung Lager Nord"})

    # Angebot 2: unter Mindestmarge – für die Live-Vorführung der Freigabe (A-03)
    a2 = vk.req("POST", "/angebote", {"firma_id": kuehl, "projekt_id": pr_kuehl["id"], "vertriebsweg": "direkt", "ansprechpartner_id": bid(p_kuehl),
                                       "einleitung": "Wie besprochen unser Angebot für die Kühlhalle 2:"})
    vk.req("PUT", f"/angebote/{a2['id']}/positionen", {"positionen": [
        {"produktgruppe": "lichtband", "text": "LED-Feuchtraumleuchte 60 W, -30 °C geeignet, IP66", "menge": 140,
         "einheit": "Stk", "ek_einzel": 205, "vk_einzel": 239},
        {"produktgruppe": "steuerung", "text": "Bewegungsmelder Kühlbereich", "menge": 24, "einheit": "Stk",
         "ek_einzel": 58, "vk_einzel": 69},
    ]})

    # Angebot 3: angenommen, daraus Bestellung mit Teillieferungen (B-01, B-02, P-18)
    a3 = vk.req("POST", "/angebote", {"firma_id": gruber, "projekt_id": pr_gruber["id"], "vertriebsweg": "direkt",
                                       "ansprechpartner_id": bid(p_gruber)})
    vk.req("PUT", f"/angebote/{a3['id']}/positionen", {"positionen": [
        {"produktgruppe": "lichtband", "text": "LED-Lichtband 50 W, Werkstatt", "menge": 60, "einheit": "Stk",
         "ek_einzel": 142, "vk_einzel": 215},
        {"produktgruppe": "montage", "text": "Montagematerial und Inbetriebnahme", "menge": 1, "einheit": "psch",
         "ek_einzel": 2100, "vk_einzel": 3200},
    ]})
    v3 = vk.req("POST", f"/angebote/{a3['id']}/versenden", {"betreff": "Angebot Werkstattlicht"})
    link = (v3.get("annahme") or {}).get("link") or vk.req("GET", f"/angebote/{a3['id']}")["annahme"]["link"]
    token = link.rsplit("/", 1)[-1]
    oeff = TestClient(app, base_url="https://testserver")  # https: sonst kein Secure-Cookie
    r = oeff.post(f"{API}/annahme/{token}", json={"name": "Anna Gruber", "bestaetigt": True})
    if r.status_code >= 400:
        print("Hinweis: Annahme von Angebot 3 nicht möglich:", r.status_code, r.text[:300])

    heute_gj = gj_start(HEUTE)
    b1 = vk.req("POST", "/bestellungen", {"kunde_firma_id": gruber, "lieferant_firma_id": lumen,
                "projekt_id": pr_gruber["id"], "verkaeufer_id": tea, "bestelldatum": tag(-40),
                "konditionen": "30 Tage netto, frei Baustelle", "vk_netto": 16100, "ek_netto": 10620})
    vk.req("POST", f"/bestellungen/{b1['id']}/lieferungen", {"lieferdatum": tag(-25), "lieferschein_nr": "LS-2201",
           "umfang": "1. Teil: 30 Lichtbänder", "vk_netto": 7000, "ek_netto": 4600})
    vk.req("POST", f"/bestellungen/{b1['id']}/lieferungen", {"lieferdatum": tag(-10), "lieferschein_nr": "LS-2214",
           "umfang": "Rest und Montagematerial", "letzte_lieferung": True})
    vk.req("POST", "/bestellungen", {"kunde_firma_id": alpen, "lieferant_firma_id": bright, "verkaeufer_id": tvk,
           "bestelldatum": tag(-12), "konditionen": "Nachbestellung Ersatzleuchten, 14 Tage netto",
           "vk_netto": 2480, "ek_netto": 1610})

    # Vorjahr für den Vergleich (B-03)
    vj = date(heute_gj.year - 1, HEUTE.month if HEUTE.month != 2 else 3, min(HEUTE.day, 28))
    for kunde, lief, tage, vk_, ek_ in [(alpen, lumen, -60, 38000, 27500), (kuehl, bright, -20, 12500, 9100),
                                        (gruber, lumen, -100, 4200, 2900)]:
        vk.req("POST", "/bestellungen", {"kunde_firma_id": kunde, "lieferant_firma_id": lief, "verkaeufer_id": tvk,
               "bestelldatum": (vj + timedelta(days=tage)).isoformat(), "konditionen": "Vorjahr",
               "vk_netto": vk_, "ek_netto": ek_})

    # Rechnungen für die Nachkalkulation (P-10)
    gf.req("POST", "/rechnungen", {"art": "ausgang", "nummer": "RE-2026-0412", "firma_id": gruber,
           "projekt_id": pr_gruber["id"], "bestellung_id": b1["id"], "rechnungsdatum": tag(-8), "betrag_netto": 16100})
    gf.req("POST", "/rechnungen", {"art": "eingang", "nummer": "LW-88123", "firma_id": lumen,
           "projekt_id": pr_gruber["id"], "bestellung_id": b1["id"], "rechnungsdatum": tag(-20), "betrag_netto": 10620})

    # Website-Lead (K-20) und Tipp (K-12)
    idn.req("POST", "/leads", {"quelle": "website", "firmenname": "Autohaus Beispielberg", "kontaktname": "Lena Berger",
            "email": "l.berger@autohaus.example", "nachricht": "Schauraum 600 m², bitte um Rückruf wegen LED-Umrüstung."})

    print("Vorführdaten eingespielt:", {"angebot_versendet": a1["nummer"], "angebot_unter_mindestmarge": a2["nummer"],
                                       "angebot_angenommen": a3["nummer"], "bestellung": b1["nummer"]})


if __name__ == "__main__":
    sys.exit(main())
