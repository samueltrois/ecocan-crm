# Anforderungen EcoCan CRM (Quelle der Wahrheit)

> Wörtliche Kopie von Abschnitt 5 aus „Auftrag an Claude Code: EcoCan-CRM, erste vollständige Testversion“.
> Änderungen nur nach Rücksprache mit Samuel. Jede Codeänderung, jeder Test und jeder Commit nennt die Kennung, z. B. `[K-03]`.

## 5. Anforderungen (Inhalt von ANFORDERUNGEN.md)

Alle Anforderungen gehören in die erste Version. Die Spalte „Prio“ gibt nur die Reihenfolge beim Bauen vor: 1 zuerst.

### K – Kunden und Kontakte

| ID | Anforderung | Prio |
|---|---|---|
| K-01 | Firmentypen: Kunde, Interessent, Lieferant, Partner (Planer, Architekt, Elektriker) | 1 |
| K-02 | Dublettenschutz: UID oder Firmenbuchnummer ist eindeutig, eine doppelte Nummer sperrt die Anlage. Bei Gemeinden ohne Nummer wird nach Name plus PLZ geprüft. | 1 |
| K-03 | Schon beim Tippen erscheinen ähnliche Firmen (normalisierter Namensvergleich ohne GmbH, AG usw.). Gibt es Treffer, muss die Neuanlage ausdrücklich bestätigt werden. | 1 |
| K-04 | Neue Firmen legen nur berechtigte Personen an (1–2 im Innendienst). Verkäufer reichen einen Vorschlag ein, der Innendienst gibt ihn frei. | 1 |
| K-05 | Beliebig viele Ansprechpartner je Firma (10–20 bei großen Kunden) | 1 |
| K-06 | Konzernverknüpfung: Jede Gesellschaft ist ein eigener Kunde mit dem Feld „gehört zu Konzern“. Der Konzernumsatz ist auswertbar. | 1 |
| K-07 | Wechselt ein Ansprechpartner die Firma, geht er zur neuen mit. Der Verlauf bei der alten Firma bleibt. | 1 |
| K-08 | Status (Angebot, Chance, Interesse, Kontakt halten, derzeit kein Bedarf) und Pflichtdatum „nächster Kontakt“ | 1 |
| K-09 | Ansicht „Heute anrufen“: fällige Firmen, sortiert nach Status, Angebote zuerst | 1 |
| K-10 | Kontaktverlauf mit manuellen Notizen | 1 |
| K-11 | Kundenklassifizierung A/B/C | 1 |
| K-12 | Lead-Quelle je Firma und Projekt (Messe, Website, Planer, Telefonakquise, Partner) | 1 |
| K-13 | Dokumentenablage je Firma | 1 |
| K-14 | E-Mails aus Outlook (Microsoft 365) werden automatisch der Firma zugeordnet, gesendete und empfangene. Offen: alle Mails oder nur jene aus dem System. | 2 |
| K-15 | KI-Zusammenfassung von Gesprächen und Notizen per Sprache in den Verlauf | 2 |
| K-16 | Firmenanlage aus dem Internet: Name oder Website eingeben, Daten werden vorgeschlagen (UID über EU-Prüfung), ein Mensch bestätigt | 2 |
| K-17 | Telefonie: Anrufer wird erkannt, Klick zum Wählen, Telefonnotiz | 2 |
| K-18 | Tourenplanung: Karte mit Fähnchen je Kunde (aktiv, Besuch fällig, inaktiv) und Routenvorschlag | 2 |
| K-19 | Mailings und Serien-E-Mails an Zielgruppen | 2 |
| K-20 | Website-Anfragen landen automatisch als Lead | 2 |
| K-21 | **Erfassung per Sprache unterwegs:** Der Nutzer spricht nach einem Besuch frei mit Claude (Handy-App, Sprachmodus), z. B. „War gerade bei Firma X, kein Projekt, aber Tipp: Nachbarfirma Y baut neue Halle, Herr Z ist neuer Einkaufsleiter, nächster Besuch im März“. Ein MCP-Server auf der CRM-API (siehe T-08) erkennt die Firma und ordnet die Aussagen zu: Notiz im Verlauf, neuer Ansprechpartner (als Vorschlag zur Freigabe, siehe K-04), Tipp als neuer Lead mit Lead-Quelle „Kundentipp“ und Verweis auf den Tippgeber, geänderte Ansprechpartner, nächster Kontakt. Vor dem Speichern liest Claude die Zusammenfassung vor, und der Nutzer bestätigt oder korrigiert. Zusätzlich gibt es in der mobilen Oberfläche einen Knopf „Sprachnotiz“ mit derselben Auswertung. Private Angaben werden nur gespeichert, wenn sie geschäftlich relevant sind (z. B. Pensionierung, Nachfolger). Gesundheit und andere sensible Daten werden nicht gespeichert (DSGVO). | 1 |

### P – Projekte

