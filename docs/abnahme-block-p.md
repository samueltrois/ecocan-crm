# Abnahme Block P (P-01 bis P-19)

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md`, Stand 22.12.2026.
Die Schnittstellen stammen aus `backend/API-VERTRAG.md` (Block P, Scheiben A–C) und dienen nur zum Ansprechen der API.
Startwerte und Auslegungen aus `docs/architektur.md` §4 und §11 wurden gegen den Wortlaut gehalten. Wo sie ihn
abschwächen, steht unten ein Befund.

**Gelesen außerhalb von Vertrag und Anforderungen.** Diese Dateien dienten nur zum Starten von Abläufen. Die Kriterien
stammen aus dem Wortlaut der Anforderungen.
- `backend/app/worker/jobs.py`: nur die Funktionssignaturen (`wiedervorlagen_benachrichtigen(stichtag)`,
  `fristen_erinnern(stichtag)`, `ki_abschlusschance_bewerten()`). Die Jobs laufen im Test direkt mit einem festen Stichtag.
- `backend/app/integrationen/m365.py`: die Klasse `TestKalender`, also das Dateiformat des JSON-Kalenders und die
  Simulationsmethoden `outlook_aendern` und `outlook_loeschen` (eine „Änderung in Outlook“). Dazu die Namen der
  Umgebungsvariablen in `app/config.py`.
- `backend/app/seed_test.py`: die Testnutzer und wer als Verkäufer gekennzeichnet ist (TVK, TEA).
- `backend/tests/test_p15_kalender.py`, Zeilen 1–60: nur das Muster der Kalender-Fixture.
- Per grep die Aufrufstellen der Jobs in den Entwicklertests `test_p08`, `test_p12`, `test_p15`, `test_p17`, `test_p18`,
  `test_p19`, `test_p_scheibe_c_luecken`. Dabei waren einzelne Erwartungswerte zu sehen, z. B. „8 Tage vorher → 0, 7 → 1“
  und „2 Tage → keine Warnung, 4 Tage → Warnung“.
- Per psql `\d einstellung` und die Zeilen von `aenderungsprotokoll` zu `einstellung`. Daher sucht der T-06-Test über
  `neu->>'schluessel'` (Hinweis H-1).

Die Unabhängigkeit bleibt gewahrt: Dieselben Werte (Erinnerung [7, 2], Warnfrist 3, Pflichtfelder) stehen in
`backend/API-VERTRAG.md` Scheibe B/C und in `docs/architektur.md` §11.2. Die Erwartungen der Tests stammen von dort und
aus dem Wortlaut. Die Fachlogik unter `backend/app` und die übrigen Entwicklertests wurden nicht gelesen.

**Rahmen der Tests**
- Ort: `backend/tests/abnahme/`, nur erfundene Daten. Jeder Testname enthält die Kennung.
- Ausführung: `cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests/abnahme -q`.
  Das Schema wird je Lauf neu aus `alembic upgrade head` aufgebaut.
- Ergebnis Block P: **41 Tests, alle grün.** Dazu ist der angepasste K-12-Test grün.
- Nachprüfung B-1 (22.12.2026): Migration 0004 (Commit `445a008`) setzt den Startwert der Warnfrist auf 0. Der Test
  `…p08_warnung_am_ersten_tag_mit_ausgeliefertem_startwert` ersetzt den bisherigen Befund-Test und ist grün.
- Ergebnis gesamt `tests/abnahme` (alembic head 0004): 129 grün, 1 rot. Rot ist K-06 (Konzernumsatz, folgt mit W-02).
- Gesamtlauf `backend/tests` (eigene Datenbank, alembic head 0004, Nachprüfung B-1): 529 grün, 1 rot (dasselbe K-06).

Abkürzungen der Testdateien:
- `a` = `test_abnahme_p01_p07_projekte.py`
- `b` = `test_abnahme_p08_p14_ablauf.py`
- `c` = `test_abnahme_p15_p19_prio2.py`

## Ergebnis je Kennung

| Kennung | Gesamt | Bemerkung |
|---|---|---|
| P-01 | grün | Die Rollenliste ist über `felder.verwalten` erweiterbar, sonst per Vorschlag und Freigabe (R-03) |
| P-02 | grün | Hinweis H-2 |
| P-03 | grün | – |
| P-04 | grün | – |
| P-05 | grün | – |
| P-06 | API grün, Prüfschritt Frontend offen | Berechnung geprüft. Die getrennte Anzeige im Browser ist noch nicht geprüft |
| P-07 | grün | – |
| P-08 | grün | B-1 behoben: Mit dem ausgelieferten Startwert 0 warnt das System die Geschäftsführung am 1. überfälligen Tag. Die Warnfrist bleibt einstellbar |
| P-09 | grün | Anzeige der Ampel ist ein Prüfschritt im Frontend |
| P-10 | grün, **mit Befund B-2** | Zuordnung zum Verkäufer bei Projekten ohne Verantwortlichen offen, Frage 18 |
| P-11 | grün | – |
| P-12 | grün | Die farbige Anzeige ist ein Prüfschritt im Frontend |
| P-13 | API grün, Prüfschritt Frontend offen | „Foto aufnehmen“ mit der Kamera am Handy ist noch nicht geprüft |
| P-14 | grün | – |
| P-15 | **im Testmodus nachgewiesen**, Befund B-3 | Kein echtes Outlook (Graph antwortet 503). Neue Termine aus Outlook kommen nicht ins CRM |
| P-16 | **im Testmodus nachgewiesen** | Ohne CO₂-Standardfaktor gibt es keine CO₂-Zahl (Frage 19, fehlende Daten) |
| P-17 | **im Testmodus nachgewiesen** | Fristerinnerung über den Job mit festem Stichtag |
| P-18 | **teilweise** (im Testmodus) | Reklamationen und Garantiefälle grün. Der Garantieablauf je Lieferung ist erst mit Block B prüfbar |
| P-19 | **im Testmodus nachgewiesen** | Testadapter der KI. Echte KI erst mit Zugangsdaten (503 geprüft) |
| R-02 (Block P) | grün | Projektsicht ohne `firma.lesen_alle`, Provision macht ein Projekt sichtbar, ohne `preise.ek_sehen` keine Lieferantenrechnungen |
| T-06 (Block P) | grün, Hinweis H-1 | Projektänderung, gelöschte Ausschreibung und Aufgabe, Bestätigung einer Einstellung, aus Outlook übernommene Änderung |
| K-12 | **grün** (vorher rot) | Test an die Pflichtfelder aus P-03/P-08 angepasst, Begründung unten |

## Kriterien und Tests

| Kennung | Kriterium (aus dem Wortlaut) | Test | Ergebnis | Bemerkung |
|---|---|---|---|---|
| P-01 | Rollen Auftraggeber, Architekt, Planer, Elektriker, Lieferant vorhanden; je eine Firma in jeder Rolle beteiligt, gespeichert und gelesen | a `test_abnahme_p01_beteiligte_mit_allen_rollen` | grün | |
| P-01 | Eine Firma in mehreren Rollen möglich; gleiche Firma+Rolle doppelt und unbekannte Rolle abgelehnt; Fehler lässt alten Stand unverändert | a `test_abnahme_p01_firma_mehrere_rollen_aber_keine_doppelte_rolle` | grün | |
| P-01 | Rollenliste erweiterbar: ohne `felder.verwalten` kein direktes Anlegen (403), mit dem Recht anlegen und sofort nutzen, gleicher Name nicht doppelt (409); Vorschlag des Verkäufers → Freigabe → Rolle nutzbar (R-03) | a `test_abnahme_p01_rollenliste_erweiterbar` | grün | |
| P-02 | Firma zeigt alle Projekte mit Rolle und Phase, auch abgeschlossene und mehrere Rollen im selben Projekt; unbeteiligte Firma zeigt keine; Projektliste nach Firma filterbar | a `test_abnahme_p02_firma_zeigt_projekte_mit_rolle` | grün | H-2 |
| P-03 | Genau die 8 Phasen in der genannten Reihenfolge und Bezeichnung | a `test_abnahme_p03_alle_phasen_in_reihenfolge` | grün | |
| P-03 | Wechsel durch alle Phasen, `phase_seit` gesetzt; Verloren (mit Grund); Filter nach Phase und offen/geschlossen | a `test_abnahme_p03_phasenwechsel_durch_alle_phasen` | grün | |
| P-03 | Phase ist Pflicht, unbekannte Phase abgelehnt, Phase nicht leer setzbar; Nummer vergibt das System | a `test_abnahme_p03_phase_pflicht_und_nur_bekannte` | grün | |
| P-04 | Vermerk „direkt“ / „über Elektriker“ speicher- und änderbar, andere Werte abgelehnt; der fakturierende Elektriker als Rechnungsempfänger (höchstens einer), in der Firma markiert | a `test_abnahme_p04_vermerk_direkt_oder_ueber_elektriker` | grün | |
| P-05 | Budgetpreis, Wahrscheinlichkeit %, Marge %, Vergabemonat (auf Monat), Umsetzungszeitraum speicher- und änderbar | a `test_abnahme_p05_forecast_felder` | grün | |
| P-05 | Ungültige Werte abgelehnt (Wahrscheinlichkeit außerhalb 0–100, negatives Budget, Marge 150 %, Ende vor Beginn); Grenzwerte 0 und 100 erlaubt | a `test_abnahme_p05_forecast_ungueltige_werte_abgelehnt` | grün | |
| P-06 | Gewichteter Umsatz = Budget × Wahrscheinlichkeit; erwartete Marge getrennt davon (eigene Felder, ändern sich unabhängig); gleiche Werte in Liste und Detail; ohne Budget keine erfundenen Werte | a `test_abnahme_p06_gewichteter_umsatz_und_marge_getrennt` | grün | Anzeige im Browser = Prüfschritt Frontend |
| P-07 | Verloren ohne Grund abgelehnt; nur Grund reicht (Mitbewerber, Vergabepreis „wenn bekannt“); jeder Grund der Liste speicherbar | a `test_abnahme_p07_verlust_braucht_grund` | grün | |
| P-07 | Verlust mit Grund, Mitbewerber, Vergabepreis und Bemerkung (Bemerkung im Projektverlauf) | a `test_abnahme_p07_verlust_mit_mitbewerber_und_vergabepreis` | grün | |
| P-07 | Neuer Mitbewerber aus zwei Projekten: eine Freigabe, nach Freigabe ein Wert, in beiden Projekten eingetragen | a `test_abnahme_p07_neuer_mitbewerber_ohne_doppeleintrag` | grün | |
| P-08 | Wiedervorlage Pflicht in allen 6 offenen Phasen (Anlage, Entfernen, Phasenwechsel, Wiedereröffnung); Verantwortlicher Pflicht; geschlossene ohne | b `test_abnahme_p08_pflicht_wiedervorlage_je_offenem_projekt` | grün | |
| P-08 | Tägliche Liste je Verkäufer: nur eigene, nur fällige (bis heute), überfällige zuerst mit Tagen und Notiz, geschlossene nicht; Vorschau; Verschieben erledigt | b `test_abnahme_p08_taegliche_liste_je_verkaeufer` | grün | |
| P-08 | Warnung an die Geschäftsführung bei Überfälligkeit (Warnfrist 0): GF bekommt genau eine Warnung mit Projektbezug, Verkauf und Innendienst nicht, zweiter Lauf ohne Doppelte; Verkäufer bekommt Hinweis „fällig“ | b `test_abnahme_p08_warnung_an_geschaeftsfuehrung_bei_ueberfaelligkeit` | grün | Warnfrist per Einstellung auf 0 |
| P-08 | Auslieferungszustand ohne Änderung der Einstellung (Startwert 0): Warnung an die GF am 1. überfälligen Tag, keine bei heute fälliger Wiedervorlage, keine an Verkauf; einstellbar (3 → erst ab dem 4. Tag) | b `test_abnahme_p08_warnung_am_ersten_tag_mit_ausgeliefertem_startwert` | grün | B-1 behoben (Migration 0004) |
| P-09 | Je Verkäufer Anzahl und Volumen (Pipeline und offen), Zahl überfälliger Wiedervorlagen; rot genau ab der eingestellten Zahl (2 → rot); Überfällige aus Auftrag/Lieferung zählen; Verkäufer sieht nur eigene Zeile | b `test_abnahme_p09_pipeline_ampel_je_verkaeufer` | grün | |
| P-09 | Schwelle nur mit `einstellungen.verwalten` änderbar (Verkauf 403), ungültige Werte (0, Text) abgelehnt | b `test_abnahme_p09_schwelle_nur_mit_recht_und_gueltig` | grün | |
| P-10 | Kundenrechnungen (mit Gutschrift) minus Lieferantenrechnungen (zwei Lieferanten) = Materialmarge, 100 % beim verantwortlichen Verkäufer; doppelte Rechnung 409; Betrag 0 abgelehnt | b `test_abnahme_p10_nachkalkulation_materialmarge_beim_verkaeufer` | grün | **Befund B-2** |
| P-10, R-02 | Ohne `preise.ek_sehen`: keine Lieferantenrechnungen (Liste, Detail 404), keine Marge, kein EK-Betrag in der Antwort | b `test_abnahme_p10_r02_ohne_ek_recht_keine_lieferantenrechnungen` | grün | |
| P-11 | Zwei Verkäufer und ein Partner mit 50/20/30 %, Marge danach aufgeteilt; Summe ≠ 100 abgelehnt ohne Speichern; doppelte Person abgelehnt; Verkäufer legt eigene Provision nicht fest | b `test_abnahme_p11_mehrere_verkaeufer_und_partner_mit_aufteilung` | grün | |
| P-11, R-02 | Ohne `firma.lesen_alle` ist ein fremdes Projekt unsichtbar (Detail 404, Liste, Firma, Wiedervorlagen); mit Provision wird es samt Firma sichtbar | b `test_abnahme_p11_r02_provision_macht_projekt_sichtbar` | grün | |
| P-12 | Ausschreibung mit Abgabefrist (Datum und Uhrzeit); Erinnerung an den Verantwortlichen 7 und 2 Tage vorher, nicht früher, nicht doppelt, mit Projektbezug; nach Abgabe keine Erinnerung | b `test_abnahme_p12_ausschreibung_mit_abgabefrist_und_erinnerung` | grün | Job mit festem Stichtag |
| P-12 | Abgelaufene Frist erkennbar (`frist_abgelaufen`, negative Tage); Standard-Erinnerung gesetzt | b `test_abnahme_p12_frist_abgelaufen_erkennbar` | grün | Farbe = Prüfschritt Frontend |
| P-13 | Pläne, Lichtberechnungen, Fotos, Datenblätter je Projekt ablegen; Liste nur beim Projekt; Download unverändert; keine Doppelablage; ohne Sicht 404, ohne Recht kein Ablegen | b `test_abnahme_p13_dokumente_je_projekt` | grün | Kamera am Handy = Prüfschritt Frontend |
| P-14 | Aufgaben und Termine je Projekt und je Firma (ohne Projekt); Filter Projekt, Firma, Art, offen; überfällig erkennbar; erledigen und wieder öffnen; Bezug und Beginn Pflicht; Aufgabe für andere Person | b `test_abnahme_p14_aufgaben_und_termine_je_projekt_und_firma` | grün | |
| T-06 | Projektänderung mit Person, gelöschte Ausschreibung und Aufgabe mit altem Stand, Bestätigung einer Einstellung im Änderungsprotokoll | b `test_abnahme_t06_block_p_aenderungen_im_protokoll` | grün | H-1 |
| P-15 | CRM → Outlook: Termin (Beginn, Ort) und Aufgabe (ganztägig) angelegt; zweiter Abgleich ohne Doppelte; Änderung im CRM wird übertragen; Löschen im CRM löscht in Outlook | c `test_abnahme_p15_kalenderabgleich_crm_nach_outlook` | grün (Testmodus) | |
| P-15 | Outlook → CRM: Änderung in Outlook übernommen und protokolliert; in Outlook gelöscht → Aufgabe bleibt, Hinweis | c `test_abnahme_p15_kalenderabgleich_outlook_nach_crm` | grün (Testmodus) | |
| P-15 | Konflikt: jüngere Änderung gewinnt, Hinweis an Verantwortlichen | c `test_abnahme_p15_konflikt_juengere_aenderung_gewinnt` | grün (Testmodus) | |
| P-15 | Echte Anbindung konfigurierbar: `graph` → 503 `m365_nicht_konfiguriert`, Adapterstatus „nicht bereit“ | c `test_abnahme_p15_outlook_echt_nicht_konfiguriert` | grün | echtes Outlook nur mit Zugangsdaten |
| P-16 | Energie-Einsparung kWh = alt − neu, CO₂ = kWh × Faktor; ohne Faktor keine CO₂-Zahl; Standardfaktor nur wenn festgelegt, nicht rückwirkend | c `test_abnahme_p16_energie_und_co2_einsparung_je_projekt` | grün | Faktor ist eine Testannahme (200/250 g/kWh) |
| P-16 | Referenzliste auf Knopfdruck: nur abgeschlossene, freigegebene Projekte, Auftraggeber und Ort, „Faktor fehlt“, Summen; Excel und PDF als Download; nur sichtbare Projekte (R-02) | c `test_abnahme_p16_referenzliste_auf_knopfdruck` | grün | Knopf = Prüfschritt Frontend |
| P-17 | Förderung je Projekt mit Antrags- und Nachweisfrist; aktive Frist je Status; Erinnerung an den Verantwortlichen 7/2 Tage vorher, nicht doppelt; abgelehnt → keine Frist; unbekanntes Programm abgelehnt | c `test_abnahme_p17_foerderungen_je_projekt_mit_fristen` | grün (Testmodus) | Job mit festem Stichtag |
| P-18 | Reklamation und Garantiefall (mit Lieferant) anlegen, filtern, Foto anhängen, erledigen | c `test_abnahme_p18_reklamationen_und_garantiefaelle` | grün | |
| P-18 | Garantieablauf je Lieferung: Lieferung referenzierbar, unbekannte abgelehnt; Garantie-Standard 24 Monate hinterlegt | c `test_abnahme_p18_garantieablauf_je_lieferung_teilweise` | grün (teilweise) | Ablauf und Erinnerung erst mit Block B prüfbar |
| P-19 | KI-Bewertung auf Knopfdruck (0–100 %, Begründung, Zeitpunkt), Schätzung des Verkäufers und Forecast bleiben unverändert, beide nebeneinander; ohne Recht nicht auslösbar | c `test_abnahme_p19_ki_bewertung_zusaetzlich_zur_schaetzung` | grün (Testmodus) | |
| P-19 | Nachts: nur Pipeline-Projekte, unveränderte nicht erneut, geänderte neu; abschaltbar | c `test_abnahme_p19_naechtliche_bewertung_nur_bei_aenderung` | grün (Testmodus) | |
| P-19 | KI-Dienst konfigurierbar: `ollama` ohne URL → 503, nichts gespeichert | c `test_abnahme_p19_ki_dienst_nicht_konfiguriert` | grün | echte KI nur mit Zugangsdaten |
| K-12 | Lead-Quelle je Projekt: alle 5 Quellen, Änderung, Filter, unbekannte abgelehnt, Übernahme aus dem Lead | `test_abnahme_k05_k13_kontakte.py::test_abnahme_k12_lead_quelle_je_projekt` | grün | siehe unten |

**Prüfpunkte:** 41 Kriterienzeilen in Block P (je Zeile ein Test, der jeden Teil des Kriteriums prüft) plus 1 angepasster
Test für K-12.

## Befunde (Auslegungen, die den Wortlaut abschwächen)

**B-1 – P-08, Warnung erst ab dem 4. Tag (Startwert §11.2). BEHOBEN am 22.12.2026.**
- Behebung: Migration 0004 (Commit `445a008`) setzt den unbestätigten Startwert von 3 auf 0.
- Nachprüfung: `test_abnahme_p08_warnung_am_ersten_tag_mit_ausgeliefertem_startwert` ist grün. Mit dem ausgelieferten
  Startwert warnt das System am 1. überfälligen Tag, die Warnfrist bleibt einstellbar. P-08 ist grün.
- Ob Samuel den Startwert 0 bestätigt (Frage 6), entscheidet nur noch über die Einstellung. Die Anforderung hängt nicht mehr davon ab.
- Ursprünglicher Befund:
- Wortlaut: „Warnung an die Geschäftsführung bei Überfälligkeit“.
- Startwert: `wiedervorlage_warnung_tage = 3`. Damit warnt das System erst, wenn eine Wiedervorlage mehr als 3 Tage überfällig ist.
- Der Test `…p08_warnung_im_startwert_erst_ab_dem_vierten_tag` zeigt das: Bei 1 Tag Überfälligkeit kommt keine Warnung, bei 4 Tagen schon.
- Mit dem Wert `0` gilt der Wortlaut (Test grün).
- Der Startwert ist als „unbestätigt“ markiert. **Entscheidung Samuel (Frage 6):** Wert 3 bestätigen (Wochenende überbrücken) oder 0 setzen.
- Bis dahin ist P-08 nur mit eingestellter Warnfrist 0 wörtlich erfüllt. `ABNAHME.md` darf P-08 vorher nicht als erfüllt führen.
- Stelle: Job `wiedervorlagen` (`app.worker.jobs.wiedervorlagen_benachrichtigen`), Einstellung über
  `GET/PATCH /api/v1/einstellungen/wiedervorlage_warnung_tage`, `docs/architektur.md` §11.2; Test in Datei `b`.

**B-2 – P-10, Zuordnung zum Verkäufer nicht in jedem Fall (§11.6, §11.9, Frage 18).**
- Wortlaut: „…ergibt die Materialmarge, zugeordnet zum Verkäufer“.
- Ohne Provisionszeilen geht die Marge zu 100 % an den Verantwortlichen. Das ist geprüft und grün.
- Fall 1: Ein geschlossenes Projekt ohne Verantwortlichen und ohne Provision wird keinem Verkäufer zugeordnet (Auswertung „nicht zugeordnet“).
- Fall 2: Der Verkauf kann den Verantwortlichen mit `projekt.bearbeiten` ändern und damit die Zuordnung der Marge, ohne `provision.bearbeiten`.
- Beides steht als offene Frage 18 bei Samuel.
- Fall 2 ist nicht per Test belegt. Fall 1 stammt aus §11.6 und ist ebenfalls nicht per Test belegt. Der geprüfte Regelfall (Verantwortlicher vorhanden) erfüllt den Wortlaut.
- Stelle: `GET /api/v1/projekte/{id}/nachkalkulation`, `PATCH /api/v1/projekte/{id}` (`verantwortlich_id` mit
  `projekt.bearbeiten`), `docs/architektur.md` §11.6 und §11.9.

**B-3 – P-15, Abgleich nur teilweise in beide Richtungen (§11.7, Frage 20).**
- Wortlaut: „Abgleich der Aufgaben und Termine mit dem Outlook-Kalender“.
- Änderungen und Löschungen laufen in beide Richtungen (geprüft).
- Termine, die **nur in Outlook** entstehen, kommen nicht ins CRM.
- Aufgaben ohne Fälligkeitsdatum werden nicht abgeglichen.
- Personen ohne Outlook-Verbindung werden nicht abgeglichen.
- Begründet (kein Bezug zu Firma oder Projekt), aber enger als der Wortlaut. **Entscheidung Samuel (Frage 20).**
- Stelle: `POST /api/v1/integrationen/outlook/kalender/abgleichen` und Job `outlook_abgleich`, `docs/architektur.md` §11.7.

**B-4 – P-18 teilweise (§11.5).**
- Der Garantieablauf je Lieferung (Ablaufdatum, Erinnerung vor Ablauf) ist erst mit Block B prüfbar (Lieferungen).
- `ABNAHME.md` darf P-18 erst danach als erfüllt führen.
- Stelle: `POST /api/v1/reklamationen` mit `lieferung_id` (heute nur 422 `lieferung_unbekannt`), Job `fristen`
  (Garantie vorbereitet), `docs/architektur.md` §11.5.

Keine Fehler im Sinne eines roten Tests gefunden.

## Hinweise (kein Befund gegen eine Anforderung)

- **H-1 (T-06):**
  - `einstellung` hat einen Textschlüssel. Im `aenderungsprotokoll` bleibt `datensatz_id` daher leer.
  - Wer, was und wann steht vollständig in `alt`/`neu` (mit `schluessel`) und in `benutzer_id`.
  - Die Suche „Verlauf eines Datensatzes“ muss bei Einstellungen über `neu->>'schluessel'` gehen. Prüfen, ob die spätere Auskunftsfunktion (T-06) das berücksichtigt.
- **H-2 (P-02 „beteiligt war“):**
  - `PUT /projekte/{id}/beteiligte` ersetzt die Liste. Wird eine Firma aus einem Projekt entfernt, verschwindet sie aus „Projekte der Firma“ und bleibt nur im Änderungsprotokoll.
  - Abgeschlossene Projekte bleiben sichtbar (geprüft).
  - Ob eine frühere, entfernte Beteiligung in der Firma sichtbar bleiben soll, ist nicht geregelt. Bei Bedarf Frage an Samuel.
- **H-3 (P-15):**
  - Mit `M365_ADAPTER=graph` antwortet `POST …/kalender/abgleichen` für eine nicht verbundene Person zuerst 409 `nicht_verbunden`.
  - Für eine verbundene Person antwortet er 503. `POST /integrationen/outlook/verbinden` liefert 503.
  - Das passt zum Vertrag, ist aber für die Fehlersuche gut zu wissen.
- **H-4 (P-16):**
  - Der CO₂-Standardfaktor ist leer (Frage 19). Bis Samuel einen Faktor festlegt, zeigt die Referenzliste „Faktor fehlt“ bei allen Projekten ohne eigenen Faktor.
- **H-5 (P-17):**
  - Die Liste `foerderprogramm` enthält nur „sonstiges“. Echte Programme fehlen als Daten und kommen über die Verwaltung (R-03).

## K-12: Anpassung des Abnahmetests

`test_abnahme_k12_lead_quelle_je_projekt` war rot (422 `phase` fehlt).
- Der Test legte ein Projekt nur mit Name, Lead-Quelle und Firma an.
- Das ist kein Fehler der Software: P-03 legt die Phase eines Projekts fest.
- P-08 verlangt eine Pflicht-Wiedervorlage je offenem Projekt in einer Liste je Verkäufer, also auch einen Verantwortlichen.
- Der Test sendet deshalb jetzt `phase: anfrage`, `verantwortlich_id` und `wiedervorlage_am` mit.

K-12 ist nicht abgeschwächt, sondern breiter geprüft als vorher:
- alle 5 Quellen je Projekt
- Änderung
- Filter `lead_quelle`
- Ablehnung einer unbekannten Quelle
- Übernahme der Quelle bei der Umwandlung eines Leads in ein Projekt

Ergebnis: **grün**. `docs/abnahme-block-k.md` ist nachgetragen.

## Nur mit echter Anbindung prüfbar (fehlende Zugangsdaten und Daten)

| Kennung | Dienst / Daten | Was fehlt |
|---|---|---|
| P-15 | Microsoft 365 / Outlook-Kalender (Graph) | App-Registrierung (Tenant-ID, Client-ID, Secret), Kalenderrechte je Postfach; Entscheidung Frage 20 |
| P-19 | KI-Dienst (Ollama lokal oder Anthropic) | Entscheidung (STATUS Frage 8), URL/Modell bzw. API-Key; Qualität der Einschätzung nur mit echter KI prüfbar |
| P-16 | CO₂-Standardfaktor | Wert in g/kWh (Frage 19) |
| P-17 | Förderprogramme | echte Programmnamen (Verwaltung, R-03) |
| P-18 | Lieferungen (Block B) | Garantieablauf je Lieferung |

## Prüfschritte Frontend (T-01, macht der orchestrator im Browser)

- P-06: gewichteter Umsatz, erwartete Marge und gewichtete Marge getrennt beschriftet, KI-Schätzung daneben gekennzeichnet (P-19).
- P-08: „Meine Wiedervorlagen & Aufgaben“ am Handy, überfällige rot und zuerst, Verschieben mit Datum und Notiz.
- P-09: Ampel je Verkäufer auf der Seite Auswertungen. Unbestätigte Startwerte sind in den Einstellungen markiert.
- P-12: Frist bald bzw. abgelaufen farbig.
- P-13: „Foto aufnehmen“ mit der Kamera am Handy.
- P-16: Knopf „Referenzliste“ (Excel/PDF).
- P-02: Tab „Projekte“ in der Firma, „Projekt anlegen“ wählt die Firma vor.

## Prüfung der Oberfläche im Browser (orchestrator, 22.12.2026)

Echtes Backend (Stand Migration 0004), Vite-Frontend, erfundene Projekte P-2627-001 bis -003. Angemeldet als Innendienst (TID).

| Kennung | Ansicht / Ablauf | Ergebnis |
|---|---|---|
| T-01, P-03 | Projektliste in Handy-Größe (375 px), Karten mit Phasenauswahl | ok; Befund: Etiketten (Kürzel, Phase) abgeschnitten → behoben (1c39adc), bei 375 px nachgeprüft |
| P-03, P-07 | Phase „Anfrage“ → „Verloren“ am Handy: Pflichtdialog mit Verlustgrund, neuer Mitbewerber als Vorschlag („wird erst nach der Freigabe eingetragen“), gespeichert | ok |
| P-08, T-01 | Wiedervorlagen am Handy, Liste von TVK: überfällige rot („2 Tage überfällig“), heute fällig, Verschieben, Zum Projekt | ok |
| P-06, P-05 | Projekt-Detail: 120.000 € / 40 % / 25 % → gewichteter Umsatz 48.000 €, erwartete Marge 30.000 €, gewichtet 12.000 € | ok, Werte nachgerechnet |
| P-19 | „KI neu bewerten“: KI 35 % mit Begründung und Zeitpunkt, Verkäufer-Schätzung 40 % unverändert | ok (Testmodus) |
| P-01, P-04 | Beteiligte bearbeiten: Elektriker hinzugefügt, als Rechnungsempfänger markiert | ok; Befund: veralteter Hinweis „Neue Rollen legt die Verwaltung an“ neben „Neuer Wert …“ → behoben (686d2bf) |
| P-02 | Firma „Elektro Beispiel OG“, Tab Projekte: Projekt mit Rolle Elektriker, Phase, Rechnungsempfänger | ok |
| P-10 | Kundenrechnung erfasst (Kunde = Rechnungsempfänger vorbelegt), Nachkalkulation 50.000 € mit Hinweis „100 % an den Verantwortlichen“ | ok |
| P-09 | Auswertungen: TID ohne Verkäuferzeile („Keine Verkäufer mit offenen Projekten“), über die API TGF alle, TVK nur eigene Zeile | ok (nach Rechten) |
| T-03 | Testmodus-Band auf jeder Seite, „9 Anbindungen“ | ok |
| T-04 | Phasenauswahl auf den Karten: zugänglicher Name | kein Fehler: `aria-label` „Phase von <Projektname>“ war gesetzt, das Prüfwerkzeug zeigte nur den Wert; im Projekt-Detail vereinheitlicht (8f57a16) |

Nicht im Browser geprüft (nur Tests): Provisionen bearbeiten, Lieferantenrechnungen, Ausschreibungen, Förderungen, Reklamationen, Dokument-Upload mit Kamera, Outlook-Abgleich, Referenzliste-Download, Freigabe des Mitbewerber-Vorschlags.
