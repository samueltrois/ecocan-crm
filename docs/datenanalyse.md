# Datenanalyse (Phase 1)

Agent: analyst · Stand 21.12.2026 · Status: **Liste 1 fertig zur Freigabe · Liste 2 und 3 folgen**

## 0. Datengrundlage und Abweichung vom Prompt

| Liste | Quelle | Stand |
|---|---|---|
| 1 – Kunden- und Projektliste (Annahme, siehe Frage 1) | `ergebnis_20261221_191411.jsonl`, 51 Zeilen, von `harmonize.py` mit Ollama (llama3.1:8b) aus den eingefügten Excel-Zeilen erzeugt | **analysiert** |
| 2 – Übersichtsliste | – | folgt, sobald der Prototyp für Liste 1 läuft |
| 3 – Bestellliste | – | folgt, sobald der Prototyp für Liste 1 läuft |

**Abweichung (von Samuel am 21.12.2026 so entschieden):** Phase 1 wird zuerst nur für Liste 1 abgeschlossen, und zwar auf Basis der harmonisierten jsonl statt der Original-Excel-Datei. Folgen:

- Die Zuordnung bezieht sich auf die **6 Ollama-Felder**, nicht auf die Original-Excel-Spalten. Sobald die Original-Excel von Liste 1 in `daten/` liegt, wird Abschnitt 1 um die echten Spalten ergänzt.
- Z-01 und Z-02 (Import und Dublettencheck über **alle drei** Listen) sind erst erfüllt, wenn Liste 2 und 3 nachgezogen sind.
- Die jsonl enthält nicht anonymisierte Firmen- und Personennamen. In diesem Dokument werden sie nicht zitiert, sondern über die Zeilennummer (Z1 bis Z51) angesprochen.

## 1. Zuordnung der Felder zum CRM

Eine jsonl-Zeile enthält mehrere Informationen. Sie wird beim Import auf diese CRM-Objekte aufgeteilt:

| jsonl-Feld | Tatsächlicher Inhalt | CRM-Objekt.Feld | Kennung | Regel für den Import |
|---|---|---|---|---|
| `auftragsnummer` | gemischt: Projektnummer (3-stellig), Lieferanten-/Kunden-Referenz, **Datum** (TT.MM.JJJJ oder JJMMTT) | `Projekt.nummer` **oder** `Verlaufseintrag.datum` | P-03, K-10 | 3-stellige Zahl → Projektnummer; Datum → Datum des Verlaufseintrags; sonstiges → `Projekt.fremdreferenz` |
| `firma` | Firmenname, **Mitarbeiter-Kürzel** (WT, ULC), Mischform „Kürzel/Name“ oder Projektnummer | `Firma.name` bzw. `Verlaufseintrag.erfasst_von` bzw. `Ansprechpartner` | K-01, K-02, K-05, K-10 | Kürzel → Mitarbeiter; „TW/Name“ → Mitarbeiter TW + Firma/Person „Name“; Zahl → Projektnummer |
| `projektsumme_eur` | Betrag, **Datum** (JJMMTT), Platzhalter (0, 10) | `Projekt.budgetpreis` | P-05 | 6-stellige Zahl im Bereich 2101xx–2112xx → Datum, nicht Betrag; 0 und 10 → leer, auf Prüfliste |
| `mail_zusammenfassung` | Notiz oder Mail-Inhalt (KI-Zusammenfassung) | `Verlaufseintrag.text` | K-10 | Text übernehmen, Quelle „Import Liste 1“ |
| `status` | vom Modell gesetzt, fast immer „offen“ | `Projekt.phase` | P-03 | siehe Abschnitt 4; nur eindeutige Fälle übernehmen, sonst Prüfliste |
| `naechster_schritt` | ToDo aus dem Text | `Aufgabe.titel` (Wiedervorlage) | P-08, P-14 | als Aufgabe anlegen, Fälligkeit offen → Prüfliste |

Zusätzlich im Freitext erkennbar und beim Import herauszulösen:

| Muster im Text | Bedeutung (Annahme) | CRM-Objekt | Kennung | Beispiel-Zeilen |
|---|---|---|---|---|
| `AG3459`, `AG3457_Rev1`, `AG10001`–`AG10005` | Angebotsnummer (vermutlich Lexware) | `Angebot.lexware_nummer` | A-01 | Z16, Z17, Z26, Z30, Z42, Z48 |
| `PN380` | Projektnummer | `Projekt.nummer` | P-03 | Z7 |
| `JJMMTT: HHMM-tel Kürzel/Person`, `HHMM_ema_Person` | Telefonat bzw. E-Mail mit Uhrzeit | `Verlaufseintrag.art` (Telefon/E-Mail), `.zeitpunkt` | K-10, K-17 | Z17, Z24, Z47 |
| `WVL TW: 210924` | Wiedervorlage für TW am 24.09.2021 | `Wiedervorlage.faellig_am`, `.verantwortlich` | P-08 | Z27 |
| `ToDo TW: …` | Aufgabe für TW | `Aufgabe` | P-14 | Z4 |
| `RM` | Rückmeldung | – (Abkürzung im Text belassen) | – | Z46, Z47 |
| „Auftrag erhalten“, „storniert“, „Projekt geschlossen“ | Projektausgang | `Projekt.phase` | P-03, P-07 | Z12, Z2, Z19, Z21, Z32, Z33 |
| Nennung eines Mitbewerbers / „hat sich für … entschieden“ | Verlust an Mitbewerber | `Projekt.mitbewerber`, `.verlustgrund` | P-07 | Z5, Z25 |
| „wir als [Elektrikerfirma] haben das Projekt erhalten“ | Elektriker als Beteiligter | `Projektbeteiligung.rolle = Elektriker` | P-01, P-04 | Z43 |

