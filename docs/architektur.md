# Architektur EcoCan CRM (Phase 2)

Agent: architekt · Stand 21.12.2026 · Status: **Entwurf, wartet auf Freigabe durch Samuel**

Quelle der Wahrheit: `ANFORDERUNGEN.md` (63 Kennungen). Technische Vorgaben T-01 bis T-08 aus `PLAN.md`.
Das vollständige DDL steht in `backend/schema.sql`. Tabellen- und Feldnamen in diesem Dokument sind dieselben wie dort.

---

## 1. Technikentscheidungen

| # | Entscheidung | Begründung | Vorgabe |
|---|---|---|---|
| 1 | **PostgreSQL 16** als einzige Datenbank, Erweiterungen `pg_trgm` und `unaccent` (beide im offiziellen Image enthalten) | Standard und Open Source. Ähnlichkeitssuche (K-03, A-04) ohne Zusatzdienst. Version 16 wegen `UNIQUE NULLS NOT DISTINCT` | T-02 |
| 2 | **Docker Compose** mit 5 Containern: `db` (postgres:16), `api` (Python), `worker` (gleiches Image wie api, anderer Startbefehl), `mcp` (Python), `web` (Caddy: liefert das gebaute Frontend aus und leitet `/api` an `api` weiter, später automatisch HTTPS). Optional über Compose-Profile: `mailpit` (Test-Postfach), `ollama` (lokale KI) | `docker compose up` startet alles. Keine Cloud-Dienste. Ein Image für api und worker spart Pflege | T-02, T-03 |
| 3 | Persistente Daten liegen nur in **zwei benannten Volumes**: `pgdata` (Datenbank) und `dateien` (Dokumente, Backups, Exporte). Konfiguration liegt in `.env` | **Umzug = Kopiervorgang:** Projektordner, `.env` und die zwei Volumes (oder das letzte Backup) auf den neuen Server kopieren, dann `docker compose up` | T-02 |
| 4 | **Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic** | Erzeugt OpenAPI automatisch aus dem Code. `backend/schema.sql` ist der Ausgangsstand (Alembic-Revision 0001), danach nur Migrationen | T-05 |
| 5 | **REST-API unter `/api/v1`**, OpenAPI unter `/api/v1/openapi.json`, Doku unter `/api/v1/docs`. Jede Tabelle ist über die API lesbar und schreibbar, soweit die Rechte das erlauben | Grundlage für Oberfläche, MCP-Server und spätere Anbindungen | T-05 |
| 6 | **Anmeldung:** eigene Benutzerverwaltung, Passwörter mit Argon2. Im Browser ein Sitzungs-Cookie (httpOnly, SameSite=Lax). Für MCP und API persönliche Token (Tabelle `zugangstoken`, gespeichert nur als Hash). Für die Claude-Apps stellt der MCP-Server OAuth 2.1 (Authorization Code mit PKCE) bereit; nach der Anmeldung am CRM-Login entsteht daraus ein `zugangstoken` der Art `mcp` | Keine externen Identitätsdienste nötig. Claude als Client am Handy verlangt OAuth | R-01, T-08 |
| 7 | **Rechteprüfung zentral in der API** (Abhängigkeit je Endpunkt plus Zeilenfilter für R-02). Die Datenbank kennt nur einen technischen Nutzer | Einfach für 5–7 Nutzer. Der MCP-Server hat keine eigenen Rechte | R-01–R-03, T-08 |
| 8 | **Änderungsprotokoll per Datenbank-Trigger** (`protokoll_schreiben`). Die API setzt je Transaktion `SET LOCAL app.benutzer_id` und `app.kanal` (web, api, mcp, job, import, integration, abmeldung; CHECK ab Migration 0002, siehe 10.2) | Lückenlos, auch für Import und Worker | T-06 |
| 9 | **Frontend: React + TypeScript + Vite als PWA** (installierbar am Handy), UI-Bibliothek Mantine (responsive), `react-i18next` mit `frontend/src/i18n/de.json`. Italienisch = neue Datei `it.json` ohne Codeänderung. Auswahlwerte haben `uebersetzungen` (jsonb) | Mobil gut bedienbar, Texte in Sprachdateien | T-01, T-04 |
| 10 | **Worker** (Python, APScheduler, gleiche Codebasis): tägliches Backup, Wiedervorlage-Warnungen, Fristerinnerungen, Outlook-Abgleich, Nachfass-Mails, Monatsbericht, Löschfristen, Geocoding | Kein Redis oder Celery nötig. Jobs sind idempotent über `benachrichtigung.schluessel` | T-06, P-08, P-12, W-05 |
| 11 | **Backup:** `scripts/backup.sh` (`pg_dump -Fc` und Archiv des Volumes `dateien`), täglich vom Worker ausgelöst, Aufbewahrung laut `einstellung.backup_aufbewahrung_tage`, plus `scripts/restore.sh`. Ein Test stellt ein Backup in einer leeren Datenbank wieder her | DSGVO und Umzug | T-02, T-06 |
| 12 | **MCP-Server** in Python (offizielles `mcp`-SDK, Transport Streamable HTTP), eigener Container. Er ruft nur die REST-API auf, mit dem Token des angemeldeten Nutzers, und hat keinen Datenbankzugang | Rechte des angemeldeten Nutzers gelten automatisch | T-08, K-21 |
| 13 | **Schreiben über MCP ist zweistufig und wird vom Server erzwungen:** schreibende Werkzeuge legen nur einen `erfassung_entwurf` an und geben die Zusammenfassung zurück. Erst `entwurf_bestaetigen(id)` führt aus. Entwürfe verfallen nach 30 Minuten. Der Knopf „Sprachnotiz“ in der App nutzt dieselben Endpunkte | Ohne Bestätigung wird nichts gespeichert. Das gilt auch, wenn ein Client die Bestätigung überspringen wollte | T-08, K-21 |
| 14 | **Integrationen als Adapter** (Abschnitt 2). Jeder Adapter hat eine Implementierung `test` mit Beispieldaten aus `integrationen/beispieldaten/`. Die Auswahl erfolgt per Umgebungsvariable | Fremdsysteme sind offen, das Datenmodell hängt nicht davon ab | CLAUDE.md |
| 15 | **Tests:** pytest gegen eine echte PostgreSQL (eigene Test-Datenbank im Compose-Profil `test`), Playwright für Oberfläche und Handy-Ansicht (Viewport 390×844). Jeder Test trägt `@pytest.mark.anforderung("K-03")` bzw. `[K-03]` im Testnamen. Ein Skript erzeugt daraus die Nachweisliste für `ABNAHME.md` | Nachweis je Kennung | T-07 |
| 16 | **Erweiterbarkeit ohne Schemaänderung:** Auswahllisten in `auswahlliste`/`auswahlwert` (keine ENUM-Typen), eigene Felder in `feld_definition` mit Werten in der Spalte `zusatzfelder` (jsonb) | P-01 und R-03 verlangen das ausdrücklich | P-01, R-03 |
| 17 | **Geldbeträge** als `numeric(14,2)` (EK-Einzelpreise `numeric(14,4)`), alle Zeitpunkte `timestamptz`, Zeitzone Europe/Vienna in der Oberfläche | Keine Rundungsfehler | – |

### Abweichungen vom Vorschlag des orchestrators

1. **Zusätzlicher Container `web` (Caddy)** für die Auslieferung des Frontends und den Reverse Proxy. Damit laufen Frontend und API auf einer Adresse (keine CORS-Probleme), und in der EU-Cloud gibt es später HTTPS ohne Zusatzaufwand. HTTPS ist Voraussetzung, damit die Claude-App den MCP-Server erreicht.
2. **Kein Redis, kein Celery.** Der Worker ist ein einfacher Planer-Prozess (APScheduler) im selben Image wie die API.
3. **OAuth 2.1 im MCP-Server.** Ein bloßes Nutzer-Token reicht nicht, wenn Claude am Handy die Verbindung herstellt, denn die Claude-Apps melden sich bei entfernten MCP-Servern per OAuth an. Lokal (Claude Desktop) geht auch ein persönliches Token.
4. **PostgreSQL 16** festgelegt (nicht nur „PostgreSQL“) wegen `UNIQUE NULLS NOT DISTINCT` in `soll_wert`.

---

## 2. Integrationen (Adapter)

Gemeinsames Muster: Python-Protokoll (Interface) in `backend/app/integrationen/<name>/__init__.py`, Implementierungen `test` und `live` (bzw. mehrere), Auswahl über `<NAME>_ADAPTER`. Fehlende Zugangsdaten bedeuten Testmodus und einen Hinweis in `ABNAHME.md`. Alle Aufrufe werden protokolliert, aber ohne Inhalte.

