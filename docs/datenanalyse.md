# Datenanalyse (Phase 1) – VORENTWURF

Agent: analyst · Stand 21.12.2026 · Status: **unvollständig, wartet auf Excel-Dateien und Freigabe**

## 0. Datengrundlage

| Erwartet laut Prompt | Vorhanden |
|---|---|
| `daten/` mit drei anonymisierten Excel-Ausschnitten (Übersichtsliste, Kunden- und Projektliste, Bestellliste, je 20–30 Zeilen) | **fehlt**, `daten/` ist leer |
| – | `ergebnis_20261221_191411.jsonl`: 51 Zeilen, Ausgabe von `harmonize.py` (Ollama, llama3.1:8b) aus **einer** eingefügten Excel-Liste |

Die jsonl-Datei ist **keine Excel-Spalte-für-Spalte-Quelle**: Das Sprachmodell hat jede Zeile auf 6 eigene Felder verdichtet. Die Original-Spalten, ihre Namen und ihr Inhalt sind darin nicht mehr erkennbar. Eine verlässliche Zuordnung „Excel-Spalte → Feld“ ist daraus **nicht** möglich und wird hier bewusst nicht geraten.

Aus den Inhalten (Mailverlauf, Projektsumme, Auftragsnummer, Status) stammt die Datei vermutlich aus der **Kunden- und Projektliste**. Das ist eine Vermutung und muss bestätigt werden.

## 1. Spaltenzuordnung Excel → CRM-Feld

**Offen.** Wird ausgefüllt, sobald die drei Excel-Dateien in `daten/` liegen. Geplanter Aufbau je Liste:

| Liste | Excel-Spalte | Beispielwert (anonym) | CRM-Feld | Kennung | Bemerkung |
|---|---|---|---|---|---|
| Übersichtsliste | … | … | … | … | … |
| Kunden- und Projektliste | … | … | … | … | … |
| Bestellliste | … | … | … | … | … |

Vorläufige Zuordnung nur der 6 Ollama-Felder (nicht der Excel-Spalten):

| Ollama-Feld | Wahrscheinliches CRM-Feld | Kennung | Verlässlichkeit |
|---|---|---|---|
| `auftragsnummer` | Projektnummer bzw. Angebots-/Auftragsnummer | P-03, B-02 | niedrig, enthält häufig Datumswerte (siehe 5.) |
| `firma` | Firma (Kunde/Partner) | K-01, K-02 | mittel, viele Kürzel |
| `projektsumme_eur` | Budgetpreis bzw. Angebotssumme | P-05 | niedrig, Datumswerte und Platzhalter enthalten |
| `mail_zusammenfassung` | Eintrag im Kontaktverlauf | K-10 | mittel, KI-Zusammenfassung, Original fehlt |
| `status` | Projektphase | P-03 | niedrig, fast alles „offen“ |
| `naechster_schritt` | Aufgabe / Wiedervorlage | P-08, P-14 | niedrig, meist leer |

## 2. Fehlende Felder

Felder, die die Anforderungen verlangen und die in den 6 Ollama-Feldern nicht vorkommen (endgültig erst nach Sicht auf die Excel-Spalten):

- UID, Firmenbuchnummer, PLZ (K-02), Firmentyp (K-01), Konzern (K-06)
- Ansprechpartner mit Funktion, Telefon, E-Mail (K-05, K-07)
- Kundenstatus und Pflichtdatum „nächster Kontakt“ (K-08), A/B/C (K-11), Lead-Quelle (K-12)
- Projektbeteiligte mit Rollen (P-01), direkt/über Elektriker (P-04)
- Wahrscheinlichkeit, Marge, Vergabemonat, Umsetzungszeitraum (P-05)
- Verlustgrund, Mitbewerber, Vergabepreis (P-07)
- Verkäufer (P-08 bis P-11, B-01, W-02)
- Bestelldaten: Bestellnummer, Lieferant, Konditionen, EK, VK (B-01)

## 3. Nicht zuordenbare Spalten

Offen, bis die Excel-Dateien vorliegen.

## 4. Statuswerte

Vorkommende Werte in der jsonl (Vorgabe in `harmonize.py`: offen/angebot/verhandlung/beauftragt/abgeschlossen/unklar):