## 2. Fehlende Felder

Von den Anforderungen verlangt, in Liste 1 nicht vorhanden. Sie müssen nach dem Import gepflegt werden oder kommen aus Liste 2 und 3:

| Feld | Kennung | Erwartete Quelle |
|---|---|---|
| UID, Firmenbuchnummer, Adresse, PLZ | K-02, K-18 | Liste 2 (Übersichtsliste) oder Nachpflege / K-16 |
| Firmentyp (Kunde, Interessent, Lieferant, Partner) | K-01 | Liste 2 oder Nachpflege |
| Konzernzugehörigkeit | K-06 | Nachpflege (Z13–Z15 deuten auf einen Konzern hin) |
| Ansprechpartner mit Telefon und E-Mail | K-05 | Liste 2 |
| Kundenstatus und „nächster Kontakt“ | K-08 | Nachpflege; Import setzt Pflichtdatum vorläufig, siehe Frage 6 |
| A/B/C, Lead-Quelle | K-11, K-12 | Nachpflege |
| Verkäufer je Projekt | P-08 – P-11 | aus Kürzel ableitbar, wenn Frage 3 geklärt |
| Wahrscheinlichkeit, Marge, Vergabemonat, Umsetzungszeitraum | P-05 | Nachpflege (Z17, Z34 nennen einen Umsetzungsmonat im Text) |
| Projektname | P-03 | fehlt als Feld; nur im Text (z. B. „Werkzeugbau“, „Fahrzeughalle“) |
| Bestellnummer, Lieferant, EK, VK, Konditionen | B-01 | Liste 3 (Bestellliste) |

## 3. Nicht zuordenbare Inhalte

| Zeilen | Problem |
|---|---|
| Z49, Z50, Z51 | Nummer und Summe vorhanden, aber kein Text, kein Status: Bezug unklar |
| Z45 | Feld `firma` enthält nur die Zahl 494 (Projektnummer?), Firma fehlt |
| Z9, Z16, Z22, Z24, Z37 – Z40, Z44, Z49 | Firma fehlt (nur Kürzel WT), aber Projektnummer vorhanden: über die Projektnummer zuordenbar, wenn eine andere Zeile dieselbe Nummer mit Firma hat |
| Z1, Z2, Z5, Z6, Z10, Z18, Z19, Z21, Z25, Z27, Z28, Z31, Z41, Z47, Z48, Z50 | Firma fehlt, nur Kürzel WT, keine Projektnummer: ohne Original-Excel keiner Firma zuordenbar |
| Z32 – Z36 | Firma fehlt, nur Kürzel ULC, keine Projektnummer |
| Z18, Z20, Z22 – Z24 | Summe 10 bzw. 10,00: vermutlich Platzhalter, kein Betrag |

**Ergebnis:** In 32 von 51 Zeilen ist keine Firma erkennbar (26× WT, 5× ULC, 1× nur Zahl); 10 davon haben immerhin eine Projektnummer. Diese Zeilen können nur über die Projektnummer oder mit der Original-Excel einer Firma zugeordnet werden. Sie kommen beim Import auf die Prüfliste (Z-02) und werden nicht geraten.

## 4. Statuswerte und Abbildung auf die Projektphasen (P-03)

| Wert in jsonl | Anzahl | Abbildung | Begründung |
|---|---|---|---|
| offen / Offen | 46 | **nicht automatisch**; Vorschlag aus dem Text, Bestätigung auf der Prüfliste | Groß-/Kleinschreibung uneinheitlich, inhaltlich alle Phasen von Anfrage bis Verhandlung |
| beauftragt | 1 | Auftrag | eindeutig (Z12) |
| angebot | 1 | Auftrag | Text sagt „Auftrag erhalten“ (Z33), Status ist falsch |
| abgeschlossen | 3 | Z2: Verloren (storniert); Z19, Z21: Verloren oder Abgeschlossen, Frage 7 | „storniert“ und „Projekt geschlossen“ ist kein Abschluss mit Auftrag |

Phasen-Vorschlag aus dem Text (für die Prüfliste):

