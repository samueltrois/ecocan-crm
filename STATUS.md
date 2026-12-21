# STATUS – EcoCan CRM

Stand: 21.12.2026 · Aktuelle Phase: **3 (Grundgerüst) – in Arbeit**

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

## Entscheidungen von Samuel

- 21.12.2026: Phase 1 zuerst nur mit Liste 1, auf Basis von `ergebnis_20261221_191411.jsonl`. Übersichtsliste und Bestellliste kommen dazu, sobald der Prototyp für Liste 1 läuft. Z-01 und Z-02 gelten erst als erfüllt, wenn alle drei Listen importiert sind.

## Offen

- Datenanalyse für Liste 2 (Übersichtsliste) und Liste 3 (Bestellliste), sobald die Dateien in `daten/` liegen
- Phasen 2–8 (siehe `PLAN.md`)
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