| ID | Anforderung | Prio |
|---|---|---|
| P-01 | Beteiligte mit Rollen (Auftraggeber, Architekt, Planer, Elektriker, Lieferant). Die Rollenliste ist erweiterbar. | 1 |
| P-02 | In jeder Firma ist sichtbar, an welchen Projekten sie in welcher Rolle beteiligt war | 1 |
| P-03 | Phasen: Anfrage, Lichtplanung, Angebot, Verhandlung, Auftrag, Lieferung, Abgeschlossen, Verloren | 1 |
| P-04 | Vermerk: direkt fakturiert oder über einen Elektriker | 1 |
| P-05 | Forecast-Felder: Budgetpreis, Wahrscheinlichkeit %, Marge %, geplanter Vergabemonat, geplanter Umsetzungszeitraum | 1 |
| P-06 | Gewichteter Umsatz (Budget × Wahrscheinlichkeit) und erwartete Marge werden getrennt angezeigt | 1 |
| P-07 | Bei verlorenen Projekten: Grund, Mitbewerber, Vergabepreis (wenn bekannt) | 1 |
| P-08 | Pflicht-Wiedervorlage je offenem Projekt, tägliche Liste je Verkäufer, Warnung an die Geschäftsführung bei Überfälligkeit | 1 |
| P-09 | Pipeline-Ampel je Verkäufer: Anzahl, Volumen, rot ab einstellbarer Zahl überfälliger Wiedervorlagen | 1 |
| P-10 | Nachkalkulation: Kundenrechnung minus Lieferantenrechnungen ergibt die Materialmarge, zugeordnet zum Verkäufer | 1 |
| P-11 | Mehrere Verkäufer oder Partner je Projekt mit Provisionsaufteilung | 1 |
| P-12 | Ausschreibungen mit Abgabefrist und Erinnerung | 1 |
| P-13 | Dokumentenablage je Projekt (Pläne, Lichtberechnungen, Fotos, Datenblätter) | 1 |
| P-14 | Aufgaben und Termine je Projekt und Firma | 1 |
| P-15 | Abgleich der Aufgaben und Termine mit dem Outlook-Kalender | 2 |
| P-16 | Energie- und CO₂-Einsparung je Projekt, Referenzliste auf Knopfdruck | 2 |
| P-17 | Förderungen je Projekt mit Fristen | 2 |
| P-18 | Reklamationen und Garantiefälle, Garantieablauf je Lieferung | 2 |
| P-19 | KI-Bewertung der Abschlusschance zusätzlich zur Schätzung des Verkäufers | 3 |

### A – Angebote und Lexware

| ID | Anforderung | Prio |
|---|---|---|
| A-01 | Lexware bleibt. Das CRM exportiert Angebotspositionen als CSV/Excel zum Import. Das Format ist konfigurierbar (Lexware-Version noch offen). | 1 |
| A-02 | Aufschlagsfaktor: Standard je Produktgruppe und Vertriebsweg (direkt höher, über Elektriker niedriger), im Projekt anpassbar | 1 |
| A-03 | Mindestmarge: Liegt ein Angebot darunter, braucht es eine Freigabe durch die Geschäftsführung | 1 |
| A-04 | Beim neuen Angebot werden gleiche oder ähnliche Produkte aus früheren Angeboten mit Preis angezeigt | 1 |
| A-05 | Angebot duplizieren und Stückzahl anpassen (Standardprodukte großer Kunden) | 1 |
| A-06 | KI liest Lieferanten-PDF aus, wendet den Faktor an, glättet die Texte. Ein Mensch gibt frei. | 2 |
| A-07 | E-Mail-Vorlagen und Textbausteine | 2 |
| A-08 | Automatische Nachfass-Mails, Öffnung verfolgen, digitale Angebotsannahme | 3 |

### B – Bestellungen

| ID | Anforderung | Prio |
|---|---|---|
| B-01 | Eigene Bestellliste mit eigener Nummer (z. B. B-2627-001): Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer | 1 |
| B-02 | Projektnummer optional. Nachbestellungen ohne Projekt sind möglich, Teillieferungen werden dem richtigen Projekt zugeordnet. | 1 |
| B-03 | Filter nach Geschäftsjahr (1.7. bis 30.6.) und Vorjahresvergleich | 1 |

### R – Rechte

| ID | Anforderung | Prio |
|---|---|---|
| R-01 | Rechte je Person, Rollenvorlagen: Geschäftsführung, Verkauf, Innendienst/Technik, externe Akquise | 1 |
| R-02 | Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten. | 1 |
| R-03 | Neue Felder und Auswahlwerte darf nur eine eigene Berechtigung anlegen. Wer sie bekommt, ist offen. | 1 |

### W – Auswertungen

| ID | Anforderung | Prio |
|---|---|---|
| W-01 | Ist-Soll je Monat und Geschäftsjahr mit Vorjahresvergleich, Soll einstellbar | 1 |
| W-02 | Umsatz und Marge je Verkäufer, Kunde, Konzern, Lieferant | 1 |
| W-03 | Forecast je Monat, Verkäufer, Team, gesamt; Pipeline-Dashboard | 1 |
| W-04 | Auswertung der Lead-Quellen und der Verlustgründe | 1 |
| W-05 | Automatischer Monatsbericht per E-Mail an Geschäftsführung und Verkaufsleitung, mit KI-Hinweisen zu Auffälligkeiten | 2 |

### Z – Datenübernahme und Betrieb

| ID | Anforderung | Prio |
|---|---|---|
| Z-01 | Import der drei Excel-Listen aus `daten/` | 1 |
| Z-02 | Dublettencheck über alle drei Listen. Unsichere Fälle kommen auf eine Prüfliste, nie automatisch zusammenlegen. | 1 |
| Z-03 | Handbuch `docs/handbuch.md`, laufend mitgeschrieben, als Grundlage für eine Video-Schulung | 1 |
| Z-04 | Veranstaltungen und Messen mit Teilnehmern | 3 |