| Wert | Anzahl | Vorschlag Projektphase (P-03) |
|---|---|---|
| offen | 31 | nicht eindeutig: Anfrage, Lichtplanung, Angebot oder Verhandlung |
| Offen | 15 | wie „offen“ (Groß-/Kleinschreibung uneinheitlich) |
| abgeschlossen | 3 | Abgeschlossen, in einem Fall laut Text eigentlich storniert → Verloren? |
| beauftragt | 1 | Auftrag |
| angebot | 1 | Angebot |

Die Statuswerte sind vom Sprachmodell gesetzt, nicht aus einer Excel-Spalte. Welche Statuswerte im Original vorkommen, ist offen. Die Kundenstatus aus K-08 (Angebot, Chance, Interesse, Kontakt halten, derzeit kein Bedarf) kommen gar nicht vor.

## 5. Auffälligkeiten

1. **Datumswerte im Feld `auftragsnummer`:** Etwa ein Drittel der Einträge sind Daten, entweder `TT.MM.JJJJ` (z. B. 25.06.2021) oder `JJMMTT` (z. B. 210625). Vermutlich hat das Modell eine Datumsspalte mit der Auftragsnummer verwechselt.
2. **Mehrere Nummernformate:** dreistellige Zahlen (z. B. 335, 442, 497, 504), ein sprechendes Format `XXX-XXX-JJ-NNNN` und Mischwerte wie „210701: 1647-tel …“. Die Nummer 497 kommt bei mehreren Firmen vor.
3. **Datumswerte in `projektsumme_eur`:** mehrere Werte wie 210624, 210702, 210713, 210718 sind Daten im Format JJMMTT, keine Beträge.
4. **Uneinheitliche Zahlenformate:** Komma und Punkt als Dezimaltrenner gemischt („10,00“ / „10.00“), Tausenderpunkt („210.708“), Text „null“ statt leer, Platzhalter wie 0 und 10.
5. **Kürzel statt Firmen:** „WT“ steht in 26 von 51 Zeilen im Feld `firma`, „ULC“ in 5. Das sind vermutlich Mitarbeiter-Kürzel (Verkäufer), nicht Firmen. Dazu Mischformen „TW/Firmenname“ (Kürzel + Firma).
6. **Dieselbe Firma in mehreren Schreibweisen:** z. B. „X Bau“ und „X“, oder Konzernname plus Projektname plus Gesellschaft in einem Feld. Typischer Fall für den Dublettencheck (Z-02).
7. **Dieselbe Summe dreimal** (198.725,00) bei verschiedenen Zeilen: vermutlich ein Projekt mit mehreren Verlaufseinträgen, also eine Zeile je Kontakt statt je Projekt.
8. **Zeile = Verlaufseintrag:** Viele Zeilen sind einzelne Notizen zu einem Projekt („Fahrzeughalle besichtigt“, „Telefonat …“). Für das CRM heißt das: eine Excel-Zeile ist nicht ein Projekt, sondern ein Eintrag im Kontaktverlauf (K-10).
9. **Zeitraum:** Datumswerte liegen alle im Juni/Juli 2021, also ein alter Ausschnitt.
10. **Echte Firmennamen:** Die jsonl enthält offenbar nicht anonymisierte Firmennamen. Deshalb sind sie in diesem Dokument nicht zitiert, und die Datei ist von Git ausgeschlossen.

## 6. Offene Fragen an Samuel

1. Bitte die drei anonymisierten Excel-Ausschnitte als `.xlsx` in `daten/` legen. Ohne sie kann die Spaltenzuordnung nicht erstellt werden.
2. Aus welcher Liste stammen die 51 Zeilen der jsonl?
3. Sind „WT“, „TW“, „ULC“ Mitarbeiter-Kürzel? Wenn ja: Welche Kürzel gibt es, und wer ist Verkäufer?
4. Steht in der Kunden- und Projektliste eine Zeile je Projekt oder je Kontakt/Notiz?
5. Welche Bedeutung haben die dreistelligen Nummern (z. B. 497)? Projektnummer, Angebotsnummer oder etwas anderes?
6. Soll die jsonl weiter verwendet werden, oder ersetzt der direkte Import aus Excel (Z-01) sie vollständig?
