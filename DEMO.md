# EcoCan CRM – Vorführung für die Gesellschafter

Dauer: etwa 15 Minuten. Zwei Beispiele, beide mit **frei erfundenen** Daten (keine echten Kunden).

## Vorbereitung (5 Minuten vorher)

1. Terminal öffnen und starten:
   ```bash
   /Users/samueltrois/crm-harmonize/scripts/demo.sh
   ```
   Das setzt die Vorführ-Datenbank jedes Mal frisch auf. Man kann also beliebig oft üben.
2. Im Browser **http://localhost:5173** öffnen. Für das Handy-Beispiel das Browserfenster schmal ziehen
   oder die Entwicklertools auf „iPhone“ stellen.
3. Anmeldung: Das Passwort aller Vorführ-Nutzer steht in `.env.example` unter `TEST_PASSWORT`.

| Rolle | Anmeldung | Name in der Vorführung |
|---|---|---|
| Geschäftsführung | `gf.test@ecocan.example` | Greta Testfeld |
| Verkauf | `verkauf.test@ecocan.example` | Viktor Probst |
| Innendienst | `innendienst.test@ecocan.example` | Ida Musterlein |
| Externe Akquise | `akquise.test@ecocan.example` | Emil Beispielmann |

**Auf einem anderen Laptop zeigen** (gleiches WLAN, dein Mac muss laufen): Statt Schritt 1
`scripts/demo.sh netz` starten. Das Skript zeigt eine Adresse wie `http://172.20.10.4:5173`; diese im
Browser des anderen Laptops oder Handys öffnen. macOS fragt beim ersten Mal, ob eingehende Verbindungen
erlaubt sind → erlauben. Über diese Adresse (ohne HTTPS) sperrt der Browser das Mikrofon; die Sprachnotiz
dann eintippen. Nach der Vorführung das Skript mit Ctrl+C beenden.

**Das gelbe Band „Testmodus“** oben ist Absicht: Mails, Telefonanlage, Outlook und KI laufen in der
Vorführung mit Beispieldaten, nichts geht nach außen. Im Echtbetrieb verschwindet es.

## Online-Vorführung per Link (Render, Rechenzentrum Frankfurt, kostenlos)

Damit andere das CRM mit Link, Benutzername und Passwort selbst öffnen können. Nur mit den erfundenen
Vorführdaten – echte Kundendaten kommen erst auf einen Server mit Auftragsverarbeitungsvertrag.

1. Auf **render.com** anmelden. Im Dashboard **New → Blueprint** → unten bei **Public Git Repository**
   `https://github.com/samueltrois/ecocan-crm` eintragen → **Continue**.
2. Render liest `render.yaml` und legt in Frankfurt eine kostenlose Datenbank und einen kostenlosen Dienst
   `ecocan-demo` an (Oberfläche und API zusammen). Keine Zahlungsdaten nötig.
3. **Blueprint Name** `ecocan-demo` eintragen und **Deploy Blueprint** klicken. Der erste Aufbau dauert
   etwa 10 Minuten.
4. Das Passwort erzeugt Render selbst. Ablesen unter *ecocan-demo → Environment → TEST_PASSWORT*. Es gilt
   für alle Vorführ-Nutzer und wird beim ersten Start gesetzt; den Wert dort später zu ändern, ändert das
   Passwort bestehender Nutzer nicht (dafür: Verwaltung → Benutzer und Rechte).
5. Den Link, den Render oben bei *ecocan-demo* zeigt, mit `/anmelden` am Ende weitergeben, dazu
   Anmeldename (Tabelle oben) und Passwort.
6. Nach Änderungen am Code baut Render nicht von selbst neu: *ecocan-demo → Manual Deploy*.

Einschränkungen der kostenlosen Stufe:
- Der Dienst **schläft nach 15 Minuten** ohne Besuch ein; der erste Aufruf danach dauert etwa eine Minute.
  Vor der Vorführung den Link einmal öffnen und warten.
- Die **Datenbank wird nach 30 Tagen gelöscht**. Danach den Blueprint löschen und neu anlegen – die
  Vorführdaten werden beim Start automatisch wieder eingespielt.
- Über HTTPS funktioniert das **Mikrofon** für die Sprachnotiz.
- Nach 10 falschen Passwörtern ist eine Anmeldung 15 Minuten gesperrt.

---

## Beispiel 1: „Vom Kundenbesuch zum Auftrag – ohne Doppelerfassung“ (Verkäufer, Handy)

**Kernaussage:** Der Verkäufer erzählt nach dem Besuch zwei Sätze ins Handy. Das CRM legt Notiz,
neuen Ansprechpartner, neuen Lead und nächsten Termin richtig zugeordnet an. Heute steht das in drei
Excel-Listen – oder gar nicht.

1. Als **Viktor Probst (Verkauf)** anmelden. Startseite **„Heute anrufen“**: Die Marktgemeinde Probenau
   steht heute an. Wird ein Kontakt versäumt, erscheint er rot als überfällig. *Niemand wird mehr vergessen.*
2. Unten rechts **„Sprachnotiz“**. (Am echten Handy wird gesprochen; in der Vorführung den Text
   eintippen, genau so:)
   > War gerade bei Alpenhof Kühllager. Herr Stefan Huemer ist neuer Einkaufsleiter. Tipp: Nachbarfirma
   > Fleischwaren Lindner baut neue Halle. Nächster Besuch am 15.1.