| Integration | Kennungen | Adapter-Schnittstelle (Methoden) | Umgebungsvariablen | Testmodus |
|---|---|---|---|---|
| **Outlook / Microsoft Graph** | K-14, P-15, A-07, A-08 | `mails_abgleichen(benutzer, delta) -> [Mail]`, `mail_senden(nachricht)`, `kalender_abgleichen(benutzer, delta) -> [Termin]`, `termin_schreiben(aufgabe)`, `termin_loeschen(benutzer, event_id)` (ab Block P, 11.7) | `M365_ADAPTER=test\|graph`, `M365_TENANT_ID`, `M365_CLIENT_ID`, `M365_CLIENT_SECRET`, `EMAIL_ABLAGE=nur_crm\|alle` (Standard `nur_crm`) | JSON-Postfach und -Kalender mit Beispiel-Mails (Absender aus Beispielfirmen) |
| **Telefonanlage** | K-17 | eingehend: `POST /api/v1/integrationen/telefon/ereignis` (allgemeines JSON: richtung, rufnummer, nebenstelle, zeitpunkt, anlage_ref); ausgehend: `waehlen(nebenstelle, rufnummer)` | `TELEFON_ADAPTER=test\|tel_link\|<anlagenname>`, `TELEFON_URL`, `TELEFON_TOKEN` | Knopf „Testanruf simulieren“; `tel_link` öffnet `tel:` am Handy/PC |
| **Website-Formular** | K-20 | `POST /api/v1/integrationen/website/anfrage` mit HMAC-Signatur; Feldzuordnung konfigurierbar (JSON) | `WEBSITE_SECRET`, `WEBSITE_FELDZUORDNUNG` | Beispielanfragen per Skript `integrationen/beispieldaten/website_anfrage.sh` |
| **Lexware-Export** | A-01 | `exportieren(angebot, profil) -> Datei` (CSV oder XLSX) | keine; Profile liegen in `lexware_exportprofil` | Beispielprofil „Lexware Standard (Annahme)“ und Testangebot |
| **KI-Dienst** | K-15, K-21, A-06, P-19, W-05 | `zusammenfassen(text)`, `transkribieren(audio)`, `sprachnotiz_auswerten(text, kontext) -> Aktionen`, `pdf_auslesen(pdf) -> Positionen`, `texte_glaetten(positionen)`, `abschlusschance(projekt) -> (pct, begruendung)`, `auffaelligkeiten(kennzahlen) -> text` | `KI_ADAPTER=test\|ollama\|anthropic`, `KI_URL`, `KI_MODELL`, `KI_API_KEY`, `TRANSKRIPTION_ADAPTER=test\|whisper_lokal\|…` | regelbasierte, feste Antworten; Beispiel-PDF eines fiktiven Lieferanten |
| **EU-UID-Prüfung (VIES)** und Firmenrecherche | K-16, K-02 | `uid_pruefen(uid) -> Ergebnis`, `website_auslesen(url) -> Vorschlag` (Impressum: Name, Adresse, UID, Firmenbuchnummer) | `VIES_ADAPTER=test\|vies`, `VIES_URL`, `RECHERCHE_ADAPTER=test\|web` | Beispielantworten für gültige und ungültige UID |
| **Karten / Routing / Geocoding** | K-18 | `geocodieren(adresse) -> (breite, laenge)`, `route(start, stopps) -> Route`; Kartenkacheln im Browser | `GEO_ADAPTER=test\|nominatim`, `GEO_URL`, `ROUTING_ADAPTER=test\|osrm`, `ROUTING_URL`, `KARTE_KACHEL_URL` | feste Koordinaten je PLZ, Route per Nächster-Nachbar-Verfahren |
| **E-Mail-Versand (SMTP)** | K-19, A-07, A-08, W-05, P-08 | `senden(nachricht) -> message_id` | `MAIL_ADAPTER=test\|smtp\|graph`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORT`, `SMTP_ABSENDER` | Compose-Profil `mailpit` bzw. `.eml`-Dateien im Volume |

### Offene Fragen, die das Datenmodell nicht berühren

| Offene Frage | Kennung | Warum jede Antwort ohne Datenmodelländerung passt |
|---|---|---|
| Lexware-Version | A-01 | Das Format steckt in `lexware_exportprofil.spalten` (jsonb: Überschrift, Quelle, Format), dazu Trennzeichen, Zeichensatz und Dezimaltrenner. Jede Version bekommt ein eigenes Profil |
| Wer neue Felder anlegen darf | R-03 | Das ist nur das Recht `felder.verwalten`. Es steckt in keiner Rollenvorlage und wird je Person über `benutzer_recht` vergeben |
| E-Mail-Umfang (alle oder nur aus dem System) | K-14 | `email_nachricht.herkunft` (`crm` / `outlook_sync`) und die Variable `EMAIL_ABLAGE`: `nur_crm` (Standard) = nur Mails, die zu einer aus dem CRM gesendeten Mail gehören (Antwort über `In-Reply-To`/`References` auf eine Mail mit `herkunft = crm`); `alle` = alle Mails mit bekannten Firmen. Gespeichert wird in beiden Fällen gleich |
| Telefonanlage | K-17 | Allgemeines Ereignis-Endpunkt-Format plus Tabelle `anruf.anlage_ref`. Für eine konkrete Anlage kommt nur ein Adapter dazu |
| Website-System | K-20 | Endpunkt mit konfigurierbarer Feldzuordnung, Originaldaten in `lead.rohdaten`. Falls die Website nur Mails schickt, liest ein Mail-Adapter sie in denselben Endpunkt ein |
| KI-Dienst (Ollama oder Claude API) | A-06, K-15, W-05, P-19, K-21 | Nur der Adapter wechselt. Ergebnisse landen in vorhandenen Feldern (`ki_zusammenfassung`, `ki_wahrscheinlichkeit_pct`, `bericht.ki_hinweise`, `freigabe.daten`) |

---

## 3. Datenmodell

Konventionen: Primärschlüssel `id bigint identity`. `erstellt_am`, `geaendert_am` und `geaendert_von` werden per Trigger gesetzt. `zusatzfelder jsonb` enthält benutzerdefinierte Felder (R-03). Alle Fach-Tabellen haben den Protokoll-Trigger (T-06); ab Migration 0002 gilt das vollständig, die bewusst ausgenommenen Tabellen stehen mit Begründung in 10.1.

### 3.1 Grundsatz „jede Information nur einmal“

- **Person und Beschäftigung getrennt:** Ein Mensch ist genau eine Zeile in `person`. Firmenbezogene Daten (Funktion, Durchwahl, Firmen-E-Mail) stehen in `beschaeftigung`. Ein Firmenwechsel erzeugt keine Kopie der Person (K-05, K-07).
- **Der Verlauf hat eine eigene `firma_id`:** Wechselt eine Person die Firma, bleiben ihre alten Einträge bei der alten Firma (K-07).
- **Eine E-Mail ist eine Zeile** (`email_nachricht.internet_message_id` ist eindeutig). Betrifft sie mehrere Firmen, gibt es mehrere Verlaufseinträge, die auf dieselbe Mail verweisen (K-14).
- **Abgeleitete Werte werden nicht gespeichert:** gewichteter Umsatz, erwartete Marge, Materialmarge, Ampel (Sichten); Geschäftsjahr und CO₂-Einsparung (generierte Spalten).
- **Vorschläge sind keine Stammdaten:** Firmen- und Personenvorschläge liegen in `freigabe.daten`, Website-Anfragen und Tipps in `lead`. Erst die Freigabe legt eine `firma` an. So kollidieren unbestätigte Angaben nicht mit dem Dublettenschutz (K-02, K-04).
- **Der Import legt keine Dubletten an:** Liste 1 ist ein Kontaktverlauf. Eine Zeile wird ein `verlaufseintrag`, Projekte werden über `projekt.nummer` zusammengeführt, Kürzel über `benutzer.kuerzel`. Unsichere Fälle kommen in `pruefliste_eintrag`, nie in eine automatische Zusammenlegung (Z-01, Z-02).

### 3.2 Tabellen

Schreibweise: **Feld** Typ – Regel – Kennung. PK = Primärschlüssel, FK = Fremdschlüssel, UK = eindeutig.

#### Auswahllisten, Felder, Einstellungen

**auswahlliste** – [R-03] Kataloge
- `code` text PK · `bezeichnung` · `erweiterbar` bool · `system` bool

**auswahlwert** – [P-01] [K-01] [K-08] [K-11] [K-12] [P-03] [P-04] [A-02] [P-07] [P-17] [R-03] [T-04]
- `id` PK · `liste` FK auswahlliste · `code` · UK (`liste`, `code`)
- `bezeichnung` (de) · `uebersetzungen` jsonb (T-04) · `sortierung` int (K-09: Angebote zuerst) · `aktiv` · `system` (Systemwerte nicht löschbar) · `merkmale` jsonb (z. B. `{"offen": true}` je Projektphase)
- Listen und Startwerte: `firmentyp` (kunde, interessent, lieferant, partner_planer, partner_architekt, partner_elektriker), `kundenstatus` (angebot, chance, interesse, kontakt_halten, kein_bedarf), `klassifizierung` (a, b, c), `lead_quelle` (messe, website, planer, telefonakquise, partner, **kundentipp** für K-21, ab 0002 **telefon** als Startwert, Frage 16), `projektrolle` (auftraggeber, architekt, planer, elektriker, lieferant – erweiterbar), `projektphase` (die 8 Phasen aus P-03), `vertriebsweg` (direkt, elektriker), `verlustgrund`, `mitbewerber`, `verlaufsart`, `dokumentkategorie`, `foerderprogramm`, `veranstaltungsart`
- Ein Trigger (`auswahl_pruefen`) stellt sicher, dass jede FK-Spalte auf einen Wert der richtigen Liste zeigt

**feld_definition** – [R-03]
- `id` PK · `objekt` (firma, person, beschaeftigung, projekt, angebot, bestellung, lead) · `code` · UK (`objekt`, `code`) · `bezeichnung` · `uebersetzungen` · `datentyp` (text, zahl, datum, ja_nein, auswahl, mehrfachauswahl) · `auswahlliste` FK · `pflicht` · `aktiv` · `sortierung` · `erstellt_von`
- Die Werte stehen in `<objekt>.zusatzfelder[code]`. Die API prüft Typ und Pflicht

**einstellung** – [A-03] [P-08] [P-09] [P-16] [P-18] [A-08] [T-06]
- `schluessel` PK · `wert` jsonb (NULL = noch nicht festgelegt) · `beschreibung` · `kennungen`
- Schlüssel: `mindestmarge_pct`, `ampel_rot_ab_ueberfaellig`, `wiedervorlage_warnung_tage`, `co2_faktor_g_kwh_standard`, `nachfass_tage`, `garantie_monate_standard`, `backup_aufbewahrung_tage`, ab 0003 `ki_bewertung_nachts` (P-19). Startwerte siehe 11.2; „noch nicht bestätigt“ = `wert` gesetzt und `geaendert_von` leer

**nummernkreis** – [B-01]
- PK (`kreis`, `geschaeftsjahr`) · `letzte_nummer`. Die Funktion `naechste_nummer()` zieht die nächste Nummer atomar. Der Import setzt `letzte_nummer` auf die höchste vorhandene Nummer

#### Benutzer und Rechte

**rollenvorlage** – [R-01]: geschaeftsfuehrung, verkauf, innendienst, externe_akquise
**recht** – [R-01] [R-02] [R-03] [K-04] [A-03]: `code` PK, `bezeichnung`, `kennungen`
**rollenvorlage_recht** – [R-01]: PK (`rollenvorlage_id`, `recht_code`)
**benutzer_recht** – [R-01] [R-02] [R-03]: PK (`benutzer_id`, `recht_code`), `erlaubt` bool (true = zusätzlich, false = entzogen)
**Sicht v_benutzer_recht** – wirksame Rechte = Vorlage + Zusätze − Entzüge

**team** – [W-03]: `id`, `name` UK

**benutzer** – [R-01] [Z-01] [K-17] [T-04]
- `id` PK · `kuerzel` UK (Mitarbeiter-Kürzel aus Liste 1, Großbuchstaben) · `vorname`, `nachname` · `email` UK (klein geschrieben) · `passwort_hash` (NULL = kein Login, z. B. ehemalige Mitarbeiter aus dem Import) · `rollenvorlage_id` FK · `team_id` FK · `ist_verkaeufer` (P-08, P-09, W-02, W-03) · `nebenstelle` (K-17) · `sprache` (de/it) · `aktiv`

**zugangstoken** – [T-05] [T-08]: `benutzer_id`, `art` (sitzung, api, mcp), `token_hash` UK, `gueltig_bis`, `widerrufen_am`
**benutzer_verbindung** – [K-14] [P-15]: PK (`benutzer_id`, `dienst`), Token verschlüsselt, Delta-Token für Mail und Kalender

#### Firmen, Konzerne, Personen

**konzern** – [K-06] [W-02]: `id`, `name`, `name_normalisiert` UK, `notiz`

**firma** – [K-01] [K-02] [K-03] [K-04] [K-06] [K-08] [K-09] [K-11] [K-12] [K-16] [K-18] [K-21] [R-02] [R-03]

| Feld | Typ | Regel | Kennung |
|---|---|---|---|
| `id` | bigint | PK | |
| `name` | text | Pflicht | K-01 |
| `name_normalisiert` | text | per Trigger: klein, ohne Akzente, ohne Satzzeichen und Rechtsformen (GmbH, AG, KG, OG, e.U., Co …); GIN-Trigramm-Index | K-03 |
| `ist_gemeinde` | bool | | K-02 |
| `uid` | text | normalisiert (Großbuchstaben, ohne Leerzeichen), Format geprüft, **UK wenn gesetzt** | K-02, K-16 |
| `firmenbuchnummer` | text | normalisiert (ohne „FN“ und Leerzeichen, z. B. `123456A`), **UK wenn gesetzt** | K-02 |
| (`name_normalisiert`, `plz`) | | **UK für Gemeinden ohne UID und Firmenbuchnummer** | K-02 |
| `konzern_id` | FK konzern | „gehört zu Konzern“ | K-06 |
| `strasse`, `plz`, `ort`, `land` | text | | K-02, K-18 |
| `telefon` | text | E.164 (`+43…`) | K-17 |
| `email`, `website` | text | | K-14, K-16 |
| `geo_breite`, `geo_laenge` | numeric | beide oder keines | K-18 |
| `status_id` | FK auswahlwert (`kundenstatus`) | **Pflicht** | K-08 |
| `naechster_kontakt` | date | **Pflicht (NOT NULL)** | K-08, K-09 |
| `klassifizierung_id` | FK (`klassifizierung`) | A/B/C | K-11 |
| `lead_quelle_id` | FK (`lead_quelle`) | | K-12 |
| `tippgeber_firma_id`, `tippgeber_person_id` | FK | Verweis auf den Tippgeber | K-21 |
| `betreuer_id` | FK benutzer | eigene Kunden bei abgeschaltetem `firma.lesen_alle` | K-09, R-02 |
| `besuchsintervall_tage` | int | „Besuch fällig“ auf der Karte | K-18 |
| `aktiv` | bool | Fähnchen inaktiv | K-18 |
| `aehnliche_bestaetigt_von`, `_am` | | Nachweis der ausdrücklichen Bestätigung trotz ähnlicher Treffer | K-03 |
| `zusatzfelder` | jsonb | | R-03 |
| `erstellt_von` | FK benutzer | nur mit Recht `firma.anlegen` | K-04 |

**firma_typ** – [K-01]: PK (`firma_id`, `typ_id`), mehrere Typen je Firma (z. B. Kunde und Lieferant)

**person** – [K-05] [K-07] [K-19] [K-21] [T-06]
- `id` PK · `anrede`, `titel`, `vorname`, `nachname` · `name_normalisiert` (Trigramm, Dublettensuche Z-02) · `mobil` E.164 (K-17, wandert mit der Person) · `notiz` (nur geschäftlich Relevantes, K-21) · `werbung_erlaubt`, `werbung_einwilligung_am`, `werbung_widerspruch_am`, `abmelde_token` UK (K-19) · `anonymisiert_am` (T-06)

**beschaeftigung** – [K-05] [K-07]
- `id` PK · `person_id` FK · `firma_id` FK · `funktion`, `abteilung` · `telefon` (Durchwahl, K-17) · `email` (Zuordnung von Mails, K-14) · `ist_hauptkontakt` · `von`, `bis` (NULL = aktuell)
- **UK (`person_id`, `firma_id`) solange `bis` leer ist**
- Firmenwechsel (K-07): alte Zeile bekommt `bis`, neue Zeile bei der neuen Firma. Verlaufseinträge behalten ihre `firma_id`

#### Projekte

**projekt** – [P-03] [P-04] [P-05] [P-07] [P-08] [P-09] [P-16] [P-19] [K-12] [K-21] [Z-01] [R-03]

| Feld | Regel | Kennung |
|---|---|---|
| `nummer` text | **UK**, Pflicht (Liste 1: 3-stellige Nummern, „PN380“). Ab 0003 vergibt ein Trigger neue Nummern im Format `P-JJJJ-NNN` (siehe 11.1) | Z-01 |
| `fremdreferenz` | Kunden- oder Lieferantenreferenz aus Liste 1 | Z-01 |
| `name`, `beschreibung` | | P-03 |
| `phase_id` FK (`projektphase`), `phase_seit` | Pflicht | P-03 |
| `verantwortlich_id` FK benutzer | Hauptverkäufer, Pflicht bei offener Phase | P-08, P-09, W-03 |
| `vertriebsweg_id` FK (`vertriebsweg`) | direkt / über Elektriker | P-04, A-02 |
| `lead_quelle_id`, `tippgeber_firma_id`, `tippgeber_person_id`, `veranstaltung_id` | | K-12, K-21, Z-04 |
| `budgetpreis`, `wahrscheinlichkeit_pct` (0–100), `marge_pct`, `vergabemonat` (immer der 1. des Monats), `umsetzung_von`, `umsetzung_bis` | | P-05 |
| `wiedervorlage_am`, `wiedervorlage_notiz` | **Pflicht bei offener Phase** (Trigger) | P-08 |
| `verlustgrund_id` (Pflicht bei „verloren“), `mitbewerber_id`, `vergabepreis` | | P-07 |
| `verbrauch_alt_kwh_jahr`, `verbrauch_neu_kwh_jahr`, `co2_faktor_g_kwh`, `einsparung_kwh_jahr` (generiert), `einsparung_co2_kg_jahr` (generiert), `als_referenz_freigegeben` | | P-16 |
| `ki_wahrscheinlichkeit_pct`, `ki_begruendung`, `ki_bewertet_am` | zusätzlich zur Schätzung | P-19 |

**projekt_beteiligung** – [P-01] [P-02] [P-04]: `projekt_id`, `firma_id`, `rolle_id` (`projektrolle`), `ansprechpartner_id` FK beschaeftigung, `ist_rechnungsempfaenger` (P-04: über diesen Elektriker fakturiert, höchstens einer je Projekt). UK (`projekt_id`, `firma_id`, `rolle_id`)
**Sicht v_firma_projekte** – [P-02]

**projekt_provision** – [P-11] [P-10] [W-02]: `projekt_id`, genau eines von `benutzer_id` / `partner_firma_id`, `anteil_pct`. **Summe = 100 % je Projekt**, geprüft durch einen verzögerten Constraint-Trigger am Ende der Transaktion (ein CHECK kann das nicht)

**projekt_faktor** – [A-02]: PK (`projekt_id`, `produktgruppe_id`), angepasster Faktor
**ausschreibung** – [P-12]: `projekt_id`, `bezeichnung`, `ausschreibende_firma_id`, `abgabefrist`, `erinnerung_tage_vorher` smallint[], `abgegeben_am`
**foerderung** – [P-17]: `projekt_id`, `programm_id` (`foerderprogramm`), `status`, `frist_antrag`, `frist_nachweis`, Beträge

**Sichten:** `v_projekt_forecast` [P-06] [W-03] (gewichteter_umsatz = Budget × Wahrscheinlichkeit; erwartete_marge = Budget × Marge %; gewichtete_marge, siehe offene Frage), `v_wiedervorlage` [P-08], `v_pipeline_ampel` [P-09], `v_nachkalkulation` und `v_nachkalkulation_verkaeufer` [P-10] [P-11]

#### Angebote

**produktgruppe** – [A-02] · **aufschlagsfaktor** – [A-02]: PK (`produktgruppe_id`, `vertriebsweg_id`), `faktor`
**artikel** – [A-04] [A-06]: `lieferant_firma_id`, `artikelnummer` (UK je Lieferant), `hersteller`, `bezeichnung` (Trigramm), `produktgruppe_id`, `ek_listenpreis` (R-02)

**angebot** – [A-01] [A-02] [A-03] [A-05] [A-07] [A-08]
- `nummer` UK (CRM-Nummer) · `lexware_nummer` UK wenn gesetzt (z. B. „AG…“ aus Liste 1) · `firma_id` · `ansprechpartner_id` · `projekt_id` (optional) · `vorlage_angebot_id` (A-05: dupliziert aus) · `version` · `vertriebsweg_id` · `datum`, `gueltig_bis`
- `status`: entwurf → (freigabe_noetig →) freigegeben → versendet → angenommen / abgelehnt / storniert. Liegt die Marge unter `mindestmarge_pct`, verlangt die API eine `freigabe` vom Typ `mindestmarge` mit Recht `angebot.marge_freigeben` (A-03)
- `einleitung`, `schlusstext` (A-07) · `exportiert_am` (A-01) · `nachfass_stufe`, `naechstes_nachfassen_am`, `annahme_token` UK, `angenommen_am`, `angenommen_name` (A-08)

**angebot_position** – [A-01] [A-02] [A-04] [A-05] [A-06]: UK (`angebot_id`, `pos_nr`), `artikel_id`, `produktgruppe_id`, `text` (Trigramm), `menge`, `einheit`, `ek_einzel` (R-02), `faktor`, `vk_einzel`, `rabatt_pct`, `ist_optional`, `vk_gesamt` und `ek_gesamt` generiert

**lexware_exportprofil** – [A-01]: `name` UK, `format` (csv/xlsx), `trennzeichen`, `dezimaltrenner`, `zeichensatz`, `kopfzeile`, `spalten` jsonb, `ist_standard` (höchstens eines)
**lexware_export** – [A-01]: Protokoll der Exporte

#### Bestellungen, Lieferungen, Rechnungen

**bestellung** – [B-01] [B-02] [B-03] [W-02]
- `nummer` **UK**, Format `^B-[0-9]{4}-[0-9]{3,}$`, z. B. `B-2627-001`. Wird ohne Vorgabe per Trigger aus Geschäftsjahr und `nummernkreis` vergeben; der Import übernimmt vorhandene Nummern
- `kunde_firma_id`, `lieferant_firma_id` (beide Pflicht) · `projekt_id` **optional** (B-02) · `angebot_id` · `verkaeufer_id` · `bestelldatum` · `konditionen` · `ek_netto` (R-02), `vk_netto` · `geschaeftsjahr` **generiert** über `geschaeftsjahr(date)` (1.7.–30.6., B-03) · `liefertermin` · `status`

**lieferung** – [B-02] [P-18]: `bestellung_id`, `projekt_id` (Teillieferung → richtiges Projekt), `lieferdatum`, `lieferschein_nr`, `ek_netto`, `vk_netto`, `garantie_monate`, `garantie_bis`
**rechnung** – [P-10] [W-01] [W-02]: `art` (ausgang/eingang), `nummer`, `firma_id`, `projekt_id`, `bestellung_id`, `rechnungsdatum`, `betrag_netto` (negativ = Gutschrift), `geschaeftsjahr` generiert, `quelle`. UK (`art`, `firma_id`, `nummer`)
**reklamation** – [P-18]: `art` (reklamation/garantiefall), `firma_id`, `projekt_id`, `lieferung_id`, `lieferant_firma_id`, `gemeldet_am`, `beschreibung`, `status`, `verantwortlich_id`

#### Dokumente, Kommunikation, Verlauf, Aufgaben

**dokument** – [K-13] [P-13] [P-18] [A-06]: Metadaten (`dateiname`, `mime_typ`, `groesse_bytes`, `sha256`, `speicherpfad` UK im Volume `dateien`, `kategorie_id`). Verweis auf mindestens eines von `firma_id`, `projekt_id`, `angebot_id`, `bestellung_id`, `reklamation_id`

**textvorlage** – [A-07] [A-08] [K-19]: `art` (email, textbaustein, nachfass), `name`, `betreff`, `inhalt` mit Platzhaltern, `sprache`
**email_nachricht** – [K-14] [A-07] [A-08] [K-19]: `internet_message_id` UK, `richtung`, `herkunft` (crm/outlook_sync), `absender`, `empfaenger`, `betreff`, `inhalt_text`, `gesendet_am`, `angebot_id`, `tracking_token` UK, `erste_oeffnung_am`, `oeffnungen`
**anruf** – [K-17]: `anlage_ref` UK, `richtung`, `rufnummer`, `benutzer_id`, `beginn`, `dauer_sekunden`, `erkannt_firma_id`, `erkannt_person_id`, `herkunft` (ereignis, waehlen, testanruf; ab 0002, siehe 10.5)
**Sicht v_telefonverzeichnis** – [K-17]: alle Nummern aus `firma`, `beschaeftigung`, `person`
**mailing**, **mailing_empfaenger** – [K-19]: gespeicherter Zielgruppenfilter, Empfänger je Person (UK je Mailing). Ohne `werbung_erlaubt` bzw. nach Widerspruch → `ausgeschlossen`

**verlaufseintrag** – [K-07] [K-10] [K-14] [K-15] [K-17] [K-21] [Z-01]
- `firma_id` und/oder `projekt_id` (mindestens eines) · `person_id` · `art_id` (`verlaufsart`: notiz, telefon, email, besuch, sprachnotiz, import) · `zeitpunkt` · `betreff`, `text` (K-10), `ki_zusammenfassung` (K-15) · `quelle` (manuell, import, outlook, telefonanlage, website, sprachnotiz, mcp) · `email_nachricht_id`, `anruf_id` · `erfasst_von` (Kürzel → benutzer)
- UK (`email_nachricht_id`, `firma_id`): dieselbe Mail nur einmal je Firma

**aufgabe** – [P-14] [P-15] [Z-01]: `art` (aufgabe/termin), `titel`, `faellig_am` oder `beginn`/`ende`, `verantwortlich_id`, `firma_id` und/oder `projekt_id`, `person_id`, `erledigt_am`, `outlook_event_id` UK, `outlook_aenderung`, `outlook_sync_am`

**lead** – [K-12] [K-20] [K-21] [W-04] [Z-04] [T-08]: Eingang (`kanal`: website, mcp, sprachnotiz, manuell, veranstaltung, ab 0002 telefon), `quelle_id` (`lead_quelle`), `tippgeber_firma_id`, `tippgeber_person_id`, `veranstaltung_id`, Rohangaben (`firmenname`, `kontaktname`, `email`, `telefon`, `nachricht`, `rohdaten`), nach Bearbeitung `firma_id`/`projekt_id`, `status` (neu, in_bearbeitung, umgewandelt, verworfen), ab 0002 `extern_ref` (UK je `kanal`, Idempotenz K-20, siehe 10.4) und `anruf_id` (UK, Lead aus Anruf eines unbekannten Anrufers K-17, siehe 10.3). Bei der Umwandlung prüft die API K-02/K-03 und verlangt bei neuer Firma die Freigabe nach K-04

**veranstaltung**, **veranstaltung_teilnehmer** – [Z-04]: Messe/Veranstaltung mit Datum und Ort, Teilnehmer = Person, Firma oder eigener Mitarbeiter

#### Entwürfe und Freigaben

**erfassung_entwurf** – [T-08] [K-21] [K-15]
- `benutzer_id` · `kanal` (mcp, app_sprachnotiz) · `werkzeug` · `eingabe_text` (Transkript; Audio wird nicht gespeichert) · `erkannt_firma_id` · `zusammenfassung` (wird vorgelesen) · `aktionen` jsonb (Liste geplanter Schritte, z. B. `notiz`, `person_vorschlag`, `person_aenderung_vorschlag`, `lead`, `naechster_kontakt`) · `status` (entwurf, bestaetigt, verworfen, ausgefuehrt, fehler, abgelaufen) · `ablauf_am` (30 min) · `bestaetigt_am` · `ergebnis`

**freigabe** – [K-04] [K-16] [K-21] [A-03] [A-06]
- `typ` (firma_anlage, person_anlage, person_aenderung, mindestmarge, ki_angebot, ab 0003 auswahlwert_anlage für R-03/P-07, siehe 11.3) · `status` (offen, freigegeben, abgelehnt, zurueckgezogen) · `erforderliches_recht` FK recht · `daten` jsonb (Vorschlag) · `bezug_tabelle`/`bezug_id` (z. B. Angebot) · `ergebnis_tabelle`/`ergebnis_id` (angelegter Datensatz) · `entwurf_id` · `beantragt_von`/`_am` · `entschieden_von`/`_am` (Pflicht bei freigegeben/abgelehnt) · `kommentar`

**uid_pruefung** – [K-16] [K-02]: Ergebnis jeder VIES-Abfrage als Nachweis

#### Betrieb, Auswertung, Import, DSGVO

**benachrichtigung** – [P-08] [P-12] [P-17] [P-18] [K-04] [A-03]: `benutzer_id`, `art`, `titel`, `text`, Bezug, `schluessel` UK (keine doppelten Erinnerungen), `gelesen_am`, `email_gesendet_am`
**soll_wert** – [W-01] [W-03]: `geschaeftsjahr`, `monat`, optional `benutzer_id` oder `team_id`, `betrag`; UK NULLS NOT DISTINCT
**bericht** – [W-05]: `art` (monatsbericht), Zeitraum, `inhalt` jsonb, `ki_hinweise`, `versendet_am`, `empfaenger`
**tour**, **tour_stopp** – [K-18]: gespeicherte Tour mit Route (jsonb) und Reihenfolge der Firmen

**import_lauf** – [Z-01]: `liste` (Freitext: `liste1_kunden_projekte`, später `liste2_uebersicht`, `liste3_bestellungen`), `dateiname`, `sha256` (UK je Liste: dieselbe Datei nicht zweimal), `status`, `zeilen_gesamt`
**import_zeile** – [Z-01] [Z-02]: `lauf_id`, `zeilennummer` (UK je Lauf), `rohdaten` jsonb, `status` (neu, uebernommen, pruefliste, verworfen)
**import_zuordnung** – [Z-01]: welche Datensätze aus welcher Zeile entstanden sind (Herkunftsnachweis)
**pruefliste_eintrag** – [Z-02] [K-02] [K-03]: `art` (dublette_firma, dublette_person, dublette_projekt, firma_fehlt, wert_unklar, phase_unklar, kuerzel_unbekannt, pflichtfeld_fehlt), Bezug auf Importzeile und/oder Objekt, `kandidat_*`, `aehnlichkeit`, `vorschlag`, `status`. Jeder andere Status als `offen` verlangt `entschieden_von`. Es gibt keine automatische Zusammenlegung

**aenderungsprotokoll** – [T-06]: `zeitpunkt`, `benutzer_id`, `kanal` (web, api, mcp, job, import, integration, abmeldung oder leer; CHECK ab 0002), `tabelle`, `datensatz_id`, `aktion`, `alt`/`neu` jsonb
**loeschregel** – [T-06]: `objekt` PK, `frist_monate` (NULL = noch nicht festgelegt), `bezugsdatum`, `aktion` (loeschen/anonymisieren), `aktiv`
**dsgvo_vorgang** – [T-06]: `person_id`, `art` (auskunft, loeschung, berichtigung, widerspruch), `erledigt_am`, `erledigt_von`, `ergebnis`

### 3.3 Import Liste 1 im Datenmodell (nach docs/datenanalyse.md)

| Quelle | Ziel |
|---|---|
| Datei | `import_lauf` (liste = `liste1_kunden_projekte`) |
| jede Zeile Z1–Z51 | `import_zeile.rohdaten` |
| Zeile mit erkannter Firma oder Projektnummer | ein `verlaufseintrag` (quelle `import`, art `import` bzw. `telefon`/`email` nach Muster) + `import_zuordnung` |
| 3-stellige Nummer / „PN…“ | `projekt.nummer` (gleiche Nummer = gleiches Projekt) |
| Datumswerte in `auftragsnummer`/`projektsumme_eur` | `verlaufseintrag.zeitpunkt` |
| Kürzel (z. B. zwei bis drei Großbuchstaben) | `benutzer.kuerzel` → `verlaufseintrag.erfasst_von`; unbekannt → `pruefliste_eintrag` (`kuerzel_unbekannt`) |
| `AG…`-Nummern | `angebot.lexware_nummer` (nach Bestätigung von Frage 5 der Datenanalyse) |
| `naechster_schritt`, „ToDo“ | `aufgabe` |
| „WVL Kürzel: JJMMTT“ | `projekt.wiedervorlage_am` + `verantwortlich_id` |
| Mitbewerber / storniert | `projekt.phase_id` = verloren, `verlustgrund_id`, `mitbewerber_id` – nur nach Bestätigung auf der Prüfliste |
| Zeilen ohne Firma und ohne Projektnummer, Summen 0/10, Status „offen“ | `pruefliste_eintrag` (`firma_fehlt`, `wert_unklar`, `phase_unklar`) |
| ähnliche Firmennamen (z. B. mit/ohne Namenszusatz) | `pruefliste_eintrag` (`dublette_firma`, `aehnlichkeit` aus Trigramm) |

Liste 2 und 3 passen ohne Schemaänderung: neue Werte in `import_lauf.liste`, Zielobjekte `firma`, `person`, `beschaeftigung`, `bestellung`, `lieferung` sind vorhanden.

---

## 4. Rechtemodell

### 4.1 Rollenvorlagen und Rechte je Person (R-01, R-02, R-03)

- Jeder Nutzer hat genau eine `rollenvorlage`. Mit `benutzer_recht` lassen sich je Person Rechte **hinzufügen oder entziehen**. Wirksam ist `v_benutzer_recht`.
- **R-02:** `firma.lesen_alle` und `preise.ek_sehen` sind in allen Vorlagen enthalten („vorerst sehen alle alles“) und lassen sich je Person mit `erlaubt = false` abschalten.
  - Ohne `firma.lesen_alle` sieht die Person nur Firmen, deren `betreuer_id` sie ist oder an deren Projekten sie beteiligt ist (Verantwortung oder Provision).
  - Ohne `preise.ek_sehen` entfernt die API alle EK-Felder (`ek_*`, `materialmarge`, Lieferantenrechnungen) aus den Antworten. Das gilt auch für MCP und Exporte.
- **R-03:** `felder.verwalten` steckt in keiner Vorlage und wird je Person vergeben (offen, wer).

Vorgeschlagene Zuordnung (steht als Startwert in `schema.sql`, Bestätigung durch Samuel nötig):

| Recht | GF | Verkauf | Innendienst/Technik | Externe Akquise |
|---|---|---|---|---|
| firma.lesen_alle (R-02) | x | x | x | x |
| preise.ek_sehen (R-02) | x | x | x | x |
| firma.vorschlagen (K-04) | x | x | x | x |
| firma.anlegen (K-04, Freigabe Firmenvorschläge) | – | – | x | – |
| firma.bearbeiten | x | x | x | – |
| person.freigeben (K-21) | x | – | x | – |
| projekt.bearbeiten | x | x | x | – |
| angebot.bearbeiten | x | x | x | – |
| angebot.marge_freigeben (A-03) | x | – | – | – |
| bestellung.bearbeiten | x | x | x | – |
| auswertung.alle / eigene | alle | eigene | eigene | – |
| bericht.empfangen (W-05, P-08) | x | – | – | – |
| mailing.versenden (K-19) | x | – | x | – |
| benutzer.verwalten, einstellungen.verwalten, dsgvo.ausfuehren, protokoll.lesen | x | – | – | – |
| import.ausfuehren (Z-01, Z-02) | – | – | x | – |
| rechnung.bearbeiten (P-10, W-01, W-02; ab 0003, Lieferantenrechnungen zusätzlich nur mit preise.ek_sehen) | x | – | x | – |
| provision.bearbeiten (P-11, W-02; ab 0003) | x | – | – | – |
| felder.verwalten (R-03) | offen | offen | offen | offen |

### 4.2 Freigabe-Workflows

| Workflow | Auslöser | Ablage | Wer entscheidet | Ergebnis |
|---|---|---|---|---|
| **Firmenvorschlag** (K-04) | Person ohne `firma.anlegen` legt eine Firma an, oder Lead-Umwandlung, oder K-16-Recherche | `freigabe` typ `firma_anlage`, `daten` = Firmendaten inkl. VIES-Ergebnis | Recht `firma.anlegen` | Freigabe legt `firma` an (mit Prüfung K-02/K-03), `ergebnis_id` gesetzt, Benachrichtigung an den Antragsteller |
| **Mindestmarge** (A-03) | Angebot soll versendet/exportiert werden, Marge < `mindestmarge_pct` | `freigabe` typ `mindestmarge`, Bezug `angebot` | Recht `angebot.marge_freigeben` (GF) | `angebot.status` freigegeben; ohne Freigabe sperrt die API Versand und Export |
| **Vorschläge aus Sprachnotiz** (K-21) | bestätigter `erfassung_entwurf` mit neuem oder geändertem Ansprechpartner | `freigabe` typ `person_anlage` / `person_aenderung`, `entwurf_id` gesetzt | Recht `person.freigeben` | `person` + `beschaeftigung` angelegt bzw. geändert |
| **KI-Angebot aus PDF** (A-06) | Lieferanten-PDF hochgeladen und ausgelesen | `freigabe` typ `ki_angebot`, `daten` = Positionen mit Faktor | Recht `angebot.bearbeiten` | Positionen werden ins Angebot übernommen |
| **Auswahlwert-Vorschlag** (R-03, P-07; ab 0003) | Person ohne `felder.verwalten` tippt einen neuen Wert in eine erweiterbare Liste, z. B. einen neuen Mitbewerber beim Verlust | `freigabe` typ `auswahlwert_anlage`, `daten` = Liste, Bezeichnung, Zielspalte; Bezug `projekt`; je Liste und normalisiertem Namen nur eine offene Freigabe | Recht `felder.verwalten`; hat es niemand, geht der Hinweis an `benutzer.verwalten` | Wert angelegt **oder** vorhandener zugeordnet, Zielspalte in den bezogenen Projekten gesetzt (11.3) |

Notiz, nächster Kontakt und Lead aus einer Sprachnotiz werden nach der Bestätigung durch den Nutzer direkt gespeichert. Nur neue oder geänderte Ansprechpartner gehen in die Freigabe, wie K-21 es verlangt. Eine neue Firma aus einem Tipp wird zunächst ein `lead`.

---

## 5. API-Übersicht (REST, `/api/v1`, OpenAPI)

Alle Listen-Endpunkte haben Filter, Sortierung und Seitenblättern (`?seite=&pro_seite=`). Fehler kommen einheitlich als `{code, meldung, details}`. Dublettenfehler liefern HTTP 409 mit Treffern.

| Ressource | Wichtige Endpunkte | Kennungen |
|---|---|---|
| Anmeldung | `POST /auth/anmelden`, `POST /auth/abmelden`, `GET /auth/ich` (inkl. wirksame Rechte), `POST /auth/token` | R-01, T-08 |
| Benutzer & Rechte | `GET/POST/PATCH /benutzer`, `PUT /benutzer/{id}/rechte`, `GET /rollenvorlagen`, `GET /rechte` | R-01, R-02, R-03 |
| Auswahllisten & Felder | `GET /auswahllisten`, `POST /auswahllisten/{code}/werte`, `GET/POST/PATCH /felddefinitionen` | P-01, R-03, T-04 |
| Einstellungen & Faktoren | `GET/PATCH /einstellungen/{schluessel}`, `GET/PUT /produktgruppen/{id}/faktoren`, `GET/POST /soll-werte` | A-02, A-03, P-09, W-01 |
| Firmen | `GET /firmen`, `GET /firmen/aehnliche?name=` (beim Tippen), `POST /firmen` (409 bei UID/FN-Dublette, 409 bei ähnlichen Treffern ohne `aehnliche_bestaetigt=true`, 403 ohne `firma.anlegen`), `GET/PATCH /firmen/{id}`, `GET /firmen/{id}/projekte`, `GET /firmen/{id}/verlauf`, `GET /firmen/{id}/ansprechpartner` | K-01–K-04, K-08, K-11, K-12, P-02, R-02 |
| Firmenvorschläge & Recherche | `POST /firmenvorschlaege`, `POST /firmen/recherche` (Name oder Website), `GET /uid/{uid}/pruefung` | K-04, K-16 |
| Konzerne | `GET/POST/PATCH /konzerne`, `GET /konzerne/{id}/firmen` | K-06 |
| Personen | `GET/POST/PATCH /personen`, `POST /personen/{id}/firmenwechsel`, `POST /personen/{id}/beschaeftigungen` | K-05, K-07 |
| Heute anrufen | `GET /heute-anrufen?benutzer=` | K-09 |
| Verlauf | `POST /verlauf`, `PATCH /verlauf/{id}`, `POST /verlauf/{id}/zusammenfassen` | K-10, K-15 |
| Sprachnotiz & Entwürfe | `POST /sprachnotizen` (Audio oder Text → Entwurf), `POST /entwuerfe` (Einzelaktion als Entwurf, für MCP), `GET /entwuerfe/{id}`, `PATCH /entwuerfe/{id}` (korrigieren), `POST /entwuerfe/{id}/bestaetigen`, `POST /entwuerfe/{id}/verwerfen` | K-21, K-15, T-08 |
| Freigaben | `GET /freigaben?status=offen`, `POST /freigaben/{id}/entscheiden` | K-04, K-21, A-03, A-06 |
| Leads | `GET/POST/PATCH /leads`, `POST /leads/{id}/umwandeln` | K-12, K-20, K-21 |
| Dokumente | `POST /dokumente` (Upload, multipart), `GET /dokumente?firma_id=&projekt_id=`, `GET /dokumente/{id}/datei` | K-13, P-13 |
| E-Mail | `GET /emails?firma_id=`, `POST /emails` (aus Vorlage senden), `POST /integrationen/outlook/verbinden`, `GET /t/{token}` (Öffnungspixel, ohne Login) | K-14, A-07, A-08 |
| Telefonie | `POST /integrationen/telefon/ereignis`, `GET /telefon/erkennen?nummer=`, `POST /telefon/waehlen` | K-17 |
| Karte & Touren | `GET /karte/firmen?status=` (Fähnchen aktiv/fällig/inaktiv), `POST /touren/vorschlag`, `GET/POST /touren` | K-18 |
| Mailings | `GET/POST/PATCH /mailings`, `GET /mailings/{id}/empfaenger-vorschau`, `POST /mailings/{id}/senden`, `GET /abmelden/{token}` (ohne Login) | K-19 |
| Website | `POST /integrationen/website/anfrage` (HMAC) | K-20 |
| Projekte | `GET/POST/PATCH /projekte`, `PUT /projekte/{id}/beteiligte`, `PUT /projekte/{id}/provisionen`, `PUT /projekte/{id}/faktoren`, `GET /projekte/{id}/nachkalkulation`, `POST /projekte/{id}/ki-bewertung` | P-01–P-11, P-19, A-02 |
| Wiedervorlagen | `GET /wiedervorlagen?benutzer=&faellig_bis=` | P-08 |
| Ausschreibungen, Förderungen | `GET/POST/PATCH /ausschreibungen`, `GET/POST/PATCH /foerderungen` | P-12, P-17 |
| Aufgaben & Termine | `GET/POST/PATCH /aufgaben`, `POST /aufgaben/{id}/erledigt` | P-14, P-15 |
| Referenzliste | `GET /referenzliste?format=pdf\|xlsx` | P-16 |
| Lieferungen, Reklamationen | `GET/POST/PATCH /bestellungen/{id}/lieferungen`, `GET/POST/PATCH /reklamationen` | B-02, P-18 |
| Angebote | `GET/POST/PATCH /angebote`, `PUT /angebote/{id}/positionen`, `GET /angebotspositionen/aehnliche?text=&artikel_id=`, `POST /angebote/{id}/duplizieren` (mit Mengenfaktor), `POST /angebote/{id}/versenden`, `GET /angebote/{id}/export?profil=`, `POST /angebote/aus-pdf`, `GET/POST /annahme/{token}` (ohne Login) | A-01–A-08 |
| Artikel, Exportprofile, Textvorlagen | `GET/POST/PATCH /artikel`, `/lexware-exportprofile`, `/textvorlagen` | A-01, A-04, A-07 |
| Bestellungen | `GET /bestellungen?gj=&vorjahr=true`, `POST /bestellungen` (Nummer automatisch), `PATCH /bestellungen/{id}` | B-01–B-03 |
| Rechnungen | `GET/POST/PATCH /rechnungen` | P-10, W-01, W-02 |
| Auswertungen | `GET /auswertungen/ist-soll?gj=`, `/umsatz-marge?gruppe=verkaeufer\|kunde\|konzern\|lieferant`, `/forecast?gruppe=monat\|verkaeufer\|team\|gesamt`, `/pipeline-ampel`, `/lead-quellen`, `/verlustgruende` | W-01–W-04, P-09 |
| Berichte | `GET /berichte`, `POST /berichte/monatsbericht` (manuell auslösen) | W-05 |
| Veranstaltungen | `GET/POST/PATCH /veranstaltungen`, `PUT /veranstaltungen/{id}/teilnehmer` | Z-04 |
| Import & Prüfliste | `POST /importe` (Datei + Liste), `GET /importe/{id}`, `GET /pruefliste?status=offen`, `POST /pruefliste/{id}/entscheiden` | Z-01, Z-02 |
| DSGVO & Protokoll | `GET /personen/{id}/auskunft` (JSON/PDF), `POST /personen/{id}/loeschen` (Anonymisierung inkl. Protokoll), `GET /protokoll?tabelle=&id=` | T-06 |
| System | `GET /gesundheit`, `GET /openapi.json` | T-03, T-05 |

### 5.1 MCP-Server (T-08)

Werkzeuge (lesend sofort, schreibend nur als Entwurf):

| Werkzeug | Art | REST-Aufruf | Kennungen |
|---|---|---|---|
| `firma_suchen(text)` | lesen | `GET /firmen/aehnliche`, `GET /firmen` | T-08, K-03, K-21 |
| `verlauf_lesen(firma_id, anzahl)` | lesen | `GET /firmen/{id}/verlauf` | T-08, K-10 |
| `faellige_kunden(datum)` | lesen | `GET /heute-anrufen` | T-08, K-09 |
| `notiz_anlegen(firma_id, text)` | Entwurf | `POST /entwuerfe` | T-08, K-10 |
| `ansprechpartner_vorschlagen(firma_id, person)` | Entwurf → Freigabe | `POST /entwuerfe` | T-08, K-21, K-04 |
| `lead_anlegen(beschreibung, tippgeber)` | Entwurf | `POST /entwuerfe` | T-08, K-21, K-12 |
| `naechsten_kontakt_setzen(firma_id, datum)` | Entwurf | `POST /entwuerfe` | T-08, K-08 |
| `besuch_erfassen(freitext)` | Entwurf: erkennt die Firma, zerlegt den Text in die Aktionen von K-21 | `POST /sprachnotizen` | K-21, K-15 |
| `entwurf_bestaetigen(entwurf_id)` / `entwurf_verwerfen` / `entwurf_korrigieren` | Ausführung | `POST /entwuerfe/{id}/bestaetigen` | T-08, K-21 |

- Schreibende Werkzeuge sind im MCP mit `destructiveHint` gekennzeichnet. Sie liefern die Zusammenfassung zum Vorlesen. Gespeichert wird erst nach `entwurf_bestaetigen`, und das prüft der Server.
- Der Verlaufseintrag trägt `quelle = mcp` bzw. `sprachnotiz`. Das Protokoll trägt `kanal = mcp`.
- Datenschutz (K-21): Die Auswertung (KI-Adapter) hat die Anweisung, nur geschäftlich relevante private Angaben zu übernehmen und keine Gesundheits- oder sonstigen sensiblen Daten (Art. 9 DSGVO). Zusätzlich prüft die API den Text gegen eine Liste von Begriffen und markiert Treffer im Entwurf, damit der Nutzer sie vor der Bestätigung entfernen kann.

---

## 6. Ansichten der Oberfläche

Mobil-first (T-01): untere Navigationsleiste am Handy, Seitenleiste am PC. Alle Texte in `i18n/de.json` (T-04).

| Ansicht | Inhalt | Kennungen |
|---|---|---|
| Anmeldung | Login, Sprache | R-01, T-04 |
| **Heute anrufen** (Startseite Verkauf) | fällige Firmen, sortiert nach Status (Angebote zuerst), dann Datum; Klick zum Wählen; „nächster Kontakt“ direkt setzen | K-09, K-08, K-17 |
| **Knopf „Sprachnotiz“** (immer sichtbar am Handy) | aufnehmen oder diktieren → Zusammenfassung mit erkannter Firma und Aktionen → korrigieren → bestätigen | K-21, K-15 |
| Firmenliste / Suche | Filter Typ, Status, A/B/C, Lead-Quelle, Konzern, Betreuer | K-01, K-08, K-11, K-12, R-02 |
| Firma anlegen | Live-Vorschläge ähnlicher Firmen beim Tippen, Bestätigungsdialog, Sperre bei UID/FN-Dublette, „aus dem Internet“ (Name/Website → Vorschlag + VIES), bei fehlendem Recht „Vorschlag einreichen“ | K-02, K-03, K-04, K-16 |
| Firma-Detail | Stammdaten, Typen, Konzern, Status + nächster Kontakt, Tabs: Ansprechpartner, Verlauf (Notizen, Mails, Anrufe), Projekte mit Rolle, Angebote, Bestellungen, Aufgaben, Dokumente | K-01, K-05–K-14, K-17, P-02, P-14 |
| Person-Detail | Beschäftigungen (aktuell und früher), Firmenwechsel, Werbeeinwilligung, DSGVO-Auskunft/Löschung | K-05, K-07, K-19, T-06 |
| Konzerne (`/konzerne`) | Liste der Konzerne mit Suche und Seitenblättern, „Konzern anlegen“ (Name, Notiz); erreichbar über „Mehr“ | K-06 |
| Konzern-Detail (`/konzerne/:id`) | Gesellschaften des Konzerns (nur sichtbare, R-02); Konzernumsatz folgt mit den Auswertungen (W-02) | K-06, W-02 |
| Projektliste / Pipeline | Liste und Kanban nach Phase, Filter Verkäufer | P-03, W-03 |
| Projekt-Detail | Beteiligte mit Rollen, Phase, Vertriebsweg, Forecast (gewichteter Umsatz und erwartete Marge getrennt, KI-Schätzung daneben), Verlust, Wiedervorlage, Provisionen, Faktoren, Nachkalkulation, Ausschreibung, Förderungen, Energie/CO₂, Dokumente, Aufgaben, Reklamationen | P-01–P-19 |
| Meine Wiedervorlagen & Aufgaben | tägliche Liste je Verkäufer, Termine | P-08, P-14, P-15 |
| Angebot-Editor | Positionen, Faktor je Produktgruppe/Vertriebsweg, ähnliche frühere Positionen mit Preis, Marge, Mindestmarge-Hinweis, Duplizieren mit Stückzahl, PDF-Import, Textbausteine, Export Lexware, Versand, Nachfass-Status | A-01–A-08 |
| Bestellliste | Nummer, Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer; Filter Geschäftsjahr + Vorjahr; Lieferungen | B-01–B-03 |
| Karte & Tour | Fähnchen aktiv / Besuch fällig / inaktiv, Tour zusammenstellen, Routenvorschlag | K-18 |
| Leads-Eingang | Website-Anfragen, Tipps, Messe-Kontakte; zuordnen oder umwandeln | K-20, K-21, K-12 |
| Freigaben | offene Firmen-, Personen-, Margen- und KI-Freigaben | K-04, K-21, A-03, A-06 |
| Mailings | Zielgruppe filtern, Vorschau, senden | K-19 |
| Auswertungen / Dashboard | Ist-Soll, Umsatz/Marge, Forecast, Pipeline-Ampel, Lead-Quellen, Verlustgründe, Referenzliste | W-01–W-04, P-09, P-16 |
| Berichte | Monatsberichte | W-05 |
| Veranstaltungen | Messen mit Teilnehmern | Z-04 |
| Verwaltung | Benutzer und Rechte, Auswahllisten, eigene Felder, Einstellungen, Faktoren, Soll-Werte, Exportprofile, Textvorlagen, Löschfristen, Protokoll | R-01–R-03, A-01, A-02, A-07, T-06 |
| Import & Prüfliste | Import starten, Prüfliste entscheiden (Zusammenlegen nur per Klick) | Z-01, Z-02 |
| Hilfe | Link auf das Handbuch | Z-03 |

---

## 7. Hintergrundjobs (Worker)

| Job | Takt | Kennungen |
|---|---|---|
| Backup (`pg_dump` + Volume `dateien`), Aufräumen alter Backups | täglich 02:00 | T-06 |
| Wiedervorlagen: Benachrichtigung je Verkäufer; Warnung an Personen mit `bericht.empfangen`, wenn länger als `wiedervorlage_warnung_tage` überfällig | täglich 06:00 | P-08 |
| Fristen: Ausschreibungen, Förderungen, Garantieablauf | täglich 06:00 | P-12, P-17, P-18 |
| Outlook-Abgleich Mail + Kalender | alle 10 min | K-14, P-15 |
| Nachfass-Mails zu Angeboten | täglich | A-08 |
| Mailing-Versand | bei Start/Plan | K-19 |
| KI-Abschlusschance offener Projekte | nachts | P-19 |
| Monatsbericht mit KI-Hinweisen | 1. des Monats | W-05 |
| Löschfristen anwenden, abgelaufene Entwürfe schließen | täglich | T-06, T-08 |
| Geocoding neuer Adressen | stündlich | K-18 |

---

## 8. Abdeckungsmatrix (alle 63 Kennungen)

| Kennung | Tabellen / Sichten | Endpunkte | Ansicht | Job / Sonstiges |
|---|---|---|---|---|
| **K-01** | firma, firma_typ, auswahlwert (firmentyp) | /firmen | Firma-Detail, Firmenliste | – |
| **K-02** | firma (UK uid, UK firmenbuchnummer, UK Gemeinde name_normalisiert+plz), uid_pruefung, pruefliste_eintrag | POST /firmen (409) | Firma anlegen | Import-Dublettencheck |
| **K-03** | firma.name_normalisiert (Trigramm), firma.aehnliche_bestaetigt_* | GET /firmen/aehnliche, POST /firmen | Firma anlegen (Live-Vorschläge) | – |
| **K-04** | freigabe (firma_anlage), recht firma.anlegen / firma.vorschlagen | POST /firmenvorschlaege, /freigaben | Firma anlegen, Freigaben | Benachrichtigung |
| **K-05** | person, beschaeftigung | /personen, /firmen/{id}/ansprechpartner | Firma-Detail, Person-Detail | – |
| **K-06** | konzern, firma.konzern_id | /konzerne, /auswertungen/umsatz-marge?gruppe=konzern | Konzerne, Konzern-Detail | – |
| **K-07** | beschaeftigung (von/bis), verlaufseintrag.firma_id | POST /personen/{id}/firmenwechsel | Person-Detail | – |
| **K-08** | firma.status_id, firma.naechster_kontakt (NOT NULL) | PATCH /firmen/{id} | Firma-Detail, Heute anrufen | – |
| **K-09** | v_heute_anrufen, auswahlwert.sortierung | GET /heute-anrufen | Heute anrufen | MCP faellige_kunden |
| **K-10** | verlaufseintrag | /verlauf, /firmen/{id}/verlauf | Firma-Detail Verlauf | – |
| **K-11** | firma.klassifizierung_id | /firmen | Firma-Detail, Filter | – |
| **K-12** | firma.lead_quelle_id, projekt.lead_quelle_id, lead.quelle_id | /firmen, /projekte, /leads | Firma, Projekt, Leads | – |
| **K-13** | dokument.firma_id | /dokumente | Firma-Detail Dokumente | Backup Volume |
| **K-14** | email_nachricht, verlaufseintrag.email_nachricht_id, beschaeftigung.email, benutzer_verbindung | /emails, /integrationen/outlook/verbinden | Firma-Detail Verlauf | Outlook-Abgleich |
| **K-15** | verlaufseintrag.ki_zusammenfassung, erfassung_entwurf | POST /verlauf/{id}/zusammenfassen, /sprachnotizen | Verlauf, Sprachnotiz | KI-Adapter |
| **K-16** | freigabe (firma_anlage), uid_pruefung | POST /firmen/recherche, /uid/{uid}/pruefung | Firma anlegen „aus dem Internet“ | VIES- und Recherche-Adapter |
| **K-17** | anruf (inkl. herkunft), v_telefonverzeichnis, benutzer.nebenstelle, verlaufseintrag.anruf_id, lead.anruf_id | /integrationen/telefon/ereignis, /telefon/erkennen, /telefon/waehlen | Anruf-Hinweis, Telefonnotiz, Klick zum Wählen | Telefon-Adapter |
| **K-18** | firma.geo_*, firma.besuchsintervall_tage, firma.aktiv, tour, tour_stopp | /karte/firmen, /touren | Karte & Tour | Geocoding |
| **K-19** | mailing, mailing_empfaenger, person.werbung_*, textvorlage | /mailings, /abmelden/{token} | Mailings | Mailing-Versand |
| **K-20** | lead (kanal website, rohdaten, extern_ref UK je kanal) | POST /integrationen/website/anfrage | Leads-Eingang | – |
| **K-21** | erfassung_entwurf, freigabe (person_*), lead (kundentipp, tippgeber_*), verlaufseintrag, firma.naechster_kontakt | /sprachnotizen, /entwuerfe/{id}/bestaetigen, MCP besuch_erfassen | Knopf „Sprachnotiz“ | MCP-Server, KI-Adapter |
| **P-01** | projekt_beteiligung, auswahlwert (projektrolle, erweiterbar) | PUT /projekte/{id}/beteiligte, /auswahllisten | Projekt-Detail | – |
| **P-02** | v_firma_projekte | GET /firmen/{id}/projekte | Firma-Detail Projekte | – |
| **P-03** | projekt.phase_id, auswahlwert (projektphase) | PATCH /projekte/{id} | Pipeline (Kanban) | – |
| **P-04** | projekt.vertriebsweg_id, projekt_beteiligung.ist_rechnungsempfaenger | /projekte | Projekt-Detail | – |
| **P-05** | projekt.budgetpreis, wahrscheinlichkeit_pct, marge_pct, vergabemonat, umsetzung_von/bis | /projekte | Projekt-Detail | – |
| **P-06** | v_projekt_forecast (gewichteter_umsatz, erwartete_marge) | GET /projekte/{id}, /auswertungen/forecast | Projekt-Detail, Dashboard | – |
| **P-07** | projekt.verlustgrund_id, mitbewerber_id, vergabepreis, Trigger, Startwerte verlustgrund, freigabe auswahlwert_anlage (neuer Mitbewerber, 11.3) | PATCH /projekte/{id}, /freigaben | Projekt-Detail | – |
| **P-08** | projekt.wiedervorlage_am, verantwortlich_id, Trigger, v_wiedervorlage, benachrichtigung, einstellung wiedervorlage_warnung_tage | GET /wiedervorlagen | Meine Wiedervorlagen | täglicher Warn-Job |
| **P-09** | v_pipeline_ampel (ab 0003 mit anzahl_pipeline, volumen_pipeline_gewichtet), einstellung ampel_rot_ab_ueberfaellig | GET /auswertungen/pipeline-ampel | Dashboard | – |
| **P-10** | rechnung, v_nachkalkulation, v_nachkalkulation_verkaeufer (ab 0003 mit Rückfall auf den Verantwortlichen), recht rechnung.bearbeiten | GET /projekte/{id}/nachkalkulation, /rechnungen | Projekt-Detail | – |
| **P-11** | projekt_provision (Summe 100 %, Constraint-Trigger), recht provision.bearbeiten | PUT /projekte/{id}/provisionen | Projekt-Detail | – |
| **P-12** | ausschreibung, benachrichtigung | /ausschreibungen | Projekt-Detail | Fristen-Job |
| **P-13** | dokument.projekt_id, auswahlwert (dokumentkategorie) | /dokumente | Projekt-Detail Dokumente | Backup Volume |
| **P-14** | aufgabe | /aufgaben | Meine Aufgaben, Firma/Projekt | – |
| **P-15** | aufgabe.outlook_*, benutzer_verbindung | /integrationen/outlook/verbinden | Meine Aufgaben | Kalender-Abgleich |
| **P-16** | projekt.verbrauch_*, einsparung_* (generiert), als_referenz_freigegeben | GET /referenzliste | Projekt-Detail, Auswertungen | – |
| **P-17** | foerderung | /foerderungen | Projekt-Detail | Fristen-Job |
| **P-18** | lieferung.garantie_bis, reklamation | /reklamationen, /bestellungen/{id}/lieferungen | Projekt-Detail | Garantie-Job. **Teilweise bis Block B** (Reklamationen/Garantiefälle in Block P, Garantieablauf je Lieferung mit Block B, siehe 11.5) |
| **P-19** | projekt.ki_wahrscheinlichkeit_pct, ki_begruendung | POST /projekte/{id}/ki-bewertung | Projekt-Detail | nächtlicher KI-Job |
| **A-01** | lexware_exportprofil, lexware_export, angebot.lexware_nummer, angebot_position | GET /angebote/{id}/export | Angebot-Editor, Verwaltung | Lexware-Adapter |
| **A-02** | produktgruppe, aufschlagsfaktor, projekt_faktor, angebot_position.faktor | /produktgruppen/{id}/faktoren, /projekte/{id}/faktoren | Angebot-Editor, Verwaltung | – |
| **A-03** | einstellung mindestmarge_pct, freigabe (mindestmarge), angebot.status | POST /angebote/{id}/versenden, /freigaben | Angebot-Editor, Freigaben | – |
| **A-04** | artikel, angebot_position (Trigramm auf text) | GET /angebotspositionen/aehnliche | Angebot-Editor | – |
| **A-05** | angebot.vorlage_angebot_id | POST /angebote/{id}/duplizieren | Angebot-Editor | – |
| **A-06** | dokument (lieferanten_pdf), freigabe (ki_angebot), artikel | POST /angebote/aus-pdf | Angebot-Editor, Freigaben | KI-Adapter |
| **A-07** | textvorlage, angebot.einleitung/schlusstext | /textvorlagen, POST /emails | Angebot-Editor, Verwaltung | – |
| **A-08** | email_nachricht.tracking_token/oeffnungen, angebot.nachfass_*, angebot.annahme_token/angenommen_* | GET /t/{token}, /annahme/{token} | Angebot-Editor | Nachfass-Job |
| **B-01** | bestellung, nummernkreis, Trigger bestellnummer_vergeben | /bestellungen | Bestellliste | – |
| **B-02** | bestellung.projekt_id (optional), lieferung.projekt_id | /bestellungen/{id}/lieferungen | Bestellliste | – |
| **B-03** | geschaeftsjahr() und generierte Spalten bestellung/rechnung.geschaeftsjahr | GET /bestellungen?gj=&vorjahr=true | Bestellliste | – |
| **R-01** | benutzer, rollenvorlage, recht, rollenvorlage_recht, benutzer_recht, v_benutzer_recht | /benutzer, /rollenvorlagen | Verwaltung | – |
| **R-02** | recht firma.lesen_alle, preise.ek_sehen, firma.betreuer_id | alle Endpunkte (Zeilen- und Feldfilter) | Verwaltung | – |
| **R-03** | feld_definition, auswahlliste, auswahlwert, *.zusatzfelder, recht felder.verwalten | /felddefinitionen, /auswahllisten | Verwaltung | – |
| **W-01** | soll_wert, rechnung, bestellung (Geschäftsjahr) | GET /auswertungen/ist-soll | Auswertungen | – |
| **W-02** | rechnung, bestellung, konzern, projekt_provision, v_nachkalkulation_verkaeufer | GET /auswertungen/umsatz-marge | Auswertungen | – |
| **W-03** | v_projekt_forecast, team, v_pipeline_ampel | GET /auswertungen/forecast | Dashboard | – |
| **W-04** | firma/projekt/lead lead_quelle, projekt.verlustgrund_id | GET /auswertungen/lead-quellen, /verlustgruende | Auswertungen | – |
| **W-05** | bericht, recht bericht.empfangen | /berichte | Berichte | Monatsbericht-Job, KI-Adapter, SMTP |
| **Z-01** | import_lauf, import_zeile, import_zuordnung, benutzer.kuerzel | POST /importe | Import & Prüfliste | Import-Befehl `python -m app.import` |
| **Z-02** | pruefliste_eintrag (keine automatische Zusammenlegung) | /pruefliste | Import & Prüfliste | – |
| **Z-03** | – | – | Hilfe-Link | `docs/handbuch.md` (Agent doku, laufend) |
| **Z-04** | veranstaltung, veranstaltung_teilnehmer, lead.veranstaltung_id, projekt.veranstaltung_id | /veranstaltungen | Veranstaltungen | – |

Kontrollsumme: K 21 + P 19 + A 8 + B 3 + R 3 + W 5 + Z 4 = 63.

### Technische Vorgaben

| Vorgabe | Umsetzung |
|---|---|
| T-01 | PWA, mobil-first, Playwright-Tests mit Handy-Viewport |
| T-02 | nur PostgreSQL + Docker Compose; zwei Volumes; Umzug = Kopie |
| T-03 | `docker compose up` startet db, api, worker, mcp, web; API spielt beim Start Migrationen und Beispieldaten ein |
| T-04 | react-i18next, `de.json`; `auswahlwert.uebersetzungen`, `benutzer.sprache` |
| T-05 | FastAPI/OpenAPI, alle Tabellen über `/api/v1` |
| T-06 | `scripts/backup.sh` + Worker, `aenderungsprotokoll` (Trigger-Abdeckung und Ausnahmen siehe 10.1), `loeschregel`, `dsgvo_vorgang`, Auskunft/Löschung je Person |
| T-07 | pytest + Playwright, Marker je Kennung, Nachweisliste für `ABNAHME.md` |
| T-08 | MCP-Container, OAuth/Token des Nutzers, Entwurf + Bestätigung (`erfassung_entwurf`) |

---

## 9. Offene Punkte / Fragen an Samuel

Bereits in `STATUS.md` offen und hier **ohne Datenmodelländerung** gelöst (siehe Abschnitt 2): Lexware-Version (A-01), Feldrechte (R-03), E-Mail-Umfang (K-14), Telefonanlage (K-17), Website-System (K-20), KI-Dienst (A-06, K-15, W-05, P-19). Ebenso die Fragen 1–8 aus `docs/datenanalyse.md`.

Neue Fragen aus der Architektur (echte Entscheidungen):

1. **K-08 Pflichtdatum für alle Firmentypen?** Das Datenmodell setzt `firma.naechster_kontakt` und `status_id` als Pflicht für **jede** Firma, wie K-08 es schreibt. Sollen Lieferanten und Partner davon ausgenommen sein? Davon hängt auch der Import ab (Datenanalyse Frage 6: welches Datum, wenn keines bekannt ist).
2. **K-02 Name + PLZ nur für Gemeinden?** Umgesetzt wie geschrieben: Die harte Sperre über Name + PLZ gilt nur für Firmen mit `ist_gemeinde`. Andere Firmen ohne UID/Firmenbuchnummer bekommen nur die Ähnlichkeitswarnung (K-03). Soll die Sperre für alle Firmen ohne Nummer gelten?
3. **P-06 „erwartete Marge“:** Budget × Marge % (ungewichtet) oder Budget × Wahrscheinlichkeit × Marge % (gewichtet)? Die Sicht liefert beide Werte. Welcher soll angezeigt werden?
4. **W-01/W-02 Grundlage für „Ist“ und „Umsatz“:** Ausgangsrechnungen (Tabelle `rechnung`) oder Auftragseingang (VK der Bestellungen)? Und wie kommen Rechnungsbeträge ins CRM: manuell, aus Lexware exportiert oder aus Liste 3? Davon hängt auch P-10 ab.
5. **Nummernformate:** Wie werden neue Projektnummern vergeben (fortlaufend dreistellig weiter wie in Liste 1 oder neues Schema)? Braucht das CRM eine eigene Angebotsnummer neben der Lexware-Nummer (`AG…`)?
6. **Werte für Einstellungen** (stehen als NULL in `einstellung`): Mindestmarge % (A-03), Ampel rot ab wie vielen überfälligen Wiedervorlagen (P-09), Warnung an die Geschäftsführung nach wie vielen Tagen (P-08), Nachfass nach wie vielen Tagen (A-08), Standard-Garantie (P-18), CO₂-Faktor (P-16), Aufbewahrung der Backups (T-06).
7. **Löschfristen (T-06):** Fristen für Personen ohne Beziehung, verworfene Leads, Transkripte von Sprachnotizen, E-Mails, Anrufdaten, Änderungsprotokoll. Bis zur Festlegung wird nichts automatisch gelöscht.
8. **Rollenvorlagen (R-01):** Bitte die vorgeschlagene Rechte-Zuordnung in Abschnitt 4.1 bestätigen oder korrigieren, insbesondere: Wer darf Firmen anlegen (nur Innendienst?), wer gibt Ansprechpartner-Vorschläge frei, wer empfängt den Monatsbericht und die Überfälligkeitswarnung (W-05 nennt auch die „Verkaufsleitung“, die es als Rollenvorlage nicht gibt)?
9. **K-19 Werbeeinwilligung:** Das Modell verlangt für Mailings `werbung_erlaubt`, Standard ist „nein“. Dürfen bestehende Geschäftskontakte ohne ausdrückliche Einwilligung angeschrieben werden? Das ist eine rechtliche Frage und sollte geprüft werden.
10. **Erreichbarkeit für Claude am Handy (K-21, T-08):** Die Claude-App erreicht den MCP-Server nur über eine öffentliche HTTPS-Adresse. Für die lokale Testversion geht nur Claude Desktop am selben Rechner. Wann und bei welchem EU-Anbieter soll die Testversion online gehen (Domain)?
11. **Transkription beim Knopf „Sprachnotiz“:** Die Spracherkennung des Browsers schickt Audio an fremde Server, daher wird sie nicht verwendet. Die Transkription läuft über den KI-Adapter (z. B. Whisper lokal). Diese Frage gehört zur offenen KI-Dienst-Frage. Bitte gemeinsam entscheiden.
12. **E-Mail-Versand:** über SMTP oder über Microsoft 365 (dann landen CRM-Mails auch in „Gesendete Elemente“)? Beides ist als Adapter vorgesehen. Die Antwort hängt mit K-14 zusammen.
13. **Pipeline und Forecast bei gewonnenen Projekten (P-09, W-03, P-06):** Die Phasen „Auftrag“ und „Lieferung“ gelten als offen. Dort bleibt die Wiedervorlage Pflicht (P-08). Sollen sie auch in Pipeline-Volumen und gewichtetem Forecast zählen? Das Modell markiert sie mit `pipeline: false` (`auswahlwert.merkmale`), und `v_pipeline_ampel` liefert beide Summen (`volumen` und `volumen_pipeline`). Welche gilt?
14. **Abhängigkeit des Imports von Liste 1 (Z-01):** Die Pflichtregeln (K-08 Status und nächster Kontakt, P-03 Phase, P-08 Wiedervorlage und Verantwortlicher) lassen sich mit den Daten von Liste 1 allein nicht erfüllen. Die Regeln bleiben bestehen. Der Import braucht deshalb die Antworten auf die Datenanalyse-Fragen 3 (Kürzel → Nutzer mit Name und Rollenvorlage) und 6 (Standarddatum), dazu eine Vorgabe für die Wiedervorlage offener Projekte. Bis dahin bleiben betroffene Zeilen in `import_zeile` bzw. `pruefliste_eintrag` (`pflichtfeld_fehlt`, `phase_unklar`, `kuerzel_unbekannt`) und werden erst nach der Entscheidung übernommen.

Neue Fragen aus Phase 4, Block K (Startwert vorgegeben, Umsetzung mit Migration 0002, gilt bis Samuel entscheidet; Details in Abschnitt 10):

15. **K-17 Telefonnotiz zu einem unbekannten Anrufer:** Startwert: Eine Notiz im Verlauf verlangt weiterhin eine Firma (oder ein Projekt). Ist der Anrufer unbekannt, bietet die Oberfläche „Firma zuordnen“ oder „Als Lead erfassen“ an (Lead mit Kanal `telefon`, Rufnummer und Notiz, Verweis auf den Anruf). Passt das, oder soll eine Notiz ohne Firma möglich sein?
16. **K-12 Lead-Quelle für telefonische Anfragen:** Startwert: neuer Auswahlwert `telefon` („Telefonische Anfrage“) in der Liste `lead_quelle`. Die Liste ist erweiterbar, der Wert lässt sich umbenennen oder durch einen vorhandenen ersetzen.

Startwerte aus Phase 4, Block P für **bestehende** Fragen (gelten, bis Samuel entscheidet; Details in Abschnitt 11):
- **Frage 3 (P-06):** Beide Margen werden angezeigt und klar beschriftet: „Erwartete Marge (ungewichtet)“ und „Erwartete Marge gewichtet (× Wahrscheinlichkeit)“ (11.4).
- **Frage 5 (Projektnummern):** Neue Projekte bekommen `P-JJJJ-NNN` je Geschäftsjahr, z. B. `P-2627-001`. Importierte Nummern bleiben unverändert (11.1). Der Teil der Frage zur Angebotsnummer bleibt offen.
- **Frage 6 (Einstellungen):** Ampel rot ab 3 überfälligen Wiedervorlagen, Warnung an die Geschäftsführung ab mehr als 3 Tagen Überfälligkeit, Standard-Garantie 24 Monate. Der CO₂-Faktor bleibt leer (11.2).
- **Frage 13 (Pipeline):** Pipeline-Volumen und Anzahl zählen standardmäßig **ohne** Auftrag/Lieferung. Die API liefert beide Summen (11.4).

Neue Fragen aus Phase 4, Block P (Startwert vorgegeben, Umsetzung mit Migration 0003):

17. **Neuer Mitbewerber beim Verlust (P-07 gegen R-03):** R-03 erlaubt neue Auswahlwerte nur mit einer eigenen Berechtigung (`felder.verwalten`). Startwert: Ein Verkäufer speichert den Verlust mit Grund und reicht den neuen Mitbewerber als **Vorschlag** ein (`freigabe` Typ `auswahlwert_anlage`). Wer `felder.verwalten` hat, legt den Wert an oder ordnet einen vorhandenen zu, dann wird er im Projekt eingetragen. `felder.verwalten` steckt in keiner Rollenvorlage. Bis jemand das Recht bekommt, geht der Hinweis an alle mit `benutzer.verwalten`. Frage: Wer bekommt `felder.verwalten`? Oder sollen Mitbewerber von R-03 ausgenommen sein, mit einem eigenen Recht für Verkäufer?
18. **Rechte für Rechnungen und Provisionen (P-10, P-11):** Startwert: `rechnung.bearbeiten` haben Geschäftsführung und Innendienst, `provision.bearbeiten` hat nur die Geschäftsführung. Verkäufer sollen die Zahlen, aus denen ihre eigene Marge und Provision entstehen, nicht selbst ändern. Lesen dürfen alle, die das Projekt sehen; Lieferantenrechnungen nur mit `preise.ek_sehen`. Bekannte Lücke: Hat ein Projekt keine Provisionszeilen, geht die Marge zu 100 % an den Verantwortlichen (11.6). Den Verantwortlichen kann der Verkauf über `projekt.bearbeiten` ändern. Soll der Wechsel des Verantwortlichen auch `provision.bearbeiten` verlangen? Passt das?
19. **CO₂-Faktor (P-16):** Welcher Standardfaktor in g CO₂/kWh soll gelten, und aus welcher Quelle (z. B. Strommix Österreich, Jahr)? Startwert: kein Standard. Die CO₂-Einsparung erscheint nur bei Projekten, für die ein Faktor eingetragen ist; die kWh-Einsparung erscheint immer.
20. **Outlook-Kalenderabgleich (P-15):** Startwert: Nur Aufgaben und Termine aus dem CRM werden in beide Richtungen abgeglichen. Termine, die nur in Outlook entstehen, kommen nicht ins CRM. Wurde ein Termin in beiden Systemen geändert, gewinnt die jüngere Änderung, und der Verantwortliche bekommt einen Hinweis. Gewinnt Outlook, bleibt der überschriebene CRM-Stand im Änderungsprotokoll. Gewinnt das CRM, steht der überschriebene Outlook-Stand nur im Text des Hinweises (11.11). Ein in Outlook gelöschter Termin bleibt im CRM und kommt erst nach einer Änderung im CRM wieder in den Kalender. Passt das?
21. **Verlustgründe (P-07, W-04):** Startliste: Preis, Technik/Produkt, Termin, Projekt gestoppt/kein Bedarf, Beziehung zum Mitbewerber, Sonstiges. Für Förderprogramme gibt es nur den Wert „Sonstiges Förderprogramm“ (Name in der Notiz), bis echte Programme eingetragen sind. Bitte Liste bestätigen oder ergänzen.
22. **Nächtliche KI-Bewertung (P-19):** Startwert: auf Knopfdruck und jede Nacht für offene Pipeline-Projekte, die sich seit der letzten Bewertung geändert haben (abschaltbar über `einstellung.ki_bewertung_nachts`). Bei einem externen KI-Dienst gehen dabei jede Nacht Projektdaten hinaus. Diese Frage gehört zur offenen KI-Dienst-Frage (STATUS Nr. 8). Bis dahin läuft nur der Testadapter.

Technischer Prüfpunkt für Phase 3 (keine Frage an Samuel): Die Anmeldung der Claude-Apps an entfernten MCP-Servern per OAuth wird vor dem Bau gegen die aktuelle Dokumentation geprüft.

---

## 10. Nachträge Phase 4 (Block K)

Agent: architekt · Stand 22.12.2026 · Anlass: Meldungen des backend-Agenten aus Block K (Prio 2).
`backend/schema.sql` und Alembic-Revision 0001 bleiben unverändert. Alle Änderungen kommen als **Revision 0002** (`backend/alembic/versions/0002_block_k_nachtraege.py`), geschrieben vom backend-Agenten nach der Vorgabe in 10.8.

### 10.1 Änderungsprotokoll: fehlende Tabellen [T-06]

**Entscheidung:** Jede Tabelle, die Nutzer, Integrationen oder der Worker fachlich beschreiben, bekommt den Protokoll-Trigger. Geheimnisse und laute technische Felder werden **je Tabelle** ausgeblendet. Dafür nimmt `protokoll_schreiben()` ab 0002 Spaltennamen als Trigger-Argumente (`TG_ARGV`) an. Die Prüfung „UPDATE mit alt = neu → kein Eintrag“ läuft nach dem Ausblenden. Ein Update, das nur ausgeblendete Spalten ändert, erzeugt also keinen Eintrag. Bestehende Trigger ohne Argumente verhalten sich genau wie bisher.

| Tabelle | Protokoll | Ausgeblendete Spalten | Begründung |
|---|---|---|---|
| `email_nachricht` | ja | `inhalt_text`, `oeffnungen`, `erste_oeffnung_am` | Wer welche Mail abgelegt/gesendet hat, wird protokolliert. Der Mailtext steht schon einmal in der Tabelle. Eine Kopie im Protokoll würde eine DSGVO-Löschung überdauern. Öffnungszähler ändern sich bei jedem Abruf des Tracking-Pixels (A-08) und sind keine Änderung durch eine Person |
| `anruf` | ja | – | Anrufereignisse und manuelle Zuordnungen (K-17) |
| `mailing_empfaenger` | ja | – | Nachweis, wer warum angeschrieben oder ausgeschlossen wurde (K-19, Einwilligung) |
| `uid_pruefung` | ja | `antwort` | Die Tabelle ist schon selbst Nachweis (K-16). Protokolliert wird, wer geprüft hat und ob Einträge gelöscht werden (Löschfristen). Die Rohantwort von VIES steht nicht doppelt im Protokoll |
| `tour` | ja | `route` | Anlage und Löschung von Touren (K-18). `route` ist das Ergebnis des Routing-Adapters, groß und jederzeit neu berechenbar |
| `tour_stopp` | ja | – | Reihenfolge der besuchten Firmen (K-18) |
| `benutzer_verbindung` | ja | `token_verschluesselt`, `delta_mail`, `delta_kalender` | **Keine Geheimnisse ins Protokoll.** Protokolliert werden Verbinden (INSERT), Trennen (DELETE) und ein Kontowechsel (`konto`). Der Delta-Stand ändert sich bei jedem Abgleich alle 10 Minuten und erzeugt dank Ausblenden keinen Eintrag |
| `aufgabe` (ab 0003) | ja | `outlook_sync_am`, `outlook_aenderung`, `geaendert_am`, `geaendert_von` | Ein reiner Kalenderabgleich erzeugt keinen Eintrag (P-15, siehe 11.7) |
| `benachrichtigung` | **nein** | – | Wird vom System aus Änderungen erzeugt, die schon protokolliert sind (Freigabe, Lead, Fristen). `gelesen_am` wechselt ständig. Keine fachlichen Daten |

**Tabellen ohne Protokoll-Trigger (vollständige Liste, Stand 0002):**

| Tabelle | Begründung |
|---|---|
| `aenderungsprotokoll` | Das Protokoll selbst |
| `benachrichtigung` | siehe oben |
| `zugangstoken` | Sitzungen und Token; jede Anmeldung wäre ein Eintrag, der Inhalt ist geheim. Anmeldungen sind keine Datenänderung |
| `nummernkreis` | Technischer Zähler; die vergebene Nummer steht im protokollierten Datensatz (z. B. `bestellung.nummer`) |
| `lexware_export` | Ist selbst ein Protokoll der Exporte (A-01) |
| `import_lauf`, `import_zeile`, `import_zuordnung` | Sind selbst der Herkunftsnachweis des Imports (Z-01). Die daraus entstandenen Fachdaten werden mit `kanal = import` protokolliert |
| `erfassung_entwurf` | Unbestätigte Entwürfe (T-08) mit Transkript; erst die Ausführung schreibt Fachdaten, und die sind protokolliert. Das Transkript soll nicht ins Protokoll kopiert werden (Löschfrist) |
| `bericht` | Vom Worker erzeugte Auswertung (W-05), keine Eingabe |
| `alembic_version` | Technische Tabelle der Migrationen |

Hinweise:
- `tour_stopp` und `benutzer_verbindung` haben keine Spalte `id`. `datensatz_id` bleibt dort leer, wie schon bei `firma_typ`, `benutzer_recht`, `rollenvorlage_recht`, `aufschlagsfaktor` und `projekt_faktor`. Das ist so gewollt: Den Bezug zeigen `alt`/`neu` (`tour_id`, `benutzer_id`).
- **Pflicht-Test [T-06]:** Ein Test vergleicht die Trigger in `pg_trigger` (Name `*_protokoll_trg`) mit allen Tabellen in `information_schema.tables` (Schema `public`, Typ `BASE TABLE`). Jede Tabelle hat entweder den Trigger oder steht in der Ausnahmeliste oben. Eine neue Tabelle ohne Entscheidung lässt den Test scheitern.
- Weitere Tests: Ein Update nur von `delta_mail` erzeugt keinen Eintrag; `token_verschluesselt` erscheint nie in `alt`/`neu`; ein Öffnungs-Pixel erzeugt keinen Eintrag; Anlage einer Mail protokolliert ohne `inhalt_text`.
- **DSGVO-Löschung je Person [T-06]** (Stand 22.12.2026 noch nicht gebaut; `routers/personen.py` zeigt nur `anonymisiert_am` an): Sie muss die personenbezogenen Werte im Protokoll auch für die neuen Tabellen schwärzen: `anruf.rufnummer` (wenn der Anruf der Person zugeordnet ist), `email_nachricht.absender`/`empfaenger`/`betreff` der Mails der Person, `mailing_empfaenger` der Person. Die Löschung schwärzt also nicht nur Einträge mit `tabelle IN ('person', 'beschaeftigung')`.

### 10.2 `aenderungsprotokoll.kanal` [T-06]

**Entscheidung:** Erlaubte Werte sind genau die aus `app/protokoll.py` `KANAELE`:

| Wert | Bedeutung |
|---|---|
| `web` | Oberfläche (Sitzungs-Cookie) |
| `api` | REST mit persönlichem Token |
| `mcp` | MCP-Server (Token der Art `mcp`) |
| `job` | Worker, Migrationen, Startskripte |
| `import` | Import der Excel-Listen (Z-01) |
| `integration` | Eingehende Fremdsysteme ohne Login: Telefonanlage (K-17), Website (K-20) |
| `abmeldung` | Die Person selbst über den Abmelde-Link (K-19) |
| leer (NULL) | Zugriff ohne Kontext (z. B. `psql` bei der Wartung) |

0002 setzt `CHECK (kanal IS NULL OR kanal IN (…))` und einen Spaltenkommentar. **Folge mit Absicht:** Ein unbekannter Kanal lässt den Protokoll-Eintrag und damit die ganze fachliche Änderung scheitern. Ein Tippfehler fällt also im Test auf und landet nicht still im Protokoll. Ein neuer Kanal braucht eine Migration und einen Eintrag in `KANAELE`.

### 10.3 Telefonnotiz zu einem unbekannten Anrufer [K-17] – Frage an Samuel (Nr. 15), Startwert vorgegeben (Umsetzung mit 0002)

**Entscheidung:** Der CHECK an `verlaufseintrag` (Firma oder Projekt ist Pflicht) bleibt. Gründe:
- Der Verlauf ist der Kontaktverlauf **einer Firma** (K-07, K-10). Ein Eintrag ohne Firma erscheint in keinem Verlauf.
- Die Sichtbarkeit nach R-02 hängt an der Firma. Ein Eintrag ohne Firma hätte keine Sichtbarkeitsregel.
- Eine Spalte `anruf.notiz` wäre ein zweiter Ort für Notizen, die später in den Verlauf umziehen müssten (Grundsatz „nur einmal“).

**Startwert:** `POST /anrufe/{id}/notiz` ohne Firma antwortet weiterhin mit 422 `firma_fehlt`. Die Oberfläche bietet in diesem Fall zwei Wege an:
1. **Firma zuordnen:** wie bisher mit `firma_id` (und ggf. `person_id`).
2. **Als Lead erfassen:** Es entsteht ein `lead` mit `kanal = 'telefon'`, `telefon` = Rufnummer des Anrufs, `nachricht` = Notiz, `anruf_id` = der Anruf, `quelle_id` = Auswahlwert `lead_quelle.telefon` (Startwert, Frage 16), `erstellt_von` = angemeldete Person. Je Anruf höchstens ein Lead (`lead.anruf_id` UK); ein zweiter Aufruf liefert den vorhandenen Lead.
   Bei der Umwandlung (`POST /leads/{id}/umwandeln`, `notiz_uebernehmen`) bekommt der Verlaufseintrag `art = telefon`, `quelle = telefonanlage` und `anruf_id` = `lead.anruf_id`. So hängt der Anruf danach am Verlauf der Firma wie bei einem erkannten Anrufer.

Für den API-Vertrag (backend): neuer Endpunkt oder Option, z. B. `POST /anrufe/{id}/lead` `{"text", "kontaktname"?, "firmenname"?}` → 201 `LeadAusgabe`, 200 wenn schon vorhanden. Recht wie beim Lead-Anlegen. Die Form legt der backend-Agent im API-Vertrag fest.

### 10.4 Idempotenz der Website-Anfragen [K-20]

**Entscheidung:** Neue Spalte `lead.extern_ref text` mit **UNIQUE (`kanal`, `extern_ref`)**. NULL-Werte gelten als verschieden, also bleiben Leads ohne Referenz (manuell, mcp, …) unberührt.

Belegung bei `kanal = 'website'`:
- Hat die Anfrage eine ID (erster nicht leerer Wert aus `anfrage_id`, `id`, `submission_id`, Groß/Klein egal, wie `_wert()` in `website.py`): `extern_ref = 'id:' || <ID>`. Verwendet wird die **ungekürzte** ID (ohne die Kürzung auf `MAX_FELD`, die `_wert()` für Anzeigefelder macht), wie im Backfill. Damit zählt jetzt auch `submission_id`; bisher wurde nur nach `anfrage_id` und `id` gesucht.
- Ohne ID: `extern_ref = 'sha256:' || encode(sha256(convert_to(CAST(:daten AS jsonb)::text, 'UTF8')), 'hex')`. **Der Hash wird in PostgreSQL berechnet**, nicht in Python. So ist er unabhängig von der Reihenfolge der Schlüssel und gleich wie im Backfill der Migration.

Ablauf im Code: `INSERT … ON CONFLICT ON CONSTRAINT lead_extern_ref_uk DO NOTHING RETURNING id`. Kommt keine Zeile zurück, wird der vorhandene Lead gelesen und mit 200 `neu: false` beantwortet. Nur die Anfrage, die den Lead wirklich anlegt, erzeugt die Benachrichtigungen. Damit sind auch gleichzeitige identische Anfragen sicher; die heutige Suche vor dem Einfügen hat eine Lücke zwischen Lesen und Schreiben.

Bekannte Folge (wie bisher im API-Vertrag): Dieselben Formulardaten ohne ID ergeben immer denselben Lead, auch Wochen später. Das ist gewollt (keine Doppeleinträge). Eine echte neue Anfrage unterscheidet sich fast immer im Text oder hat eine ID.

### 10.5 Kleinere Punkte [K-17] [K-20]

- **`anruf.herkunft` (neu):** Die Herkunft lässt sich nicht sicher aus `anlage_ref` ableiten. Auch `POST /telefon/waehlen` (Adapter `test`) und `POST /telefon/testanruf` setzen eine `anlage_ref` (`test-…`), und ein Ereignis der Anlage kann ohne `anlage_ref` kommen. Daher eine eigene Spalte, wie `email_nachricht.herkunft`: `herkunft text NOT NULL CHECK (herkunft IN ('ereignis', 'waehlen', 'testanruf'))`, ohne Standardwert (der Code setzt sie immer). Sie beschreibt die **Entstehung**: Meldet die Anlage später einen per Klick gewählten Anruf mit derselben `anlage_ref`, bleibt `herkunft = 'waehlen'`. `AnrufAusgabe` bekommt das Feld `herkunft`. Die Ableitung in `telefon.py` (`von_anlage = a.anlage_ref is not None`) nutzt danach die Spalte.
- **`dubletten_hinweis` am Lead:** bleibt **berechnet** beim Lesen, ohne Spalte. Das ist ein abgeleiteter Wert (3.1) und muss jede neue Firma sofort berücksichtigen. Eine gespeicherte Kopie würde veralten.

### 10.6 Schalter für den E-Mail-Umfang [K-14]

Maßgeblich ist **`EMAIL_ABLAGE=nur_crm|alle`** (Standard `nur_crm`), wie im Code und in `backend/API-VERTRAG.md`. Abschnitt 2 ist angeglichen; `M365_MAIL_UMFANG` entfällt. Die offene Frage K-14 bleibt offen, der Schalter deckt beide Antworten ab. Den Klammerhinweis im API-Vertrag („In docs/architektur.md heißt der Schalter …“) kann der backend-Agent jetzt streichen.

### 10.7 Ansicht Konzerne [K-06]

Abschnitt 6 ist ergänzt: Liste `/konzerne` (Suche, Anlegen, Menü „Mehr“) und Detail `/konzerne/:id` (Gesellschaften; Konzernumsatz folgt mit W-02). Die Abdeckungsmatrix (K-06) ist angepasst.

### 10.8 Vorgabe für Migration 0002 (SQL-Skizze)

Reihenfolge wie unten. Alles in einer Transaktion (Alembic-Standard), Kontext `app.kanal = 'job'` (setzt `alembic/env.py`). Der Backfill in Schritt 4 und 5 erzeugt dadurch Protokolleinträge und ändert `lead.geaendert_am`. Das ist in Ordnung.

```sql
-- 0002_block_k_nachtraege  [T-06] [K-17] [K-20] [K-12]

