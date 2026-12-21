# STATUS – EcoCan CRM

Stand: 21.12.2026 · Aktuelle Phase: **3 (Grundgerüst) – fertig · als Nächstes Phase 4, Block K**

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

## Entscheidungen von Samuel

- 21.12.2026: Phase 1 zuerst nur mit Liste 1, auf Basis von `ergebnis_20261221_191411.jsonl`. Übersichtsliste und Bestellliste kommen dazu, sobald der Prototyp für Liste 1 läuft. Z-01 und Z-02 gelten erst als erfüllt, wenn alle drei Listen importiert sind.

## Offen

- Datenanalyse für Liste 2 (Übersichtsliste) und Liste 3 (Bestellliste), sobald die Dateien in `daten/` liegen
- Phasen 4–8 (siehe `PLAN.md`)
- Für den architekt (Phase 4): Welche Rechte öffnen Verwaltung-Unterbereiche (felder.verwalten, einstellungen.verwalten, protokoll.lesen)? Wer sieht KI-Angebots-Freigaben (A-06, angebot.bearbeiten)? Rechte für Mailings/Auswertungen/Berichte in der Navigation. Protokoll-Kanal `api` für Token bestätigen. Schutz gegen Selbstaussperren des letzten Admins.
- MCP-Werkzeuge und OAuth 2.1 (T-08, K-21)
- Playwright-Tests in Handy-Größe (T-07)
- Alle 63 Anforderungen: noch keine umgesetzt (vor Phase 3 wird kein Code gebaut)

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