| Text enthält | Vorschlag Phase |
|---|---|
| „Preisanfrage“, „Rückfrage“, „Besichtigung“ | Anfrage |
| „Lichtplanung“, „Planung“, „Pläne“ | Lichtplanung |
| „Angebot … übermittelt / gesandt“, „Angebotslegung“, „Anbot“ | Angebot |
| „Nachlass“, „keine Einigung“, „Preis/Leistung“ | Verhandlung |
| „Auftrag erhalten“, „Bestellung auslösen“ | Auftrag |
| „storniert“, „hat sich für … entschieden“ | Verloren (mit Verlustgrund P-07) |

Kundenstatus nach K-08 (Angebot, Chance, Interesse, Kontakt halten, derzeit kein Bedarf) kommen in Liste 1 nicht vor. Vorschlag: aus der höchsten offenen Projektphase je Firma ableiten (Angebot/Verhandlung → „Angebot“, Anfrage/Lichtplanung → „Chance“, nur Verlust/geschlossen → „derzeit kein Bedarf“), auf der Prüfliste bestätigen.

## 5. Auffälligkeiten

1. **Eine Zeile ist ein Kontakt, kein Projekt.** Dieselbe Projektnummer kommt mehrfach vor (497 in Z9, Z11, Z16, Z37, Z44; 499 in Z15, Z43; 494 in Z40, Z45). Z13–Z15 nennen dieselbe Summe 198.725,00 und dasselbe Bauvorhaben. Liste 1 ist also ein **Kontaktverlauf**. Daraus werden beim Import Firma + Projekt + mehrere Verlaufseinträge, nicht 51 Projekte. Das ist der Kern von „jede Information nur einmal“.
2. **Datumswerte in falschen Feldern:** 34 von 51 Werten in `auftragsnummer` sind Daten (Format `TT.MM.JJJJ` oder `JJMMTT`), dazu 6 Daten in `projektsumme_eur` (Z9, Z27, Z29, Z34, Z37, Z40, z. B. 210624, „210.708“). Ursache: Ollama hat eine Datumsspalte falsch zugeordnet.
3. **Zwei Datumsformate** im Original: `JJMMTT` (z. B. 210924) als EcoCan-Kurzschreibweise im Text und `TT.MM.JJJJ`. Der Import muss beide lesen.
4. **Zahlenformate gemischt:** Komma und Punkt als Dezimaltrenner, Tausenderpunkt, Text „null“, Python-`None`.
5. **Mitarbeiter-Kürzel im Feld Firma:** WT (26×), ULC (5×), TW (in Mischformen). WT taucht auch im Text als Gesprächspartner auf („E-Mail an WT“, „Telefonat mit WT“).
6. **Dieselbe Firma in mehreren Schreibweisen:** Z7/Z8 (mit und ohne „Bau“), Z13–Z15 (Konzern, Tochtergesellschaft und Projektname in einem Feld), Z46/Z47 (einmal als Firma, einmal im Text). Kandidaten für die Dubletten-Prüfliste.
7. **Personen als Firma:** Z17 und Z46 führen eine Person (Nachname, teils Vorname) im Feld Firma. Ob Firma oder Ansprechpartner, ist offen (Frage 4).
8. **Persönliche Angaben im Text:** z. B. Arbeitsbelastung eines Ansprechpartners (Z5), Entschuldigung (Z31). Nach K-21 werden private Angaben nur übernommen, wenn sie geschäftlich relevant sind. Vorschlag: Texte vollständig übernehmen (es sind Geschäftsnotizen), sensible Daten im Sinn der DSGVO sind keine enthalten.
9. **Zeitraum:** alle Datumswerte zwischen 10.06.2021 und 23.07.2021, also Geschäftsjahr 2020/21 und 2021/22 (Grenze 1.7., B-03).
10. **Leere Zeilen:** Z49–Z51 ohne Text.

## 6. Offene Fragen an Samuel

1. Stammen die 51 Zeilen aus der **Kunden- und Projektliste**?
2. Sind **3-stellige Nummern** (103 bis 504) und „PN380“ eure Projektnummern?
3. Wer sind **WT, TW und ULC**? Welche davon sind Verkäufer (für P-08 bis P-11)?
4. Z17 und Z46: Sind die Personennamen im Feld Firma **Privatkunden/Einzelunternehmer** oder **Ansprechpartner** einer Firma?
5. Sind `AG…`-Nummern eure **Lexware-Angebotsnummern**?
6. „Nächster Kontakt“ ist Pflicht (K-08). Welches Datum soll der Import setzen, wenn keines bekannt ist? Vorschlag: Importdatum + 14 Tage, damit alle Firmen in „Heute anrufen“ (K-09) auftauchen.
7. „Projekt geschlossen“ (Z19, Z21): **Verloren** oder **Abgeschlossen** (mit Auftrag)?
8. Für die 32 Zeilen ohne Firma: Kannst du die **Original-Excel von Liste 1** mit Kopfzeile in `daten/` legen? Dann lassen sich die Firmen sauber zuordnen, statt sie einzeln auf der Prüfliste zu klären.
