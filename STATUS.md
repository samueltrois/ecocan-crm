# STATUS – EcoCan CRM

Stand: 25.12.2026 · Aktuelle Phase: **4 (Kernfunktionen) – Blöcke K, P, A, B, R und W gebaut · Block Z offen**

## Erledigt

- **Phase 0 – Einrichten**
  - Git-Repository, Ordnerstruktur, `.gitignore` (schützt `daten/` und `ergebnis_*.jsonl`)
  - Agenten-Dateien in `.claude/agents/`: analyst, architekt, backend, frontend, import, integration, tester, doku
  - `CLAUDE.md` (Rolle und Regeln des orchestrators)
  - `ANFORDERUNGEN.md` (wörtliche Kopie von Abschnitt 5, 63 Kennungen geprüft)
  - `PLAN.md`, `STATUS.md`
- **Phase 1 – Datenanalyse, Liste 1**
  - `docs/datenanalyse.md` für Liste 1 (Kunden- und Projektliste) auf Basis der harmonisierten jsonl (51 Zeilen): Feldzuordnung, fehlende Felder, nicht zuordenbare Inhalte, Statuswerte, Auffälligkeiten, 8 Fragen.
  - **Freigegeben von Samuel am 21.12.2026.**
- **Phase 2 – Architektur (Entwurf)**
  - `docs/architektur.md`: Technikentscheidungen, Integrations-Adapter, Datenmodell, Rechtemodell, API-Übersicht, Ansichten, Hintergrundjobs, Abdeckungsmatrix (alle 63 Kennungen geprüft), 14 offene Punkte
  - `backend/schema.sql`: PostgreSQL-16-DDL. Syntax mit dem PostgreSQL-Parser geprüft (243 Anweisungen). Ausführung gegen eine echte Datenbank steht noch aus (erst in Phase 3 möglich, Docker fehlt).
  - **Freigegeben von Samuel am 21.12.2026.**
- **Phase 3 – Grundgerüst**
  - Backend (`backend/`): FastAPI, Alembic-Migration 0001 aus `schema.sql`, Anmeldung (Argon2, Sitzungs-Cookie, persönliche Token als Hash), Rechte aus Rollenvorlage + Abweichung je Person, Benutzerverwaltung, Änderungsprotokoll per Trigger, Worker mit Backup-Job (+ 9 Platzhalter-Jobs), MCP-Gerüst. **42 Tests grün** [R-01] [R-02] [R-03] [T-02] [T-03] [T-05] [T-06] [T-08].
  - Frontend (`frontend/`): React/Vite-PWA, Deutsch in `de.json`, Anmeldung, Navigation nach Rechten (Handy unten, PC Seitenleiste), Knopf „Sprachnotiz“, 21 leere Ansichten. **51 Tests grün** [R-01] [T-01] [T-04] [K-21].
  - `docker-compose.yml` (db, api, worker, mcp, web), `.env.example`, `scripts/backup.sh`, `scripts/restore.sh`, `scripts/dev-db.sh`.
  - Zusammenspiel im Browser geprüft (Handy-Größe): Anmeldung als Test-Verkäufer, Startseite „Heute anrufen“, Verwaltung gesperrt.
  - **Nicht geprüft:** `docker compose up` und die Docker-Images (Docker fehlt). PostgreSQL 16 für Entwicklung/Tests per Homebrew installiert (`scripts/dev-db.sh`).
  - Hinweis: Diese Kennungen sind damit nur im Grundgerüst umgesetzt; die Abnahme je Kennung erfolgt in Phase 7.

- **Phase 4, Block K (Kunden und Kontakte)**
  - Gebaut: K-01 bis K-21 im Backend (REST-API, Vertrag in `backend/API-VERTRAG.md`) und in der Oberfläche. Dazu der MCP-Server mit 11 Werkzeugen [T-08] und die Migration 0002 (Änderungsprotokoll für 7 weitere Tabellen [T-06], doppelt eintreffende Website-Anfragen ergeben nur einen Lead [K-20], Herkunft jedes Anrufs [K-17]).
  - Tests: Backend 271 grün. Frontend 200 grün, Lint und Build sauber. Unabhängige Abnahme durch den tester mit 89 Prüfpunkten: 87 grün, 2 rot (`docs/abnahme-block-k.md`).
  - Im Browser in Handy-Größe geprüft:
    - „Heute anrufen“ zeigt Angebote zuerst.
    - Die Sprachnotiz mit dem Beispielsatz aus K-21 erzeugt Entwurf → Bestätigung → Notiz, Ansprechpartner-Freigabe, Lead „Kundentipp“ und nächsten Kontakt. Die Gesundheitsangabe wird entfernt.
    - Karte mit Fähnchen nach dem Geokodieren.
    - Ähnliche Firmen erscheinen beim Tippen, eine Neuanlage braucht dann die Bestätigung.
    - Ein Verkäufer sieht „Firma vorschlagen“ statt „Firma anlegen“.
  - **Noch nicht erfüllt:** K-06 Konzernumsatz (kommt mit W-02) und K-12 Lead-Quelle je Projekt (kommt mit Block P). Beide Abnahmetests sind absichtlich rot.
  - **Nur im Testmodus nachgewiesen:** K-14 bis K-20 und die echte Spracherkennung und KI für K-15/K-21. Die echten Anbindungen kommen in Phase 6 und brauchen Zugangsdaten.
  - Nachtrag Block P: K-12 ist jetzt grün (Lead-Quelle und Tippgeber je Projekt, Abnahmetest mit den Pflichtfeldern aus P-03/P-08).

