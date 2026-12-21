# STATUS – EcoCan CRM

Stand: 21.12.2026 · Aktuelle Phase: **1 (Datenanalyse) – wartet auf Daten und Freigabe**

## Erledigt

- **Phase 0 – Einrichten**
  - Git-Repository, Ordnerstruktur, `.gitignore` (schützt `daten/` und `ergebnis_*.jsonl`)
  - Agenten-Dateien in `.claude/agents/`: analyst, architekt, backend, frontend, import, integration, tester, doku
  - `CLAUDE.md` (Rolle und Regeln des orchestrators)
  - `ANFORDERUNGEN.md` (wörtliche Kopie von Abschnitt 5, 63 Kennungen geprüft)
  - `PLAN.md`, `STATUS.md`
- **Phase 1 – Datenanalyse (Vorentwurf)**
  - `docs/datenanalyse.md` als Vorentwurf auf Basis von `ergebnis_20261221_191411.jsonl` (51 Zeilen, Ollama-Ausgabe). Die eigentliche Spaltenzuordnung ist offen, weil die Excel-Dateien fehlen.

## Offen

- Phase 1 abschließen, sobald die drei Excel-Ausschnitte in `daten/` liegen
- Phasen 2–8 (siehe `PLAN.md`)
- Alle 63 Anforderungen: noch keine umgesetzt (vor Phase 3 wird kein Code gebaut)

## Fragen an Samuel

1. **Excel-Ausschnitte fehlen.** In `daten/` liegt nichts, und auf dem Rechner wurden keine EcoCan-Excel-Dateien gefunden. Bitte die drei anonymisierten Ausschnitte (Übersichtsliste, Kunden- und Projektliste, Bestellliste, je 20–30 Zeilen) in `crm-harmonize/daten/` legen, im Original-Excel-Format.
2. **Anonymisierung von `ergebnis_*.jsonl`.** Die Datei enthält offenbar echte, nicht anonymisierte Firmennamen. Ist das so gewollt, oder soll sie vor der weiteren Verarbeitung anonymisiert werden? Bis zur Klärung wird sie weder committet noch an externe Dienste geschickt.
3. **Lexware-Version** (betrifft A-01)
4. **Wer neue Felder anlegen darf** (betrifft R-03)
5. **E-Mail-Ablage:** alle E-Mails bekannter Kontakte oder nur die aus dem System verschickten (betrifft K-14)
6. **Telefonanlage** im Einsatz (betrifft K-17)
7. **Website-System** (betrifft K-20)
8. **KI-Dienst** für PDF-Auslesen und Zusammenfassungen: lokal mit Ollama oder Claude über API (betrifft A-06, K-15, W-05, P-19)
9. **Docker ist auf diesem Mac nicht installiert.** Für T-03 (`docker compose up`) wird Docker Desktop (oder z. B. OrbStack/Colima) gebraucht. Bitte bis Phase 3 installieren.