3. **„Auswerten“** → Das CRM zeigt die Zusammenfassung und **speichert erst nach Bestätigung**:
   - Notiz im Verlauf von Alpenhof Kühllager,
   - neuer Ansprechpartner (geht zur Freigabe an den Innendienst – keine Dubletten),
   - neuer Lead „Kundentipp“ mit Verweis auf den Tippgeber,
   - nächster Kontakt 15. Jänner.
   **„Bestätigen und speichern“.**
4. **Angebote → A-2627-002** (Kühlhalle, Alpenhof Kühllager): Marge 14,3 % liegt unter der Mindestmarge
   von 20 %. Versenden ist gesperrt, bis die Geschäftsführung freigibt → **„Freigabe anfordern“** mit
   kurzer Begründung. *Kein Angebot geht mehr unbemerkt unter Preis hinaus.*
5. Was der **Kunde** sieht: Angebot **A-2627-001** (Alpenhof Logistik) wurde per Mail mit Link
   verschickt. Im Angebot unter „Nachfass und Annahme“ den Link öffnen → saubere Handy-Seite, **nur Verkaufspreise**,
   der Kunde nimmt mit Namen an. Das CRM meldet die Annahme sofort.
6. **Bestellliste → B-2627-001** (Tischlerei Gruber): Bestellung zum angenommenen Angebot A-2627-003,
   zwei Teillieferungen, das **Garantieende rechnet das System selbst** und erinnert 30 Tage vorher.

## Beispiel 2: „Die Geschäftsführung sieht alles auf einen Blick – und der Datenschutz stimmt“ (PC)

**Kernaussage:** Pipeline, Vorjahresvergleich und Konzernsicht ohne Excel-Auswertung. Gleichzeitig
sieht jede Person nur, was sie sehen darf, und jede Änderung ist nachvollziehbar.

1. Als **Greta Testfeld (Geschäftsführung)** anmelden. **Freigaben**: Die Anfrage aus Beispiel 1 mit
   Begründung des Verkäufers → **freigeben**. Danach kann der Verkäufer versenden.
2. **Auswertungen → Übersicht**: Ist gegen Soll im Geschäftsjahr, Vergleich zum Vorjahr, darunter die
   **Pipeline-Ampel je Verkäufer** – Volumen und gewichteter Umsatz (Budget × Wahrscheinlichkeit),
   überfällige Wiedervorlagen machen die Ampel rot. Reiter **Umsatz & Marge**: je Verkäufer, Kunde oder Konzern.
3. **Bestellliste**: oben der **Vorjahresvergleich** (gleicher Zeitraum im Geschäftsjahr 1.7.–30.6.):
   Anzahl, Verkauf, Einkauf, Marge.
4. **Konzerne → Alpenhof Gruppe**: beide Gesellschaften (Linz und Wels) auf einen Blick.
   **Firma Alpenhof Kühllager → Verlauf**: die Sprachnotiz von vorhin ist da.
5. **Datenschutz und Rechte** (Verwaltung → Benutzer und Rechte → Viktor Probst):
   - Schalter **„Einkaufspreise sehen“** aus → speichern. Der Verkäufer sieht ab sofort keine
     Einkaufspreise und Margen mehr – überall, auch in Exporten und in der Claude-App.
   - **Verwaltung → Änderungsprotokoll**: Wer hat wann was geändert – auch diese Rechteänderung.
   - **Firmen → Alpenhof Logistik → Ansprechpartner → Sabine Leitner → Datenschutz**:
     **DSGVO-Auskunft** auf Knopfdruck und **Anonymisieren** mit Vorschau.
   - Schalter danach wieder einschalten.

---

## Was die Gesellschafter mitnehmen sollen

- **Eine Quelle statt drei Excel-Listen.** Jede Firma, jede Person, jedes Projekt gibt es genau einmal;
  Dubletten werden schon beim Tippen erkannt.
- **Unterwegs per Sprache erfassen.** Der Verkäufer spricht, das CRM ordnet zu, gespeichert wird erst
  nach Bestätigung. Gesundheitsangaben u. Ä. werden automatisch nicht gespeichert.
- **Marge geschützt.** Unter der Mindestmarge geht kein Angebot ohne Freigabe hinaus.
- **Geschäftsführung mit Überblick.** Ampel, Forecast, Vorjahresvergleich, Konzernsicht.
- **Datenschutz eingebaut.** Rechte je Person, lückenloses Änderungsprotokoll, Auskunft und Löschung
  auf Knopfdruck, Betrieb auf einem eigenen Server in der EU (siehe `DATENSCHUTZ.md`, `BETRIEB.md`).

## Stand (ehrlich)

- Gebaut und geprüft: Kunden und Kontakte, Projekte, Angebote und Lexware-Export, Bestellungen,
  Rechte und Datenschutz, Auswertungen: Ist/Soll, Umsatz & Marge, Forecast, Lead-Quellen und
  Verlustgründe, Monatsbericht (E-Mail-Versand und KI-Hinweise im Testmodus).
- In Arbeit: Veranstaltungen und Messen, Import der Excel-Listen mit Dubletten-Prüfliste (Block Z).
- Noch offen: Übernahme der echten Excel-Daten (Phase 5), echte Anbindung von Outlook, Telefonanlage,
  Website, Lexware und KI (Phase 6), Betrieb auf dem Server.