- **Phase 4, Block P (Projekte)**
  - Gebaut: P-01 bis P-19 im Backend (Vertrag `backend/API-VERTRAG.md`, Block P Scheiben A–C) und in der Oberfläche. Migrationen 0003 (Projektnummer `P-JJJJ-NNN`, Startwerte, Verlustgründe, Rechte `rechnung.bearbeiten`/`provision.bearbeiten`, Sichten Ampel/Nachkalkulation) und 0004 (Outlook-Abgleich ohne Merker, lückenloses Nachholen von Löschungen, einstellbare Vorläufe, Warnfrist 0). Architektur `docs/architektur.md` §11.
  - Dazu: `GET /system/adapter` und ein Testmodus-Band auf jeder Seite (Risiko aus Block K behoben), neue Auswahlwerte per Vorschlag mit Freigabe [R-03], MCP-Werkzeuge `projekt_suchen`, `meine_wiedervorlagen`, `projekt_details` [T-08].
  - Tests: Backend gesamt 529 grün, 1 rot (K-06, absichtlich bis W-02). Frontend 339 grün, Lint und Build sauber. Unabhängige Abnahme durch den tester: 41 Prüfpunkte für Block P, alle grün (`docs/abnahme-block-p.md`); Befund B-1 (Warnung erst ab Tag 4) durch Startwert 0 behoben.
  - Im Browser geprüft (Handy und PC, echtes Backend, erfundene Projekte): Projektliste am Handy, Wechsel auf „Verloren“ mit Pflichtdialog und Mitbewerber-Vorschlag, Wiedervorlagen mit überfälligen Einträgen in Rot, Forecast (gewichteter Umsatz 48.000 €, erwartete Marge 30.000 €, gewichtet 12.000 € bei 120.000 € / 40 % / 25 %), KI-Schätzung neben der Verkäufer-Schätzung, Beteiligte mit Elektriker als Rechnungsempfänger, „Projekte“ in der Firma, Kundenrechnung und Nachkalkulation, Pipeline-Ampel je Rolle (über die API), Testmodus-Band.
  - **Teilweise:** P-18 – Reklamationen und Garantiefälle fertig, Garantieablauf je Lieferung erst mit Block B (Lieferungen).
  - **Nur im Testmodus nachgewiesen:** P-15 (Outlook-Kalender, JSON-Testkalender), P-16 (Referenzliste ohne CO₂-Standardfaktor), P-17, P-19 (regelbasierter Test-KI-Adapter).
  - Befunde ohne Programmfehler, offen bis zu Samuels Antwort: Zuordnung der Marge ohne Verantwortlichen und Wechsel des Verantwortlichen ohne `provision.bearbeiten` (Frage 18), Outlook-Termine, die nur in Outlook entstehen (Frage 20).

- **Phase 4, Block A (Angebote und Lexware)**
  - Gebaut: A-01 bis A-08 im Backend (Vertrag `backend/API-VERTRAG.md`, Block A Scheiben A–C und Nachträge) und in der Oberfläche. Architektur `docs/architektur.md` §12. Migration 0005 (Angebotsnummer `A-JJJJ-NNN`, Margenprüfung und Sperren in der Datenbank, Freigabe an den Stand des Angebots gebunden, Artikel ohne Doppeleinträge, Startwerte, Recht `textvorlagen.verwalten`) und 0006 (Verlaufsquelle `system` für automatische Einträge).
  - Dazu: öffentliche Annahmeseite und Öffnungs-Pixel ohne Login (keine IP gespeichert), Nachfass-Job täglich 08:00, Lieferanten-PDF mit KI-Vorschlag für Produktgruppe und Faktor, Textvorlagen der Mailings und Angebote zusammengeführt, MCP nur lesend für Angebote (Versand und Export über MCP gesperrt) [T-08].
  - Tests: Backend gesamt 748, davon 747 grün, 1 rot (K-06, absichtlich bis W-02). Frontend 508 grün, Lint und Build sauber. Unabhängige Abnahme durch den tester: 40 Prüfpunkte für Block A, alle grün (`docs/abnahme-block-a.md`). Befunde B-A1 (Faktor bei neuen Produkten erst nach Gruppenwahl, A-06) und B-A2 (Nachfass-Mail fehlte im Firmenverlauf, K-14) behoben und nachgeprüft.
  - Im Browser geprüft (Handy und PC, echtes Backend, erfundene Daten): Verkäufer fordert am Handy Freigabe unter Mindestmarge mit Begründung an, Versand dabei gesperrt; Geschäftsführung sieht die Begründung und gibt frei; Versand mit Vorschau, danach Positionen gesperrt und Nachfass geplant; Kunde nimmt am Handy ohne Login an (nur VK sichtbar, zweite Annahme abgelehnt); Duplizieren mit geänderter Menge und weggelassener Position; ähnliche frühere Position mit Preis beim Tippen; Export-Dialog und CSV (windows-1252, Dezimalkomma, zweiter Export und Export ohne Freigabe abgelehnt); Textvorlagen-Verwaltung. Drei kleine Anzeigefehler gefunden und behoben.
  - **Nur im Testmodus nachgewiesen:** A-06 (KI-Test-Adapter mit Stichwörtern), A-07/A-08 (Test-Mailadapter, kein echter Versand).
  - Niedrige Befunde, offen bis zu Samuels Antwort: Projektfaktor gilt nur für den Vertriebsweg des Projekts (B-A3, Frage 24); ohne gepflegte Produktgruppen braucht jede Position einen direkten VK (B-A4, Frage 24).
