# Datenschutz im EcoCan CRM (DSGVO)

Stand: 25.12.2026. Dieses Dokument beschreibt, **was die Software leistet** und **was EcoCan selbst regeln
muss**. Eine Software allein macht keinen Betrieb „DSGVO-konform“. Sie liefert die technischen
Voraussetzungen. Rechtsgrundlagen, Verträge und Informationspflichten liegen beim Verantwortlichen
(EcoCan GmbH). Rechtliche Fragen bitte von einer Fachperson prüfen lassen.

## 1. Welche personenbezogenen Daten das CRM verarbeitet

| Kategorie | Beispiele | Wo |
|---|---|---|
| Ansprechpartner bei Kunden, Lieferanten, Partnern | Name, Titel, Funktion, Firma, Telefon, Mobil, E-Mail, Notiz | Personen, Beschäftigungen |
| Kontaktverlauf | Besuche, Telefonate, E-Mails (Betreff/Inhalt je nach Einstellung), Sprachnotizen | Verlauf, E-Mails, Anrufe |
| Werbung/Mailings | Einwilligung, Widerspruch, Abmeldelink | Personen, Mailings |
| Leads | Name, E-Mail, Telefon, Nachricht aus Website-Anfragen | Leads |
| Mitarbeitende von EcoCan | Name, Kürzel, E-Mail, Rechte, Anmeldungen, Änderungen | Benutzer, Änderungsprotokoll |

**Nicht gespeichert werden** Gesundheitsangaben und andere besondere Kategorien (Art. 9): Die
Sprachnotiz-Auswertung filtert sie heraus, bevor etwas gespeichert wird (K-21).

## 2. Was die Software technisch leistet

| Anforderung DSGVO | Umsetzung im CRM | Kennung |
|---|---|---|
| Zugriff nur für Befugte (Art. 32) | Anmeldung mit Passwort (Argon2), Sitzungs-Cookie httpOnly/SameSite, persönliche Token nur als Hash gespeichert, Sitzung läuft nach 12 Stunden ab | R-01, T-08 |
| Need-to-know (Art. 5 Abs. 1 lit. c, f) | Rechte je Person: „Alle Kunden lesen“ und „Einkaufspreise sehen“ abschaltbar; geprüft über alle Schnittstellen, Exporte und Claude-Werkzeuge | R-01, R-02 |
| Nachvollziehbarkeit (Art. 5 Abs. 2) | Lückenloses Änderungsprotokoll per Datenbank-Trigger: wer, wann, über welchen Weg (Web, App, Claude, Import), alter und neuer Wert. Protokoll selbst ist gegen Änderung geschützt | T-06 |
| Auskunft (Art. 15) | Auskunft zu einer Person auf Knopfdruck, als Datei (JSON) und Druckansicht, wird als Vorgang dokumentiert | T-06 |
| Löschung (Art. 17) | Anonymisieren auf Knopfdruck mit Vorschau; Name, E-Mail, Telefon verschwinden auch aus Protokoll, Anrufen, Mails, Mailings, Benachrichtigungen. Geschäftsunterlagen (Angebote, Rechnungen) bleiben wegen Aufbewahrungspflicht. **Ausnahme:** Der Firmenname wird nicht geschwärzt, das betrifft Einzelunternehmer (siehe Abschnitt 5) | T-06 |
| Speicherbegrenzung (Art. 5 Abs. 1 lit. e) | Löschfristen je Datenart einstellbar; der nächtliche Job wirkt erst, wenn eine Frist festgelegt ist. Für Monatsberichte gibt es noch keine Löschfrist (siehe Abschnitt 5) | T-06 |
| Widerspruch Werbung (Art. 21) | Abmeldelink in jeder Werbe-Mail, Einwilligung/Widerspruch mit Datum | K-19 |
| Datenschutz durch Voreinstellung (Art. 25) | Alle Anbindungen nach außen sind ab Werk im Testmodus; Lieferanten-PDFs gehen nie automatisch an einen externen KI-Dienst (`KI_DOKUMENTE_EXTERN=false`); Mail-Öffnungsverfolgung wird ab Werk ausgeschaltet | A-06, A-08 |
| Datenminimierung bei KI | Der Monatsbericht schickt der KI keine Firmen- oder Personennamen; die KI kann lokal (Ollama) auf dem eigenen Server laufen | W-05 |
| Schutz gegen Passwort-Raten (Art. 32) | Sperre nach mehreren Fehlversuchen je Login und IP-Adresse (Startwert: 5 Fehlversuche in 15 Minuten, einstellbar mit `ANMELDUNG_MAX_VERSUCHE` und `ANMELDUNG_SPERRE_MINUTEN`) | T-02 |
| Transportverschlüsselung | HTTPS über Caddy mit automatischem Zertifikat, HSTS, Sicherheits-Header | T-02 |
| Datenhaltung in der EU | Eigener Server, keine Cloud-Dienste nötig; alle Daten in zwei Docker-Volumes | T-02 |

## 3. Datenflüsse nach außen – und ihre Voreinstellung

Jede Anbindung ist einzeln schaltbar (`.env`). Ab Werk steht alles auf `test`: **nichts verlässt den Server.**

