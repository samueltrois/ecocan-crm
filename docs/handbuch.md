# EcoCan CRM – Handbuch

Stand: 25.12.2026 [Z-03]. Dieses Handbuch wird laufend mitgeschrieben. Es ist zugleich die Grundlage für die Video-Schulung (Drehplan in Anhang A).

**So lesen Sie das Handbuch**

- Knöpfe, Menüpunkte und Felder stehen **fett**, genau so wie in der Oberfläche.
- „→“ heißt: danach drücken Sie das Nächste.
- Alle Namen und Zahlen in den Beispielen sind erfunden.
- *Testmodus* heißt: Die Funktion ist gebaut, arbeitet aber nur mit Beispieldaten. Es geht nichts nach außen.
- „Startwert“ heißt: ein Vorschlag, den EcoCan noch bestätigen oder ändern kann.
- Die Kürzel am Kapitelende (z. B. K-02) verweisen auf die Liste der Anforderungen.

**Inhalt**

1. [Was schon echt läuft und was nicht](#1-was-schon-echt-läuft-und-was-nicht)
2. [Erste Schritte](#2-erste-schritte)
3. [Täglicher Ablauf je Rolle](#3-täglicher-ablauf-je-rolle)
4. [Firmen und Personen](#4-firmen-und-personen)
5. [Sprachnotiz](#5-sprachnotiz)
6. [Leads](#6-leads)
7. [Projekte und Pipeline](#7-projekte-und-pipeline)
8. [Wiedervorlagen, Anrufliste und Aufgaben](#8-wiedervorlagen-anrufliste-und-aufgaben)
9. [Angebote mit Mindestmarge und Freigabe](#9-angebote-mit-mindestmarge-und-freigabe)
10. [Bestellungen und Lieferungen](#10-bestellungen-und-lieferungen)
11. [Rechnungen und Nachkalkulation](#11-rechnungen-und-nachkalkulation)
12. [Mailings](#12-mailings)
13. [Karte und Tour](#13-karte-und-tour)
14. [Auswertungen und Monatsbericht](#14-auswertungen-und-monatsbericht)
15. [Verwaltung und Rechte](#15-verwaltung-und-rechte)
16. [Datenschutz](#16-datenschutz)
17. [Veranstaltungen (folgt)](#17-veranstaltungen-folgt)
18. [Import und Prüfliste (folgt)](#18-import-und-prüfliste-folgt)
- [Anhang A: Drehplan für die Video-Schulung](#anhang-a-drehplan-für-die-video-schulung)
- [Anhang B: Testanleitung](#anhang-b-testanleitung)
- [Anhang C: Für die Technik](#anhang-c-für-die-technik)

---

## 1. Was schon echt läuft und was nicht

Solange Anbindungen im Testmodus sind, steht oben ein gelbes Band: „Testmodus: … Anbindungen arbeiten mit Beispieldaten, ohne Verbindung nach außen.“ Mit **Welche?** sehen Sie die Liste.

| Funktion | Stand |
|---|---|
| Firmen, Personen, Projekte, Angebote, Bestellungen, Rechnungen, Auswertungen, Rechte, Datenschutz | läuft echt |
| E-Mails und Kalender aus Outlook | Testmodus |
| Versand von E-Mails (Angebote, Nachfass, Mailings, Monatsbericht) | Testmodus, es kommt keine E-Mail an |
| Künstliche Intelligenz: Sprachnotiz auswerten, Verlauf zusammenfassen, Lieferanten-PDF auslesen, Abschlusschance, Hinweise im Monatsbericht | Testmodus |
| Spracherkennung (Sprache zu Text) | Testmodus |
| Firmendaten aus dem Internet, UID-Prüfung | Testmodus |
| Telefonanlage (Anrufer erkennen) | Testmodus |
| Koordinaten und Routen für die Karte | Testmodus |
| Anfragen von der Website | Testmodus |
| Lexware | Datei zum Importieren wird echt erzeugt. Ob sie zu Ihrer Lexware-Version passt, ist noch offen. Es gibt keine direkte Verbindung. |
| Claude-App am Handy verbinden | noch nicht möglich |
| Veranstaltungen, Import und Prüfliste | Menüpunkt vorhanden, Seite noch leer |

---

## 2. Erste Schritte

### Wozu

Sie melden sich an, finden sich zurecht und wissen, was Sie mit Ihrer Rolle sehen.

### Schritt für Schritt: Anmelden

1. Öffnen Sie im Browser die Adresse, die Sie vom Innendienst bekommen haben.
2. Geben Sie bei **Benutzername oder E-Mail** Ihre E-Mail-Adresse ein.
3. Geben Sie Ihr **Passwort** ein.
4. Drücken Sie **Anmelden**.

Ihr Passwort bekommen Sie von der Person, die die Benutzer verwaltet. Ändern Sie es gleich beim ersten Mal:

1. Drücken Sie rechts oben auf Ihr Benutzermenü.
2. **Passwort ändern**.
3. **Bisheriges Passwort**, **Neues Passwort** (mindestens 8 Zeichen) und **Neues Passwort wiederholen** ausfüllen.
4. **Passwort ändern** drücken. Andere angemeldete Geräte werden dabei abgemeldet.

Zum Beenden: Benutzermenü → **Abmelden**. Nach 12 Stunden endet die Anmeldung von selbst.

### Schritt für Schritt: Am Handy

- Unten ist eine Leiste mit **Heute**, **Firmen**, **Projekte**, **Aufgaben** und **Mehr**.
- Unter **Mehr** finden Sie alle anderen Bereiche.
- Rechts unten schwebt der Knopf **Sprachnotiz**. Er ist auf jeder Seite da.
- Listen erscheinen als Karten statt als Tabelle.

### Schritt für Schritt: Am PC

- Links steht das Menü mit allen Bereichen, die Sie benützen dürfen.
- Der Knopf **Sprachnotiz** ist oben in der Kopfzeile.
- Ein Klick auf **EcoCan CRM** führt zur Startseite.
- Die Glocke **Benachrichtigungen** zeigt, was neu ist: Freigaben, fällige Wiedervorlagen, Fristen, Garantieabläufe, angenommene Angebote. Klick auf einen Eintrag öffnet die passende Seite. **Alle als gelesen markieren** räumt auf.

### Hilfe

Im Menü unter **Hilfe** steht dieses Handbuch. Am Handy finden Sie **Hilfe** unter **Mehr**.

### Rollen und was sie sehen

Jede Person hat eine Rollenvorlage. Einzelne Rechte können je Person abweichen (Kapitel 15). Was Sie nicht dürfen, sehen Sie nicht im Menü oder ohne Knopf zum Ändern. Die Vorlagen sind Startwerte.

| | Geschäftsführung | Verkauf | Innendienst/Technik | Externe Akquise |
|---|---|---|---|---|
| Alle Firmen lesen | ja | ja | ja | ja |
| Neue Firma | nur vorschlagen | nur vorschlagen | **anlegen** und Vorschläge freigeben | nur vorschlagen |
| Firmen und Projekte bearbeiten | ja | ja | ja | nein |
| Einkaufspreise sehen | ja | ja | ja | ja |
| Angebote und Bestellungen bearbeiten | ja | ja | ja | nein |
| Mindestmarge freigeben | ja | nein | nein | nein |
| Rechnungen erfassen | ja | nein | ja | nein |
| Provisionen festlegen | ja | nein | nein | nein |
| Auswertungen | alle Zahlen | eigene Zahlen | eigene Zahlen | nein |
| Monatsbericht | ja | nein | nein | nein |
| Mailings | ja | nein | ja | nein |
| Benutzer, Einstellungen, Datenschutz, Protokoll | ja | nein | nein | nein |

### Häufige Fragen

**„Benutzername oder Passwort ist falsch.“ Was tun?** Achten Sie auf Groß- und Kleinschreibung. Klappt es nicht, lassen Sie sich ein neues Passwort setzen.

**Die Anmeldung ist gesperrt. Warum?** Es gab zu viele falsche Versuche, als Startwert 5 in 15 Minuten. Die Anmeldeseite nennt den Grund und sagt, wie lange Sie warten müssen. Bis dahin hilft auch das richtige Passwort nicht. Die Sperre kann auch Kolleginnen und Kollegen im selben Netz treffen. Warten Sie die Zeit ab und probieren Sie es dann in Ruhe.

**Mir fehlt ein Menüpunkt.** Dann fehlt Ihnen das Recht. Fragen Sie die Geschäftsführung.

**Gibt es die Oberfläche auf Italienisch?** Auf der Anmeldeseite gibt es eine Auswahl **Sprache**. Maßgeblich und in diesem Handbuch beschrieben ist Deutsch.

*Anforderungen: R-01, R-02 (dazu technisch T-01, T-04)*

---

## 3. Täglicher Ablauf je Rolle

### Verkauf (meist am Handy)

1. **In der Früh:** Startseite **Heute anrufen** öffnen. **Nur meine** wählen. Rote Einträge zuerst.
2. Auf die Telefonnummer drücken und anrufen.
3. Nach dem Gespräch **Nächster Kontakt** neu setzen, z. B. **In zwei Wochen**.
4. **Aufgaben** öffnen: fällige Projekte und eigene Aufgaben anschauen.
5. **Nach jedem Besuch:** **Sprachnotiz** drücken, zwei Sätze sagen oder eintippen, prüfen, **Bestätigen und speichern**.
6. **Am Abend:** Die Glocke anschauen. Wurde ein Angebot freigegeben oder angenommen?

### Innendienst/Technik (am PC)

1. **Freigaben** öffnen: neue Firmen und Ansprechpartner prüfen. Achten Sie besonders auf ähnliche Firmen.
2. **Leads-Eingang** öffnen: neue Anfragen umwandeln oder verwerfen.
3. Angebote vorbereiten, exportieren und versenden.
4. Aus angenommenen Angeboten Bestellungen anlegen.
5. Lieferungen und Rechnungen erfassen.

### Geschäftsführung

1. Die Glocke und **Freigaben** → **Mindestmarge** anschauen und entscheiden.
2. **Auswertungen** → **Übersicht**: Ist gegen Soll und die Ampel je Verkäufer.
3. Bei roter Ampel: **Meine Wiedervorlagen und Aufgaben** öffnen und bei **Wessen Liste** die Person wählen.
4. Am Monatsanfang: **Berichte** öffnen und den Monatsbericht lesen.

### Externe Akquise

1. Mit der **Suche** unter **Firmen** nachsehen, ob es die Firma schon gibt.
2. Wenn nicht: **Firma vorschlagen**.
3. Tipps über die **Sprachnotiz** melden. Mit dieser Rolle werden nur Tipps (Leads) und Vorschläge für Ansprechpartner übernommen.
4. Unter **Meine Vorschläge** nachsehen, was daraus geworden ist.

*Anforderungen: K-04, K-09, P-08, R-01*

---

## 4. Firmen und Personen

### Wozu

Jede Firma und jede Person gibt es genau einmal. Alles, was dazugehört, hängt an der Firma: Ansprechpartner, Projekte, Angebote, Bestellungen, Notizen, E-Mails, Dokumente.

### Schritt für Schritt: Firma finden

1. **Firmen** öffnen.
2. Bei **Suche** den Namen eintippen. „GmbH“ können Sie weglassen. Auch UID und Firmenbuchnummer funktionieren.
3. Bei Bedarf filtern: Firmentyp, Status, A/B/C, Lead-Quelle, Konzern, Betreuer.
4. Firma anklicken.

### Schritt für Schritt: Neue Firma anlegen oder vorschlagen

Im Menü steht **Firma anlegen** oder, ohne dieses Recht, **Firma vorschlagen**. Das Formular ist dasselbe.

1. Auf Wunsch zuerst **Aus dem Internet übernehmen**: Name oder Website eingeben → **Suchen** → **Daten übernehmen**. Prüfen Sie die Daten danach selbst. (*Testmodus*)
2. Den Firmennamen eintippen. Schon beim Tippen erscheinen ähnliche Firmen. Ist Ihre Firma dabei, öffnen Sie diese und hören hier auf.
3. Firmentyp wählen, mehrere sind möglich, z. B. Kunde und Partner.
4. Pflicht sind Firmenname, **Status** und **Nächster Kontakt**.
5. Wenn bekannt: Betreuer, Klassifizierung A/B/C, Lead-Quelle, Konzern, UID-Nummer, Firmenbuchnummer, Adresse, Telefon, E-Mail, Website.
6. Bei einer Gemeinde das Häkchen **Gemeinde (ohne UID und Firmenbuchnummer)** setzen.
7. Gibt es ähnliche Firmen und es ist trotzdem eine andere? Dann das Häkchen setzen: „Ich habe die ähnlichen Firmen geprüft. Es ist eine andere Firma, trotzdem neu anlegen.“
8. **Firma anlegen** oder **Vorschlag einreichen**.

Gibt es die UID oder die Firmenbuchnummer schon, sperrt das Programm. Bei Gemeinden prüft es Name und PLZ. Das ist Absicht.

### Schritt für Schritt: Vorschläge freigeben (Innendienst)

1. **Freigaben** öffnen und die Art wählen: **Firmen**, **Neue Ansprechpartner** oder **Geänderte Ansprechpartner**.
2. Bei Firmen: ähnliche Firmen anschauen. Gibt es welche, ist ein Häkchen Pflicht.
3. Bei Ansprechpartnern die Frage **Gibt es die Person schon?** beantworten: vorhandene Person wählen oder **Nein, neue Person anlegen**.
4. **Kommentar (optional)** eintragen.
5. **Freigeben** oder **Ablehnen**.

Wer vorgeschlagen hat, sieht das Ergebnis unter **Meine Vorschläge** und bei der Glocke.

### Schritt für Schritt: Mit der Firmenseite arbeiten

Die Firma hat Reiter:

- **Stammdaten**: ändern mit **Stammdaten bearbeiten**.
- **Ansprechpartner**: siehe unten.
- **Projekte**: alle Projekte mit der Rolle der Firma.
- **Angebote**, **Bestellungen**, **Aufgaben und Termine**, **Reklamationen**.
- **Verlauf**: Art, Ansprechpartner, Betreff und Notiz eintragen → **Notiz speichern**. **Zusammenfassen** fasst den Verlauf zusammen (*Testmodus*).
- **E-Mails**: zugeordnete E-Mails, Filter Alle, Empfangen, Gesendet. Mit **Outlook verbinden** hängen Sie Ihr Postfach an (*Testmodus*).
- **Dokumente**: Datei wählen oder **Foto aufnehmen**, Kategorie wählen → **Hochladen**. Dieselbe Datei zweimal wird abgewiesen.
- **Änderungen**: wer hat was wann geändert (nur mit Recht).

### Schritt für Schritt: Ansprechpartner

**Neu:** Reiter **Ansprechpartner** → **Ansprechpartner anlegen**. Nur der Nachname ist Pflicht. Es gibt keine Obergrenze je Firma.

**Jemand wechselt die Firma:**

1. Bei der Person **Firmenwechsel** drücken.
2. Neue Firma suchen, Datum und Funktion eintragen.
3. **Wechsel speichern**.

Die Person geht zur neuen Firma mit. Bei der alten Firma steht sie unter **Ehemalige Ansprechpartner**. Der Verlauf dort bleibt erhalten.

### Schritt für Schritt: Konzerne

1. **Konzerne** → **Konzern anlegen** → Name eingeben → **Speichern**.
2. Bei jeder Gesellschaft in den Stammdaten **Gehört zu Konzern** wählen.
3. Den Konzern öffnen: Alle Gesellschaften und der gemeinsame Umsatz stehen auf einer Seite.

Beispiel: Die „Alpenhof Gruppe“ besteht aus der Alpenhof Logistik GmbH und der Alpenhof Kühllager GmbH. Beide bleiben eigene Kunden.

### Schritt für Schritt: Anrufe

1. Auf eine Telefonnummer drücken: Ihr Gerät wählt.
2. Unter **Anrufe** können Sie eine Nummer eingeben → **Prüfen**. Das Programm zeigt, wem sie gehört.
3. Beim Anruf in der Liste **Telefonnotiz** drücken und das Gespräch festhalten. Die Notiz landet im Verlauf der Firma.

Die automatische Anzeige von Anrufern läuft im *Testmodus*. Zum Üben gibt es dort den Knopf **Testanruf**. Er erscheint nur, solange die Telefonanlage im Testmodus ist.

### Häufige Fragen

**Warum kann ich eine Firma nur vorschlagen?** Damit keine Doppeleinträge entstehen, legen nur wenige Personen im Innendienst neue Firmen an.

**Was bedeuten die Status?** Angebot, Chance, Interesse, Kontakt halten, derzeit kein Bedarf. Danach wird die Anrufliste sortiert, Angebote stehen oben.

**Was heißt A/B/C?** Die Einteilung der Kunden nach Wichtigkeit. Sie dient zum Filtern und für Mailings.

**Werden auch private E-Mails übernommen?** Welche E-Mails später übernommen werden, ist noch zu entscheiden. Derzeit sehen Sie nur Beispieldaten.

*Anforderungen: K-01, K-02, K-03, K-04, K-05, K-06, K-07, K-08, K-10, K-11, K-12, K-13, K-14, K-16, K-17, P-02*

---

## 5. Sprachnotiz

### Wozu

Nach dem Besuch erzählen Sie kurz, was war. Das CRM macht daraus Notiz, Ansprechpartner, Lead und nächsten Termin. Gespeichert wird erst, wenn Sie bestätigen.

*Testmodus:* Spracherkennung und Auswertung arbeiten derzeit mit Beispieldaten. Zum Üben den Text besser eintippen.

### Schritt für Schritt

1. **Sprachnotiz** drücken.
2. Auf Wunsch die Firma wählen.
3. **Aufnahme starten**, sprechen, **Aufnahme beenden**. Oder **Text eintippen**.
4. **Auswerten**.
5. Die **Zusammenfassung** lesen.
6. Unter **Das wird gespeichert** jeden Punkt prüfen. Was nicht passt, abwählen.
7. Ist etwas falsch: **Korrigieren** → Text ändern → **Korrektur übernehmen**.
8. **Bestätigen und speichern**. Oder **Verwerfen**, dann wird nichts gespeichert.

Beispiel zum Eintippen:

> War gerade bei Alpenhof Kühllager. Herr Stefan Huemer ist neuer Einkaufsleiter. Tipp: Nachbarfirma Fleischwaren Lindner baut neue Halle. Nächster Besuch am 15.1.

Daraus werden: eine Notiz bei Alpenhof Kühllager, ein Ansprechpartner zur Freigabe, ein Lead und der nächste Kontakt.

### Häufige Fragen

**Das Mikrofon geht nicht.** Der Browser erlaubt es nur über eine sichere Adresse (https). Erlauben Sie das Mikrofon, wenn der Browser fragt. Sonst den Text eintippen.

**Wird meine Stimme gespeichert?** Nein. Die Aufnahme wird nicht gespeichert.

**Warum steht da „Nicht übernommen (Datenschutz)“?** Heikle Angaben, etwa über Krankheiten, speichert das CRM nicht. Sagen Sie so etwas am besten gar nicht dazu.

**Ich wurde unterbrochen.** Der Entwurf gilt 30 Minuten. Danach bitte neu auswerten.

**Geht das auch direkt in der Claude-App?** Noch nicht. Die Anbindung ist vorbereitet, die sichere Anmeldung dafür fehlt noch.

*Anforderungen: K-15, K-21*

---

## 6. Leads

### Wozu

Ein Lead ist ein Hinweis auf ein mögliches Geschäft: eine Anfrage von der Website oder ein Tipp aus einer Sprachnotiz. Hier wird entschieden, was daraus wird.

### Schritt für Schritt

1. **Leads-Eingang** öffnen. Vorgewählt sind die neuen Leads. Sie können nach Status und Lead-Quelle filtern.
2. Lead öffnen und lesen.
3. Steht dort **Diese Firma gibt es vielleicht schon**? Dann vergleichen und, wenn es passt, **Diese Firma verwenden**.
4. **Umwandeln** drücken.
5. **Vorhandene Firma** oder **Neue Firma** wählen.
6. Auf Wunsch die Häkchen setzen: **Anfrage als Notiz in den Verlauf der Firma übernehmen** und **Gleich ein Projekt anlegen**.
7. Bestätigen. Ohne das Recht, Firmen anzulegen, heißt der Knopf bei neuen Firmen **Vorschlag einreichen**.

Ist nichts dran: **Status ändern** → **Verworfen**. Sind Sie noch dran: **In Bearbeitung**.

### Häufige Fragen

**Kann ich einen Lead von Hand anlegen?** Einen eigenen Knopf dafür gibt es nicht. Sagen oder tippen Sie den Tipp in die **Sprachnotiz**, oder legen Sie die Firma gleich an.

**Kommen Website-Anfragen schon an?** Derzeit nur Beispiele (*Testmodus*).

**Wo sehe ich, welche Quelle gut läuft?** Unter **Auswertungen** → **Lead-Quellen & Verlust** (Geschäftsführung).

*Anforderungen: K-12, K-20*

---

## 7. Projekte und Pipeline

### Wozu

Ein Projekt sammelt alles zu einem Vorhaben: Beteiligte, Angebote, Bestellungen, Rechnungen, Fristen, Dokumente. Die Pipeline zeigt, was in welcher Phase steckt.

Phasen: Anfrage, Lichtplanung, Angebot, Verhandlung, Auftrag, Lieferung, Abgeschlossen, Verloren.

### Schritt für Schritt: Projekt anlegen

1. **Projekte und Pipeline** → **Projekt anlegen**.
2. Bezeichnung und Angaben eintragen: Budgetpreis, Wahrscheinlichkeit, Marge, geplanter Vergabemonat, geplante Umsetzung.
3. Bei einem offenen Projekt braucht es immer eine verantwortliche Person und ein Datum bei **Wiedervorlage am**.
4. Speichern.

### Schritt für Schritt: Phase ändern

1. Am PC die Ansicht **Pipeline**, am Handy die **Liste** verwenden. Filtern können Sie nach Phase und verantwortlicher Person.
2. Beim Projekt **Phase ändern** drücken und die neue Phase wählen. Karten ziehen geht nicht.
3. Verlangt das Programm eine Wiedervorlage, das Datum eintragen.
4. Bei **Verloren** den **Verlustgrund** wählen. Mitbewerber und **Vergabepreis** eintragen, wenn bekannt.
5. Speichern.

### Schritt für Schritt: Beteiligte und Rechnungsempfänger

1. Projekt öffnen → Reiter **Beteiligte** → **Beteiligte bearbeiten**.
2. **Firma hinzufügen**, dann Firma, Rolle und Ansprechpartner wählen.
3. Läuft die Rechnung über den Elektriker? Dann bei ihm **Rechnungsempfänger (fakturiert über diese Firma)** ankreuzen. Das geht nur bei einer Firma.
4. **Speichern**.

Fehlt eine Rolle, wählen Sie **Neuer Wert …**. Ohne das nötige Recht wird daraus ein Vorschlag.

### Schritt für Schritt: Provision aufteilen (Geschäftsführung)

1. Reiter **Provisionen** → **Provisionen bearbeiten**.
2. **Zeile hinzufügen**, Verkäufer oder Partnerfirma und Anteil eintragen.
3. Die Summe muss genau 100 % sein. Dann speichern.

Ohne Eintrag gehen 100 % an die verantwortliche Person.

### Schritt für Schritt: Ausschreibungen

1. Reiter **Ausschreibungen** → **Ausschreibung anlegen**.
2. **Bezeichnung**, **Abgabefrist (Datum)** und **Abgabefrist (Uhrzeit)** eintragen.
3. Bei **Erinnerung … Tage vorher** z. B. „7, 2“ eintragen → **Speichern**.
4. Nach der Abgabe: **Als abgegeben markieren**.

### Schritt für Schritt: Förderungen

1. Reiter **Förderungen** → **Förderung erfassen**.
2. **Förderprogramm**, **Status**, **Antragsfrist**, **Nachweisfrist** und Beträge eintragen → **Speichern**.
3. Den Status aktuell halten. An die Antragsfrist wird nur bei **Geplant** erinnert, an die Nachweisfrist nur bei **Beantragt** oder **Bewilligt**.

### Schritt für Schritt: Reklamation oder Garantiefall

1. Reiter **Reklamationen** beim Projekt oder bei der Firma → **Reklamation oder Garantiefall erfassen**.
2. **Art**, **Gemeldet am** und **Beschreibung** ausfüllen.
3. Bei **Lieferung** die passende Lieferung wählen. Das Programm zeigt, bis wann die Garantie läuft, und warnt, wenn sie vorbei ist. Erfassen können Sie den Fall trotzdem.
4. **Speichern**. Fotos kommen danach bei **Dokumente** dazu.

### Schritt für Schritt: Energie und Referenz

1. Reiter **Übersicht** → **Energie bearbeiten**.
2. Verbrauch alt und neu eintragen. Die Einsparung rechnet das Programm.
3. Hat der Kunde zugestimmt, ankreuzen: **Als Referenz freigegeben (Kunde hat der Nennung zugestimmt)**.
4. Ist das Projekt abgeschlossen, erscheint es in der **Referenzliste**. Dort **Als PDF herunterladen** oder **Als Excel herunterladen**.

### Häufige Fragen

**Was ist der gewichtete Umsatz?** Budget mal Wahrscheinlichkeit. Beispiel: 86.000 € mal 70 % ergibt 60.200 €. Die erwartete Marge steht getrennt daneben.

**Was ist die „KI-Schätzung der Abschlusschance“?** Eine zweite Meinung zur Schätzung des Verkaufs. Sie ersetzt sie nicht. (*Testmodus*)

**Warum steht keine CO₂-Einsparung da?** Dafür braucht es einen CO₂-Faktor. Er wird im Projekt eingetragen oder als Standard unter **Einstellungen** hinterlegt.

**Wo lege ich Pläne ab?** Im Reiter **Dokumente** des Projekts, auch Lichtberechnungen, Fotos und Datenblätter.

*Anforderungen: P-01, P-03, P-04, P-05, P-06, P-07, P-11, P-12, P-13, P-16, P-17, P-18, P-19, K-12*

---

## 8. Wiedervorlagen, Anrufliste und Aufgaben

### Wozu

Niemand wird vergessen. Jede Firma hat einen nächsten Kontakt, jedes offene Projekt eine Wiedervorlage.

- **Heute anrufen** = Firmen, die einen Anruf brauchen.
- **Wiedervorlagen** = Projekte, an denen Sie dranbleiben müssen.
- **Aufgaben und Termine** = alles andere mit Datum.

### Schritt für Schritt: Heute anrufen

1. **Heute anrufen** öffnen. **Alle** oder **Nur meine** wählen.
2. Die Liste ist nach Status sortiert, Angebote stehen oben. Rot ist überfällig.
3. Auf die Telefonnummer drücken und anrufen.
4. Danach **Nächster Kontakt** setzen: **Morgen**, **In einer Woche**, **In zwei Wochen**, **In einem Monat**. Oder ein Datum wählen → **Datum übernehmen**.

### Schritt für Schritt: Wiedervorlagen

1. **Meine Wiedervorlagen und Aufgaben** öffnen.
2. **Fällig bis heute** oder **Nächste 7 Tage** wählen.
3. **Zum Projekt** öffnet das Projekt.
4. Erledigt, aber noch offen? **Verschieben** → Notiz und neues Datum.

### Schritt für Schritt: Aufgabe oder Termin

1. In der Firma oder im Projekt den Reiter **Aufgaben und Termine** öffnen.
2. **Aufgabe oder Termin anlegen**, **Aufgabe** oder **Termin** wählen.
3. **Titel** eintragen. Ein Termin braucht auch Datum und Uhrzeit des Beginns.
4. **Verantwortlich** wählen → **Speichern**.
5. Wenn fertig: **Erledigt**. Irrtum? **Wieder öffnen**.

**Jetzt mit Outlook abgleichen** überträgt Einträge mit Datum in den Outlook-Kalender (*Testmodus*). Haben beide Seiten etwas geändert, gilt die jüngere Änderung.

### Häufige Fragen

**Was passiert, wenn ich eine Wiedervorlage liegen lasse?** Sie wird rot, und die Geschäftsführung bekommt eine Warnung. Ab 3 überfälligen (Startwert) wird Ihre Ampel rot.

**Kann ich eine Wiedervorlage löschen?** Nein. Ein offenes Projekt braucht immer eine. Verschieben Sie sie, oder schließen Sie das Projekt ab.

*Anforderungen: K-08, K-09, P-08, P-14, P-15*

---

## 9. Angebote mit Mindestmarge und Freigabe

### Wozu

Sie kalkulieren das Angebot im CRM. Lexware bleibt für das Angebots-Dokument. Unter der Mindestmarge (Startwert 20 %) geht kein Angebot ohne Zustimmung der Geschäftsführung hinaus.

### Überblick

Kalkulieren → bei Bedarf Freigabe holen → nach Lexware exportieren → PDF aus Lexware hochladen und versenden → nachfassen → Kunde nimmt an → Bestellung anlegen.

### Schritt für Schritt: Angebot anlegen

1. **Angebote** → **Angebot anlegen**.
2. Firma wählen. Projekt und Ansprechpartner dazu, wenn es sie gibt.
3. Ohne Projekt den Vertriebsweg wählen (direkt oder über Elektriker). Er bestimmt den Aufschlag.
4. Datum und Gültigkeit können leer bleiben. Dann gilt heute und 30 Tage (Startwert).
5. **Textbaustein einfügen …** hilft bei Einleitung und Schlusstext.
6. **Angebot anlegen**. Die Nummer vergibt das Programm, z. B. A-2627-001.

### Schritt für Schritt: Positionen

1. **Position hinzufügen**.
2. Text eintragen oder **Artikel wählen**, dann Produktgruppe, Menge, Einheit und EK.
3. Aus EK und Faktor ergibt sich der VK. Faktor, VK und Rabatt können Sie ändern.
4. Unter **Ähnliche Positionen aus früheren Angeboten** sehen Sie frühere Preise. **Übernehmen** holt die Position.
5. **Positionen speichern**.

### Schritt für Schritt: Freigabe holen (Verkauf)

1. Steht im Angebot **Unter der Mindestmarge**? Dann ist der Versand gesperrt.
2. Zuerst die Positionen speichern.
3. **Freigabe anfordern** → **Begründung (optional)** eintragen → **Jetzt anfordern**.
4. Auf die Glocke warten.

### Schritt für Schritt: Freigabe entscheiden (Geschäftsführung)

1. **Freigaben** → **Mindestmarge**.
2. Angebot und Begründung ansehen.
3. **Freigeben** oder **Ablehnen**, auf Wunsch mit Kommentar.

Wichtig: Wird danach eine Position geändert, gilt die Freigabe nicht mehr.

### Schritt für Schritt: Nach Lexware übergeben

1. Im Angebot **Lexware-Export** → **Exportprofil** wählen → **Datei herunterladen**.
2. Die Datei in Lexware importieren.
3. Danach sind die Positionen im CRM gesperrt. Ein zweiter Export geht nur mit **Ja, erneut exportieren**.

Das endgültige Format hängt von der Lexware-Version ab und ist noch zu bestätigen.

### Schritt für Schritt: Versenden und nachfassen

1. **Per E-Mail versenden** → Vorlage und Empfänger wählen, Vorschau lesen.
2. **PDF aus Lexware hochladen**. Das CRM erzeugt selbst kein Angebots-PDF.
3. **Jetzt versenden** (*Testmodus*: Es kommt keine E-Mail an).
4. Danach erscheint die Karte **Nachfass und Annahme**. Erinnerungen an den Kunden sind nach 7 und 14 Tagen vorgesehen (Startwerte).
5. Hat sich der Kunde gemeldet? **Nachfass stoppen**.
6. Unter **Link zur Annahmeseite** können Sie mit **Link kopieren** den Link selbst weitergeben.

### Was der Kunde sieht

Der Kunde öffnet den Link, sieht nur Verkaufspreise, trägt **Ihr Name** ein, kreuzt „Ich nehme dieses Angebot verbindlich an.“ an und drückt **Angebot annehmen**. Sie bekommen eine Benachrichtigung. Dort gibt es den Knopf **Projekt auf Auftrag setzen**. Von selbst ändert sich die Phase nicht.

### Schritt für Schritt: Angebot duplizieren

1. Angebot öffnen → **Duplizieren**.
2. **Für Firma** wählen, bei Bedarf Projekt und Vertriebsweg.
3. Mit **Mengenfaktor** alle Mengen ändern oder je Zeile **Neue Menge** eintragen. 0 lässt die Zeile weg.
4. Preise: wie Vorlage übernehmen oder neu berechnen.
5. **Neues Angebot anlegen**.

### Schritt für Schritt: Lieferanten-PDF auslesen (*Testmodus*)

1. Im Angebot **Positionen aus Lieferanten-PDF (KI)** öffnen und die PDF wählen (höchstens 20 MB).
2. **Auslesen lassen** → **Zur Freigabe**.
3. Jede Zeile prüfen: Text, Menge, EK, Faktor. Falsche Zeilen weglassen.
4. **Positionen übernehmen** drücken (davor steht die Anzahl, z. B. „3 Positionen übernehmen“). Ohne diese Prüfung kommt nichts ins Angebot.

### Häufige Fragen

**Warum kann ich keine Positionen mehr ändern?** Das Angebot wurde schon exportiert. Duplizieren Sie es, wenn sich etwas ändert.

**Ich sehe keine Marge und keinen EK.** Dann ist für Sie **Einkaufspreise sehen** ausgeschaltet. Eine Freigabe können Sie trotzdem anfordern.

**Woher kommt der Faktor?** Aus **Produktgruppen und Faktoren**, je Vertriebsweg. Im Projekt lässt er sich im Reiter **Faktoren** anpassen. Mit **Faktoren neu anwenden** holen Sie geänderte Faktoren ins Angebot.

**Weiß ich, ob der Kunde die E-Mail geöffnet hat?** Nur ungefähr, und nur wenn die Geschäftsführung das einschaltet. Als Startwert ist es aus Datenschutzgründen aus.

*Anforderungen: A-01, A-02, A-03, A-04, A-05, A-06, A-07, A-08*

---

## 10. Bestellungen und Lieferungen

### Wozu

Die Bestellliste ersetzt die alte Excel-Liste. Jede Bestellung hat eine eigene Nummer, z. B. B-2627-001. „2627“ steht für das Geschäftsjahr 1.7.2026 bis 30.6.2027.

### Schritt für Schritt: Bestellung aus einem Angebot

1. Das angenommene Angebot öffnen → **Bestellung anlegen**.
2. Es erscheint je Lieferant eine Karte. Angaben prüfen, gewünschte Optionen ankreuzen.
3. Bestellung anlegen.

### Schritt für Schritt: Bestellung von Hand

1. **Bestellliste** → **Bestellung anlegen**.
2. Kunde und Lieferant wählen. Als Lieferant geht nur eine Firma mit dem Firmentyp „Lieferant“.
3. Projekt wählen oder leer lassen. Ohne Projekt ist es eine Nachbestellung.
4. Verkäufer prüfen, Bestelldatum, Liefertermin und Konditionen eintragen.
5. VK netto ist Pflicht. EK netto können Sie nachtragen.
6. Speichern.

### Schritt für Schritt: Lieferung erfassen

1. Bestellung öffnen → **Lieferung erfassen**.
2. Lieferdatum, Lieferscheinnummer und Umfang eintragen.
3. Bei Teillieferungen **Projekt der Lieferung** prüfen und den Anteil eintragen.
4. **Garantie in Monaten** prüfen: Startwert 24, 0 heißt keine Garantie.
5. War es die letzte? **Das war die letzte Lieferung** ankreuzen. Dann speichern.

Das Garantieende rechnet das Programm. Es erinnert 30 Tage vorher (Startwert).

### Schritt für Schritt: Filtern und vergleichen

1. In der **Bestellliste** das Geschäftsjahr wählen. Das laufende ist vorgewählt.
2. Nach Lieferstatus, Kunde, Lieferant, Verkäufer, Projekt, Konzern oder Datum filtern. **nur ohne Projekt (Nachbestellungen)** zeigt die Nachbestellungen.
3. Der **Vorjahresvergleich** zeigt **gleicher Zeitraum** oder **ganzes Jahr**.

### Häufige Fragen

**Warum lässt sich die Bestellung nicht stornieren?** **Stornieren** geht nur, solange keine Lieferung erfasst ist. Ein Grund ist Pflicht.

**Warum kann ich das Bestelldatum nicht ins andere Geschäftsjahr legen?** Die Nummer gehört zum Geschäftsjahr. Stornieren Sie und legen Sie neu an.

**Warum lässt sich der Kunde nicht mehr ändern?** Nach der ersten Lieferung sind Kunde und Lieferant fest.

*Anforderungen: B-01, B-02, B-03, P-18*

---

## 11. Rechnungen und Nachkalkulation

### Wozu

Nach dem Auftrag sehen Sie, was wirklich übrig blieb: Kundenrechnungen minus Lieferantenrechnungen ergibt die Materialmarge. Geschrieben werden Rechnungen weiter in Lexware. Hier werden sie nur eingetragen, und zwar von Innendienst oder Geschäftsführung.

### Schritt für Schritt

1. Projekt öffnen → Reiter **Rechnungen und Nachkalkulation** → **Rechnung erfassen**.
2. Bei **Art der Rechnung** **Kundenrechnung** oder **Lieferantenrechnung** wählen.
3. Firma wählen. Auf Wunsch die **Bestellung** dazu.
4. **Rechnungsnummer**, **Rechnungsdatum** und **Betrag netto (€)** eintragen. Eine Gutschrift ist ein negativer Betrag, z. B. -500.
5. **Speichern**.
6. Unter **Nachkalkulation** die **Materialmarge (Kunden − Lieferanten)** lesen.

Beispiel: Kundenrechnung 16.100 €, Lieferantenrechnung 10.620 €. Die Materialmarge ist 5.480 €. Darunter steht die Aufteilung je Verkäufer und Partner.

### Häufige Fragen

**Was heißt „vorläufig“?** Es fehlt noch die Kundenrechnung oder die Lieferantenrechnung. Die Marge kann sich also noch ändern.

**Die Nummer wird abgelehnt.** Diese Rechnung ist bei dieser Firma schon erfasst. Bearbeiten Sie die vorhandene.

**Ich habe mich vertippt.** **Bearbeiten** drücken. **Löschen** ist nur für Fehleingaben gedacht, und das Protokoll hält es fest.

*Anforderungen: P-10*

---

## 12. Mailings

### Wozu

Sie schreiben einer Zielgruppe, z. B. allen A-Kunden in einem Bundesland. Post bekommen nur Personen, die eingewilligt haben.

*Testmodus:* Es kommt derzeit keine E-Mail an.

### Schritt für Schritt: Einwilligung eintragen

1. Person öffnen → Abschnitt **Werbung und Mailings**.
2. **Einwilligung eintragen**. Nur, wenn es sie wirklich gibt. Das CRM merkt sich den Zeitpunkt, fragt aber nicht, woher sie stammt. Heben Sie den Nachweis auf, z. B. als Dokument bei der Firma.
3. Will die Person nichts mehr bekommen: **Widerspruch eintragen**.

### Schritt für Schritt: Mailing senden

1. **Mailings** → **Neues Mailing**.
2. **Name des Mailings** eintragen, Vorlage wählen oder Betreff und Text schreiben.
3. Zielgruppe festlegen, z. B. Firmentyp, Status, A/B/C, Postleitzahl, Betreuer.
4. Auf Wunsch **Versand planen (optional)**.
5. **Speichern**.
6. **Empfänger-Vorschau** öffnen und die Namen prüfen.
7. **Senden** → **Jetzt senden**.

### Häufige Fragen

**Warum fehlt jemand in der Vorschau?** Meist fehlt die Einwilligung oder die E-Mail-Adresse, oder die Person hat widersprochen.

**Wie meldet sich jemand ab?** Über den Abmelde-Link. Er ist in jedem Mailing automatisch dabei.

**Kann ich stoppen?** Mit **Mailing abbrechen**. Was schon verschickt ist, lässt sich nicht zurückholen.

**Wo ändere ich Vorlagen?** Unter **Textvorlagen**.

*Anforderungen: K-19, A-07*

---

## 13. Karte und Tour

### Wozu

Sie sehen Ihre Kunden auf der Karte und planen eine sinnvolle Reihenfolge für Besuche.

Farben: grün = Aktiv, orange = Besuch fällig, grau = Inaktiv.

*Testmodus:* Koordinaten und Routen sind Beispieldaten. Für echte Fahrten noch nicht verwenden.

### Schritt für Schritt

1. **Karte und Tour** öffnen. Nach Farbe oder Betreuer filtern.
2. Auf einen Punkt drücken → **Zur Tour**. Oder in der Liste **Firmen auf der Karte** ankreuzen. Sie brauchen mindestens 2 Firmen.
3. Auf Wunsch **Start am aktuellen Standort** und **Zurück zum Start** wählen.
4. **Route vorschlagen**.
5. **Datum der Tour** prüfen → **Tour speichern**.
6. Unter **Gespeicherte Touren** → **Anzeigen** finden Sie sie wieder.

### Häufige Fragen

**Meine Firma fehlt auf der Karte.** Schauen Sie unter **Firmen ohne Koordinaten** nach. Adresse prüfen, dann **Koordinaten ergänzen**.

*Anforderungen: K-18*

---

## 14. Auswertungen und Monatsbericht

### Wozu

Sie sehen, wo EcoCan steht: Ist gegen Soll, Vorjahr, Marge, Vorschau. Die Geschäftsführung sieht alles, Verkauf und Innendienst nur die eigenen Zahlen.

### Schritt für Schritt: Auswertungen

1. **Auswertungen** öffnen und oben das Geschäftsjahr wählen.
2. Den Reiter wählen:
   - **Übersicht**: das Wichtigste und die **Pipeline-Ampel je Verkäufer**.
   - **Ist-Soll**: je Monat und Geschäftsjahr, mit Vorjahr.
   - **Umsatz & Marge**: bei **Gruppiert nach** Verkäufer, Team, Kunde, Konzern, Lieferant oder Monat wählen.
   - **Forecast & Pipeline**: erwarteter Umsatz je Monat.
   - **Lead-Quellen & Verlust**: woher Kunden kommen und warum Projekte verloren gehen (nur mit Recht auf alle Zahlen).
   - **Referenzliste**: siehe Kapitel 7.
3. Für die Weiterarbeit als **CSV** oder **Excel** herunterladen.

### Die Ampel lesen

- **Grün**: weniger überfällige Wiedervorlagen als die Grenze.
- **Rot**: Grenze erreicht. Startwert ist 3.
- Anzahl und Volumen zeigen, wie viel in der Pipeline steckt.

### Schritt für Schritt: Monatsbericht

Der Bericht entsteht automatisch am 1. des Monats in der Früh und geht per E-Mail an alle Berechtigten (*Versand und KI-Hinweise im Testmodus*). Nachlesen können Sie ihn unter **Berichte**.

Von Hand:

1. **Berichte** → **Bericht erstellen** → Monat wählen.
2. Auf Wunsch **Gleich per E-Mail an alle Berechtigten versenden** ankreuzen.
3. **Erstellen** oder **Erstellen und versenden**.

**Neu berechnen** geht nur, solange der Bericht nicht versendet ist.

### Häufige Fragen

**Was ist der Unterschied zwischen Auftragseingang und Umsatz laut Rechnungen?** Auftragseingang zählt Bestellungen nach Bestelldatum. Umsatz laut Rechnungen zählt Kundenrechnungen nach Rechnungsdatum. Was gegen das Soll zählt, legt die Geschäftsführung unter **Einstellungen** fest.

**Warum fehlen Rechnungen bei der Rechnungsmarge?** Sie zählt nur, wenn Kundenrechnung und Lieferantenrechnung da sind. Sonst wäre die Zahl falsch.

**Das Gesamtziel stimmt nicht mit der Summe der Verkäufer überein.** Das ist so vorgesehen. Das Gesamtziel ist eine eigene Vorgabe.

**Wie bekommt die Verkaufsleitung den Bericht?** Es gibt keine eigene Rolle dafür. Die Geschäftsführung vergibt der Person die nötigen Rechte (Kapitel 15): Monatsbericht erhalten, alle Auswertungen sehen, alle Firmen lesen.

*Anforderungen: W-01, W-02, W-03, W-04, W-05, P-09, P-16, K-06*

---

## 15. Verwaltung und Rechte

### Wozu

Hier legen Berechtigte fest, wer was darf, und stellen Ziele, Listen und Grenzwerte ein.

### Schritt für Schritt: Neue Person anlegen

1. **Verwaltung** → **Benutzer und Rechte** → **Benutzer anlegen**.
2. **Kürzel** (1 bis 6 Buchstaben), **Vorname**, **Nachname**, **E-Mail** eintragen.
3. **Rollenvorlage** wählen, bei Bedarf **Team**. Verkauft die Person? **Verkäufer/in** ankreuzen.
4. **Passwort (optional)**: mindestens 8 Zeichen. Ohne Passwort kann sich die Person nicht anmelden.
5. Speichern. Das Passwort persönlich mitteilen, nicht per E-Mail.

### Schritt für Schritt: Rechte ändern

1. Person öffnen → **Sichtbarkeit und Sonderrechte**.
2. Diese drei Schalter gibt es je Person: **Alle Kunden lesen**, **Einkaufspreise sehen**, **Neue Felder und Auswahlwerte anlegen**.
3. Für alles andere **Alle Rechte** öffnen und **wie Vorlage**, **zusätzlich erteilt** oder **entzogen** wählen.
4. **Rechte speichern**.

Eine andere Rolle: **Rollenvorlage wählen**, Vorschau lesen → **Rollenvorlage ändern**.

### Schritt für Schritt: Jemand verlässt EcoCan

1. Person öffnen → Abschnitt **Zugang** → **Deaktivieren**. Alle Zugänge sind sofort gesperrt.
2. Projekte, Wiedervorlagen und Firmen einer anderen Person zuweisen.

### Schritt für Schritt: Soll-Werte

1. Wer Teamziele braucht: zuerst **Teams** → **Team anlegen**. Mitglieder ordnen Sie beim Benutzer zu.
2. **Soll-Werte** öffnen und das Geschäftsjahr wählen.
3. Beim Gesamtziel, Team oder Verkäufer **Bearbeiten** drücken.
4. **Jahres-Soll (€)** eintragen → **Jahressoll gleichmäßig verteilen**. Einzelne Monate können Sie danach anpassen.
5. Speichern.

### Schritt für Schritt: Startwerte bestätigen

1. **Einstellungen** öffnen. Oben steht, wie viele Startwerte noch offen sind.
2. Wert prüfen, z. B. **Mindestmarge in %**.
3. Passt er: **Bestätigen**. Sonst ändern → **Speichern**.

### Schritt für Schritt: Auswahlwerte und eigene Felder

Dafür braucht es das Recht **Neue Felder und Auswahlwerte anlegen**. Es ist in keiner Rollenvorlage enthalten. EcoCan muss noch entscheiden, wer es bekommt.

1. **Auswahllisten** → Liste wählen → **Neuer Wert**. Alte Werte werden nicht gelöscht, sondern deaktiviert.
2. **Eigene Felder** → **Feld anlegen** → **Objekt**, **Bezeichnung** und **Datentyp** wählen. Objekt und Datentyp sind danach fest.

Alle anderen können einen Wert vorschlagen. Er erscheint unter **Freigaben** → **Neue Auswahlwerte**.

### Weitere Kacheln

- **Produktgruppen und Faktoren**: Aufschlag je Produktgruppe und Vertriebsweg.
- **Lexware-Exportprofile**: Aufbau der Datei für Lexware.
- **Textvorlagen**: E-Mail-Vorlagen und Textbausteine.
- **Rollenvorlagen**: nur zum Nachlesen.
- **Änderungsprotokoll**: wer hat was wann geändert, filterbar nach Person, Bereich und Datum.

### Häufige Fragen

**Der Verkauf soll keine Einkaufspreise sehen. Geht das?** Ja, je Person mit **Einkaufspreise sehen**. Dann verschwinden auch Margen und Faktoren, auch in Exporten.

**Warum lässt sich eine Person nicht deaktivieren?** Sie ist die letzte, die Benutzer verwalten kann. Geben Sie das Recht zuerst jemand anderem.

**Passwort vergessen?** Person öffnen → **Passwort setzen** und neu mitteilen.

*Anforderungen: R-01, R-02, R-03, W-01 (Soll-Werte), A-02 (Faktoren)*

---

## 16. Datenschutz

### Wozu

Jede Person darf wissen, was über sie gespeichert ist, und kann die Löschung verlangen. Beides geht hier. Dafür braucht es ein eigenes Recht, als Startwert nur bei der Geschäftsführung.

### Schritt für Schritt: Auskunft

1. Firma öffnen → **Ansprechpartner** → Person öffnen.
2. Im Abschnitt **Datenschutz (DSGVO)** **Auskunft** drücken.
3. **Drucken / als PDF speichern** oder **Herunterladen (JSON)**.

Prüfen Sie vor dem Weitergeben, dass wirklich diese Person anfragt. Jede Auskunft wird festgehalten.

### Schritt für Schritt: Anonymisieren

**Achtung: Das lässt sich nicht rückgängig machen.**

1. Person öffnen → **Anonymisieren**.
2. Die Vorschau lesen: Was wird entfernt, was bleibt?
3. Die Fundstellen in Notizen durchgehen und auswählen. **Alle auswählen** hilft.
4. Zur Sicherheit den Nachnamen eintippen.
5. **Endgültig anonymisieren**.

Die Person heißt danach „Gelöschte Person“. Angebote, Bestellungen, Rechnungen und Inhalte von E-Mails bleiben bestehen. Auch in alten Sicherungen stehen die Daten noch, bis diese gelöscht werden.

**Bei Einzelunternehmern aufpassen:** Der Firmenname bleibt unverändert. Steckt der Name der Person darin, ist er weiter sichtbar. Wie EcoCan damit umgeht, ist noch offen. Fragen Sie in so einem Fall die Geschäftsführung. Auch schon verschickte Monatsberichte kann das CRM nicht zurückholen.

### Schritt für Schritt: Löschfristen

1. **Verwaltung** → **Datenschutz** → **Löschfristen**.
2. Frist in Monaten eintragen. Leer heißt: Es wird nichts gelöscht.
3. **Automatisch anwenden** nur einschalten, wenn die Frist sicher stimmt.

Unter **DSGVO-Vorgänge** steht, welche Auskünfte und Löschungen es gab.

### Im Alltag beachten

- Nur aufschreiben, was für das Geschäft nötig ist.
- Nichts über Gesundheit, Familie, Religion oder Politik notieren.
- Immer abmelden, wenn das Gerät auch andere benützen.

### Häufige Fragen

**Jemand will keine Werbung mehr, sonst aber Kunde bleiben.** Nicht anonymisieren. **Widerspruch eintragen** genügt (Kapitel 12).

*Anforderungen: T-06 (technische Vorgabe), P-10 und B-01 (Belege bleiben erhalten), K-19 (Widerspruch)*

---

## 17. Veranstaltungen (folgt)

Messen und Veranstaltungen mit Teilnehmern werden gerade gebaut. Der Menüpunkt **Veranstaltungen** ist schon da, die Seite noch leer. Dieses Kapitel folgt.

*Anforderungen: Z-04 (offen)*

---

## 18. Import und Prüfliste (folgt)

Die Übernahme der drei Excel-Listen und die Prüfliste für mögliche Doppeleinträge werden gerade gebaut. Vorgesehen ist: Unsichere Fälle entscheidet immer ein Mensch, das Programm legt sie nie von selbst zusammen. Der Menüpunkt **Import und Prüfliste** ist schon da, die Seite noch leer. Dieses Kapitel folgt.

*Anforderungen: Z-01, Z-02 (offen)*

---

## Anhang A: Drehplan für die Video-Schulung

**Vor jeder Folge**

- Vorführung frisch starten (Anhang C). Das setzt alle Beispieldaten zurück.
- Nur mit Vorführdaten drehen, nie mit echten Kunden.
- Bei Testmodus-Funktionen im Bild sagen, dass es Beispieldaten sind.
- Passwörter nicht filmen. Mit der Aufnahme erst nach dem Eintippen beginnen.
- Eine Folge zeigt ein Ziel. Richtwert: 2 bis 4 Minuten.

**Vorführ-Nutzer:** Greta Testfeld (Geschäftsführung), Viktor Probst (Verkauf), Ida Musterlein (Innendienst), Emil Beispielmann (Externe Akquise). Die Anmeldenamen stehen in `DEMO.md`.

| Nr. | Folge | Ziel | Wer | Gezeigte Schritte | Beispieldaten | Kapitel |
|---|---|---|---|---|---|---|
| 1 | Willkommen | Anmelden und zurechtfinden | Viktor, PC und Handy | Anmelden, Menü, Leiste am Handy, Glocke, Abmelden | keine | 2 |
| 2 | Wen rufe ich heute an? | Anrufliste abarbeiten | Viktor, Handy | **Heute anrufen**, Eintrag öffnen, Nummer, **In zwei Wochen** | Marktgemeinde Probenau (heute fällig) | 8 |
| 3 | Nach dem Besuch | Sprachnotiz erfassen | Viktor, Handy | **Sprachnotiz**, **Text eintippen**, **Auswerten**, prüfen, **Bestätigen und speichern** | Beispieltext aus Kapitel 5, Alpenhof Kühllager | 5 |
| 4 | Keine Doppeleinträge | Firma richtig anlegen | Ida, PC | Ähnlichen Namen eintippen, Treffer zeigen, abbrechen. Dann **Freigaben** mit dem Ansprechpartner | Alpenhof Logistik GmbH. Vorher Folge 3 durchspielen (Stefan Huemer) | 4 |
| 5 | Von der Anfrage zum Projekt | Lead umwandeln | Ida, PC | **Leads-Eingang**, **Umwandeln**, **Neue Firma**, **Gleich ein Projekt anlegen** | Lead Autohaus Beispielberg | 6 |
| 6 | Projekte im Griff | Pipeline und Phasen | Viktor, PC | **Pipeline**, Projekt öffnen, gewichteter Umsatz, **Phase ändern**, Wiedervorlage | Hallenbeleuchtung Lager Nord; Neubau Halle 3 als verlorenes Projekt | 7, 8 |
| 7 | Angebot unter der Mindestmarge | Freigabe holen und entscheiden | Viktor, dann Greta | **Freigabe anfordern**, abmelden, **Freigaben** → **Mindestmarge**, **Freigeben** | A-2627-002, Marge 14,3 % | 9 |
| 8 | Vom Angebot zum Ja | Annahme durch den Kunden | Viktor, PC und Handy | Angebot öffnen, **Link kopieren**, Annahmeseite, Benachrichtigung, **Projekt auf Auftrag setzen** | A-2627-001, Alpenhof Logistik | 9 |
| 9 | Bestellen und liefern | Lieferungen und Garantie | Ida, PC | Bestellung öffnen, Teillieferungen, Garantieende, **Vorjahresvergleich** | B-2627-001 mit LS-2201 und LS-2214, Tischlerei Gruber | 10 |
| 10 | Was blieb übrig? | Nachkalkulation lesen | Ida, PC | **Rechnungen und Nachkalkulation**, Materialmarge, Aufteilung | Projekt „Werkstatt- und Hallenlicht“: RE-2026-0412 (16.100 €), LW-88123 (10.620 €), Marge 5.480 € | 11 |
| 11 | Überblick für die Geschäftsführung | Zahlen lesen | Greta, PC | **Übersicht**, Ampel, **Umsatz & Marge**, **Konzerne**, **Bericht erstellen** | Alpenhof Gruppe | 14 |
| 12 | Wer darf was? | Rechte ändern | Greta, PC | **Benutzer und Rechte**, **Einkaufspreise sehen** aus, Wirkung beim Verkauf zeigen, wieder ein, **Änderungsprotokoll** | Viktor Probst | 15 |
| 13 | Für externe Akquise | Tipp und Vorschlag abgeben | Emil, Handy | Suchen, **Firma vorschlagen**, **Vorschlag einreichen**, **Meine Vorschläge** | Neue Firma „Musterbau Beispiel GmbH“ (gibt es in den Vorführdaten nicht, wird im Video eingegeben) | 3, 4 |
| 14 | Datenschutz | Auskunft und Anonymisieren | Greta, PC | **Auskunft**, **Anonymisieren** nur bis zur Vorschau, dann abbrechen | Sabine Leitner, Alpenhof Logistik | 16 |
| 15 | Mailing und Tour | Zielgruppe und Route | Ida, PC | Einwilligung eintragen, **Neues Mailing**, **Empfänger-Vorschau**; **Route vorschlagen** | vorher bei zwei erfundenen Personen eine Einwilligung eintragen; vorher prüfen, ob mindestens zwei Firmen auf der Karte sind, sonst **Koordinaten ergänzen** | 12, 13 |
| 16 | Veranstaltungen | folgt | | | | 17 |
| 17 | Import und Prüfliste | folgt | | | | 18 |

**Muster für den Sprechtext (Folge 2)**

1. „Guten Morgen. Wir schauen, wen wir heute anrufen sollen.“
2. „Heute steht die Marktgemeinde Probenau an. Rot würde heißen: Der Termin ist schon vorbei.“
3. „Ich drücke auf die Nummer und rufe an.“
4. „Nach dem Gespräch setze ich den nächsten Kontakt. In zwei Wochen. Fertig.“

---

## Anhang B: Testanleitung

Mit dieser Liste prüfen Sie nach einer neuen Version, ob das Wichtigste funktioniert. Bitte nur in der Vorführung mit erfundenen Daten. Stimmt etwas nicht: Seite, Schritt und Fehlermeldung aufschreiben und melden.

| Nr. | Wer | Was tun | Was soll passieren | Anforderung |
|---|---|---|---|---|
| 1 | alle | Mit falschem Passwort anmelden (nur einmal) | Meldung, keine Anmeldung | R-01 |
| 2 | Innendienst | Neue Firma mit dem Namen „Alpenhof Logistik“ eintippen | Ähnliche Firma erscheint | K-03 |
| 3 | Innendienst | Firma mit einer schon vorhandenen UID anlegen | Programm sperrt | K-02 |
| 4 | Verkauf | Neue Firma eingeben | Nur ein Vorschlag, noch keine Firma | K-04 |
| 5 | Verkauf | **Heute anrufen** öffnen | Marktgemeinde Probenau steht in der Liste | K-09 |
| 6 | Verkauf | Beispieltext als Sprachnotiz auswerten | Vorschau, erst nach Bestätigung gespeichert | K-15 |
| 7 | Verkauf | Offenes Projekt ohne Wiedervorlage speichern | Programm verlangt das Datum | P-08 |
| 8 | Verkauf | Projekt auf **Verloren** ohne Grund setzen | Programm verlangt den Verlustgrund | P-07 |
| 9 | Verkauf | A-2627-002 versenden wollen | Gesperrt, Freigabe nötig | A-03 |
| 9a | Verkauf | Bei A-2627-002 **Freigabe anfordern** → **Jetzt anfordern** | Anfrage steht unter **Freigaben** → **Mindestmarge** | A-03 |
| 10 | Geschäftsführung | Diese Freigabe erteilen | Verkauf bekommt eine Benachrichtigung und kann versenden | A-03 |
| 11 | ohne Anmeldung | Annahmeseite von A-2627-001 öffnen | Nur Verkaufspreise sichtbar | A-08 |
| 12 | Innendienst | Bestellung ohne Projekt anlegen | Geht, Nummer wird vergeben | B-01, B-02 |
| 13 | Innendienst | Dieselbe Rechnungsnummer bei derselben Firma zweimal | Programm lehnt ab | P-10 |
| 14 | Geschäftsführung | Beim Verkauf **Einkaufspreise sehen** ausschalten | Verkauf sieht keine EK und Margen mehr. Danach wieder einschalten | R-02 |
| 15 | Verkauf | **Auswertungen** öffnen | Nur eigene Zahlen | W-02 |
| 16 | Geschäftsführung | Auskunft zu Sabine Leitner | Daten erscheinen, Vorgang ist festgehalten | T-06 |

---

## Anhang C: Für die Technik

Dieser Teil ist für die Person, die den Server betreut. Ausführlicher steht es in `BETRIEB.md`. Alle Befehle im Projektordner ausführen.

**Stand:** Der Start mit `docker compose up` ist beschrieben, wurde für dieses Handbuch aber nicht erprobt. Bitte vor dem Echtbetrieb einmal durchspielen, ebenso Sicherung und Wiederherstellung.

### Installation

1. Docker mit Docker Compose installieren.
2. Vorlage kopieren: `cp .env.example .env`
3. In `.env` eigene Werte setzen: `POSTGRES_PASSWORD`, die `ADMIN_…`-Werte für die erste Anmeldung und `OEFFENTLICHE_URL`. Im Echtbetrieb `SITZUNG_COOKIE_SECURE=true` und das Test-Passwort leer lassen. `.env` nie weitergeben.
4. Starten: `docker compose up -d --build`
5. Im Browser `http://localhost:8080` öffnen (Port über `WEB_PORT` änderbar).

Im Netz nur mit HTTPS betreiben, sonst geht auch das Mikrofon nicht. Dafür in `frontend/Caddyfile` den Hostnamen eintragen und Port 443 freigeben. In `docker-compose.yml` fehlt die Freigabe von Port 443 derzeit noch.

### Vorführung

- `scripts/demo.sh` startet die Vorführung und setzt die Beispieldaten zurück. Adresse: `http://localhost:5173`
- `scripts/demo.sh netz` macht sie im selben WLAN erreichbar, ohne Mikrofon.
- Beenden mit Ctrl+C.

### Sicherung

- Läuft täglich um 02:00 von selbst.
- Es entstehen zwei Dateien: `ecocan_db_<Zeit>.dump` (Datenbank) und `ecocan_dateien_<Zeit>.tar.gz` (Dokumente), im Ordner `backups` des Datenträgers `dateien`.
- Wie lange sie bleiben, steht unter **Einstellungen** → **Sicherungen aufbewahren (Tage)**. Leer heißt: Es wird nichts gelöscht.
- Die Dateien sind nicht verschlüsselt und liegen auf demselben Server. Regelmäßig eine verschlüsselte Kopie außer Haus ablegen.

### Wiederherstellung

**Achtung: Das ersetzt alle vorhandenen Daten.** Vorher den aktuellen Stand sichern.

Auf demselben Server liegen die Sicherungen schon richtig. Der Befehl ist aus Skript und Compose-Datei abgeleitet und noch nicht erprobt.

1. Vorhandene Sicherungen anzeigen: `docker compose exec api ls /daten/backups`. Zwei Dateien mit derselben Zeit wählen.
2. Anwendung stoppen, nur die Datenbank starten: `docker compose stop`, dann `docker compose up -d db`
3. Wiederherstellen:

   ```bash
   docker compose run --rm api /app/scripts/restore.sh \
     /daten/backups/ecocan_db_<Zeit>.dump /daten/backups/ecocan_dateien_<Zeit>.tar.gz
   ```

4. Alles starten: `docker compose up -d`
5. Anmelden und stichprobenartig Firmen, Angebote und ein Dokument öffnen.

### Umzug auf den eigenen Server

Auch dieser Ablauf ist noch nicht erprobt.

**Achtung:** Die Sicherung enthält unverschlüsselt alle Kundendaten. Nie in den Projektordner legen, nie ins Git-Repository geben, nur verschlüsselt übertragen.

1. Am alten Server dafür sorgen, dass niemand mehr arbeitet. Dann eine frische Sicherung machen: `docker compose exec api /app/scripts/backup.sh`
2. Einen Ordner **neben** dem Projektordner anlegen und die Sicherungen herausholen: `mkdir ../ecocan-sicherung`, dann `docker compose cp api:/daten/backups/. ../ecocan-sicherung/`
3. Den alten Server stoppen: `docker compose stop`
4. Projektordner, `.env` und den Ordner `ecocan-sicherung` auf den neuen Server kopieren.
5. `OEFFENTLICHE_URL` in `.env` und den Hostnamen in `frontend/Caddyfile` anpassen.
6. Am neuen Server die Datenbank starten: `docker compose up -d db`
7. Wiederherstellen. Die Dateien sind nur für ihren Eigentümer lesbar. Meldet der Befehl fehlende Leserechte, müssen sie dem Benutzer im Container gehören.

   ```bash
   docker compose run --rm -v "$PWD/../ecocan-sicherung:/sicherung:ro" api \
     /app/scripts/restore.sh /sicherung/ecocan_db_<Zeit>.dump /sicherung/ecocan_dateien_<Zeit>.tar.gz
   ```

8. Danach alles starten: `docker compose up -d --build`. So wirkt auch der neue Hostname.
9. Anmeldung, Firmen und Dokumente prüfen. Dann den Ordner `ecocan-sicherung` auf beiden Servern löschen.
10. Den alten Server erst löschen, wenn alles stimmt.

*Technische Vorgaben: T-02, T-03, T-06*