- **Phase 4, Block B (Bestellungen)**
  - Gebaut: B-01 bis B-03 und der Rest von P-18 im Backend (Vertrag `backend/API-VERTRAG.md`, „# Block B“ mit Ergänzungen) und in der Oberfläche. Architektur `docs/architektur.md` §13. Migration 0007: Status nur offen/geliefert/storniert („teilgeliefert“ abgeleitet), Storno mit Grund statt Löschen, Nummer `B-JJJJ-NNN` unveränderlich (Import darf alte Nummern mitbringen und zieht den Zähler nach), Garantieende als berechnete Spalte, Lieferungen nicht mehr kaskadierend löschbar.
  - Dazu: Teillieferungen mit eigenem Projekt und Anteil am Bestellwert (Summe ≤ Bestellwert), Wert je Projekt, Bestellung aus angenommenem Angebot (je Lieferant), Rechnungen und Dokumente an der Bestellung, Reklamation wählt die Lieferung, Garantie-Erinnerung je Lieferung, `GET /lieferanten`, MCP nur lesend (3 Werkzeuge) [T-08], EK und Marge nur mit `preise.ek_sehen` [R-02]. Jahresgrenzen: Geschäftsjahr 2000–2098, Datumsangaben 2000–2099.
  - Tests: Backend gesamt 831, davon 830 grün, 1 rot (K-06, absichtlich bis W-02). Frontend 570 grün, Lint und Build sauber. Unabhängige Abnahme durch den tester: 25 Prüfpunkte, alle grün (`docs/abnahme-block-b.md`). Befunde B-B1 (500 statt 422 bei unsinnigen Jahreszahlen, mittel) und B-B2 (Bestelldatum 9999 ergab B-9900-001, niedrig) behoben und nachgeprüft.
  - Im Browser geprüft (PC und Handy, echtes Backend, erfundene Daten): Bestellliste mit Filtern, Vorjahresvergleich (von Hand nachgerechnet), Bestellung mit Wert je Projekt, Teillieferung am Handy erfasst, zu hoher Anteil abgelehnt, „letzte Lieferung“ setzt „geliefert“, Garantieende richtig.
  - P-18 ist damit vollständig gebaut (Reklamationen aus Block P, Garantie je Lieferung aus Block B).
- **Phase 4, Block R (Rechte)**
  - Gebaut: R-01 bis R-03 im Backend (Vertrag `backend/API-VERTRAG.md`, „# Block R“ mit Ergänzungen und Entscheidungen §14.13) und in der Oberfläche. Architektur `docs/architektur.md` §14. Migrationen 0008 (eigene Felder, Auswahlwerte, Schutz des letzten Admins) und 0009 (Änderungsprotokoll nur zum Schwärzen änderbar).
  - R-01: Verwaltung mit Kacheln nach Rechten; „Benutzer und Rechte“ mit Rollenvorlage, Abweichung je Recht (wie Vorlage / zusätzlich / entzogen), Deaktivieren, Passwort, Login entfernen, eigenes Passwort ändern. Der letzte Admin kann sich auf keinem der vier Wege aussperren (API und Datenbank, auch bei gleichzeitigen Änderungen).
  - R-02: Schalter „Alle Kunden lesen“ und „Einkaufspreise sehen“ je Person. Querschnittsprüfung über alle Bereiche (187 Abrufe, lesende POSTs, Downloads, alle MCP-Werkzeuge): gefundene Lücken in Aufgaben, Touren, Benachrichtigungen, Nachkalkulation, Angebots-Kalkulation, Sprachnotiz-Entwürfen und Ansprechpartner-Freigaben behoben.
  - R-03: Eigene Felder an allen sieben Objekten nur mit `felder.verwalten` (in keiner Vorlage, je Person vergebbar); unbekannte Felder werden in API und Datenbank abgelehnt; Auswahllisten verwalten.
  - T-06: Änderungsprotokoll lesen (Verwaltung und „Änderungen“ an Firma, Person, Projekt, Angebot, Bestellung, Lead) mit Zeilen- und EK-Filter; Kanal `api`; DSGVO-Auskunft und Anonymisieren mit Schwärzen; Löschfristen (leer = nichts wird gelöscht).
  - Tests: Backend gesamt 949, davon 948 grün, 1 rot (K-06, absichtlich bis W-02), selbst nachgelaufen. Frontend 676 grün, Lint und Build sauber. Unabhängige Abnahme durch den tester: 28 Prüfpunkte, 26 grün, 2 Befunde (B-R1, B-R2) danach behoben, deren Abnahmetests grün (`docs/abnahme-block-r.md`).
  - Im Browser geprüft (echtes Backend, erfundene Daten): letzter Admin kann sich nicht deaktivieren; „Einkaufspreise sehen“ für TVK ausgeschaltet → Bestellung ohne EK und Marge, Protokolleintrag vorhanden, danach wieder eingeschaltet; Recht `felder.verwalten` an TGF vergeben → Kacheln erscheinen, Hinweis verschwindet; reservierter Feldcode `ek_test` abgelehnt; Feld „Dachfläche m²“ angelegt, an einer Firma befüllt und im Protokoll sichtbar; erfundenes Feld per API 422.
- **Block W Teil 1 (23.12.2026):** W-01 Ist-Soll, W-02 Umsatz & Marge, K-06 Konzernumsatz, Soll-Werte, Teams, Einstellung Ist-Basis (Startwert Auftragseingang). Backend f85a469, d95c867; Frontend 1c3911d. Eigene Prüfung: Backend 986 Tests grün (der K-06-Abnahmetest ist jetzt grün), Frontend 709 grün (in einem von vier Läufen ein einmaliger Ausfall unter Last, wie bei Block R). Im Browser mit den Vorführdaten geprüft: Übersicht Ist/Soll, Vorjahr, Pipeline-Ampel, Umsatz & Marge je Verkäufer. Unabhängige Prüfung durch den tester steht noch aus (mit Teil 2–3).
  - Datenschutz-Nachtrag 00013c1: Sperre nach 5 falschen Passwörtern in 15 Minuten je Login und Adresse (429, Zähler je API-Prozess im Speicher); Mail-Öffnungsverfolgung ab Werk aus (Migration 0010).
  - Abweichung: Skizze §15.11 `v_rechnung_zuordnung` hatte eine mehrdeutige Spalte; das Backend hat sie qualifiziert. Skizze nachgezogen (architekt, 25.12.2026, §15.13).
- **Block W Teil 2–3 und Abnahme (25.12.2026):** W-03 Forecast und Pipeline, W-04 Lead-Quellen und Verlustgründe, W-05 Monatsbericht mit KI-Hinweisen, Exporte (csv, xlsx), MCP `ist_soll_lesen` und `forecast_lesen`, Sichtbarkeitsfilter der Ampel (P-09, R-02).
  - Abnahme durch den tester: `docs/abnahme-block-w.md`, 52 Prüfpunkte grün. Behoben: B-W1 und B-W2 (Summen auf den Cent), Rechnungsmarge zählt nur mit Gegenstück statt 100 % ohne Lieferantenrechnung (§15.14), Bericht ohne Kunden- und Verkäufernamen gespeichert und Nachholen bis zum 7. (§15.13).
  - Eigener Gesamtlauf auf 55aa91e: Backend 1102 grün, Frontend 824 grün, Lint und Build grün.
  - Im Browser mit echtem Backend und erfundenen Daten geprüft (PC und Handygröße, kein echtes Handy): Übersicht, Umsatz & Marge, Forecast & Pipeline, Lead-Quellen & Verlust, Monatsbericht erstellen und neu berechnen, alter Bericht gekennzeichnet.
  - Nebenbei behoben: leere oder falsche Auswahlfelder bei langsamer Verbindung (R-03, auch Fotos ohne Kategorie), Monatsname „Jänner“, Einzahl in Texten.
  - **Nicht nachgewiesen:** echter Mailversand und echter KI-Dienst (nur Testmodus), echter Cron-Lauf, große Datenmengen. **Nicht erfüllt:** Löschfrist für Monatsberichte (T-06, wartet auf die Antwort zu Frage 51).
- **Vorführung für die Gesellschafter (23.12.2026, auf Wunsch von Samuel vor Block W vorgezogen)**
  - `DEMO.md` mit zwei Beispielen („Vom Kundenbesuch zum Auftrag“ am Handy, „Geschäftsführung und Datenschutz“ am PC), `scripts/demo.sh` setzt die Vorführ-Datenbank `ecocan_demo` frisch auf, `backend/app/seed_demo.py` spielt erfundene Daten über die echte API ein.
  - Im Browser durchgespielt: Sprachnotiz am Handy (Firma erkannt, Notiz, Ansprechpartner zur Freigabe, Lead „Kundentipp“, nächster Kontakt), Angebot unter Mindestmarge, Annahmeseite des Kunden am Handy, Pipeline-Ampel.
  - `DATENSCHUTZ.md` (was die Software leistet, Datenflüsse nach außen mit Voreinstellung, Checkliste für EcoCan) und `BETRIEB.md` (EU-Server, HTTPS, Backup, Datenübernahme). Caddy mit HSTS und Permissions-Policy.

- **Online-Vorführung (24.12.2026):** https://ecocan-demo.onrender.com (Render, Frankfurt, kostenlose Stufe, nur erfundene Daten). Von außen geprüft: Anmeldefenster, HTTPS, kein Zugriff ohne Anmeldung, öffentliches Test-Passwort abgelehnt. Der Container baut und startet auch im GitHub-Workflow `render-container.yml`, dort samt Anmeldung. `docker compose up` bleibt ungetestet. Die kostenlose Datenbank läuft nach 30 Tagen ab (um den 23.01.2027).

## Entscheidungen von Samuel

- 21.12.2026: Phase 1 zuerst nur mit Liste 1, auf Basis von `ergebnis_20261221_191411.jsonl`. Übersichtsliste und Bestellliste kommen dazu, sobald der Prototyp für Liste 1 läuft. Z-01 und Z-02 gelten erst als erfüllt, wenn alle drei Listen importiert sind.

## Offen

- Datenanalyse für Liste 2 (Übersichtsliste) und Liste 3 (Bestellliste), sobald die Dateien in `daten/` liegen
- Phasen 4–8 (siehe `PLAN.md`)
- Block R (architekt, 23.12.2026): Die offenen Rechtefragen sind in `docs/architektur.md` §14 entschieden. Dort stehen die Verwaltungsbereiche je Recht (§14.5), Navigation Auswertungen/Berichte nach Rechten, Kanal `api` bestätigt, Schutz des letzten Admins in der Datenbank (§14.2), `GET /protokoll` (§14.6) und R-02-Querschnittsprüfung (§14.7). Vertrag: `backend/API-VERTRAG.md`, „# Block R“. Bau in drei Teilen: Teil 1 R-03/Admin-Schutz (Migration 0008), Teil 2 Protokoll, Teil 3 T-06 (Migration 0009). Befund dabei: Angebot und Bestellung nehmen heute beliebige Zusatzfelder an, das umgeht R-03 (wird in Teil 1 geschlossen).
- OAuth 2.1 für den MCP-Server, damit sich die Claude-Apps anmelden können (Phase 6, T-08). Die Werkzeuge selbst sind fertig.
- Playwright-Tests in Handy-Größe (T-07)
- Block Z (architekt, 25.12.2026): Entwurf in `docs/architektur.md` §16, Vertrag `backend/API-VERTRAG.md` „# Block Z“, Migration 0011. Noch nicht gebaut. Import und Prüfliste laufen über die Seite „Import und Prüfliste“, zuerst nur für Liste 1. **Z-01 und Z-02 brauchen für die Abnahme die drei Original-Listen in `daten/`.** Echte Daten nie in die Online-Vorführung laden.
- [T-06] Fehler aus Block R, beim Entwurf von Block Z gefunden: Die DSGVO-Auskunft verwechselt bei Angeboten und Projekten Person und Beschäftigung und kann Daten anderer Personen zeigen (`docs/architektur.md` §16.7). backend behebt das in Block Z. **Bis dahin keine echte Auskunft herausgeben.**
- Block W (architekt, 23.12.2026): Architektur `docs/architektur.md` §15, Vertrag `backend/API-VERTRAG.md` „# Block W“, Migration 0010 (Einstellung `auswertung_ist_basis`, Sichten `v_rechnung_zuordnung` und `v_projekt_kunde`, `bericht.ki_hinweise` als Liste, Prüfungen für Soll und Teams; keine neue Tabelle). Bau in drei Teilen: Teil 1 W-01/W-02/K-06 mit Soll und Teams, Teil 2 W-03/W-04 mit Exporten und MCP, Teil 3 W-05. Die Pipeline-Ampel (P-09) bekommt den Sichtbarkeitsfilter (R-02). Der tester erweitert die R-02-Querschnittsprüfung um die neuen Ausnahmen (§14.7, §15.2) und prüft beim K-06-Abnahmetest die Summe.
- Aus Block B: `GET /protokoll` fehlt noch (Recht `protokoll.lesen` existiert, EK-Filter `protokoll.ohne_ek` liegt bereit) – entschieden in `docs/architektur.md` §14.6, Bau in Block R Teil 2; es gibt keinen Mechanismus für Beispieldaten (für T-03 und Vorführung), Demo-Daten liegen nur in der Dev-DB; `GET /lieferanten` zeigt auch inaktive Lieferanten (Vertrag so, bestätigen); Vorjahresvergleich nur auf der Hauptliste, nicht in den Reitern von Firma und Projekt; Commit c90c2b0 wurde mit einem erwartbar roten xfail-Test (XPASS) committet, im nächsten Commit bereinigt.
- Aus Block P: Reklamationen lassen sich nicht nach Lieferant filtern (Tab einer Lieferantenfirma unvollständig); Outlook-Status je Aufgabe unterscheidet nicht „kommt beim nächsten Abgleich“ von „Person nicht verbunden“; Downloads der Referenzliste melden 401/403 nicht in der Oberfläche; Pipeline über 200 Projekte braucht einen Summen-Endpunkt je Phase; Sichtbarkeit verknüpfter Firma/Projekt in Aufgaben für Verantwortliche ohne Leserecht (architekt).
- **Risiko vor einer echten Installation:** Bleiben Test-Adapter eingestellt, gelten Mailings als „versendet“, obwohl nichts verschickt wurde. Seit Block P zeigt jede Seite ein Testmodus-Band mit allen betroffenen Anbindungen (`GET /system/adapter`); vor dem Echtbetrieb müssen alle Adapter umgestellt sein (Phase 6).
- Aus Block A: Rate-Limit für `/annahme/` und `/t/` am Reverse-Proxy vor dem Echtbetrieb (H-A7); `POST /verlauf` ignoriert `quelle` still statt 422 (H-A8); Positions-Tabelle bei 1024 px nur mit Querscrollen; Platzhalter „Mengenfaktor“ im Feld „Neue Menge“ des Duplizieren-Dialogs missverständlich; Migration 0006 und das Datenmodell nach der Freigabe von Phase 2 geändert (nur neuer Wert `system`, rücknehmbar).
- Aus Block R: Ein Frontend-Test (`r03Zusatzfelder`, Pflichtangabe am Firma-Detail) schlug einmal unter hoher Last fehl, danach mehrfach grün – beobachten; Commit 37e32fa entstand dabei vor dem grünen Lauf. Hinweise H-R1, H-R2, H-R5 aus `docs/abnahme-block-r.md`. Beispieldaten (`app.seed_test`) laufen bei `docker compose up` nicht automatisch.
- **Vor dem Echtbetrieb (Datenschutz, siehe `DATENSCHUTZ.md` Abschnitt 5):** Schutz gegen Passwort-Raten und Mail-Öffnungsverfolgung ab Werk aus (beide erledigt, 00013c1), Backup außer Haus verschlüsselt, Kartenkacheln von EU- oder eigenem Server, Zwei-Faktor-Anmeldung oder VPN prüfen, Checkliste Abschnitt 4 durch EcoCan.
- Test-Datenbank: Parallele Agenten brauchen getrennte Test-Datenbanken (der tester nutzt `ecocan_tester`).

## Fragen an Samuel

0. **Fragen zur Architektur:** 14 Punkte in `docs/architektur.md`, Abschnitt 9 (u. a. Pflichtdatum auch für Lieferanten/Partner, Umsatzbasis für W-01/W-02, Startwerte für Mindestmarge und Ampel, Löschfristen, Projektnummernvergabe).
1. **Fragen zu Liste 1** (Projektnummern, Kürzel WT/TW/ULC, Angebotsnummern, Pflichtdatum beim Import u. a.): siehe `docs/datenanalyse.md`, Abschnitt 6.
   Liste 2 und 3 folgen nach dem Prototyp für Liste 1 (Entscheidung oben).
2. **Anonymisierung von `ergebnis_*.jsonl`.** Die Datei enthält offenbar echte, nicht anonymisierte Firmennamen. Ist das so gewollt, oder soll sie vor der weiteren Verarbeitung anonymisiert werden? Bis zur Klärung wird sie weder committet noch an externe Dienste geschickt.
3. **Lexware-Version** (betrifft A-01)
4. **Wer neue Felder anlegen darf** (betrifft R-03)
5. **E-Mail-Ablage:** alle E-Mails bekannter Kontakte oder nur die aus dem System verschickten (betrifft K-14)
6. **Telefonanlage** im Einsatz (betrifft K-17)
7. **Website-System** (betrifft K-20)
8. **KI-Dienst** für PDF-Auslesen und Zusammenfassungen: lokal mit Ollama oder Claude über API (betrifft A-06, K-15, W-05, P-19)
9. **Docker ist auf diesem Mac nicht installiert.** Für T-03 (`docker compose up`) wird Docker Desktop (oder z. B. OrbStack/Colima) gebraucht. Bitte bis Phase 3 installieren.
10. **Fragen aus Block K** (bis zur Antwort gilt der genannte Startwert):
    - Wird, wer eine Firma anlegt oder vorschlägt, automatisch deren Betreuer? Startwert: nein. Ohne Recht „alle Firmen sehen“ sieht diese Person die neue Firma sonst nicht.
    - Darf die externe Akquise Notizen anlegen und Dokumente hochladen? Startwert: nein, sie darf nur lesen. Schreiben setzt das Recht „Firma bearbeiten“ voraus.
    - Ist ein Firmentyp Pflicht? Startwert: nein.
    - Ähnlichkeitsprüfung: Allgemeine Wörter wie „Elektro“ oder „Bau“ können häufig eine Rückfrage auslösen. Die Schwelle ist einstellbar, Startwert 0,4. Gibt es Wörter, die beim Vergleich ignoriert werden sollen?
    - Findet die Dublettenprüfung eine Firma, die die Person nicht sehen darf, zeigt sie nur Name, PLZ und Ort. Passt das so?
    - „Heute anrufen“: Sollen standardmäßig alle fälligen Firmen erscheinen oder nur die eigenen? Startwert: alle, mit einem Umschalter auf „nur meine“.
    - Externe Akquise: Bei Sprachnotizen darf sie derzeit nur Tipps und Ansprechpartner-Vorschläge speichern. Besuchsnotizen und das Setzen des nächsten Kontakts brauchen das Recht „Firma bearbeiten“. Passt das so?
    - Datenschutz-Filter (K-21): Die Liste sensibler Begriffe (Gesundheit, Religion, Politik usw.) ist eine erste Fassung in `backend/app/datenschutz.py`. Bitte einmal durchsehen.
    - Wie lange bleiben die Texte von Sprachnotizen als Entwurf gespeichert (Löschfrist)?
    - Vorlesen der Sprachnotiz-Zusammenfassung: Angeboten wird es nur mit einer Stimme, die lokal auf dem Gerät läuft, damit kein Text an einen Online-Dienst geht. In manchen Browsern fehlt der Knopf deshalb. Passt das so?

11. **Fragen aus Block P** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 17–22 und §11):
    - Neue Projektnummern im Format `P-JJJJ-NNN` (Geschäftsjahr, fortlaufend), importierte Nummern bleiben unverändert (Frage 5).
    - Einstellungen: Ampel rot ab 3 überfälligen Wiedervorlagen, Warnung an die Geschäftsführung ab dem ersten überfälligen Tag (Wert 0, einstellbar; Befund B-1), Standard-Garantie 24 Monate. CO₂-Standardfaktor bleibt leer, bis eine Quelle feststeht (Frage 19).
    - Startliste Verlustgründe und Förderprogramm „Sonstiges“ (Frage 21).
    - Neuer Mitbewerber beim Verlust: als Vorschlag mit Freigabe. Wer bekommt `felder.verwalten` (Frage 17)?
    - Rechnungen erfassen: Geschäftsführung und Innendienst; Provisionen ändern: nur Geschäftsführung (Frage 18).
    - Outlook-Kalender: nur CRM-Termine, jüngere Änderung gewinnt (Frage 20).
    - KI-Bewertung der Abschlusschance auch nachts (Frage 22, hängt an Frage 8).
    - Anzeige P-06: gewichteter Umsatz, erwartete Marge ungewichtet und gewichtet; Pipeline ohne Auftrag/Lieferung (Fragen 3, 13).
12. **Fragen aus Block A** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 23–32 und §12):
    - Angebotsnummer `A-JJJJ-NNN` nach Geschäftsjahr; die Lexware-Nummer (`AG…`) steht getrennt daneben (Frage 5).
    - Mindestmarge 20 %; Nachfass-Mails 7 und 14 Tage nach Versand (Frage 6). Angebote gelten 30 Tage (Frage 23).
    - Produktgruppen und Aufschlagsfaktoren: Wie heißen eure Gruppen, welche Faktoren gelten direkt und über Elektriker? Bis dahin nur Beispielwerte (Frage 24).
    - Optionale Positionen müssen jede für sich die Mindestmarge erreichen; der Kunde nimmt das Angebot als Ganzes an und schreibt Wünsche in eine Bemerkung (Frage 25).
    - Duplizieren erzeugt immer ein neues Angebot mit neuer Nummer, keine Version (Frage 26).
    - Das CRM erzeugt kein eigenes Angebots-PDF; die Mail enthält den Annahme-Link und optional das Lexware-PDF als Anhang (Frage 27).
    - Öffnungsverfolgung der Angebotsmails ist eingeschaltet; bitte rechtlich prüfen lassen (Frage 28).
    - Lieferanten-PDFs gehen nur an einen externen KI-Dienst, wenn das ausdrücklich eingeschaltet ist (Frage 29).
    - Textvorlagen pflegen: Geschäftsführung und Innendienst (Frage 30).
    - Lexware: Welche Version, und gibt es eine Beispiel-Importdatei? Bis dahin ein angenommenes Standardprofil (Frage 31).
    - Eine Annahme durch den Kunden stellt das Projekt nicht automatisch auf „Auftrag“, der Verantwortliche bekommt eine Nachricht mit dem Knopf „Projekt auf Auftrag setzen“ (Frage 32).
    - Automatische Nachfass-Mails stehen im Firmenverlauf mit dem Kennzeichen „automatisch“ und zählen nicht als Kundenkontakt für die KI-Abschlusschance (architektur §12.16).
    - KI-Vorschlag der Produktgruppe bei Lieferanten-PDFs: Reicht das, oder wollt ihr zusätzlich feste Stichwörter je Produktgruppe pflegen (ohne KI)? (Startwert: nur KI-Vorschlag, Mensch prüft in der Freigabe)
    - [A-02] „Faktoren neu anwenden“: Gibt es für eine Position inzwischen keinen Standard- bzw. Projektfaktor mehr, bleibt sie unverändert (alter Faktor und VK). Soll sie stattdessen „VK direkt“ werden oder ein Hinweis erscheinen? (Startwert: unverändert, backend Scheibe A)
    - [A-01] an den architekt: Die Vorgabe für Migration 0005 (§12.14) bricht ab, wenn Angebote mit `A-JJJJ-NNN` existieren, der Downgrade lässt diese Nummern aber stehen. Upgrade → Downgrade → Upgrade scheitert deshalb, sobald ein Angebot im CRM angelegt wurde. Soll die Vorprüfung nach einem Downgrade solche Nummern zulassen? (Bis dahin wie vorgegeben.)