| Anbindung | Was übertragen würde | Empfehlung für den Echtbetrieb |
|---|---|---|
| KI (`KI_ADAPTER`) | Notiztexte, Sprachnotizen, Projektkennzahlen | **`ollama` auf dem eigenen Server** (keine Übermittlung). `anthropic` = Übermittlung an einen Anbieter außerhalb der EU: nur mit AVV, Standardvertragsklauseln und Information der Betroffenen |
| Spracherkennung (`TRANSKRIPTION_ADAPTER`) | Audio der Sprachnotiz | lokal (z. B. Whisper auf dem Server) |
| Microsoft 365 (`M365_ADAPTER`) | E-Mails, Termine | Mit EU-Datengrenze von Microsoft; nur die laut Frage 5 gewünschten Mails ablegen |
| Telefonanlage (`TELEFON_ADAPTER`) | Rufnummern, Zeitpunkt | Anbieter mit Sitz/Rechenzentrum in der EU, AVV |
| Geocoding (`GEO_ADAPTER`) | **Firmenadressen** | Eigener Nominatim-Dienst oder EU-Anbieter mit AVV |
| Kartenbilder (`KARTE_KACHEL_URL`) | **IP-Adresse jedes Nutzers**, der die Karte öffnet | Ab Werk `tile.openstreetmap.org` (Großbritannien, Angemessenheitsbeschluss). Besser: eigener Kachel-Server oder EU-Anbieter mit AVV |
| UID-Prüfung (`VIES_ADAPTER`) | UID-Nummer der Firma | EU-Kommission (VIES), unkritisch |
| Mailversand (`MAIL_ADAPTER`) | Empfänger, Inhalt | SMTP des eigenen Providers in der EU |

## 4. Was EcoCan selbst erledigen muss (Checkliste)

- [ ] **Verzeichnis der Verarbeitungstätigkeiten** (Art. 30) um „CRM“ ergänzen: Zwecke, Kategorien aus Abschnitt 1, Empfänger aus Abschnitt 3, Fristen.
- [ ] **Auftragsverarbeitungsvertrag (AVV)** mit dem Server-Hoster und jedem aktivierten externen Dienst.
- [ ] **Löschfristen festlegen** (Frage 7 in `STATUS.md`) und in der Verwaltung → Datenschutz eintragen. Solange sie leer sind, wird nichts automatisch gelöscht.
- [ ] **Informationspflicht** (Art. 13/14) gegenüber Ansprechpartnern: Hinweis in Mail-Signatur, Angebot und Website-Formular auf die Datenschutzerklärung.
- [ ] **Datenschutzerklärung der Website** um Anfrageformular → CRM ergänzen.
- [ ] **Rechtsgrundlage Werbung**: Mailings nur an Personen mit Einwilligung oder berechtigtem Interesse (Bestandskunden, § 174 TKG); das CRM sperrt Personen mit Widerspruch.
- [ ] **Mail-Öffnungsverfolgung** nur einschalten, wenn rechtlich geprüft (Frage aus Block A).
- [ ] **Aufbewahrung bei Löschung** rechtlich bestätigen lassen (Frage 44: Angebote/Rechnungen bleiben).
- [ ] **Rechtevergabe** dokumentieren: Wer hat welche Rolle, wer bekommt „Einkaufspreise sehen“, „Änderungsprotokoll lesen“, „DSGVO ausführen“.
- [ ] **Backups**: verschlüsselt und in der EU aufbewahren, Aufbewahrungsdauer festlegen. Eine Anonymisierung wirkt nicht rückwirkend auf alte Backups – sie laufen nach der Aufbewahrungsdauer ab. Das gehört ins Löschkonzept.
- [ ] **Datei `ergebnis_20261221_191411.jsonl`** im Projektordner enthält echte Firmennamen (Frage 2): anonymisieren oder löschen, sobald die Datenübernahme fertig ist.
- [ ] **Verschickte Monatsberichte** (W-05): Die E-Mails enthalten die Top-5-Kunden mit Namen. Sie liegen in den Postfächern der Empfänger und eventuell auf dem Mailserver. Das CRM kann sie nicht zurückholen oder schwärzen. EcoCan braucht eine eigene Regel, wann sie dort gelöscht werden.
- [ ] **Datenpannen-Prozess** (Art. 33): Wer meldet innerhalb von 72 Stunden an die Datenschutzbehörde?

## 5. Noch offen in der Software (vor dem Echtbetrieb)

- **Löschfrist für Monatsberichte** (Art. 5 Abs. 1 lit. e): offen (Frage 51 in `STATUS.md`). Umsatz und Ampel je Verkäufer bleiben personenbezogen. Bis eine Frist festgelegt und eingebaut ist, wird kein Bericht gelöscht. Diese Teilanforderung ist damit noch nicht erfüllt. Kunden- und Verkäufernamen speichert der Bericht nicht selbst, sie werden beim Öffnen aus den Stammdaten geholt.
- **Firmennamen von Einzelunternehmern** (Art. 17): Das Anonymisieren einer Person ändert den Namen der Firma nicht, und die Vorschau weist nicht darauf hin. Steckt der Personenname im Firmennamen, bleibt er stehen, auch in Monatsberichten. Wird der Firmenname von Hand geändert, steht der alte Name weiter im Änderungsprotokoll. Offen (Frage 51, hängt mit der Aufbewahrungspflicht aus Frage 44 zusammen).
- Zwei-Faktor-Anmeldung: nicht gebaut. Für 5–7 Nutzer mit starken Passwörtern und HTTPS vertretbar; empfohlen, wenn der Server aus dem Internet erreichbar ist (Alternative: nur über VPN erreichbar machen).
- Backup-Verschlüsselung: `scripts/backup.sh` schreibt unverschlüsselt in das Volume `dateien`. Für die Kopie außer Haus verschlüsseln (siehe `BETRIEB.md`).
