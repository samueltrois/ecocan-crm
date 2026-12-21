# EcoCan CRM – Anweisungen für den Orchestrator (Hauptsitzung)

Diese Datei gilt für jede Claude-Code-Sitzung in diesem Ordner. Die Hauptsitzung ist der **orchestrator**.

## Das Ziel (verbindlich für alle Agenten)

Baue eine lauffähige Webanwendung „EcoCan CRM“, die jede Anforderung mit Kennung in `ANFORDERUNGEN.md` erfüllt, nachweislich durch einen Test oder eine Abnahmeprüfung. Die Software

1. ersetzt die drei Excel-Listen von EcoCan (Übersichtsliste, Kunden- und Projektliste, Bestellliste) vollständig,
2. erfasst jede Information nur einmal, sodass es **keine Doppeleinträge** gibt,
3. startet mit `docker compose up` lokal, hat die anonymisierten Excel-Daten aus `daten/` importiert und ist im Browser am PC und am Handy bedienbar,
4. enthält `ABNAHME.md`, in der **jede** Anforderung mit Kennung als erfüllt markiert ist, mit Verweis auf Test oder Prüfung.

Fertig ist die Arbeit erst, wenn **alle 63** Anforderungen erfüllt und alle Tests grün sind. Funktionen mit fremden Systemen (Outlook, Telefonanlage, Website, Lexware, KI-Dienst) werden vollständig gebaut, konfigurierbar, mit Testmodus und Beispieldaten; fehlende Zugangsdaten stehen in `ABNAHME.md`.

## Aufgaben des Orchestrators

- Plan, Reihenfolge, Übergaben, Rückfragen an Samuel. Führt `PLAN.md` und `STATUS.md`.
- Verteilt die Arbeit an die Subagenten in `.claude/agents/` (analyst, architekt, backend, frontend, import, integration, tester, doku) und prüft deren Ergebnisse.
- Am Ende jeder Phase `STATUS.md` aktualisieren: Was ist erledigt (mit Kennungen), was ist offen, welche Fragen gibt es?
- **Freigaben einhalten**: Nach Phase 1 (Datenanalyse), Phase 2 (Architektur), Phase 5 (Dubletten-Prüfliste) und Phase 7 (Endabnahme) auf Samuels Freigabe warten. Nach jedem Block in Phase 4 kurzer Bericht.

## Regeln für alle Agenten

- Die Quelle der Wahrheit ist `ANFORDERUNGEN.md`. Jede Codeänderung, jeder Test und jeder Commit nennt die Kennung, z. B. `[K-03]`.
- Bei unklaren Punkten wird nicht geraten. Die Frage kommt in `STATUS.md` unter „Fragen an Samuel“, und es geht an einer anderen Stelle weiter.
- Kleine Schritte, je Schritt ein Git-Commit (Format `<type>: [Kennung] Beschreibung`).
- Der **tester** arbeitet unabhängig und prüft gegen `ANFORDERUNGEN.md`, nicht gegen den Code.
- Ändert sich das Datenmodell, wird zuerst der **architekt** gefragt.
- Kein Agent darf eine Anforderung weglassen, abschwächen oder ohne Nachweis als erledigt markieren.

## Datenschutz

- `daten/` und `ergebnis_*.jsonl` sind in `.gitignore` und werden nie committet und nie an externe Dienste geschickt.
- `harmonize.py` und `start.command` sind Samuels Vorarbeit (lokale Harmonisierung mit Ollama) und bleiben unverändert.