13. **Fragen aus Block B** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 33–37 und §13):
    - Jede Firma kann bestellen; hat sie weder Kunden- noch Partner-Typ, ergänzt das CRM den Typ „Kunde“. Lieferanten müssen als Lieferant gekennzeichnet sein (Frage 33).
    - Vorjahresvergleich: im laufenden Geschäftsjahr derselbe Zeitraum (1.7. bis heute gegen 1.7. bis zum selben Tag im Vorjahr), sonst das ganze Jahr; Anzahl, VK, EK, Marge, Monatsreihe; stornierte zählen nicht (Frage 34).
    - Garantie läuft ab Lieferdatum, 24 Monate Standard (Frage 35).
    - Hat die Excel-Bestellliste schon Nummern im Format `B-2627-001`? Soll die Lexware-Auftragsnummer an der Bestellung stehen (Frage 36)?
    - Pflicht sind Kunde, Lieferant, Datum, Verkäufer und VK; EK darf fehlen. Stornieren nur ohne Lieferungen und mit Grund, gelöscht wird nie (Frage 37).
    - Tippfehler-Jahre innerhalb der Grenzen (z. B. 2062 statt 2026) werden angenommen. Soll es eine engere Grenze geben, etwa höchstens ein Jahr in die Zukunft? (Startwert: keine, nur 2000–2099)
    - Sollen inaktive Lieferanten bei neuen Bestellungen auswählbar bleiben? (Startwert: ja)
