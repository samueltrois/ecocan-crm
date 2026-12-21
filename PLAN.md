# PLAN – EcoCan CRM, erste vollständige Testversion

Geführt vom orchestrator. Quelle der Wahrheit: `ANFORDERUNGEN.md` (63 Kennungen: K 21, P 19, A 8, B 3, R 3, W 5, Z 4).

## Phasen (mit Freigaben)

| Phase | Wer | Ergebnis | Freigabe durch Samuel? |
|---|---|---|---|
| 0. Einrichten | orchestrator | Ordnerstruktur, Agenten-Dateien, `ANFORDERUNGEN.md`, `PLAN.md` | nein |
| 1. Datenanalyse | analyst | Tabelle: jede Excel-Spalte → Feld; fehlende Felder; nicht zuordenbare Spalten; Statuswerte; Auffälligkeiten | **ja, warten** |
| 2. Architektur | architekt | Datenmodell für alle Anforderungen, Technikentscheidungen, API-Übersicht | **ja, warten** |
| 3. Grundgerüst | backend, frontend | Docker Compose, DB, Anmeldung, Rollen, leere Ansichten | nein |
| 4. Kernfunktionen | backend, frontend, parallel | alle Anforderungen, Block für Block (K, P, A, B, R, W, Z) | nach jedem Block kurzer Bericht |
| 5. Import | import | Excel-Daten importiert, Dubletten-Prüfliste | **ja, Prüfliste durchsehen** |
| 6. Integrationen | integration | Lexware-Export, vorbereitete Schnittstellen | nein |
| 7. Abnahme | tester | `ABNAHME.md`: jede Kennung erfüllt mit Nachweis | **ja, Endabnahme** |
| 8. Handbuch | doku | `docs/handbuch.md` vollständig, Testanleitung | nein |

## Reihenfolge in Phase 4

Block für Block **K → P → A → B → R → W → Z**, innerhalb jedes Blocks nach Prio (1 zuerst, dann 2, dann 3). Alle Prios gehören in die erste Version.

| Block | Prio 1 | Prio 2 | Prio 3 |
|---|---|---|---|
| K | K-01 – K-13, K-21 | K-14 – K-20 | – |
| P | P-01 – P-14 | P-15 – P-18 | P-19 |
| A | A-01 – A-05 | A-06, A-07 | A-08 |
| B | B-01 – B-03 | – | – |
| R | R-01 – R-03 | – | – |
| W | W-01 – W-04 | W-05 | – |
| Z | Z-01 – Z-03 | – | Z-04 |

Hinweis: R-01 bis R-03 (Rechte) werden als Grundgerüst schon in Phase 3 angelegt, weil K-04, A-03 und R-02 darauf aufbauen; die volle Abnahme erfolgt im Block R.

## Technische Vorgaben (gelten für alle Phasen)

- **T-01** Webanwendung, im Browser bedienbar, mobil gut nutzbar (Außendienst).
- **T-02** Nur Standardbausteine: PostgreSQL und Docker/Docker Compose. Keine anbieterspezifischen Cloud-Dienste. Start in einer EU-Cloud, später Umzug auf einen eigenen Server. Der Umzug muss ein Kopiervorgang sein.
- **T-03** Die Testversion startet lokal mit `docker compose up`.
- **T-04** Die Oberfläche ist auf Deutsch. Texte liegen in Sprachdateien, damit später Italienisch dazukommen kann.
- **T-05** Saubere, dokumentierte REST-API für alle Daten, für die spätere Anbindung an Claude (Abfragen und Einträge per Sprache).
- **T-06** DSGVO: tägliches Backup (Skript), Änderungsprotokoll (wer hat was wann geändert), Löschfristen, Auskunft und Löschung je Person auf Knopfdruck.
- **T-07** Automatisierte Tests für jede Anforderung.
- **T-08** MCP-Server auf der API, damit Claude (Handy, Desktop, Sprachmodus) direkt lesen und schreiben kann: Firma suchen, Verlauf lesen, Notiz anlegen, Ansprechpartner vorschlagen, Lead anlegen, nächsten Kontakt setzen, fällige Kunden abfragen. Schreibende Aktionen nur nach Bestätigung durch den Nutzer, mit den Rechten des angemeldeten Nutzers.

## Ordnerstruktur

```
ANFORDERUNGEN.md  PLAN.md  STATUS.md  ABNAHME.md (Phase 7)  CLAUDE.md
.claude/agents/   analyst, architekt, backend, frontend, import, integration, tester, doku
daten/            anonymisierte Excel-Ausschnitte (nicht in Git)
docs/             datenanalyse.md, architektur.md, dublettenpruefliste.md, handbuch.md
backend/  frontend/  import/  integrationen/  tests/
```