-- 1. Protokollfunktion: zusätzliche auszublendende Spalten je Trigger (TG_ARGV) [T-06]
CREATE OR REPLACE FUNCTION protokoll_schreiben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_alt  jsonb;
  v_neu  jsonb;
  v_ohne text[] := ARRAY['passwort_hash', 'token_hash'];   -- Geheimnisse nie ins Protokoll
BEGIN
  IF TG_NARGS > 0 THEN
    v_ohne := v_ohne || TG_ARGV;                            -- nur mit Argumenten, sonst wie 0001
  END IF;
  IF TG_OP IN ('UPDATE', 'DELETE') THEN v_alt := to_jsonb(OLD) - v_ohne; END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN v_neu := to_jsonb(NEW) - v_ohne; END IF;
  IF TG_OP = 'UPDATE' AND v_alt = v_neu THEN
    RETURN NULL;                                            -- auch: nur ausgeblendete Spalten geändert
  END IF;
  INSERT INTO aenderungsprotokoll (benutzer_id, kanal, tabelle, datensatz_id, aktion, alt, neu)
  VALUES (nullif(current_setting('app.benutzer_id', true), '')::bigint,
          nullif(current_setting('app.kanal', true), ''),
          TG_TABLE_NAME,
          coalesce(v_neu ->> 'id', v_alt ->> 'id'),
          TG_OP, v_alt, v_neu);
  RETURN NULL;