14. **Fragen aus Block R** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 38–44 und §14). Weiter offen bleiben Nr. 4 (wer bekommt `felder.verwalten`; bis dahin kann es sich der Admin selbst geben), Frage 8 (Rollenvorlagen) und Frage 7 (Löschfristen).
    - Rollenvorlagen sind in der Oberfläche nur lesbar, Rechte je Person lassen sich dort ändern. Soll die Geschäftsführung die Vorlagen selbst ändern können (Frage 38)?
    - Den Änderungsverlauf sieht nur, wer „Änderungsprotokoll lesen“ hat (Geschäftsführung). Sollen auch andere den Verlauf der Datensätze sehen, die sie sehen dürfen (Frage 39)?
    - Pflichtfelder unter den eigenen Feldern gelten nur beim Speichern eines Formulars, nicht bei Website-Anfragen, Sprachnotizen, Import oder Freigaben (Frage 40).
    - Geplante Projektmarge und erwartete Marge im Forecast gelten nicht als Einkaufspreis und bleiben für alle sichtbar (Frage 41).
    - Eigene Felder für Einkaufspreise gibt es nicht (Codes mit `ek_`, `marge`, `faktor` gesperrt). Braucht ihr solche Felder (Frage 42)?
    - DSGVO-Löschung: Die Person wird anonymisiert, auch im Änderungsprotokoll. Freitexte werden nur nach Auswahl durch einen Menschen geschwärzt. Die Auskunft gibt es als Datei und Druckansicht (Frage 43).
    - Angebote, Bestellungen, Rechnungen und E-Mail-Texte bleiben bei einer Löschung erhalten (Aufbewahrungspflicht), nur die Mail-Adresse wird geschwärzt. Bitte rechtlich prüfen (Frage 44).
    - [R-02] Benachrichtigungen speichern ihren Text, z. B. „Frist Ausschreibung … bei Firma X“. Darf eine Person die Firma später nicht mehr sehen (Recht entzogen, Betreuung gewechselt), steht der alte Text weiter in ihren Benachrichtigungen. Das betrifft Benachrichtigungen zu Projekt, Ausschreibung, Förderung, Lieferung, Angebot, Aufgabe, Lead und Freigabe.
      - Vorschlag: Solche Benachrichtigungen ausblenden, auch aus der Zahl an der Glocke.
      - Bis zur Antwort bleibt es, wie es ist.
      - Frage an den architekt: Ist das so richtig?
      - **Beantwortet (architekt, 23.12.2026, §14.13 E5):** ja, ausblenden (nicht löschen), auch in `gesamt`, an der Glocke und bei `…/gelesen` (404). Das ist keine Frage an Samuel: R-02 verlangt, dass das Abschalten wirkt. Regel je Bezug in §14.13 E5. backend setzt um.
    - [R-02] Eigene Aufgaben und Touren mit einer Firma, die die Person nicht (mehr) sehen darf:
      - Bei Aufgaben stehen Firma, Person und Projekt dann leer. Der Filter nach dieser Firma liefert nichts.
      - Bei Touren fehlt der Stopp bei dieser Firma, auch in der gespeicherten Route.
      - So gebaut (Block R, Teil 2). Damit ist der offene Punkt aus Block P erledigt, der architekt soll es noch bestätigen.
      - **Beantwortet (architekt, §14.13 E6 und E4):** Aufgaben bestätigt. Touren: Strecken, die einen ausgeblendeten Stopp berühren, werden `null` (`gesamt_km`, `dauer_minuten`, Abschnitt danach, ggf. `rueckweg_km`), neu `stopps_ausgeblendet`. Grund: Aus zwei Entfernungen lässt sich der Ort des ausgeblendeten Stopps eingrenzen. backend setzt um.
    - [R-02] Fragen an den architekt: Die Schlüsselprüfung in §14.7 widerspricht in drei Punkten dem bisherigen Vertrag. Bis zur Antwort bleibt alles, wie es ist.
      - `GET /projekte/{id}/nachkalkulation` enthält ohne EK-Recht die Schlüssel `lieferantenrechnungen`, `materialmarge` und `aufteilung[].materialmarge_anteil`, jeweils mit `null`, dazu `ek_sichtbar: false`.
        - Das verlangen der Vertrag aus Block P und die Abnahmetests P-10 (`tests/abnahme/test_abnahme_p08_p14_ablauf.py`).
        - Werte gibt es keine, aber die Schlüsselnamen fallen unter die verbotenen Muster aus §14.7.
        - Vorschlag: eine Ausnahme in §14.7.
        - Die andere Möglichkeit wäre, die Schlüssel wegzulassen. Dann muss der tester die Abnahme P-10 anpassen.
      - `kalkulation.anzahl_ohne_ek` im Angebot und `anzahl_ohne_ek` in der Bestellung bzw. im Vergleich sind laut Vertrag (Hinweis H-A4) für alle sichtbar. Tests und frontend nutzen den Schlüssel.
        - Er nennt nur eine Anzahl, keinen Preis.
        - Vorschlag: eine Ausnahme in §14.7.
      - In Bestellungen und Lieferungen steht der Lieferant als `{id, name, sichtbar: false}`, auch wenn die Person ihn nicht sehen darf. Das ist die gewollte Ausnahme aus 13.6.
        - Vorschlag: Die Ausnahme für `/lieferanten` in §14.7 gilt auch für `lieferant` in diesen Ausgaben.
      - **Beantwortet (architekt, §14.13 E1–E3, §14.7 angepasst):**
        - Nachkalkulation: Die drei Schlüssel **fehlen** ohne EK-Recht (kein `null`), `ek_sichtbar: false` bleibt. Tests P-10 (backend und Abnahme des testers) prüfen `not in` statt `is None`, genau beschrieben in §14.13 E1.
        - `anzahl_ohne_ek`: Die Frage stimmt nur fürs Angebot. Bestellvorschlag, Vergleich und `freigabe.daten` liefern es schon heute nur mit Recht. Angeglichen: Auch `kalkulation.anzahl_ohne_ek` fehlt ohne EK-Recht, denn eine Zahl > 0 ist der verborgene Margengrund `ek_fehlt`. H-A4 ist damit erledigt.
        - Lieferant: Ausnahme bestätigt und in §14.7 genau gefasst (nur `id`, `name`, `sichtbar` bzw. `ist_lieferant`).
    - [T-06] Anonymisieren (Block R, Teil 3), zwei Punkte zur Bestätigung. Bis zur Antwort bleibt es, wie es ist:
      - Der Abmeldelink einer anonymisierten Person wird ungültig. Sie bekommt dafür ein neues Zufalls-Token, weil die Spalte nicht leer sein darf. §14.11 sah „leer“ vor, dafür wäre eine Datenmodelländerung nötig. Frage an den architekt: Genügt das?
      - Gespeicherte Benachrichtigungstexte (z. B. „Neuer Ansprechpartner-Vorschlag: Ing. … bei …“) und `angebot.angenommen_name` (Beleg, Frage 44) behalten den Namen. §14.11 nennt diese Tabellen nicht. **Erledigt** mit Befund B-R2 (Abnahme Block R): beide werden jetzt mitgeschwärzt.
