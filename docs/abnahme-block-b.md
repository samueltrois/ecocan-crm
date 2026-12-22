# Abnahme Block B (B-01 bis B-03, Rest von P-18)

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md`, Stand 22.12.2026.
Prüfmaßstab zusätzlich: die verbindlichen Entscheidungen in `docs/architektur.md` §13 und der Vertrag
`backend/API-VERTRAG.md`, Abschnitt „# Block B“ mit „Ergänzungen aus Block B, backend“. Keine Entscheidung schwächt den Wortlaut ab;
die Befunde B-B1 und B-B2 betreffen die Robustheit.

Wortlaut der geprüften Anforderungen:

| Kennung | Wortlaut | Prio |
|---|---|---|
| B-01 | Eigene Bestellliste mit eigener Nummer (z. B. B-2627-001): Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer | 1 |
| B-02 | Projektnummer optional. Nachbestellungen ohne Projekt sind möglich, Teillieferungen werden dem richtigen Projekt zugeordnet. | 1 |
| B-03 | Filter nach Geschäftsjahr (1.7. bis 30.6.) und Vorjahresvergleich | 1 |
| P-18 | Reklamationen und Garantiefälle, **Garantieablauf je Lieferung** (Reklamationen selbst: Abnahme Block P) | 2 |
| R-02 (Block B) | Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten. | 1 |
| T-06, T-08 (Block B) | Änderungsprotokoll; MCP-Server (für Bestellungen nur lesend, §13.12) | – |
| Ziel 2 | Jede Information nur einmal, keine Doppeleinträge | – |

**Gelesen außerhalb von Vertrag und Anforderungen.** Nur zum Auslösen und Beobachten:
- `backend/app/worker/jobs.py`: Signatur `fristen_erinnern(stichtag)`. Der Garantie-Job läuft im Test direkt mit festem
  Stichtag (wie in Block P).
- `backend/tests/conftest.py` (Fixture `sauber`: `nummernkreis` wird je Test geleert, Einstellungen auf Startwerte;
  Fixture `startvorlagen`), `backend/tests/hilfen.py`, `backend/app/seed_test.py` (TVK und TEA sind Verkäufer, TID und TGF nicht).
- `backend/mcp_server/server.py` Zeilen 251–264: Form der Antwort von `bestellungen_suchen` (Hinweis H-B1).
- Gespeicherte Werte direkt in der Datenbank (nur lesend): `lieferung.projekt_id`, `reklamation.projekt_id`,
  `reklamation.lieferant_firma_id` (Erben statt Kopie, Ziel 2) und `aenderungsprotokoll` (es gibt keinen Lese-Endpunkt).
- Sondenlauf (vorübergehende Datei, wieder gelöscht) mit extremen Jahreszahlen, Ergebnis siehe B-B1 und B-B2.

Die Fachlogik unter `backend/app` (Router, `bestellung_dienst`, Migration 0007) und die Entwicklertests wurden nicht gelesen.

**Rahmen der Tests**
- Ort: `backend/tests/abnahme/`, nur erfundene Daten, jeder Testname enthält die Kennung.
- Ausführung: `cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests/abnahme -q`.
  Das Schema wird je Lauf neu aus `alembic upgrade head` (0007) aufgebaut.
- Alle Datumswerte sind fest (Bestelldatum, `stichtag` im Vergleich, Stichtag des Jobs). Vom heutigen Tag hängen nur ab:
  `in_garantie` von Lieferungen und Reklamationen (Garantieenden ab 5.12.2028, die Tests bleiben bis dahin stabil) sowie
  die Bestellung ohne Datum und der MCP-Test (Bestelldatum heute; unabhängig vom Tag).
- **Ergebnis Block B (Nachprüfung 22.12.2026, nach `c90c2b0`): 25 Tests, alle grün.** Vorher 24 Tests, 23 grün, 1 strict
  xfail (B-B1). B-B1 und B-B2 sind behoben, für B-B2 kam ein Abnahmetest dazu.

Abkürzungen der Testdateien:
- `b` = `test_abnahme_b01_b03_bestellungen.py` (14 Tests)
- `q` = `test_abnahme_b_p18_garantie_r02_mcp.py` (11 Tests)
- Hilfen: `_bestellung_basis.py`

## Ergebnis je Kennung

| Kennung | Gesamt | Bemerkung |
|---|---|---|
| B-01 | API grün, Prüfschritt Frontend offen | Eigene Nummer `B-JJJJ-NNN` je GJ fortlaufend, vom Server vergeben, unveränderlich, kein Löschen (Storno mit Grund). Alle sieben Angaben gespeichert, in Detail und Liste. Bestellung aus angenommenem Angebot ohne Doppeleintrag |
| B-02 | API grün, Prüfschritt Frontend offen | Projekt optional, Nachbestellung ohne Projekt, Teillieferungen mit eigenem Projekt und Anteil, Wert je Projekt richtig, Projektwechsel folgt |
| B-03 | API grün (B-B1 behoben) | GJ 1.7.–30.6. mit allen Grenztagen, Vorjahresvergleich (gleicher Zeitraum und ganzes Jahr) von Hand nachgerechnet, Monatsreihe, 29.2. |
| P-18 | **grün** (Garantieablauf je Lieferung jetzt nachgewiesen; B-B1 behoben) | Garantieende je Lieferung abgeleitet, Erinnerung vor Ablauf genau einmal an den richtigen Empfänger, Reklamation mit Lieferung (Erben, Prüfungen, in/außer Garantie). Zusammen mit Block P vollständig |
| R-02 (Block B) | grün | Ohne `preise.ek_sehen` kein EK und keine Marge in 17 geprüften Antworten (auch Vergleich, Monatsreihe, Wert je Projekt, Bestellvorschlag, MCP). Sortierung und Eingabe 403. Ohne `firma.lesen_alle` nur eigene Bestellungen, auch im Vergleich |
| T-06 (Block B) | grün | Anlage, Betrags- und Projektwechsel, Storno mit Grund, gelöschte Lieferung im Protokoll, mit Benutzer |
| T-08 (Block B) | grün | Drei lesende Werkzeuge mit `readOnlyHint`, Rechte des Token-Inhabers; alle schreibenden Endpunkte 403 `mcp_nur_ueber_entwurf` |
| Ziel 2 | grün | Lieferung erbt Projekt (gleiches Projekt nicht gespeichert), Reklamation erbt Projekt und Lieferant, Garantieende nicht eingebbar, zweite Bestellung aus demselben Angebot/Lieferant 409, Lieferschein je Bestellung eindeutig |

## Kriterien und Tests

| Kennung | Kriterium (aus dem Wortlaut) | Test | Ergebnis | Bemerkung |
|---|---|---|---|---|
| B-01 | **Eigene Nummer:** 1.12./23.12.2026 → `B-2627-001`, `-002`; 30.6.2026 → `B-2526-001` (GJ 2025). Ohne Datum heute. Mitgesendete Nummer 422, Nummer per PATCH nicht änderbar, `DELETE` 405. Storno lässt die Nummer in der Liste, neue Bestellung bekommt eine neue Nummer. Alle Nummern im Format `^B-\d{4}-\d{3,}$` | b `test_abnahme_b01_eigene_nummer_fortlaufend_je_geschaeftsjahr` | grün | |
| B-01 | **Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer:** alle gespeichert und in Detail und Liste gleich. Marge abgeleitet (18.450 − 12.900 = 5.550 = 30,08 %). Änderung durch Innendienst, Marge neu (5.999,50 = 31,58 %). Ohne EK keine Marge | b `test_abnahme_b01_bestellung_mit_kunde_lieferant_konditionen_datum_ek_vk_verkaeufer` | grün | |
| B-01 | **Prüfungen:** `kein_lieferant`, `firma_unbekannt` (Kunde, Lieferant), Kunde = Lieferant, VK fehlt/negativ/3 Nachkommastellen, EK negativ, `benutzer_unbekannt`, `projekt_unbekannt`, `status`/`garantie_monate`/unbekanntes Feld, `trotzdem` und `kunde_beteiligen` ohne Bezug: je 422 mit Code. Verkäufer-Vorschlag: anlegende Person (Verkauf), Projektverantwortlicher; Innendienst ohne Projekt 422 `verkaeufer_fehlt`; `verkaeufer_id: null` 422. Nur-Interessent bekommt Typ `kunde` (Hinweis), Elektriker bleibt Partner. Externe Akquise 403. `GET /lieferanten` nur Lieferanten, nur `id`, `name`, `ort` | b `test_abnahme_b01_pruefungen_kunde_lieferant_verkaeufer_betraege` | grün | |
| B-01 | **Stornieren statt löschen:** Grund fehlt/leer/Leerzeichen 422; Status `storniert` per PATCH abgelehnt. Storno mit Grund, Nummer bleibt. Danach alle Felder außer Notiz 409 `bestellung_storniert` mit `details.feld`. Zweites Storno 409, Lieferung 409. Filter `lieferstatus=storniert`. Mit Lieferung 409 `bestellung_hat_lieferungen`, aus `geliefert` 409 | b `test_abnahme_b01_stornieren_statt_loeschen_mit_grund` | grün | |
| B-01, B-02 | **Lieferstatus:** `geliefert` ohne Lieferung 409 `keine_lieferung`; nach 1. Lieferung `teilgeliefert`; Kunde/Lieferant danach fest (409); Lieferschein doppelt 409; Lieferdatum vor Bestellung 422; „letzte Lieferung“ → `geliefert`. Letzte Lieferung einer gelieferten Bestellung nicht löschbar (409), nach „offen“ schon. Bestelldatum nach erster Lieferung 422 | b `test_abnahme_b01_lieferstatus_offen_teilgeliefert_geliefert` | grün | |
| B-01, A-01 | **Bestellung aus angenommenem Angebot:** Vorschlag erst nach Annahme (vorher 409). Gruppen je Lieferant mit VK/EK der Pflichtpositionen, Option separat. Bestellung mit Option: VK 1.680 (10 × 150 + 2 × 90), EK 1.100, Kunde und Verkäufer vorgeschlagen. **Zweite Bestellung derselben Gruppe 409 `bestellung_vorhanden`** mit Id und Nummer; andere Gruppe 201; Angebot zeigt beide; `trotzdem` legt eine echte Nachbestellung an; fremde Option 422; Angebot bleibt `angenommen` | b `test_abnahme_b01_bestellung_aus_angenommenem_angebot_ohne_doppeleintrag` | grün | |
| B-02 | **Projekt optional:** mit und ohne Projekt; Hinweis `projekt_phase_pruefen`, Phase bleibt `anfrage`; Filter `ohne_projekt` und `projekt_id`; Projekt nachträglich setzen und entfernen. Kunde nicht beteiligt 422, mit `kunde_beteiligen` (Rolle Elektriker) beteiligt. Verlorenes Projekt 422 `projekt_verloren` | b `test_abnahme_b02_projekt_optional_nachbestellung_ohne_projekt` | grün | |
| B-02 | **Teillieferungen dem richtigen Projekt:** Bestellung A (VK 10.000, EK 7.000). L1 ohne Projekt → A; L2 → B (abweichend); L3 mit Projekt A → **gespeichert NULL** (Datenbank geprüft). Wert je Projekt: A 7.000/4.900 (Anteil + Rest), B 3.000/2.100; Liste `projekt_id=B` mit `projektwert` 3.000; Lieferungen je Projekt. Bestellung wechselt auf C: L1/L3 folgen, L2 bleibt B. Lieferung umhängen und zurück. Anteile über Bestellwert 422 `anteil_zu_hoch` (neue Lieferung, VK senken, EK senken, Lieferung erhöhen), genau Bestellwert erlaubt. Fremdes Projekt 422 `kunde_nicht_beteiligt`, unbekanntes 422 | b `test_abnahme_b02_teillieferungen_dem_richtigen_projekt_zugeordnet` | grün | |
| B-02 | **Nachbestellung ohne Projekt, Lieferung später einem Projekt:** Rest 400 ohne Projekt, Anteil 500 beim Projekt; Projekt-Reiter zeigt die Bestellung mit 500 | b `test_abnahme_b02_nachbestellung_ohne_projekt_lieferung_einem_projekt_zugeordnet` | grün | |
| B-03 | **Grenztage:** 30.6.2026 → GJ 2025 `B-2526-001`; 1.7.2026 und 30.6.2027 → GJ 2026; 1.7.2027 → GJ 2027 `B-2728-001`. Filter `gj` liefert genau diese. `datum_von/bis` schließt Grenzen ein. Datum im GJ änderbar (Nummer bleibt), über die Grenze 422 `geschaeftsjahr_wechsel` (in beide Richtungen) | b `test_abnahme_b03_filter_geschaeftsjahr_grenztage` | grün | |
| B-03 | **Vorjahresvergleich gleicher Zeitraum (Stichtag 15.12.2026):** Zeitraum 1.7.–15.12. gegen Vorjahr 1.7.–15.12.2025. Aktuell 3 / VK 17.000 / EK 11.000 / Marge 4.000 = 26,67 % / 1 ohne EK; Vorjahr 2 / 10.000 / 7.500 / 2.500 = 25 %. Veränderung +1 (50 %), +7.000 (70 %), Marge +1.500 (60 %), +1,67 Punkte, EK +3.500 (46,67 %). Bestellung am Stichtag zählt, am Tag danach nicht; stornierte und GJ 2024 nie. Monatsreihe Juli–Dezember, Summe = Gesamtwert. Ohne `gj` gleiches Ergebnis | b `test_abnahme_b03_vorjahresvergleich_gleicher_zeitraum_rechnerisch_richtig` | grün | |
| B-03 | **Ganzes Jahr, Filter, Grenzfälle:** 4 / 25.000 / 17.000 / 6.000 = 26,09 % gegen 4 / 14.000 / 10.000 / 4.000 = 28,57 %; Veränderung 0 (0 %), +11.000 (78,57 %), +2.000 (50 %), −2,48 Punkte; 12 Monate. Abgeschlossenes GJ standardmäßig ganzes Jahr. Neukunde ohne Vorjahr: Prozent `null`, Marge 0 und `marge_pct null` ohne EK. `lieferstatus=storniert` leer. Summe der Liste = Vergleich. 29.2.2028 → 28.2.2027. Ungültige Eingaben 422 | b `test_abnahme_b03_vorjahresvergleich_ganzes_jahr_filter_und_grenzfaelle` | grün | |
| B-03, B-01 | **Liste:** Filter Lieferant, Kunde, Verkäufer, Suche (Konditionen, Lieferantenname, Nummer), `firma_id` mit Rolle, Standard nach Datum absteigend, Sortierung VK und Marge, wiederholbarer `lieferstatus`; unbekannte Sortierung/Status 422 | b `test_abnahme_b03_liste_filter_und_sortierung` | grün | |
| T-06 | Protokoll `bestellung`: Anlage, VK 1.000 → 1.100, Projekt NULL → P, Storno mit Grund, alles mit Benutzer TVK. `lieferung`: Anlage und Löschung, alte Zeile bleibt | b `test_abnahme_t06_aenderungsprotokoll_bestellung_und_lieferung` | grün | Hinweis H-B2 |
| P-18 | **Garantieende je Lieferung:** Standard 24 Monate → 10.12.2028; 31.1. + 1 Monat → 28.2.2031 bzw. 29.2.2032; 0 Monate → Ende = Lieferdatum, `in_garantie` false. `garantie_bis` nicht eingebbar (POST/PATCH 422), Monate negativ/gebrochen/`null` 422. Änderung rechnet neu (36 Monate → 20.12.2029). Ende je Lieferung in der Bestellung. Abgelaufene Garantie, Filter `in_garantie`. Standard einstellbar (12), leer → 422 `garantie_monate_fehlt` | q `test_abnahme_p18_garantieende_je_lieferung` | grün | Frage 35 (Beginn) offen |
| P-18 | **Erinnerung vor Ablauf:** 0 Monate nie; 31 Tage vorher nichts; 30 Tage vorher genau eine je Lieferung, auch bei drei Läufen. Empfänger: Verantwortlicher des Projekts (TID), bei abweichendem Projekt dessen Verantwortlicher (TGF), ohne Projekt der Verkäufer (TVK); `bezug_tabelle = lieferung`. Vorlauf 60 Tage einstellbar (61 nein, 60 ja) | q `test_abnahme_p18_erinnerung_vor_garantieablauf_je_lieferung` | grün | Rückfall `bericht.empfangen` nicht geprüft (H-B4) |
| P-18 | **Reklamation mit Lieferung:** Auswahl der Lieferung für Endkunde (am Projekt beteiligt) und Elektriker (Kunde), nicht für Fremde. Projekt und Lieferant **aus der Lieferung**, in der DB `NULL`; gleiche Werte verworfen; abweichende 422 `lieferung_passt_nicht` mit `feld`; unbeteiligte Firma 422 (`firma_id`); unbekannte Lieferung 422. Lieferung mit Reklamation nicht löschbar (409), Zähler 2. Projektwechsel der Lieferung: Reklamation folgt, auch im Filter. Lieferung entfernt: Projekt und Lieferant bleiben | q `test_abnahme_p18_reklamation_mit_lieferung` | grün | |
| P-18 | **In/außer Garantie:** gemeldet am letzten Garantietag → `true`; am Tag danach `false`, Garantiefall **nicht abgelehnt**; 0 Monate `false`; ohne Lieferung `null` | q `test_abnahme_p18_garantiefall_innerhalb_und_ausserhalb_der_garantie` | grün | |
| R-02 | TVK ohne `preise.ek_sehen`, EK 12.345,67, Anteil 2.345,67, Marge 7.654,33 / 38,27 %, Vorjahres-EK 4.321,09. Weder diese Werte noch ein Schlüssel `ek_*`, `marge*`, `anzahl_ohne_ek` in: Detail, Liste, Liste je Projekt (mit `projektwert`), Liste je Firma, Lieferung, Lieferungsliste, Vergleich (Zeitraum, ganzes Jahr, mit `veraenderung` und `monate`), Bestellvorschlag, PATCH Bestellung, PATCH/POST Lieferung, POST Bestellung, Bestellung aus Angebot, `Angebot.bestellungen`, Rechnungen, Antwort `anteil_zu_hoch`. Eingangsrechnung zur Bestellung unsichtbar. Sortierung nach `ek_netto`, `-ek_netto`, `-marge_eur`, `-marge_pct` 403. EK-Eingabe (POST/PATCH Bestellung, auch `null`; POST/PATCH Lieferung) 403. Verborgener EK bleibt nach PATCH, EK aus dem Angebot serverseitig übernommen (1.000). Jede Liste enthält das geprüfte Objekt. Rechnung zur Bestellung: Projekt übernommen, falsche Firma 422 `bestellung_passt_nicht` | q `test_abnahme_r02_block_b_kein_ek_ohne_recht_in_keiner_antwort` | grün | H-B3 |
| R-02 | Ohne `firma.lesen_alle`: Kunde unsichtbar; Bestellung, bei der man Verkäufer ist, sichtbar, Lieferant mit `sichtbar: false`; fremde Bestellung 404, nicht in Liste und Vergleich, keine Lieferung (404). `GET /lieferanten` ohne Zeilenfilter; unsichtbarer Kunde nicht wählbar (422) | q `test_abnahme_r02_block_b_sichtbarkeit_ohne_firma_lesen_alle` | grün | |
| T-08 | MCP-Token: POST/PATCH Bestellung, Stornieren, POST/PATCH/DELETE Lieferung je 403 `mcp_nur_ueber_entwurf`; Lesen geht; nichts geändert | q `test_abnahme_t08_mcp_block_b_schreiben_gesperrt` | grün | |
| T-08, R-02 | Echter MCP-Server: `bestellungen_suchen`, `bestellung_lesen` (mit `garantie_bis`), `bestellungen_vergleich` vorhanden, `readOnlyHint`. Token ohne EK-Recht: kein EK und keine Marge in allen drei Antworten. Token der GF: EK sichtbar | q `test_abnahme_t08_mcp_block_b_werkzeuge_lesend_ohne_ek` | grün | H-B1 |
| B-01, B-02 | **Nie 500** bei 30 Regelverstößen (falsche Typen, zu große Beträge, ungültiges Datum, unbekannte Ids, Anteil über Bestellwert per PATCH an Bestellung und Lieferung, EK-Anteil, GJ-Wechsel, `null` in Pflichtfeldern, ungültige Filter). Jede Antwort 4xx, Ausgangszustand unverändert | q `test_abnahme_b01_b02_regelverstoesse_nie_500` | grün | |
| B-03, P-18 | **Nie 500 bei unplausiblen Jahreszahlen:** `gj` 1, −5, 9999, 99999999999 (Vergleich und Liste), `stichtag` 0001-01-01 und 9999-12-31, `lieferdatum` 9999-12-31: kein 500, jeweils 422 `validierung` | q `test_abnahme_b03_p18_unplausible_jahre_nie_500` | grün | Nachprüfung B-B1 |
| B-01, B-03, P-18 | **Jahresgrenzen, Nummer eindeutig:** Bestelldatum 2000-07-01 → `B-0001-001` (GJ 2000), 2099-06-30 → `B-9899-001` (GJ 2098). 2000-06-30, 2099-07-01, 9999-12-31, 1999-12-31 und ein ungültiges Datum: 422 `validierung`, keine Nummer vergeben (Liste bleibt bei 2). PATCH über die Grenze 422. `gj` 1999/2099 422 (`feld = query.gj`), 2000/2098 200 mit richtigem Inhalt. `stichtag` 1999-12-31/2100-01-01 422, 2000-01-01/2099-12-31 200. Lieferdatum 2099-12-31 erlaubt (Garantie bis 2101-12-31), 2100-01-01 bei POST und PATCH 422 | q `test_abnahme_b01_b03_p18_jahresgrenzen_nummer_eindeutig` | grün | Nachprüfung B-B2 |

**Prüfpunkte:** 25 Kriterienzeilen (je Zeile ein Test), alle grün (Nachprüfung 22.12.2026).

## Befunde

**B-B1 – nie 500: unplausible Jahreszahlen führen zum Serverfehler (mittel). BEHOBEN am 22.12.2026.**
- Behebung: Commit `c90c2b0` (Grenzen `gj` 2000–2098, `stichtag`/`lieferdatum` 2000-01-01 bis 2099-12-31, sonst 422
  `validierung`), Vertrag `56b9751`, ohne Migration. Die xfail-Markierung hat der backend-Agent in `44832ce` entfernt.
- Nachprüfung: `test_abnahme_b03_p18_unplausible_jahre_nie_500` ist jetzt ein normaler Test und verlangt für jeden Fall
  422 `validierung` (nicht nur „kein 500“), grün. Die Grenzen prüft der neue Test zu B-B2.
- Ursprünglicher Befund:
- Regel aus dem Vertrag: „Nie 500.“ Folgende Aufrufe antworten mit 500 `serverfehler`:
  - `GET /bestellungen/vergleich?gj=1`, `gj=-5`, `gj=9999`, `gj=99999999999`;
  - `GET /bestellungen/vergleich?stichtag=0001-01-01` und `stichtag=9999-12-31`;
  - `GET /bestellungen?gj=99999999999` (`gj=10000` ergibt dagegen eine leere Liste);
  - `POST /bestellungen/{id}/lieferungen` mit `lieferdatum: "9999-12-31"` (das Garantieende liegt nach dem Jahr 9999,
    `psycopg.DataError`).
- Folge: Ein Tippfehler im Geschäftsjahr (z. B. `1` statt `2026` in einer URL oder über MCP `bestellungen_vergleich`) zeigt
  „unerwarteter Fehler“ statt eines Hinweises. Daten gehen nicht verloren.
- Vorschlag: `gj` und `stichtag` auf einen sinnvollen Bereich begrenzen (z. B. 2000–2100) und sonst 422 `validierung`;
  `lieferdatum`/`bestelldatum` ebenso (siehe B-B2).
- Beleg: `test_abnahme_b03_p18_unplausible_jahre_nie_500`, strikt als xfail markiert. Nach der Behebung schlägt er als
  XPASS an; dann die Markierung entfernen.

**B-B2 – B-01, Bestelldatum ohne Plausibilität (niedrig). BEHOBEN am 22.12.2026.**
- Behebung: Commit `c90c2b0`: `bestelldatum` nur 2000-07-01 bis 2099-06-30, also genau die GJ 2000 bis 2098, deren
  Kurzform eindeutig ist (`0001` … `9899`). Sonst 422 `validierung`.
- Nachprüfung: `test_abnahme_b01_b03_p18_jahresgrenzen_nummer_eindeutig` (neu, grün), Grenztage siehe Tabelle.
- Bleibt offen (Entscheidung Samuel, kein Befund): Ein Tippfehler-Jahr innerhalb der Grenzen (z. B. 2062 statt 2026) wird
  weiter angenommen. Eine engere Grenze (z. B. höchstens ein Jahr in der Zukunft) wäre eine eigene Entscheidung.
- Ursprünglicher Befund:
- `POST /bestellungen` mit `bestelldatum: "9999-12-31"` wird angenommen: GJ 9999, Nummer `B-9900-001`.
- Die Nummernform `B-JJJJ` mit zwei Ziffern je Jahr ist nur innerhalb eines Jahrhunderts eindeutig: GJ 2099/2100 hätte
  ebenfalls `B-9900-…`. Für den Echtbetrieb ohne Bedeutung, aber eine Tippfehler-Bestellung (z. B. 2062 statt 2026) bekommt
  ohne Warnung eine Nummer in einem fremden Geschäftsjahr und lässt sich nur stornieren (Datumswechsel über das GJ ist
  gesperrt, §13.5).
- Vorschlag: Bestelldatum auf einen Bereich begrenzen (z. B. höchstens ein Jahr in der Zukunft) oder einen Hinweis zeigen.
  Entscheidung Samuel, ob eine Grenze gewünscht ist.
- Beleg: nur der Sondenlauf (Antwort 201 mit `nummer: "B-9900-001"`, `geschaeftsjahr: 9999`), kein eigener Test, weil die
  gewünschte Grenze erst festzulegen ist.

## Hinweise (kein Befund gegen eine Anforderung)

- **H-B1 (T-08, Form der MCP-Antwort) – ERLEDIGT:** `bestellungen_suchen` liefert `{"gesamt", "treffer": [BestellungKurz]}`.
  Der Vertrag ist angeglichen (`c90c2b0`, wie `angebote_suchen`). Der MCP-Test liest `treffer` und ist grün.
- **H-B2 (T-06/R-02, kein Lese-Endpunkt für das Protokoll):** `GET /protokoll` gibt es noch nicht. Die Regel „ohne
  `preise.ek_sehen` kein `ek_netto` in `alt`/`neu`“ ist daher über die API nicht prüfbar. Sobald es den Endpunkt gibt, muss
  ein Abnahmetest folgen. Das Protokoll selbst wurde direkt in der Datenbank geprüft (grün).
- **H-B3 (R-02, `anteil_zu_hoch` beim EK ohne EK-Recht):** Laut Vertrag nennt der Fehler dann nur `feld`. Eine Person ohne
  EK-Recht kann den Fall nicht auslösen (EK-Eingabe ist 403, sie kann nur den VK ändern). Daher ohne Testfall. Geprüft ist,
  dass die VK-Meldung `anteil_zu_hoch` für sie keinen EK enthält. `Angebot.kalkulation.anzahl_ohne_ek` steht weiter auch ohne
  Recht im Angebot (bekannt aus Block A, H-A4).
- **H-B4 (P-18, Empfänger-Rückfall):** Der dritte Empfänger der Garantie-Erinnerung (alle mit `bericht.empfangen`, wenn weder
  Projektverantwortlicher noch Verkäufer da ist) ist nicht geprüft. Über die API hat jede Bestellung einen Verkäufer (Pflicht);
  der Fall entsteht nur durch den Import (Phase 5) oder einen deaktivierten Verkäufer.
- **H-B5 (B-03, Konzern-Filter):** `konzern_id` (Konzern des Kunden) ist nicht geprüft. Er steht nicht im Wortlaut von B-03,
  wird aber für K-06/W-02 wichtig und gehört in deren Abnahme.
- **H-B6 (Startwerte, Entscheidung Samuel):** Grün geprüft sind die Startwerte zu Frage 34 (gleicher Zeitraum im laufenden GJ,
  ganzes Jahr sonst), Frage 35 (Garantie ab Lieferdatum), Frage 37 (EK optional, VK Pflicht) und Frage 33 (Typ `kunde`
  ergänzt). Ändert Samuel eine davon, sind die betroffenen Tests anzupassen.
- **H-B7 (P-18 aus Block P):** Der frühere Test `test_abnahme_p18_garantieablauf_je_lieferung_teilweise` bleibt grün. Er ist
  durch die drei P-18-Tests dieses Blocks inhaltlich überholt. `ABNAHME.md` kann P-18 jetzt als erfüllt führen (Block P
  „Reklamationen und Garantiefälle“ + Block B „Garantieablauf je Lieferung“), vorbehaltlich der Prüfschritte im Frontend.

## Nur mit echten Daten prüfbar

| Bereich | Was fehlt | Heute |
|---|---|---|
| B-01 Import | Format der alten Nummern in der Excel-Bestellliste (Frage 36) | CHECK `B-JJJJ-NNN`; der Import (Phase 5) entscheidet |
| P-18 Garantie | Garantiebeginn bei EcoCan (Lieferung, Inbetriebnahme oder Abnahme) und übliche Garantiedauer (Frage 35) | ab Lieferdatum, 24 Monate (einstellbar) |

Fremdsysteme gibt es in Block B nicht (keine Zugangsdaten nötig; Bestellungen werden nicht nach Lexware exportiert, §13.11).

## Prüfschritte Frontend (T-01, macht der orchestrator im Browser)

1. B-01: Navigation „Bestellungen“, Liste mit Nummer, Datum, Kunde, Lieferant, Projekt („ohne Projekt“), Konditionen, EK, VK,
   Marge, Verkäufer, Lieferstatus. Am Handy Karten. Anlegen ohne Nummernfeld, Lieferant aus der Auswahl, „Stornieren“ mit Grund.
2. B-01: Im angenommenen Angebot „Bestellung anlegen“ mit Vorschlag je Lieferant und Warnung bei vorhandener Bestellung.
3. B-02: Lieferung anlegen mit „letzte Lieferung“, abweichendem Projekt und Anteil. Projekt-Detail, Reiter „Bestellungen &
   Lieferungen“ mit Wert je Projekt und Garantieende.
4. B-03: Geschäftsjahr-Wahl (2026/27), Vergleichskacheln mit Vorjahr und Veränderung, Monatsreihe.
5. P-18: Reklamation, Auswahl „Lieferung“; danach Projekt und Lieferant gesperrt; Hinweis „außerhalb der Garantie“.
6. R-02: Mit einer Person ohne `preise.ek_sehen` keine EK- und Marge-Spalten, keine Marge-Kachel.

## Gesamtlauf

`cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests -q`

- **Nachprüfung 22.12.2026 (nach `c90c2b0`, alembic head 0007): 831 Tests: 830 grün, 1 rot (K-06).**
- Nur `tests/abnahme`: 195 Tests, 194 grün, 1 rot (K-06).
- Rot ist nur K-06 (`test_abnahme_k06_konzernumsatz_auswertbar`, Konzernumsatz, folgt mit W-02). Das ist erwartet.
- Alle übrigen Abnahmetests der Blöcke K, P, A und B sind grün.
- Erster Lauf (vor der Behebung): 817 Tests, 815 grün, 1 rot (K-06), 1 xfail (B-B1); nur `tests/abnahme` 194 Tests, 192 grün.
