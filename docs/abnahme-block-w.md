# Abnahme Block W (W-01 bis W-05, K-06, Ampel P-09/R-02)

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md`, Stand 25.12.2026,
mit Nachprüfung vom selben Tag (B-W1 aus `84a5a0f`, §15.13 aus `4c42201`,
§15.15/B-W2 aus `ca56a44`, §15.14 aus `2c82eeb`).
`docs/architektur.md` §15 und `backend/API-VERTRAG.md` „# Block W“ (mit Ergänzungen Teil 1–3) dienten nur für Schnittstellen
und festgelegte Startwerte. Die Erwartungswerte sind von Hand gerechnet; der Rechenweg steht im Kommentar der Tests.

| Kennung | Wortlaut | Prio |
|---|---|---|
| W-01 | Ist-Soll je Monat und Geschäftsjahr mit Vorjahresvergleich, Soll einstellbar | 1 |
| W-02 | Umsatz und Marge je Verkäufer, Kunde, Konzern, Lieferant | 1 |
| W-03 | Forecast je Monat, Verkäufer, Team, gesamt; Pipeline-Dashboard | 1 |
| W-04 | Auswertung der Lead-Quellen und der Verlustgründe | 1 |
| W-05 | Automatischer Monatsbericht per E-Mail an Geschäftsführung und Verkaufsleitung, mit KI-Hinweisen zu Auffälligkeiten | 2 |
| K-06 | Konzernverknüpfung: Jede Gesellschaft ist ein eigener Kunde mit dem Feld „gehört zu Konzern“. Der Konzernumsatz ist auswertbar. | 1 |
| P-09 | Pipeline-Ampel je Verkäufer: Anzahl, Volumen, rot ab einstellbarer Zahl überfälliger Wiedervorlagen | 1 |
| R-02 | Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten. | 1 |

## Ergebnis je Kennung

| Kennung | Ergebnis | Bemerkung |
|---|---|---|
| W-01 | API grün, Oberfläche nicht geprüft | B-W2 behoben |
| W-02 | API grün, Oberfläche nicht geprüft | B-W1 behoben; Rechnungsmarge nach §15.14 (Startwert, Frage 54) |
| W-03 | API grün, Oberfläche („Pipeline-Dashboard“) nicht geprüft | |
| W-04 | API grün, Oberfläche nicht geprüft | |
| W-05 | API und Job grün, **Mail und KI nur im Testmodus nachgewiesen** | mit §15.13; echter Mailserver und KI-Dienst offen |
| T-06 (Monatsbericht) | **offen: keine Löschfrist für Berichte** (Frage 51) | Namen stehen nicht mehr im gespeicherten Inhalt (grün); die Teilanforderung „Löschfristen“ ist für Berichte nicht erfüllt |
| K-06 | API grün, Kachel „Konzernumsatz“ nicht geprüft | |
| P-09 | API grün (Sichtbarkeitsfilter) | |
| R-02 | grün über alle neuen Endpunkte, Dateien und MCP-Werkzeuge | |

„API grün“ heißt nicht „erfüllt“: Der Prüfschritt im Browser (PC und Handy) steht aus.

## Prüfpunkte

Tests in `backend/tests/abnahme/`: `u` = `test_abnahme_w01_w02_k06_umsatz.py`, `f` = `test_abnahme_w03_w04_p09_forecast.py`,
`m` = `test_abnahme_w05_monatsbericht.py`, `q` = `test_abnahme_r02_querschnitt.py`, `k` = `test_abnahme_k05_k13_kontakte.py`.
Der Test heißt jeweils `test_abnahme_` + angegebener Name.

| Nr. | Kennung | Prüfpunkt | Test | Ergebnis |
|---|---|---|---|---|
| 1 | W-01, T-06 | Soll je Monat einstellbar für gesamt, Team, Verkäufer; Jahr = Σ Monate; ändern, löschen, falscher Monat, Nicht-Verkäufer, negativ 422; ohne Recht 403; Protokoll | u `w01_soll_je_monat_einstellbar` | grün |
| 2 | W-01 | Je Monat und GJ mit Vorjahr am 15.11.2026: Ist 44 000, Soll bis Stichtag 140 000, 31,43 %, Vorjahr 15 000, +193,33 %; Storno zählt nicht, Gutschrift mindert, Buchung nach dem Stichtag zählt nicht | u `w01_ist_soll_je_monat_mit_vorjahr_laufendes_geschaeftsjahr` | grün |
| 3 | W-01 | Vergleich mit ganzem Vorjahr (33 000), abgeschlossenes GJ (50 %), ohne Soll bzw. Vorjahr keine Prozentzahl | u `w01_ganzes_jahr_und_abgeschlossenes_geschaeftsjahr` | grün |
| 4 | W-01 | Schalttag 29.2.2028 gegen 28.2.2027, Soll nach Monatstagen | u `w01_schalttag_vorjahr_und_monatslaenge` | grün |
| 5 | W-01 | Je Verkäufer (150 %) und Team (215 %) | u `w01_je_verkaeufer_und_team` | grün |
| 6 | W-01 | Umschalten Auftragseingang/Rechnung ändert nur das Ist (4,29 %) | u `w01_ist_basis_umschaltbar` | grün |
| 7 | W-01 bis W-04 | Nur eigene Auswertung bzw. kein Recht: 403 | u `w01_rechte` | grün |
| 8 | W-02, K-06 | Je Verkäufer, Team, Kunde, Konzern, Lieferant: Auftragseingang, Umsatz, EK, beide Margen; Provision 60/40 von 100,01, Partneranteil, ohne Verkäufer, ohne EK; Σ Zeilen = Summe (48 000 / 6 000,01 / Bestellmarge 11 600 = 26,98 % / Rechnungsmarge 1 860,01 = 60,00 %, 4 ohne EK, 1 ohne Umsatz) | u `w02_umsatz_und_marge_je_gruppe` (5 Fälle) | grün |
| 9 | W-02 | Je Monat, Filter Verkäufer/Lieferant, Zeitraum inklusiv, Sortierung | u `w02_je_monat_filter_zeitraum_und_sortierung` | grün |
| 10 | W-02 | Σ Zeilen = Summe auf den Cent auch mit Verkäufer-Filter und bei eigener Sicht; Summe = Ist-Soll | u `w02_befund_bw1_zeilen_ergeben_summe_auf_den_cent_auch_mit_filter` | grün (Nachprüfung, vorher rot) |
| 11 | W-02, R-02 | Ohne `preise.ek_sehen` fehlen alle EK- und Margenschlüssel, Sortierung nach Marge 403 | u `w02_r02_ohne_ek_recht_keine_marge` | grün |
| 12 | W-02 | Eigene Auswertung: nur eigene Anteile, Team und fremde Person 403 | u `w02_eigene_auswertung_nur_eigene_anteile` | grün |
| 13 | W-01, W-02 | csv mit denselben Zahlen (Semikolon, Dezimalkomma, BOM, Dateiname) | u `w01_w02_export_csv_gleiche_zahlen` | grün |
| 14 | K-06 | Konzernumsatz 42 000 / 4 100,01 = Σ der Gesellschaften; neue Zuordnung wirkt sofort | u `k06_konzernumsatz_ist_summe_der_gesellschaften`, k `k06_konzernumsatz_auswertbar` (prüft jetzt die Summe statt nur Status 200) | grün |
| 15 | K-06, R-02 | Nur eine Gesellschaft sichtbar: Konzernumsatz 18 000, von der anderen weder Name noch Betrag noch Summe | u `k06_r02_konzernumsatz_nur_sichtbare_gesellschaften` | grün |
| 16 | R-02, W-02 | Eigene, einzeln lesbare Bestellung mit nicht sichtbarem Kunden zählt in keiner Auswertung | u `r02_w02_eigene_bestellung_mit_nicht_sichtbarem_kunden_zaehlt_nicht` | grün |
| 17 | W-03, R-01 | Teams pflegen: doppelt 409, benutzt 409, ohne Recht 403 | u `w03_r01_teams_pflegen` | grün |
| 18 | W-03 | Forecast je Monat, gewichtet je Projekt: Pipeline 357 000 / 78 000, offen 417 000 / 138 000; überfällig, später, ohne Monat | f `w03_forecast_je_monat` | grün |
| 19 | W-03 | Forecast je Verkäufer, Team, gesamt; Zeitraum; eigene Sicht; csv | f `w03_forecast_je_verkaeufer_team_gesamt` | grün |
| 20 | W-03 | Pipeline je Phase in der Reihenfolge aus P-03, überfällige Wiedervorlagen (heute fällig zählt nicht) | f `w03_pipeline_dashboard_je_phase` | grün |
| 21 | P-09, R-02 | Ampel zählt nur sichtbare Projekte: voll 4 überfällig und rot, eingeschränkt 1 und nicht rot; volle Sicht = `v_pipeline_ampel`; Teamfilter | f `p09_r02_ampel_zaehlt_nur_sichtbare_projekte` | grün |
| 22 | W-04 | Lead-Quellen: Leads je Status, neue Firmen, Projekte, Quote 66,67 %, Umsatz mit Teillieferung an ein anderes Projekt | f `w04_lead_quellen` | grün |
| 23 | W-04 | Verlustgründe: 66,67 % / 33,33 %, Budget, Vergabepreise, Mitbewerber, Zeitraum | f `w04_verlustgruende` | grün |
| 24 | W-05 | Automatisch: Job im Planer, 1. des Monats 06:30, Nachholtermine bis zum 7. | m `w05_laeuft_automatisch_am_monatsersten` | grün |
| 25 | W-05 | Zahlen des Vormonats, Versand, Auslassung mit Grund, zweiter Lauf schickt nichts doppelt | m `w05_bericht_vormonat_zahlen_versand_und_auslassungen` | grün, **Mail nur Testmodus** |
| 26 | W-05, R-02 | Person mit `bericht.empfangen`, `auswertung.alle`, `firma.lesen_alle`, ohne `preise.ek_sehen`: in API, Mail-Text und Mail-HTML fehlen genau die neun EK-Schlüssel, alle EK-Werte und beide EK-Hinweise | m `w05_r02_bericht_ohne_ek_recht` | grün, **Mail und KI nur Testmodus** |
| 27 | W-05 | KI-Hinweise zu fünf Auffälligkeiten; Eingabe an die KI ohne Firmen-, Konzern-, Projekt-, Mitbewerber- und Personennamen | m `w05_ki_hinweise_zu_auffaelligkeiten_ohne_namen` | grün, **KI nur Testmodus** |
| 28 | W-05 | KI-Fehler oder KI aus: Bericht wird trotzdem verschickt | m `w05_ki_fehler_und_aus_verhindern_den_bericht_nicht` | grün, **nur Testmodus** |
| 29 | W-05 | Mailfehler bei einer Person stoppt die anderen nicht; Nachversand nur an sie; fehlende Adresse | m `w05_mailfehler_und_fehlende_adresse_nachversand` | grün, **Mail nur Testmodus** |
| 30 | W-05 | Von Hand erstellen, neu berechnen nur vor dem Versand, laufender Monat 422, Rechte 403 | m `w05_von_hand_erstellen_regeln_und_rechte` | grün |
| 31 | W-01, W-03, W-05, T-08 | MCP-Token darf Soll, Teams, Berichte nicht schreiben | m `w01_w03_w05_t08_mcp_token_schreibt_nicht` | grün |
| 32 | R-02 | Querschnitt mit eigener Auswertung: 563 GET-Aufrufe, davon 373 Auswertungen (176 × 200, 197 × 403); kein Fund | q `r02_querschnitt_alle_get_pfade_aus_openapi` | grün |
| 33 | R-02, W-05 | Querschnitt mit `auswertung.alle` und `bericht.empfangen`: 373 Auswertungen (337 × 200, 36 × 403 bei Sortierung nach Marge), kein Fund; Monatsbericht 403 mit `firma.lesen_alle` | q `r02_querschnitt_erweiterte_rechte_protokoll_auskunft_mailing` | grün |
| 34 | R-02 | Exporte derselben Person mit und ohne EK-Recht: genau die neun EK-Spalten fehlen (csv und xlsx) | q `r02_w02_exporte_ohne_ek_recht_verlieren_genau_die_ek_spalten` | grün |
| 35 | R-02, T-08 | MCP `ist_soll_lesen`, `forecast_lesen` | q `r02_t08_querschnitt_alle_lesenden_mcp_werkzeuge` | grün |

Nachprüfung:

| Nr. | Kennung | Prüfpunkt | Test | Ergebnis |
|---|---|---|---|---|
| 36 | W-01 | Ist-Soll: Zeilen je Verkäufer und je Team ergeben den Gesamtwert auf den Cent und gleichen `umsatz-marge` | u `w01_ist_soll_zeilen_ergeben_gesamt_auf_den_cent` (2 Fälle) | grün (vorher rot, B-W2) |
| 37 | W-03 | Forecast (Monat, Verkäufer, Team, gesamt) und Pipeline mit halben Cent: Σ Zeilen = Summe, alle Sichten gleich, beide Umfänge | f `w03_zeilen_ergeben_summe_auf_den_cent` | grün |
| 38 | W-05, T-06 | Kein Kunden-, Konzern- oder Verkäufername in `bericht.inhalt` nach Erstellen, GET, `neu_berechnen`, Versand; Umbenennen wirkt in GET und Mail, Zahlen gleich | m `w05_t06_keine_namen_gespeichert_umbenennen_wirkt` | grün, **Mail nur Testmodus** |
| 39 | W-05, T-06 | Altbericht mit Namen: nächtlicher Job bereinigt, zweiter Lauf schreibt nichts; Ausgabe, Empfänger und Versand unverändert; `ki_adapter` für Altbestand | m `w05_t06_altbericht_wird_bereinigt_zweimal` | grün |
| 40 | W-05 | Läufe am 1., 3., 7. holen nach, am 8. nicht; neue Installation am 3. nicht, auch bei Anlage am 1. um 00:30 Ortszeit | m `w05_nachholen_bis_zum_siebten` (6 Fälle) | grün |
| 41 | W-05 | Kein Jobversand nach `versenden: false` (1. bis 7.) und nach Mailfehler; Nachversand von Hand genau einmal | m `w05_job_versendet_nie_ein_zweites_mal` | grün, **Mail nur Testmodus** |
| 42 | W-05 | Drei gleichzeitige Läufe: ein Bericht, eine Mail je Person | m `w05_gleichzeitige_laeufe_ein_bericht_eine_mail` | grün, **Mail nur Testmodus** |
| 43 | W-05, T-03 | `ki_adapter` bleibt nach Adapterwechsel, nennt bei Fehler den versuchten Adapter, `null` bei `aus` und unbekanntem Namen; Mail nennt den Testmodus | m `w05_t03_ki_adapter_bleibt_am_bericht` | grün, **KI nur Testmodus** |

Zweite Nachprüfung (§15.14, §15.15):

| Nr. | Kennung | Prüfpunkt | Test | Ergebnis |
|---|---|---|---|---|
| 44 | W-01 | Partneranteil steht nicht in Ist-Soll, zählt beim Verteilen aber mit; gleiche Beträge wie `umsatz-marge`, auch Vorjahr und als Ist | u `w01_ist_soll_zeilen_mit_partneranteil_wie_umsatz_marge` | grün |
| 45 | W-02 | Ausgangsrechnung 25 000 ohne Einkauf: Marge 0, kein Prozentwert, 1 ohne EK | u `w02_rechnung_ohne_einkauf_ist_keine_marge` | grün |
| 46 | W-02 | Gegenstück über Projekt oder Bestellung; beide ohne Bezug; kein Bezug über das Projekt der Bestellung | u `w02_gegenstueck_ueber_projekt_oder_bestellung` | grün |
| 47 | W-02 | Nur Gutschrift als Gegenstück (beide Seiten) zählt nicht; mit echtem Gegenstück mindern Gutschriften beide Seiten | u `w02_gutschrift_allein_ist_kein_gegenstueck` | grün |
| 48 | W-02 | Kein Prozentwert, wenn Umsatz oder EK mit Gegenstück ≤ 0 ist | u `w02_kein_prozentwert_bei_umsatz_oder_ek_bis_null` | grün |
| 49 | W-02 | Paar über zwei Monate und über den 30.6. | u `w02_paar_ueber_zwei_monate_und_ueber_das_geschaeftsjahr` | grün |
| 50 | W-02 | Halbe Cent bei Umsatz und EK: Σ Zeilen = Summe; csv mit leerer Zelle statt 100 % | u `w02_rechnungsmarge_auf_den_cent_bei_provision` | grün |
| 51 | W-02, R-02 | Verborgenes Gegenstück in beide Richtungen (Lieferant, Kunde): Antwort in allen sechs Gruppen gleich wie nach dem Löschen der verborgenen Rechnung | u `r02_w02_verborgenes_gegenstueck_verraet_nichts` | grün |
| 52 | W-05, W-02 | Monatsbericht: Rechnungen ohne Bezug und Eingang im Vormonat ergeben keine Marge, kumuliert zählt das Paar | m `w05_w02_rechnungsmarge_im_bericht_nur_mit_gegenstueck` | grün |

52 Prüfpunkte, alle grün.

## Geänderte Erwartungen (§15.14)

Der architekt hat die Rechnungsmarge **nach** der ersten Abnahme neu festgelegt: Sie zählt nur noch Rechnungen mit Gegenstück.
Grund: Ohne erfasste Eingangsrechnung sah die Marge wie 100 % aus. Der Wortlaut von W-02 („Umsatz und Marge“) legt keine Formel
fest und ist damit vereinbar; es ist ein Startwert (Frage 54). Die Werte sind nach dem Wortlaut von §15.14 von Hand neu gerechnet.
Der erste Lauf danach stimmte in allen Gruppen der Zahlenwelt.

| Stelle | Vorher | Jetzt | Grund |
|---|---|---|---|
| Rechnungsmarge gesamt | 4 510,01 = 75,17 % | 1 860,01 = 60,00 % | nur AR1/ER1 (Projekt P1) und AR4/ER2 (Bestellung): 3 100,01 − 1 240 |
| Anzahlen | – | 4 ohne EK, 1 ohne Umsatz | AR2, AR3, Gutschrift GS3, AR5; ER3 |
| Rechnungsmarge je Zeile | Umsatz − EK | nur mit Gegenstück | Rechenweg im Kommentar von `SOLLZEILEN` |
| EK-Schlüssel und Exportspalten | sieben | neun | zwei neue Anzahlen |
| Testdaten Monatsbericht | Rechnungen ohne Bezug | beide an derselben Bestellung | erhält den Leck-Prüfwert 888,89; 44,44 % kam dazu. Ohne Bezug: Prüfpunkt 52 |

Unverändert geprüft: Umsatz (6 000,01) und EK (1 490) bleiben vollständig.

## Änderungen am R-02-Querschnitt

- **Auswertungen:** Alle Parameter sind dort optional. Der Test bildet deshalb jede Kombination der Auswahl-Parameter aus dem
  Schema (Gruppe, Ebene, Umfang, Vergleich, Format json/csv/xlsx) mit je einem Id-Filter. Ein unbekannter Parameter ist ein Fund.
- **Beträge statt nur Namen:** Budget, Bestellung und Rechnung der fremden Firma und die Mischsummen dürfen nirgends stehen.
  Dazu eine Gegenprobe mit genauen Zahlen, dass die eigenen Datensätze enthalten sind.
- **Dateien:** Überschriften und Zellen werden gelesen. Der Name des fremden Lieferanten ist nur in der Lieferantenspalte bei
  `gruppe=lieferant` erlaubt.
- **Selbstprüfung** (Sondenlauf, gelöscht): Mit vollen Rechten melden dieselben Regeln 3 613 Funde, darunter in jeder
  Auswertung, die F-Daten enthält. Mit den beiden eingeschränkten Rechtelagen sind es 0.
  Die Zahl stammt aus der ersten Abnahme. Die Gegenprobe ist jetzt fest im Test: Mit vollen Rechten muss die Regel in jeder der
  sieben Auswertungen anschlagen.
- **Ampel (nachgezogen):** Ein überfälliges Projekt von F liegt jetzt bei einer Verkäuferperson. Damit erkennt auch der
  Querschnitt ein Leck in der Ampel, zusätzlich zu Prüfpunkt 21.

| Ausnahme | Erlaubt nur hier | Grundlage |
|---|---|---|
| `erwartete_marge`, `erwartete_marge_gewichtet` | Zeilen und Summen von `/auswertungen/forecast` und `/auswertungen/pipeline`, `forecast_lesen`; im Bericht `inhalt.forecast`, `inhalt.pipeline` | §15.2 |
| `lieferant` | `/auswertungen/umsatz-marge?gruppe=lieferant` mit genau `id`, `name`, `sichtbar: false` | §15.2, §14.13 E3 |
| `nur_sichtbare_firmen` | nur als Wahrheitswert | §15.2 |
| `inhalt.umsatz_marge` | Name des Berichtsabschnitts, kein Wert | Vertrag W8 |

`marge_pct` ist in den Auswertungen nicht ausgenommen.

## Befunde

**B-W2 – W-01, Ist-Soll: Zeilen ergeben nicht den Gesamtwert (niedrig) – behoben in `ca56a44` (§15.15), nachgeprüft: grün.** Text der
ersten Nachprüfung:
- Reproduktion: eine Ausgangsrechnung 100,01 am 1.10.2026, Provision TVK 50 % / TEA 50 % (je 50,005).
  `GET /auswertungen/ist-soll?gj=2026&ebene=verkaeufer` liefert `umsatz_rechnung` 50,01 + 50,01 = 100,02, `ebene=gesamt` 100,01.
  `umsatz-marge?gruppe=verkaeufer` zeigt für dieselben Personen 50,01 + 50,00. Gleich bei `ebene=team` mit zwei Teams und beim
  Vorjahreswert. Mit Ist-Basis „Rechnung“ betrifft es auch das Ist.
- Maßstab: Übereinstimmung der Auswertungen (§15.2, §15.3 „Σ Anteile = Rechnungsbetrag“). Der Vertrag sichert die exakte Summe
  ausdrücklich nur für `umsatz-marge` und die zwölf Monate zu, für diese Zeilen steht nichts fest.
- Vorschlag: Zeilen wie in `umsatz-marge` verteilen. Dann kann die Zeile um 1 Cent von der Einzelansicht der Person abweichen, so
  wie heute schon bei `umsatz-marge` mit und ohne Filter. Entscheidung architekt.

**B-W1 – W-02, Zeilen oder Summe um 1 Cent falsch (mittel) – behoben in `84a5a0f`, nachgeprüft: grün.** Text der ersten Abnahme:
- Betroffen: `GET /auswertungen/umsatz-marge`, wenn Rechnungen nach Provision auf Bruchteile von Cent aufgeteilt sind.
  Nachgewiesen mit Verkäufer-Filter und mit nur `auswertung.eigene`. Es geht immer um 1 Cent. Mittel, weil auch die Gesamtsumme
  falsch sein kann und dann `ist-soll` widerspricht.
- Reproduktion 1 (Zeile falsch): Projekt mit Provision TVK 60 % / TEA 40 %, Ausgangsrechnung 100,01; dazu TVK 3 000,00 ohne
  Aufteilung. `?gruppe=verkaeufer&gj=2026&benutzer_id=<TVK>` liefert `summe.umsatz_rechnung` 3060,01, die einzige Zeile 3060,00.
  Für TEA (40,004 + 2 200) steht 2240,01 in der Zeile bei Summe 2240,00. Ohne Filter stimmen beide Zeilen.
- Reproduktion 2 (Summe falsch): zwei Ausgangsrechnungen zu 100,03 im selben Projekt am 1.10.2024, Kunden KA und KB.
  `?gruppe=kunde&gj=2024&benutzer_id=<TEA>` liefert Zeilen 40,01 + 40,01, aber Summe **80,03**. Richtig ist 80,02
  (2 × 40,012 = 80,024); `ist-soll?gj=2024&benutzer_id=<TEA>` liefert 80,02.
- Maßstab: Vertrag, Ergänzungen Teil 1, „Rundung“: Σ Zeilen = `summe` gilt exakt.
- Ursache (nach dem Fund nachgesehen): `auswertung_dienst.py`, Aufruf `werte_ausgeben(rohe + [_roh(summe_b, summe_r)], …)`.
  Die Summe wird als weitere Zeile mitverteilt. Der größte Rest wird so über Zeilen **und** Summe ausgeglichen. `ek_rechnung`
  läuft durch dieselbe Verteilung.
- Vorschlag: Zeilen allein verteilen, die Summe getrennt runden.

## Hinweise (kein Befund)

- **H-W1 (P-09):** Mit nur `auswertung.eigene` und fremdem `benutzer` antwortet die Ampel mit der eigenen Zeile (200) statt 403.
  Im Vertrag (Teil 2) als Abweichung festgehalten; es wird nichts Fremdes sichtbar.
- **H-W2 (W-05):** „Verkaufsleitung“ gibt es nicht als Rollenvorlage. Sie bekommt den Bericht nur, wenn ihr `bericht.empfangen`
  und `auswertung.alle` je Person gegeben werden (Frage 8 an Samuel). Bis dahin geht der Bericht nur an die Geschäftsführung.
- **H-W3 (§15.13) und H-W4 (Einzahl):** gebaut in `4c42201`. §15.13 ist abgenommen (Prüfpunkte 38 bis 43). Für H-W4 gibt es
  keinen eigenen Abnahmetest.
- **H-W5 (Tests), behoben:** Die Belege im Querschnitt liegen jetzt an jedem Tag im laufenden Geschäftsjahr. Der Test
  `test_abnahme_r02_querschnitt_testdaten_an_jedem_tag_im_laufenden_geschaeftsjahr` prüft die Daten für Anfang Juli, Ende Juni
  und den Jahreswechsel.
- **H-W6 (T-06, offen):** Für Monatsberichte gibt es keine Löschfrist (Frage 51 an Samuel). Umsatz und Ampel je Verkäufer bleiben
  personenbezogen, auch nur mit Id und Kürzel. Bis zur Antwort ist das **nicht erfüllt**. Ebenfalls offen: Firmenname von
  Einzelunternehmern beim Anonymisieren (Frage 51), Kundennamen in schon verschickten Mails (Frage 52).
- **H-W7 (W-02, Frage 54):** Eine Rechnung der Gegenseite genügt. Fehlt eine von mehreren Lieferantenrechnungen, ist die Marge zu
  hoch, ohne dass eine Anzahl darauf hinweist. So in §15.14 festgehalten.
- **Startwerte:** Die Zahlen gelten für die Startwerte zu den Fragen 3, 4, 13, 41 und 45 bis 50. Andere Antworten von Samuel
  können Erwartungswerte ändern.

## Nicht geprüft

- Oberfläche: Auswertungen, Dashboard, Konzern-Kachel, Soll-Werte, Teams, Berichte; am PC und am Handy (T-01, T-04).
- Echter Mailserver und echter KI-Dienst; Qualität echter KI-Texte.
- Grenze von 10 000 Zeilen beim Export (`zu_viele_zeilen`), Laufzeit mit großen Datenmengen, echte importierte Daten.
- Migration 0010 (Up/Down): nur über die Entwicklertests im Gesamtlauf.

## Gelesen außerhalb von Vertrag und Anforderungen

- Signaturen und Namen zum Auslösen: `app/worker/jobs.py`, `mailversand.py`, `ki/test.py` (`BERICHT_EINGABEN`), `seed_test.py`,
  `app.openapi()`, Spalten der Tabellen.
- `app/auswertung_dienst.py` erst **nach** dem roten Test, um die Ursache von B-W1 zu nennen.
- Per SQL gesetzt, weil die API es nicht erlaubt: Eingangsdatum und Status von Leads, `phase_seit`, `erstellt_am`, Bestellung ohne
  Verkäufer (Altbestand), Mitbewerber, fehlende E-Mail-Adresse.

## Weitere Teständerung [A-08] [T-06]

`tests/conftest.py` setzt `angebot_oeffnung_verfolgen` jetzt für alle Tests auf den Startwert `false`. Betroffen war nur
`test_abnahme_a08_oeffnung_wird_gezaehlt`: Der Test prüft den Startwert und schaltet die Verfolgung selbst ein.

## Nachprüfung, Läufe

Zweite Nachprüfung, Backend-Stand `2c82eeb`: Dateien `u`, `f`, `m`, `q`, `k` und `test_abnahme_p08_p14_ablauf.py`, 95 Tests, alle
grün. Die volle Suite startet der orchestrator getrennt.

Erste Nachprüfung: Gezielt auf `ecocan_tester`, Backend-Stand `4c42201`: Dateien `u`, `f`, `m` 49 Tests, 47 grün, 2 rot (B-W2, je ein Fall für
Verkäufer und Team); `q` 7 grün. Die volle Suite startet der orchestrator getrennt.

## Gesamtlauf der ersten Abnahme

Ganze Backend-Suite auf `ecocan_tester`, Stand `bc4d902` (Backend-Code während des Laufs unverändert):

- **1056 Tests: 1055 grün, 1 rot**, 12:29 Minuten.
- Rot ist nur `test_abnahme_w02_befund_bw1_zeilen_ergeben_summe_auf_den_cent_auch_mit_filter` (B-W1). Der Test bleibt rot, bis der
  Fehler behoben ist.
- Danach nur noch geändert: der Stichtag im Test zu Prüfpunkt 24 (8. statt 2. November, damit er auch mit §15.13 gilt). Die
  Dateien `m` und `u` liefen damit erneut: 28 grün, 1 rot (B-W1). Danach kam Reproduktion 2 in den Test zu B-W1; `u` lief
  erneut: 20 grün, 1 rot (B-W1).