15. **Fragen aus Block W** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 45–54 und §15):
    - **Ist und Umsatz (Frage 4, jetzt mit Startwert, Nr. 45):** Das CRM rechnet immer beides, den Auftragseingang (Bestellungen) und den Umsatz laut Rechnungen, mit Einkaufspreis-Recht auch beide Margen. Eine Einstellung bestimmt, was als „Ist“ gegen das Soll läuft. Startwert ist der Auftragseingang, weil nur die Bestellliste Daten und Vorjahreswerte mitbringt. Welche Größe soll das Ist sein? Sollen Rechnungsbeträge aus Lexware ins CRM kommen oder weiter von Hand?
    - Soll je Monat für das Unternehmen, je Team und je Verkäufer, jeweils eigene Vorgaben. Das Gesamtziel ist nicht automatisch die Summe der Verkäuferziele. Das Soll des laufenden Monats zählt anteilig nach Tagen (Nr. 46).
    - Bestellungen zählen beim Verkäufer der Bestellung. Rechnungen werden nach der Provisionsaufteilung verteilt, Forecast und Pipeline zählen beim Verantwortlichen. Soll auch der Auftragseingang nach Provision verteilt werden (Nr. 47)?
    - Teams legt an, wer Benutzer verwaltet. Es gibt keine Team-Historie: Wechselt jemand das Team, zählen auch seine früheren Zahlen dort (Nr. 48). Gibt es bei euch Teams?
    - Monatsbericht am 1. um 06:30 an alle mit „Monatsbericht empfangen“, die auch alle Kunden und alle Auswertungen sehen. Die „Verkaufsleitung“ bekommt das Recht je Person. An die KI gehen nur Beträge und Kürzel, keine Namen. Wer genau soll ihn bekommen (Nr. 49, ergänzt Frage 8)?
    - Lead-Quellen: „gewonnen“ = Auftrag, Lieferung, Abgeschlossen. Umsatz je Quelle nur über Projekte (Nr. 50).
    - Ohne „Alle Kunden lesen“ rechnen alle Auswertungen und der Konzernumsatz nur über sichtbare Firmen. Ohne „Einkaufspreise sehen“ fehlen alle Margen. Das folgt aus R-02 und ist keine Frage.
    - [T-06] [W-05] Nach wie vielen Monaten sollen Monatsberichte gelöscht werden? Sie enthalten Umsätze je Verkäufer. (Startwert: keine Frist, nichts wird gelöscht; Nr. 51)
    - [T-06] Heißt eine Firma wie eine Person (Einzelunternehmen), bleibt der Firmenname beim Anonymisieren der Person stehen, auch im Monatsbericht und im Änderungsprotokoll. Soll man ihn mitschwärzen können, und ab wann erlaubt das die Aufbewahrungspflicht? Bitte rechtlich prüfen. (Startwert: Er bleibt; Nr. 51)
    - [W-05] [T-06] Die Berichts-Mail nennt die Top 5 Kunden. Verschickte Mails kann das CRM nicht mehr ändern oder löschen. Sollen die Namen nur im CRM hinter dem Link stehen? (Startwert: Sie bleiben in der Mail; Nr. 52)
    - [W-05] War der Server am 1. aus, wird der Bericht bis zum 7. automatisch nachgeholt, danach nur von Hand. Nach einem Versandfehler versendet das CRM nicht von selbst noch einmal. Passt das? (Startwert: ja; Nr. 53)
    - [W-02] [W-05] [P-10] Die Marge laut Rechnungen zählt nur Kundenrechnungen, zu denen im Zeitraum eine Lieferantenrechnung zum selben Projekt oder zur selben Bestellung erfasst ist, und umgekehrt. Wie viele Rechnungen nicht mitzählen, steht daneben. Fehlt nur ein Teil der Rechnungen, merkt das CRM es nicht, und die Marge ist falsch. Soll man ein Projekt als „Rechnungen vollständig“ kennzeichnen können? (Startwert: nein, eine Rechnung der Gegenseite genügt; Nr. 54)