END $$;

-- 2. Trigger an die bisher fehlenden Tabellen [T-06]
CREATE TRIGGER anruf_protokoll_trg              AFTER INSERT OR UPDATE OR DELETE ON anruf
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben();
CREATE TRIGGER mailing_empfaenger_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON mailing_empfaenger
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben();
CREATE TRIGGER tour_stopp_protokoll_trg         AFTER INSERT OR UPDATE OR DELETE ON tour_stopp
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben();
CREATE TRIGGER email_nachricht_protokoll_trg    AFTER INSERT OR UPDATE OR DELETE ON email_nachricht
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('inhalt_text', 'oeffnungen', 'erste_oeffnung_am');
CREATE TRIGGER uid_pruefung_protokoll_trg       AFTER INSERT OR UPDATE OR DELETE ON uid_pruefung
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('antwort');
CREATE TRIGGER tour_protokoll_trg               AFTER INSERT OR UPDATE OR DELETE ON tour
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('route');
CREATE TRIGGER benutzer_verbindung_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_verbindung
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('token_verschluesselt', 'delta_mail', 'delta_kalender');
-- benachrichtigung bewusst ohne Trigger (10.1)

-- 3. Kanal des Protokolls [T-06]
DO $$
DECLARE v_falsch text;
BEGIN
  SELECT string_agg(DISTINCT kanal, ', ') INTO v_falsch FROM aenderungsprotokoll
   WHERE kanal IS NOT NULL
     AND kanal NOT IN ('web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung');
  IF v_falsch IS NOT NULL THEN
    RAISE EXCEPTION 'Migration 0002: unbekannte Werte in aenderungsprotokoll.kanal: %', v_falsch;
  END IF;
END $$;
ALTER TABLE aenderungsprotokoll ADD CONSTRAINT aenderungsprotokoll_kanal_ck
  CHECK (kanal IS NULL OR kanal IN ('web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung'));
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link; NULL = ohne Kontext. [T-06]';

-- 4. Website-Anfragen idempotent [K-20]
ALTER TABLE lead ADD COLUMN extern_ref text;
UPDATE lead l
   SET extern_ref = coalesce(
         (SELECT 'id:' || btrim(e.value #>> '{}')
            FROM jsonb_each(l.rohdaten) e
           WHERE lower(e.key) IN ('anfrage_id', 'id', 'submission_id')
             AND jsonb_typeof(e.value) IN ('string', 'number')
             AND btrim(e.value #>> '{}') <> ''
           ORDER BY array_position(ARRAY['anfrage_id', 'id', 'submission_id'], lower(e.key))
           LIMIT 1),
         'sha256:' || encode(sha256(convert_to(l.rohdaten::text, 'UTF8')), 'hex'))
 WHERE l.kanal = 'website' AND l.rohdaten IS NOT NULL AND jsonb_typeof(l.rohdaten) = 'object';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM lead WHERE extern_ref IS NOT NULL
             GROUP BY kanal, extern_ref HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0002: doppelte Website-Leads mit gleicher Anfrage gefunden. '
                    'Bitte die jüngeren Leads verwerfen oder extern_ref von Hand klären; es wird nichts automatisch zusammengelegt (Z-02).';
  END IF;
END $$;
ALTER TABLE lead ADD CONSTRAINT lead_extern_ref_uk UNIQUE (kanal, extern_ref);
COMMENT ON COLUMN lead.extern_ref IS
  'Eindeutige Referenz der Quelle je Kanal: id:<Anfrage-ID> oder sha256:<Hash von rohdaten::jsonb::text, in PostgreSQL berechnet>. [K-20]';

-- 5. Anruf: Herkunft und Lead aus unbekanntem Anrufer [K-17] [K-12]
ALTER TABLE anruf ADD COLUMN herkunft text;
UPDATE anruf SET herkunft = CASE
    WHEN richtung = 'eingehend' AND anlage_ref LIKE 'test-%'                       THEN 'testanruf'
    WHEN richtung = 'ausgehend' AND (anlage_ref IS NULL OR anlage_ref LIKE 'test-%') THEN 'waehlen'
    ELSE 'ereignis' END;                       -- Backfill betrifft nur Test- und Beispieldaten
ALTER TABLE anruf ALTER COLUMN herkunft SET NOT NULL;
ALTER TABLE anruf ADD CONSTRAINT anruf_herkunft_ck CHECK (herkunft IN ('ereignis', 'waehlen', 'testanruf'));
COMMENT ON COLUMN anruf.herkunft IS
  'Entstehung: ereignis = Meldung der Telefonanlage, waehlen = Klick zum Wählen im CRM, testanruf = simuliert im Testmodus. [K-17]';

ALTER TABLE lead DROP CONSTRAINT lead_kanal_check;   -- in 0001 unbenannter Spalten-CHECK, PostgreSQL-Standardname; vorher in pg_constraint prüfen
ALTER TABLE lead ADD CONSTRAINT lead_kanal_check
  CHECK (kanal IN ('website', 'mcp', 'sprachnotiz', 'manuell', 'veranstaltung', 'telefon'));
ALTER TABLE lead ADD COLUMN anruf_id bigint REFERENCES anruf(id);
ALTER TABLE lead ADD CONSTRAINT lead_anruf_uk UNIQUE (anruf_id);
COMMENT ON COLUMN lead.anruf_id IS 'Lead aus einem Anruf eines unbekannten Anrufers; bei der Umwandlung bekommt der Verlaufseintrag diese anruf_id. [K-17] [K-12]';

-- Startwert Frage 16: Lead-Quelle für telefonische Anfragen (Daten, keine Schemaänderung)
-- system = true wie die übrigen Startwerte, weil die API den Code 'telefon' verwendet (nicht löschbar, umbenennbar)
INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung, system, merkmale)
VALUES ('lead_quelle', 'telefon', 'Telefonische Anfrage', 70, true, '{}')
ON CONFLICT (liste, code) DO NOTHING;
```

**Downgrade** (vollständig umkehrbar): Auswahlwert `lead_quelle.telefon` löschen, sofern unbenutzt (sonst Abbruch mit Meldung; vorher `system = false` setzen, falls ein Trigger Systemwerte schützt); `lead.anruf_id`, `lead_anruf_uk` entfernen; `lead_kanal_check` auf die Werte aus 0001 zurücksetzen (Abbruch, wenn Leads mit `kanal = 'telefon'` existieren); `anruf.herkunft` samt CHECK entfernen; `lead_extern_ref_uk` und `lead.extern_ref` entfernen; `aenderungsprotokoll_kanal_ck` entfernen und `COMMENT ON COLUMN aenderungsprotokoll.kanal IS NULL` (0001 hat keinen Spaltenkommentar); die sieben neuen Trigger entfernen; `protokoll_schreiben()` mit dem **Funktionsrumpf aus 0001** neu anlegen.

**Code-Anpassungen, die zur Migration gehören (backend):**
- `modelle.py`: `Lead.extern_ref`, `Lead.anruf_id`, `Anruf.herkunft`; `lead.kanal` um `telefon` erweitert (auch in API-Vertrag und `LeadAusgabe`).
- `routers/website.py`: Dublettensuche über `extern_ref` mit `ON CONFLICT` statt Lesen vor dem Schreiben (10.4).
- `routers/telefon.py`: `herkunft` bei Ereignis, Wählen und Testanruf setzen; `von_anlage` aus `herkunft` ableiten; Lead aus unbekanntem Anrufer (10.3).
- Tests mit Kennung: `[T-06]` Trigger-Abdeckung gegen die Ausnahmeliste, ausgeblendete Spalten, unbekannter Kanal scheitert; `[K-20]` zwei gleichzeitige identische Anfragen ergeben einen Lead und eine Benachrichtigung je Empfänger, `submission_id` wird erkannt; `[K-17]` Herkunft je Weg, Lead aus unbekanntem Anrufer, Umwandlung übernimmt `anruf_id`.

---

## 11. Nachträge Phase 4 (Block P)

Agent: architekt · Stand 22.12.2026 · Anlass: Start von Block P (P-01 bis P-19).
Grundsatz: Die Projekttabellen und Sichten aus 0001 bleiben. Es gibt **keine neue Tabelle**. Der Pflicht-Test zur Trigger-Abdeckung (10.1) ist daher nicht betroffen. Alle Änderungen kommen als **Revision 0003** (`backend/alembic/versions/0003_block_p_nachtraege.py`), geschrieben vom backend-Agenten nach der Vorgabe in 11.10. Jeder Startwert gilt, bis Samuel entscheidet (Fragen in Abschnitt 9).

### 11.1 Projektnummer bei Neuanlage [Z-01] [P-03] – Frage 5, Startwert

**Entscheidung:** Neue Projekte bekommen eine Nummer mit eigenem Präfix: **`P-JJJJ-NNN`** je Geschäftsjahr, z. B. `P-2627-001`. Das ist dasselbe Verfahren wie bei der Bestellnummer (B-01): Ein BEFORE-INSERT-Trigger `projektnummer_vergeben()` setzt die Nummer, wenn `nummer` leer ist. Dabei zieht er `naechste_nummer('projekt', geschaeftsjahr(current_date))`. `nummernkreis.kreis` erlaubt `projekt` schon seit 0001. Es gibt keine neue Sequenz und keine neue Tabelle.

**Warum ein Präfix und keine Sequenz über der höchsten importierten Nummer:** Eine Sequenz ab z. B. 505 kollidiert, sobald ein späterer Import (Liste 2, Liste 3 oder eine überarbeitete Liste 1, Z-01) eine Nummer bringt, die das CRM schon vergeben hat. Da beim Import „gleiche Nummer = gleiches Projekt“ gilt (3.3), würden dann zwei verschiedene Projekte stillschweigend zusammengeführt. Das widerspricht Z-02. Importierte Nummern sind Ziffern oder `PN…`. Sie können das Format `P-JJJJ-NNN` nie haben, also gibt es **keine Kollision**.

**Regeln:**
- `POST /projekte` nimmt **keine** Nummer an. Die Nummer ist in der API nur lesbar und wird nie geändert.
- Eine mitgegebene Nummer kommt nur vom Import (Kanal `import`). Sie wird unverändert übernommen. Ob „PN380“ und „380“ dieselbe Nummer sind, entscheidet die Datenanalyse-Frage 2. Das wird hier nicht festgelegt.
- **Das Format `P-JJJJ-NNN` ist dem System vorbehalten.** Der Trigger lehnt eine mitgegebene Nummer in diesem Format ab, ebenso eine Änderung von `nummer` auf dieses Format. Der Import legt eine solche Zeile nicht an. Sie kommt in `pruefliste_eintrag` (`wert_unklar`).
- Ein späterer Import (Z-01) ändert den Zähler nicht, weil Import- und CRM-Nummern getrennte Bereiche sind.
- Trigger-Reihenfolge: `projekt_nummer_trg` läuft alphabetisch vor `projekt_pflicht_trg`. Die Fehlermeldungen von P-07/P-08 enthalten damit schon die Nummer.
- ORM (backend): `Projekt.nummer` mit `server_default=FetchedValue()` bzw. ohne Wert einfügen und nach dem Insert lesen (`RETURNING`).
- Entscheidet Samuel bei Frage 5 für „dreistellig weiter“, ändert sich nur der Rumpf von `projektnummer_vergeben()`. Vergebene `P-…`-Nummern bleiben gültig. Das Kollisionsrisiko mit späteren Importen müsste dann über die Prüfliste abgefangen werden.

### 11.2 Startwerte der Einstellungen [P-08] [P-09] [P-16] [P-18] [P-19] – Frage 6, Startwert

| Schlüssel | Startwert | Bedeutung | Status |
|---|---|---|---|
| `ampel_rot_ab_ueberfaellig` | `3` | Ampel eines Verkäufers ist rot, wenn er **3 oder mehr** überfällige Wiedervorlagen hat (`>=` wie in `v_pipeline_ampel`) | bitte bestätigen |
| `wiedervorlage_warnung_tage` | `0` (ab 0004; 0003 setzte `3`, Befund B-1 Abnahme Block P) | Warnung an alle mit `bericht.empfangen`, wenn `current_date - wiedervorlage_am > 0` ist, also ab dem ersten Tag der Überfälligkeit. Ein höherer Wert verschiebt die Warnung (z. B. `3` = mehr als 3 Tage überfällig) | bitte bestätigen |
| `garantie_monate_standard` | `24` | Vorschlag für `lieferung.garantie_monate` bei neuen Lieferungen (wirksam ab Block B, 11.5) | bitte bestätigen |
| `co2_faktor_g_kwh_standard` | **bleibt NULL** | kein erfundener Wert, Frage 19 | offen |
| `ki_bewertung_nachts` (neu) | `true` | nächtliche KI-Bewertung an/aus (11.8) | bitte bestätigen |

- Die Migration setzt Werte **nur, wo `wert IS NULL` ist**. Werte, die schon von Hand eingetragen wurden, bleiben.
- **Markierung „Startwert, bitte bestätigen“ ohne neue Spalte:** Die Migration läuft ohne `app.benutzer_id`. Deshalb bleibt `einstellung.geaendert_von` leer. Die Verwaltung zeigt bei `wert IS NOT NULL AND geaendert_von IS NULL` den Hinweis „Startwert – noch nicht bestätigt“. Speichert jemand mit `einstellungen.verwalten` den Wert (auch unverändert), setzt der Zeitstempel-Trigger `geaendert_von`, und das Protokoll hält die Bestätigung fest (T-06). Ein Hinweis in `beschreibung` würde nach der Bestätigung stehen bleiben und ist daher nicht vorgesehen.
- **Warnung P-08 ohne Wiederholung:** Schlüssel der Benachrichtigung `wv_warnung:{projekt_id}:{wiedervorlage_am}:{empfaenger_id}`. Je Wiedervorlage-Datum und Empfänger gibt es also genau eine Warnung. Wird die Wiedervorlage verschoben und ist sie wieder überfällig, kommt eine neue Warnung. Die tägliche Liste je Verkäufer (`v_wiedervorlage`) bleibt davon unberührt.
- **CO₂ ohne Standardfaktor (P-16):**
  - `projekt.einsparung_co2_kg_jahr` ist schon heute NULL, wenn `projekt.co2_faktor_g_kwh` fehlt (generierte Spalte). Es braucht keine Änderung.
  - Bei `POST /projekte` übernimmt die API den Standardfaktor in `projekt.co2_faktor_g_kwh` **nur, wenn einer festgelegt ist**. Das ist gewollt eine Momentaufnahme je Projekt: Der Wert, mit dem das Projekt gerechnet wurde, bleibt gleich, auch wenn sich der Standard später ändert. Er ist also keine Kopie derselben Information.
  - Der Faktor ist je Projekt eintragbar. Die Referenzliste zeigt immer die kWh-Einsparung. Die CO₂-Spalte erscheint nur bei Projekten mit Faktor, sonst steht dort „Faktor fehlt“. Summen über CO₂ zeigen „n von m Projekten“.

### 11.3 Auswahllisten Verlustgrund, Mitbewerber, Förderprogramm [P-07] [P-17] [W-04] [R-03]

**Verlustgrund (Startwerte, Frage 21):** `preis` „Preis zu hoch“, `technik` „Technik/Produkt passt nicht“, `termin` „Liefer- oder Umsetzungstermin“, `kein_bedarf` „Projekt gestoppt / kein Bedarf“, `beziehung_mitbewerber` „Beziehung zum Mitbewerber“, `sonstiges` „Sonstiges“. Alle mit `system = false`, weil kein Code im Programm darauf verweist. Damit ist der Verlust nach P-07 sofort speicherbar.
- Eine Erläuterung zum Verlust bekommt **keine neue Spalte**. Die Oberfläche bietet beim Wechsel auf „Verloren“ ein Feld „Bemerkung“ an. Daraus wird ein `verlaufseintrag` am Projekt (Art `notiz`). Der Verlauf ist der Ort für Freitext (3.1).

**Mitbewerber:** Die Liste startet leer. `projekt.mitbewerber_id` bleibt optional, leer heißt „unbekannt“.

**Förderprogramm:** `foerderung.programm_id` ist **NOT NULL**. Mit einer leeren Liste wäre P-17 gar nicht erfassbar. Deshalb gibt es genau einen neutralen Startwert, `sonstiges` „Sonstiges Förderprogramm (Name in der Notiz)“, mit `system = false`. Echte Programme werden nicht erfunden, sie kommen über die Verwaltung dazu.

**Wer neue Werte anlegt (R-03 hat Vorrang):** R-03 erlaubt neue Auswahlwerte nur mit der eigenen Berechtigung `felder.verwalten`. Ein Verkäufer legt deshalb **keinen** Auswahlwert direkt an. Stattdessen:
1. Er speichert den Verlust mit Grund. Das reicht für P-07, denn der Trigger verlangt nur `verlustgrund_id`.
2. Im Feld „Mitbewerber“ kann er einen Namen eintippen, den es noch nicht gibt. Die Oberfläche zeigt vorher ähnliche vorhandene Werte (Trigramm auf `lower(bezeichnung)`), damit keine Doppeleinträge entstehen.
3. Aus dem neuen Namen wird eine `freigabe` mit **Typ `auswahlwert_anlage`** (neu in 0003), `erforderliches_recht = 'felder.verwalten'`, `bezug_tabelle = 'projekt'`, `bezug_id` = Projekt und `daten = {"liste": "mitbewerber", "bezeichnung": "…", "ziel_spalte": "mitbewerber_id"}`. Gibt es schon eine offene Freigabe mit gleicher Liste und gleichem normalisierten Namen, wird keine zweite angelegt. Stattdessen kommt das Projekt in `daten.weitere_bezuege` hinzu.
4. Bei der Freigabe legt die berechtigte Person den Wert an **oder ordnet einen vorhandenen zu** (`ergebnis_tabelle = 'auswahlwert'`, `ergebnis_id`). Danach setzt die API `projekt.mitbewerber_id` bei allen bezogenen Projekten, deren Feld noch leer ist. Bis dahin zeigt das Projekt „Mitbewerber vorgeschlagen: … (Freigabe offen)“ aus der offenen Freigabe. Der Name steht also nur einmal im System.
5. Derselbe Weg gilt für alle Listen mit `auswahlliste.erweiterbar = true` (z. B. `foerderprogramm`, `projektrolle`, `verlustgrund`). Wer `felder.verwalten` hat, legt Werte direkt an (`POST /auswahllisten/{code}/werte`).
6. `felder.verwalten` steckt in keiner Rollenvorlage (R-03, offen). Die Benachrichtigung über eine offene Freigabe geht daher an alle mit `felder.verwalten`. Hat niemand dieses Recht, geht sie an alle mit `benutzer.verwalten`, mit dem Hinweis, das Recht zu vergeben. Es entsteht also keine Sackgasse. Frage 17.

### 11.4 Anzeige Forecast und Pipeline [P-06] [P-09] [W-03] – Fragen 3 und 13, Startwert

- **`v_projekt_forecast` reicht für P-06 ohne Änderung.** Sie liefert `gewichteter_umsatz` (Budget × Wahrscheinlichkeit), `erwartete_marge` (Budget × Marge %, ungewichtet) und `gewichtete_marge` (Budget × Wahrscheinlichkeit × Marge %), dazu `ist_pipeline` und `ki_wahrscheinlichkeit_pct`.
- **Anzeige im Projekt (Startwert Frage 3):** drei getrennte, beschriftete Werte:
  - „Gewichteter Umsatz (Budget × Wahrscheinlichkeit)“
  - „Erwartete Marge (Budget × Marge %)“
  - „Erwartete Marge gewichtet (× Wahrscheinlichkeit)“

  Daneben steht die KI-Schätzung, klar als solche gekennzeichnet (P-19). Texte in `de.json`.
- **Pipeline (Startwert Frage 13):** Die Ampel und das Dashboard zeigen standardmäßig nur Projekte mit `ist_pipeline` (Anfrage bis Verhandlung). „Auftrag/Lieferung“ steht als eigene Zeile darunter. Die rote Ampel zählt weiter die überfälligen Wiedervorlagen **aller offenen** Projekte, denn P-08 verlangt die Wiedervorlage auch bei Auftrag und Lieferung.
- **Lücke in `v_pipeline_ampel`:** `anzahl_offen` und `volumen_gewichtet` enthalten Auftrag/Lieferung. Für den Startwert fehlen zwei Spalten. 0003 legt die Sicht neu an und hängt **am Ende** an:
  - `anzahl_pipeline`
  - `volumen_pipeline_gewichtet`

  Die vorhandenen Spalten bleiben unverändert. Die API liefert beide Sichtweisen, die Oberfläche wählt per Startwert die Pipeline-Werte.

### 11.5 Reklamationen und Garantie [P-18] – bestätigt: teilweise bis Block B

- **Block P baut:** `reklamation` vollständig (Reklamation und Garantiefall, Status, Verantwortlicher, Bezug Firma/Projekt/Lieferant, Dokumente über `dokument.reklamation_id`, `GET/POST/PATCH /reklamationen`). `lieferung_id` bleibt leer, solange es keine Lieferungen gibt.
- **Mit Block B kommt:** `lieferung` (braucht `bestellung_id NOT NULL`), Garantieablauf je Lieferung, Vorschlag `garantie_monate` aus `garantie_monate_standard`, Garantie-Job (Benachrichtigung vor Ablauf) und die Auswahl der Lieferung in der Reklamation.
- P-18 gilt bis dahin als **teilweise erfüllt** (Matrix in Abschnitt 8 angepasst). `ABNAHME.md` darf P-18 erst nach Block B als erfüllt führen.
- **Vormerkung für Block B (keine Änderung in 0003):** `lieferung.garantie_bis` steht neben `lieferdatum` und `garantie_monate`. Das ist dieselbe Information zweimal (3.1). Mit Block B wird `garantie_bis` eine generierte Spalte `(lieferdatum + make_interval(months => garantie_monate))::date`, oder `garantie_monate` entfällt. Das entscheidet der architekt vor Block B.

### 11.6 Nachkalkulation [P-10] [P-11] [W-02] – bestätigt, eine Ergänzung

- **`rechnung` reicht für P-10**, unabhängig von Frage 4:
  - Kundenrechnungen (`art = 'ausgang'`, `firma_id` = Kunde) und Lieferantenrechnungen (`art = 'eingang'`, `firma_id` = Lieferant) werden von Hand mit `quelle = 'manuell'` und `projekt_id` erfasst.
  - `v_nachkalkulation` bildet daraus die Materialmarge.
  - Frage 4 entscheidet nur, ob W-01/W-02 auf Rechnungen oder Auftragseingang beruhen und ob später `quelle = 'lexware'`/`'import'` dazukommt. P-10 ändert sich dadurch nicht.
  - Gutschriften werden negativ erfasst.
- **`v_nachkalkulation_verkaeufer` berücksichtigt die Provisionsaufteilung (P-11):** Die Materialmarge wird nach `anteil_pct` je Verkäufer bzw. Partner aufgeteilt.
- **Lücke:** Die Sicht verbindet per Inner Join mit `projekt_provision`. Ein Projekt **ohne** Provisionszeilen fehlt dann ganz, und seine Marge ist keinem Verkäufer zugeordnet. Das widerspricht P-10.
  - 0003: Ohne Provisionszeilen bekommt `projekt.verantwortlich_id` 100 %.
  - Neue Spalte am Ende: `zuordnung` (`provision` / `verantwortlich`).
  - Projekte ohne Provision und ohne Verantwortlichen (nur geschlossene Projekte, P-08) erscheinen nicht. Die Auswertung W-02 weist ihre Summe als „nicht zugeordnet“ aus (aus `v_nachkalkulation`).
- **Zuordnung zum Projekt:** `rechnung.projekt_id` ist die einzige Zuordnung für P-10. Die Zuordnung über `bestellung_id`, `bestellung.projekt_id` und Teillieferungen klärt der architekt mit Block B. 0003 ändert `v_nachkalkulation` nicht.
- **Rechte (R-02):** Ohne `preise.ek_sehen` entfernt die API `lieferantenrechnungen`, `materialmarge`, `materialmarge_anteil` und alle Rechnungen mit `art = 'eingang'`. Schreiben ist mit `rechnung.bearbeiten` möglich (11.9). Für `art = 'eingang'` braucht es zusätzlich `preise.ek_sehen`.

### 11.7 Outlook-Kalenderabgleich [P-15] – Frage 20, Startwert

**`aufgabe` reicht ohne neue Spalte.** `outlook_event_id` (UK), `outlook_aenderung` (changeKey/ETag) und `outlook_sync_am` decken den Abgleich ab. Den Delta-Stand je Nutzer hält `benutzer_verbindung.delta_kalender`. Der Testmodus arbeitet mit dem JSON-Kalender des Adapters `test` (Abschnitt 2), der changeKey, Änderungszeit und Löschung simuliert.

**Regeln (Startwert):**
- **Umfang:** Abgeglichen werden Aufgaben und Termine des CRM, deren Verantwortlicher eine Microsoft-365-Verbindung hat. Ein Termin wird ein Kalendereintrag. Eine Aufgabe mit `faellig_am` wird ein ganztägiger Eintrag. Termine, die nur in Outlook entstehen, kommen **nicht** ins CRM. Sie hätten weder Firma noch Projekt, und der CHECK an `aufgabe` verlangt eines davon.
- **Änderung erkennen:**
  - Im CRM geändert: `aufgabe.geaendert_am > outlook_sync_am`. Das gilt nur, wenn der Abgleich `outlook_sync_am = now()` in **derselben** Anweisung setzt wie das übrige Update (gleiche Transaktionszeit wie `geaendert_am`).
  - In Outlook geändert: der changeKey weicht von `outlook_aenderung` ab.
- **Konflikt (beide geändert):** Die **jüngere Änderung gewinnt**. Verglichen wird `lastModifiedDateTime` von Graph mit `aufgabe.geaendert_am`. Gewinnt Outlook, bleibt der überschriebene CRM-Stand im Änderungsprotokoll (T-06). Gewinnt das CRM, steht der überschriebene Outlook-Stand im Text der Benachrichtigung (präzisiert in 11.11). Der Verantwortliche bekommt eine Benachrichtigung (`art = 'kalender_konflikt'`, Schlüssel `kal_konflikt:{aufgabe_id}:{changeKey}`).
- **Löschen:** Wird ein Eintrag in Outlook gelöscht, bleibt die Aufgabe im CRM. `outlook_event_id` wird geleert, und der Verantwortliche bekommt einen Hinweis. Wird eine Aufgabe im CRM gelöscht, wird auch der Outlook-Eintrag gelöscht. Erledigte Aufgaben bleiben in Outlook stehen.
- **Wechsel des Verantwortlichen:** Der Eintrag wird im alten Kalender gelöscht und im neuen angelegt.
- **Wie das Löschen ausgeführt wird (ohne neue Tabelle):**
  - Der Outlook-Adapter (Abschnitt 2) bekommt die Methode `termin_loeschen(benutzer, event_id)`.
  - Die API ruft sie **direkt** bei `DELETE /aufgaben/{id}` und beim Wechsel des Verantwortlichen auf, nach dem Commit, mit der alten `outlook_event_id` und dem alten Verantwortlichen.
  - Schlägt der Aufruf fehl (Outlook nicht erreichbar), holt der Abgleich-Job das nach. Er liest `aenderungsprotokoll` mit `tabelle = 'aufgabe'` und `aktion = 'DELETE'` bzw. einem Wechsel von `verantwortlich_id` seit dem letzten erfolgreichen Lauf (Stand `benutzer_verbindung.kalender_nachgeholt_bis`, Migration 0004, siehe 11.11). `alt ->> 'outlook_event_id'` bleibt dort erhalten, weil diese Spalte nicht ausgeblendet ist.
  - Ein Event, das es nicht mehr gibt, gilt als erledigt. Der Vorgang ist also idempotent.
- **Protokoll ohne Rauschen (T-06, wie 10.1):** Jede Abgleichrunde ändert `outlook_sync_am` und damit über den Zeitstempel-Trigger auch `geaendert_am`/`geaendert_von`. 0003 legt `aufgabe_protokoll_trg` neu an. Ausgeblendet werden `outlook_sync_am`, `outlook_aenderung`, `geaendert_am` und `geaendert_von`. Wer wann geändert hat, steht ohnehin in `aenderungsprotokoll.benutzer_id`/`zeitpunkt`. Ein reiner Abgleich ohne fachliche Änderung erzeugt keinen Eintrag. Eine aus Outlook übernommene Änderung (z. B. eine neue Uhrzeit) wird protokolliert.

### 11.8 KI-Bewertung der Abschlusschance [P-19] – Frage 22, Startwert

- **Auf Knopfdruck:** `POST /projekte/{id}/ki-bewertung` für jedes sichtbare Projekt mit Recht `projekt.bearbeiten`.
- **Nachts:** Bewertet werden nur Projekte mit `ist_pipeline` (Anfrage bis Verhandlung), bei denen `ki_bewertet_am IS NULL` ist oder älter als die letzte Änderung. Die letzte Änderung ist der jüngere Wert von `projekt.geaendert_am` und dem letzten `verlaufseintrag` des Projekts. Der Job läuft nur, wenn `einstellung.ki_bewertung_nachts = true` ist.
- Die KI-Bewertung schreibt `ki_wahrscheinlichkeit_pct`, `ki_begruendung` und `ki_bewertet_am = now()` in einer Anweisung. Weil der Zeitstempel-Trigger `geaendert_am` auf dieselbe Transaktionszeit setzt, löst die eigene Bewertung keine neue Bewertung aus.
- `wahrscheinlichkeit_pct` (Schätzung des Verkäufers) wird **nie** von der KI überschrieben. Beide Werte stehen nebeneinander.
- **Datenschutz:** Bis der KI-Dienst entschieden ist (STATUS Frage 8), läuft nur der Adapter `test` bzw. ein lokaler. Es gehen keine Projektdaten an externe Dienste.

### 11.9 Rechte für Block P [R-01] [R-02] [P-10] [P-11]

**Vorhanden und ausreichend:**
- `projekt.bearbeiten` (GF, Verkauf, Innendienst) deckt Anlegen und Bearbeiten von Projekten ab, dazu Beteiligte, Phase, Forecast, Verlust, Wiedervorlage, Ausschreibung, Förderung, Dokumente, Aufgaben, Reklamationen, Energie/CO₂ und Referenzfreigabe. Ein eigenes `projekt.anlegen` braucht es nicht. Die externe Akquise legt keine Projekte an, sondern Leads.
- **Lesen:** `sieht_alle()` prüft `firma.lesen_alle`. Ohne dieses Recht gilt `projekt_sichtbar` (Verantwortlicher, Provisionsempfänger, beteiligte sichtbare Firma). R-02 regelt nur Kunden und EK-Preise. Ein eigenes `projekt.lesen_alle` wäre eine zweite Regel für dieselbe Sache und ist nicht vorgesehen.
- `einstellungen.verwalten` (GF) für Ampelgrenze, Warnfrist, CO₂-Standard, Garantie und `ki_bewertung_nachts`. `felder.verwalten` für neue Auswahlwerte (11.3). `preise.ek_sehen` für Lieferantenrechnungen und Marge.

**Neu in 0003 (Startwert Frage 18):**

| Recht | Bezeichnung | Kennungen | GF | Verkauf | Innendienst | Ext. Akquise |
|---|---|---|---|---|---|---|
| `rechnung.bearbeiten` | Kunden- und Lieferantenrechnungen erfassen und ändern (Lieferantenrechnungen zusätzlich nur mit preise.ek_sehen) | P-10, W-01, W-02 | x | – | x | – |
| `provision.bearbeiten` | Provisionsaufteilung je Projekt festlegen | P-11, W-02 | x | – | – | – |

- **Grund:** Rechnungen und Provisionsanteile bestimmen die Marge und Provision des Verkäufers selbst (W-02). Bisher hätte `projekt.bearbeiten` beides erlaubt.
- `PUT /projekte/{id}/provisionen` verlangt `provision.bearbeiten`. Lesen dürfen alle, die das Projekt sehen.
- `POST/PATCH /rechnungen` verlangt `rechnung.bearbeiten`, und bei `art = 'eingang'` zusätzlich `preise.ek_sehen`.
- **Bekannte Lücke (Frage 18):** Ohne Provisionszeilen geht die Marge zu 100 % an `verantwortlich_id` (11.6). Diesen kann der Verkauf mit `projekt.bearbeiten` ändern. Das bleibt so, bis Samuel entscheidet. Das Recht wird hier nicht eigenmächtig verschärft.

### 11.10 Vorgabe für Migration 0003 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id` (wichtig für 11.2).

```sql
-- 0003_block_p_nachtraege  [Z-01] [P-06] [P-07] [P-08] [P-09] [P-10] [P-11] [P-15] [P-16] [P-17] [P-18] [P-19] [R-03] [T-06]

-- 1. Projektnummer P-JJJJ-NNN [Z-01] (11.1)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM projekt WHERE nummer ~ '^P-[0-9]{4}-[0-9]{3,}$') THEN
    RAISE EXCEPTION 'Migration 0003: Projekte mit Nummer im reservierten Format P-JJJJ-NNN vorhanden; bitte von Hand klären.';
  END IF;
END $$;

CREATE FUNCTION projektnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj smallint;
BEGIN
  IF TG_OP = 'INSERT' AND NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(current_date);
    NEW.nummer := 'P-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('projekt', v_gj)::text, 3, '0');
  ELSIF NEW.nummer ~ '^P-[0-9]{4}-[0-9]{3,}$'
        AND (TG_OP = 'INSERT' OR NEW.nummer IS DISTINCT FROM OLD.nummer) THEN
    RAISE EXCEPTION 'Projektnummer % hat das Format der CRM-Nummern; diese vergibt nur das System [Z-01]', NEW.nummer
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER projekt_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON projekt
  FOR EACH ROW EXECUTE FUNCTION projektnummer_vergeben();
COMMENT ON COLUMN projekt.nummer IS
  'Projektnummer: importiert unverändert (Liste 1: 3-stellig, PN…), neu per Trigger P-JJJJ-NNN je Geschäftsjahr (Format dem System vorbehalten). [Z-01]';

-- 2. Startwerte Einstellungen [P-08] [P-09] [P-18] [P-19] (11.2); co2_faktor_g_kwh_standard bleibt NULL
UPDATE einstellung SET wert = '3'  WHERE schluessel = 'ampel_rot_ab_ueberfaellig'  AND wert IS NULL;
UPDATE einstellung SET wert = '3'  WHERE schluessel = 'wiedervorlage_warnung_tage' AND wert IS NULL;
UPDATE einstellung SET wert = '24' WHERE schluessel = 'garantie_monate_standard'   AND wert IS NULL;
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen)
VALUES ('ki_bewertung_nachts', 'true', 'Nächtliche KI-Bewertung der Abschlusschance offener Pipeline-Projekte', 'P-19')
ON CONFLICT (schluessel) DO NOTHING;

-- 3. Auswahlwerte [P-07] [W-04] [P-17] (11.3)
INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung, system, merkmale) VALUES
  ('verlustgrund', 'preis',                 'Preis zu hoch',                 10, false, '{}'),
  ('verlustgrund', 'technik',               'Technik/Produkt passt nicht',   20, false, '{}'),
  ('verlustgrund', 'termin',                'Liefer- oder Umsetzungstermin', 30, false, '{}'),
  ('verlustgrund', 'kein_bedarf',           'Projekt gestoppt / kein Bedarf', 40, false, '{}'),
  ('verlustgrund', 'beziehung_mitbewerber', 'Beziehung zum Mitbewerber',     50, false, '{}'),
  ('verlustgrund', 'sonstiges',             'Sonstiges',                     90, false, '{}'),
  ('foerderprogramm', 'sonstiges', 'Sonstiges Förderprogramm (Name in der Notiz)', 90, false, '{}')
ON CONFLICT (liste, code) DO NOTHING;

-- 4. Freigabe-Typ für vorgeschlagene Auswahlwerte [R-03] [P-07] (11.3)
ALTER TABLE freigabe DROP CONSTRAINT freigabe_typ_check;   -- unbenannter Spalten-CHECK aus 0001; Name vorher in pg_constraint prüfen
ALTER TABLE freigabe ADD CONSTRAINT freigabe_typ_check CHECK (typ IN (
  'firma_anlage', 'person_anlage', 'person_aenderung', 'mindestmarge', 'ki_angebot', 'auswahlwert_anlage'));

-- 5. Pipeline-Ampel: Pipeline-Werte ohne Auftrag/Lieferung [P-09] [W-03] (11.4)
--    DROP + CREATE statt REPLACE, damit Typänderungen nicht stören; keine abhängigen Sichten
DROP VIEW v_pipeline_ampel;
CREATE VIEW v_pipeline_ampel AS
SELECT u.id AS benutzer_id, u.kuerzel,
       count(f.projekt_id)                                                AS anzahl_offen,
       coalesce(sum(f.budgetpreis), 0)                                    AS volumen,
       coalesce(sum(f.gewichteter_umsatz), 0)                             AS volumen_gewichtet,
       coalesce(sum(f.budgetpreis) FILTER (WHERE f.ist_pipeline), 0)      AS volumen_pipeline,
       count(*) FILTER (WHERE w.ueberfaellig)                             AS anzahl_ueberfaellig,
       (count(*) FILTER (WHERE w.ueberfaellig)
          >= (SELECT (e.wert #>> '{}')::integer FROM einstellung e WHERE e.schluessel = 'ampel_rot_ab_ueberfaellig')) AS rot,
       count(f.projekt_id) FILTER (WHERE f.ist_pipeline)                  AS anzahl_pipeline,
       coalesce(sum(f.gewichteter_umsatz) FILTER (WHERE f.ist_pipeline), 0) AS volumen_pipeline_gewichtet
FROM benutzer u
LEFT JOIN v_projekt_forecast f ON f.verantwortlich_id = u.id AND f.ist_offen
LEFT JOIN v_wiedervorlage w    ON w.projekt_id = f.projekt_id
WHERE u.ist_verkaeufer
GROUP BY u.id, u.kuerzel;
COMMENT ON VIEW v_pipeline_ampel IS
  'Pipeline-Ampel je Verkäufer; *_pipeline ohne Auftrag/Lieferung (Startwert Frage 13); rot zählt alle offenen. [P-09] [W-03]';

-- 6. Nachkalkulation je Verkäufer mit Rückfall auf den Verantwortlichen [P-10] [P-11] [W-02] (11.6)
DROP VIEW v_nachkalkulation_verkaeufer;
CREATE VIEW v_nachkalkulation_verkaeufer AS
SELECT n.projekt_id, n.nummer, pv.benutzer_id, pv.partner_firma_id, pv.anteil_pct,
       round(n.materialmarge * pv.anteil_pct / 100, 2) AS materialmarge_anteil,
       'provision'::text AS zuordnung
FROM v_nachkalkulation n
JOIN projekt_provision pv ON pv.projekt_id = n.projekt_id
UNION ALL
SELECT n.projekt_id, n.nummer, p.verantwortlich_id, NULL::bigint, 100::numeric(5,2),
       n.materialmarge, 'verantwortlich'::text
FROM v_nachkalkulation n
JOIN projekt p ON p.id = n.projekt_id
WHERE p.verantwortlich_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM projekt_provision pv WHERE pv.projekt_id = n.projekt_id);
COMMENT ON VIEW v_nachkalkulation_verkaeufer IS
  'Materialmarge je Verkäufer/Partner nach Provisionsaufteilung; ohne Provisionszeilen 100 % an den Verantwortlichen. [P-10] [P-11] [W-02]';

-- 7. Protokoll der Aufgaben ohne Abgleich-Rauschen [T-06] [P-15] (11.7)
DROP TRIGGER aufgabe_protokoll_trg ON aufgabe;
CREATE TRIGGER aufgabe_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON aufgabe
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('outlook_sync_am', 'outlook_aenderung', 'geaendert_am', 'geaendert_von');

-- 8. Rechte [R-01] [P-10] [P-11] (11.9)
INSERT INTO recht (code, bezeichnung, kennungen) VALUES
  ('rechnung.bearbeiten',  'Kunden- und Lieferantenrechnungen erfassen und ändern (Lieferantenrechnungen zusätzlich nur mit preise.ek_sehen)', 'P-10, W-01, W-02'),
  ('provision.bearbeiten', 'Provisionsaufteilung je Projekt festlegen', 'P-11, W-02');
INSERT INTO rollenvorlage_recht (rollenvorlage_id, recht_code)
SELECT v.id, z.recht
FROM rollenvorlage v
JOIN (VALUES ('geschaeftsfuehrung', 'rechnung.bearbeiten'),
             ('geschaeftsfuehrung', 'provision.bearbeiten'),
             ('innendienst',        'rechnung.bearbeiten')) AS z(vorlage, recht) ON z.vorlage = v.code
ON CONFLICT DO NOTHING;
```

**Downgrade** (vollständig umkehrbar):
- `rollenvorlage_recht`-Zeilen und `benutzer_recht`-Zeilen der zwei neuen Rechte löschen, dann die Rechte selbst.
- `aufgabe_protokoll_trg` ohne Argumente neu anlegen (wie 0001).
- `v_nachkalkulation_verkaeufer` und `v_pipeline_ampel` mit der Definition aus 0001 neu anlegen.
- `freigabe_typ_check` auf die Werte aus 0001 zurücksetzen. Abbruch, wenn Freigaben vom Typ `auswahlwert_anlage` existieren.
- Die sieben Auswahlwerte löschen, sofern unbenutzt, sonst Abbruch mit Meldung.
- `einstellung.ki_bewertung_nachts` löschen. Die drei Startwerte auf NULL setzen, aber nur, wenn `geaendert_von IS NULL` ist (nicht von einer Person bestätigt).
- `projekt_nummer_trg` und `projektnummer_vergeben()` entfernen, `COMMENT ON COLUMN projekt.nummer IS NULL`. Vergebene `P-…`-Nummern bleiben als Text gültig.

**Code-Anpassungen, die zur Migration gehören (backend):**
- `modelle.py`: `Projekt.nummer` vom Server vergeben (`FetchedValue`). `Freigabe.typ` um `auswahlwert_anlage` erweitert.
- `rechte.py`: Konstanten `rechnung.bearbeiten` und `provision.bearbeiten`.
- Freigabe-Router: Entscheidung für `auswahlwert_anlage`, also anlegen oder vorhandenen Wert zuordnen und Zielspalte setzen (11.3).
- Worker: Warnung P-08 mit Schlüssel aus 11.2. Kalenderabgleich nach 11.7. Nächtliche KI-Bewertung nach 11.8.
- **Tests mit Kennung:**
  - `[Z-01]`: Neuanlage ergibt `P-2627-001`, `P-2627-002`. Die Nummer aus dem Import bleibt. Eine mitgegebene `P-…`-Nummer scheitert. `POST /projekte` ignoriert oder lehnt `nummer` ab.
  - `[P-07]`: Verlust mit Startgrund speicherbar. Ein neuer Mitbewerber vom Verkäufer erzeugt eine Freigabe und keinen Auswahlwert. Nach der Freigabe ist `mitbewerber_id` gesetzt. Eine zweite gleiche Eingabe erzeugt keine zweite Freigabe.
  - `[P-08]`: Die Warnung kommt genau einmal je Wiedervorlage-Datum.
  - `[P-09]`: Die Ampel ist rot ab 3. `anzahl_pipeline` ohne Auftrag/Lieferung.
  - `[P-10]`: Ein Projekt ohne Provision erscheint mit 100 % beim Verantwortlichen. Ohne `preise.ek_sehen` keine Eingangsrechnungen.
  - `[P-11]`: `PUT /provisionen` ohne `provision.bearbeiten` ergibt 403.
  - `[P-15]`: Konflikt, die jüngere Änderung gewinnt, mit Benachrichtigung. Ein reiner Abgleich erzeugt keinen Protokolleintrag.
  - `[P-16]`: Ohne Faktor ist CO₂ leer und kWh sichtbar.
  - `[P-17]`: Eine Förderung mit `sonstiges` lässt sich anlegen.
  - `[P-19]`: Ein unverändertes Projekt wird nachts nicht erneut bewertet.
  - `[T-06]`: Die Trigger-Abdeckung ist unverändert grün.

### 11.11 Nachträge Scheibe C [P-15] [P-17] [P-18] [P-19] [T-06]

Agent: architekt · Stand 22.12.2026 · Anlass: Auslegungen des backend-Agenten in Scheibe C (`backend/API-VERTRAG.md` „# Block P, Scheibe C“, `app/kalender_dienst.py`, `app/fristen_dienst.py`, `app/ki_bewertung.py`).
Ergebnis: Es gibt **eine** Revision **0004** (`backend/alembic/versions/0004_block_p_scheibe_c.py`) mit einer neuen Spalte, einem neu angelegten Protokoll-Trigger, einem Teilindex und zwei Einstellungen. Es gibt keine neue Tabelle. Dazu kommen Code-Anpassungen ohne Schemaänderung (Punkte 1 und 6). Es gibt keine neuen Fragen an Samuel. Frage 20 ist im Wortlaut präzisiert (Punkt 3).

#### Punkt 1 – Merker `in_outlook_geloescht` in `aufgabe.outlook_aenderung` [P-15]: **weder Merker noch neue Spalte**

- Der Merker speichert einen Zustand, der sich schon aus vorhandenen Spalten ergibt. Das wäre dieselbe Information zweimal (3.1). Außerdem würde eine Spalte zweckentfremdet, die laut Kommentar den changeKey hält.
- **Regel (statt Merker):**
  - Löschung in Outlook erkannt: `_setzen(outlook_event_id = NULL, outlook_aenderung = NULL)`. `_setzen` setzt `outlook_sync_am = now()` in derselben Anweisung, also gilt danach `geaendert_am = outlook_sync_am`.
  - In Outlook neu anlegen, wenn `outlook_event_id IS NULL AND erledigt_am IS NULL AND (faellig_am IS NOT NULL OR beginn IS NOT NULL) AND (outlook_sync_am IS NULL OR geaendert_am > outlook_sync_am)`.
  - Damit sind alle Fälle abgedeckt: noch nie abgeglichen (`outlook_sync_am IS NULL`), Wechsel des Verantwortlichen (der PATCH leert alle drei `outlook_*`-Spalten, so ist es in `routers/aufgaben.py` schon gebaut), in Outlook gelöscht (erst nach einer fachlichen Änderung im CRM wieder eintragen).
- `outlook_aenderung` enthält danach nur noch echte changeKeys oder NULL.
- Bestehende Merker räumt 0004 auf (Schritt 1 der Skizze). `outlook_sync_am = now()` muss dabei in **derselben** Anweisung stehen, sonst würde der Zeitstempel-Trigger alle diese Aufgaben als „im CRM geändert“ markieren und neu eintragen.

#### Punkt 2 – Nachholen von Löschungen nur 2 Tage [P-15]: **nicht akzeptiert, Migration 0004**

Das feste Fenster weicht von 11.7 ab („seit dem letzten Lauf“) und hat zwei Folgen:
- **Verlust:** Ist Outlook länger als 2 Tage nicht erreichbar (z. B. Anmeldung abgelaufen, Urlaub), bleibt der Eintrag im alten Kalender stehen. Bei einem Wechsel des Verantwortlichen steht der Termin dann in zwei Kalendern. Das ist ein Doppeleintrag (Ziel 2).
- **Last:** Jede Löschung im Fenster wird alle 10 Minuten erneut an Outlook geschickt, also etwa 288 Aufrufe je Eintrag.

**Regel:**
- Neue Spalte `benutzer_verbindung.kalender_nachgeholt_bis timestamptz`. Sie gibt an, bis wann die Löschungen dieses Kontos nachgeholt sind.
- Der Job liest Protokollzeilen mit `zeitpunkt > coalesce(kalender_nachgeholt_bis, verbunden_am) - interval '15 minutes'`. Die Überlappung fängt Transaktionen ab, die erst nach dem letzten Lauf festgeschrieben wurden. Ein doppelter Löschversuch ist unschädlich, weil der Vorgang idempotent ist.
  - Ein Eintrag gilt als erledigt, wenn `termin_loeschen` `True` (gelöscht) oder `False` (gibt es nicht mehr) liefert.
  - Eine Ausnahme (nicht erreichbar, `AdapterNichtKonfiguriert`) bricht das Nachholen für dieses Konto ab.
- Nur wenn **alle** Einträge erledigt sind, setzt der Job `kalender_nachgeholt_bis = <Startzeit des Laufs>`. Er nimmt nicht `now()` am Ende, damit nichts zwischen Lesen und Setzen verloren geht.
- Bei einem Fehler bleibt der Stand. Der nächste Lauf versucht es ohne Zeitgrenze erneut, so geht nichts verloren.
- Die Spalte ändert sich bei jedem Lauf. Deshalb blendet 0004 sie im Protokoll-Trigger von `benutzer_verbindung` aus (wie `delta_kalender`, 10.1). Sonst entstünde alle 10 Minuten ein Protokolleintrag.
- **Abhängigkeit zur Löschfrist (T-06, Frage 7):** Eine künftige Löschfrist für `aenderungsprotokoll` darf Zeilen von `tabelle = 'aufgabe'` erst löschen, wenn sie älter sind als `min(kalender_nachgeholt_bis)` aller Verbindungen. Bei einer Frist in Monaten ist das praktisch immer erfüllt. Der Lösch-Job prüft es trotzdem.

#### Punkt 3 – Gewinnt das CRM, steht der Outlook-Stand nur im Hinweis [P-15] [T-06]: **akzeptiert**

- Das Änderungsprotokoll hält fest, wer **im CRM** was wann geändert hat (T-06). Gewinnt das CRM, ändert sich im CRM nichts. Der überschriebene Outlook-Stand war nie CRM-Datenbestand.
- Ein künstlicher Protokolleintrag ohne Zeilenänderung widerspräche der Regel „Protokoll nur per Trigger“ (`app/protokoll.py`).
- Der Text des Hinweises (`benachrichtigung.text`, Schlüssel `kal_konflikt:{aufgabe_id}:{changeKey}`) ist der richtige Ort.
- Gewinnt Outlook, steht der überschriebene CRM-Stand weiter im Protokoll (`alt`).
- 11.7 hatte zu viel versprochen. 11.7 und Frage 20 in Abschnitt 9 sind entsprechend korrigiert.

#### Punkt 4 – Vorlauf Förderfristen fest [7, 2] [P-17], Garantie 30 Tage [P-18]: **akzeptiert, als Einstellung in 0004**

- P-17 verlangt keine Einstellbarkeit. [7, 2] entspricht dem Standard der Ausschreibungen.
- Weil 0004 ohnehin kommt, werden beide Werte nach dem Muster aus 11.2 als Einstellung angelegt:
  - `foerderung_erinnerung_tage` = `[7, 2]` (JSON-Liste ganzer Zahlen ≥ 0)
  - `garantie_erinnerung_tage` = `30`
- `geaendert_von IS NULL` zeigt in der Verwaltung „Startwert – noch nicht bestätigt“ an.
- **Code:** `fristen_dienst.py` liest die Werte aus `einstellung`. Fehlt ein Wert oder ist er ungültig, gelten die bisherigen Konstanten (mit Log-Warnung). `PATCH /einstellungen/{schluessel}` prüft das Format (Liste bzw. Zahl ≥ 0, sonst 422).
- Für die Förderung gibt es keine Stufen je Datensatz, anders als bei `ausschreibung.erinnerung_tage_vorher`. Das ist auch nicht nötig.

#### Punkt 5 – Protokolleintrag je KI-Bewertung [P-19] [T-06]: **akzeptiert, nicht ausblenden**

- Die KI-Schätzung ist eine angezeigte Fachinformation neben der Schätzung des Verkäufers (P-19). Ihr Verlauf („wann hat die KI was gesagt“) steht nur im Protokoll. Ausblenden würde diesen Nachweis löschen.
- Die Menge ist begrenzt: höchstens eine Bewertung je Projekt und Nacht, und nur nach einer Änderung (11.8), dazu Knopfdruck.
- Der nächtliche Eintrag trägt `kanal = 'job'` ohne `benutzer_id`. Auf Knopfdruck steht die auslösende Person drin. Damit ist die KI-Bewertung im Protokoll nachvollziehbar.
- Hinweis für später: Wer das doch ausblenden will, muss am `projekt`-Trigger auch `geaendert_am` und `geaendert_von` ausblenden. Sonst entsteht der Eintrag trotzdem.

#### Punkt 6 – Garantie-Erinnerung [P-18], gleiche Lücke bei Förderfristen [P-17]: **Regel akzeptiert, Code nachbessern (ohne Migration)**

- **Akzeptiert:**
  - Ende = `coalesce(garantie_bis, lieferdatum + garantie_monate)`. Das bleibt richtig, wenn `garantie_bis` mit Block B generiert wird. Die Entscheidung aus 11.5 bleibt vor Block B offen.
  - Projekt aus `coalesce(lieferung.projekt_id, bestellung.projekt_id)`.
  - Vorlauf 30 Tage, jetzt als Einstellung (Punkt 4).
- **Lücke:** `coalesce(p.verantwortlich_id, bs.verkaeufer_id)` wählt den Verantwortlichen auch dann, wenn er **inaktiv** ist. Der anschließende `JOIN benutzer … AND b.aktiv` verwirft dann die Zeile, und niemand wird erinnert. Garantien laufen 24 Monate und länger. Ein Wechsel im Personal ist also der Normalfall.
  - Dasselbe gilt für Förderfristen: Die Nachweisfrist liegt oft nach Projektabschluss, wenn `verantwortlich_id` leer sein darf (P-08 gilt nur für offene Projekte).
- **Regel (Empfängerkette, nur aktive Nutzer):**
  - Garantie: (1) Verantwortlicher des Projekts, (2) Verkäufer der Bestellung, (3) alle aktiven Nutzer mit `bericht.empfangen`.
  - Förderung: (1) Verantwortlicher des Projekts, (2) alle aktiven Nutzer mit `bericht.empfangen`.
  - Der Schlüssel enthält wie bisher `{empfaenger_id}`. Jeder Empfänger der Stufe (3) bekommt also genau einen Hinweis.
  - Ist niemand da, wird das mit Warnung geloggt und nicht still verworfen. Das ist derselbe Gedanke wie „keine Sackgasse“ in 11.3.
  - Das ist ein Startwert ohne neue Frage: `bericht.empfangen` ist schon der Empfänger für Warnungen (P-08).

#### Vorgabe für Migration 0004 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id` (wichtig für Punkt 4, wie 11.2).

```sql
-- 0004_block_p_scheibe_c  [P-15] [P-17] [P-18] [T-06]

-- 1. Merker in outlook_aenderung auflösen [P-15] (Punkt 1)
--    outlook_sync_am = now() in DERSELBEN Anweisung: geaendert_am (Trigger) = outlook_sync_am,
--    sonst würden die Aufgaben als "im CRM geändert" gelten und wieder in Outlook eingetragen.
UPDATE aufgabe SET outlook_aenderung = NULL, outlook_sync_am = now()
 WHERE outlook_aenderung = 'in_outlook_geloescht' AND outlook_event_id IS NULL
   AND outlook_sync_am IS NOT NULL AND geaendert_am <= outlook_sync_am;
--    (Merker mit geaendert_am > outlook_sync_am: nur outlook_aenderung = NULL setzen, ohne outlook_sync_am;
--     sie sind bereits zum erneuten Eintragen fällig und bleiben es.)
UPDATE aufgabe SET outlook_aenderung = NULL
 WHERE outlook_aenderung = 'in_outlook_geloescht';
COMMENT ON COLUMN aufgabe.outlook_aenderung IS
  'changeKey/ETag des verknüpften Outlook-Eintrags, sonst NULL. Keine Merker. [P-15]';

-- 2. Stand des Nachholens je Konto [P-15] (Punkt 2)
ALTER TABLE benutzer_verbindung ADD COLUMN kalender_nachgeholt_bis timestamptz;
COMMENT ON COLUMN benutzer_verbindung.kalender_nachgeholt_bis IS
  'Löschungen in Outlook (Aufgabe gelöscht / Verantwortlicher gewechselt) sind bis hier nachgeholt; NULL = ab verbunden_am. [P-15]';

-- 3. Protokoll ohne Rauschen für benutzer_verbindung [T-06] (Punkt 2; Argumente aus 0002 + neue Spalte)
DROP TRIGGER benutzer_verbindung_protokoll_trg ON benutzer_verbindung;
CREATE TRIGGER benutzer_verbindung_protokoll_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_verbindung
  FOR EACH ROW EXECUTE FUNCTION protokoll_schreiben('token_verschluesselt', 'delta_mail', 'delta_kalender', 'kalender_nachgeholt_bis');

-- 4. Teilindex für das Nachholen [P-15]
CREATE INDEX aenderungsprotokoll_aufgabe_outlook_idx ON aenderungsprotokoll (zeitpunkt)
  WHERE tabelle = 'aufgabe' AND (alt ->> 'outlook_event_id') IS NOT NULL;   -- wortgleich zur Abfrage im Job

-- 5. Vorlauf der Erinnerungen als Einstellung [P-17] [P-18] (Punkt 4)
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('foerderung_erinnerung_tage', '[7, 2]', 'Erinnerung an Förderfristen so viele Tage vorher (Liste)', 'P-17'),
  ('garantie_erinnerung_tage',   '30',     'Erinnerung vor Ablauf der Garantie einer Lieferung so viele Tage vorher', 'P-18')
ON CONFLICT (schluessel) DO NOTHING;
```

**Downgrade** (vollständig umkehrbar):
- Die zwei Einstellungen ohne Bedingung löschen, wie `ki_bewertung_nachts` im Downgrade von 0003. Der Code-Stand von 0003 liest sie nicht.
- Den Teilindex `aenderungsprotokoll_aufgabe_outlook_idx` löschen.
- `benutzer_verbindung_protokoll_trg` mit den Argumenten aus 0002 neu anlegen (`'token_verschluesselt', 'delta_mail', 'delta_kalender'`). **Danach** die Spalte `kalender_nachgeholt_bis` löschen.
- Den Merker für den Code-Stand von 0003 wiederherstellen:
  `UPDATE aufgabe SET outlook_aenderung = 'in_outlook_geloescht', outlook_sync_am = now() WHERE outlook_event_id IS NULL AND outlook_sync_am IS NOT NULL AND geaendert_am <= outlook_sync_am;`
  Danach `COMMENT ON COLUMN aufgabe.outlook_aenderung IS NULL`.

**Code-Anpassungen, die zur Migration gehören (backend):**
- `modelle.py`: `BenutzerVerbindung.kalender_nachgeholt_bis`.
- `kalender_dienst.py`:
  - Konstanten `IN_OUTLOOK_GELOESCHT` und `NACHHOLEN_TAGE` entfallen.
  - Neuanlage-Bedingung nach Punkt 1.
  - `_nachholen` mit dem Stand nach Punkt 2: Startzeit merken, Ausnahme bricht ab, Stand nur bei vollem Erfolg weitersetzen.
  - Die Abfrage behält die Bedingung `alt ->> 'outlook_event_id' IS NOT NULL` wortgleich, damit der Teilindex greift.
- `fristen_dienst.py`: Vorlauf aus den Einstellungen (Punkt 4). Empfängerkette nur aktive Nutzer (Punkt 6), für Garantie und Förderung.
- `API-VERTRAG.md`, Scheibe C anpassen:
  - Nachholen „seit dem letzten erfolgreichen Lauf“ statt „letzte 2 Tage“.
  - Empfängerkette.
  - Die zwei Einstellungen.
- **Tests mit Kennung:**
  - `[P-15]`:
    - Eine Löschung wird nach einem Ausfall von mehr als 2 Tagen nachgeholt.
    - Bei Fehler bleibt `kalender_nachgeholt_bis` unverändert. Nach Erfolg wird es auf die Startzeit des Laufs gesetzt.
    - Ein zweiter Lauf ohne neue Löschungen ruft `termin_loeschen` höchstens für Einträge in der Überlappung auf.
    - Eine in Outlook gelöschte Aufgabe wird ohne CRM-Änderung nicht neu eingetragen, nach einer CRM-Änderung schon.
    - `outlook_aenderung` ist danach NULL.
    - Nach einem Wechsel des Verantwortlichen steht der Eintrag im neuen Kalender und nicht mehr im alten.
    - Die bestehenden Tests zum Merker werden auf diese Regeln umgestellt.
  - `[P-17]`:
    - Der Vorlauf kommt aus `foerderung_erinnerung_tage`. Eine geänderte Einstellung wirkt.
    - Ein ungültiger Wert ergibt [7, 2].
    - Ein Projekt ohne aktiven Verantwortlichen geht an `bericht.empfangen`.
  - `[P-18]`:
    - Ist der Verantwortliche inaktiv, geht der Hinweis an den Verkäufer der Bestellung.
    - Sind beide inaktiv oder leer, geht er an alle mit `bericht.empfangen`, je Empfänger genau einmal.
    - Der Vorlauf kommt aus `garantie_erinnerung_tage`.
  - `[T-06]`:
    - Ein Abgleich, der nur `kalender_nachgeholt_bis` setzt, erzeugt keinen Protokolleintrag.
    - Die Trigger-Abdeckung ist unverändert grün.
  - **Migration:** `upgrade → downgrade → upgrade` läuft auf einer Datenbank mit Merker-Aufgaben und Verbindungen fehlerfrei. Die Anzahl der Aufgaben, die zum erneuten Eintragen fällig sind, ist vorher und nachher gleich.