16. **Fragen aus Block Z** (Startwerte gelten bis zur Antwort, Details in `docs/architektur.md` §9 Nr. 55–61 und §16). Für den Import außerdem nötig: die Fragen 2–5, 7 und 8 aus `docs/datenanalyse.md` (Projektnummern, Kürzel, Personennamen, Angebotsnummern, „Projekt geschlossen“, Original-Excel).
    - [Z-01] **Kannst du die Original-Excel der Kunden- und Projektliste mit Kopfzeile in `daten/` legen?** In der jsonl fehlt bei 32 von 51 Zeilen die Firma. Startwert: Die jsonl wird nur zur Probe in eine eigene Datenbank importiert, der Echtimport beginnt leer mit den drei Excel-Dateien (Nr. 55).
    - [Z-02] Als sicher dieselbe Firma gelten: gleiche UID oder Firmenbuchnummer, oder wörtlich gleicher Name ohne widersprechende PLZ. Alles andere entscheidest du auf der Prüfliste, auch wenn nur „GmbH“ fehlt. Passt das (Nr. 56)?
    - [K-08] Neue Firmen aus dem Import: nächster Kontakt in 14 Tagen, Kundenstatus aus der Projektphase, sonst „Kontakt halten“. Damit stehen alle am selben Tag in „Heute anrufen“. Soll das Datum verteilt werden (Nr. 57)?
    - [T-06] Wie lange sollen die Rohdaten der Excel-Zeilen als Herkunftsnachweis bleiben? (Startwert: keine Frist; Nr. 57)
    - [P-03] [P-08] Liste 1 stammt aus 2021. Sollen die Projekte als offen ins CRM oder als abgeschlossen gelten? Startwert: Du legst Phase und Verantwortlichen je Projekt auf der Prüfliste fest, die Wiedervorlage ist in 14 Tagen (Nr. 58).
    - [P-14] „Nächster Schritt“ wird eine Aufgabe ohne Fälligkeit, wenn der zuständige Mitarbeiter bekannt ist, sonst bleibt er im Verlauf. Reicht das (Nr. 59)?
    - [R-01] Wer importiert und entscheidet die Prüfliste? Startwert: Innendienst. Die Geschäftsführung braucht dafür zwei Rechte je Person zusätzlich: „Importe ausführen“ und „Firmen anlegen“ (Nr. 60).
    - [Z-04] Veranstaltungen pflegt, wer Firmen bearbeiten darf. Es gibt keinen Export der Teilnehmerliste und keine Einladungen per Mail. Braucht ihr eine Liste zum Ausdrucken oder als Excel (Nr. 61)?

## Bekannte Restpunkte (für die Abnahme vormerken)
- T-04: Einige Texte erzeugt der Server auf Deutsch, z. B. die Zusammenfassung einer Sprachnotiz und die Hinweise dazu. Für Italienisch braucht der Server Codes oder einen Sprach-Parameter. Erledigen vor der Abnahme von T-04.
- Personenseite: Werbeeinwilligung (K-19) und DSGVO-Löschung (T-06) sind dort noch nicht eingebaut.
- Fragen aus Block K, Prio 2 (Startwert in Klammern):
  - K-14: Welche E-Mails sollen abgelegt werden? (`EMAIL_ABLAGE=nur_crm`: nur Antworten auf Mails, die aus dem CRM verschickt wurden; `alle`: jede Mail zu einer bekannten Firma)
  - K-17: Welche Telefonanlage ist im Einsatz? K-20: Welches Website-System, und wie heißen die Felder im Anfrageformular?
  - K-19: Importierte Kontakte haben keine Werbeeinwilligung, bis eine erfasst ist, und bekommen bis dahin keine Mailings. (So eingestellt.) Ein Abmelde-Link meldet schon beim Öffnen ab. Link-Prüfer in Mailprogrammen könnten dadurch ungewollt abmelden. Soll davor eine Bestätigungsseite kommen? (vorerst nein)
  - Testmodus: Bleiben in einer echten Installation die Test-Adapter eingestellt, erscheinen Mailings als versendet, obwohl nichts verschickt wurde, und die Firmenrecherche schlägt erfundene Firmen vor. Deshalb soll die Oberfläche den Testmodus deutlich anzeigen.
  - Zwei neue Architekturfragen, Nr. 15 und 16 in `docs/architektur.md`, Abschnitt 9:
    - Telefonnotiz bei unbekanntem Anrufer: Soll daraus ein Lead entstehen, oder soll eine Notiz auch ohne Firma möglich sein?
    - Soll es die Lead-Quelle „Telefonische Anfrage“ geben?
    Beides wird erst nach deiner Antwort gebaut. Bis dahin muss die Firma zugeordnet werden.
- T-06: Löschung und Anonymisierung einer Person auf Knopfdruck ist noch nicht gebaut. Wenn sie kommt, muss sie auch die Protokolleinträge der neu protokollierten Tabellen schwärzen, also Rufnummern, Mail-Absender und -Empfänger und Mailing-Empfänger.
