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
| **KI-Dienst** | K-15, K-21, A-06, P-19, W-05 | `zusammenfassen(text)`, `transkribieren(audio)`, `sprachnotiz_auswerten(text, kontext) -> Aktionen`, `pdf_auslesen(pdf) -> Positionen`, `texte_glaetten(positionen)`, `abschlusschance(projekt) -> (pct, begruendung)`, `auffaelligkeiten(kennzahlen) -> text` | `KI_ADAPTER=test\|ollama\|anthropic`, `KI_URL`, `KI_MODELL`, `KI_API_KEY`, `KI_DOKUMENTE_EXTERN=false\|true` (ab Block A, 12.8), `TRANSKRIPTION_ADAPTER=test\|whisper_lokal\|…` | regelbasierte, feste Antworten; Beispiel-PDF eines fiktiven Lieferanten |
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
- Die Werte stehen in `<objekt>.zusatzfelder[code]`. Die API prüft Typ und Pflicht. Ab 0008 prüft zusätzlich die Datenbank, dass jeder Schlüssel eine Definition hat; Kern-Angaben sind unveränderlich, EK-Codes reserviert (14.3)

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
- Ab 0007 (13.3–13.5): `status` nur `offen`/`geliefert`/`storniert` („teilgeliefert“ abgeleitet in `v_bestellung_kennzahlen`), `storno_grund`, Nummer unveränderlich, Trigger `bestellung_regeln`. Beträge der Bestellung sind führend (13.2)

**lieferung** – [B-02] [P-18]: `bestellung_id` (ab 0007 `ON DELETE RESTRICT`), `projekt_id` (Teillieferung → richtiges Projekt; ab 0007: NULL = Projekt der Bestellung, 13.1), `lieferdatum`, `lieferschein_nr` (UK je Bestellung ab 0007), `ek_netto`, `vk_netto` (ab 0007: Anteil am Bestellwert, Summe ≤ Bestellwert, 13.2), `garantie_monate` (NOT NULL ab 0007), `garantie_bis` (ab 0007 **generiert** aus `lieferdatum + garantie_monate`, 13.9). Sicht `v_bestellung_projekt` (Wert je Projekt)
**rechnung** – [P-10] [W-01] [W-02]: `art` (ausgang/eingang), `nummer`, `firma_id`, `projekt_id`, `bestellung_id`, `rechnungsdatum`, `betrag_netto` (negativ = Gutschrift), `geschaeftsjahr` generiert, `quelle`. UK (`art`, `firma_id`, `nummer`)
**reklamation** – [P-18]: `art` (reklamation/garantiefall), `firma_id`, `projekt_id`, `lieferung_id`, `lieferant_firma_id`, `gemeldet_am`, `beschreibung`, `status`, `verantwortlich_id`. Ab 0007: mit `lieferung_id` sind `projekt_id` und `lieferant_firma_id` NULL und kommen aus der Lieferung (CHECK `reklamation_lieferung_ck`, 13.9)

#### Dokumente, Kommunikation, Verlauf, Aufgaben

**dokument** – [K-13] [P-13] [P-18] [A-06]: Metadaten (`dateiname`, `mime_typ`, `groesse_bytes`, `sha256`, `speicherpfad` UK im Volume `dateien`, `kategorie_id`). Verweis auf mindestens eines von `firma_id`, `projekt_id`, `angebot_id`, `bestellung_id`, `reklamation_id`

**textvorlage** – [A-07] [A-08] [K-19]: `art` (email, textbaustein, nachfass), `name`, `betreff`, `inhalt` mit Platzhaltern, `sprache`
**email_nachricht** – [K-14] [A-07] [A-08] [K-19]: `internet_message_id` UK, `richtung`, `herkunft` (crm/outlook_sync), `absender`, `empfaenger`, `betreff`, `inhalt_text`, `gesendet_am`, `angebot_id`, `tracking_token` UK, `erste_oeffnung_am`, `oeffnungen`
**anruf** – [K-17]: `anlage_ref` UK, `richtung`, `rufnummer`, `benutzer_id`, `beginn`, `dauer_sekunden`, `erkannt_firma_id`, `erkannt_person_id`, `herkunft` (ereignis, waehlen, testanruf; ab 0002, siehe 10.5)
**Sicht v_telefonverzeichnis** – [K-17]: alle Nummern aus `firma`, `beschaeftigung`, `person`
**mailing**, **mailing_empfaenger** – [K-19]: gespeicherter Zielgruppenfilter, Empfänger je Person (UK je Mailing). Ohne `werbung_erlaubt` bzw. nach Widerspruch → `ausgeschlossen`

**verlaufseintrag** – [K-07] [K-10] [K-14] [K-15] [K-17] [K-21] [Z-01]
- `firma_id` und/oder `projekt_id` (mindestens eines) · `person_id` · `art_id` (`verlaufsart`: notiz, telefon, email, besuch, sprachnotiz, import) · `zeitpunkt` · `betreff`, `text` (K-10), `ki_zusammenfassung` (K-15) · `quelle` (manuell, import, outlook, telefonanlage, website, sprachnotiz, mcp; `kunde` ab 0005, `system` ab 0006, 12.16) · `email_nachricht_id`, `anruf_id` · `erfasst_von` (Kürzel → benutzer)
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
**soll_wert** – [W-01] [W-03]: `geschaeftsjahr`, `monat` (Kalendermonat), optional `benutzer_id` oder `team_id`, `betrag`; UK NULLS NOT DISTINCT; ab 0010 CHECK GJ 2000–2098 (15.4)
**bericht** – [W-05]: `art` (monatsbericht), Zeitraum (ab 0010 genau ein Kalendermonat), `inhalt` jsonb, `ki_hinweise` (ab 0010 jsonb `[{text, ek}]`), `ki_status`, `erstellt_von` (ab 0010), `versendet_am`, `empfaenger` (15.8)
**Sichten ab 0010** – [W-01] [W-02]: `v_projekt_kunde` (Kunde eines Projekts), `v_rechnung_zuordnung` (Rechnung → Kunde, Lieferant, Verkäufer-Anteile), 15.3
**tour**, **tour_stopp** – [K-18]: gespeicherte Tour mit Route (jsonb) und Reihenfolge der Firmen

**import_lauf** – [Z-01]: `liste` (Freitext: `liste1_kunden_projekte`, später `liste2_uebersicht`, `liste3_bestellungen`), `dateiname`, `sha256` (UK je Liste: dieselbe Datei nicht zweimal), `status`, `zeilen_gesamt`
**import_zeile** – [Z-01] [Z-02]: `lauf_id`, `zeilennummer` (UK je Lauf), `rohdaten` jsonb, `status` (neu, uebernommen, pruefliste, verworfen), ab 0011 `fingerabdruck` und `wartet_auf` (16.3, 16.5)
**import_zuordnung** – [Z-01]: welche Datensätze aus welcher Zeile entstanden sind (Herkunftsnachweis)
**pruefliste_eintrag** – [Z-02] [K-02] [K-03]: `art` (dublette_firma, dublette_person, dublette_projekt, firma_fehlt, wert_unklar, phase_unklar, kuerzel_unbekannt, pflichtfeld_fehlt), Bezug auf Importzeile und/oder Objekt, `kandidat_*`, `aehnlichkeit`, `vorschlag`, `status`. Jeder andere Status als `offen` verlangt `entschieden_von`. Es gibt keine automatische Zusammenlegung. Ab 0011 `schluessel` (eindeutig, Entscheidung gilt für alle Läufe) und `entscheidung` (16.5)

**aenderungsprotokoll** – [T-06]: `zeitpunkt`, `benutzer_id`, `kanal` (web, api, mcp, job, import, integration, abmeldung, ab 0005 kunde, oder leer; CHECK ab 0002; `api` bestätigt in 14.5), `tabelle`, `datensatz_id`, `aktion`, `alt`/`neu` jsonb
**loeschregel** – [T-06]: `objekt` PK, `frist_monate` (NULL = noch nicht festgelegt), `bezugsdatum`, `aktion` (loeschen/anonymisieren), `aktiv`
**dsgvo_vorgang** – [T-06]: `person_id`, `art` (auskunft, loeschung, berichtigung, widerspruch), `erledigt_am`, `erledigt_von`, `ergebnis`

### 3.3 Import Liste 1 im Datenmodell (nach docs/datenanalyse.md)

Die genauen Regeln, Startwerte und der Ablauf stehen seit Block Z in Abschnitt 16. Bei Abweichungen gilt 16.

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
| textvorlagen.verwalten (A-07, A-08, K-19; ab 0005, Frage 30) | x | – | x | – |
| felder.verwalten (R-03) | offen | offen | offen | offen |

### 4.2 Freigabe-Workflows

| Workflow | Auslöser | Ablage | Wer entscheidet | Ergebnis |
|---|---|---|---|---|
| **Firmenvorschlag** (K-04) | Person ohne `firma.anlegen` legt eine Firma an, oder Lead-Umwandlung, oder K-16-Recherche | `freigabe` typ `firma_anlage`, `daten` = Firmendaten inkl. VIES-Ergebnis | Recht `firma.anlegen` | Freigabe legt `firma` an (mit Prüfung K-02/K-03), `ergebnis_id` gesetzt, Benachrichtigung an den Antragsteller |
| **Mindestmarge** (A-03) | Angebot soll versendet/exportiert werden und liegt unter der Mindestmarge (Regeln 12.4: auch fehlender EK, Option unter Mindestmarge, keine Mindestmarge eingestellt) | `freigabe` typ `mindestmarge`, Bezug `angebot`, `daten.stand` = `angebot_pruefsumme()` | Recht `angebot.marge_freigeben` (GF) | `angebot.status` freigegeben. Die Freigabe gilt nur für diesen Stand (12.5). Ohne gültige Freigabe sperrt die **Datenbank** Versand und Export |
| **Vorschläge aus Sprachnotiz** (K-21) | bestätigter `erfassung_entwurf` mit neuem oder geändertem Ansprechpartner | `freigabe` typ `person_anlage` / `person_aenderung`, `entwurf_id` gesetzt | Recht `person.freigeben` | `person` + `beschaeftigung` angelegt bzw. geändert |
| **KI-Angebot aus PDF** (A-06) | Lieferanten-PDF hochgeladen und ausgelesen | `freigabe` typ `ki_angebot`, `daten` = Positionen mit Faktor, `dokument_id` | Recht `angebot.bearbeiten` **und** `preise.ek_sehen`, Firma des Angebots sichtbar (12.8) | Positionen werden ans Angebot angehängt, Artikel verknüpft oder angelegt (12.9) |

Für Freigaben mit Bezug `angebot` gelten zusätzlich der Zeilenfilter (Firma sichtbar) und der Feldfilter für EK, Faktor und Marge nach R-02 (12.8).
| **Auswahlwert-Vorschlag** (R-03, P-07; ab 0003) | Person ohne `felder.verwalten` tippt einen neuen Wert in eine erweiterbare Liste, z. B. einen neuen Mitbewerber beim Verlust | `freigabe` typ `auswahlwert_anlage`, `daten` = Liste, Bezeichnung, Zielspalte; Bezug `projekt`; je Liste und normalisiertem Namen nur eine offene Freigabe | Recht `felder.verwalten`; hat es niemand, geht der Hinweis an `benutzer.verwalten` | Wert angelegt **oder** vorhandener zugeordnet, Zielspalte in den bezogenen Projekten gesetzt (11.3) |

Notiz, nächster Kontakt und Lead aus einer Sprachnotiz werden nach der Bestätigung durch den Nutzer direkt gespeichert. Nur neue oder geänderte Ansprechpartner gehen in die Freigabe, wie K-21 es verlangt. Eine neue Firma aus einem Tipp wird zunächst ein `lead`.

---

## 5. API-Übersicht (REST, `/api/v1`, OpenAPI)

Alle Listen-Endpunkte haben Filter, Sortierung und Seitenblättern (`?seite=&pro_seite=`). Fehler kommen einheitlich als `{code, meldung, details}`. Dublettenfehler liefern HTTP 409 mit Treffern.

| Ressource | Wichtige Endpunkte | Kennungen |
|---|---|---|
| Anmeldung | `POST /auth/anmelden`, `POST /auth/abmelden`, `GET /auth/ich` (inkl. wirksame Rechte), `POST /auth/token` | R-01, T-08 |
| Benutzer & Rechte | `GET/POST/PATCH /benutzer`, `PUT /benutzer/{id}/rechte`, `GET /rollenvorlagen`, `GET /rechte` | R-01, R-02, R-03 |
| Auswahllisten & Felder | `GET/POST /auswahllisten`, `PATCH /auswahllisten/{code}`, `POST /auswahllisten/{code}/werte`, `PATCH /auswahllisten/{code}/werte/{id}`, `PUT /auswahllisten/{code}/reihenfolge`, `GET/POST /felddefinitionen`, `PATCH/DELETE /felddefinitionen/{id}` (ab Block R, 14.3, 14.4) | P-01, R-03, T-04 |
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
| E-Mail | `GET /emails?firma_id=`, `POST /emails` (aus Vorlage senden), `POST /integrationen/outlook/verbinden`, `GET /t/{token}.gif` (Öffnungspixel, ohne Login, 12.12) | K-14, A-07, A-08 |
| Telefonie | `POST /integrationen/telefon/ereignis`, `GET /telefon/erkennen?nummer=`, `POST /telefon/waehlen` | K-17 |
| Karte & Touren | `GET /karte/firmen?status=` (Fähnchen aktiv/fällig/inaktiv), `POST /touren/vorschlag`, `GET/POST /touren` | K-18 |
| Mailings | `GET/POST/PATCH /mailings`, `GET /mailings/{id}/empfaenger-vorschau`, `POST /mailings/{id}/senden`, `GET /abmelden/{token}` (ohne Login) | K-19 |
| Website | `POST /integrationen/website/anfrage` (HMAC) | K-20 |
| Projekte | `GET/POST/PATCH /projekte`, `PUT /projekte/{id}/beteiligte`, `PUT /projekte/{id}/provisionen`, `PUT /projekte/{id}/faktoren`, `GET /projekte/{id}/nachkalkulation`, `POST /projekte/{id}/ki-bewertung` | P-01–P-11, P-19, A-02 |
| Wiedervorlagen | `GET /wiedervorlagen?benutzer=&faellig_bis=` | P-08 |
| Ausschreibungen, Förderungen | `GET/POST/PATCH /ausschreibungen`, `GET/POST/PATCH /foerderungen` | P-12, P-17 |
| Aufgaben & Termine | `GET/POST/PATCH /aufgaben`, `POST /aufgaben/{id}/erledigt` | P-14, P-15 |
| Referenzliste | `GET /referenzliste?format=pdf\|xlsx` | P-16 |
| Lieferungen, Reklamationen | `GET/POST /bestellungen/{id}/lieferungen`, `GET /lieferungen?firma_id=&projekt_id=` (Auswahl für Reklamationen), `GET/PATCH/DELETE /lieferungen/{id}` (ab Block B, 13.8), `GET/POST/PATCH /reklamationen` | B-02, P-18 |
| Angebote | `GET/POST/PATCH/DELETE /angebote`, `PUT /angebote/{id}/positionen`, `POST /angebote/{id}/faktoren-anwenden`, `GET /angebotspositionen/aehnliche?text=&artikel_id=`, `POST /angebote/{id}/duplizieren` (mit Mengenfaktor), `POST /angebote/{id}/freigabe-anfordern`, `POST /angebote/{id}/versenden`, `POST /angebote/{id}/export` (ab Block A POST statt GET, 12.11), `POST /angebote/{id}/lieferanten-pdf` (statt `/angebote/aus-pdf`, 12.8), `POST /angebote/{id}/nachfass-stoppen` / `-fortsetzen`, `GET/POST /annahme/{token}` (ohne Login) | A-01–A-08 |
| Artikel, Produktgruppen, Exportprofile, Textvorlagen | `GET/POST/PATCH /artikel`, `GET/POST/PATCH /produktgruppen`, `GET/PUT /produktgruppen/{id}/faktoren`, `/lexware-exportprofile`, `/textvorlagen`, `GET /textvorlagen/platzhalter?verwendung=` | A-01, A-02, A-04, A-07 |
| Bestellungen | `GET /bestellungen?gj=&…`, `GET /bestellungen/vergleich?gj=&vergleich=` (Vorjahresvergleich, ersetzt `vorjahr=true`), `GET /bestellungen/{id}`, `POST /bestellungen` (Nummer automatisch, optional `aus_angebot`), `PATCH /bestellungen/{id}`, `POST /bestellungen/{id}/stornieren` (kein DELETE), `GET /angebote/{id}/bestellvorschlag`, `GET /lieferanten?suche=` (Auswahl, 13.6) (ab Block B, 13.7, 13.11) | B-01–B-03, A-01 |
| Rechnungen | `GET/POST/PATCH /rechnungen` | P-10, W-01, W-02 |
| Auswertungen | `GET /auswertungen/ist-soll?gj=`, `/umsatz-marge?gruppe=verkaeufer\|team\|kunde\|konzern\|lieferant\|monat`, `/forecast?gruppe=monat\|verkaeufer\|team\|gesamt`, `/pipeline` (je Phase, ab Block W), `/pipeline-ampel`, `/lead-quellen`, `/verlustgruende`; Export mit `format=csv\|xlsx` (ab Block W, 15.10) | W-01–W-04, K-06, P-09 |
| Soll-Werte, Teams (ab Block W) | `GET/PUT /soll-werte`, `GET/POST/PATCH/DELETE /teams` (15.4, 15.9) | W-01, W-03, R-01 |
| Berichte | `GET /berichte`, `GET /berichte/{id}`, `POST /berichte/monatsbericht` (manuell auslösen), `POST /berichte/{id}/versenden` (ab Block W, 15.8) | W-05 |
| Veranstaltungen | `GET/POST/PATCH/DELETE /veranstaltungen`, `POST/PATCH/DELETE /veranstaltungen/{id}/teilnehmer[/{teilnehmer_id}]` (ab Block Z, 16.6; ersetzt `PUT …/teilnehmer`), Filter `veranstaltung_id` an `/leads` und `/projekte` | Z-04 |
| Import & Prüfliste | `GET /importe/listen`, `POST /importe` (Datei, Liste, Probelauf), `GET /importe`, `GET /importe/{id}`, `GET /pruefliste?status=offen`, `POST /pruefliste/{id}/entscheiden`, `POST /pruefliste/{id}/oeffnen` (ab Block Z, 16.1–16.5) | Z-01, Z-02 |
| DSGVO & Protokoll | `GET /personen/{id}/auskunft` (JSON + Druckansicht), `GET /personen/{id}/anonymisieren/vorschau`, `POST /personen/{id}/anonymisieren` (statt `/loeschen`; inkl. Protokoll), `GET/PATCH /loeschregeln`, `GET /dsgvo-vorgaenge`, `GET /protokoll?objekt=&objekt_id=&tabelle=&datensatz_id=&benutzer_id=&kanal=&von=&bis=` (ab Block R, 14.6, 14.11) | T-06, R-02 |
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
| `angebote_suchen(firma, status)` (ab Block A) | lesen | `GET /angebote` | T-08, A-01, R-02 |
| `angebot_lesen(angebot_id)` (ab Block A) | lesen, EK-Felder nur mit `preise.ek_sehen` | `GET /angebote/{id}` | T-08, A-03, R-02 |
| `bestellungen_suchen(text, firma_id, projekt_id, gj, lieferstatus)` (ab Block B) | lesen | `GET /bestellungen` | T-08, B-01, B-03, R-02 |
| `bestellung_lesen(bestellung_id)` (ab Block B) | lesen, mit Lieferungen und Garantieende; EK nur mit `preise.ek_sehen` | `GET /bestellungen/{id}` | T-08, B-01, B-02, P-18, R-02 |
| `bestellungen_vergleich(gj, firma_id, verkaeufer_id)` (ab Block B) | lesen | `GET /bestellungen/vergleich` | T-08, B-03, R-02 |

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
| Konzern-Detail (`/konzerne/:id`) | Gesellschaften des Konzerns (nur sichtbare, R-02); Kachel „Konzernumsatz“ je Geschäftsjahr mit Gesellschaften, nur über sichtbare Gesellschaften (ab Block W, 15.5) | K-06, W-02 |
| Projektliste / Pipeline | Liste und Kanban nach Phase, Filter Verkäufer | P-03, W-03 |
| Projekt-Detail | Beteiligte mit Rollen, Phase, Vertriebsweg, Forecast (gewichteter Umsatz und erwartete Marge getrennt, KI-Schätzung daneben), Verlust, Wiedervorlage, Provisionen, Faktoren, Nachkalkulation, Ausschreibung, Förderungen, Energie/CO₂, Dokumente, Aufgaben, Reklamationen | P-01–P-19 |
| Meine Wiedervorlagen & Aufgaben | tägliche Liste je Verkäufer, Termine | P-08, P-14, P-15 |
| Angebot-Editor | Positionen, Faktor je Produktgruppe/Vertriebsweg, ähnliche frühere Positionen mit Preis, Marge und Mindestmarge-Hinweis (Faktor, EK, Marge nur mit `preise.ek_sehen`, 12.10), Duplizieren mit Stückzahl, PDF-Import, Textbausteine, Export Lexware, Versand, Nachfass-Status | A-01–A-08 |
| Annahmeseite (`/annahme/:token`, öffentlich, ohne Anmeldung, ab Block A) | Angebot mit Positionen und VK (ohne EK), Summe netto, Gültigkeit, „Angebot annehmen“ mit Name und Bemerkung | A-08, T-01 |
| Bestellliste | Nummer, Kunde, Lieferant, Konditionen, Datum, EK, VK, Verkäufer; Filter Geschäftsjahr + Vorjahr; Lieferungen (Details ab Block B in 13.13: Vergleichskacheln, Bestellung-Detail, Reiter in Firma- und Projekt-Detail, Lieferung in der Reklamation) | B-01–B-03, P-18 |
| Karte & Tour | Fähnchen aktiv / Besuch fällig / inaktiv, Tour zusammenstellen, Routenvorschlag | K-18 |
| Leads-Eingang | Website-Anfragen, Tipps, Messe-Kontakte; zuordnen oder umwandeln | K-20, K-21, K-12 |
| Freigaben | offene Firmen-, Personen-, Margen- und KI-Freigaben | K-04, K-21, A-03, A-06 |
| Mailings | Zielgruppe filtern, Vorschau, senden | K-19 |
| Auswertungen / Dashboard | Ist-Soll, Umsatz/Marge, Forecast, Pipeline-Ampel, Lead-Quellen, Verlustgründe, Referenzliste | W-01–W-04, P-09, P-16 |
| Berichte | Monatsberichte | W-05 |
| Veranstaltungen | Messen mit Teilnehmern | Z-04 |
| Verwaltung | Übersicht mit Kacheln je Recht (14.5): Benutzer und Rechte, Rollenvorlagen (lesend), Auswahllisten, eigene Felder, Einstellungen, Faktoren, Soll-Werte (`/verwaltung/soll-werte`), Teams (`/verwaltung/teams`, ab Block W), Exportprofile, Textvorlagen, Datenschutz (Löschfristen, DSGVO-Vorgänge), Protokoll | R-01–R-03, A-01, A-02, A-07, T-06 |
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
| **K-06** | konzern, firma.konzern_id, v_rechnung_zuordnung (ab 0010) | /konzerne, /auswertungen/umsatz-marge?gruppe=konzern\|kunde&konzern_id= | Konzerne, Konzern-Detail (Kachel Konzernumsatz) | – |
| **K-07** | beschaeftigung (von/bis), verlaufseintrag.firma_id | POST /personen/{id}/firmenwechsel | Person-Detail | – |
| **K-08** | firma.status_id, firma.naechster_kontakt (NOT NULL) | PATCH /firmen/{id} | Firma-Detail, Heute anrufen | – |
| **K-09** | v_heute_anrufen, auswahlwert.sortierung | GET /heute-anrufen | Heute anrufen | MCP faellige_kunden |
| **K-10** | verlaufseintrag | /verlauf, /firmen/{id}/verlauf | Firma-Detail Verlauf | – |
| **K-11** | firma.klassifizierung_id | /firmen | Firma-Detail, Filter | – |
| **K-12** | firma.lead_quelle_id, projekt.lead_quelle_id, lead.quelle_id | /firmen, /projekte, /leads | Firma, Projekt, Leads | – |
| **K-13** | dokument.firma_id | /dokumente | Firma-Detail Dokumente | Backup Volume |
| **K-14** | email_nachricht, verlaufseintrag.email_nachricht_id (auch Nachfass-Mails, `quelle = 'system'` ab 0006, 12.16), beschaeftigung.email, benutzer_verbindung | /emails, /integrationen/outlook/verbinden | Firma-Detail Verlauf | Outlook-Abgleich, Nachfass-Job |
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
| **P-09** | v_pipeline_ampel (ab 0003 mit anzahl_pipeline, volumen_pipeline_gewichtet), einstellung ampel_rot_ab_ueberfaellig | GET /auswertungen/pipeline-ampel (ab Block W mit Sichtbarkeitsfilter R-02, 15.2) | Dashboard | – |
| **P-10** | rechnung, v_nachkalkulation, v_nachkalkulation_verkaeufer (ab 0003 mit Rückfall auf den Verantwortlichen), recht rechnung.bearbeiten | GET /projekte/{id}/nachkalkulation, /rechnungen | Projekt-Detail | – |
| **P-11** | projekt_provision (Summe 100 %, Constraint-Trigger), recht provision.bearbeiten | PUT /projekte/{id}/provisionen | Projekt-Detail | – |
| **P-12** | ausschreibung, benachrichtigung | /ausschreibungen | Projekt-Detail | Fristen-Job |
| **P-13** | dokument.projekt_id, auswahlwert (dokumentkategorie) | /dokumente | Projekt-Detail Dokumente | Backup Volume |
| **P-14** | aufgabe | /aufgaben | Meine Aufgaben, Firma/Projekt | – |
| **P-15** | aufgabe.outlook_*, benutzer_verbindung | /integrationen/outlook/verbinden | Meine Aufgaben | Kalender-Abgleich |
| **P-16** | projekt.verbrauch_*, einsparung_* (generiert), als_referenz_freigegeben | GET /referenzliste | Projekt-Detail, Auswertungen | – |
| **P-17** | foerderung | /foerderungen | Projekt-Detail | Fristen-Job |
| **P-18** | lieferung.garantie_monate, lieferung.garantie_bis (generiert ab 0007), reklamation (lieferung_id, CHECK reklamation_lieferung_ck ab 0007), einstellung garantie_monate_standard/garantie_erinnerung_tage | /reklamationen, /bestellungen/{id}/lieferungen, /lieferungen | Projekt-Detail, Bestellung-Detail, Reklamation (Auswahl Lieferung) | Garantie-Job. Reklamationen/Garantiefälle aus Block P, Garantieablauf je Lieferung und Auswahl der Lieferung mit Block B (13.9). `ABNAHME.md` erst nach Block B |
| **P-19** | projekt.ki_wahrscheinlichkeit_pct, ki_begruendung | POST /projekte/{id}/ki-bewertung | Projekt-Detail | nächtlicher KI-Job |
| **A-01** | lexware_exportprofil (Beispielprofil ab 0005), lexware_export, angebot.lexware_nummer, angebot.nummer (Trigger A-JJJJ-NNN ab 0005), angebot.exportiert_am + Sperre (angebot_regeln_trg, angebot_position_regeln_trg) | POST /angebote/{id}/export, /lexware-exportprofile | Angebot-Editor, Verwaltung | Lexware-Export (12.11) |
| **A-02** | produktgruppe, aufschlagsfaktor, projekt_faktor, angebot_position.faktor/faktor_quelle (ab 0005), CHECK angebot_position_faktor_ck | /produktgruppen, /produktgruppen/{id}/faktoren, /projekte/{id}/faktoren, POST /angebote/{id}/faktoren-anwenden | Angebot-Editor, Verwaltung, Projekt-Detail | – |
| **A-03** | einstellung mindestmarge_pct, v_angebot_kalkulation, angebot_pruefsumme(), angebot_marge_ok(), freigabe (mindestmarge, daten.stand), angebot.status + angebot_regeln_trg | POST /angebote/{id}/freigabe-anfordern, /versenden, /export, /freigaben | Angebot-Editor, Freigaben | – |
| **A-04** | artikel (eindeutige Teilindizes ab 0005), angebot_position (Trigramm auf text) | GET /angebotspositionen/aehnliche, /artikel | Angebot-Editor | – |
| **A-05** | angebot.vorlage_angebot_id | POST /angebote/{id}/duplizieren | Angebot-Editor | – |
| **A-06** | dokument (lieferanten_pdf), freigabe (ki_angebot), artikel | POST /angebote/{id}/lieferanten-pdf, /freigaben/{id}/entscheiden | Angebot-Editor, Freigaben | KI-Adapter pdf_auslesen, texte_glaetten (12.13), produktgruppe_vorschlagen (12.16) |
| **A-07** | textvorlage (ist_standard ab 0005), angebot.einleitung/schlusstext, recht textvorlagen.verwalten | /textvorlagen, /textvorlagen/platzhalter, POST /angebote/{id}/versenden, POST /emails | Angebot-Editor, Verwaltung | Mail-Adapter (HTML, Anhänge) |
| **A-08** | email_nachricht.tracking_token/oeffnungen, angebot.nachfass_*, angebot.annahme_token/angenommen_*/annahme_bemerkung, einstellung nachfass_tage/angebot_gueltig_tage/angebot_oeffnung_verfolgen, Kanal/Quelle `kunde` | GET /t/{token}.gif, GET/POST /annahme/{token} | Angebot-Editor, öffentliche Annahmeseite | Nachfass-Job |
| **B-01** | bestellung (status, storno_grund ab 0007), nummernkreis, Trigger bestellnummer_vergeben (unveränderlich, Zähler bei Import ab 0007) und bestellung_regeln, v_bestellung_kennzahlen | /bestellungen, POST /bestellungen/{id}/stornieren, GET /angebote/{id}/bestellvorschlag | Bestellliste, Bestellung-Detail, Angebot-Editor, Firma-Detail | MCP bestellungen_suchen, bestellung_lesen |
| **B-02** | bestellung.projekt_id (optional), lieferung.projekt_id (NULL = wie Bestellung), lieferung.ek/vk_netto als Anteil + Constraint-Trigger, v_bestellung_projekt | /bestellungen/{id}/lieferungen, /lieferungen, GET /bestellungen?projekt_id= | Bestellung-Detail, Projekt-Detail | – |
| **B-03** | geschaeftsjahr() und generierte Spalten bestellung/rechnung.geschaeftsjahr, v_bestellung_kennzahlen, `bestellung_dienst.kennzahlen()` | GET /bestellungen?gj=, GET /bestellungen/vergleich | Bestellliste (Vergleichskacheln, Monatsreihe) | MCP bestellungen_vergleich |
| **R-01** | benutzer, rollenvorlage, recht, rollenvorlage_recht, benutzer_recht, v_benutzer_recht | /benutzer, /rollenvorlagen | Verwaltung | Schutz des letzten Admins (Trigger 0008, 14.2) |
| **R-02** | recht firma.lesen_alle, preise.ek_sehen, firma.betreuer_id | alle Endpunkte (Zeilen- und Feldfilter), /protokoll | Verwaltung | Querschnittsprüfung über alle GET und MCP-Werkzeuge (14.7) |
| **R-03** | feld_definition, auswahlliste, auswahlwert, *.zusatzfelder, recht felder.verwalten | /felddefinitionen, /auswahllisten | Verwaltung (Felder, Auswahllisten), Komponente Zusatzfelder | Trigger `zusatzfelder_pruefen` (0008, 14.3) |
| **W-01** | soll_wert, rechnung, bestellung (Geschäftsjahr), einstellung auswertung_ist_basis, v_rechnung_zuordnung (ab 0010) | GET /auswertungen/ist-soll, GET/PUT /soll-werte | Auswertungen, Verwaltung Soll-Werte | – |
| **W-02** | rechnung, bestellung, konzern, projekt_provision, v_rechnung_zuordnung, v_projekt_kunde (ab 0010) | GET /auswertungen/umsatz-marge | Auswertungen, Konzern-Detail | – |
| **W-03** | v_projekt_forecast, team, v_pipeline_ampel | GET /auswertungen/forecast, /pipeline, /pipeline-ampel, /teams | Dashboard, Verwaltung Teams | MCP forecast_lesen |
| **W-04** | firma/projekt/lead lead_quelle, projekt.verlustgrund_id, v_bestellung_projekt | GET /auswertungen/lead-quellen, /verlustgruende | Auswertungen | – |
| **W-05** | bericht (ki_hinweise jsonb ab 0010), recht bericht.empfangen | /berichte, POST /berichte/monatsbericht, /berichte/{id}/versenden | Berichte | Monatsbericht-Job, KI-Adapter bericht_hinweise, Mail-Adapter |
| **Z-01** | import_lauf, import_zeile, import_zuordnung, benutzer.kuerzel | /importe | Import & Prüfliste | `backend/app/importe/` (16.1, kein eigener Befehl) |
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

Startwerte aus Phase 4, Block A für **bestehende** Fragen (gelten, bis Samuel entscheidet; Details in Abschnitt 12):
- **Frage 5 (Angebotsnummer):** Das CRM vergibt eine eigene Nummer `A-JJJJ-NNN` je Geschäftsjahr (aus dem Angebotsdatum), z. B. `A-2627-001`. Die Lexware-Nummer (`AG…`) steht getrennt in `lexware_nummer` und wird nach dem Import in Lexware eingetragen (12.2). Bitte bestätigen, oder soll das CRM keine eigene Nummer zeigen?
- **Frage 6 (Einstellungen):** Mindestmarge **20 %**. Ohne Wert braucht jedes Angebot eine Freigabe, „leer“ heißt also nie „keine Prüfung“ (12.4). Nachfass **7 und 14 Tage** nach dem Versand (zwei Stufen), danach ein Hinweis an den Ersteller „bitte anrufen“ (12.12).

Neue Fragen aus Phase 4, Block A (Startwert vorgegeben, Umsetzung mit Migration 0005):

23. **Gültigkeit eines Angebots (A-08):** Startwert: 30 Tage ab Angebotsdatum, je Angebot änderbar. Nach Ablauf ist keine digitale Annahme mehr möglich, und der Nachfass endet. Passt die Dauer?
24. **Produktgruppen und Faktoren (A-02):** Die Migration legt keine Gruppen und Faktoren an. Die Beispieldaten nutzen Leuchten 1,45/1,30, Lichtsteuerung 1,40/1,25, Zubehör 1,50/1,35 (direkt/über Elektriker), **nur als Beispiel**. Bitte echte Gruppen und Faktoren nennen. Außerdem gilt ein im Projekt angepasster Faktor nur für Angebote mit dem Vertriebsweg des Projekts. Ein Vergleichsangebot über den anderen Weg nimmt den Standard. Passt das?
25. **Optionale Positionen (A-03, A-08):** Startwert: Sie zählen nicht zur Angebotssumme. Jede muss aber für sich die Mindestmarge erreichen, sonst braucht das Angebot eine Freigabe. Der Kunde nimmt online das Angebot als Ganzes an und schreibt Wünsche zu Optionen in eine Bemerkung. Soll der Kunde Optionen online ankreuzen können?
26. **Duplizieren und Überarbeiten (A-05):** Startwert: Ein dupliziertes Angebot bekommt immer eine neue Nummer und verweist auf die Vorlage. Eine Überarbeitung ist ein Duplikat, das alte Angebot wird storniert. Soll eine Überarbeitung stattdessen dieselbe Nummer mit Versionszähler behalten (z. B. `A-2627-001/2`)? Mengen in Stück werden beim Mengenfaktor kaufmännisch auf ganze Stück gerundet (mindestens 1). Passt das?
27. **Angebots-PDF (A-01, A-08):** Startwert: Das CRM erzeugt kein eigenes PDF. Lexware bleibt das System für Belege. Die Mail des CRM enthält den Link zur Annahmeseite und optional das hochgeladene PDF aus Lexware als Anhang. Soll das CRM stattdessen selbst ein Angebots-PDF erzeugen (mit Briefkopf von EcoCan)?
28. **Öffnungsverfolgung (A-08, Datenschutz):** Startwert: an (abschaltbar über `angebot_oeffnung_verfolgen`). Gespeichert werden nur Zeitpunkt der ersten Öffnung und Anzahl, keine IP-Adresse. Ob ein Zählpixel in Geschäftsmails ohne Einwilligung zulässig ist und in die Datenschutzerklärung gehört, sollte rechtlich geprüft werden (wie Frage 9).
29. **Lieferanten-PDF an einen KI-Dienst (A-06, Datenschutz):** Startwert: PDFs gehen nur an einen lokalen KI-Dienst oder den Testadapter. An einen externen Dienst (z. B. Claude) gehen sie nur, wenn `KI_DOKUMENTE_EXTERN=true` gesetzt ist. Die PDFs enthalten Einkaufspreise und Kontaktdaten des Lieferanten. Diese Frage gehört zur offenen KI-Dienst-Frage (STATUS Nr. 8).
30. **Wer pflegt Textvorlagen (A-07):** Startwert: neues Recht `textvorlagen.verwalten` für Geschäftsführung und Innendienst. Lesen und Verwenden dürfen alle mit `angebot.bearbeiten`. Grund: Die Vorlagen steuern auch die automatischen Nachfass-Mails an alle Kunden. Soll auch der Verkauf Vorlagen ändern dürfen?
31. **Lexware-Importformat (A-01):** Das Beispielprofil „Lexware Standard (Annahme)“ ist eine Annahme: CSV, Semikolon, Dezimalkomma, windows-1252, Spalten Pos, Artikelnummer, Bezeichnung, Menge, Einheit, Einzelpreis, Rabatt %, Gesamtpreis, Optional. Bitte die Lexware-Version nennen oder eine Beispiel-Importdatei schicken (offene Frage aus STATUS). Nach dem ersten Export sind die Positionen im CRM gesperrt. Änderungen gehen dann über ein Duplikat. Passt das?
32. **Was eine digitale Annahme auslöst (A-08, P-03):** Startwert: Status „angenommen“, Eintrag im Verlauf und eine Benachrichtigung an Ersteller und Projektverantwortlichen mit dem Knopf „Projekt auf Auftrag setzen“. Die Projektphase wechselt **nicht** automatisch, weil die Phase „Auftrag“ eine Wiedervorlage verlangt (P-08). Soll die Annahme das Projekt automatisch auf „Auftrag“ setzen?

Neue Fragen aus Phase 4, Block B (Startwert vorgegeben, Umsetzung mit Migration 0007; Details in Abschnitt 13):

33. **Firmentyp beim Kunden einer Bestellung (B-01, K-01):** Startwert: Jede Firma kann bestellen. Hat sie weder den Typ „Kunde“ noch einen Partner-Typ (z. B. ein Interessent), ergänzt das CRM den Typ „Kunde“ automatisch und zeigt das an. „Interessent“ bleibt stehen, der Kundenstatus ändert sich nicht. Ein Elektriker (Partner) bleibt Partner, auch wenn über ihn bestellt wird. Soll „Interessent“ bei der ersten Bestellung entfernt werden? Soll der Kundenstatus sich ändern? Lieferanten müssen dagegen schon als Lieferant gekennzeichnet sein (13.6).
34. **Vorjahresvergleich der Bestellungen (B-03):** Startwert: Im laufenden Geschäftsjahr wird der gleiche Zeitraum verglichen (1.7. bis heute gegen 1.7. bis zum selben Tag im Vorjahr), bei abgeschlossenen Jahren das ganze Jahr. Gezeigt werden Anzahl, Summe VK, Summe EK und Marge (€ und %), dazu eine Monatsreihe Juli bis Juni. Grundlage ist das Bestelldatum, stornierte Bestellungen zählen nicht (13.7). Passt das, oder soll immer das ganze Vorjahr daneben stehen?
35. **Garantiebeginn (P-18):** Startwert: Die Garantie läuft ab dem Lieferdatum, in Monaten (Standard 24), das Ende rechnet das System. Beginnt sie bei euch ab Inbetriebnahme oder Abnahme, braucht jede Lieferung ein zweites Datum (13.9). Ab wann läuft sie?
36. **Excel-Bestellliste (Liste 3, B-01, Z-01):** Hat die Bestellliste schon Nummern im Format `B-2627-001`? Dann übernimmt der Import sie unverändert, und das CRM zählt danach weiter. Bei einem anderen Format wird beim Import entschieden: alte Nummer als eigenes Feld neben einer neuen CRM-Nummer, oder das alte Format zulassen (13.5). Und: Soll die Lexware-Auftragsnummer an der Bestellung stehen? Das ginge als eigenes Feld ohne Programmänderung (13.11).
37. **Pflichtangaben und Storno (B-01, B-02):** Startwert: Pflicht sind Kunde, Lieferant, Datum, Verkäufer und VK. Der EK darf zunächst fehlen (dann keine Marge), damit auch Personen ohne Einkaufspreis-Recht Bestellungen erfassen können. Stornieren geht nur, solange nichts geliefert wurde. Fällt der Rest einer teilgelieferten Bestellung weg, wird sie auf „geliefert“ gesetzt und der Betrag auf das Gelieferte korrigiert. Gelöscht werden Bestellungen nie (13.2–13.4). Passt das?

Neue Fragen aus Phase 4, Block R (Startwert vorgegeben, Umsetzung mit Migration 0008 bzw. 0009; Details in Abschnitt 14). Weiter offen und hier nicht neu gestellt: wer `felder.verwalten` bekommt (Frage 17, STATUS Nr. 4), die Zuordnung der Rollenvorlagen (Frage 8) und die Löschfristen (Frage 7).

38. **Rollenvorlagen ändern (R-01):** Startwert: Die Oberfläche zeigt die Vorlagen nur an. Rechte je Person lassen sich dort hinzufügen und entziehen. Die Vorlagen selbst ändern sich nur per Update, nachdem du Frage 8 beantwortet hast. Soll die Geschäftsführung die Vorlagen später selbst in der Oberfläche ändern können (wirkt auf alle Personen der Vorlage auf einmal)?
39. **Wer sieht den Änderungsverlauf (T-06, R-02):** Startwert: Nur wer `protokoll.lesen` hat (Geschäftsführung). Die Gesamtliste verlangt zusätzlich „alle Kunden lesen“. Ein Reiter „Änderungen“ an Firma, Person, Projekt, Angebot, Bestellung und Lead zeigt den Verlauf dieses Datensatzes. Sollen auch Verkauf und Innendienst den Änderungsverlauf der Datensätze sehen, die sie ohnehin sehen dürfen?
40. **Pflicht bei eigenen Feldern (R-03):** Startwert: Ein Pflichtfeld wird nur verlangt, wenn eine Person ein Formular speichert. Website-Anfragen, Sprachnotizen, Import und Freigaben legen Datensätze auch ohne das Feld an. Die Detailseite zeigt dann „Pflichtangabe fehlt“. Sonst ginge z. B. eine Website-Anfrage verloren. Passt das?
41. **Geplante Projektmarge und Einkaufspreise (R-02, P-05, P-06):** Startwert: Die geschätzte Marge % eines Projekts und die erwartete Marge im Forecast sind Schätzungen des Verkäufers, keine Einkaufspreise. Sie bleiben auch für Personen sichtbar, denen „Einkaufspreise sehen“ entzogen ist. Soll R-02 auch diese Planwerte verbergen?
42. **Eigene Felder mit Einkaufspreisen (R-03, R-02):** Startwert: Eigene Felder dürfen keinen Code haben, der mit `ek_`, `marge`, `materialmarge` oder `faktor` beginnt, weil sie sonst für alle sichtbar wären. Eigene Felder für Einkaufspreise gibt es also nicht. Braucht ihr solche Felder (dann ein Schalter „nur mit Einkaufspreis-Recht“ je Feld, kleine Migration)?
43. **DSGVO-Löschung einer Person (T-06):** Startwert: Die Person wird anonymisiert, nicht gelöscht. Name wird „Gelöschte Person“, Kontaktdaten und Notizen werden geleert, Rufnummern und Mail-Adressen der Person werden auch im Änderungsprotokoll geschwärzt. Verweise aus Verlauf, Angeboten und Projekten bleiben. Freitexte (Notizen im Verlauf, Lead-Angaben, Sprachnotiz-Texte) werden **nicht** automatisch durchsucht und geändert: Vor der Anonymisierung zeigt das CRM die Treffer, und ein Mensch wählt aus, was geschwärzt wird. Die Auskunft gibt es als Datei (JSON) und als Druckansicht (PDF über den Browser), kein eigenes PDF-Modul. Passt das?
44. **Aufbewahrungspflicht gegen Löschung (T-06):** Startwert: Angebote, Bestellungen, Rechnungen sowie Betreff und Text von E-Mails bleiben bei einer Löschung unverändert (Geschäftsbriefe, Aufbewahrungspflicht nach UGB/BAO). Nur die Mail-Adresse der Person wird geschwärzt. Das sollte rechtlich geprüft werden (wie Fragen 9 und 28).

Neue Fragen aus Phase 4, Block W (Startwert vorgegeben, Umsetzung mit Migration 0010; Details in Abschnitt 15). Frage 4 bekommt einen Startwert (Nr. 45), Frage 8 (wer den Monatsbericht empfängt) bleibt offen und wird in Nr. 49 präzisiert.

45. **Ist und Umsatz (W-01, W-02; Startwert zu Frage 4):** Das CRM rechnet immer beides: **Auftragseingang** (VK der Bestellungen nach Bestelldatum, ohne Stornos) und **Umsatz laut Rechnungen** (Ausgangsrechnungen nach Rechnungsdatum, Gutschriften negativ), mit Einkaufspreis-Recht auch beide Margen. Eine Einstellung bestimmt, was als „Ist“ gegen das Soll läuft. Startwert: **Auftragseingang**, weil voraussichtlich nur die Bestellliste (Liste 3) beim Import Daten und Vorjahreswerte mitbringt (die Datenanalyse von Liste 3 steht noch aus). Rechnungen entstehen in Lexware und werden im CRM bisher nur von Hand je Projekt erfasst (15.1). Welche Größe soll das Ist sein? Und sollen Rechnungsbeträge künftig aus Lexware ins CRM kommen (Export/Import) oder weiter von Hand?
46. **Soll-Werte (W-01):** Startwert: Soll je Monat für das ganze Unternehmen, je Team und je Verkäufer, jeweils eigene Vorgaben. Das Gesamtziel ist nicht automatisch die Summe der Verkäuferziele, die Summe steht als Hinweis daneben. „Erreichung bis heute“ rechnet das Soll des laufenden Monats anteilig nach Kalendertagen. Passt das?
47. **Wem Umsatz zugerechnet wird (W-02, P-11):** Startwert: Bestellungen zählen zu 100 % beim Verkäufer der Bestellung. Rechnungen werden wie die Nachkalkulation nach der Provisionsaufteilung des Projekts verteilt, ohne Aufteilung beim Verantwortlichen. Forecast und Pipeline zählen beim Verantwortlichen des Projekts. Partneranteile stehen als eigene Zeile. Soll auch der Auftragseingang nach der Provisionsaufteilung verteilt werden?
48. **Teams (W-03):** Startwert: Teams legt an, wer Benutzer verwaltet (Geschäftsführung). Die Zugehörigkeit steht an der Person. Es gibt keine Team-Historie: Wechselt jemand das Team, zählen auch seine früheren Zahlen zum neuen Team. Gibt es bei euch Teams, und braucht ihr die Historie?
49. **Monatsbericht (W-05):** Startwert: Am 1. jedes Monats um 06:30 geht der Bericht über den Vormonat an alle aktiven Personen mit dem Recht „Monatsbericht empfangen“, die zusätzlich alle Kunden und alle Auswertungen sehen dürfen (der Bericht nennt Kunden und Summen über alle Firmen). Ohne „Einkaufspreise sehen“ fehlen Margen und Margen-Hinweise. Die „Verkaufsleitung“ bekommt das Recht je Person. An die KI gehen nur Beträge und Verkäufer-Kürzel, keine Firmen- oder Personennamen. Wer genau soll den Bericht bekommen, und passt der Zeitpunkt?
50. **Lead-Quellen (W-04):** Startwert: Als „gewonnen“ gelten Projekte in den Phasen Auftrag, Lieferung und Abgeschlossen. Ausgewertet werden die im Zeitraum angelegten Projekte und eingegangenen Leads (mit ihrem heutigen Stand). Umsatz je Quelle zählt nur über Projekte, nicht über die Quelle der Firma. Passt das?
51. **Löschen bei Monatsberichten und Einzelunternehmern (T-06, W-05; ergänzt Fragen 7 und 44):** (a) Nach wie vielen Monaten sollen Monatsberichte gelöscht werden? Sie enthalten Umsätze je Verkäufer. Startwert: keine Frist, es wird nichts gelöscht. (b) Trägt eine Firma den Namen einer Person (Einzelunternehmen), bleibt der Firmenname beim Anonymisieren der Person stehen, auch im Bericht und im Änderungsprotokoll. Soll man ihn mitschwärzen können, und ab wann erlaubt das die Aufbewahrungspflicht? Startwert: Er bleibt. Bitte rechtlich prüfen.
52. **Kundennamen in der Berichts-Mail (W-05, T-06):** Die Mail nennt die Top 5 Kunden. Verschickte Mails kann das CRM nicht mehr ändern oder löschen. Startwert: Die Namen bleiben in der Mail. Oder sollen sie nur im CRM hinter dem Link stehen?
53. **Monatsbericht nachholen (W-05):** Startwert: War der Server am 1. aus, wird der Bericht bis zum 7. automatisch nachgeholt, danach nur von Hand. Schlägt der Versand fehl oder wurde der Bericht von Hand erstellt, versendet das CRM nicht von selbst nach. Passt das?
54. **Marge laut Rechnungen (W-02, W-05, P-10):** Startwert: Eine Kundenrechnung zählt für die Marge, sobald im Zeitraum mindestens eine Lieferantenrechnung zum selben Projekt oder zur selben Bestellung erfasst ist, und umgekehrt. Ob noch Rechnungen fehlen, erkennt das CRM nicht, die Marge ist dann falsch. Genügt das, oder soll man ein Projekt als „Rechnungen vollständig“ kennzeichnen?

Neue Fragen aus Block Z (Startwert vorgegeben, Umsetzung mit Migration 0011; Details in Abschnitt 16). Weiter offen und für den Import nötig: Datenanalyse-Fragen 2–5, 7 und 8. Frage 14 bekommt mit Nr. 57–58 Startwerte.

55. **Original-Excel von Liste 1 (Z-01):** Startwert: Der Import der jsonl ist nur eine Probe in einer eigenen Datenbank. Der Echtimport beginnt leer mit den drei Original-Excel-Dateien, weil sich jsonl- und Excel-Zeilen nicht zuverlässig als gleich erkennen lassen. Kannst du die Original-Excel mit Kopfzeile bereitstellen, oder soll die jsonl endgültig gelten (dann bleiben 32 von 51 Zeilen einzeln zu klären)?
56. **Wann ist es sicher dieselbe Firma (Z-02)?** Startwert: gleiche UID oder Firmenbuchnummer, oder wörtlich gleicher Name ohne widersprechende PLZ. Alles andere entscheidet ein Mensch, auch wenn nur „GmbH“ fehlt. Passt das?
57. **Neue Firmen aus dem Import (K-08, Z-01, T-06):** (a) Startwert: nächster Kontakt = Importdatum + 14 Tage, Kundenstatus aus der Projektphase, sonst „Kontakt halten“, kein Firmentyp. Dann stehen alle neuen Firmen am selben Tag in „Heute anrufen“. Soll das Datum verteilt werden? (b) Wie lange sollen die Rohdaten der Excel-Zeilen als Herkunftsnachweis bleiben? Startwert: keine Frist.
58. **Projekte aus Liste 1 (P-03, P-08):** Startwert: Name „Projekt <Nummer>“, Wiedervorlage = Importdatum + 14 Tage (das alte Datum steht in der Notiz), Phase und Verantwortlichen legst du je Projekt auf der Prüfliste fest. Die Einträge sind von 2021: Sollen sie als offene Projekte ins CRM oder als abgeschlossen gelten?
59. **Nächste Schritte aus Liste 1 (P-14):** Startwert: Aufgabe ohne Fälligkeit beim zuständigen Mitarbeiter. Ist keiner bekannt, steht der Schritt nur im Verlauf. Die Datenanalyse hatte dafür die Prüfliste vorgesehen. Reicht das so?
60. **Wer importiert (R-01):** Startwert: Innendienst laut Vorlage. Die Geschäftsführung braucht dafür „Importe ausführen“ und „Firmen anlegen“ je Person dazu. Wer soll importieren und die Prüfliste entscheiden?
61. **Veranstaltungen (Z-04):** Startwert: Pflegen darf, wer Firmen bearbeiten darf, also nicht die externe Akquise. Kein Export der Teilnehmerliste und keine Einladungen per Mail. Braucht ihr eine Liste zum Ausdrucken oder als Excel?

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
| `kunde` | Der Kunde über die öffentliche Annahmeseite (A-08, ab 0005) |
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
- **Vormerkung für Block B (keine Änderung in 0003):** `lieferung.garantie_bis` steht neben `lieferdatum` und `garantie_monate`. Das ist dieselbe Information zweimal (3.1). Mit Block B wird `garantie_bis` eine generierte Spalte `(lieferdatum + make_interval(months => garantie_monate))::date`, oder `garantie_monate` entfällt. Das entscheidet der architekt vor Block B. **Entschieden (13.9):** `garantie_bis` wird generiert, `garantie_monate` bleibt und wird NOT NULL.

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
- **Zuordnung zum Projekt:** `rechnung.projekt_id` ist die einzige Zuordnung für P-10. Die Zuordnung über `bestellung_id`, `bestellung.projekt_id` und Teillieferungen klärt der architekt mit Block B. 0003 ändert `v_nachkalkulation` nicht. **Geklärt (13.11):** `rechnung.projekt_id` bleibt die einzige Zuordnung; mit `bestellung_id` wird das Projekt der Bestellung nur vorgeschlagen.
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

---

## 12. Nachträge Phase 4 (Block A)

Agent: architekt · Stand 22.12.2026 · Anlass: Start von Block A (A-01 bis A-08).
Grundsatz: Die Angebotstabellen aus 0001 bleiben. Es gibt **keine neue Tabelle**, der Pflicht-Test zur Trigger-Abdeckung (10.1) ist also nicht betroffen. Alle Änderungen kommen als **Revision 0005** (`backend/alembic/versions/0005_block_a.py`), geschrieben vom backend-Agenten nach der Vorgabe in 12.14. Die Endpunkte stehen in `backend/API-VERTRAG.md`, Abschnitt „# Block A“. Jeder Startwert gilt, bis Samuel entscheidet (Fragen in Abschnitt 9: Startwerte zu Frage 5 und 6, neue Fragen 23–32).

**Wichtigste Regel des Blocks:** Mindestmarge, Freigabe-Stand, Sperren nach Versand/Export und die Statusübergänge prüft die **Datenbank** (Trigger und SQL-Funktionen aus 0005). Die API prüft dasselbe vorher, um gute Fehlermeldungen zu liefern. So gilt jede Regel auch für MCP, Worker, Import und Wartung, und es gibt nur **eine** Umsetzung der Margenformel.

### 12.1 Lesen, Rechte, Verwaltungsbereiche [R-01] [R-02] [A-01] [A-02] [A-07]

**Kein `angebot.lesen`.** Es gibt kein eigenes Leserecht (geprüft in `schema.sql`, Abschnitt 20). Wie bei Projekten (11.9) gilt: **Angebote sieht, wer die Firma des Angebots sieht** (`firma_sichtbar`, R-02). Ein zweites Leserecht wäre eine zweite Regel für dieselbe Sache.

| Bereich | Lesen | Schreiben |
|---|---|---|
| Angebote, Positionen, Duplizieren, Versand, Export, PDF-Import | sichtbare Firma | `angebot.bearbeiten` (PDF-Import und KI-Freigabe zusätzlich `preise.ek_sehen`, 12.8) |
| Mindestmarge-Freigabe entscheiden | – | `angebot.marge_freigeben` (Startwert: GF) |
| Produktgruppen (Name, Code) | angemeldet | `einstellungen.verwalten` |
| Standardfaktoren `aufschlagsfaktor` | `preise.ek_sehen` | `einstellungen.verwalten` **und** `preise.ek_sehen` |
| Projektfaktoren `projekt_faktor` (A-02 „im Projekt anpassbar“) | Projekt sichtbar; Faktor nur mit `preise.ek_sehen` | `projekt.bearbeiten` **und** `preise.ek_sehen` |
| Artikelstamm | `angebot.bearbeiten`; `ek_listenpreis` nur mit `preise.ek_sehen` | `angebot.bearbeiten` (`ek_listenpreis` nur mit `preise.ek_sehen`) |
| Lexware-Exportprofile | `angebot.bearbeiten` | `einstellungen.verwalten` (die Bezeichnung des Rechts nennt Exportprofile schon) |
| Textvorlagen und Textbausteine | `angebot.bearbeiten` **oder** `mailing.versenden` **oder** `textvorlagen.verwalten` | **neu: `textvorlagen.verwalten`** (Startwert GF und Innendienst, Frage 30) |
| Einstellungen `mindestmarge_pct`, `nachfass_tage`, `angebot_gueltig_tage`, `angebot_oeffnung_verfolgen` | angemeldet | `einstellungen.verwalten` |

**Verwaltung in der Oberfläche** (wie Block P `/verwaltung/einstellungen`): „Produktgruppen und Faktoren“ und „Lexware-Exportprofile“ erscheinen mit `einstellungen.verwalten`. „Textvorlagen“ erscheint mit `textvorlagen.verwalten`. Die Projektfaktoren stehen im Projekt-Detail (Reiter „Faktoren“), sichtbar nur mit `preise.ek_sehen`.

**Warum `textvorlagen.verwalten` neu ist:** Heute schreibt `POST /textvorlagen` mit `mailing.versenden`. Ab Block A steuern Vorlagen auch die automatischen Nachfass-Mails an alle Kunden (A-08). Das ist eine andere Verantwortung als ein Mailing zu versenden. 0005 vergibt das neue Recht an alle Rollenvorlagen und Personen, die heute `mailing.versenden` haben. Es geht also niemandem ein Recht verloren. `mailing.versenden` allein erlaubt danach nur noch das Lesen von Vorlagen.

### 12.2 Angebotsnummer [A-01] [A-05] [Z-01] – Frage 5, Startwert

**Entscheidung:** Neue Angebote bekommen **`A-JJJJ-NNN`** je Geschäftsjahr, z. B. `A-2627-001`, nach demselben Verfahren wie Projekt (11.1) und Bestellung (B-01). `nummernkreis.kreis` erlaubt `angebot` schon seit 0001.

- Trigger `angebotsnummer_vergeben()`, BEFORE INSERT OR UPDATE OF nummer.
- **Geschäftsjahr aus `NEW.datum`**, nicht aus `current_date`. Grund: Ein Angebot hat ein fachliches Datum. Wird ein altes Angebot nachgetragen (z. B. Import Phase 5), verbraucht es keine Nummer des laufenden Jahres. Der DEFAULT `current_date` von `datum` ist im BEFORE-Trigger schon gesetzt.
- Das Format `A-JJJJ-NNN` ist dem System vorbehalten. Eine mitgegebene Nummer in diesem Format scheitert, ebenso jede Änderung von `nummer` (die CRM-Nummer ist unveränderlich).
- `POST /angebote` nimmt keine Nummer an.
- **`lexware_nummer` bleibt getrennt.** Sie ist die Nummer, die Lexware nach dem Import vergibt (z. B. `AG3459`, auch aus Liste 1, Phase 5). Sie wird von Hand eingetragen und ist auch nach Versand und Export änderbar. Der Teilindex `angebot_lexware_uk` verhindert Doppelte.
- Ob der Import (Phase 5) aus `AG…`-Nummern überhaupt `angebot`-Zeilen anlegt, entscheidet Datenanalyse-Frage 5. Falls ja, bekommen sie per Trigger eine `A-…`-Nummer aus ihrem Datum und `lexware_nummer = 'AG…'`.

### 12.3 Aufschlagsfaktor [A-02] – Frage 24, Startwert

**Reihenfolge beim Ermitteln des Faktors einer Position** (in `app/angebot_dienst.py`, nur an dieser Stelle):

1. **Faktor an der Position**, wenn jemand ihn ausdrücklich eingibt (`faktor_quelle = 'manuell'`).
2. **`projekt_faktor(angebot.projekt_id, position.produktgruppe_id)`**, aber nur, wenn das Angebot ein Projekt hat **und** `angebot.vertriebsweg_id = projekt.vertriebsweg_id` gilt oder das Projekt keinen Vertriebsweg hat (`faktor_quelle = 'projekt'`).
3. **`aufschlagsfaktor(position.produktgruppe_id, angebot.vertriebsweg_id)`** (`faktor_quelle = 'standard'`).
4. **Kein Faktor.** Es gibt **keinen** stillen Rückfall auf 1,0. Die Position braucht dann einen VK, der direkt eingegeben wird (`faktor` und `faktor_quelle` bleiben NULL). Fehlt auch der VK, lehnt die API die Position ab (422 `preis_fehlt`, mit `pos_nr` und Grund `ohne_produktgruppe` bzw. `faktor_fehlt`). Der Editor zeigt an der Position „Kein Faktor hinterlegt“ und bei `einstellungen.verwalten` einen Link in die Verwaltung.

- **Ohne Produktgruppe** greift nur Stufe 1 oder ein direkt eingegebener VK. Die Gruppe kommt aus dem Artikel (`artikel.produktgruppe_id`), wenn die Position einen hat, sonst aus der Eingabe.
- **Warum Stufe 2 den Vertriebsweg vergleicht:** `projekt_faktor` hat keinen Vertriebsweg. In einem Projekt kann es ein Angebot an den Elektriker und ein direktes Angebot geben (P-04). Würde der Projektfaktor für beide gelten, wäre die Unterscheidung „direkt höher, über Elektriker niedriger“ aus A-02 aufgehoben. Der Projektfaktor gilt daher für den Vertriebsweg des Projekts. Dafür braucht es keine neue Spalte.
- **`angebot.vertriebsweg_id` ist keine Doppelung von `projekt.vertriebsweg_id` (3.1):** Es ist der Vertriebsweg **dieses** Angebots (Empfänger: Endkunde oder Elektriker). `POST /angebote` übernimmt den Vertriebsweg des Projekts als Vorschlag. Er darf abweichen, z. B. für ein Vergleichsangebot. Ohne Projekt ist die Angabe Pflicht.
- **Einheitliche Rechnung:** `vk_einzel = round(ek_einzel × faktor, 2)`. Das sichert ein neuer CHECK `angebot_position_faktor_ck`. Ein Faktor ohne EK ist nicht möglich. Wer den VK von Hand überschreibt (z. B. auf einen runden Preis), macht die Position zu „VK direkt“ (`faktor` NULL). Der tatsächliche Aufschlag `vk_einzel / ek_einzel` wird dann nur angezeigt, nicht gespeichert. So steht der Preis nur einmal da, und die Spalte `faktor` bedeutet immer „mit diesem Faktor gerechnet“.
- **Neue Spalte `angebot_position.faktor_quelle`** (`standard`, `projekt`, `manuell`, NULL bei „VK direkt“). Sie ist kein abgeleiteter Wert, denn der Standard kann sich später ändern.
- **Änderungen an Faktoren wirken nicht rückwirkend.** Ein versendetes Angebot darf sich nicht verändern. Für Angebote, die noch bearbeitbar sind (12.6), gibt es `POST /angebote/{id}/faktoren-anwenden`. Es rechnet alle Positionen mit `faktor_quelle IN ('standard', 'projekt')` nach der Reihenfolge oben neu. Manuelle Faktoren und direkte VK bleiben.
- **Startfaktoren:** In der **Migration gibt es keine Produktgruppen und keine Faktoren.** Das ist Fachwissen von EcoCan (wie der CO₂-Faktor, 11.2). Die **Beispieldaten** (T-03, `seed_test`/Beispieldaten-Skript) legen als Beispiel an: `leuchten` „Leuchten“ (direkt 1,45 / Elektriker 1,30), `lichtsteuerung` „Lichtsteuerung“ (1,40 / 1,25), `zubehoer` „Zubehör“ (1,50 / 1,35). Sie sind als Beispiel gekennzeichnet (Frage 24).

### 12.4 Marge und Mindestmarge [A-03] – Frage 6 und 25, Startwert

**Definition** (eine Umsetzung: Sicht `v_angebot_kalkulation` und Funktion `angebot_marge_ok(id)` aus 0005):
- Je Position: `vk_gesamt` (nach Positionsrabatt, schon generiert) und `ek_gesamt`.
- **Pflichtteil** = alle Positionen mit `ist_optional = false`: `vk_netto = Σ vk_gesamt`, `ek_netto = Σ ek_gesamt`, `marge_eur = vk_netto − ek_netto`, `marge_pct = marge_eur / vk_netto × 100`. Bei `vk_netto = 0` ist `marge_pct` NULL (keine Division durch null).
- **Optionale Positionen** zählen **nicht** in die Angebotssumme. Sie werden **einzeln** geprüft: Jede optionale Position mit `vk_gesamt > 0` muss selbst die Mindestmarge erreichen. Eine optionale Position mit `vk_gesamt = 0` und `ek_gesamt > 0` liegt immer darunter.
  - **Warum einzeln:** Die Marge einer Summe ist der mit dem VK gewichtete Durchschnitt der Teilmargen. Erreichen der Pflichtteil und jede Option für sich die Mindestmarge, dann erreicht sie auch **jede** Kombination, die der Kunde später wählt. Eine Prüfung nur „mit allen“ und „ohne alle“ Optionen reicht nicht. Beispiel: Eine Option mit hoher Marge kann eine zweite mit Verlust verdecken.
- **Unter Mindestmarge** (`unter_mindestmarge = true`) ist ein Angebot, wenn **eines** gilt:
  1. `mindestmarge_pct` ist nicht gesetzt oder ungültig (**fail closed**: dann braucht jedes Angebot eine Freigabe);
  2. eine Position (Pflicht oder optional) hat **keinen EK** (`ek_einzel IS NULL`). Eine fehlende Angabe darf die Prüfung nicht umgehen. EK 0 ist eine bewusste Angabe und zählt als 0;
  3. es gibt keine Pflichtposition oder `vk_netto <= 0`;
  4. `marge_pct < mindestmarge_pct`;
  5. eine optionale Position liegt unter der Mindestmarge (siehe oben).
- Die Sicht liefert die Gründe als Liste (`gruende`: `mindestmarge_fehlt`, `ek_fehlt`, `keine_positionen`, `marge_zu_niedrig`, `option_unter_mindestmarge`). Der Editor und die Freigabe zeigen sie an (Texte in `de.json`).
- **Startwert `mindestmarge_pct` = 20** (Frage 6). `PATCH /einstellungen/mindestmarge_pct` mit `null` wird abgelehnt (422 `wert_pflicht`). Erlaubt ist 0 … 100.
- **Kein Angebotsrabatt.** Es gibt nur den Positionsrabatt (`rabatt_pct`). Er steckt schon in `vk_gesamt`.

### 12.5 Freigabe und Bindung an einen Stand [A-03] [T-06]

**Ablauf:**
1. Liegt das Angebot unter der Mindestmarge, sperren Versand und Export (409 `mindestmarge_freigabe_noetig`).
2. `POST /angebote/{id}/freigabe-anfordern` legt eine `freigabe` an (ohne `preise.ek_sehen` immer, auch wenn die Marge reicht, 12.10): Typ `mindestmarge`, `erforderliches_recht = 'angebot.marge_freigeben'`, `bezug_tabelle = 'angebot'`. Dazu kommen `daten = {stand, marge_pct, vk_netto, ek_netto, mindestmarge_pct, gruende, anzahl_ohne_ek}`. `angebot.status` wird `freigabe_noetig`. Alle Personen mit dem Recht bekommen eine Benachrichtigung (`freigabe_offen`).
3. Die Geschäftsführung gibt frei: `angebot.status = freigegeben`. Oder sie lehnt ab: `angebot.status = entwurf`, mit Kommentar an den Antragsteller.

**Bindung an den Stand:** `stand` ist die Prüfsumme aus der SQL-Funktion **`angebot_pruefsumme(angebot_id)`** (0005).
- Sie ist SHA-256 über alle Positionen in `pos_nr`-Reihenfolge, mit `artikel_id`, `produktgruppe_id`, `text`, `menge`, `einheit`, `ek_einzel`, `faktor`, `vk_einzel`, `rabatt_pct` und `ist_optional`. Dazu kommen `firma_id` und `vertriebsweg_id` des Angebots.
- Jeder Wert geht mit `format('%L')` ein. So ist NULL vom leeren Text unterscheidbar.
- **Gültig** ist eine Freigabe nur, wenn `status = 'freigegeben'` **und** `daten->>'stand' = angebot_pruefsumme(id)` gilt. Das prüft `angebot_marge_ok(id)`: Sie ist `true`, wenn das Angebot nicht unter der Mindestmarge liegt oder eine gültige Freigabe hat.
- Die Funktion läuft in der Datenbank. Damit rechnen API, Export, Worker und MCP gleich.

**Veraltete Freigabe:**
- Jede Änderung an Positionen (INSERT, UPDATE, DELETE, also auch Faktor, Rabatt, Menge und Optional-Merker) und jede Änderung von `firma_id` oder `vertriebsweg_id` löst einen Trigger aus.
  - Er setzt das Angebot aus `freigabe_noetig`/`freigegeben` zurück auf `entwurf`.
  - Er setzt **offene** `mindestmarge`-Freigaben auf `zurueckgezogen`.
- **Entschiedene Freigaben bleiben `freigegeben`.** Der CHECK an `freigabe` verlangt bei `freigegeben` die Entscheidung (`entschieden_von`), und die Entscheidung ist ein Nachweis (T-06). Sie passt nur nicht mehr zum Stand und ist damit wirkungslos.
- Die Oberfläche zeigt „Freigabe vom … gilt nicht mehr (Angebot geändert)“, wenn eine freigegebene Freigabe einen anderen Stand hat.
- Entscheidet die GF über eine offene Freigabe, deren Stand nicht mehr passt, antwortet die API mit 409 `freigabe_veraltet` und setzt sie auf `zurueckgezogen`. (Der Trigger hat das normalerweise schon getan.)
- Höchstens **eine offene** `mindestmarge`-Freigabe je Angebot (Teilindex `freigabe_mindestmarge_offen_uk`).

**Serverseitige Sperre:** Der Trigger `angebot_regeln_trg` (12.6) lehnt den Statuswechsel auf `versendet` und das erste Setzen von `exportiert_am` ab, wenn `angebot_marge_ok(id)` falsch ist. Damit kann kein Weg (MCP, Worker, direkter API-Aufruf) die Freigabe umgehen. Ein MCP-Token darf ohnehin nicht schreiben (403 `mcp_nur_ueber_entwurf`, T-08).

**Selbstfreigabe:** Hat die Person, die das Angebot erstellt, selbst `angebot.marge_freigeben` (z. B. die GF), darf sie selbst freigeben. Die Freigabe bleibt trotzdem als Nachweis bestehen.

### 12.6 Status, Sperren, Übergänge [A-01] [A-03] [A-08]

| von \ nach | entwurf | freigabe_noetig | freigegeben | versendet | angenommen | abgelehnt | storniert |
|---|---|---|---|---|---|---|---|
| entwurf | – | Freigabe anfordern | (nur über Freigabe) | Versand, wenn Marge ok | – | – | ja |
| freigabe_noetig | Ablehnung / Änderung | – | Freigabe der GF | – | – | – | ja |
| freigegeben | Änderung | – | – | Versand | – | – | ja |
| versendet | – | – | – | – | Annahme (Kunde oder von Hand mit Name) | von Hand | ja |
| angenommen, abgelehnt, storniert | Endstatus | | | | | | |

- `entwurf → freigegeben` ohne Freigabe kommt nicht vor. Liegt die Marge über der Mindestmarge, geht der Versand direkt aus `entwurf`.
- **Positionen sind bearbeitbar**, solange `status IN ('entwurf', 'freigabe_noetig', 'freigegeben')` **und** `exportiert_am IS NULL` gilt. Sonst lehnt der Trigger `angebot_position_regeln_trg` jede Änderung ab.
  - Nach dem **Export** ist das Angebot in Lexware. Eine Änderung im CRM würde die beiden Stände auseinanderlaufen lassen.
  - Wer nach Export oder Versand ändern will, dupliziert das Angebot (12.7) und storniert das alte.
- Nach Export oder Versand sind auch `firma_id` und `vertriebsweg_id` gesperrt. Nach dem Versand sind zusätzlich `einleitung` und `schlusstext` gesperrt (der Kunde hat sie gesehen).
- Weiter änderbar bleiben:
  - `lexware_nummer` und `zusatzfelder`;
  - `ansprechpartner_id`, solange nicht versendet;
  - `gueltig_bis`, solange `versendet` (Verlängern); nie vor `datum`.
- `exportiert_am` wird nie zurückgesetzt.
- **`angenommen`** verlangt `angenommen_am` und `angenommen_name` (CHECK). Das gilt auch bei einer Annahme von Hand, z. B. telefonisch: `PATCH status = angenommen` mit `angenommen_name`, nur aus `versendet` und nur bis `gueltig_bis`.
- **`versendet`, `angenommen`, `abgelehnt`** verlangen `annahme_token` und `gueltig_bis` (CHECK). Die API setzt beides beim ersten Versand.
- Verlässt ein Angebot `versendet`, setzt der Trigger `naechstes_nachfassen_am = NULL`. Der Nachfass stoppt also bei angenommen, abgelehnt und storniert (A-08).
- **Löschen** (`DELETE /angebote/{id}`) nur im Status `entwurf`, ohne Export und ohne gesendete Mail. Sonst 409, und der Weg ist `storniert`.
- **Gültigkeit (Frage 23):** `POST /angebote` setzt `gueltig_bis = datum + angebot_gueltig_tage` (Startwert **30**), wenn nichts angegeben ist. Ein Angebot ohne `gueltig_bis` lässt sich nicht versenden. Es gibt also kein „unbegrenzt gültig“ durch NULL.

### 12.7 Duplizieren [A-05] – Frage 26, Startwert

`POST /angebote/{id}/duplizieren` legt ein **neues Angebot mit neuer Nummer** an.
- `version` bleibt 1. `vorlage_angebot_id` zeigt auf die Vorlage. Der Kopf zeigt „dupliziert aus A-…“.
- Die Spalte `version` hat bis zur Antwort auf Frage 26 keine Funktion. Die API gibt sie nur aus.

**Übernommen:**
- `firma_id`, `ansprechpartner_id`, `projekt_id`, `vertriebsweg_id`, `einleitung`, `schlusstext`, `zusatzfelder`;
- alle Positionen mit `artikel_id`, `produktgruppe_id`, `text`, `einheit`, `ek_einzel`, `faktor`, `faktor_quelle`, `vk_einzel`, `rabatt_pct` und `ist_optional`.

**Nicht übernommen:**
- `nummer` (neu), `lexware_nummer`, `status` (immer `entwurf`), `exportiert_am`, `annahme_token`, `angenommen_*`, `annahme_bemerkung`, `nachfass_stufe` (0), `naechstes_nachfassen_am`;
- Freigaben, Mails, Dokumente;
- `datum` (heute) und `gueltig_bis` (neu nach 12.6);
- `ersteller_id` ist die Person, die dupliziert.

**Eingaben:**
- `firma_id` (optional): eine **andere** Firma ist erlaubt, z. B. eine weitere Gesellschaft eines großen Kunden. Die Firma muss sichtbar sein (R-02).
  - Bei anderer Firma werden `ansprechpartner_id` und `projekt_id` geleert, sofern sie nicht mitgegeben werden.
  - Ein mitgegebener Ansprechpartner muss eine Beschäftigung bei der Zielfirma sein (422 `ansprechpartner_falsche_firma`).
- `vertriebsweg` (optional, Code).
- `mengenfaktor` (Zahl > 0, Standard 1): wirkt auf **alle** Positionen.
- `mengen` (optional, `{position_id: menge}`): je Position eine eigene Menge. Diese gewinnt gegen den Mengenfaktor. `0` lässt die Position weg. Die `pos_nr` werden danach lückenlos neu vergeben.
- **Rundung (Startwert):** Bei der Einheit `Stk` wird kaufmännisch auf ganze Stück gerundet, mindestens 1. Bei anderen Einheiten auf 3 Nachkommastellen.
- `preise`:
  - `uebernehmen` (Standard): gleiche Preise wie die Vorlage, das ist der Sinn bei Standardprodukten großer Kunden.
  - `neu_berechnen`: EK aus dem aktuellen `artikel.ek_listenpreis`, wo es einen Artikel gibt, und Faktoren nach 12.3. Das ist nur mit `preise.ek_sehen` erlaubt.

Das Duplikat ist ein Entwurf. Die Mindestmarge wird beim Versand normal geprüft, denn die Freigabe der Vorlage gilt nicht (anderer Stand, andere Id).

### 12.8 KI liest Lieferanten-PDF [A-06] – Frage 29, Startwert

**Ablauf:**
1. `POST /angebote/{id}/lieferanten-pdf` (multipart: `datei`, optional `lieferant_firma_id`).
   - Voraussetzungen: Das Angebot ist bearbeitbar (12.6). Recht `angebot.bearbeiten` **und** `preise.ek_sehen`. Das PDF enthält Einkaufspreise, und wer die Positionen prüft, muss den EK sehen (R-02).
   - Nur PDF: MIME-Typ, Anfang `%PDF` und höchstens 20 MB.
2. Die Datei wird `dokument`: Kategorie `lieferanten_pdf`, `angebot_id`, `firma_id` = Lieferant, falls bekannt. Gleiches `sha256` am selben Angebot ergibt 409 `pdf_vorhanden` mit der offenen Freigabe.
3. Der KI-Adapter liest das PDF aus und glättet die Texte (neue Methoden, 12.13). Ergebnis je Zeile: `artikelnummer`, `hersteller`, `bezeichnung` (roh), `menge`, `einheit`, `ek_einzel`, dazu der erkannte Lieferant (Name, UID).
4. Die API ordnet zu:
   - **Lieferant:** UID → `firma.uid`, sonst Name ähnlich (K-03-Logik). Er wird nur vorgeschlagen und nicht angelegt.
   - **Artikel** (12.9).
   - **Produktgruppe** aus dem Artikel, sonst als **Vorschlag des KI-Adapters** (`produktgruppe_vorschlagen`, 12.16, Hinweis `gruppe_vorgeschlagen`).
   - **Faktor** nach 12.3 und **VK** = EK × Faktor. Zeilen ohne Faktor bekommen den Hinweis `faktor_fehlt` und keinen VK.
5. Eine `freigabe` entsteht: Typ `ki_angebot`, `erforderliches_recht = 'angebot.bearbeiten'`, Bezug `angebot`. `daten` enthält `dokument_id`, `lieferant` (Vorschlag), `adapter`, `hinweise` und `positionen[]`. Jede Position hat `text_original`, `text` (geglättet), `artikelnummer`, `hersteller`, `menge`, `einheit`, `ek_einzel`, `produktgruppe`, `faktor`, `faktor_quelle`, `vk_einzel`, `artikel_id` oder `artikel_kandidaten[]` sowie `artikel_aktion` (Vorschlag: `verknuepfen` / `neu` / `keiner`).
   - Höchstens eine offene Freigabe je Dokument (Teilindex).
6. **Ein Mensch gibt frei:** `POST /freigaben/{id}/entscheiden`. Optional mit `positionen` (korrigierte Liste: Text, Menge, Faktor, VK, Artikel-Aktion, Weglassen).
   - Entscheiden darf, wer `angebot.bearbeiten` **und** `preise.ek_sehen` hat und die Firma des Angebots sieht. Das darf auch die Person sein, die hochgeladen hat: A-06 verlangt einen Menschen, keine zweite Person.
   - Bei Freigabe werden die Positionen **hinten an das Angebot angehängt** (`pos_nr` fortlaufend), mit `faktor_quelle` wie vorgeschlagen bzw. `manuell`, wenn der Faktor geändert wurde.
   - Artikel werden verknüpft oder angelegt (12.9).
   - Danach gilt `ergebnis_tabelle = 'angebot'`, `ergebnis_id` = Angebot.
   - Ist das Angebot inzwischen nicht mehr bearbeitbar, kommt 409 `angebot_gesperrt`, und die Freigabe bleibt offen.
   - Die neuen Positionen setzen über den Trigger eine Mindestmarge-Freigabe zurück (12.5). So soll es sein.
7. Bei Ablehnung bleibt das Dokument am Angebot. Es werden keine Positionen angelegt.

**Wer sieht KI-Freigaben (offene Frage aus Phase 3, STATUS):** Für alle Freigaben mit `bezug_tabelle = 'angebot'` (Typ `mindestmarge` und `ki_angebot`) erweitert die API die Sichtbarkeit aus `routers/freigaben.py` (`_sichtbar`) um zwei Filter:
- **Zeilenfilter R-02:** Nur wenn die Firma des Angebots sichtbar ist. Das gilt auch für die Liste und für `GET /freigaben/{id}` (sonst 404).
- **Feldfilter R-02:** Ohne `preise.ek_sehen` entfernt die API aus `daten` die Felder `ek_*`, `faktor*`, `marge_*`, `mindestmarge_pct`, `gruende`, `anzahl_ohne_ek` und `artikel_kandidaten[].ek_listenpreis`. Eine Regel für alle Stellen: Ohne `preise.ek_sehen` gibt es **nirgends** Margengründe (Kalkulation, Freigabe, Fehlerdetails), siehe 12.10.
- Damit sieht jede Person mit `angebot.bearbeiten` und sichtbarer Firma die KI-Freigaben. Entscheiden darf sie nur mit `preise.ek_sehen`.
- Mindestmarge-Freigaben sehen die Personen mit `angebot.marge_freigeben` und der Antragsteller, beide mit den zwei Filtern.

**Datenschutz:** Ein Lieferanten-PDF enthält Einkaufspreise und oft Namen und Kontaktdaten von Ansprechpartnern des Lieferanten.
- Neue Umgebungsvariable **`KI_DOKUMENTE_EXTERN`** (Standard `false`).
- Ist ein externer KI-Dienst eingestellt (`KI_ADAPTER=anthropic`) und `KI_DOKUMENTE_EXTERN` nicht `true`, antworten `pdf_auslesen` und `texte_glaetten` mit 503 `adapter_nicht_konfiguriert` und dem Hinweis „Lieferanten-PDFs werden nur an einen externen KI-Dienst geschickt, wenn KI_DOKUMENTE_EXTERN=true gesetzt ist (Datenschutz).“
- `test` und `ollama` (lokal) sind nicht betroffen.
- Der Hinweis steht in `ABNAHME.md` und im Handbuch.
- Diese Frage gehört zur offenen KI-Dienst-Frage (STATUS Nr. 8, Frage 29).
- Das Protokoll der Adapter-Aufrufe enthält keine Inhalte (Abschnitt 2).

### 12.9 Artikelstamm ohne Doppeleinträge [A-04] [A-06]

**Lücken in 0001:** `UNIQUE (lieferant_firma_id, artikelnummer)` greift nicht, wenn eine der beiden Spalten NULL ist. Außerdem unterscheidet sie Groß- und Kleinschreibung.

**0005:**
- Neuer CHECK `artikel_nummer_ck`: `artikelnummer` ist NULL oder ohne führende/folgende Leerzeichen und nicht leer. Die API normalisiert vorher: Leerzeichen am Rand entfernen, leere Eingabe wird NULL.
- Die alte Bedingung `UNIQUE (lieferant_firma_id, artikelnummer)` entfällt. Neu sind drei eindeutige Teilindizes:
  - `artikel_nummer_uk`: `(lieferant_firma_id, upper(artikelnummer))` mit Lieferant und Nummer;
  - `artikel_nummer_ohne_lieferant_uk`: `(upper(artikelnummer))` ohne Lieferant;
  - `artikel_ohne_nummer_uk`: `(coalesce(lieferant_firma_id, 0), lower(btrim(bezeichnung)))` ohne Nummer.
- **Nicht** `UNIQUE NULLS NOT DISTINCT`. Das würde nur einen Artikel ohne Nummer je Lieferant zulassen.

**Abgleich (Freigabe A-06 und `POST /artikel`):**
1. Lieferant und Nummer gleich (ohne Groß-/Kleinschreibung): **derselbe Artikel**. Er wird verknüpft. `ek_listenpreis` wird nur aktualisiert, wenn `artikel_preis_aktualisieren = true` mitkommt.
2. Keine Nummer: Ähnliche Artikel desselben Lieferanten (Trigramm auf `lower(bezeichnung)`, Ähnlichkeit ≥ 0,6) sind **Kandidaten**. Ein neuer Artikel entsteht nur mit `artikel_aktion = 'neu'` und bei Kandidaten mit `aehnliche_bestaetigt = true` (409 `aehnliche_artikel`, wie K-03). Exakt gleiche Bezeichnungen sperrt der Teilindex hart (409 `artikel_doppelt`).
3. `artikel_aktion = 'keiner'`: Die Position bleibt ohne Artikel. Sie wird über A-04 trotzdem per Text gefunden.

### 12.10 Ähnliche frühere Positionen und EK-Schutz [A-04] [R-02] – zu Frage 6 der Aufgabe

`GET /angebotspositionen/aehnliche?text=&artikel_id=&ohne_angebot_id=&limit=`:

**Treffer:**
- zuerst gleiche `artikel_id`;
- dann Trigramm `similarity(lower(text), lower(:text)) ≥ 0,3`;
- je Gruppe nach Ähnlichkeit und `datum` absteigend; höchstens `limit` (Standard 10, max. 50).

**Zeilenfilter R-02:** Nur Positionen aus Angeboten, deren Firma sichtbar ist. Stornierte Angebote zählen nicht. **Kundenpreise fremder Firmen werden also nicht gezeigt**, auch nicht ohne Namen. Ohne `firma.lesen_alle` wären das sonst genau die Daten, die R-02 verbirgt.

**Felder:**
- Für alle: Angebot (`id`, `nummer`, `datum`, `status`), Firma (`id`, `name`), `text`, `menge`, `einheit`, `vk_einzel`, `rabatt_pct`, `vk_einzel_netto` (= `vk_einzel × (1 − rabatt/100)`).
- Nur mit `preise.ek_sehen`: `ek_einzel`, `faktor`, `marge_pct`.

**R-02 im Angebot-Editor ohne `preise.ek_sehen`:**
- Die API entfernt an jeder Stelle:
  - `ek_einzel`, `ek_gesamt`, `faktor`, `faktor_quelle` an Positionen;
  - `ek_netto`, `marge_eur`, `marge_pct`, `unter_mindestmarge` und `gruende` aus der Kalkulation;
  - `ek_listenpreis` am Artikel;
  - Standard- und Projektfaktoren;
  - die Felder in Freigaben (12.8);
  - EK-Spalten im Export (12.11).
- **Grund für das Verbergen des Faktors:** `vk_einzel / faktor = ek_einzel`. Den Faktor zu zeigen, hieße den EK zu zeigen.
- **Eingaben ohne `preise.ek_sehen`:**
  - `ek_einzel` und `faktor` sind verboten (403 `ek_recht_noetig`).
  - Erlaubt sind Text, Menge, Einheit, Rabatt, Optional, Artikel und ein **direkter VK**.
  - Wählt die Person einen Artikel, rechnet der Server EK und VK nach 12.3, ohne sie ihr zu zeigen. Sichtbar ist nur der VK.
  - Bei `PUT /angebote/{id}/positionen` behalten Positionen mit bekannter `id` ihren verborgenen EK und Faktor. Der Server übernimmt sie, statt sie mit NULL zu überschreiben. Ändert die Person den VK einer gerechneten Position, wird sie „VK direkt“ (`faktor` NULL), und der EK bleibt.
- **Kein Marge-Anzeiger** für diese Personen, auch kein „unter Mindestmarge ja/nein“ im Editor. Ein solcher Anzeiger wäre ein Orakel: VK ändern, Anzeige beobachten, EK eingrenzen.
  - Sie erfahren es erst beim **Versand oder Export** (409 `mindestmarge_freigabe_noetig`, **ohne** `details.gruende`) und fordern dann die Freigabe an.
  - **`freigabe-anfordern` ist für sie kein Prüfweg:** Ohne `preise.ek_sehen` legt der Endpunkt die Freigabe **immer** an und antwortet nie 409 `keine_freigabe_noetig`. Liegt die Marge in Wahrheit über der Grenze, sieht die GF das an den Gründen (leer) und gibt frei. Sonst wäre „anfordern, Antwort ansehen, VK ändern, wieder anfordern“ ein kostenloses Orakel.
  - Der Versuch ist nicht beliebig wiederholbar, ohne etwas auszulösen: Ein Versand über der Grenze geht an den Kunden. Ein Export sperrt die Positionen (12.6).
  - **Restrisiko** (bewusst, nicht wegzubekommen): Dass eine Freigabe nötig ist, muss die Person erfahren, sonst kann sie A-03 nicht befolgen. Aus diesem einen Ja/Nein je fertigem Angebot lässt sich der EK nicht zurückrechnen.

### 12.11 Lexware-Export [A-01] – Frage 31, Startwert

**`POST /angebote/{id}/export`** mit `{profil_id?, erneut?}` liefert die Datei als Download. Ohne `profil_id` gilt das Standardprofil. Es ist ein POST und kein GET, weil der Export etwas verändert: `exportiert_am`, Sperre und Eintrag in `lexware_export`.

**Ablauf:**
- Die Marge wird geprüft (12.5). Bei Fehler kommt 409 `mindestmarge_freigabe_noetig`.
- Der Status muss `entwurf`, `freigegeben`, `versendet` oder `angenommen` sein. Bei `freigabe_noetig`, `abgelehnt` oder `storniert` kommt 409 `angebot_status`.
- **Beim ersten Export** setzt die API `exportiert_am = now()`. Danach sind die Positionen gesperrt (12.6). Der Status ändert sich nicht, denn Export ist kein Versand.
- **Erneuter Export** nur mit `erneut = true`. Sonst kommt 409 `bereits_exportiert` mit Zeitpunkt und Person. Ein zweiter Import in Lexware würde dort eine Dublette anlegen. Der Inhalt ist gleich, weil die Positionen gesperrt sind.
- Jeder Export schreibt eine Zeile in `lexware_export`.

**Profil** (`lexware_exportprofil.spalten`, geordnete Liste `{ueberschrift, quelle, format?}`):
- **Erlaubte Quellen** (Liste in `GET /lexware-exportprofile/quellen`):
  - `position.pos_nr`, `position.text`, `position.menge`, `position.einheit`, `position.vk_einzel`, `position.rabatt_pct`, `position.vk_gesamt`, `position.ist_optional`;
  - `artikel.artikelnummer`, `artikel.hersteller`, `produktgruppe.name`;
  - `angebot.nummer`, `angebot.lexware_nummer`, `angebot.datum`, `angebot.gueltig_bis`;
  - `firma.name`, `firma.uid`;
  - **EK-Quellen** `position.ek_einzel`, `position.ek_gesamt`, `position.faktor`.
- Ein Profil mit EK-Quelle kann nur exportieren, wer `preise.ek_sehen` hat (sonst 403 `ek_recht_noetig`).
- Unbekannte Quelle beim Speichern: 422 `quelle_unbekannt`.
- **Formate:** `text` (Standard), `zahl:N` (N Nachkommastellen, Dezimaltrenner aus dem Profil, kein Tausendertrennzeichen), `datum` (`TT.MM.JJJJ`), `ja_nein` (`ja`/`nein`).
- **Beispielprofil „Lexware Standard (Annahme)“** (0005, `ist_standard`, nur wenn noch kein Standard existiert):
  - CSV, `;`, Dezimalkomma, `windows-1252`, mit Kopfzeile;
  - Spalten: Pos (`position.pos_nr`), Artikelnummer, Bezeichnung (`position.text`), Menge (`zahl:3`), Einheit, Einzelpreis netto (`zahl:2`), Rabatt % (`zahl:2`), Gesamtpreis netto (`zahl:2`), Optional (`ja_nein`).
  - Das Profil beruht auf einer **Annahme**. Die Lexware-Version ist offen (Frage 31). Ein anderes Format ist nur ein neues Profil, ohne Schemaänderung.

**Sicherheit und Zeichensatz:**
- **Formelinjektion:** In Zellen mit Format `text` bekommt ein Wert, der mit `=`, `+`, `-`, `@`, Tabulator oder Wagenrücklauf beginnt, ein vorangestelltes `'`.
  - Zahlen- und Datumszellen werden **nicht** verändert. Sie kommen aus numerischen Spalten und können keine Formel sein.
  - In XLSX werden Textzellen als Text geschrieben (`data_type = 's'`), ebenfalls mit Schutz.
- **CSV:** Felder werden gequotet, wenn sie Trennzeichen, `"` oder einen Zeilenumbruch enthalten. Zeilenumbrüche im Text werden zu einem Leerzeichen, weil Lexware-Importe mehrzeilige Felder oft nicht verarbeiten (Startwert).
- **Zeichensatz:** Kann ein Zeichen nicht in `zeichensatz` dargestellt werden (z. B. „≥“ oder ein Emoji in `windows-1252`), kommt **422 `zeichen_nicht_darstellbar`** mit `details: [{pos_nr, zeichen}]`. Es gibt keine stille Ersetzung, denn Daten sollen nicht unbemerkt verändert werden. Die Person korrigiert den Text, solange das Angebot noch nicht exportiert ist. Die erste Prüfung läuft vor dem Setzen von `exportiert_am`.
- Dateiname: `<nummer>_<profilname-slug>.<csv|xlsx>`.

### 12.12 Versand, Textvorlagen, Öffnung, Annahme, Nachfass [A-07] [A-08] – Fragen 25, 27, 28, 30, 32, Startwert

**Kein PDF aus dem CRM (Frage 27, Startwert):** Lexware bleibt das System für die Belege (A-01). Das CRM erzeugt **kein** eigenes Angebots-PDF.
- Die Versandmail enthält den Text aus der Vorlage und den **Link zur Annahmeseite**.
- Optional hängen Dokumente des Angebots an. Neue Dokumentkategorie `angebot_pdf` „Angebot (PDF aus Lexware)“. Die Person lädt das von Lexware erzeugte PDF dort hoch.
- Die Annahmeseite zeigt die Positionen aus dem CRM. Sie stimmen mit Lexware überein, weil die Positionen nach dem Export gesperrt sind.
- Im Testmodus genügt der Link (`MAIL_ADAPTER=test`).

**Textvorlagen (A-07):**
- `textvorlage.art`:
  - `email`: Versandmail, auch für Mailings (K-19);
  - `nachfass`: automatische Nachfass-Mail;
  - `textbaustein`: Einleitung oder Schlusstext.
- Neue Spalte **`ist_standard`**, höchstens eine je `art` und `sprache` (Teilindex). Die Standardvorlage wird beim Versand vorgeschlagen. Der Nachfass-Job nimmt immer sie.
- 0005 legt je eine Startvorlage an: `email` „Angebot“ und `nachfass` „Nachfass“. Ihr Text ist neutral und von der GF anpassbar.
- **Platzhalter je Verwendung.** `platzhalter_pruefen` aus `mailing_dienst.py` wird wiederverwendet und bekommt den Parameter `verwendung`:

| Verwendung | Erlaubt |
|---|---|
| `mailing` | wie bisher (`briefanrede`, `person.*`, `firma.name`, `firma.ort`, `abmelde_link`) |
| `angebot` (Versand, Nachfass, Textbaustein) | `briefanrede`, `person.*`, `firma.name`, `firma.ort`, `angebot.nummer`, `angebot.lexware_nummer`, `angebot.datum`, `angebot.gueltig_bis`, `angebot.summe_netto`, `angebot.annahme_link`, `projekt.name`, `verkaeufer.name`, `verkaeufer.email` |

- Beim Speichern einer Vorlage gilt:
  - `email`: Vereinigung beider Mengen;
  - `nachfass` und `textbaustein`: nur `angebot`.
- Beim **Verwenden** wird streng geprüft: Ein Mailing mit `{{angebot.nummer}}` ergibt 422 `platzhalter_unbekannt`. So bleibt ein Platzhalter nie leer.
- `GET /textvorlagen/platzhalter?verwendung=` liefert die Liste mit Beispielen.
- `einleitung` und `schlusstext` des Angebots dürfen Platzhalter der Verwendung `angebot` enthalten. Sie werden erst beim Versand und auf der Annahmeseite ersetzt, also immer mit aktuellen Werten.
- Ein Textbaustein wird als Text in `einleitung`/`schlusstext` **eingefügt**. Das ist eine bearbeitbare Fassung je Angebot und keine Verknüpfung.
- Fehlt `{{angebot.annahme_link}}` in der Mail, hängt der Server den Link an, wie beim Abmelde-Link (K-19).
- Angebots- und Nachfass-Mails sind keine Werbung. Daher gibt es **keine** Prüfung von `werbung_erlaubt` und keinen Abmelde-Link. Ist die Person anonymisiert, wird nicht versendet (422 bzw. Abbruch des Nachfass).
- **Allgemeine Mail aus Vorlage:** `POST /emails` mit `beschaeftigung_id`, Vorlage oder Text und optional `angebot_id`. Recht `firma.bearbeiten`. Es entstehen eine `email_nachricht` und ein Verlaufseintrag. Das deckt den Eintrag „`POST /emails` (aus Vorlage senden)“ aus Abschnitt 5 ab.

**Versand** (`POST /angebote/{id}/versenden`):
- Voraussetzungen:
  - Marge ok (12.5);
  - mindestens eine Pflichtposition;
  - Empfänger = Beschäftigung (`ansprechpartner_id` oder Eingabe `an_beschaeftigung_id`) mit E-Mail (422 `empfaenger_fehlt`);
  - `gueltig_bis` ≥ heute.
- Ablauf in **einer** Transaktion:
  - `annahme_token = gen_random_uuid()`, wenn leer;
  - `status = versendet`;
  - `nachfass_stufe = 0` und `naechstes_nachfassen_am = heute + nachfass_tage[0]`;
  - eine `email_nachricht` (`herkunft crm`, `richtung ausgehend`, `angebot_id`, `textvorlage_id`, `tracking_token`);
  - ein Verlaufseintrag (Art `email`, Firma und Projekt);
  - danach der Versand über den Mail-Adapter.
- Schlägt der Versand fehl, wird alles zurückgerollt (503).
- `Reply-To` ist die E-Mail des Erstellers.
- **Erneut versenden** (z. B. an eine zweite Person) nur mit `erneut = true` aus `versendet`. Token und Nachfass-Plan bleiben gleich.
- Das Versanddatum steht nicht doppelt am Angebot. Es ist `min(email_nachricht.gesendet_am)` der Mails mit `angebot_id` und `richtung = 'ausgehend'`.

**Mail-Adapter:** `Nachricht` bekommt `html: str | None` und `anhaenge: list[(dateiname, mime, bytes)]`. Gebaut wird `multipart/alternative` (Text und HTML) bzw. `multipart/mixed`. Die Öffnungsverfolgung braucht den HTML-Teil, denn eine reine Textmail kann kein Pixel laden.

**Öffnung verfolgen (Frage 28, Startwert: an):**
- Einstellung `angebot_oeffnung_verfolgen` (Startwert `true`). Ist sie an, enthält der HTML-Teil von Versand- und Nachfass-Mails `<img src="{oeffentliche_url}/api/v1/t/{tracking_token}.gif" width="1" height="1" alt="">`.
- `GET /t/{token}.gif` ohne Login:
  - Die Antwort ist immer dasselbe 1×1-GIF mit `Cache-Control: no-store`, auch bei unbekanntem Token. So verrät die Antwort nicht, ob ein Token existiert.
  - Bei bekanntem Token: `oeffnungen + 1`, `erste_oeffnung_am` beim ersten Mal.
  - Beim ersten Öffnen bekommt der Ersteller eine Benachrichtigung `angebot_geoeffnet` (Schlüssel `angebot_geoeffnet:{email_id}`).
- **Datenschutz:**
  - Gespeichert werden nur Zeitpunkt und Zähler, **keine** IP-Adresse und kein User-Agent. Auch das Log der API schreibt den Token-Pfad ohne IP (Middleware-Ausnahme).
  - Im Protokoll sind die Spalten ausgeblendet (10.1).
  - Die Anzeige im Editor heißt „geöffnet (ungefähr)“, weil Mailprogramme Bilder vorladen oder blockieren.
  - Ob die Verfolgung rechtlich ohne Einwilligung zulässig ist und in die Datenschutzerklärung muss, ist Frage 28. Mit `false` gibt es kein Pixel, und der Rest von A-08 bleibt.

**Digitale Annahme (A-08):**
- **`GET /annahme/{token}`** (ohne Login, JSON für die öffentliche Seite `/annahme/:token` der Oberfläche). Die Antwort enthält nur:
  - Firma (Name), Angebot (`nummer`, `lexware_nummer`, `datum`, `gueltig_bis`);
  - `einleitung` und `schlusstext` (mit ersetzten Platzhaltern);
  - Positionen (`pos_nr`, `text`, `menge`, `einheit`, `vk_einzel`, `rabatt_pct`, `vk_gesamt`, `ist_optional`);
  - `summe_netto` (Pflichtteil);
  - den Hinweis „Alle Preise netto zuzüglich USt.“;
  - Ansprechpartner bei EcoCan (Name, E-Mail des Erstellers);
  - `status` (`offen` / `angenommen` / `abgelaufen` / `nicht_mehr_gueltig`) und bei Annahme `angenommen_am` und `angenommen_name`.
- **Nie** in der Antwort: EK, Faktor, Marge, Artikel-Ids, interne Notizen, Projektdaten.
- Unbekannter Token: 404 `nicht_gefunden`. Der Token ist eine UUID mit 122 Zufallsbits.
- **`POST /annahme/{token}`** mit `{name (Pflicht), bestaetigt: true, bemerkung?}`:
  - **Nur einmal, nur aus `versendet`, nur bis einschließlich `gueltig_bis`** (Datum in Europe/Vienna).
  - Umgesetzt als bedingtes `UPDATE … WHERE annahme_token = :t AND status = 'versendet' AND gueltig_bis >= heute RETURNING id`. Der Trigger prüft das zusätzlich, und der CHECK verlangt Zeitpunkt und Name.
  - Fehler: 409 `bereits_angenommen`, 409 `nicht_annehmbar` (abgelehnt, storniert), 409 `abgelaufen`.
  - Ein zweiter POST ändert nichts.
- **Optionale Positionen:** Der Kunde nimmt das Angebot **als Ganzes** an. Optionale Positionen sind gekennzeichnet. Wünsche dazu schreibt er in `bemerkung`, das wird die neue Spalte **`angebot.annahme_bemerkung`** (Frage 25). Die Margenregel aus 12.4 deckt jede spätere Auswahl ab.
- **Was die Annahme auslöst (Frage 32, Startwert):**
  - `status = angenommen`, `angenommen_am`, `angenommen_name`, `annahme_bemerkung`;
  - der Nachfass stoppt (Trigger);
  - ein Verlaufseintrag an Firma und Projekt (Art `notiz`, **neue `quelle = 'kunde'`**, Betreff „Angebot A-… digital angenommen“);
  - eine Benachrichtigung `angebot_angenommen` an den Ersteller und an den Verantwortlichen des Projekts (Schlüssel `angebot_angenommen:{angebot_id}:{benutzer_id}`).
  - **Die Projektphase ändert sich nicht automatisch.** P-03 und P-08 verlangen beim Wechsel auf „Auftrag“ eine Wiedervorlage und einen Verantwortlichen. Das entscheidet ein Mensch. Die Benachrichtigung bietet „Projekt auf Auftrag setzen“ an.
- **Protokoll:** Die Annahme ändert `angebot` mit dem **neuen Kanal `kunde`** (10.2). Das ist nötig, weil der CHECK aus 0002 unbekannte Kanäle ablehnt. Das Öffnungspixel erzeugt keinen Eintrag, weil die Spalten ausgeblendet sind. Der Kanal wird trotzdem auf `kunde` gesetzt.
- **Ablehnen über die Seite** gibt es nicht (A-08 verlangt nur die Annahme). „Abgelehnt“ setzt der Verkäufer von Hand.

**Automatischer Nachfass (Worker-Job `nachfass`, täglich 08:00):**
- Einstellung `nachfass_tage` wird eine **Liste** von Tagen nach dem Versand (Startwert **`[7, 14]`**, also zwei Stufen; Frage 6). Typ `liste_ganzzahl`: 1 … 365, nicht leer, ohne Doppelte, aufsteigend gespeichert. Ein vorhandener Einzelwert `n` wird zu `[n]`.
- Fällig sind Angebote mit `status = 'versendet'` und `naechstes_nachfassen_am <= heute`. Für jedes:
  - Liegt `gueltig_bis` vor heute: kein Nachfass, `naechstes_nachfassen_am = NULL`, Benachrichtigung `angebot_abgelaufen` an den Ersteller (Schlüssel `angebot_abgelaufen:{id}`).
  - Sonst eine Mail mit der Standardvorlage `nachfass` an den Ansprechpartner des Angebots und einem neuen Tracking-Token. Dazu ein Verlaufseintrag (Art `email`, Quelle `system`) an Firma und Projekt, siehe 12.16 (K-14).
    - Die `internet_message_id` ist **deterministisch**: `<angebot-{id}-nachfass-{stufe}@{domain}>`. Läuft der Job doppelt, verhindert die UNIQUE-Spalte eine zweite Mail derselben Stufe. Die Zeile wird vor dem Versand in derselben Transaktion angelegt (`FOR UPDATE SKIP LOCKED` auf das Angebot).
    - Danach `nachfass_stufe + 1` und `naechstes_nachfassen_am = versanddatum + nachfass_tage[stufe]` bzw. NULL nach der letzten Stufe.
    - Nach der letzten Stufe bekommt der Ersteller eine Benachrichtigung `angebot_nachfass_ende` („keine Reaktion, bitte anrufen“).
- Ohne Ansprechpartner mit E-Mail oder bei anonymisierter Person: kein Versand. Der Ersteller bekommt einmal `angebot_nachfass_fehler`, und `naechstes_nachfassen_am = NULL`.
- **Stopp:**
  - automatisch bei angenommen, abgelehnt und storniert (Trigger);
  - von Hand mit `POST /angebote/{id}/nachfass-stoppen` (`naechstes_nachfassen_am = NULL`, ein Verlaufseintrag hält es fest);
  - `POST /angebote/{id}/nachfass-fortsetzen` plant die nächste offene Stufe ab heute.
  - NULL bedeutet hier ausdrücklich „kein weiterer Nachfass“. Das ist ein gesetzter Zustand je Angebot und keine fehlende Prüfung.

### 12.13 KI-Adapter: neue Methoden [A-06]

In `app/integrationen/ki/__init__.py` (Protokoll `KiAdapter`, `_NichtKonfiguriert`, `TestAdapter`):

```python
@dataclass
class PdfZeile:
    bezeichnung: str
    menge: Decimal
    einheit: str = "Stk"
    ek_einzel: Decimal | None = None     # Einkaufspreis netto je Einheit (nach Lieferantenrabatt)
    artikelnummer: str | None = None
    hersteller: str | None = None

@dataclass
class PdfAuswertung:
    zeilen: list[PdfZeile]
    lieferant_name: str | None = None
    lieferant_uid: str | None = None
    hinweise: list[str] = field(default_factory=list)   # z. B. "Seite 3 nicht lesbar"

def pdf_auslesen(self, pdf: bytes, kontext: KiKontext) -> PdfAuswertung: ...
def texte_glaetten(self, texte: list[str], kontext: KiKontext) -> list[str]: ...   # gleiche Länge und Reihenfolge
```

- **Test-Adapter:**
  - liest die Textebene mit `pypdf` (reines Python, keine Systempakete);
  - erkennt Zeilen der Form `ArtNr  Bezeichnung  Menge Einheit  Preis` per Regel;
  - glättet deterministisch: Mehrfach-Leerzeichen entfernen, Großschrift in normale Schreibung, Abkürzungen aus einer festen Liste ausschreiben (z. B. `LED-PL.` → `LED-Panel`).
- Beispiel-PDF eines fiktiven Lieferanten: `backend/app/integrationen/beispieldaten/lieferantenangebot_beispiel.pdf`, erzeugt per Skript. Keine echten Daten.
- `ollama` und `anthropic`: 503 bis Phase 6. Für `anthropic` gilt zusätzlich `KI_DOKUMENTE_EXTERN` (12.8).
- `texte_glaetten` darf **keine** Zahlen, Maße oder Artikelnummern ändern. Die API prüft das: Alle Ziffernfolgen des Originals müssen im geglätteten Text vorkommen. Sonst bleibt der Originaltext, mit Hinweis `glaettung_verworfen`.
- Dritte neue Methode `produktgruppe_vorschlagen` (Nachtrag nach der Abnahme, Befund B-A1): siehe 12.16.

### 12.14 Vorgabe für Migration 0005 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id` (wie 11.2, damit Startwerte als „noch nicht bestätigt“ erscheinen). Vorher prüfen: Namen der unbenannten CHECKs in `pg_constraint` (`verlaufseintrag_quelle_check`, `artikel_lieferant_firma_id_artikelnummer_key`).

```sql
-- 0005_block_a  [A-01] [A-02] [A-03] [A-04] [A-05] [A-06] [A-07] [A-08] [R-02] [T-06]

-- 0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM angebot WHERE nummer ~ '^A-[0-9]{4}-[0-9]{3,}$') THEN
    RAISE EXCEPTION 'Migration 0005: Angebote mit Nummer im reservierten Format A-JJJJ-NNN vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NOT NULL AND artikelnummer <> btrim(artikelnummer)) THEN
    RAISE EXCEPTION 'Migration 0005: Artikelnummern mit Leerzeichen am Rand; bitte bereinigen.';
  END IF;
  IF EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NOT NULL
             GROUP BY lieferant_firma_id, upper(artikelnummer) HAVING count(*) > 1)
     OR EXISTS (SELECT 1 FROM artikel WHERE artikelnummer IS NULL
             GROUP BY coalesce(lieferant_firma_id, 0), lower(btrim(bezeichnung)) HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0005: doppelte Artikel vorhanden; bitte zuerst zusammenführen (keine automatische Zusammenlegung).';
  END IF;
  IF EXISTS (SELECT 1 FROM angebot WHERE status IN ('versendet', 'angenommen', 'abgelehnt')
             AND (annahme_token IS NULL OR gueltig_bis IS NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE (status = 'angenommen') <> (angenommen_am IS NOT NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE (angenommen_am IS NULL) <> (angenommen_name IS NULL))
     OR EXISTS (SELECT 1 FROM angebot WHERE gueltig_bis < datum)
     OR EXISTS (SELECT 1 FROM angebot WHERE naechstes_nachfassen_am IS NOT NULL AND status <> 'versendet') THEN
    RAISE EXCEPTION 'Migration 0005: Angebote verletzen die neuen Statusregeln; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM angebot_position
             WHERE faktor IS NOT NULL AND (ek_einzel IS NULL OR vk_einzel <> round(ek_einzel * faktor, 2))) THEN
    RAISE EXCEPTION 'Migration 0005: Positionen mit Faktor, deren VK nicht EK × Faktor ist (oder ohne EK); bitte von Hand klären, keine stille Neuberechnung.';
  END IF;
END $$;

-- 1. Angebotsnummer A-JJJJ-NNN [A-01] [A-05] (12.2)
CREATE FUNCTION angebotsnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj smallint;
BEGIN
  IF TG_OP = 'INSERT' AND NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(coalesce(NEW.datum, current_date));
    NEW.nummer := 'A-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('angebot', v_gj)::text, 3, '0');
  ELSIF TG_OP = 'INSERT' AND NEW.nummer ~ '^A-[0-9]{4}-[0-9]{3,}$' THEN
    RAISE EXCEPTION 'Angebotsnummer % hat das Format der CRM-Nummern; diese vergibt nur das System [A-01]', NEW.nummer
      USING ERRCODE = 'check_violation';
  ELSIF TG_OP = 'UPDATE' AND NEW.nummer IS DISTINCT FROM OLD.nummer THEN
    RAISE EXCEPTION 'Die Angebotsnummer % ist unveränderlich [A-01]', OLD.nummer
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER angebot_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON angebot
  FOR EACH ROW EXECUTE FUNCTION angebotsnummer_vergeben();
COMMENT ON COLUMN angebot.nummer IS
  'CRM-Angebotsnummer A-JJJJ-NNN je Geschäftsjahr aus datum (Trigger, unveränderlich); Lexware-Nummer getrennt in lexware_nummer. [A-01]';

-- 2. Neue Spalten [A-02] [A-07] [A-08]
ALTER TABLE angebot ADD COLUMN annahme_bemerkung text;
COMMENT ON COLUMN angebot.annahme_bemerkung IS 'Bemerkung des Kunden bei der digitalen Annahme. [A-08]';
ALTER TABLE angebot_position ADD COLUMN faktor_quelle text
  CHECK (faktor_quelle IN ('standard', 'projekt', 'manuell'));
COMMENT ON COLUMN angebot_position.faktor_quelle IS
  'Herkunft des Faktors: standard (aufschlagsfaktor), projekt (projekt_faktor), manuell; NULL = VK direkt. [A-02]';
UPDATE angebot_position SET faktor_quelle = 'manuell' WHERE faktor IS NOT NULL;   -- Herkunft unbekannt -> manuell (bleibt bei faktoren-anwenden)
ALTER TABLE textvorlage ADD COLUMN ist_standard boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX textvorlage_standard_uk ON textvorlage (art, sprache) WHERE ist_standard;

-- 3. CHECKs Angebot und Position [A-02] [A-03] [A-08] (12.3, 12.6)
ALTER TABLE angebot_position ADD CONSTRAINT angebot_position_faktor_ck CHECK (
  (faktor IS NULL) = (faktor_quelle IS NULL)
  AND (faktor IS NULL OR (ek_einzel IS NOT NULL AND vk_einzel = round(ek_einzel * faktor, 2))));
ALTER TABLE angebot ADD CONSTRAINT angebot_gueltig_ck CHECK (gueltig_bis IS NULL OR gueltig_bis >= datum);
ALTER TABLE angebot ADD CONSTRAINT angebot_versand_ck CHECK (
  status NOT IN ('versendet', 'angenommen', 'abgelehnt') OR (annahme_token IS NOT NULL AND gueltig_bis IS NOT NULL));
ALTER TABLE angebot ADD CONSTRAINT angebot_annahme_ck CHECK (
  (status = 'angenommen') = (angenommen_am IS NOT NULL)
  AND (angenommen_am IS NULL) = (angenommen_name IS NULL));
ALTER TABLE angebot ADD CONSTRAINT angebot_nachfass_ck CHECK (
  nachfass_stufe >= 0 AND (naechstes_nachfassen_am IS NULL OR status = 'versendet'));

-- 4. Stand, Kalkulation, Marge-Prüfung (eine Umsetzung für API, Export, Worker, MCP) [A-03] (12.4, 12.5)
CREATE FUNCTION angebot_pruefsumme(p_angebot_id bigint) RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT encode(sha256(convert_to(
           format('%L|%L#', a.firma_id, a.vertriebsweg_id)
           || coalesce((SELECT string_agg(format('%L|%L|%L|%L|%L|%L|%L|%L|%L|%L|%L',
                                  p.pos_nr, p.artikel_id, p.produktgruppe_id, p.text, p.menge, p.einheit,
                                  p.ek_einzel, p.faktor, p.vk_einzel, p.rabatt_pct, p.ist_optional),
                                  E'\n' ORDER BY p.pos_nr)
                        FROM angebot_position p WHERE p.angebot_id = a.id), ''),
         'UTF8')), 'hex')
  FROM angebot a WHERE a.id = p_angebot_id
$$;

CREATE VIEW v_angebot_kalkulation AS
WITH m AS (
  SELECT CASE WHEN jsonb_typeof(e.wert) = 'number' AND (e.wert #>> '{}')::numeric BETWEEN 0 AND 100
              THEN (e.wert #>> '{}')::numeric END AS pct
  FROM einstellung e WHERE e.schluessel = 'mindestmarge_pct'
), k AS (
  SELECT a.id AS angebot_id,
         coalesce(sum(p.vk_gesamt) FILTER (WHERE NOT p.ist_optional), 0) AS vk_netto,
         coalesce(sum(p.ek_gesamt) FILTER (WHERE NOT p.ist_optional), 0) AS ek_netto,
         count(p.id) FILTER (WHERE NOT p.ist_optional)                    AS anzahl_pflicht,
         count(p.id) FILTER (WHERE p.ek_einzel IS NULL)                    AS anzahl_ohne_ek,
         coalesce(sum(p.vk_gesamt) FILTER (WHERE p.ist_optional), 0)     AS vk_optional,
         min(CASE WHEN p.vk_gesamt > 0 THEN (p.vk_gesamt - p.ek_gesamt) / p.vk_gesamt * 100
                  WHEN p.ek_gesamt > 0 THEN -100 END) FILTER (WHERE p.ist_optional) AS min_marge_pct_optional
  FROM angebot a
  LEFT JOIN angebot_position p ON p.angebot_id = a.id
  GROUP BY a.id
)
SELECT k.*, k.vk_netto - k.ek_netto AS marge_eur,
       CASE WHEN k.vk_netto > 0 THEN round((k.vk_netto - k.ek_netto) / k.vk_netto * 100, 2) END AS marge_pct,
       (SELECT pct FROM m) AS mindestmarge_pct,
       array_remove(ARRAY[
         CASE WHEN (SELECT pct FROM m) IS NULL THEN 'mindestmarge_fehlt' END,
         CASE WHEN k.anzahl_ohne_ek > 0 THEN 'ek_fehlt' END,
         CASE WHEN k.anzahl_pflicht = 0 OR k.vk_netto <= 0 THEN 'keine_positionen' END,
         CASE WHEN k.vk_netto > 0 AND (k.vk_netto - k.ek_netto) / k.vk_netto * 100 < (SELECT pct FROM m) THEN 'marge_zu_niedrig' END,
         CASE WHEN k.min_marge_pct_optional < (SELECT pct FROM m) THEN 'option_unter_mindestmarge' END
       ], NULL) AS gruende
FROM k;
-- unter_mindestmarge = cardinality(gruende) > 0 (in der API bzw. in angebot_marge_ok)
COMMENT ON VIEW v_angebot_kalkulation IS
  'Marge des Pflichtteils, optionale Positionen einzeln, Gründe für Freigabepflicht; fail closed ohne mindestmarge_pct oder EK. [A-03]';

CREATE FUNCTION angebot_marge_ok(p_angebot_id bigint) RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT cardinality(k.gruende) = 0
      OR EXISTS (SELECT 1 FROM freigabe f
                 WHERE f.typ = 'mindestmarge' AND f.status = 'freigegeben'
                   AND f.bezug_tabelle = 'angebot' AND f.bezug_id = p_angebot_id
                   AND f.daten ->> 'stand' = angebot_pruefsumme(p_angebot_id))
  FROM v_angebot_kalkulation k WHERE k.angebot_id = p_angebot_id
$$;

-- 5. Freigabe aufheben bei Änderung (nur offene zurückziehen, entschiedene bleiben als Nachweis) [A-03] (12.5)
CREATE FUNCTION angebot_freigabe_aufheben(p_angebot_id bigint) RETURNS void
LANGUAGE sql AS $$
  UPDATE freigabe SET status = 'zurueckgezogen',
         kommentar = concat_ws(' – ', kommentar, 'Angebot nach Antrag geändert')
   WHERE typ = 'mindestmarge' AND status = 'offen' AND bezug_tabelle = 'angebot' AND bezug_id = p_angebot_id;
  UPDATE angebot SET status = 'entwurf'
   WHERE id = p_angebot_id AND status IN ('freigabe_noetig', 'freigegeben');
$$;

-- 6. Positionen: Sperre + Rücksetzen [A-01] [A-03] (12.6)
CREATE FUNCTION angebot_position_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_id bigint := CASE WHEN TG_OP = 'DELETE' THEN OLD.angebot_id ELSE NEW.angebot_id END;
  v_status text; v_export timestamptz;
BEGIN
  IF TG_WHEN = 'BEFORE' THEN
    SELECT status, exportiert_am INTO v_status, v_export FROM angebot WHERE id = v_id;
    IF FOUND AND (v_status NOT IN ('entwurf', 'freigabe_noetig', 'freigegeben') OR v_export IS NOT NULL)
       AND NOT (TG_OP = 'INSERT' AND coalesce(current_setting('app.kanal', true), '') = 'import') THEN   -- 12.15
      RAISE EXCEPTION 'Positionen des Angebots % sind gesperrt (Status %, exportiert %) [A-01] [A-03]', v_id, v_status, v_export
        USING ERRCODE = 'check_violation';
    END IF;   -- NOT FOUND = Kaskade beim Löschen des Angebots
    IF TG_OP = 'UPDATE' AND NEW.angebot_id <> OLD.angebot_id THEN
      RAISE EXCEPTION 'Positionen wechseln nicht das Angebot' USING ERRCODE = 'check_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
  END IF;
  PERFORM angebot_freigabe_aufheben(v_id);
  RETURN NULL;
END $$;
CREATE TRIGGER angebot_position_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON angebot_position
  FOR EACH ROW EXECUTE FUNCTION angebot_position_regeln();
CREATE TRIGGER angebot_position_stand_trg AFTER INSERT OR UPDATE OR DELETE ON angebot_position
  FOR EACH ROW EXECUTE FUNCTION angebot_position_regeln();

-- 7. Angebot: Statusübergänge, Sperren, Marge bei Versand/Export, Annahme, Nachfass [A-01] [A-03] [A-08] (12.6)
CREATE FUNCTION angebot_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_heute date := (now() AT TIME ZONE 'Europe/Vienna')::date;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.status <> 'entwurf' OR OLD.exportiert_am IS NOT NULL THEN
      RAISE EXCEPTION 'Angebot % kann nicht gelöscht werden, nur storniert [A-01]', OLD.nummer USING ERRCODE = 'check_violation';
    END IF;
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF coalesce(current_setting('app.kanal', true), '') = 'import' THEN
      -- Historische Angebote aus Lexware (Phase 5, 12.15): kein CRM-Workflow, keine Margenprüfung
      IF NEW.status IN ('freigabe_noetig', 'freigegeben') THEN
        RAISE EXCEPTION 'Import: Status % ist für historische Angebote nicht erlaubt [Z-01]', NEW.status USING ERRCODE = 'check_violation';
      END IF;
      NEW.naechstes_nachfassen_am := NULL;
    ELSIF NEW.status <> 'entwurf' OR NEW.exportiert_am IS NOT NULL OR NEW.angenommen_am IS NOT NULL
          OR NEW.annahme_token IS NOT NULL OR NEW.naechstes_nachfassen_am IS NOT NULL OR NEW.nachfass_stufe <> 0 THEN
      RAISE EXCEPTION 'Neue Angebote beginnen als leerer Entwurf [A-03] [A-08]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.status <> OLD.status
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    RAISE EXCEPTION 'Status und Firma/Vertriebsweg nicht in derselben Änderung [A-03]' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> OLD.status AND NOT (OLD.status, NEW.status) IN (
       ('entwurf', 'freigabe_noetig'), ('entwurf', 'versendet'), ('entwurf', 'storniert'),
       ('freigabe_noetig', 'entwurf'), ('freigabe_noetig', 'freigegeben'), ('freigabe_noetig', 'storniert'),
       ('freigegeben', 'entwurf'), ('freigegeben', 'versendet'), ('freigegeben', 'storniert'),
       ('versendet', 'angenommen'), ('versendet', 'abgelehnt'), ('versendet', 'storniert')) THEN
    RAISE EXCEPTION 'Statuswechsel % -> % ist nicht erlaubt [A-03] [A-08]', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.exportiert_am IS NOT NULL AND NEW.exportiert_am IS DISTINCT FROM OLD.exportiert_am THEN
    RAISE EXCEPTION 'exportiert_am wird nicht zurückgesetzt [A-01]' USING ERRCODE = 'check_violation';
  END IF;
  IF (OLD.status IN ('versendet', 'angenommen', 'abgelehnt', 'storniert') OR OLD.exportiert_am IS NOT NULL)
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    RAISE EXCEPTION 'Firma und Vertriebsweg sind nach Versand/Export gesperrt [A-01]' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.status IN ('versendet', 'angenommen', 'abgelehnt', 'storniert')
     AND (NEW.einleitung IS DISTINCT FROM OLD.einleitung OR NEW.schlusstext IS DISTINCT FROM OLD.schlusstext) THEN
    RAISE EXCEPTION 'Texte sind nach dem Versand gesperrt [A-07]' USING ERRCODE = 'check_violation';
  END IF;
  IF (NEW.status = 'versendet' AND OLD.status <> 'versendet')
     OR (NEW.exportiert_am IS NOT NULL AND OLD.exportiert_am IS NULL) THEN
    IF NOT angebot_marge_ok(NEW.id) THEN
      RAISE EXCEPTION 'Angebot % liegt unter der Mindestmarge und hat keine gültige Freigabe [A-03]', NEW.nummer
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.status = 'angenommen' AND OLD.status <> 'angenommen' AND NEW.gueltig_bis < v_heute THEN
    RAISE EXCEPTION 'Angebot % ist seit % nicht mehr gültig [A-08]', NEW.nummer, NEW.gueltig_bis USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'versendet' THEN
    NEW.naechstes_nachfassen_am := NULL;     -- Nachfass stoppt [A-08]
  END IF;
  IF OLD.status IN ('freigabe_noetig', 'freigegeben') AND NEW.status = OLD.status
     AND (NEW.firma_id <> OLD.firma_id OR NEW.vertriebsweg_id <> OLD.vertriebsweg_id) THEN
    NEW.status := 'entwurf';
    UPDATE freigabe SET status = 'zurueckgezogen', kommentar = concat_ws(' – ', kommentar, 'Angebot nach Antrag geändert')
     WHERE typ = 'mindestmarge' AND status = 'offen' AND bezug_tabelle = 'angebot' AND bezug_id = NEW.id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER angebot_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON angebot
  FOR EACH ROW EXECUTE FUNCTION angebot_regeln();
-- Hinweis: angebot_marge_ok liest im BEFORE-Trigger den gespeicherten Kopf (firma_id/vertriebsweg_id alt).
-- Deshalb verbietet der Trigger, Status und Firma/Vertriebsweg in derselben Änderung zu wechseln.
-- Das Setzen von exportiert_am zusammen mit Firma/Vertriebsweg verhindert die Sperre "nach Export".
-- Reihenfolge der BEFORE-Trigger (alphabetisch): angebot_auswahl_trg, angebot_nummer_trg, angebot_regeln_trg, angebot_zeitstempel_trg.

-- 8. Artikel ohne Doppeleinträge [A-04] [A-06] (12.9)
ALTER TABLE artikel DROP CONSTRAINT artikel_lieferant_firma_id_artikelnummer_key;   -- Name vorher prüfen
ALTER TABLE artikel ADD CONSTRAINT artikel_nummer_ck
  CHECK (artikelnummer IS NULL OR (artikelnummer = btrim(artikelnummer) AND artikelnummer <> ''));
CREATE UNIQUE INDEX artikel_nummer_uk ON artikel (lieferant_firma_id, upper(artikelnummer))
  WHERE lieferant_firma_id IS NOT NULL AND artikelnummer IS NOT NULL;
CREATE UNIQUE INDEX artikel_nummer_ohne_lieferant_uk ON artikel (upper(artikelnummer))
  WHERE lieferant_firma_id IS NULL AND artikelnummer IS NOT NULL;
CREATE UNIQUE INDEX artikel_ohne_nummer_uk ON artikel (coalesce(lieferant_firma_id, 0), lower(btrim(bezeichnung)))
  WHERE artikelnummer IS NULL;

-- 9. Freigaben je Angebot [A-03] [A-06] (12.5, 12.8)
ALTER TABLE freigabe ADD CONSTRAINT freigabe_angebot_ck CHECK (
  typ NOT IN ('mindestmarge', 'ki_angebot') OR (bezug_tabelle = 'angebot' AND bezug_id IS NOT NULL));
ALTER TABLE freigabe ADD CONSTRAINT freigabe_stand_ck CHECK (typ <> 'mindestmarge' OR daten ? 'stand');
CREATE UNIQUE INDEX freigabe_mindestmarge_offen_uk ON freigabe (bezug_id)
  WHERE typ = 'mindestmarge' AND status = 'offen';
CREATE UNIQUE INDEX freigabe_ki_angebot_offen_uk ON freigabe ((daten ->> 'dokument_id'))
  WHERE typ = 'ki_angebot' AND status = 'offen';
CREATE INDEX freigabe_bezug_idx ON freigabe (bezug_tabelle, bezug_id);

-- 10. Kanal und Quelle "kunde" (öffentliche Annahme, Öffnungspixel) [T-06] [A-08] (10.2, 12.12)
ALTER TABLE aenderungsprotokoll DROP CONSTRAINT aenderungsprotokoll_kanal_ck;
ALTER TABLE aenderungsprotokoll ADD CONSTRAINT aenderungsprotokoll_kanal_ck CHECK (kanal IS NULL OR kanal IN (
  'web', 'api', 'mcp', 'job', 'import', 'integration', 'abmeldung', 'kunde'));
COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit Token, mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link, kunde = Kunde über Annahmeseite/Öffnungspixel; NULL = ohne Kontext. [T-06]';
ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;            -- Name vorher prüfen
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde'));

-- 11. Einstellungen [A-03] [A-08] (12.4, 12.6, 12.12) – nur, wo noch kein Wert steht
UPDATE einstellung SET wert = '20' WHERE schluessel = 'mindestmarge_pct' AND wert IS NULL;
UPDATE einstellung SET wert = jsonb_build_array(wert)
 WHERE schluessel = 'nachfass_tage' AND jsonb_typeof(wert) = 'number';
UPDATE einstellung SET wert = '[7, 14]' WHERE schluessel = 'nachfass_tage' AND wert IS NULL;
UPDATE einstellung SET beschreibung = 'Nachfass-Mails so viele Tage nach dem Versand (Liste = Stufen)'
 WHERE schluessel = 'nachfass_tage';
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('angebot_gueltig_tage',       '30',   'Gültigkeit neuer Angebote in Tagen ab Angebotsdatum', 'A-08'),
  ('angebot_oeffnung_verfolgen', 'true', 'Öffnung von Angebots- und Nachfass-Mails per Pixel verfolgen (nur Zeitpunkt und Zähler)', 'A-08')
ON CONFLICT (schluessel) DO NOTHING;

-- 12. Recht textvorlagen.verwalten [A-07] [R-01] (12.1) – niemand verliert ein Recht
INSERT INTO recht (code, bezeichnung, kennungen) VALUES
  ('textvorlagen.verwalten', 'E-Mail-Vorlagen, Nachfass-Vorlagen und Textbausteine anlegen und ändern', 'A-07, A-08, K-19');
INSERT INTO rollenvorlage_recht (rollenvorlage_id, recht_code)
SELECT rollenvorlage_id, 'textvorlagen.verwalten' FROM rollenvorlage_recht WHERE recht_code = 'mailing.versenden'
ON CONFLICT DO NOTHING;
INSERT INTO benutzer_recht (benutzer_id, recht_code, erlaubt)
SELECT benutzer_id, 'textvorlagen.verwalten', erlaubt FROM benutzer_recht WHERE recht_code = 'mailing.versenden'
ON CONFLICT DO NOTHING;   -- auch Entzüge (erlaubt = false) werden übertragen

-- 13. Dokumentkategorie für das Lexware-PDF [A-08] (12.12)
INSERT INTO auswahlwert (liste, code, bezeichnung, sortierung, system, merkmale) VALUES
  ('dokumentkategorie', 'angebot_pdf', 'Angebot (PDF aus Lexware)', 55, true, '{}')
ON CONFLICT (liste, code) DO NOTHING;

-- 14. Beispiel-Exportprofil [A-01] (12.11)
INSERT INTO lexware_exportprofil (name, format, trennzeichen, dezimaltrenner, zeichensatz, kopfzeile, spalten, ist_standard)
SELECT 'Lexware Standard (Annahme)', 'csv', ';', ',', 'windows-1252', true, '[
  {"ueberschrift": "Pos",               "quelle": "position.pos_nr"},
  {"ueberschrift": "Artikelnummer",     "quelle": "artikel.artikelnummer"},
  {"ueberschrift": "Bezeichnung",       "quelle": "position.text"},
  {"ueberschrift": "Menge",             "quelle": "position.menge",      "format": "zahl:3"},
  {"ueberschrift": "Einheit",           "quelle": "position.einheit"},
  {"ueberschrift": "Einzelpreis netto", "quelle": "position.vk_einzel",   "format": "zahl:2"},
  {"ueberschrift": "Rabatt %",          "quelle": "position.rabatt_pct",  "format": "zahl:2"},
  {"ueberschrift": "Gesamtpreis netto", "quelle": "position.vk_gesamt",   "format": "zahl:2"},
  {"ueberschrift": "Optional",          "quelle": "position.ist_optional", "format": "ja_nein"}]'::jsonb,
  NOT EXISTS (SELECT 1 FROM lexware_exportprofil WHERE ist_standard)
ON CONFLICT (name) DO NOTHING;

-- 15. Startvorlagen [A-07] [A-08] (12.12) – Standard nur, wenn es noch keinen gibt
INSERT INTO textvorlage (art, name, betreff, inhalt, sprache, aktiv, ist_standard)
SELECT 'email', 'Angebot', 'Ihr Angebot {{angebot.nummer}}',
       E'{{briefanrede}},\n\nvielen Dank für Ihre Anfrage. Ihr Angebot {{angebot.nummer}} finden Sie hier:\n{{angebot.annahme_link}}\n\nDas Angebot ist gültig bis {{angebot.gueltig_bis}}. Dort können Sie es auch direkt annehmen.\n\nMit freundlichen Grüßen\n{{verkaeufer.name}}',
       'de', true, NOT EXISTS (SELECT 1 FROM textvorlage WHERE art = 'email' AND sprache = 'de' AND ist_standard)
ON CONFLICT (art, name, sprache) DO NOTHING;
INSERT INTO textvorlage (art, name, betreff, inhalt, sprache, aktiv, ist_standard)
SELECT 'nachfass', 'Nachfass', 'Ihr Angebot {{angebot.nummer}}',
       E'{{briefanrede}},\n\nwir möchten nachfragen, ob Sie Fragen zu unserem Angebot {{angebot.nummer}} haben. Sie können es bis {{angebot.gueltig_bis}} hier annehmen:\n{{angebot.annahme_link}}\n\nMit freundlichen Grüßen\n{{verkaeufer.name}}',
       'de', true, NOT EXISTS (SELECT 1 FROM textvorlage WHERE art = 'nachfass' AND sprache = 'de' AND ist_standard)
ON CONFLICT (art, name, sprache) DO NOTHING;

-- 16. Indizes für Nachfass, Mails und Dokumente je Angebot [A-08]
CREATE INDEX angebot_nachfass_idx ON angebot (naechstes_nachfassen_am) WHERE status = 'versendet';
CREATE INDEX email_angebot_idx ON email_nachricht (angebot_id) WHERE angebot_id IS NOT NULL;
CREATE INDEX dokument_angebot_idx ON dokument (angebot_id) WHERE angebot_id IS NOT NULL;
```

**Keine neue Tabelle.** Der Protokoll-Trigger deckt `angebot`, `angebot_position`, `artikel`, `produktgruppe`, `aufschlagsfaktor`, `projekt_faktor`, `lexware_exportprofil`, `textvorlage`, `freigabe` und `email_nachricht` schon ab. `lexware_export` bleibt bewusst ohne Trigger (10.1). Neu protokolliert werden die Spalten `faktor_quelle`, `annahme_bemerkung` und `ist_standard`.

**Downgrade** (vollständig umkehrbar):
- In umgekehrter Reihenfolge entfernen:
  - die Indizes aus 16;
  - die Startvorlagen und das Beispielprofil, nur wenn sie unbenutzt und unverändert sind (`geaendert_von IS NULL`, kein `lexware_export`, keine `email_nachricht`), sonst bleiben sie;
  - den Auswahlwert `angebot_pdf`, nur wenn er unbenutzt ist, sonst Abbruch;
  - Recht `textvorlagen.verwalten` mit seinen `rollenvorlage_recht`- und `benutzer_recht`-Zeilen.
- Einstellungen:
  - `angebot_gueltig_tage` und `angebot_oeffnung_verfolgen` löschen;
  - `nachfass_tage` auf das erste Element der Liste zurücksetzen (Code-Stand 0004 erwartet eine Zahl);
  - `mindestmarge_pct` auf NULL, nur wenn `geaendert_von IS NULL`.
- Kanal- und Quellen-CHECK auf den Stand von 0002/0001 zurücksetzen. Abbruch, wenn Zeilen mit `kanal = 'kunde'` bzw. `quelle = 'kunde'` existieren.
- Freigabe-CHECKs und -Indizes löschen. Artikel-Indizes und `artikel_nummer_ck` löschen, die alte UNIQUE-Bedingung wieder anlegen.
- Trigger `angebot_regeln_trg`, `angebot_position_regeln_trg`, `angebot_position_stand_trg` und `angebot_nummer_trg` sowie die Funktionen `angebot_regeln`, `angebot_position_regeln`, `angebot_freigabe_aufheben`, `angebot_marge_ok`, die Sicht `v_angebot_kalkulation` und `angebot_pruefsumme`, `angebotsnummer_vergeben` löschen. `COMMENT ON COLUMN angebot.nummer IS NULL`.
- CHECKs an `angebot` und `angebot_position` löschen. Spalten `ist_standard` (mit Index), `faktor_quelle` und `annahme_bemerkung` löschen.
- Vergebene `A-…`-Nummern bleiben als Text gültig.

**Code-Anpassungen, die zur Migration gehören (backend):**
- `modelle.py`:
  - `Angebot.nummer` vom Server vergeben (`FetchedValue`), `Angebot.annahme_bemerkung`;
  - `AngebotPosition.faktor_quelle`, `Textvorlage.ist_standard`.
- `protokoll.py`: `KANAELE` um `kunde`. Die öffentlichen Routen setzen `app.kanal = 'kunde'`.
- `rechte.py`: Konstante `textvorlagen.verwalten`.
- **`einstellungen.py`:**
  - `mindestmarge_pct`: Zahl 0 … 100, **nicht null**;
  - `nachfass_tage`: `liste_ganzzahl` 1 … 365, nicht leer, aufsteigend;
  - `angebot_gueltig_tage`: ganze Zahl 1 … 365;
  - `angebot_oeffnung_verfolgen`: true/false.
- `mailing_dienst.py`: `platzhalter_pruefen(*texte, verwendung=…)` mit Mengen je Verwendung (12.12). Die Mailing-Router übergeben `verwendung="mailing"`.
- `routers/mailings.py`:
  - `GET /textvorlagen` für `angebot.bearbeiten`, `mailing.versenden` oder `textvorlagen.verwalten`;
  - `POST` und neu `PATCH /textvorlagen/{id}` nur mit `textvorlagen.verwalten`.
  - Die K-19-Tests bleiben grün, weil die Rollen mit `mailing.versenden` das neue Recht bekommen. Tests, die `mailing.versenden` per `benutzer_recht` vergeben, bekommen auch `textvorlagen.verwalten`.
- `integrationen/mailversand.py`: `Nachricht.html`, `Nachricht.anhaenge`, `Reply-To` über `kopfzeilen`.
- `integrationen/ki/`: `pdf_auslesen`, `texte_glaetten` (12.13), `KI_DOKUMENTE_EXTERN` in `config.py`.
- `routers/freigaben.py`:
  - `_sichtbar` um den Firmenfilter für `bezug_tabelle = 'angebot'`;
  - `freigabe_ausgeben` mit Feldfilter R-02;
  - Entscheidung für `mindestmarge` (Stand prüfen, Status setzen) und `ki_angebot` (Positionen, Artikel).
- Neu:
  - `app/angebot_dienst.py`: Faktor, Kalkulation über die Sicht, Duplizieren, Versand, Annahme;
  - `app/lexware_export.py`;
  - `routers/angebote.py`, `routers/artikel.py`, `routers/produktgruppen.py`, `routers/annahme.py` (öffentlich);
  - Worker-Job `nachfass` statt Platzhalter (`worker/jobs.py`).
- MCP: lesende Werkzeuge `angebote_suchen(firma, status)` und `angebot_lesen(id)` über die REST-API, mit R-02-Filter. Schreiben gibt es über MCP nicht (T-08).
- **Tests mit Kennung** (Auswahl, je Kennung mindestens einer):
  - `[A-01]`:
    - CSV im Beispielprofil hat `windows-1252`, `;` und Dezimalkomma;
    - Text `=SUMME(A1)` wird `'=SUMME(A1)`, eine Zahlenzelle bleibt unverändert;
    - „≥“ ergibt 422;
    - ein zweiter Export ohne `erneut` ergibt 409;
    - nach dem Export ergibt eine Positionsänderung einen Fehler (DB-Trigger);
    - ein Profil mit EK-Spalte ergibt ohne `preise.ek_sehen` 403;
    - die Nummer ist `A-2627-001`, `A-2627-002`, und eine Nummer im Format `A-…` von außen scheitert.
  - `[A-02]`:
    - Reihenfolge manuell > Projekt (gleicher Vertriebsweg) > Standard > keiner (422 `preis_fehlt`);
    - ein Projektfaktor gilt nicht bei anderem Vertriebsweg;
    - CHECK `vk = round(ek × faktor, 2)`;
    - `faktoren-anwenden` lässt manuelle Werte stehen.
  - `[A-03]`:
    - unter 20 % ergibt 409 bei Versand;
    - fehlender EK ergibt Freigabe nötig;
    - leere Mindestmarge ergibt Freigabe nötig, und PATCH auf `null` ergibt 422;
    - eine Option mit Verlust ergibt Freigabe nötig;
    - nach der Freigabe ist der Versand ok;
    - eine Änderung danach setzt den Status auf `entwurf`, die alte Freigabe ist wirkungslos, und der Versand ergibt 409;
    - eine offene Freigabe wird `zurueckgezogen`;
    - ein direktes `UPDATE angebot SET status = 'versendet'` in SQL scheitert ohne Freigabe.
  - `[A-04]`:
    - gleiche Artikel zuerst;
    - Positionen von nicht sichtbaren Firmen fehlen;
    - ohne `preise.ek_sehen` gibt es kein `ek_einzel`, `faktor` oder `marge_pct`.
  - `[A-05]`:
    - neue Nummer, `vorlage_angebot_id` gesetzt;
    - Token, Lexware-Nummer, Status und Nachfass werden nicht übernommen;
    - Mengenfaktor 2 und Einzelmenge 0 lassen die Position weg;
    - Duplizieren auf eine andere sichtbare Firma geht, auf eine nicht sichtbare ergibt 404.
  - `[A-06]`:
    - Beispiel-PDF ergibt eine Freigabe mit Positionen, Faktor und geglättetem Text;
    - vor der Freigabe gibt es keine Position;
    - nach der Freigabe sind die Positionen angehängt;
    - ein Artikel mit gleicher Nummer wird verknüpft und nicht doppelt angelegt;
    - ein Artikel ohne Nummer und mit gleicher Bezeichnung ergibt 409;
    - ohne `preise.ek_sehen` ergibt der Upload 403;
    - die KI-Freigabe einer nicht sichtbaren Firma erscheint nicht in `/freigaben`;
    - `anthropic` ohne `KI_DOKUMENTE_EXTERN` ergibt 503.
  - `[A-07]`:
    - Vorlage mit `{{angebot.nummer}}` wird ersetzt;
    - dieselbe Vorlage im Mailing ergibt 422;
    - der Annahme-Link wird angehängt;
    - ohne `textvorlagen.verwalten` ergibt `POST /textvorlagen` 403;
    - ein Textbaustein wird eingefügt.
  - `[A-08]`:
    - das Pixel erhöht `oeffnungen` ohne Protokolleintrag und antwortet bei unbekanntem Token gleich;
    - die Annahme geht genau einmal, nicht nach `gueltig_bis`, nicht aus `storniert`;
    - die Annahmeseite enthält keine EK-Felder;
    - der Nachfass sendet Stufe 1 an Tag 7 und Stufe 2 an Tag 14 und danach nichts mehr;
    - ein zweiter Job-Lauf am selben Tag sendet nichts doppelt;
    - nach der Annahme ist `naechstes_nachfassen_am` NULL;
    - das Protokoll der Annahme hat `kanal = 'kunde'`.
  - `[T-06]`: Trigger-Abdeckung unverändert grün. `upgrade → downgrade → upgrade` läuft fehlerfrei.
  - `[A-03]` zusätzlich:
    - `INSERT` eines Angebots mit `status = 'versendet'` außerhalb des Imports scheitert;
    - ein `UPDATE`, das Status und Firma gleichzeitig ändert, scheitert;
    - `freigabe-anfordern` ohne `preise.ek_sehen` antwortet nie `keine_freigabe_noetig`.
  - `[A-02]` zusätzlich: 84,5 × 1,45 ergibt einen VK von 122,53 (kaufmännisch gerundet), kein CHECK-Fehler.

**Rundung (wichtig für den CHECK `angebot_position_faktor_ck`):**
- PostgreSQL `round(numeric, 2)` rundet kaufmännisch, also halb weg von null. Pythons `round()` rundet dagegen zur geraden Ziffer.
- Beispiel: 84,5 × 1,45 = 122,525. Python ergibt 122,52, PostgreSQL 122,53, und der CHECK scheitert.
- Das backend rechnet deshalb **nur** mit `Decimal(...).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)`. Das gilt für den VK und genauso für die Mengenrundung beim Duplizieren (12.7, `Decimal('1')` bzw. `Decimal('0.001')`).
- Ein Test mit dem Beispielwert ist Pflicht.

### 12.15 Historische Angebote aus dem Import [Z-01] [A-01] – Vorgabe für Phase 5

Gilt nur, wenn Datenanalyse-Frage 5 bestätigt, dass `AG…`-Nummern als Angebote angelegt werden. Sonst gibt es keine Angebotszeilen aus dem Import.

**Kennzeichen:** Die Zeilen entstehen mit `app.kanal = 'import'`. Sie sind Angebote, die in Lexware erstellt und versendet wurden. Das CRM hat sie weder kalkuliert noch freigegeben.

**Regeln im Trigger `angebot_regeln`:**
- Nur beim INSERT mit Kanal `import`: Jeder Status außer `freigabe_noetig` und `freigegeben` ist erlaubt.
- Es gibt keine Margenprüfung.
- `naechstes_nachfassen_am` bleibt NULL. Historische Angebote bekommen **keinen** automatischen Nachfass.
- Positionen dürfen beim Import auch an ein gesperrtes Angebot angehängt werden (`angebot_position_regeln`, nur INSERT mit Kanal `import`).
- Danach gelten alle Sperren wie bei jedem anderen Angebot.

**Was der Import setzt, damit die CHECKs erfüllt sind:**
- `nummer`: leer lassen. Der Trigger vergibt `A-…` aus `datum`.
- `lexware_nummer = 'AG…'`.
- `exportiert_am`: Zeitpunkt des Imports. Das Angebot liegt in Lexware, also sind die Positionen gesperrt.
- `gueltig_bis = coalesce(<aus der Liste>, datum + angebot_gueltig_tage)`.
- Bei Status `versendet`, `angenommen` oder `abgelehnt`:
  - `annahme_token = gen_random_uuid()`. Der Link wird nie verschickt, die öffentliche Seite ist also praktisch nicht erreichbar.
  - Eine digitale Annahme ist zusätzlich ausgeschlossen, sobald `gueltig_bis` vorbei ist.
- Bei `angenommen`:
  - `angenommen_am = datum` (bzw. das bekannte Datum);
  - `angenommen_name = 'laut Import (Liste 1)'`.
- Status unklar: Prüfliste (`wert_unklar`, Z-02). Es wird nicht geraten.
- `vertriebsweg_id` ist NOT NULL. Er kommt aus dem Projekt. Ohne Projekt geht die Zeile auf die Prüfliste (`pflichtfeld_fehlt`). Es gibt keinen erfundenen Standard.
- `ersteller_id`: Nutzer zum Kürzel. Unbekanntes Kürzel: Prüfliste (`kuerzel_unbekannt`), wie 3.3.

### 12.16 Nachträge aus der Abnahme Block A: Befunde B-A1 und B-A2 [K-14] [A-06] [A-08] [P-19] [T-06]

Quelle: `docs/abnahme-block-a.md`. Ziel ist die kleinste Änderung, die den Wortlaut erfüllt. **Migration 0006 ist nur für B-A2 nötig** (ein CHECK und ein Nachtrag von Daten). B-A1 kommt ohne Schemaänderung aus.

#### B-A2 – Nachfass-Mails sind der Firma zugeordnet [K-14] [A-08]

**Befund:** Der Worker-Job `nachfass` legt `email_nachricht` an, aber keinen Verlaufseintrag. Die Zuordnung einer Mail zu einer Firma läuft im Modell **nur** über `verlaufseintrag.email_nachricht_id` (Kommentar an `email_nachricht`, 3.2; `GET /emails?firma_id` und der Firmenverlauf lesen genau diese Verbindung). Deshalb fehlt die Nachfass-Mail bei der Firma. Der Erstversand (`angebot_versand.versenden`) schreibt den Eintrag, der Job nicht.

**Entscheidung:**
- **Neue Quelle `system`** in `verlaufseintrag.quelle` (Migration 0006). Bedeutung: „vom CRM selbst erzeugt, ohne dass ein Mensch es in diesem Moment ausgelöst hat“ (Worker-Jobs).
  - Nicht `manuell`: K-10 meint mit manuellen Einträgen, was ein Mensch erfasst. Eine automatische Mail darf im Verlauf nicht so aussehen, als hätte jemand sie von Hand geschrieben. (Das Mailing nutzt `manuell` zu Recht, denn dort löst ein Mensch den Versand aus.)
  - Nicht `kunde`, `outlook` o. Ä.: Die Mail kommt weder vom Kunden noch aus Outlook.
  - Das Änderungsprotokoll ist schon richtig: Der Job läuft mit `app.kanal = 'job'` (10.2). Dort ändert sich nichts.
- **Der Job schreibt je Nachfass-Mail genau einen Verlaufseintrag, wie beim Erstversand:**

| Spalte | Wert |
|---|---|
| `firma_id` | `angebot.firma_id` |
| `projekt_id` | `angebot.projekt_id` |
| `person_id` | Person des Empfängers (`mail_entwerfen(...).empfaenger.person.id`) |
| `art_id` | Verlaufsart `email` |
| `zeitpunkt` | `email_nachricht.gesendet_am` |
| `betreff` | `Angebot {nummer} Nachfass (Stufe {n}): {Betreff der Mail}` |
| `quelle` | `system` |
| `email_nachricht_id` | die neue Mail |
| `erfasst_von` | `angebot.ersteller_id` |

- **Autor:** `erfasst_von = angebot.ersteller_id`. Die Mail geht in dessen Namen hinaus (`postfach_benutzer_id`, `Reply-To`), wie beim Mailing (`erfasst_von = mailing.erstellt_von`). Dass kein Mensch sie in diesem Moment geschrieben hat, zeigt `quelle = 'system'`. Die Oberfläche zeigt dazu „automatisch (Nachfass), im Namen von {Kürzel}“. Die Sichtbarkeit hängt nicht von `erfasst_von` ab (`verlauf_sichtbar` prüft nur Firma bzw. Projekt).
- **Reihenfolge im Job** (`nachfass_dienst.ein_angebot_nachfassen`): `email_nachricht` anlegen, `flush` mit dem bestehenden Schutz gegen doppelte Stufen (UNIQUE `internet_message_id`), **dann** den Verlaufseintrag anlegen und `flush`, danach `adapter.senden`, dann `commit`. Alles in derselben Transaktion. Ein doppelter Lauf legt also keinen zweiten Eintrag an. Zusätzlich schützt `verlauf_email_firma_uk`. Scheitert der Versand, wird der Eintrag mit zurückgerollt.
- Der Betreff darf nie gleich `hand_stopp_betreff(a)` sein, denn `gestoppt_grund` sucht genau diesen Text. Das ist mit dem Präfix „Nachfass (Stufe …)“ erfüllt.
- **Kein neuer Weg für die Zuordnung.** `email_nachricht` bekommt **keine** eigene `firma_id`. Die Zuordnung bleibt an einer Stelle (Grundsatz 3.1).
- **„Letzter Kontakt“ für die KI-Bewertung [P-19]:** `ki_bewertung.py` zählt als `tage_seit_letztem_kontakt` den jüngsten Verlaufseintrag des Projekts. Eine automatische Nachfass-Mail ist kein Kontakt, sonst würde gerade das Ausbleiben einer Reaktion die Bewertung verbessern. Deshalb gilt dort für `tage_kontakt` und `kontakte_90` zusätzlich `AND v.quelle <> 'system'`. Die Prüfung, ob sich seit der letzten Bewertung etwas geändert hat (`max(greatest(erstellt_am, geaendert_am))`), bleibt, wie sie ist. Andere Kontakt-Berechnungen auf dem Verlauf gibt es nicht (Karte: nur Art `besuch`, bleibt).
- **Bestehende Nachfass-Mails** ohne Verlaufseintrag bekommt 0006 einmalig nachgetragen (siehe Skizze). Die Person bleibt dort `NULL`, weil sich der Ansprechpartner seit dem Versand geändert haben kann. Es wird nicht geraten.

#### B-A1 – Der Faktor wird auch bei neuen Produkten angewendet [A-06] [A-02]

**Befund:** Nach 12.8 Schritt 4 kam die Produktgruppe nur aus einem vorhandenen Artikel. Bei neuen Produkten hatte daher keine Zeile einen Faktor (`faktor_fehlt`), bis ein Mensch die Gruppe wählte. A-06 sagt aber „KI liest Lieferanten-PDF aus, **wendet den Faktor an**“.

**Entscheidung:** Der KI-Adapter **schlägt die Produktgruppe vor**. Mit dieser Gruppe rechnet die API den Faktor nach 12.3 wie bisher. Der Mensch bestätigt oder korrigiert in der Freigabe. **Keine Schemaänderung.**

- **Neue Methode im `KiAdapter`** (Protokoll, `_NichtKonfiguriert`, `TestAdapter`; `ollama`/`anthropic` 503 bis Phase 6):

```python
@dataclass
class GruppeAuswahl:
    code: str
    name: str

def produktgruppe_vorschlagen(self, texte: list[str], gruppen: list[GruppeAuswahl],
                              kontext: KiKontext) -> list[str | None]: ...   # gleiche Länge und Reihenfolge; Code oder None
```

  - Kein Feld im Ergebnis von `pdf_auslesen`: Der Adapter kennt die Gruppen aus der Datenbank nicht. Er bekommt sie als Liste.
  - An den Adapter gehen nur `code` und `name` der **aktiven** Produktgruppen und die geglätteten Positionstexte. Er bekommt keine Faktoren, keine Preise und keinen Lieferanten.
  - Aufgerufen wird die Methode im selben `try`-Block wie `pdf_auslesen` und `texte_glaetten`, also **nach** `dokumente_an_adapter_erlaubt`. Die Datenschutz-Sperre `KI_DOKUMENTE_EXTERN` gilt damit auch hier (12.8). `AdapterNichtKonfiguriert` ergibt 503 wie bisher.
  - Aufgerufen wird nur für Zeilen ohne Gruppe aus dem Artikel und nur, wenn es aktive Gruppen gibt. Sonst gibt es keinen Aufruf.
- **Die API prüft die Antwort:** Nur ein Code aus der übergebenen Liste zählt. Ein unbekannter Code wird für diese Zeile verworfen. Bei falscher Länge oder einem Fehler in der Antwort (keine Liste) werden alle Vorschläge verworfen. Beides ergibt den Hinweis `gruppe_vorschlag_verworfen` (je Zeile bzw. in `daten.hinweise`), analog `glaettung_verworfen`. Die Zeile bleibt dann ohne Gruppe.
- **Vorrang beim Hochladen** (`positionen_vorschlagen`): Gruppe des gefundenen Artikels > Vorschlag des Adapters > keine.
- **Herkunft nur in `freigabe.daten`**, je Zeile:
  - neues Feld `produktgruppe_quelle`: `"artikel"` | `"vorschlag"` | `null`;
  - bei `vorschlag` zusätzlich der Hinweis `gruppe_vorgeschlagen`. Die Oberfläche hebt die Gruppe dann als „vorgeschlagen, bitte prüfen“ hervor.
  - **`faktor_quelle` bleibt `standard`/`projekt`.** Unsicher ist die Gruppe, nicht der Faktor. Ein neuer Wert in `faktor_quelle` würde den CHECK aus 0005, das `Literal` in `schemas_angebote.py` und `faktoren-anwenden` (rechnet nur `standard`/`projekt` neu) brechen. Die angelegte Position braucht die Herkunft der Gruppe nicht. Der Nachweis bleibt die entschiedene Freigabe (T-06).
  - Passt keine Gruppe, gibt es zur Gruppe keinen Faktor oder fehlt der EK: wie bisher `faktor_fehlt` bzw. `ek_fehlt` ohne VK. Es wird kein Preis erfunden.
- **Vorrang beim Entscheiden** (`ki_angebot_entscheiden`, Code-Anpassung): Korrektur des Menschen > Gruppe des **tatsächlich** verknüpften Artikels > Vorschlag aus `daten`.
  - Sendet der Mensch `produktgruppe` (auch `null`), gilt sie.
  - Sonst gilt die Gruppe des verknüpften Artikels, wenn er eine hat. Wählt der Mensch also einen anderen Artikel, gewinnt dessen Gruppe und nicht der alte Vorschlag. Bisher stand `z["produktgruppe"]` vor der Gruppe des Artikels. Das war nur richtig, solange `z` die Gruppe ausschließlich aus dem Artikel hatte.
  - Sonst gilt der Vorschlag aus `daten`.
  - Ein **neu angelegter** Artikel bekommt die so ermittelte Gruppe in den Stamm. Das ist gewollt, weil ein Mensch freigegeben hat. Ein **verknüpfter** Artikel ohne Gruppe wird nicht nachträglich geändert (Stammdaten ändert man im Artikel, 12.9).
- **Test-Adapter (regelbasiert, deterministisch):**
  - Je Zeile und je übergebener Gruppe zählt er Treffer von Stichwörtern im kleingeschriebenen Text:
    - Name und Code der Gruppe (ab 4 Zeichen) als Teilwort;
    - eine **feste Stichwortliste je Code** im Adapter (wie die Abkürzungsliste beim Glätten). Sie gilt nur, wenn eine Gruppe mit diesem Code übergeben wird:
      - `leuchten`: Wörter `led`, `spot`; Teilwörter `leuchte`, `panel`, `strahler`, `downlight`, `lampe`;
      - `steuerung`: Wörter `dali`, `knx`; Teilwörter `melder`, `sensor`, `steuerung`, `dimmer`.
    - Kurze Stichwörter (unter 5 Zeichen) zählen nur als ganzes Wort, längere auch als Teil eines Wortes (`Hallenstrahler` enthält `strahler`).
    - Nicht `licht`, sonst passt „Lichtsteuerung“ auch zu `leuchten`.
  - Genau eine Gruppe mit Treffern ergibt einen Vorschlag. Keine oder mehrere ergeben `None`, es wird also nicht geraten.
  - **Erwartung mit dem Beispiel-PDF** und nur der Gruppe `leuchten` mit Standardfaktor: Zeile 1 (LED-Panel) und Zeile 2 (LED-Hallenstrahler) bekommen `leuchten`, `produktgruppe_quelle = "vorschlag"`, Faktor und VK. Zeile 3 (Bewegungsmelder), 4 (Montageschiene) und 5 (Lichtsteuerung DALI) bleiben bei `faktor_fehlt`. Ein PDF zeigt so den Vorschlag und den Rückfall.
  - Wer im Echtbetrieb eine Regel ohne KI möchte, bräuchte pflegbare Stichwörter je Produktgruppe (z. B. Spalte `produktgruppe.stichwoerter`). Das ist **nicht** Teil dieses Nachtrags, weil A-06 die KI verlangt und die echten Gruppen noch offen sind (Frage 24).

#### Vorgabe für Migration 0006 (SQL-Skizze)

In einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id`.

```sql
-- 0006_abnahme_block_a  [K-14] [A-08] [T-06]  (12.16)

-- 1. Quelle "system" für Einträge aus Worker-Jobs
ALTER TABLE verlaufseintrag DROP CONSTRAINT verlaufseintrag_quelle_check;
ALTER TABLE verlaufseintrag ADD CONSTRAINT verlaufseintrag_quelle_check CHECK (quelle IN (
  'manuell', 'import', 'outlook', 'telefonanlage', 'website', 'sprachnotiz', 'mcp', 'kunde', 'system'));
COMMENT ON COLUMN verlaufseintrag.quelle IS
  'manuell = Mensch in der Oberfläche/API, mcp = MCP, import = Excel-Import, outlook = Mailabgleich, telefonanlage, website, sprachnotiz, kunde = Kunde über Annahmeseite, system = Worker-Job (z. B. Nachfass-Mail). [K-10] [K-14] [A-08]';

-- 2. Nachtrag: vorhandene Nachfass-Mails der Firma zuordnen (idempotent)
INSERT INTO verlaufseintrag (firma_id, projekt_id, person_id, art_id, zeitpunkt, betreff, quelle,
                             email_nachricht_id, erfasst_von)
SELECT a.firma_id, a.projekt_id, NULL,
       (SELECT id FROM auswahlwert WHERE liste = 'verlaufsart' AND code = 'email'),
       m.gesendet_am,
       format('Angebot %s Nachfass (Stufe %s): %s', a.nummer,
              substring(m.internet_message_id FROM '^<angebot-[0-9]+-nachfass-([0-9]+)@'), coalesce(m.betreff, '')),
       'system', m.id, a.ersteller_id
FROM email_nachricht m
JOIN angebot a ON a.id = m.angebot_id
WHERE m.richtung = 'ausgehend'
  AND m.internet_message_id ~ '^<angebot-[0-9]+-nachfass-[0-9]+@'
  AND NOT EXISTS (SELECT 1 FROM verlaufseintrag v WHERE v.email_nachricht_id = m.id);
```

**Downgrade:** Abbruch mit Meldung, wenn Zeilen mit `quelle = 'system'` existieren (Muster aus 0005, keine stille Löschung von Verlauf). Sonst den CHECK auf den Stand von 0005 zurücksetzen und `COMMENT ON COLUMN verlaufseintrag.quelle IS NULL`.

**Keine neue Tabelle, keine neue Spalte.** Der Protokoll-Trigger deckt `verlaufseintrag` schon ab. Der Nachtrag erscheint dort mit Kanal `job`.

#### Code-Anpassungen (backend), die zu 12.16 gehören

- `nachfass_dienst.py`: Verlaufseintrag wie oben, an der beschriebenen Stelle. `Verlaufseintrag` ist schon importiert.
- `ki_bewertung.py`: `tage_kontakt` und `kontakte_90` ohne `quelle = 'system'`.
- `integrationen/ki/__init__.py`: `GruppeAuswahl`, `produktgruppe_vorschlagen` im Protokoll, in `_NichtKonfiguriert` (503) und im `TestAdapter` (Stichwortregel oben, z. B. in `integrationen/ki/pdf.py` neben der Glättung).
- `lieferanten_pdf.py`:
  - `pdf_hochladen`: aktive Gruppen laden und `produktgruppe_vorschlagen` im selben `try` aufrufen;
  - `positionen_vorschlagen`: Vorrang Artikel > Vorschlag, `produktgruppe_quelle`, Hinweise `gruppe_vorgeschlagen` und `gruppe_vorschlag_verworfen`;
  - `ki_angebot_entscheiden`: Vorrang Korrektur > Artikel > Vorschlag (oben).
- Oberfläche: Beschriftung der Quelle `system` im Verlauf („automatisch“). In der KI-Freigabe wird eine vorgeschlagene Gruppe markiert.
- `docs/handbuch` bzw. `ABNAHME.md`: K-14 nennt die Nachfass-Mail; A-06 nennt den Gruppenvorschlag.

#### Tests mit Kennung (Auswahl)

- `[K-14] [A-08]`:
  - Nach Stufe 1 steht die Nachfass-Mail in `GET /emails?firma_id=` und im Firmenverlauf (Art `email`, Quelle `system`, Person = Empfänger, `erfasst_von` = Ersteller);
  - ein doppelter Lauf ergibt genau einen Eintrag;
  - scheitert der Mail-Adapter, gibt es weder Mail noch Eintrag;
  - `gestoppt_grund` bleibt `null` bzw. unverändert.
- `[P-19]`: Eine Nachfass-Mail ändert weder `tage_seit_letztem_kontakt` noch die Zahl der Kontakte in 90 Tagen.
- `[A-06]`:
  - Beispiel-PDF ohne vorhandene Artikel, Gruppe `leuchten` mit Standardfaktor: Zeilen 1 und 2 haben Gruppe, Faktor (`standard`), VK und `gruppe_vorgeschlagen`. Die übrigen Zeilen haben `faktor_fehlt`;
  - ein Adapter, der einen unbekannten Code liefert, ergibt `gruppe_vorschlag_verworfen` und keine Gruppe;
  - beim Entscheiden gewinnt eine Korrektur der Gruppe; ein anders gewählter Artikel mit Gruppe gewinnt gegen den Vorschlag;
  - ein neu angelegter Artikel trägt die bestätigte Gruppe;
  - `anthropic` ohne `KI_DOKUMENTE_EXTERN` ergibt weiter 503, ohne dass der Adapter aufgerufen wird.
- `[T-06]`: `upgrade → downgrade → upgrade` läuft auf leerer Datenbank fehlerfrei.

**Folgen für die Abnahmetests (Hinweis an den tester):**
- `test_abnahme_a08_befund_nachfass_mail_beim_kunden_sichtbar` ist ein strikter `xfail`. Nach der Umsetzung schlägt er als XPASS fehl. Er wird zu einem normalen Test.
- `test_abnahme_a06_ohne_artikel_kein_faktor_ohne_zuordnung` erwartet das alte Verhalten (kein Faktor ohne Artikel). Er ist an 12.16 anzupassen: ohne passende Gruppe weiterhin `faktor_fehlt`, mit passender Gruppe ein Vorschlag.
- Entwicklertests, die das Beispiel-PDF mit einer Gruppe `leuchten` auslesen und `faktor_fehlt` bzw. die genaue Hinweisliste erwarten, prüft der backend beim Umsetzen: `tests/test_a06_lieferanten_pdf.py` (Erwartung um Zeile 125), `tests/test_a_scheibe_c_klaerungen.py` (um Zeile 127).

---

## 13. Nachträge Phase 4 (Block B)

Agent: architekt · Stand 22.12.2026 · Anlass: Start von Block B (B-01 bis B-03) und Rest von P-18 (Garantieablauf je Lieferung, Lieferung in der Reklamation).
Grundsatz: Die Tabellen `bestellung`, `lieferung`, `rechnung` und `reklamation` aus 0001 bleiben. Es gibt **keine neue Tabelle**, der Pflicht-Test zur Trigger-Abdeckung (10.1) ist also nicht betroffen. Alle Änderungen kommen als **Revision 0007** (`backend/alembic/versions/0007_block_b.py`), geschrieben vom backend-Agenten nach der Vorgabe in 13.14. Die Endpunkte stehen in `backend/API-VERTRAG.md`, Abschnitt „# Block B“. Jeder Startwert gilt, bis Samuel entscheidet (neue Fragen 33–37 in Abschnitt 9).

**Wichtigste Regel des Blocks (wie Block A):** Nummer, Status, Storno, Aufteilung der Beträge, Garantieende und die Bindung der Reklamation an die Lieferung prüft die **Datenbank** (Trigger, CHECK, generierte Spalte aus 0007). Die API prüft dasselbe vorher, um gute Fehlermeldungen zu liefern (409/422 statt 500).

### 13.1 Eine Regel für Werte, die von einem Bezug kommen [B-01] [B-02] [P-18] – Grundsatz 3.1

An vier Stellen hängt ein Datensatz an einem anderen: Bestellung → Angebot, Bestellung → Projekt, Lieferung → Bestellung, Reklamation → Lieferung. Für jeden Wert, der vom Bezug kommen könnte, gilt **genau eine** von zwei Regeln:

| Regel | Wann | Speicherung | Beispiele |
|---|---|---|---|
| **Erben** | Der Wert kann fachlich **nicht** abweichen. | Spalte bleibt `NULL` = „wie im Bezug“. Gesetzt wird sie nur, wenn sie wirklich abweicht. Die Datenbank sichert das: bei der Reklamation mit CHECK, bei der Lieferung mit dem Trigger `lieferung_regeln` (ein gleicher Wert wird beim Schreiben der Lieferung zu NULL). Gelesen wird `coalesce(eigener Wert, Wert des Bezugs)`. | `lieferung.projekt_id` (NULL = Projekt der Bestellung); `reklamation.projekt_id` und `reklamation.lieferant_firma_id` bei gesetzter `lieferung_id` (immer NULL, kommen aus der Lieferung) |
| **Vorschlag + eigene Angabe** | Der Wert ist eine eigene Tatsache dieses Datensatzes und darf abweichen. | Die API füllt ihn beim Anlegen vor (Momentaufnahme wie 11.2 und 12.3). Danach ist er unabhängig vom Bezug. | `bestellung.kunde_firma_id`, `verkaeufer_id`, `projekt_id`, `vk_netto`, `ek_netto` aus dem Angebot; `lieferung.garantie_monate` aus `garantie_monate_standard`; `rechnung.projekt_id` aus der Bestellung |

Ein Wert, der weder abweicht noch vorgeschlagen wird, wird nicht gespeichert, sondern abgeleitet (Sicht, generierte Spalte): Lieferstatus „teilgeliefert“, Marge, Garantieende, Geschäftsjahr.

**Warum `lieferung.projekt_id` erbt:** Der vorhandene Code (`fristen_dienst.garantie_pruefen`, `routers/benachrichtigungen.py`) liest schon `coalesce(l.projekt_id, bs.projekt_id)`. Ändert sich das Projekt der Bestellung, folgen alle Lieferungen ohne eigene Zuordnung automatisch. Eine Kopie würde dann veralten.

### 13.2 Beträge: Bestellung führt, Lieferung trägt nur einen Anteil [B-01] [B-02] [R-02]

- **`bestellung.ek_netto` und `vk_netto` sind führend.** Sie sind der Bestellwert aus B-01 und die einzige Grundlage für B-03 (Summen, Vorjahresvergleich) und für spätere Auswertungen nach Auftragseingang (W-01/W-02, falls Frage 4 so entschieden wird).
- **`lieferung.ek_netto` und `vk_netto` heißen fachlich „Anteil am Bestellwert“.** Sie sind keine Kopie, sondern die Aufteilung des Bestellwerts auf Projekte (B-02: Teillieferung → richtiges Projekt).
  - Optional. `NULL` = „nicht aufgeteilt“.
  - Ein Anteil ist nur erlaubt, wenn der entsprechende Bestellwert gesetzt ist.
  - **Summe der Anteile ≤ Bestellwert**, getrennt für EK und VK. Gleichheit wird nicht verlangt, weil weitere Lieferungen ausstehen können. Prüfung: verzögerter Constraint-Trigger `lieferung_anteil_pruefen` am Ende der Transaktion (wie `projekt_provision`, 3.2), ausgelöst durch Änderungen an `lieferung` **und** an den Beträgen von `bestellung`. Fehler: 422 `anteil_zu_hoch` mit `details: {feld, summe, bestellwert}`.
  - **Rest** = Bestellwert − Σ Anteile. Er gehört zum Projekt der Bestellung (`bestellung.projekt_id`, auch NULL = ohne Projekt).
  - Neue Sicht **`v_bestellung_projekt`** (13.14): VK und EK je Bestellung und Projekt. Jeder Anteil zählt beim wirksamen Projekt seiner Lieferung, der Rest beim Projekt der Bestellung. Der Projekt-Detail-Reiter „Bestellungen“ zeigt daraus den Wert für dieses Projekt. Eine Lieferung mit Projekt, aber ohne Anteil, zeigt „Wert nicht aufgeteilt“.
- **Pflichtangaben (Startwert, Frage 37):** `vk_netto` ist Pflicht (≥ 0). `ek_netto` ist optional. Grund: Personen ohne `preise.ek_sehen` müssen Bestellungen anlegen können (R-02 gegen B-01). Fehlt der EK, zeigt die Liste bei Personen mit `preise.ek_sehen` „EK fehlt“, und die Marge bleibt leer. In der Datenbank bleiben beide Spalten nullable, damit der Import (Phase 5) unvollständige Zeilen nicht verwirft (sie kommen dann auf die Prüfliste, `pflichtfeld_fehlt`).
- **Marge** wird nie gespeichert: `marge_eur = vk_netto − ek_netto`, `marge_pct = marge_eur / vk_netto × 100` (NULL bei fehlendem EK oder `vk_netto = 0`). Eine Umsetzung: Sicht `v_bestellung_kennzahlen` (13.14).

### 13.3 Status: gespeichert wird nur, was ein Mensch entscheidet [B-01] [B-02]

**Entscheidung:** `bestellung.status` hat ab 0007 nur noch die Werte **`offen`**, **`geliefert`** und **`storniert`**. „Teilgeliefert“ wird nicht gespeichert, sondern abgeleitet.
- `geliefert` heißt „vollständig geliefert, keine weitere Lieferung erwartet“. Das lässt sich nicht ableiten, weil `lieferung` keine Mengen hat (nur `umfang` als Text und einen optionalen Anteil). Ein Mensch entscheidet es, darum wird es gespeichert.
- **Abgeleiteter `lieferstatus`** (Sicht `v_bestellung_kennzahlen`, API-Feld): `storniert` → `storniert`; `geliefert` → `geliefert`; `offen` mit mindestens einer Lieferung → `teilgeliefert`; sonst `offen`.
- Neue Spalte **`storno_grund text`**. CHECK: `status = 'storniert'` genau dann, wenn `storno_grund` nicht leer ist.

**Übergänge** (Trigger `bestellung_regeln`, Ausnahme nur beim INSERT mit `app.kanal = 'import'`):

| von \ nach | offen | geliefert | storniert |
|---|---|---|---|
| offen | – | nur mit mindestens einer Lieferung (409 `keine_lieferung`) | nur **ohne** Lieferungen, mit Grund (409 `bestellung_hat_lieferungen`) |
| geliefert | ja (es kommt doch noch etwas) | – | nein |
| storniert | Endstatus | | |

- Die Oberfläche bietet beim Anlegen einer Lieferung „Das war die letzte Lieferung“ an. Die API setzt dann im selben Aufruf `status = geliefert`.
- **Rest einer teilgelieferten Bestellung fällt weg:** Status `geliefert` setzen und die Beträge der Bestellung auf das Gelieferte korrigieren. Das Änderungsprotokoll hält den alten Wert fest (T-06). Ein „teilstorniert“ gibt es nicht. Teil von Frage 37.
- Eine Lieferung zu einer stornierten Bestellung lehnt die Datenbank ab (409 `bestellung_storniert`). Eine Lieferung zu einer gelieferten Bestellung ist erlaubt (Nachlieferung, Ersatz), der Status bleibt.
- Die letzte Lieferung einer `geliefert`-Bestellung lässt sich nicht löschen (409 `bestellung_geliefert`, zuerst auf `offen` setzen).

### 13.4 Stornieren statt löschen [B-01] [T-06]

- **Es gibt kein `DELETE /bestellungen/{id}`.** Eine Bestellnummer, die einmal vergeben ist, bleibt sichtbar. Eine Fehleingabe wird storniert (Grund z. B. „Fehleingabe“). So entsteht keine Lücke in der Bestellliste, und der Vorgang bleibt mit Grund nachvollziehbar (T-06).
- **Lieferungen** dürfen gelöscht werden (Fehleingabe), außer eine Reklamation verweist auf sie (409 `lieferung_in_reklamation`) oder es ist die letzte einer gelieferten Bestellung (13.3). Das Protokoll behält die gelöschte Zeile (T-06).
- **Zweite Sicherung in der Datenbank:** `lieferung.bestellung_id` wird von `ON DELETE CASCADE` auf **`ON DELETE RESTRICT`** umgestellt. Ein Fremdschlüsselfehler (auch von `reklamation.lieferung_id`) wird in der API auf den passenden 409-Code abgebildet, nie 500.
- Stornierte Bestellungen bleiben in der Liste (Filter `status`), zählen aber **nicht** in Summen und Vorjahresvergleich (13.7) und nicht im Garantie-Job (13.9).
- **Gesperrt nach Storno:** alle Felder außer `notiz` und `zusatzfelder` (409 `bestellung_storniert`).

### 13.5 Nummer, Geschäftsjahr, Import-Vorbereitung [B-01] [B-03] [Z-01]

**Heute (0001):** Der Trigger läuft nur beim INSERT. Eine mitgegebene Nummer wird ohne Prüfung übernommen und erhöht den Zähler **nicht**. Eine spätere CRM-Nummer könnte dann an der UNIQUE-Bedingung scheitern. Die Nummer ist änderbar.

**0007 (ohne Raten entscheidbar):**
- **Die Nummer ist unveränderlich.** Der Trigger läuft zusätzlich bei `UPDATE OF nummer` und lehnt jede Änderung ab.
- **`POST /bestellungen` nimmt keine Nummer an** (422 `validierung`). Eine mitgegebene Nummer kommt nur vom Import oder von den Beispieldaten (`app.kanal` `import` bzw. `job`). Sonst lehnt der Trigger sie ab.
- **Eine mitgegebene Nummer im Format `B-JJJJ-NNN` erhöht den Zähler:** `nummernkreis.letzte_nummer = GREATEST(letzte_nummer, NNN)` für das Geschäftsjahr aus `JJJJ` (z. B. `2627` → 2026). Das setzt die Vorgabe aus 3.2 um („Der Import setzt `letzte_nummer` auf die höchste vorhandene Nummer“), und zwar zeilenweise und unabhängig von der Reihenfolge.
- **Kein „Format reserviert“ wie bei Projekt (11.1) und Angebot (12.2).** Das Beispiel `B-2627-001` steht in B-01 selbst. Es ist gut möglich, dass die Excel-Bestellliste schon so nummeriert. Dann übernimmt der Import die Nummern unverändert, und das CRM zählt danach weiter.
- **Geschäftsjahr fest:** Eine Änderung von `bestelldatum`, die das Geschäftsjahr wechselt, lehnt der Trigger ab (422 `geschaeftsjahr_wechsel`). Grund: Die Nummer trägt das Geschäftsjahr. Innerhalb des Geschäftsjahres ist das Datum änderbar. Korrektur über das Jahr hinweg: stornieren und neu anlegen.
- Das Geschäftsjahr der neuen Nummer kommt wie bisher aus `bestelldatum` (DEFAULT in der API: heute).

**Phase 5 (nicht jetzt):** Der CHECK `^B-[0-9]{4}-[0-9]{3,}$` bleibt. Haben die alten Nummern der Liste 3 ein **anderes** Format, entscheidet die Datenanalyse von Liste 3 mit Samuel (Frage 36) zwischen:
- (a) alte Nummer als eigene Spalte (z. B. `bestellung.import_nummer`, UK wenn gesetzt), `nummer` neu per Trigger aus `bestelldatum`. Das ist das Muster aus 12.15 (`lexware_nummer` neben `A-…`).
- (b) CHECK um das alte Format erweitern, Nummer unverändert.
Bis dahin lehnt der CHECK fremde Formate ab, und der Import legt solche Zeilen nicht an. Es wird nicht geraten.

### 13.6 Kunde, Lieferant, Projekt: Prüfungen [B-01] [B-02] [K-01] [K-04] [R-02]

**Nur bestehende Firmen.** `kunde_firma_id` und `lieferant_firma_id` zeigen auf `firma`. Leads und offene Firmenvorschläge (`freigabe` Typ `firma_anlage`) sind nicht wählbar. Erst die Freigabe legt die Firma an (K-04). Unbekannte Firma: 422 `firma_unbekannt`. Kunde und Lieferant dürfen nicht dieselbe Firma sein (422 `validierung`, CHECK `bestellung_firmen_ck`).
- Der **Kunde** muss für die Person sichtbar sein (R-02), sonst 422 `firma_unbekannt`.
- Der **Lieferant** muss nur existieren und den Typ `lieferant` haben. Er muss **nicht** sichtbar sein. Grund: `firma_sichtbar` ohne `firma.lesen_alle` umfasst fast nie Lieferanten (nur betreute Firmen und Beteiligte eigener Projekte). Wem R-02 `firma.lesen_alle` entzieht, könnte sonst keine Bestellung anlegen (B-01). R-02 schützt Kunden, und der Lieferant einer Bestellung wird ohnehin mit Id und Name gezeigt (13.10).
- **Auswahlliste für den Lieferanten:** neuer Endpunkt `GET /lieferanten?suche=&limit=` (Recht `bestellung.bearbeiten` oder `angebot.bearbeiten`). Er liefert nur `{id, name, ort}` aller Firmen mit Typ `lieferant`, ohne Zeilenfilter. Weitere Daten des Lieferanten gibt es nur über `/firmen/{id}` mit Sichtbarkeit.

**Lieferant:** Die Firma muss den Firmentyp `lieferant` haben, sonst 422 `kein_lieferant`. Die Auswahl in der Oberfläche nutzt `GET /lieferanten`. Wer `firma.bearbeiten` hat, kann im Dialog „als Lieferant kennzeichnen“ (vorhandener Firmen-Endpunkt für Typen). Es gibt keine stille Ergänzung, weil eine falsch gewählte Firma sonst zum Lieferanten würde.

**Kunde (Startwert, Frage 33):**
- Jede bestehende Firma ist als Kunde wählbar. Kunde einer Bestellung kann auch der **Elektriker** sein, über den fakturiert wird (P-04, `vertriebsweg = elektriker`). Darum wird ein Partner-Typ nicht verändert.
- Hat die Firma weder den Typ `kunde` noch einen Partner-Typ (`partner_*`), ergänzt die API den Typ `kunde` in derselben Transaktion. Das gilt auch für eine Firma, die nur `interessent` oder nur `lieferant` ist (Firmen haben mehrere Typen, K-01). Die Antwort enthält den Hinweis `typ_kunde_ergaenzt`. Wer bestellt, ist Kunde.
- `interessent` wird **nicht** entfernt, und der Kundenstatus (K-08) wird nicht geändert. Beides entscheidet ein Mensch.

**Projekt:**
- Das Projekt muss sichtbar sein (422 `projekt_unbekannt`) und darf nicht in der Phase `verloren` sein (422 `projekt_verloren`). Abgeschlossene Projekte sind erlaubt, gerade für Nachbestellungen.
- **Der Kunde muss am Projekt beteiligt sein, in irgendeiner Rolle** (422 `kunde_nicht_beteiligt`). Nicht nur als Auftraggeber, wegen des Elektriker-Falls. So bleibt P-02 („an welchen Projekten war die Firma beteiligt“) richtig.
  - Mit `kunde_beteiligen: {"rolle": "<code projektrolle>"}` legt die API die Beteiligung im selben Aufruf an. Das verlangt zusätzlich `projekt.bearbeiten`.
- **Nachbestellung ohne Projekt** (B-02): `projekt_id = NULL` ist immer erlaubt. Die einzelnen Lieferungen können trotzdem einem Projekt zugeordnet werden (13.8).
- Das Projekt der Bestellung ist nachträglich änderbar (auch auf NULL), solange sie nicht storniert ist. Lieferungen ohne eigene Zuordnung folgen (13.1). Das Protokoll hält den Wechsel fest.
- Eine Bestellung ändert die Projektphase **nicht** automatisch (wie Frage 32): P-03/P-08 verlangen bei „Auftrag“ Wiedervorlage und Verantwortlichen. Ist das Projekt noch in einer Pipeline-Phase, enthält die Antwort den Hinweis `projekt_phase_pruefen`, und die Oberfläche bietet „Projekt auf Auftrag setzen“ an.

**Kunde und Lieferant sind nach der ersten Lieferung fest** (409 `bestellung_hat_lieferungen`). Sonst würden Garantie, Reklamation (13.9) und Anteile auf eine andere Firma wandern.

**Verkäufer:** Pflicht in der API (422 `verkaeufer_fehlt`; DB nullable wegen Import). Muss ein aktiver Benutzer sein (422 `benutzer_unbekannt`). Vorschlag in dieser Reihenfolge: Verantwortlicher des Projekts → Ersteller des Angebots → die anlegende Person, wenn `ist_verkaeufer`. Er ist eine eigene Angabe der Bestellung (13.1) und darf vom Projekt abweichen.

### 13.7 Liste, Filter und Vorjahresvergleich [B-03] [R-02] – Frage 34, Startwert

**Geschäftsjahr:** `gj` ist das Startjahr (2026 = 1.7.2026–30.6.2027), wie bei `rechnung` und in `geschaeftsjahr()`. Die Oberfläche zeigt „2026/27“. Grundlage ist immer `bestelldatum`.

**Filter (Liste und Vergleich gleich):** `gj`, `kunde_id`, `lieferant_id`, `firma_id` (als Kunde **oder** Lieferant, für den Reiter in Firma-Detail), `projekt_id` (Projekt der Bestellung **oder** wirksames Projekt einer Lieferung, für den Reiter in Projekt-Detail), `ohne_projekt=true`, `verkaeufer_id`, `konzern_id` (Konzern des Kunden), `lieferstatus` (wiederholbar), `suche` (Nummer, Konditionen, Firmenname von Kunde oder Lieferant), `datum_von`/`datum_bis`. Dazu immer der Zeilenfilter R-02 (13.10).

**Vorjahresvergleich (Startwert, Frage 34):**
- Eigener Endpunkt `GET /bestellungen/vergleich` mit denselben Filtern (eine `Seite[]` hat kein Feld für Summen).
- **Kennzahlen** je Zeitraum: Anzahl, Summe VK, Summe EK, Marge € und Marge % (EK und Marge nur mit `preise.ek_sehen`), dazu `anzahl_ohne_ek`. Die Marge rechnet nur über Bestellungen **mit** EK (sonst würde ein fehlender EK als Marge zählen). Veränderung absolut und in Prozent, bei Marge % in Prozentpunkten.
- **Zeitraum:**
  - Laufendes Geschäftsjahr: **gleicher Zeitraum**. 1.7. bis Stichtag gegen 1.7. bis zum selben Tag im Vorjahr. Sonst vergleicht man ein halbes Jahr mit einem ganzen.
  - Abgeschlossenes Geschäftsjahr: ganzes Jahr gegen ganzes Vorjahr.
  - Mit `vergleich=ganzes_jahr` bzw. `vergleich=zeitraum` lässt sich das umschalten.
  - Stichtag aus `stichtag_oder_heute` (testbar). Der 29.2. wird im Vorjahr zum 28.2.
- **Monatsreihe** Juli bis Juni (aktuell und Vorjahr) für ein Diagramm, nur VK, Anzahl und (mit `preise.ek_sehen`) Marge.
- **Stornierte Bestellungen zählen nie.**
- **Eine Umsetzung:** Die Summen rechnet nur `app/bestellung_dienst.py` (`kennzahlen(sitzung, filter, von, bis)`) auf der Sicht `v_bestellung_kennzahlen`. Liste, Vergleich, MCP und später W-01/W-02 (Frage 4) nutzen diese Funktion.

### 13.8 Lieferungen und Teillieferungen [B-02] [P-18]

- **`lieferung.projekt_id`** erbt (13.1): `NULL` = Projekt der Bestellung. Sendet die Oberfläche das Projekt der Bestellung, wird `NULL` gespeichert (API und Trigger `lieferung_regeln`). Gesetzt wird nur ein **abweichendes** Projekt.
  - Wirksames Projekt = `coalesce(lieferung.projekt_id, bestellung.projekt_id)`.
  - Ein abweichendes Projekt darf **ein anderes Projekt desselben Kunden** sein: Der Kunde der Bestellung muss daran beteiligt sein (422 `kunde_nicht_beteiligt`, wie 13.6). Es muss sichtbar und nicht `verloren` sein.
  - Auch bei einer Bestellung ohne Projekt kann jede Lieferung einem Projekt zugeordnet werden (Nachbestellung, die später einem Projekt dient).
  - Nachträglich änderbar, auch zurück auf NULL. Reklamationen zu dieser Lieferung folgen automatisch (13.9).
  - Wird später das Projekt der **Bestellung** auf dasselbe Projekt gesetzt, darf die gespeicherte Zuordnung gleich sein. Es gibt keine automatische Umschreibung der Lieferungen. Erst beim nächsten Schreiben der Lieferung wird sie zu NULL. Das Ergebnis (wirksames Projekt) ist in beiden Fällen gleich.
- Felder: `lieferdatum` (Pflicht, nicht vor `bestelldatum`: 422 `lieferdatum_vor_bestellung`), `lieferschein_nr`, `umfang` (was geliefert wurde, Text), Anteil `ek_netto`/`vk_netto` (13.2), `garantie_monate`.
- **`lieferschein_nr`** ist je Bestellung eindeutig, wenn gesetzt (Teilindex, 409 `lieferschein_doppelt`). Das verhindert doppelt erfasste Lieferungen.
- Neuer Index auf `lieferung.bestellung_id`.

### 13.9 Garantie und Reklamation [P-18] – Frage 35, Startwert; Vormerkung aus 11.5 entschieden

**`garantie_bis` wird eine generierte Spalte:**
`garantie_bis date GENERATED ALWAYS AS ((lieferdatum + make_interval(months => garantie_monate::int))::date) STORED`.
- Damit ist das Ende keine zweite Angabe mehr (3.1). Eingegeben werden nur `lieferdatum` und `garantie_monate`.
- `garantie_monate` wird **NOT NULL** (0 = keine Garantie; dann ist `garantie_bis` = `lieferdatum`, und der Job erinnert nicht, siehe unten). `POST` ohne Wert übernimmt `einstellung.garantie_monate_standard` (Startwert 24, 11.2) als Vorschlag. Ist die Einstellung leer: 422 `garantie_monate_fehlt`.
- Der Ausdruck ist IMMUTABLE (`date + interval` ergibt `timestamp`, `make_interval` und der Cast auf `date` sind IMMUTABLE). Der backend prüft das in der Migration (ein Fehler dort bricht 0007 ab). Monatsende: 31.1. + 1 Monat = 28./29.2. (PostgreSQL-Regel).
- API und ORM senden `garantie_bis` nie (`Computed` in SQLAlchemy, nach dem Insert lesen). Ein gesendetes Feld `garantie_bis` ergibt 422 `validierung`.
- **Garantiebeginn (Startwert, Frage 35):** ab **Lieferdatum**. Läuft die Garantie bei EcoCan ab Inbetriebnahme oder Abnahme, braucht es ein weiteres Datum je Lieferung. Das ist dann eine kleine Migration, es wird jetzt nicht geraten.

**Garantie-Job (`fristen_dienst.garantie_pruefen`) bleibt gültig.** `coalesce(garantie_bis, …)` liefert dasselbe. Anpassungen ohne Migration:
- nur `garantie_monate > 0`;
- nur Bestellungen mit `status <> 'storniert'` (heute ohnehin ohne Lieferungen, 13.3, aber als Sicherung);
- der Ausdruck darf auf `l.garantie_bis` vereinfacht werden.

**Reklamation wählt eine Lieferung:**
- `reklamation.lieferung_id` ist ab Block B auswählbar. Die Auswahl kommt aus `GET /lieferungen?firma_id=&projekt_id=` (Firma als Kunde der Bestellung **oder** am wirksamen Projekt beteiligt).
- **Erben (13.1):** Ist `lieferung_id` gesetzt, sind `reklamation.projekt_id` und `reklamation.lieferant_firma_id` **NULL** (neuer CHECK `reklamation_lieferung_ck`). Projekt und Lieferant kommen aus der Lieferung: wirksames Projekt der Lieferung, Lieferant der Bestellung. Sendet die Oberfläche dieselben Werte mit, verwirft die API sie. Andere Werte ergeben 422 `lieferung_passt_nicht` mit `details.feld`.
- **Firma der Reklamation:** Sie bleibt eine eigene Angabe (`firma_id` NOT NULL), denn oft meldet der Endkunde, während die Bestellung beim Elektriker liegt. Geprüft wird: `reklamation.firma_id` = Kunde der Bestellung **oder** am wirksamen Projekt der Lieferung beteiligt. Sonst 422 `lieferung_passt_nicht` (`feld: firma_id`). Es gibt **keine** strikte Gleichheit mit dem Kunden der Bestellung.
- Die Lieferung muss sichtbar sein (422 `lieferung_unbekannt`). Wird die Lieferung wieder entfernt (`lieferung_id: null`), schreibt die API die bisher geerbten Werte in `projekt_id` und `lieferant_firma_id`, sofern nichts anderes gesendet wird. So geht keine Angabe verloren.
- Weil Kunde und Lieferant der Bestellung nach der ersten Lieferung fest sind (13.6), bleibt diese Prüfung gültig. Ändert sich das Projekt der Lieferung, folgt die Reklamation automatisch.
- **Sichtbarkeit und Filter der Reklamation** nutzen das wirksame Projekt `coalesce(r.projekt_id, wirksames Projekt der Lieferung)`. Das ist eine Code-Anpassung in `routers/reklamationen.py` (`reklamation_sichtbar`, Filter `projekt_id`, Ausgabe).
- **Ausgabe:** `lieferung: {id, lieferdatum, lieferschein_nr, bestellung: {id, nummer}, garantie_bis}`, dazu `projekt` und `lieferant` (bei Lieferung abgeleitet, `aus_lieferung: true`) und `in_garantie` (abgeleitet: `garantie_monate > 0 AND gemeldet_am <= garantie_bis`, sonst `false`; `null` ohne Lieferung). Die Oberfläche zeigt bei `art = garantiefall` und `in_garantie = false` einen Hinweis. Abgelehnt wird nicht, denn das entscheidet ein Mensch.

### 13.10 Rechte, Sichtbarkeit, EK-Schutz, Protokoll [R-01] [R-02] [T-06]

**Keine neuen Rechte.** Geprüft in `schema.sql`, Abschnitt 20: `bestellung.bearbeiten` gibt es seit 0001 (GF, Verkauf, Innendienst; nicht externe Akquise). 0007 ändert nur Bezeichnung und Kennungen: „Bestellungen und Lieferungen bearbeiten“, `B-01, B-02, B-03, P-18`.

| Bereich | Lesen | Schreiben |
|---|---|---|
| Bestellungen, Lieferungen, Vergleich | sichtbar (unten) | `bestellung.bearbeiten` |
| Bestellung aus Angebot (13.11) | – | `bestellung.bearbeiten`, Angebot sichtbar |
| `kunde_beteiligen` | – | zusätzlich `projekt.bearbeiten` |
| Reklamation mit Lieferung | wie Block P | `projekt.bearbeiten` (wie Block P) |
| `rechnung.bestellung_id` (13.11) | wie Block P | `rechnung.bearbeiten` |
| Dokumente mit `bestellung_id` (Spalte seit 0001) | wie die Bestellung | `bestellung.bearbeiten` |
| Auswahlliste `GET /lieferanten` (nur `id`, `name`, `ort`, ohne Zeilenfilter, 13.6) | `bestellung.bearbeiten` oder `angebot.bearbeiten` | – |

**Kein `bestellung.lesen`** (wie 11.9 und 12.1). Eine Bestellung ist sichtbar, wenn **eines** gilt: Kunde sichtbar (`firma_sichtbar`), Projekt der Bestellung sichtbar, wirksames Projekt einer ihrer Lieferungen sichtbar, oder man ist selbst Verkäufer der Bestellung. Sonst 404.
- **Lieferant in einer sichtbaren Bestellung:** Name und Id werden immer gezeigt (er ist Teil der Bestellliste, B-01), wie heute bei `reklamation.lieferant`. Verlinkt wird nur, wenn die Firma sichtbar ist (`lieferant.sichtbar: false`). Für die **Auswahl** beim Anlegen genügt Typ `lieferant`, Sichtbarkeit ist nicht nötig (`GET /lieferanten`, 13.6).

**Ohne `preise.ek_sehen` (R-02):** Die API **entfernt** (Felder fehlen ganz):
- an der Bestellung: `ek_netto`, `marge_eur`, `marge_pct`, `ek_aufgeteilt`;
- an der Lieferung: `ek_netto`;
- im Vergleich: `ek_netto`, `marge_eur`, `marge_pct`, `anzahl_ohne_ek` und die Veränderungen dieser Werte, ebenso in der Monatsreihe;
- im Bestellvorschlag aus dem Angebot (13.11): alle EK-Werte und `anzahl_ohne_ek`;
- in `GET /protokoll` für `tabelle IN ('bestellung', 'lieferung')`: `ek_netto` in `alt`/`neu`.
- **Kein Orakel über Sortierung und Filter** (wie 12.10): `sortierung` nach `ek_netto`, `marge_eur` oder `marge_pct` und Filter auf EK oder Marge ergeben 403 `ek_recht_noetig`.
- **Eingaben:** `ek_netto` (Bestellung und Lieferung) ergibt 403 `ek_recht_noetig`. `PATCH` lässt einen verborgenen EK unverändert. Bei einer Bestellung aus einem Angebot übernimmt der Server den EK aus dem Angebot, ohne ihn zu zeigen (wie 12.10).
- `anteil_zu_hoch` beim **EK** meldet ohne `preise.ek_sehen` keine Beträge in `details` (nur `feld`).

**Änderungsprotokoll (T-06):** `bestellung` und `lieferung` haben den Trigger seit 0001. Es wird nichts ausgeblendet. Die generierte Spalte `garantie_bis` erscheint in `alt`/`neu`; das ist gewollt, sie zeigt den Stand zum Zeitpunkt der Änderung. Kanal wie bisher (`web`, `api`, `job`, `import`).

### 13.11 Bestellung aus einem angenommenen Angebot, Rechnungen, Lexware [A-01] [B-01] [P-10]

**Ja, eine Bestellung lässt sich aus einem Angebot anlegen**, und zwar nur aus einem Angebot mit `status = angenommen` (sonst 409 `angebot_status`). Eine telefonische Bestellung wird zuerst von Hand als angenommen markiert (12.6). Grund: Die Annahme ist die Bestätigung des Kunden (A-08).

**Ein Angebot kann zu mehreren Bestellungen führen**, je Lieferant eine. `GET /angebote/{id}/bestellvorschlag` gruppiert die Positionen nach `artikel.lieferant_firma_id`:
- je Gruppe: `lieferant` (oder `null` für Positionen ohne Artikel bzw. ohne Lieferant), Summe VK und EK der **Pflichtpositionen**, die Liste der **optionalen** Positionen dieser Gruppe mit VK/EK (nicht in der Summe; der Kunde hat sie ggf. in `annahme_bemerkung` gewählt);
- dazu `bestehende_bestellungen` zu diesem Angebot (Nummer, Lieferant, VK, Status).

**`POST /bestellungen` mit `aus_angebot`:**
```jsonc
{"aus_angebot": {"angebot_id": 5, "gruppe_lieferant_id": 9|null, "optionen": [81, 82]},
 "lieferant_firma_id": 9,   // Pflicht; bei Gruppe null frei wählbar
 ...}
```
- **Vorschläge** (13.1, nur wenn nicht mitgesendet): `kunde_firma_id` = `angebot.firma_id`, `projekt_id` = `angebot.projekt_id`, `verkaeufer_id` nach 13.6, `vk_netto` = Σ VK der Gruppe + gewählte Optionen, `ek_netto` = Σ EK derselben Positionen (nur wenn **alle** einen EK haben, sonst leer; auch ohne `preise.ek_sehen` serverseitig, 13.10). `konditionen` und `liefertermin` bleiben leer.
- **Danach unabhängig:** Der EK der Bestellung ist der tatsächliche Einkaufspreis beim Lieferanten. Der VK ist der vereinbarte Preis. Beide dürfen vom Angebot abweichen, daher keine Kopie im Sinne von 3.1. `bestellung.angebot_id` hält die Herkunft fest.
- **Keine Doppeleinträge:** Gibt es schon eine nicht stornierte Bestellung mit demselben Angebot **und** demselben Lieferanten, kommt 409 `bestellung_vorhanden` mit `details.bestellung_id`. Mit `"trotzdem": true` wird sie angelegt (echte Nachbestellung).
- `angebot_id` ist auch ohne `aus_angebot` setzbar (nur Verknüpfung, Angebot sichtbar, gleicher Kunde oder Kunde am Projekt des Angebots beteiligt, sonst 422 `angebot_passt_nicht`). Status `angenommen` wird nur bei `aus_angebot` verlangt.
- Die Angebotsseite zeigt die Bestellungen zum Angebot. Das Angebot selbst ändert sich nicht.

**Lexware:** Die Bestellung wird **nicht** nach Lexware exportiert. B-01 verlangt das nicht. Auftragsbestätigung und Rechnung entstehen in Lexware aus dem exportierten Angebot (A-01). Braucht EcoCan die Lexware-Auftragsnummer an der Bestellung, ist das ein eigenes Feld (R-03, `feld_definition` mit `objekt = bestellung`) ohne Schemaänderung. Teil von Frage 36.

**Rechnungen (offen aus 11.6):**
- `rechnung.bestellung_id` wird in `POST/PATCH /rechnungen` setzbar (Spalte gibt es seit 0001). Prüfung: `art = ausgang` → `firma_id` = Kunde der Bestellung; `art = eingang` → `firma_id` = Lieferant der Bestellung. Sonst 422 `bestellung_passt_nicht`. Die Bestellung muss sichtbar sein.
- `rechnung.projekt_id` bleibt die **einzige** Zuordnung für P-10. Sie ist Vorschlag + eigene Angabe (13.1): Ohne mitgesendetes `projekt_id` übernimmt die API `bestellung.projekt_id`. Eine Rechnung zu einer Teillieferung darf einem anderen Projekt gehören. `v_nachkalkulation` ändert sich nicht.

### 13.12 MCP [T-08] [R-02]

Nur **lesende** Werkzeuge. Schreiben über MCP ist für Bestellungen nicht vorgesehen (Beträge, Lieferanten, Geschäftsjahr). Alle schreibenden Endpunkte dieses Blocks antworten einem MCP-Token mit 403 `mcp_nur_ueber_entwurf` (wie Block A).

| Werkzeug | REST-Aufruf | Kennungen |
|---|---|---|
| `bestellungen_suchen(text?, firma_id?, projekt_id?, gj?, lieferstatus?)` | `GET /bestellungen` | T-08, B-01, B-03 |
| `bestellung_lesen(bestellung_id)` (mit Lieferungen und Garantieende) | `GET /bestellungen/{id}` | T-08, B-01, B-02, P-18 |
| `bestellungen_vergleich(gj?, firma_id?, verkaeufer_id?)` | `GET /bestellungen/vergleich` | T-08, B-03 |

`readOnlyHint`, Rechte des Token-Inhabers, EK-Felder nur mit `preise.ek_sehen` (13.10).

### 13.13 Oberfläche (Vorgabe für den frontend) [B-01] [B-02] [B-03] [P-18] [T-01]

- **Bestellliste** (`/bestellungen`, Navigation „Bestellungen“): Spalten Nummer, Datum, Kunde, Lieferant, Projekt (oder „ohne Projekt“), Konditionen, EK, VK, Marge, Verkäufer, Lieferstatus. EK und Marge nur mit `preise.ek_sehen`. Oben Geschäftsjahr-Wahl (Standard laufendes GJ) und die Vergleichskacheln (Anzahl, VK, Marge, jeweils mit Vorjahr und Veränderung), darunter die Monatsreihe. Filter aus 13.7. Am Handy Karten statt Tabelle (T-01).
- **Bestellung anlegen/bearbeiten:** Kunde (Suche, mit Hinweis bei ergänztem Typ), Lieferant (Auswahl aus `GET /lieferanten`), Projekt optional mit Hinweis „Kunde nicht beteiligt → beteiligen als …“, Verkäufer (vorgeschlagen), Datum, Liefertermin, Konditionen, VK, EK (nur mit Recht), Notiz. Kein Feld für die Nummer.
- **Bestellung-Detail:** Kopf, Lieferungen (anlegen mit „letzte Lieferung“, Projekt abweichend, Anteil, Garantie-Monate mit Vorschlag, Garantieende angezeigt), Rechnungen zur Bestellung, Dokumente (`dokument.bestellung_id`), „Stornieren“ mit Pflicht-Grund (nur ohne Lieferungen), Herkunft „aus Angebot A-…“.
- **Angebot-Editor:** bei `angenommen` Knopf „Bestellung anlegen“ mit dem Bestellvorschlag je Lieferant und der Liste vorhandener Bestellungen.
- **Firma-Detail, Reiter „Bestellungen“:** `GET /bestellungen?firma_id=` mit Spalte „Rolle“ (Kunde/Lieferant).
- **Projekt-Detail, Reiter „Bestellungen & Lieferungen“:** Bestellungen und Lieferungen dieses Projekts (auch Teillieferungen aus Bestellungen anderer Projekte), Wert je Projekt aus `v_bestellung_projekt`, Garantieende je Lieferung.
- **Reklamation:** Auswahl „Lieferung“ (Lieferdatum, Lieferschein, Bestellnummer, Garantie bis). Nach Auswahl sind Projekt und Lieferant gesperrt und angezeigt. Hinweis „außerhalb der Garantie“ bei Garantiefall.
- Texte in `de.json` (T-04).

### 13.14 Vorgabe für Migration 0007 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id`. Vorher die Namen der unbenannten Constraints in `pg_constraint` prüfen (`bestellung_status_check`, `lieferung_bestellung_id_fkey`).

```sql
-- 0007_block_b  [B-01] [B-02] [B-03] [P-18] [R-02] [T-06] [Z-01]

-- 0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM lieferung WHERE garantie_monate IS NULL) THEN
    RAISE EXCEPTION 'Migration 0007: Lieferungen ohne garantie_monate vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung WHERE garantie_bis IS NOT NULL
             AND garantie_bis <> (lieferdatum + make_interval(months => garantie_monate::int))::date) THEN
    RAISE EXCEPTION 'Migration 0007: garantie_bis weicht von lieferdatum + garantie_monate ab; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung WHERE status = 'storniert') THEN
    RAISE EXCEPTION 'Migration 0007: stornierte Bestellungen ohne Grund vorhanden; bitte Grund nachtragen.';
  END IF;
  IF EXISTS (SELECT 1 FROM reklamation WHERE lieferung_id IS NOT NULL
             AND (projekt_id IS NOT NULL OR lieferant_firma_id IS NOT NULL)) THEN
    RAISE EXCEPTION 'Migration 0007: Reklamationen mit Lieferung und eigenem Projekt/Lieferant; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung l JOIN bestellung b ON b.id = l.bestellung_id
             GROUP BY b.id, b.ek_netto, b.vk_netto
             HAVING sum(l.ek_netto) > coalesce(b.ek_netto, -1) OR sum(l.vk_netto) > coalesce(b.vk_netto, -1)) THEN
    RAISE EXCEPTION 'Migration 0007: Anteile der Lieferungen über dem Bestellwert; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung WHERE kunde_firma_id = lieferant_firma_id) THEN
    RAISE EXCEPTION 'Migration 0007: Bestellungen mit Kunde = Lieferant vorhanden; bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM lieferung WHERE lieferschein_nr IS NOT NULL
             GROUP BY bestellung_id, lieferschein_nr HAVING count(*) > 1) THEN
    RAISE EXCEPTION 'Migration 0007: doppelte Lieferscheinnummern je Bestellung; bitte zuerst zusammenführen (keine automatische Zusammenlegung).';
  END IF;
END $$;

-- 1. Status ohne "teilgeliefert", Storno mit Grund [B-01] (13.3, 13.4)
UPDATE bestellung SET status = 'offen' WHERE status = 'teilgeliefert';
ALTER TABLE bestellung DROP CONSTRAINT bestellung_status_check;
ALTER TABLE bestellung ADD CONSTRAINT bestellung_status_check CHECK (status IN ('offen', 'geliefert', 'storniert'));
ALTER TABLE bestellung ADD COLUMN storno_grund text;
ALTER TABLE bestellung ADD CONSTRAINT bestellung_storno_ck
  CHECK ((status = 'storniert') = (storno_grund IS NOT NULL AND btrim(storno_grund) <> ''));
ALTER TABLE bestellung ADD CONSTRAINT bestellung_firmen_ck CHECK (kunde_firma_id <> lieferant_firma_id);
COMMENT ON COLUMN bestellung.status IS
  'offen | geliefert (vollständig, von Hand) | storniert (nur ohne Lieferungen, mit storno_grund). teilgeliefert wird abgeleitet (v_bestellung_kennzahlen.lieferstatus). [B-01] [B-02]';

-- 2. Nummer unveränderlich, mitgegebene Nummer nur Import/Job und mit Zählererhöhung [B-01] [Z-01] (13.5)
CREATE OR REPLACE FUNCTION bestellnummer_vergeben() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_gj    smallint;
  v_kanal text := current_setting('app.kanal', true);
  v_teile text[];
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.nummer IS DISTINCT FROM OLD.nummer THEN
      RAISE EXCEPTION 'Die Bestellnummer % ist unveränderlich [B-01]', OLD.nummer USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.nummer IS NULL THEN
    v_gj := geschaeftsjahr(NEW.bestelldatum);
    NEW.nummer := 'B-' || geschaeftsjahr_kurz(v_gj) || '-'
                  || lpad(naechste_nummer('bestellung', v_gj)::text, 3, '0');
  ELSIF v_kanal IS DISTINCT FROM 'import' AND v_kanal IS DISTINCT FROM 'job' THEN
    RAISE EXCEPTION 'Bestellnummern vergibt das System; mitgegeben nur beim Import [B-01] [Z-01]' USING ERRCODE = 'check_violation';
  ELSE
    v_teile := regexp_match(NEW.nummer, '^B-([0-9]{2})([0-9]{2})-([0-9]{3,})$');
    IF v_teile IS NOT NULL THEN
      v_gj := (2000 + v_teile[1]::int)::smallint;
      INSERT INTO nummernkreis (kreis, geschaeftsjahr, letzte_nummer)
      VALUES ('bestellung', v_gj, v_teile[3]::int)
      ON CONFLICT (kreis, geschaeftsjahr)
      DO UPDATE SET letzte_nummer = GREATEST(nummernkreis.letzte_nummer, EXCLUDED.letzte_nummer);
    END IF;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER bestellung_nummer_trg ON bestellung;
CREATE TRIGGER bestellung_nummer_trg BEFORE INSERT OR UPDATE OF nummer ON bestellung
  FOR EACH ROW EXECUTE FUNCTION bestellnummer_vergeben();

-- 3. Regeln der Bestellung [B-01] [B-02] [B-03] (13.3, 13.5, 13.6)
CREATE FUNCTION bestellung_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_hat_lieferung boolean;
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'offen' AND current_setting('app.kanal', true) IS DISTINCT FROM 'import' THEN
      RAISE EXCEPTION 'Neue Bestellungen beginnen mit Status offen [B-01]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  v_hat_lieferung := EXISTS (SELECT 1 FROM lieferung WHERE bestellung_id = NEW.id);
  -- geschaeftsjahr ausnehmen: generierte Spalten sind in NEW eines BEFORE-Triggers noch nicht berechnet
  IF OLD.status = 'storniert' AND (to_jsonb(NEW) - 'notiz' - 'zusatzfelder' - 'geaendert_am' - 'geaendert_von' - 'geschaeftsjahr')
                              IS DISTINCT FROM (to_jsonb(OLD) - 'notiz' - 'zusatzfelder' - 'geaendert_am' - 'geaendert_von' - 'geschaeftsjahr') THEN
    RAISE EXCEPTION 'bestellung_storniert: Bestellung % ist storniert [B-01]', OLD.nummer USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NEW.status = 'storniert' AND v_hat_lieferung THEN
      RAISE EXCEPTION 'bestellung_hat_lieferungen: Stornieren nur ohne Lieferungen [B-01]' USING ERRCODE = 'check_violation';
    ELSIF NEW.status = 'geliefert' AND NOT v_hat_lieferung THEN
      RAISE EXCEPTION 'keine_lieferung: geliefert verlangt mindestens eine Lieferung [B-02]' USING ERRCODE = 'check_violation';
    ELSIF OLD.status = 'geliefert' AND NEW.status = 'storniert' THEN
      RAISE EXCEPTION 'status_wechsel_unzulaessig [B-01]' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF v_hat_lieferung AND (NEW.kunde_firma_id <> OLD.kunde_firma_id OR NEW.lieferant_firma_id <> OLD.lieferant_firma_id) THEN
    RAISE EXCEPTION 'bestellung_hat_lieferungen: Kunde und Lieferant sind nach der ersten Lieferung fest [B-02] [P-18]' USING ERRCODE = 'check_violation';
  END IF;
  IF geschaeftsjahr(NEW.bestelldatum) <> geschaeftsjahr(OLD.bestelldatum) THEN
    RAISE EXCEPTION 'geschaeftsjahr_wechsel: Bestelldatum nur innerhalb des Geschäftsjahres änderbar [B-03]' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER bestellung_regeln_trg BEFORE INSERT OR UPDATE ON bestellung
  FOR EACH ROW EXECUTE FUNCTION bestellung_regeln();

-- 4. Lieferung: kein Cascade, Index, Lieferschein eindeutig je Bestellung [B-02] [T-06] (13.4, 13.8)
ALTER TABLE lieferung DROP CONSTRAINT lieferung_bestellung_id_fkey;
ALTER TABLE lieferung ADD CONSTRAINT lieferung_bestellung_id_fkey
  FOREIGN KEY (bestellung_id) REFERENCES bestellung(id) ON DELETE RESTRICT;
CREATE INDEX lieferung_bestellung_idx ON lieferung (bestellung_id);
CREATE UNIQUE INDEX lieferung_lieferschein_uk ON lieferung (bestellung_id, lieferschein_nr) WHERE lieferschein_nr IS NOT NULL;

-- 5. Garantieende generiert [P-18] (13.9, Vormerkung 11.5)
DROP INDEX lieferung_garantie_idx;
ALTER TABLE lieferung DROP COLUMN garantie_bis;
ALTER TABLE lieferung ALTER COLUMN garantie_monate SET NOT NULL;
ALTER TABLE lieferung ADD COLUMN garantie_bis date
  GENERATED ALWAYS AS ((lieferdatum + make_interval(months => garantie_monate::int))::date) STORED;
CREATE INDEX lieferung_garantie_idx ON lieferung (garantie_bis);
COMMENT ON COLUMN lieferung.garantie_bis IS 'Garantieende = lieferdatum + garantie_monate (generiert, Startwert Frage 35: ab Lieferdatum). [P-18]';
COMMENT ON COLUMN lieferung.projekt_id IS 'NULL = Projekt der Bestellung; gesetzt nur bei abweichender Zuordnung (Teillieferung). [B-02]';
COMMENT ON COLUMN lieferung.ek_netto IS 'Anteil am EK der Bestellung (optional); Summe <= bestellung.ek_netto. [B-02] [R-02]';
COMMENT ON COLUMN lieferung.vk_netto IS 'Anteil am VK der Bestellung (optional); Summe <= bestellung.vk_netto. [B-02]';

-- 6. Regeln der Lieferung [B-02] (13.3)
CREATE FUNCTION lieferung_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_status  text;
  v_projekt bigint;
BEGIN
  IF TG_OP IN ('INSERT', 'UPDATE') THEN
    SELECT status, projekt_id INTO v_status, v_projekt FROM bestellung WHERE id = NEW.bestellung_id;
    IF NEW.projekt_id IS NOT NULL AND NEW.projekt_id = v_projekt THEN
      NEW.projekt_id := NULL;   -- Erben (13.1): gleiches Projekt wie die Bestellung wird nicht gespeichert
    END IF;
    IF v_status = 'storniert' THEN
      RAISE EXCEPTION 'bestellung_storniert: keine Lieferung zu einer stornierten Bestellung [B-01]' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.bestellung_id <> OLD.bestellung_id THEN
      RAISE EXCEPTION 'Eine Lieferung wechselt die Bestellung nicht [B-02]' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  -- DELETE: letzte Lieferung einer gelieferten Bestellung
  IF EXISTS (SELECT 1 FROM bestellung b WHERE b.id = OLD.bestellung_id AND b.status = 'geliefert')
     AND NOT EXISTS (SELECT 1 FROM lieferung WHERE bestellung_id = OLD.bestellung_id AND id <> OLD.id) THEN
    RAISE EXCEPTION 'bestellung_geliefert: letzte Lieferung einer gelieferten Bestellung [B-02]' USING ERRCODE = 'check_violation';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER lieferung_regeln_trg BEFORE INSERT OR UPDATE OR DELETE ON lieferung
  FOR EACH ROW EXECUTE FUNCTION lieferung_regeln();

-- 7. Anteile <= Bestellwert, am Ende der Transaktion [B-02] (13.2)
CREATE FUNCTION lieferung_anteil_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_id bigint;
BEGIN
  -- getrennte Zuweisung: ein CASE mit NEW.id und NEW.bestellung_id würde je nach Tabelle am fehlenden Feld scheitern
  IF TG_TABLE_NAME = 'bestellung' THEN
    v_id := NEW.id;
  ELSE
    v_id := NEW.bestellung_id;
  END IF;
  IF EXISTS (SELECT 1 FROM bestellung b
             WHERE b.id = v_id
               AND ((SELECT sum(ek_netto) FROM lieferung WHERE bestellung_id = b.id) > coalesce(b.ek_netto, -1)
                 OR (SELECT sum(vk_netto) FROM lieferung WHERE bestellung_id = b.id) > coalesce(b.vk_netto, -1))) THEN
    RAISE EXCEPTION 'anteil_zu_hoch: Summe der Anteile über dem Bestellwert (Bestellung %) [B-02]', v_id USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER lieferung_anteil_trg AFTER INSERT OR UPDATE OF ek_netto, vk_netto, bestellung_id ON lieferung
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION lieferung_anteil_pruefen();
CREATE CONSTRAINT TRIGGER bestellung_anteil_trg AFTER UPDATE OF ek_netto, vk_netto ON bestellung
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION lieferung_anteil_pruefen();
-- sum(NULL-Anteile) ist NULL -> Vergleich NULL -> keine Verletzung; Anteil ohne Bestellwert: sum > -1 -> Verletzung (gewollt).

-- 8. Reklamation erbt Projekt und Lieferant von der Lieferung [P-18] (13.9)
ALTER TABLE reklamation ADD CONSTRAINT reklamation_lieferung_ck
  CHECK (lieferung_id IS NULL OR (projekt_id IS NULL AND lieferant_firma_id IS NULL));
CREATE INDEX reklamation_lieferung_idx ON reklamation (lieferung_id);

-- 9. Sichten [B-01] [B-02] [B-03] (13.2, 13.3, 13.7)
CREATE VIEW v_bestellung_kennzahlen AS
SELECT b.id AS bestellung_id, b.nummer, b.geschaeftsjahr, b.bestelldatum, b.kunde_firma_id, b.lieferant_firma_id,
       b.projekt_id, b.verkaeufer_id, b.angebot_id, b.status, b.vk_netto, b.ek_netto,
       CASE WHEN b.ek_netto IS NOT NULL AND b.vk_netto IS NOT NULL THEN b.vk_netto - b.ek_netto END AS marge_eur,
       CASE WHEN b.ek_netto IS NOT NULL AND b.vk_netto > 0
            THEN round((b.vk_netto - b.ek_netto) / b.vk_netto * 100, 2) END AS marge_pct,
       count(l.id) AS anzahl_lieferungen,
       max(l.lieferdatum) AS letzte_lieferung,
       CASE WHEN b.status IN ('storniert', 'geliefert') THEN b.status
            WHEN count(l.id) > 0 THEN 'teilgeliefert' ELSE 'offen' END AS lieferstatus,
       coalesce(sum(l.vk_netto), 0) AS vk_aufgeteilt,
       coalesce(sum(l.ek_netto), 0) AS ek_aufgeteilt
FROM bestellung b
LEFT JOIN lieferung l ON l.bestellung_id = b.id
GROUP BY b.id;
COMMENT ON VIEW v_bestellung_kennzahlen IS
  'Je Bestellung: Marge, Lieferstatus (teilgeliefert abgeleitet), aufgeteilte Anteile. Grundlage für Liste und Vorjahresvergleich. [B-01] [B-02] [B-03]';

CREATE VIEW v_bestellung_projekt AS
SELECT l.bestellung_id, coalesce(l.projekt_id, b.projekt_id) AS projekt_id,
       sum(l.vk_netto) AS vk_netto, sum(l.ek_netto) AS ek_netto, 'anteil'::text AS herkunft
FROM lieferung l JOIN bestellung b ON b.id = l.bestellung_id
WHERE b.status <> 'storniert' AND (l.vk_netto IS NOT NULL OR l.ek_netto IS NOT NULL)
GROUP BY l.bestellung_id, coalesce(l.projekt_id, b.projekt_id)
UNION ALL
SELECT b.id, b.projekt_id,
       b.vk_netto - coalesce((SELECT sum(vk_netto) FROM lieferung WHERE bestellung_id = b.id), 0),
       b.ek_netto - coalesce((SELECT sum(ek_netto) FROM lieferung WHERE bestellung_id = b.id), 0),
       'rest'::text
FROM bestellung b
WHERE b.status <> 'storniert';
COMMENT ON VIEW v_bestellung_projekt IS
  'Bestellwert je Projekt: Anteile beim wirksamen Projekt der Lieferung, Rest beim Projekt der Bestellung (NULL = ohne Projekt). [B-02]';

-- 10. Recht beschreiben [R-01] (13.10)
UPDATE recht SET bezeichnung = 'Bestellungen und Lieferungen bearbeiten', kennungen = 'B-01, B-02, B-03, P-18'
 WHERE code = 'bestellung.bearbeiten';
```

**Downgrade** (vollständig umkehrbar, sonst Abbruch mit Meldung):
- Abbruch, wenn eine Bestellung `storniert` ist (der Grund ginge verloren) oder eine Reklamation `lieferung_id` hat (die geerbten Werte fehlen in den Spalten). Muster wie 0005/0006, keine stille Löschung.
- Sichten `v_bestellung_projekt`, `v_bestellung_kennzahlen` löschen. Recht-Bezeichnung auf `'Bestellungen bearbeiten'`, `'B-01, B-02'`.
- `reklamation_lieferung_ck`, `reklamation_lieferung_idx` löschen.
- Constraint-Trigger `lieferung_anteil_trg`, `bestellung_anteil_trg`, Funktion `lieferung_anteil_pruefen()`; `lieferung_regeln_trg`, `lieferung_regeln()`; `bestellung_regeln_trg`, `bestellung_regeln()` löschen.
- `garantie_bis`: Index löschen, generierte Spalte löschen, `garantie_bis date` normal neu anlegen und mit `UPDATE … SET garantie_bis = (lieferdatum + make_interval(months => garantie_monate::int))::date` füllen, Index neu. `garantie_monate DROP NOT NULL`. Kommentare auf NULL.
- `lieferung_lieferschein_uk`, `lieferung_bestellung_idx` löschen; FK wieder `ON DELETE CASCADE`.
- `bestellnummer_vergeben()` mit dem Rumpf aus 0001 und `bestellung_nummer_trg` nur `BEFORE INSERT`.
- `bestellung_firmen_ck`, `bestellung_storno_ck`, Spalte `storno_grund` löschen; Status-CHECK mit den vier Werten aus 0001; Kommentar auf NULL. (`teilgeliefert` wird nicht zurückgeschrieben; der Code-Stand von 0006 hatte keine Bestellungen.)

**Code-Anpassungen, die zur Migration gehören (backend):**
- `modelle.py`: neue Klassen `Bestellung` und `Lieferung` (heute gibt es sie nicht): `Bestellung.nummer` vom Server (`FetchedValue`), `geschaeftsjahr` und `Lieferung.garantie_bis` als `Computed`, `storno_grund`.
- Neu `app/bestellung_dienst.py` (Vorschläge 13.6/13.11, Prüfungen, `kennzahlen()` 13.7, Abbildung der Trigger-Meldungen auf Codes: der Code steht am Anfang der Meldung, z. B. `bestellung_hat_lieferungen:`), `app/routers/bestellungen.py`, `app/routers/lieferungen.py`, `schemas_bestellungen.py`.
- `routers/reklamationen.py`: Lieferung wählen und prüfen (13.9), CHECK beachten, wirksames Projekt in Sichtbarkeit, Filter und Ausgabe, `in_garantie`.
- `routers/rechnungen.py`: `bestellung_id` (13.11).
- `routers/angebote.py`: `GET /angebote/{id}/bestellvorschlag`; `Angebot` (Antwort) bekommt `bestellungen: [{id, nummer, lieferant, status}]`.
- `fristen_dienst.garantie_pruefen`: `garantie_monate > 0`, `status <> 'storniert'` (13.9).
- Protokoll-Endpunkt: EK-Felder für `bestellung`/`lieferung` ohne `preise.ek_sehen` entfernen (13.10).
- MCP-Server: drei Werkzeuge (13.12).
- Beispieldaten (T-03): zwei Lieferanten, fünf Bestellungen im laufenden und drei im vorigen Geschäftsjahr (für den Vergleich), eine Bestellung mit zwei Teillieferungen an zwei Projekte desselben Kunden, eine Nachbestellung ohne Projekt, eine stornierte Bestellung, eine Lieferung mit bald ablaufender Garantie. Nur erfundene Namen.

**Tests mit Kennung:**
- `[B-01]`:
  - Neuanlage ergibt `B-2627-001`, `B-2627-002`; Bestelldatum im Vorjahr ergibt `B-2526-…`.
  - `POST` mit `nummer` ergibt 422; `UPDATE` der Nummer scheitert in der Datenbank.
  - Import-Kanal mit `B-2627-050` setzt den Zähler auf 50, die nächste CRM-Nummer ist `B-2627-051`; eine niedrigere Importnummer senkt ihn nicht.
  - Lieferant ohne Typ `lieferant` ergibt 422 `kein_lieferant`; Kunde nur mit Typ `interessent` (oder nur `lieferant`) bekommt zusätzlich `kunde` und den Hinweis `typ_kunde_ergaenzt`, `interessent` bleibt; ein `partner_elektriker` bleibt unverändert.
  - Stornieren ohne Grund 422, mit Lieferung 409; danach ist nur `notiz` änderbar. Es gibt kein `DELETE`.
  - Ohne `vk_netto` 422; ohne `ek_netto` 201.
- `[B-02]`:
  - Bestellung ohne Projekt anlegbar; Lieferung mit Projekt, an dem der Kunde beteiligt ist, geht; sonst 422 `kunde_nicht_beteiligt`; `verloren` ergibt 422.
  - Lieferung mit dem Projekt der Bestellung wird als NULL gespeichert; nach Projektwechsel der Bestellung zeigt sie das neue Projekt.
  - Anteile über dem Bestellwert scheitern (auch wenn der Bestellwert danach gesenkt wird); `v_bestellung_projekt` verteilt Anteil und Rest richtig.
  - `lieferstatus` `teilgeliefert` nach der ersten Lieferung; `geliefert` ohne Lieferung 409; „letzte Lieferung“ setzt `geliefert`; Löschen der letzten Lieferung dann 409.
  - Kunde/Lieferant nach der ersten Lieferung nicht änderbar.
  - `GET /bestellungen?projekt_id=` findet auch die Bestellung eines anderen Projekts mit einer Teillieferung für dieses Projekt.
- `[B-03]`:
  - Filter `gj=2026` liefert genau 1.7.2026–30.6.2027.
  - Vergleich im laufenden GJ mit Stichtag 15.12.2026: Vorjahr 1.7.2025–15.12.2025; Stichtag 29.2. ergibt 28.2. im Vorjahr; abgeschlossenes GJ vergleicht ganze Jahre.
  - Stornierte zählen nicht; Marge ohne Bestellungen ohne EK; `anzahl_ohne_ek` stimmt.
  - Datum über die GJ-Grenze ändern ergibt 422 `geschaeftsjahr_wechsel`.
- `[R-02]`: Ohne `preise.ek_sehen` fehlen alle EK- und Margenfelder in Liste, Detail, Lieferung, Vergleich, Bestellvorschlag, Protokoll; Sortierung nach Marge 403; Eingabe `ek_netto` 403; aus dem Angebot wird der EK trotzdem gespeichert. Ohne `firma.lesen_alle` ist eine fremde Bestellung 404, die eigene (Verkäufer) sichtbar.
- `[P-18]`:
  - `garantie_bis` = Lieferdatum + Monate (31.1. + 1 = 28.2.); ohne Angabe gilt der Standard 24; Einstellung leer → 422; `garantie_bis` im Body → 422.
  - Reklamation mit Lieferung: Projekt und Lieferant kommen aus der Lieferung, abweichende Werte 422; Endkunde am Projekt darf melden, fremde Firma nicht; `in_garantie` stimmt; Lieferung mit Reklamation nicht löschbar (409).
  - Garantie-Job erinnert bei 0 Monaten nicht und bleibt sonst wie in 11.11.
- `[A-01] [B-01]`: Bestellung aus nicht angenommenem Angebot 409; Vorschlag je Lieferant mit Summen; zweite Bestellung gleicher Lieferant 409 `bestellung_vorhanden`, mit `trotzdem` 201.
- `[P-10]`: Rechnung mit `bestellung_id` und falscher Firma 422; ohne `projekt_id` übernimmt sie das Projekt der Bestellung.
- `[T-08]`: MCP-Werkzeuge lesen; jeder schreibende Endpunkt mit MCP-Token 403.
- `[T-06]`: Trigger-Abdeckung unverändert grün; `upgrade → downgrade → upgrade` auf leerer Datenbank und auf einer mit Beispieldaten ohne Storno fehlerfrei.

---

## 14. Nachträge Phase 4 (Block R)

Agent: architekt · Stand 23.12.2026 · Anlass: Start von Block R (R-01 bis R-03), dazu die offenen Rechtefragen aus `STATUS.md` („Offen“), `GET /protokoll` (offen aus Block B) und die noch nicht gebaute DSGVO-Löschung (T-06).
Grundsatz: Die Rechte-Tabellen aus 0001 (`recht`, `rollenvorlage`, `rollenvorlage_recht`, `benutzer_recht`, Sicht `v_benutzer_recht`) und `feld_definition` bleiben. Es gibt **keine neue Tabelle**, der Pflicht-Test zur Trigger-Abdeckung (10.1) ist nicht betroffen. Die Regeln kommen als **Revision 0008** (`backend/alembic/versions/0008_block_r.py`, Vorgabe 14.10). Der T-06-Teil bekommt eine eigene **Revision 0009** (14.11), damit R-01 bis R-03 nicht darauf warten. Die Endpunkte stehen in `backend/API-VERTRAG.md`, Abschnitt „# Block R“. Jeder Startwert gilt, bis Samuel entscheidet (neue Fragen 38–44 in Abschnitt 9).

**Wichtigste Regel des Blocks (wie Block A und B):** Was R-03 und den Schutz des letzten Admins ausmacht, prüft die **Datenbank** (Trigger aus 0008). Die API prüft dasselbe vorher, um gute Fehlermeldungen zu liefern. So kann kein Weg (REST, MCP, Import, Worker, Duplizieren, Freigabe) ein neues Feld ohne `felder.verwalten` erzeugen oder EcoCan aus der Benutzerverwaltung aussperren.

### 14.1 Benutzer und Rechte in der Oberfläche [R-01] [R-02] [R-03]

**Befund:** Das Backend für Benutzer, Rollenvorlagen und Rechte je Person gibt es seit Phase 3 (`routers/benutzer.py`). Die Ansicht `verwaltung` (`/verwaltung`) zeigt im Frontend nur den Platzhalter (`seiten/register.ts` hat keinen Eintrag). R-01 und R-02 lassen sich also heute nur über die API bedienen. Das ist nicht erfüllt.

**Entscheidung [R-01]: Seite „Benutzer und Rechte“** (`/verwaltung/benutzer`, Recht `benutzer.verwalten`):
- **Liste:** Kürzel, Name, E-Mail, Rollenvorlage, Login ja/nein, aktiv, Abweichungen als Zählung („2 Abweichungen“). Filter: aktiv / inaktiv / ohne Login (ehemalige Mitarbeiter aus dem Import). Am Handy Karten.
- **Anlegen:** Kürzel, Vorname, Nachname, E-Mail, Rollenvorlage, Team, Verkäufer ja/nein, Nebenstelle, Sprache, Passwort (optional; ohne Passwort kein Login).
- **Detail / Bearbeiten:**
  - Stammdaten wie oben.
  - „Rollenvorlage ändern“ mit Hinweis, welche wirksamen Rechte sich dadurch ändern (Vorschau im Browser aus `GET /rollenvorlagen` und `rechte_detail`).
  - „Deaktivieren“ / „Aktivieren“.
  - „Passwort setzen“ (Admin vergibt ein vorläufiges Passwort und teilt es der Person mit) und „Login entfernen“.
  - **Rechte (Kern von R-01):** eine Liste aller Rechte aus `GET /rechte`, gruppiert. Je Recht ein Zustand mit drei Stufen:
    - „wie Vorlage“ (Anzeige: „aus Vorlage: ja/nein“);
    - „zusätzlich erteilt“;
    - „entzogen“.
    Wirksam ja/nein steht daneben. Abweichungen sind farbig markiert. Speichern schickt alle Abweichungen mit `PUT /benutzer/{id}/rechte` (ersetzt).
  - **Oben eigener Block „Sichtbarkeit und Sonderrechte“** mit drei Schaltern:
    - „Alle Kunden lesen“ (`firma.lesen_alle`, R-02);
    - „Einkaufspreise sehen“ (`preise.ek_sehen`, R-02);
    - „Neue Felder und Auswahlwerte anlegen“ (`felder.verwalten`, R-03).
    Grund: R-02 verlangt ausdrücklich, dass sich beides **je Person abschalten** lässt, und R-03 verlangt eine eigene, vergebbare Berechtigung. Diese drei Schalter sollen ohne Suchen in der langen Liste erreichbar sein.
- **Rollenvorlagen** werden angezeigt (Seite „Rollenvorlagen“, nur lesend: Vorlage → Rechte), aber nicht in der Oberfläche geändert. Startwert, **Frage 38**. Grund: Die Zuordnung ist noch nicht bestätigt (Frage 8). Eine Änderung wirkt auf alle Personen der Vorlage auf einmal, darum geht sie bis zur Antwort nur über eine Migration.

**Entscheidung [R-01]: Abweichungen nur speichern, wenn sie wirklich abweichen** (Grundsatz 3.1):
- `PUT /benutzer/{id}/rechte` verwirft überflüssige Einträge:
  - `erlaubt: true` für ein Recht, das schon in der Vorlage steht;
  - `erlaubt: false` für ein Recht, das nicht in der Vorlage steht.
  Die Antwort nennt sie in `hinweise: ["abweichung_ueberfluessig:<code>", …]`.
- **Beim Wechsel der Rollenvorlage bleiben Abweichungen erhalten.** Ein Entzug von `preise.ek_sehen` ist eine Entscheidung über die Person, nicht über die Vorlage (R-02). Die API entfernt im selben Aufruf nur Einträge, die nach dem Wechsel überflüssig sind. Das ändert die wirksamen Rechte nicht. Hinweis `abweichungen_bereinigt`.
- `BenutzerAusgabe` bekommt zusätzlich:
  - `rechte_detail`: je Recht `vorlage`, `abweichung`, `wirksam`. Die Oberfläche rechnet nichts selbst, es gibt nur eine Regel, nämlich `v_benutzer_recht`.
  - `ist_letzter_admin`.

**Entscheidung [R-01]: Zugänge beim Deaktivieren und Passwortwechsel.**
- `angemeldeter_benutzer` lehnt inaktive Personen schon heute bei jeder Anfrage ab, auch mit API- und MCP-Token (`auth.py`). Deaktivieren wirkt also sofort.
- Zusätzlich widerruft die API in derselben Transaktion **alle** `zugangstoken` der Person (`widerrufen_am = now()`):
  - beim Deaktivieren;
  - beim Entfernen des Logins (`passwort: null`);
  - beim Setzen eines Passworts durch den Admin.
  Grund: Ein späteres Reaktivieren oder ein neues Passwort soll keine vergessenen Token oder fremde Sitzungen wiederbeleben.
- **Neu:** `POST /auth/passwort` (eigenes Passwort ändern, mit altem Passwort). Es widerruft alle anderen Token der Person außer der laufenden Sitzung.

### 14.2 Schutz des letzten Admins [R-01] – Datenbank und API

**Definition „Admin“:** `benutzer.aktiv` **und** `passwort_hash IS NOT NULL` **und** `benutzer.verwalten` in `v_benutzer_recht`. Ohne Login kann niemand die Verwaltung bedienen, darum zählt eine Person ohne Passwort nicht.

**Gesperrt, wenn danach kein Admin mehr übrig ist** (auch wenn die Person es selbst tut). Es gibt vier Wege, nicht drei:

| Weg | Endpunkt | `details.grund` |
|---|---|---|
| Deaktivieren | `PATCH /benutzer/{id}` `aktiv: false` | `deaktivieren` |
| Login entfernen | `PATCH /benutzer/{id}` `passwort: null` | `login_entfernen` |
| Rollenvorlage wechseln (neue Vorlage ohne `benutzer.verwalten`, keine Zusatz-Abweichung) | `PATCH /benutzer/{id}` `rollenvorlage` | `rollenvorlage` |
| Recht entziehen **oder** Zusatz weglassen (`PUT` ersetzt alle Abweichungen; fehlt ein bisheriges `benutzer.verwalten: true`, ist das Recht weg) | `PUT /benutzer/{id}/rechte` | `recht_entzogen` |

Fehler: **409 `letzter_admin`**, Meldung „Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können.“, `details: {"grund": …, "benutzer_id": …}`. Das bisherige 409 `selbst_deaktivieren` bleibt (es greift vorher).

**Durchsetzung in der Datenbank (0008)** mit einem **verzögerten Constraint-Trigger** `admin_schutz_trg`:
- Er hängt an `benutzer` (UPDATE von `aktiv`, `passwort_hash`, `rollenvorlage_id`; DELETE), an `benutzer_recht` (INSERT, UPDATE, DELETE) und an `rollenvorlage_recht` (UPDATE, DELETE).
- **Grund für die Datenbank:** `PUT /rechte` löscht und schreibt neu, und eine Prüfung mitten in der Transaktion sähe einen Zwischenstand. Ein verzögerter Trigger prüft den Endstand beim `COMMIT`. Außerdem gilt die Regel so auch für Wartung, Migrationen und künftige Endpunkte.
- **Wettlauf:** Zwei Admins entziehen sich gleichzeitig gegenseitig das Recht. Unter READ COMMITTED sähe jede Transaktion den anderen noch als Admin. Darum holt die Prüffunktion **vor dem Zählen** `pg_advisory_xact_lock(hashtext('ecocan:letzter_admin'))`.
  - Die zweite Transaktion wartet, bis die erste fertig ist.
  - Ihre Zählabfrage bekommt danach einen neuen Snapshot (PL/pgSQL, READ COMMITTED) und sieht die Änderung der ersten.
  - Die API nimmt dieselbe Sperre am Anfang jedes Aufrufs, der Admin-Rechte verringern kann, prüft selbst und liefert die gute Meldung. Fehler aus dem `COMMIT` (Meldung beginnt mit `letzter_admin:`) bildet sie ebenfalls auf 409 ab, wie `anteil_zu_hoch` in Block B. `commit()` muss deshalb im Fehler-Mapping stehen.
- **Nur auslösen, wenn die Änderung einen Admin betreffen konnte:**
  - bei `benutzer`: Die alte Zeile war aktiv, hatte Login und laut aktueller Rechte-Lage `benutzer.verwalten`;
  - bei `benutzer_recht` / `rollenvorlage_recht`: Die Änderung betrifft `benutzer.verwalten` und verringert Rechte (DELETE eines `erlaubt = true`, INSERT/UPDATE auf `erlaubt = false`, DELETE aus der Vorlage).

  Und erst dann zählen. Sonst scheitern leere Test-Datenbanken und Fixtures ohne Admin.
- **Notausgang für die Wartung:** `SET LOCAL app.admin_schutz = 'aus'` schaltet die Prüfung für eine Transaktion ab (nur per `psql`, die API setzt das nie). **Test-Teardown** muss das setzen oder `TRUNCATE` nutzen (TRUNCATE löst keine Zeilen-Trigger aus). Der backend prüft die vorhandenen Fixtures darauf.

### 14.3 Eigene Felder: Validierung aller `zusatzfelder` [R-03]

**Befund (geprüft):**
- `feld_definition` gibt es seit 0001, aber kein Modell, keinen Router und keine Oberfläche. §5 nennt `/felddefinitionen`, gebaut ist es nicht.
- `POST/PATCH /angebote` und `/bestellungen` nehmen **beliebige Schlüssel** in `zusatzfelder` an (`schemas_angebote.py`, `schemas_bestellungen.py`). Beim Angebot ersetzt PATCH das ganze Objekt (`angebot_dienst.py:748`).
- Damit kann jede Person mit `angebot.bearbeiten` oder `bestellung.bearbeiten` ein neues Feld erzeugen. **Das umgeht R-03.**
- Firma, Person, Projekt und Lead setzen heute immer `{}`.

**Entscheidung [R-03]: Ein Feld gibt es nur, wenn es in `feld_definition` steht.** Ein Modul `app/zusatzfelder.py` prüft für **alle sieben Objekte** gleich: `firma`, `person`, `beschaeftigung`, `projekt`, `angebot`, `bestellung`, `lead`. Jeder Endpunkt, der eines davon anlegt oder ändert, ruft es auf.

| Prüfung | Fehler |
|---|---|
| Schlüssel ohne Definition für dieses Objekt | 422 `zusatzfeld_unbekannt`, `details: {"feld": "zusatzfelder.<code>"}` |
| Neuer oder geänderter Wert für ein **inaktives** Feld | 422 `zusatzfeld_inaktiv` |
| Typ passt nicht (Tabelle unten) | 422 `zusatzfeld_typ` mit `details: {"feld", "datentyp"}` |
| `auswahl` / `mehrfachauswahl`: Code nicht in der Liste des Feldes oder inaktiv | 422 `auswahlwert_unbekannt` (bestehende Konvention, `details: {"feld", "liste", "wert"}`) |
| Pflichtfeld fehlt (nur in den Formular-Wegen, siehe unten) | 422 `zusatzfeld_pflicht`, `details: {"feld"}` |

**Datentypen und Speicherform** (Wert in `<objekt>.zusatzfelder[code]`):

| `datentyp` | JSON-Wert | Regel |
|---|---|---|
| `text` | String | getrimmt, 1–2000 Zeichen; leerer String = Schlüssel entfernen |
| `zahl` | Zahl | kein `bool`, endlich; ganze und Dezimalzahlen |
| `datum` | String `JJJJ-MM-TT` | gültiges Datum 1900-01-01 bis 2099-12-31 |
| `ja_nein` | `true` / `false` | |
| `auswahl` | String = **Code** des Auswahlwerts | wie alle Auswahlwerte der API (Block K: „als Code übergeben“). Codes ändern sich nie (14.4), Bezeichnungen schon |
| `mehrfachauswahl` | Liste von Codes | ohne Doppelte, nicht leer (leere Liste = Schlüssel entfernen) |

**Schreibweise [R-03]:**
- `POST`: `zusatzfelder` ist das vollständige Objekt (Standard `{}`).
- `PATCH`: **Zusammenführen je Schlüssel.** Gesendete Schlüssel werden gesetzt, `null` entfernt einen Schlüssel, nicht gesendete bleiben.
  - Grund: Die Oberfläche kennt inaktive Felder nicht und würde deren Werte sonst löschen.
  - Das ändert das heutige Ersetzen beim Angebot und bei der Bestellung. Beides ist im Vertrag als „überholt“ vermerkt.
- Gespeichert wird nie `null`. Ein Schlüssel ist entweder mit gültigem Wert da oder fehlt.

**Pflichtfelder [R-03] – Startwert, Frage 40:**
- Pflicht gilt nur in den **Formular-Wegen**: `POST` und `PATCH` der sieben Objekte durch eine Person (Kanal `web` oder `api`) und beim Einreichen eines Firmenvorschlags (`POST /firmenvorschlaege`, die Werte reisen in `freigabe.daten` mit).
  - Bei `PATCH` wird Pflicht nur geprüft, wenn `zusatzfelder` mitgesendet wird. Dann muss der zusammengeführte Stand alle aktiven Pflichtfelder enthalten. So bleiben alte Datensätze bearbeitbar, wenn ein Feld nachträglich Pflicht wird.
- **Ausgenommen** sind alle automatischen Wege, die heute `zusatzfelder={}` setzen:
  - Website-Anfrage (K-20) und Lead aus einem Anruf (K-17);
  - Sprachnotiz/MCP-Entwurf (K-21);
  - Ausführung einer Freigabe (Firma `firmen_dienst.py:310`, Person, Auswahlwert);
  - Lead-Umwandlung;
  - Import (Z-01);
  - Duplizieren.
  Grund: Ein Pflichtfeld am `lead` darf K-20 nicht brechen. Eine Website-Anfrage ginge sonst verloren.
- Fehlt ein Pflichtfeld, zeigt die Detailseite „Pflichtangabe fehlt: …“ (Feld `zusatzfelder_fehlend` in der Ausgabe).

**Werte deaktivierter Felder [R-03]:**
- Sie **bleiben gespeichert**. Reaktivieren bringt sie zurück, es geht nichts verloren.
- Die Ausgabe liefert sie getrennt in `zusatzfelder_inaktiv` (nur lesend), `zusatzfelder` enthält nur aktive Felder.
- Schreiben ist nur mit `null` möglich (Entfernen).
- Beim **Duplizieren** eines Angebots (12.7) werden nur aktive Felder kopiert.
- Bei der **Ausführung einer Freigabe** verwirft die API Werte inzwischen deaktivierter Felder und Auswahlwerte, mit Hinweis `zusatzfeld_verworfen`.
- Endgültig entfernt werden Werte nur mit dem Datensatz oder über T-06 (14.11).

**Felder sind nach der Anlage in Kern-Angaben unveränderlich [R-03]:**
- `objekt`, `code`, `datentyp` und `auswahlliste` ändern sich nach der Anlage nicht. 409 `feld_unveraenderlich`, in der Datenbank per Trigger.
  - Grund: Die Werte hängen am `code`. Ein neuer Datentyp machte gespeicherte Werte ungültig, eine andere Liste ihre Codes sinnlos.
  - Der Weg für eine Korrektur: neues Feld anlegen, altes deaktivieren.
- Änderbar sind `bezeichnung`, `uebersetzungen` (T-04), `pflicht`, `aktiv`, `sortierung`.
- **Löschen** nur, solange kein Datensatz einen Wert hat. Sonst 409 `feld_in_verwendung` mit `details.anzahl` (Tippfehler bei der Anlage). Ein genutztes Feld wird deaktiviert.

**R-02 gilt auch für eigene Felder:**
- Ein Code, der mit `ek_`, `marge`, `materialmarge` oder `faktor` beginnt, ist **reserviert**. 422 `feldcode_reserviert`, in der Datenbank per CHECK.
- Grund: Die Ausgabe-Filter für Personen ohne `preise.ek_sehen` erkennen EK-Felder am Namen. Ein eigenes Feld „ek_sonderpreis“ am Angebot wäre für alle sichtbar und würde R-02 umgehen.
- Eigene Felder mit Einkaufspreis-Bezug gibt es damit nicht. **Frage 42.**
- Ebenso reserviert sind Codes gleich einem Spaltennamen des Objekts (z. B. `name`), damit es in Exporten keine Verwechslung gibt. Die API prüft das gegen `information_schema.columns`.

**Zweite Sicherung in der Datenbank (0008):**
- Trigger `zusatzfelder_pruefen(<objekt>)` an den sieben Tabellen (BEFORE INSERT OR UPDATE OF `zusatzfelder`). Er prüft:
  - Objekt;
  - jeder Schlüssel hat eine Definition;
  - ein geänderter Wert gehört zu einem aktiven Feld;
  - kein `null`;
  - grober JSON-Typ je `datentyp`.
- Gültige Auswahl-Codes, Längen und Pflicht prüft nur die API (der Trigger kennt Kanal und Formular nicht).
- Damit kann **kein** Weg ein neues Feld ohne `feld_definition` erzeugen, und `feld_definition` schreibt nur `felder.verwalten`.

**Kein Feld per MCP.** MCP-Entwürfe setzen keine Zusatzfelder. Lesende MCP-Werkzeuge liefern `zusatzfelder` wie die REST-Antwort.

### 14.4 Auswahllisten verwalten [R-03] [T-04]

Heute gibt es nur `POST /auswahllisten/{liste}/werte` (`felder.verwalten`) und den Vorschlag mit Freigabe (11.3). **Neu** (alle mit `felder.verwalten`):

| Aktion | Regel |
|---|---|
| Neue Liste `POST /auswahllisten` | Für eigene Felder vom Typ `auswahl`/`mehrfachauswahl`. `code` `^[a-z][a-z0-9_]*$`, nicht vorhanden (409 `liste_vorhanden`), `erweiterbar = true`, `system = false` |
| Liste umbenennen `PATCH /auswahllisten/{liste}` | nur `bezeichnung`. Systemlisten (`system = true`) nicht (409 `systemwert_gesperrt`) |
| Wert anlegen `POST /auswahllisten/{liste}/werte` | wie bisher, nur in erweiterbaren Listen |
| Wert ändern `PATCH /auswahllisten/{liste}/werte/{id}` | `bezeichnung` (Dublettenprüfung wie beim Anlegen: 409 `auswahlwert_doppelt`), `uebersetzungen`, `sortierung`, `aktiv` |
| Reihenfolge `PUT /auswahllisten/{liste}/reihenfolge` | Liste aller Wert-Ids in neuer Reihenfolge; vergibt `sortierung` 10, 20, 30 … |

- **`code` und `liste` eines Werts sind unveränderlich** (Trigger in 0008). Gespeicherte Werte in Fachspalten und in `zusatzfelder` hängen daran.
- **Systemwerte** (`system = true`): Bezeichnung und Übersetzungen dürfen geändert werden. **Deaktivieren nicht** (409 `systemwert_gesperrt`). Der Code verwendet sie (z. B. Phase `verloren`, Status `angebot`, Lead-Quelle `website`).
- **Reihenfolge fest** in `kundenstatus` (K-09: „Angebote zuerst“) und `projektphase` (P-03: Ablauf der Phasen): 409 `reihenfolge_fest`. Dort ist die Reihenfolge selbst eine Anforderung. In allen anderen Listen ist sie frei.
- **Deaktivieren eines benutzten Werts** ist erlaubt. Vorhandene Datensätze behalten ihn (Anzeige mit „(inaktiv)“). Neu wählen geht nicht mehr (`auswahlwert_unbekannt`, wie bisher). Die Antwort nennt `anzahl_verwendet` (Fachspalten über `auswahl_pruefen`-Zuordnung plus `zusatzfelder`), damit die Person weiß, was sie tut.
- **Kein Löschen von Werten.** Deaktivieren genügt, und das Protokoll bleibt lesbar.
- Ein neuer Wert in einer Liste, die ein Pflicht-Auswahlfeld nutzt, braucht nichts weiter.

### 14.5 Welche Rechte öffnen welche Verwaltungsbereiche [R-01] [R-03] [T-06] – offen aus STATUS

**Entscheidung:** Die Einstiegsseite `/verwaltung` ist eine Übersicht mit Kacheln. Sie erscheint in der Navigation, wenn die Person **mindestens eines** der Rechte der Bereiche hat. Jede Kachel erscheint nur mit ihrem Recht. Die API prüft dasselbe Recht (die Oberfläche blendet nur aus).

| Bereich | Pfad | Recht |
|---|---|---|
| Benutzer und Rechte, Rollenvorlagen (lesend) | `/verwaltung/benutzer`, `/verwaltung/rollenvorlagen` | `benutzer.verwalten` |
| Auswahllisten | `/verwaltung/auswahllisten` | `felder.verwalten` |
| Eigene Felder | `/verwaltung/felder` | `felder.verwalten` |
| Einstellungen, Produktgruppen und Faktoren, Lexware-Exportprofile | bestehend | `einstellungen.verwalten` (Faktoren zusätzlich `preise.ek_sehen`, 12.1) |
| Soll-Werte (W-01) | `/verwaltung/soll-werte` (ab Block W, 15.4) | `einstellungen.verwalten` (Recht-Bezeichnung nennt Soll-Werte schon) |
| Teams (W-03) | `/verwaltung/teams` (ab Block W, 15.9) | `benutzer.verwalten` |
| Textvorlagen | bestehend | `textvorlagen.verwalten` |
| Änderungsprotokoll | `/verwaltung/protokoll` | `protokoll.lesen` (14.6) |
| Datenschutz: Löschfristen, DSGVO-Vorgänge | `/verwaltung/datenschutz` (Teil 3) | `dsgvo.ausfuehren` |
| Import und Prüfliste | bestehend (`/import`) | `import.ausfuehren` |

- Die Ansicht `verwaltung` in `ansichten.ts` bekommt `rechte: ['benutzer.verwalten', 'felder.verwalten', 'einstellungen.verwalten', 'textvorlagen.verwalten', 'protokoll.lesen', 'dsgvo.ausfuehren']`.
- Die Unterseiten stehen mit `nav: 'keine'` in `ansichten.ts` und sind über die Kacheln erreichbar. So bleibt „Mehr“ am Handy kurz.
- Die schon vorhandenen Unterseiten (Einstellungen, Produktgruppen, Exportprofile, Textvorlagen) wandern ebenfalls unter die Übersicht (`nav: 'keine'`).
- **Hat niemand `felder.verwalten`** (heute der Fall, Frage 4/17 offen), zeigt die Übersicht Personen mit `benutzer.verwalten` (Abfrage `GET /rechte/inhaber?recht=felder.verwalten`) den Hinweis „Niemand darf neue Felder und Auswahlwerte anlegen. Recht vergeben unter Benutzer und Rechte.“ Der Admin kann es sich selbst geben. Das ist der vorgesehene Weg, bis Samuel entscheidet.

**Mailings, Auswertungen, Berichte in der Navigation (R-01, offen aus STATUS):** Die Navigation folgt den Rechten, die es seit 0001 gibt (§4.1):
- Mailings: `mailing.versenden` (unverändert).
- **Auswertungen:** `auswertung.alle` **oder** `auswertung.eigene`. Heute steht in `ansichten.ts` `[]`. Die externe Akquise (§4.1 „–“) sieht den Menüpunkt also, bekommt aber vom einzigen gebauten Endpunkt `GET /auswertungen/pipeline-ampel` schon 403 (`routers/wiedervorlagen.py`: `auswertung.alle` = alle, `auswertung.eigene` = nur eigene Zeile). Die Navigation zieht nach. Block W baut die übrigen Auswertungen nach derselben Regel.
- **Berichte:** `bericht.empfangen`.
- Die Zuordnung der Vorlagen selbst bleibt Frage 8.

**Kanal `api` (offen aus STATUS):** **Bestätigt, keine Migration.** Ein Bearer-Token der Art `api` setzt `app.kanal = 'api'` (`auth.py`, `KANAL_JE_TOKENART`). Der CHECK `aenderungsprotokoll_kanal_ck` enthält `api` seit 0002 (ab 0005 zusätzlich `kunde`). Neu ist nur ein Test: Eine Änderung mit API-Token erzeugt einen Protokolleintrag mit `kanal = 'api'` und `benutzer_id` des Token-Inhabers.

### 14.6 Änderungsprotokoll lesen: `GET /protokoll` [T-06] [R-02] [R-01]

**Wer liest (Startwert, Frage 39):**
- Nur Personen mit `protokoll.lesen` (Startwert GF), in der Verwaltungsseite und im Reiter „Änderungen“ der Detailseiten.
- Andere Personen sehen keinen Änderungsverlauf. Die vorhandenen Angaben `erstellt_von`, `geaendert_am` und `geaendert_von` an den Datensätzen bleiben für alle sichtbar.
- Grund: `alt`/`neu` enthalten alle Spalten eines Datensatzes, also auch Werte, die die Lese-API dieser Person ausblendet. Jede Lockerung bräuchte für jede Tabelle einen eigenen Feldfilter. Das Recht gibt es, und es ist bisher niemandem außer der GF zugedacht.

**Zeilenfilter R-02, ohne Nachbau für 50 Tabellen:**
- **Gesamtliste** (`/verwaltung/protokoll`, Filter frei): verlangt `protokoll.lesen` **und** `firma.lesen_alle`. Sonst 403 `keine_berechtigung` mit `details.recht = "firma.lesen_alle"`.
  - Grund: Wer nicht alle Kunden sehen darf, darf auch nicht deren Änderungen durchsuchen. Eine Zeilenprüfung über die Fremdschlüssel aller protokollierten Tabellen wäre aufwendig und fehleranfällig.
  - Die Kombination „Protokoll lesen, aber nicht alle Kunden“ ist ungewöhnlich und bekommt nur den Reiter.
- **Reiter „Änderungen“ an einem Datensatz** (`objekt` + `objekt_id`): verlangt `protokoll.lesen`, und der Datensatz muss für die Person **sichtbar** sein (gleiche Prüfung wie sein `GET`, sonst 404). Gezeigt werden die Einträge des Datensatzes und seiner direkten Unterdaten:

| `objekt` | Tabellen (Bezug) |
|---|---|
| `firma` | `firma` (id), `firma_typ` (firma_id) |
| `person` | `person` (id), `beschaeftigung` (person_id) |
| `projekt` | `projekt` (id), `projekt_beteiligung`, `projekt_provision`, `projekt_faktor` (projekt_id) |
| `angebot` | `angebot` (id), `angebot_position` (angebot_id) |
| `bestellung` | `bestellung` (id), `lieferung` (bestellung_id) |
| `lead` | `lead` (id) |

  Der Bezug wird über `coalesce(neu, alt) ->> '<spalte>'` gesucht. Gelöschte Unterzeilen sind so noch zu finden.
- **Benutzer und Rechte:** Einträge der Tabellen `benutzer`, `benutzer_recht`, `rollenvorlage_recht` und `zugangstoken` (hat keinen Trigger) sieht nur, wer zusätzlich `benutzer.verwalten` hat. Sonst werden sie aus dem Ergebnis gefiltert.

**Feldfilter R-02 (ohne `preise.ek_sehen`):**
- **Regel:** Das Protokoll zeigt ein Feld nur, wenn die Lese-API desselben Datensatzes es dieser Person zeigt.
- Umsetzung: eine Tabelle in `app/protokoll.py` (`EK_FELDER_JE_TABELLE` wird erweitert, `ohne_ek` bleibt die einzige Funktion), aus `schema.sql` und 0005 vollständig abgeleitet:

| Tabelle | ohne `preise.ek_sehen` |
|---|---|
| `bestellung`, `lieferung` | `ek_netto` entfernt (wie bisher) |
| `angebot_position` | `ek_einzel`, `ek_gesamt`, `faktor`, `faktor_quelle` entfernt (12.10: Faktor verrät EK) |
| `artikel` | `ek_listenpreis` entfernt |
| `aufschlagsfaktor`, `projekt_faktor` | **ganzer Eintrag** ausgeblendet (die Tabelle besteht im Kern aus dem Faktor) |
| `rechnung` mit `art = 'eingang'` (in `alt` oder `neu`) | **ganzer Eintrag** ausgeblendet (Lieferantenrechnung; `betrag_netto` ist am Namen nicht als EK erkennbar) |
| `freigabe` | `daten` über `freigabe_daten_filtern(typ, daten, darf_ek)` (12.8), also bei `mindestmarge` nur Angebotsnummer und Begründung |

- Ausgeblendete ganze Einträge filtert die SQL-Abfrage, damit `gesamt` und das Seitenblättern stimmen.
- Ein Test vergleicht die Tabelle mit allen Spalten in `information_schema.columns`, deren Name mit `ek_`, `faktor` oder `materialmarge` beginnt. Eine neue EK-Spalte ohne Eintrag lässt den Test scheitern. Ausgenommen: `projekt.co2_faktor_g_kwh` (P-16, kein Preis).

**Parameter:** `objekt`+`objekt_id` **oder** `tabelle` (+ `datensatz_id`), `benutzer_id`, `kanal` (wiederholbar), `aktion`, `von`/`bis` (Datum, Europe/Vienna, inklusiv), `seite`/`pro_seite` (max. 200). Neueste zuerst.

**Ausgabe:** `benutzer` als `{id, kuerzel, name}` (auch bei inaktiven), `geaenderte_felder` (bei UPDATE: Schlüssel mit `alt ≠ neu`, ohne `geaendert_am`/`geaendert_von`), `alt`, `neu`.

**Anzeige:**
- Verwaltungsseite: Filterleiste, Tabelle am PC, Karten am Handy. Je Eintrag nur die geänderten Felder als „alt → neu“, aufklappbar der ganze Stand.
- Reiter „Änderungen“ in Firma-, Person-, Projekt-, Angebot-, Bestellung- und Lead-Detail, nur mit `protokoll.lesen`.
- Kein MCP-Werkzeug.

### 14.7 R-02 quer über alle Blöcke: mechanische Prüfung [R-02] [T-07] [T-08]

**Entscheidung:** Der tester schreibt eine **Querschnittsprüfung** (`tests/test_r02_querschnitt.py`, Marker `R-02`). Sie hängt nicht an der Liste der Endpunkte, sondern liest sie aus der Anwendung.
- **Prüfer:** Person mit Vorlage `verkauf`, Abweichungen `firma.lesen_alle: false` und `preise.ek_sehen: false`. Sie ist Betreuerin einer eigenen Firma E.
- **Fremddaten:** eine Firma F mit dem Merkmal `R02FREMD` im Namen jedes zugehörigen Datensatzes, also:
  - Firma, Person und Beschäftigung;
  - Projekt, Angebot mit EK, Bestellung mit EK, Lieferung;
  - Kunden- und Lieferantenrechnung, Reklamation;
  - Verlaufseintrag, Dokument, Aufgabe, Lead;
  - Anruf mit F's Rufnummer, E-Mail;
  - ein Konzern mit E **und** F;
  - eine Tour mit F (genau: eigene Tour des Prüfers mit Stopps E, F, G in dieser Reihenfolge, angelegt, als F noch sichtbar war; G ist eine zweite eigene Firma, der Prüfer ist dort Betreuerin; 14.13 E4);
  - Aufgaben (14.13 E6): eine Aufgabe von F mit anderer verantwortlicher Person (Merkmal im `titel`), dazu eine eigene Aufgabe des Prüfers mit Firma F und Projekt von E (Merkmal nur im Namen von F, nicht im `titel`);
  - Benachrichtigungen des Prüfers (14.13 E5): je eine mit Bezug auf Projekt, Ausschreibung, Angebot und Lieferung von F und auf die eigene Aufgabe mit Firma F, jeweils mit dem Merkmal im `text`, eine davon ungelesen.
- **Lieferant L** (14.13 E3): eine zweite fremde Firma mit Typ `lieferant` und dem eigenen Merkmal `R02LIEF` im Namen, dazu eine Person, ein Verlaufseintrag und ein Dokument von L mit `R02LIEF`. Eine Bestellung **von E** mit Lieferant L, mit Lieferung und einer Reklamation zu dieser Lieferung; ein angenommenes Angebot von E mit dieser Bestellung.
- **Alle GET-Pfade aus `app.openapi()`:** Pfad-Parameter werden aus einer Zuordnung „Parametername → Id des Fremddatensatzes“ gefüllt. Ein **unbekannter Parametername lässt den Test scheitern**, damit ein neuer Endpunkt nicht ungeprüft bleibt. Listen-Endpunkte werden ohne Filter und mit `firma_id`/`projekt_id` von F aufgerufen.
  - **Erwartet:** 403/404/422, **oder** 200 ohne `R02FREMD` im Antworttext.
  - Außerdem darf **kein Schlüssel** (rekursiv, auch in `zusatzfelder`, `daten`, `alt`/`neu`) auf `^ek_`, `marge`, `faktor`, `materialmarge`, `lieferantenrechnungen`, `anzahl_ohne_ek`, `gruende` oder `unter_mindestmarge` passen. Das gilt **unabhängig vom Wert**: Ein solcher Schlüssel mit `null` ist ebenfalls ein Fund (Grundregel 14.13: ohne Recht fehlt das Feld). Zulässig sind nur die Ausnahmen unten.
  - `R02LIEF` darf nur als Wert von `name` in einem Objekt unter dem Schlüssel `lieferant` mit den Schlüsseln aus 14.13 E3 vorkommen, oder in `GET /lieferanten` (`{id, name, ort}`). Jedes andere Vorkommen ist ein Fund.
  - Auch der Text von 403/404-Antworten darf das Merkmal nicht enthalten.
- **Lesende POST und Downloads** werden ausdrücklich mitgeprüft: `POST /touren/vorschlag`, `POST /angebote/{id}/export` (Angebot von E, die Datei hat keine EK-Spalten), `GET /referenzliste?format=xlsx` (Zellen lesen), Dokument-Download.
- **Lesende MCP-Werkzeuge:** alle Werkzeuge mit `readOnlyHint` aus der Werkzeugliste des Servers, mit einem MCP-Token des Prüfers, gleiche Prüfung. Ein Werkzeug ohne Testaufruf lässt den Test scheitern.
- **Ausgenommen** (öffentlich, ohne Anmeldung): `/annahme/{token}`, `/t/{token}.gif`, `/abmelden/{token}`, `/gesundheit`, `/openapi.json`.
- **Ausnahmen mit Begründung, die der Test zulässt:**
  - `GET /firmen/aehnliche` und 409-Dublettenantworten: Name, PLZ, Ort **ohne `id`** (K-02/K-03, Block K).
  - `GET /lieferanten`: nur `{id, name, ort}` von Firmen mit Typ `lieferant` (13.6). F ist darum **kein** Lieferant; ein zweiter fremder Lieferant L prüft genau diese drei Felder.
  - **Lieferant einer sichtbaren Bestellung** (13.6, 14.13 E3): Objekt unter dem Schlüssel `lieferant` mit höchstens `id`, `name`, `sichtbar`, im Bestellvorschlag `ist_lieferant`. Stellen: `Bestellung`, `BestellungKurz`, `Lieferung.bestellung`, `Angebot.bestellungen[]`, Bestellvorschlag (`gruppen[]`, `bestehende_bestellungen[]`), `Reklamation`, und die lesenden MCP-Werkzeuge dazu. Mehr Schlüssel (Ort, Adresse, Telefon …) sind ein Fund.
  - **`ek_sichtbar`** (14.13 E1): erlaubt mit einem Wahrheitswert (`true`/`false`), nennt nur das eigene Recht. Jeder andere Wert ist ein Fund.
  - **Nicht** ausgenommen (14.13 E1, E2): `lieferantenrechnungen`, `materialmarge`, `materialmarge_anteil` (Nachkalkulation) und `anzahl_ohne_ek` (Angebot, Vergleich, Bestellvorschlag, `freigabe.daten`). Sie fehlen ohne `preise.ek_sehen` ganz.
  - `GET /telefon/erkennen` (K-17, Startwert): Ein Anruf einer nicht sichtbaren Firma zeigt nur den Namen ohne `id`, ohne Verlauf. Man muss wissen, wer anruft, um abzuheben. Das ist dieselbe Ausnahme wie bei der Dublettenprüfung. Falls der Code heute mehr liefert: anpassen.
  - **Planwerte des Projekts** (`marge_pct`, `erwartete_marge`, `erwartete_marge_gewichtet`, P-05/P-06) und `co2_faktor_g_kwh*` (P-16): Sie sind Schätzungen bzw. kein Preis, keine Einkaufspreise. Sie sind heute ohne `preise.ek_sehen` sichtbar (`routers/projekte.py`). Startwert, **Frage 41**.
  - **Ab Block W (15.2):** dieselben Planwerte `erwartete_marge`, `erwartete_marge_gewichtet` in Zeilen und Summen von `GET /auswertungen/forecast` und `GET /auswertungen/pipeline` (sonst nirgends in den Auswertungen); `lieferant: {id, name, sichtbar}` in den Zeilen von `GET /auswertungen/umsatz-marge?gruppe=lieferant`; `nur_sichtbare_firmen` (Wahrheitswert, eigenes Recht, wie `ek_sichtbar`). Neue Pfadparameter: `team_id`, `bericht_id`. Exporte `format=xlsx|csv` werden mit gelesenen Zellen geprüft.
- **Prüfpunkte, die der tester gezielt ansehen soll** (der architekt hat hier keinen Fehler im Code gesehen, aber auch nicht jeden Pfad gelesen):
  - Karte und Touren (Fähnchen und Stopps fremder Firmen); Touren genau nach 14.13 E4: Stopp F fehlt in `stopps` und `route`, `gesamt_km`, `dauer_minuten` und `km_vom_vorherigen` beim Stopp G sind `null`, beim Stopp E unverändert, `stopps_ausgeblendet: true`;
  - Konzern-Detail (Anzahl und Summen der Gesellschaften);
  - Heute anrufen;
  - Anrufliste (`erkannt_firma`);
  - E-Mails;
  - Dokumente;
  - Aufgaben mit verknüpfter fremder Firma (14.13 E6): fremde Aufgabe 404 und nicht in der Liste; eigene Aufgabe mit `firma: null`, `projekt` von E gesetzt; `?firma_id=` von F liefert eine leere Liste;
  - Benachrichtigungen (14.13 E5): keine der fünf erscheint in `GET /benachrichtigungen`, `gesamt` und `GET /benachrichtigungen/anzahl` zählen sie nicht, `POST …/{id}/gelesen` ergibt 404;
  - Freigaben (`daten`);
  - Mailing-Empfängervorschau (`mailing.versenden` ohne `firma.lesen_alle` sieht fremde Empfänger);
  - Referenzliste (nur `als_referenz_freigegeben`; ein nicht freigegebenes Projekt von F darf nicht erscheinen);
  - Nachkalkulation (14.13 E1: `lieferantenrechnungen`, `materialmarge`, `materialmarge_anteil` fehlen, `ek_sichtbar: false`);
  - Exporte.
  Jeder Fund wird ein Befund mit Kennung R-02 und geht an den backend.

### 14.8 Oberfläche (Vorgabe für den frontend) [R-01] [R-02] [R-03] [T-01] [T-04] [T-06]

- **Verwaltung-Übersicht** und **Benutzer und Rechte** wie 14.1 und 14.5. Alle Unterseiten am Handy bedienbar (T-01): Rechte-Liste als Akkordeon nach Gruppen, Schalter mit Text (nicht nur Farbe).
- **Eigene Felder** (`/verwaltung/felder`):
  - Auswahl des Objekts (Firma, Person, Ansprechpartner/Beschäftigung, Projekt, Angebot, Bestellung, Lead);
  - Liste mit Bezeichnung, Code, Datentyp, Liste, Pflicht, aktiv, Sortierung (Ziehen oder Pfeile);
  - „Feld anlegen“: Bezeichnung, Code (wird aus der Bezeichnung vorgeschlagen, änderbar bis zum Speichern), Datentyp, bei Auswahl die Liste oder „neue Liste anlegen“, Pflicht.
  - Nach der Anlage sind Code, Typ und Liste gesperrt, mit Hinweis warum. „Löschen“ nur ohne Werte, sonst „Deaktivieren“.
- **Auswahllisten** (`/verwaltung/auswahllisten`): Listen links, Werte rechts (am Handy nacheinander). Umbenennen, Übersetzung (it), aktiv, Reihenfolge, neuer Wert. Systemwerte mit Schloss-Symbol und Erklärung. In `kundenstatus` und `projektphase` keine Reihenfolge-Griffe.
- **Eine Komponente `Zusatzfelder`** (Anzeige und Bearbeitung) für alle sieben Objekte. Sie lädt `GET /felddefinitionen?objekt=` und rendert je Datentyp (Text, Zahl, Datum, Ja/Nein, Auswahl, Mehrfachauswahl). Pflichtfelder markiert, Fehler am Feld aus `details.feld`. Inaktive Werte grau und nur lesend.
  - Einbau: Firma anlegen/vorschlagen und Firma-Detail (Stammdaten), Person-Detail, Ansprechpartner-Dialog (Beschäftigung), Projekt anlegen/Detail, Angebot-Editor (Kopf), Bestellung anlegen/Detail, Lead-Detail.
  - Ohne definierte Felder erscheint nichts (kein leerer Kasten).
- **Änderungsprotokoll** und Reiter „Änderungen“ wie 14.6.
- **Navigation:** Auswertungen und Berichte nach Rechten (14.5).
- Alle Texte in `de.json` (T-04).

### 14.9 Rechte-Katalog: Bezeichnungen [R-01] [R-03] [T-06]

Keine neuen Rechte. 0008 passt nur Bezeichnungen und Kennungen an, damit die Rechte-Liste in der Oberfläche verständlich ist:
- `felder.verwalten`: „Eigene Felder und Auswahllisten anlegen und ändern“, `R-03`;
- `benutzer.verwalten`: „Benutzer, Rollenvorlagen und Rechte je Person verwalten“, `R-01, R-02, R-03`;
- `protokoll.lesen`: „Änderungsprotokoll lesen“, `T-06`;
- `dsgvo.ausfuehren`: „Auskunft, Anonymisierung und Löschfristen“, `T-06`.

### 14.10 Vorgabe für Migration 0008 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`. Vorher die Namen der unbenannten Constraints in `pg_constraint` prüfen.

```sql
-- 0008_block_r  [R-01] [R-02] [R-03] [T-06]

-- 0. Vorprüfungen (Abbruch mit Meldung statt stiller Änderung)
DO $$
DECLARE
  v text;
BEGIN
  IF EXISTS (SELECT 1 FROM (
       SELECT zusatzfelder z FROM firma UNION ALL SELECT zusatzfelder FROM person
       UNION ALL SELECT zusatzfelder FROM beschaeftigung UNION ALL SELECT zusatzfelder FROM projekt
       UNION ALL SELECT zusatzfelder FROM angebot UNION ALL SELECT zusatzfelder FROM bestellung
       UNION ALL SELECT zusatzfelder FROM lead) t WHERE jsonb_typeof(t.z) <> 'object') THEN
    RAISE EXCEPTION 'Migration 0008: zusatzfelder ist nicht überall ein JSON-Objekt; bitte von Hand klären.';
  END IF;
  SELECT string_agg(DISTINCT t.objekt || '.' || k, ', ') INTO v
  FROM (SELECT 'firma' objekt, zusatzfelder z FROM firma UNION ALL SELECT 'person', zusatzfelder FROM person
        UNION ALL SELECT 'beschaeftigung', zusatzfelder FROM beschaeftigung UNION ALL SELECT 'projekt', zusatzfelder FROM projekt
        UNION ALL SELECT 'angebot', zusatzfelder FROM angebot UNION ALL SELECT 'bestellung', zusatzfelder FROM bestellung
        UNION ALL SELECT 'lead', zusatzfelder FROM lead) t
  CROSS JOIN LATERAL jsonb_object_keys(t.z) k
  WHERE NOT EXISTS (SELECT 1 FROM feld_definition d WHERE d.objekt = t.objekt AND d.code = k);
  IF v IS NOT NULL THEN
    RAISE EXCEPTION 'Migration 0008: Zusatzfelder ohne feld_definition: % – Feld anlegen oder Werte von Hand entfernen (R-03).', v;
  END IF;
  IF EXISTS (SELECT 1 FROM feld_definition WHERE code ~ '^(ek_|marge|materialmarge|faktor)') THEN
    RAISE EXCEPTION 'Migration 0008: Felddefinition mit reserviertem Code (EK/Marge/Faktor, R-02); bitte von Hand klären.';
  END IF;
  IF EXISTS (SELECT 1 FROM feld_definition f JOIN auswahlliste l ON l.code = f.auswahlliste
             WHERE f.datentyp NOT IN ('auswahl', 'mehrfachauswahl')) THEN
    RAISE EXCEPTION 'Migration 0008: auswahlliste an einem Feld ohne Auswahl-Typ; bitte von Hand klären.';
  END IF;
END $$;

-- 1. Felddefinitionen: reservierte Codes, Liste nur bei Auswahl, Kern unveränderlich, Löschen nur ohne Werte [R-03] [R-02] (14.3)
ALTER TABLE feld_definition ADD CONSTRAINT feld_definition_code_reserviert_ck
  CHECK (code !~ '^(ek_|marge|materialmarge|faktor)');
ALTER TABLE feld_definition ADD CONSTRAINT feld_definition_liste_ck
  CHECK ((datentyp IN ('auswahl', 'mehrfachauswahl')) = (auswahlliste IS NOT NULL));

CREATE FUNCTION feld_definition_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_benutzt boolean;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.objekt IS DISTINCT FROM OLD.objekt OR NEW.code IS DISTINCT FROM OLD.code
       OR NEW.datentyp IS DISTINCT FROM OLD.datentyp OR NEW.auswahlliste IS DISTINCT FROM OLD.auswahlliste THEN
      RAISE EXCEPTION 'feld_unveraenderlich: objekt, code, datentyp und auswahlliste bleiben nach der Anlage gleich [R-03]'
        USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;
  EXECUTE format('SELECT EXISTS (SELECT 1 FROM %I WHERE zusatzfelder ? %L)', OLD.objekt, OLD.code) INTO v_benutzt;
  IF v_benutzt THEN
    RAISE EXCEPTION 'feld_in_verwendung: Feld % hat Werte; bitte deaktivieren [R-03]', OLD.code USING ERRCODE = 'check_violation';
  END IF;
  RETURN OLD;
END $$;
CREATE TRIGGER feld_definition_regeln_trg BEFORE UPDATE OR DELETE ON feld_definition
  FOR EACH ROW EXECUTE FUNCTION feld_definition_regeln();

-- 2. Zusatzfelder nur mit Definition [R-03] (14.3); TG_ARGV[0] = objekt
CREATE FUNCTION zusatzfelder_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  k   text;
  v   jsonb;
  d   feld_definition%ROWTYPE;
  ok  boolean;
BEGIN
  IF NEW.zusatzfelder IS NULL OR jsonb_typeof(NEW.zusatzfelder) <> 'object' THEN
    RAISE EXCEPTION 'zusatzfeld_typ: zusatzfelder muss ein Objekt sein [R-03]' USING ERRCODE = 'check_violation';
  END IF;
  FOR k, v IN SELECT * FROM jsonb_each(NEW.zusatzfelder) LOOP
    SELECT * INTO d FROM feld_definition WHERE objekt = TG_ARGV[0] AND code = k;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'zusatzfeld_unbekannt: % [R-03]', k USING ERRCODE = 'check_violation';
    END IF;
    IF NOT d.aktiv AND (TG_OP = 'INSERT' OR (OLD.zusatzfelder -> k) IS DISTINCT FROM v) THEN
      RAISE EXCEPTION 'zusatzfeld_inaktiv: % [R-03]', k USING ERRCODE = 'check_violation';
    END IF;
    ok := CASE d.datentyp
            WHEN 'text'            THEN jsonb_typeof(v) = 'string'
            WHEN 'zahl'            THEN jsonb_typeof(v) = 'number'
            WHEN 'ja_nein'         THEN jsonb_typeof(v) = 'boolean'
            WHEN 'datum'           THEN jsonb_typeof(v) = 'string' AND (v #>> '{}') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            WHEN 'auswahl'         THEN jsonb_typeof(v) = 'string'
            WHEN 'mehrfachauswahl' THEN jsonb_typeof(v) = 'array' AND jsonb_array_length(v) > 0
          END;
    IF NOT ok THEN
      RAISE EXCEPTION 'zusatzfeld_typ: % erwartet % [R-03]', k, d.datentyp USING ERRCODE = 'check_violation';
    END IF;
  END LOOP;
  RETURN NEW;
END $$;
-- je Tabelle (firma, person, beschaeftigung, projekt, angebot, bestellung, lead):
CREATE TRIGGER firma_zusatzfelder_trg BEFORE INSERT OR UPDATE OF zusatzfelder ON firma
  FOR EACH ROW EXECUTE FUNCTION zusatzfelder_pruefen('firma');
-- … ebenso person, beschaeftigung, projekt, angebot, bestellung, lead

-- 3. Auswahlwerte: Code und Liste fest, Systemwerte bleiben aktiv [R-03] (14.4)
CREATE FUNCTION auswahlwert_regeln() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.code IS DISTINCT FROM OLD.code OR NEW.liste IS DISTINCT FROM OLD.liste THEN
    RAISE EXCEPTION 'auswahlwert_unveraenderlich: code und liste bleiben gleich [R-03]' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.system AND NOT NEW.aktiv THEN
    RAISE EXCEPTION 'systemwert_gesperrt: Systemwert % kann nicht deaktiviert werden [R-03]', OLD.code USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER auswahlwert_regeln_trg BEFORE UPDATE ON auswahlwert
  FOR EACH ROW EXECUTE FUNCTION auswahlwert_regeln();

-- 4. Schutz des letzten Admins [R-01] (14.2)
CREATE FUNCTION admin_anzahl() RETURNS integer
LANGUAGE sql STABLE AS $$
  SELECT count(*)::int FROM benutzer b
  WHERE b.aktiv AND b.passwort_hash IS NOT NULL
    AND EXISTS (SELECT 1 FROM v_benutzer_recht v WHERE v.benutzer_id = b.id AND v.recht_code = 'benutzer.verwalten')
$$;

CREATE FUNCTION admin_schutz_pruefen() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_betroffen boolean := false;
BEGIN
  IF current_setting('app.admin_schutz', true) = 'aus' THEN
    RETURN NULL;
  END IF;
  IF TG_TABLE_NAME = 'benutzer' THEN
    -- alte Zeile war Admin (Vorlage oder Zusatz, kein Entzug)
    v_betroffen := OLD.aktiv AND OLD.passwort_hash IS NOT NULL AND (
         (EXISTS (SELECT 1 FROM rollenvorlage_recht WHERE rollenvorlage_id = OLD.rollenvorlage_id AND recht_code = 'benutzer.verwalten')
          AND NOT EXISTS (SELECT 1 FROM benutzer_recht WHERE benutzer_id = OLD.id AND recht_code = 'benutzer.verwalten' AND NOT erlaubt))
      OR EXISTS (SELECT 1 FROM benutzer_recht WHERE benutzer_id = OLD.id AND recht_code = 'benutzer.verwalten' AND erlaubt));
  ELSIF TG_TABLE_NAME = 'benutzer_recht' THEN
    v_betroffen := (TG_OP = 'DELETE' AND OLD.recht_code = 'benutzer.verwalten' AND OLD.erlaubt)
                OR (TG_OP IN ('INSERT', 'UPDATE') AND NEW.recht_code = 'benutzer.verwalten' AND NOT NEW.erlaubt)
                OR (TG_OP = 'UPDATE' AND OLD.recht_code = 'benutzer.verwalten' AND OLD.erlaubt);
  ELSE  -- rollenvorlage_recht
    v_betroffen := OLD.recht_code = 'benutzer.verwalten';
  END IF;
  IF NOT v_betroffen THEN
    RETURN NULL;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext('ecocan:letzter_admin'));   -- gegen den Wettlauf (14.2)
  IF admin_anzahl() = 0 THEN
    RAISE EXCEPTION 'letzter_admin: Mindestens eine aktive Person mit Login muss Benutzer und Rechte verwalten können [R-01]'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER benutzer_admin_schutz_trg AFTER UPDATE OF aktiv, passwort_hash, rollenvorlage_id OR DELETE ON benutzer
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();
CREATE CONSTRAINT TRIGGER benutzer_recht_admin_schutz_trg AFTER INSERT OR UPDATE OR DELETE ON benutzer_recht
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();
CREATE CONSTRAINT TRIGGER rollenvorlage_recht_admin_schutz_trg AFTER UPDATE OR DELETE ON rollenvorlage_recht
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION admin_schutz_pruefen();
-- Hinweis: Bei benutzer wird OLD mit dem Rechte-Stand zum Prüfzeitpunkt bewertet. Ändert dieselbe Transaktion
-- auch benutzer_recht, fängt der zweite Trigger den Fall; geprüft wird in beiden Fällen der Endstand.

-- 5. Recht-Bezeichnungen [R-01] [R-03] [T-06] (14.9)
UPDATE recht SET bezeichnung = 'Eigene Felder und Auswahllisten anlegen und ändern', kennungen = 'R-03' WHERE code = 'felder.verwalten';
UPDATE recht SET bezeichnung = 'Benutzer, Rollenvorlagen und Rechte je Person verwalten', kennungen = 'R-01, R-02, R-03' WHERE code = 'benutzer.verwalten';
UPDATE recht SET bezeichnung = 'Auskunft, Anonymisierung und Löschfristen', kennungen = 'T-06' WHERE code = 'dsgvo.ausfuehren';

COMMENT ON COLUMN aenderungsprotokoll.kanal IS
  'web = Oberfläche, api = REST mit persönlichem Token (bestätigt in Block R), mcp = MCP-Server, job = Worker/Migration, import = Excel-Import, integration = Telefonanlage/Website ohne Login, abmeldung = Person über Abmelde-Link, kunde = Annahmeseite; NULL = ohne Kontext. [T-06]';
```

**Downgrade** (vollständig umkehrbar): Trigger und Funktionen aus 1–4 löschen, die beiden CHECKs an `feld_definition` löschen, Recht-Bezeichnungen auf den Stand von 0007 (`schema.sql` bzw. 0007), Spaltenkommentar wie 0005. Keine Daten gehen verloren.

**Code-Anpassungen, die zu 0008 gehören (backend):**
- `modelle.py`: Klasse `FeldDefinition`.
- Neu `app/zusatzfelder.py`: `pruefen(sitzung, objekt, eingabe, bisher, formular: bool) -> dict`, `ausgeben(sitzung, objekt, werte) -> (aktiv, inaktiv, fehlend)`, Abbildung der Trigger-Codes.
- Neu `routers/felddefinitionen.py`.
- `routers/auswahl.py`: neue Endpunkte aus 14.4.
- Alle Schreib-Endpunkte der sieben Objekte nehmen `zusatzfelder` an und rufen `pruefen` auf:
  - Firma, Firmenvorschlag, Person, Beschäftigung/Ansprechpartner, Projekt, Lead (PATCH);
  - Angebot und Bestellung auf Zusammenführen umstellen;
  - Duplizieren kopiert nur aktive Felder.
- Ausgaben ergänzen um `zusatzfelder_inaktiv` und `zusatzfelder_fehlend`.
- `routers/benutzer.py`:
  - Sperre und Prüfung `letzter_admin`;
  - `rechte_detail`, `ist_letzter_admin`;
  - Bereinigen überflüssiger Abweichungen;
  - Token widerrufen.
- `routers/auth.py`: `POST /auth/passwort`.
- `routers/protokoll.py` (14.6) und `protokoll.py` (Tabelle EK-Felder).
- Fehler-Mapping für `letzter_admin` auch um `commit()`.
- Test-Fixtures auf `app.admin_schutz` bzw. TRUNCATE prüfen.
- `firmen_dienst.py` (Ausführung der Freigabe `firma_anlage`): `daten.zusatzfelder` übernehmen statt fest `{}`. Werte inaktiver oder gelöschter Felder bzw. Auswahlwerte verwerfen, Hinweis `zusatzfeld_verworfen`.
- **Vorhandene Tests und Daten mit freien Schlüsseln:** `tests/test_a04_a05_aehnliche_duplizieren.py` legt ein Angebot mit `{"rahmenvertrag": "RV-1"}` ohne Definition an. Nach 0008 ist das 422.
  - Der Test legt zuerst eine `feld_definition` (`angebot`, `rahmenvertrag`, `text`) an.
  - Die Vorprüfung von 0008 bricht auf einer Entwicklungs-Datenbank mit solchen Altwerten ab. Dort die Werte von Hand entfernen oder das Feld anlegen (nicht in der Migration raten).
- Ändert ein Admin per `PATCH /benutzer/{id}` sein **eigenes** Passwort, bleibt seine laufende Sitzung bestehen (wie `POST /auth/passwort`).
- Beschäftigung: `zusatzfelder` in `POST /personen` (Objekt `beschaeftigung`), `POST /personen/{id}/beschaeftigungen`, `PATCH /beschaeftigungen/{id}`, `POST /personen/{id}/firmenwechsel`. Lead: `POST /leads` (manuell, Formular-Weg mit Pflicht) und `PATCH /leads/{id}`.

### 14.11 Teil 3: DSGVO-Löschung, Auskunft, Löschfristen [T-06] – eigener Vertrag, Migration 0009

T-06 ist keine R-Kennung, hängt aber an denselben Rechten (`dsgvo.ausfuehren`, `protokoll.lesen`). Der Teil kommt **nach** Teil 1 und 2 und blockiert sie nicht.

**Auskunft** (`GET /personen/{id}/auskunft`, `dsgvo.ausfuehren`, Person muss sichtbar sein):
- Liefert JSON mit allem zur Person:
  - Stammdaten, Beschäftigungen, Zusatzfelder;
  - Verlaufseinträge mit `person_id`, Aufgaben, Projektbeteiligungen als Ansprechpartner, Angebote als Ansprechpartner;
  - E-Mails mit einer ihrer Adressen in Absender/Empfänger, Anrufe mit `erkannt_person_id` oder ihrer Rufnummer;
  - Mailing-Empfänger, Freigaben (`person_anlage`/`person_aenderung`), Leads mit ihr als Tippgeber, Veranstaltungsteilnahmen;
  - DSGVO-Vorgänge und die Protokolleinträge dieser Datensätze.
- Legt einen `dsgvo_vorgang` (`auskunft`) an.
- Die Oberfläche bietet „Herunterladen (JSON)“ und eine **Druckansicht** (PDF über den Druckdialog des Browsers). Es kommt kein PDF-Modul ins Backend (§1, Standardbausteine). Startwert, Teil von Frage 43.

**Anonymisieren auf Knopfdruck** (`POST /personen/{id}/anonymisieren`, `dsgvo.ausfuehren`). Vorher zeigt `GET /personen/{id}/anonymisieren/vorschau`, was sich ändert, und eine **Trefferliste in Freitexten**.

Startwert Frage 43: **Anonymisieren statt Zeile löschen.**
- Verweise aus Verlauf, Angeboten und Projekten bleiben gültig. Die Person heißt danach „Gelöschte Person“.

Was im selben Aufruf geschieht, in einer Transaktion:

| Datensatz | Änderung |
|---|---|
| `person` | `anrede`, `titel`, `mobil`, `notiz`, `werbung_*` (außer `werbung_widerspruch_am`), `abmelde_token` → NULL; `vorname` = „Gelöschte“, `nachname` = „Person“; `zusatzfelder` = `{}`; `anonymisiert_am` = now() |
| `beschaeftigung` der Person | `telefon`, `email` → NULL; `zusatzfelder` = `{}`; Funktion und Abteilung bleiben (geschäftlich, ohne Name kein Personenbezug) |
| `anruf` mit `erkannt_person_id` | `rufnummer` geschwärzt (Wert nach den Constraints der Spalte, der backend prüft sie), Zuordnung bleibt |
| `email_nachricht` | Adressen der Person in `absender`/`empfaenger` → „[geschwärzt]“; Betreff und Inhalt bleiben (Frage 44) und erscheinen in der Trefferliste |
| `mailing_empfaenger` der Person | Adresse und Name geschwärzt, Status bleibt (Nachweis K-19) |
| `freigabe` `person_anlage`/`person_aenderung` mit Bezug auf die Person | personenbezogene Schlüssel in `daten` → „[geschwärzt]“ |
| ausgewählte Freitext-Treffer (`freitext_schwaerzen`) | Name, E-Mail und Rufnummern der Person im Text → „[geschwärzt]“: Verlaufseinträge, `lead` (Rohangaben), `erfassung_entwurf.eingabe_text`, Notizen |
| `aenderungsprotokoll` | In **allen** Einträgen der oben geänderten Datensätze werden die personenbezogenen Werte in `alt`/`neu` geschwärzt. Das gilt **einschließlich der Einträge, die dieser Aufruf gerade selbst geschrieben hat** (deren `alt` enthält die gelöschten Werte). Darum läuft das Schwärzen als letzter Schritt in derselben Transaktion. |
| `dsgvo_vorgang` | `loeschung` mit `erledigt_von`, `ergebnis` = Zusammenfassung (Anzahlen, keine gelöschten Werte) |

- Ein **Pflicht-Test** prüft: Nach dem Anonymisieren steht kein ursprünglicher Name, keine Adresse und keine Rufnummer der Person mehr in irgendeiner Spalte von `aenderungsprotokoll`.
  - Die Testperson hat Mobilnummer, Durchwahl, E-Mail, Anruf, Mailing, Freigabe, Zusatzfeld und Verlauf.
  - Geprüft wird per `alt::text`/`neu::text LIKE`.
- **Belege mit Aufbewahrungspflicht** (Angebote, Bestellungen, Rechnungen, E-Mail-Inhalte) bleiben unverändert. Startwert, **Frage 44** (rechtlich prüfen).
- **Backups** enthalten die alten Werte, bis sie nach `backup_aufbewahrung_tage` gelöscht sind. Das steht in der Antwort der Auskunft und in `ABNAHME.md`.
- 409 `bereits_anonymisiert`. Die Bestätigung verlangt den bisherigen Nachnamen im Body (gegen Fehlklicks), sonst 422 `bestaetigung_falsch`.

**Protokoll ist nur zum Schwärzen änderbar (0009):**
- Neuer Trigger `aenderungsprotokoll_schutz_trg` (BEFORE UPDATE OR DELETE ON `aenderungsprotokoll`). Er lehnt jede Änderung ab, außer:
  - `app.dsgvo = 'schwaerzen'` (nur der Anonymisieren-Endpunkt setzt das per `SET LOCAL`);
  - `app.kanal = 'job'` mit `app.dsgvo = 'loeschfrist'` (Worker, Löschfristen).
- Grund: Ein Änderungsprotokoll, das jeder Code-Pfad still ändern kann, ist kein Nachweis.
- Der Trigger heißt nicht `*_protokoll_trg`, der Abdeckungstest (10.1) bleibt unberührt.
- **Test-Teardown:** `DELETE FROM aenderungsprotokoll` scheitert danach. Fixtures nutzen `TRUNCATE` (löst keine Zeilen-Trigger aus) oder `SET LOCAL app.dsgvo = 'schwaerzen'`. Der backend prüft die Fixtures vor 0009.

**Löschfristen** (`GET /loeschregeln`, `PATCH /loeschregeln/{objekt}` mit `frist_monate`, `aktiv`; Recht `dsgvo.ausfuehren`):
- Der Worker-Job wendet nur aktive Regeln mit gesetzter Frist an. Startwerte bleiben leer und inaktiv, bis Frage 7 beantwortet ist. Bis dahin wird nichts automatisch gelöscht.
- Jeder Lauf erzeugt einen `dsgvo_vorgang` je betroffener Person bzw. einen Sammeleintrag je Objekt.

**Oberfläche:**
- Person-Detail: Knöpfe „Auskunft“ und „Anonymisieren“ mit Vorschau, Trefferliste und Bestätigung (nur mit `dsgvo.ausfuehren`).
- Verwaltung „Datenschutz“: Löschfristen, Liste der DSGVO-Vorgänge.

```sql
-- 0009_t06_dsgvo  [T-06]
CREATE FUNCTION aenderungsprotokoll_schutz() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('app.dsgvo', true) = 'schwaerzen'
     OR (current_setting('app.dsgvo', true) = 'loeschfrist' AND current_setting('app.kanal', true) = 'job') THEN
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
  END IF;
  RAISE EXCEPTION 'protokoll_unveraenderlich: das Änderungsprotokoll wird nur beim Schwärzen nach DSGVO geändert [T-06]'
    USING ERRCODE = 'check_violation';
END $$;
CREATE TRIGGER aenderungsprotokoll_schutz_trg BEFORE UPDATE OR DELETE ON aenderungsprotokoll
  FOR EACH ROW EXECUTE FUNCTION aenderungsprotokoll_schutz();
-- Downgrade: Trigger und Funktion löschen.
```

### 14.12 Umsetzung in Scheiben

**Teil 1 – R-03 Felder und Auswahllisten, Admin-Schutz, Kanal `api` (Migration 0008)**
- Backend:
  - 0008 nach 14.10;
  - `FeldDefinition`, `app/zusatzfelder.py`, `routers/felddefinitionen.py`;
  - Auswahllisten-Endpunkte (14.4);
  - Validierung und Zusammenführen in allen sieben Objekten;
  - Benutzer-Endpunkte (Admin-Schutz, `rechte_detail`, `ist_letzter_admin`, Bereinigung, Token widerrufen), `POST /auth/passwort`;
  - `GET /rechte/inhaber?recht=` für den Hinweis „niemand hat `felder.verwalten`“ (14.5);
  - Beispieldaten: je ein eigenes Feld an Firma (Auswahl) und Projekt (Datum), erfundene Namen.
- Frontend:
  - Verwaltung-Übersicht, Benutzer und Rechte, Rollenvorlagen (lesend);
  - Eigene Felder, Auswahllisten;
  - Komponente `Zusatzfelder` in allen sieben Formularen und Detailseiten;
  - Navigation Auswertungen/Berichte nach Rechten.
- Tests je Kennung:
  - `[R-01]`:
    - Benutzer anlegen, Vorlage wechseln (Abweichungen bleiben, überflüssige werden bereinigt), deaktivieren (Token widerrufen, Anfrage mit altem API-Token 401);
    - alle vier Admin-Wege 409 `letzter_admin`, auch als die Person selbst;
    - zwei gleichzeitige Entzüge (zwei Verbindungen, Barriere) → genau einer scheitert;
    - mit zwei Admins geht der Entzug bei einem;
    - Oberfläche: Admin vergibt einer Person ein Recht, die Person sieht danach den Bereich.
  - `[R-02]`:
    - Schalter „Alle Kunden lesen“ aus → fremde Firma 404, eigene sichtbar;
    - „Einkaufspreise sehen“ aus → EK-Felder fehlen im Angebot;
    - beides über die Oberfläche gesetzt und über die API nachgeprüft;
    - Feldcode `ek_test` → 422 `feldcode_reserviert`.
  - `[R-03]`:
    - `felder.verwalten` in keiner Vorlage (Abfrage `rollenvorlage_recht`);
    - ohne das Recht 403 auf `POST /felddefinitionen`, `POST /auswahllisten`, `PATCH …/werte/{id}`;
    - **unbekannter Schlüssel in `zusatzfelder` an allen sieben Objekten 422** (REST) und **in der Datenbank abgelehnt** (direktes UPDATE);
    - Datentyp, Auswahl-Code, inaktives Feld, Pflicht (Formular ja, Website-Lead nein);
    - PATCH führt zusammen, `null` entfernt;
    - Datentyp-Änderung 409; Löschen mit Werten 409;
    - Systemwert deaktivieren 409; Reihenfolge `kundenstatus` 409; Umbenennen sichtbar in der Firmenliste;
    - Duplizieren kopiert nur aktive Felder.
  - `[T-06]`:
    - Änderung mit API-Token → `kanal = 'api'`;
    - Trigger-Abdeckung grün;
    - `upgrade → downgrade → upgrade` fehlerfrei.

**Teil 2 – Protokoll lesen, Anzeigen, R-02-Querschnitt**
- Backend: `GET /protokoll` (14.6) mit Zeilen- und Feldfilter, Abdeckungstest der EK-Spalten. Befunde aus der Querschnittsprüfung beheben.
- Frontend: `/verwaltung/protokoll`, Reiter „Änderungen“ in sechs Detailseiten.
- Tests je Kennung:
  - `[T-06]`:
    - Filter Tabelle, Datensatz, Benutzer, Zeitraum, Kanal; Seitenblättern;
    - `geaenderte_felder` stimmt;
    - Objekt `angebot` zeigt auch Positionen, Objekt `bestellung` auch Lieferungen.
  - `[R-01]`:
    - ohne `protokoll.lesen` 403;
    - Einträge zu `benutzer_recht` nur mit `benutzer.verwalten`.
  - `[R-02]`:
    - Gesamtliste ohne `firma.lesen_alle` 403;
    - Reiter einer nicht sichtbaren Firma 404;
    - ohne `preise.ek_sehen` fehlen die EK-Felder je Tabelle aus 14.6, `aufschlagsfaktor`- und Eingangsrechnungs-Einträge fehlen ganz, `gesamt` stimmt;
    - **Querschnittsprüfung 14.7** (tester, unabhängig) grün oder mit Befunden.

**Teil 3 – T-06 (Migration 0009, eigener Vertrag)**
- Backend:
  - 0009;
  - Auskunft;
  - Vorschau und Anonymisieren mit Schwärzen (14.11);
  - Löschfristen-Endpunkte und Worker-Job (wirkt erst mit Frist);
  - DSGVO-Vorgänge.
- Frontend: Person-Detail (Auskunft, Anonymisieren), Verwaltung „Datenschutz“.
- Tests je Kennung:
  - `[T-06]`:
    - Auskunft enthält alle Bereiche der Testperson und legt einen Vorgang an;
    - nach dem Anonymisieren steht kein ursprünglicher Wert in `aenderungsprotokoll` (auch nicht im Eintrag der Anonymisierung selbst), in `anruf`, `email_nachricht`-Adressen, `mailing_empfaenger`, `freigabe.daten`;
    - ausgewählte Freitexte geschwärzt, nicht ausgewählte unverändert;
    - zweiter Aufruf 409;
    - `UPDATE aenderungsprotokoll` ohne Kontext scheitert;
    - Löschfrist leer → Job löscht nichts.
  - `[R-01]`: ohne `dsgvo.ausfuehren` 403.
  - `[R-02]`: Auskunft zu einer Person einer nicht sichtbaren Firma 404.

### 14.13 Entscheidungen nach der R-02-Stichprobe [R-02] [P-10] [A-03] [B-01] [B-02] [B-03] [K-18] [P-14] [T-07] [T-08]

Anlass: Der backend hat bei seiner Stichprobe zu 14.7 Widersprüche zwischen 14.7 und dem Vertrag gefunden (STATUS, Block R). Grundregel für alles Folgende, wie in Block B (§13.10): **Ohne Recht fehlt ein Feld ganz, es steht nicht mit `null` da.** So bleibt die Schlüsselprüfung in 14.7 ohne Bedingungen. Ein späterer Fehler, der wieder Zahlen liefert, fällt dann schon am Schlüssel auf und nicht erst an einem Wert.

**E1. Nachkalkulation ohne `preise.ek_sehen`: Schlüssel fehlen [P-10] [R-02]**
- Entscheidung: `lieferantenrechnungen`, `materialmarge` und `aufteilung[].materialmarge_anteil` **fehlen** ohne `preise.ek_sehen`. Es gibt kein `null` mehr, keine Ausnahme in 14.7.
- `ek_sichtbar` bleibt (`true`/`false`). Der Schlüssel nennt das eigene Recht der anfragenden Person, keinen Preis. Er bekommt eine eigene Ausnahme in 14.7 (nur Wahrheitswert).
- Mit `preise.ek_sehen` ändert sich nichts.
- Begründung: gleiche Regel wie Bestellung, Lieferung und Vergleich (§13.10). Das frontend zeigt die drei Werte ohnehin nur bei `ek_sichtbar` (`seiten/projekt/Rechnungen.tsx`). Die Oberfläche ändert sich also nicht, nur die Typen.
- backend:
  - `GET /projekte/{id}/nachkalkulation` (`routers/rechnungen.py`, Schema in `schemas_projekte_b.py`): Die drei Felder werden ohne Recht weggelassen, z. B. mit `response_model_exclude_unset=True` und optionalen Feldern ohne Vorgabewert im Ergebnis.
  - `tests/test_p10_nachkalkulation.py`, Test `test_p10_r02_ohne_ek_keine_lieferantenrechnungen_und_keine_marge` (ab Zeile 116):
    - `n["lieferantenrechnungen"] is None and n["materialmarge"] is None` wird zu `"lieferantenrechnungen" not in n and "materialmarge" not in n`;
    - `all(z["materialmarge_anteil"] is None …)` wird zu `all("materialmarge_anteil" not in z …)`;
    - `ek_sichtbar is False`, `kundenrechnungen == 10000.0` und `anteil_pct == 100.0` bleiben.
  - Die Positivtests mit Recht (Zeilen 29 ff. und 63 ff.) bleiben unverändert.
- tester, Abnahmetest `tests/abnahme/test_abnahme_p08_p14_ablauf.py`, `test_abnahme_p10_r02_ohne_ek_recht_keine_lieferantenrechnungen` (ab Zeile 206):
  - Zeile 218 wird zu `"lieferantenrechnungen" not in n and "materialmarge" not in n and n["ek_sichtbar"] is False`;
  - Zeile 219 wird zu `all("materialmarge_anteil" not in a for a in n["aufteilung"])`;
  - neu dazu: `"4000.0" not in …text` (die Materialmarge 10000 − 6000; mit `.0`, weil Zeitstempel wie `.584000` sonst zufällig treffen), neben dem bestehenden `"6000" not in …text`;
  - alles andere bleibt, auch der Positivtest `test_abnahme_p10_nachkalkulation_materialmarge_beim_verkaeufer`.
  - P-10 wird damit nicht abgeschwächt: Mit Recht werden dieselben Beträge erwartet, ohne Recht wird strenger geprüft.
- frontend: In `api/typen.ts` werden die drei Felder optional (`?: number | null`), und `test/rechnungen.test.tsx` lässt sie im Beispiel ohne EK weg. Sonst bleibt alles gleich.

**E2. `anzahl_ohne_ek` im Angebot: fehlt ohne `preise.ek_sehen` (H-A4 vereinheitlicht) [A-03] [R-02]**
- Befund: Die Frage in STATUS stimmt nur für das Angebot.
  - Vergleich (`aktuell`, `vorjahr_werte`, `veraenderung`), Bestellvorschlag (`gruppen[]`) und `freigabe.daten` liefern `anzahl_ohne_ek` schon heute nur mit Recht (Code `bestellung_dienst.kennzahlen_ausgeben`, `veraenderung`, `routers/bestellungen.py` Bestellvorschlag, `angebot_dienst.EK_DATEN_SCHLUESSEL`; Vertrag §13.10).
  - Die Bestellung selbst hat den Schlüssel nicht.
  - Nur `Angebot.kalkulation.anzahl_ohne_ek` steht für alle (`angebot_dienst.kalkulation_ausgeben`).
- Entscheidung: **angleichen**. `kalkulation.anzahl_ohne_ek` fehlt ohne `preise.ek_sehen`, wie überall sonst. Keine Ausnahme in 14.7. H-A4 ist damit erledigt.
- Begründung:
  - `anzahl_ohne_ek > 0` ist genau der Margengrund `ek_fehlt`. Nach 12.10 gibt es ohne Recht **nirgends** Margengründe. Die Zahl verrät also den Grund, den die API an anderer Stelle verbirgt.
  - Ohne `preise.ek_sehen` ist die Freigabe immer nötig (12.10), die Zahl hilft der Person nicht weiter.
  - Das frontend zeigt den Wert im Angebot nicht an (nur im Freigabe-Dialog aus `daten`, mit Recht).
- backend:
  - `angebot_dienst.kalkulation_ausgeben`: `anzahl_ohne_ek` in den Block `if darf_ek:` verschieben;
  - `schemas_angebote.py` Zeile 141: `anzahl_ohne_ek: int | None = None`, Ausgabe ohne Recht ohne den Schlüssel (wie die übrigen EK-Felder der Kalkulation);
  - `tests/test_a03_mindestmarge.py` Zeile 220: Die erwartete Kalkulation ohne Recht ist `{"vk_netto": 1100.0, "vk_optional": 6.0, "anzahl_pflicht": 1}`;
  - der Positivtest mit Recht (`test_abnahme_a01_a05_angebote.py` Zeile 396, `anzahl_ohne_ek == 1`) bleibt.
- tester: In `tests/abnahme/test_abnahme_a06_a08_prio23.py` den Kommentar in Zeile 530 streichen und `anzahl_ohne_ek` in `EK_SCHLUESSEL` aufnehmen.
- frontend: `api/typenAngebot.ts` Zeile 53 wird `anzahl_ohne_ek?: number`, sonst nichts.

**E3. Lieferant in Bestellungen, Lieferungen und Reklamationen: Ausnahme genau gefasst [B-01] [B-02] [P-18] [R-02]**
- Entscheidung: bestätigt (§13.6). Wer eine Bestellung sehen darf, sieht ihren Lieferanten mit Id und Name, auch wenn er die Lieferantenfirma sonst nicht sehen darf. Nur so lässt sich die Bestellung bearbeiten und nachfragen.
- Genau zulässig ist **nur** ein Objekt unter dem Schlüssel `lieferant` mit höchstens diesen Schlüsseln: `id`, `name`, `sichtbar`, im Bestellvorschlag zusätzlich `ist_lieferant`. Keine Adresse, kein Ort, kein Telefon, keine Personen, kein Verlauf.
- Die Stellen:
  - `Bestellung.lieferant` und `BestellungKurz.lieferant` (`{id, name, sichtbar}`);
  - `Lieferung.bestellung.lieferant` (`{id, name}`);
  - `Angebot.bestellungen[].lieferant` und im Bestellvorschlag `bestehende_bestellungen[].lieferant` (`{id, name}`) sowie `gruppen[].lieferant` (`{id, name, ist_lieferant}`);
  - `Reklamation.lieferant` (`{id, name}`);
  - dazu `GET /lieferanten` (`{id, name, ort}`, 13.6) wie bisher.
  - Gilt auch für die lesenden MCP-Werkzeuge, die diese Ausgaben liefern.
- backend: nichts zu ändern, sofern keine dieser Stellen mehr Schlüssel liefert. Findet der tester mehr, ist das ein Befund R-02.

**E4. Touren mit ausgeblendeten Stopps: Strecken, die einen ausgeblendeten Stopp berühren, sind `null` [K-18] [R-02]**
- (Hier `null` statt Weglassen: Diese Felder sind schon heute `null`-fähig, z. B. beim ersten Stopp, und passen auf kein verbotenes Muster aus 14.7. Die Grundregel oben gilt für EK-Felder.)
- Entscheidung: **nicht zulässig** in der bisherigen Form. `gesamt_km` allein nennt keine Firma. Zusammen mit `km_vom_vorherigen` des nächsten Stopps ergeben sich aber zwei Entfernungen von zwei bekannten Punkten (vorheriger und nächster sichtbarer Stopp), und damit lässt sich der Ort des ausgeblendeten Stopps eingrenzen. Mit dem Test-Adapter (Luftlinie × 1,3) geht das sogar genau. Das Abschalten der Sicht muss wirken (R-02), und die Abhilfe kostet wenig.
- Regel für `GET /touren`, `GET /touren/{id}` und die Antwort von `POST /touren`, wenn mindestens ein Stopp ausgeblendet ist (Stopp bei einer Firma, die die Person nicht sehen darf; Vertrag, Ergänzungen Block R Teil 2, „Touren“):
  - `route.gesamt_km` und `route.dauer_minuten` sind `null`;
  - `km_vom_vorherigen` und `minuten_vom_vorherigen` sind `null` bei jedem sichtbaren Stopp, dessen Vorgänger in der gespeicherten Reihenfolge ausgeblendet war;
  - `route.rueckweg_km` ist `null`, wenn der letzte Stopp der gespeicherten Reihenfolge ausgeblendet ist;
  - Abschnitte zwischen zwei sichtbaren Stopps bleiben unverändert;
  - neu: `route.stopps_ausgeblendet: true|false` (immer vorhanden; beim Lesen je Person berechnet, nicht gespeichert), damit die Oberfläche „Die Tour enthält Stopps, die du nicht sehen darfst; die Gesamtstrecke wird nicht angezeigt“ zeigen kann. Der Wahrheitswert nennt keine Firma. Die Person kennt ihre eigene Tour.
  - `reihenfolge` bleibt die gespeicherte Nummer (Lücken sind erlaubt).
  - Keine Neuberechnung beim Lesen (die hinge am Routing-Adapter und könnte 503 liefern).
- Kein Stopp ausgeblendet: alles wie bisher, `stopps_ausgeblendet: false`.
- `POST /touren/vorschlag` und `POST /touren` mit nicht sichtbarer Firma: wie bisher 404.
- frontend: `karte.tour.gesamt` nur anzeigen, wenn `gesamt_km` nicht `null` ist, sonst den Hinweis (Text in `de.json`, T-04). Typen `gesamt_km: number | null`, `dauer_minuten: number | null`, `rueckweg_km`, `stopps_ausgeblendet?: boolean`.

**E5. Benachrichtigungen, deren Bezug die Person nicht (mehr) sehen darf: ausblenden [R-02] [K-04] [P-08] [P-12] [P-17] [P-18] [A-08] [K-20]**
- Entscheidung: **ausblenden**, nicht löschen. Das ist keine Frage an Samuel und kein Startwert: R-02 verlangt, dass das Abschalten wirkt. Ein gespeicherter Text wie „Frist Ausschreibung … bei Firma X“ ist sonst ein Weg an der Abschaltung vorbei. Bekommt die Person das Recht bzw. die Betreuung zurück, erscheint die Benachrichtigung wieder.
- Regel: Eine Benachrichtigung ist für ihre Empfängerin sichtbar, wenn
  - `bezug_tabelle` `null` ist (z. B. `wiedervorlage_faellig`, Auswahlwert-Freigabe ohne Projekt; diese Texte nennen keine Firma), **oder**
  - der Bezug existiert und für die Person sichtbar ist, nach derselben Regel wie sein Detail-Abruf (ein Detail-Abruf ergäbe 200):

    | `bezug_tabelle` | sichtbar, wenn |
    |---|---|
    | `firma` | die Firma sichtbar ist |
    | `projekt` | das Projekt sichtbar ist |
    | `ausschreibung`, `foerderung` | ihr Projekt sichtbar ist |
    | `angebot` | das Angebot sichtbar ist (§12.1) |
    | `lieferung` | ihre Bestellung sichtbar ist (§13.10) |
    | `reklamation` | die Reklamation sichtbar ist |
    | `lead` | der Lead sichtbar ist |
    | `freigabe` | die Freigabe für die Person sichtbar ist, also dieselbe Bedingung wie `routers/freigaben._sichtbar`: Person hat `erforderliches_recht` **oder** ist `beantragt_von`, **und** bei `freigabe.bezug_tabelle = 'angebot'` ist die Firma des Angebots sichtbar. Die Bedingung wird in die SQL-Abfrage übernommen (gemeinsame Funktion, nicht kopiert). |
    | `aufgabe` | die Aufgabe sichtbar ist **und** weder ihre Firma noch ihr Projekt nach E6 auf `null` gesetzt wird (der Text nennt sonst die Firma) |
  - Rückmeldung an die vorschlagende Person (Firmenvorschlag angenommen oder abgelehnt, K-04): bleibt sichtbar, auch wenn sie die neue Firma ohne `firma.lesen_alle` nicht sieht (Startwert Frage 10: kein automatischer Betreuer). Grund: Den Firmennamen hat sie selbst eingegeben, die Rückmeldung verrät nichts Neues. Das folgt schon aus der Freigabe-Regel (`beantragt_von`).
  - Jede Regel wird als Bedingung in derselben SQL-Abfrage geprüft (z. B. `EXISTS` je `bezug_tabelle` mit den vorhandenen Sichtbarkeitsfunktionen wie `firma_sichtbar`), damit `gesamt` und Blättern stimmen.
  - Unbekannte `bezug_tabelle`: ausgeblendet (sicherer Weg). Ein backend-Test zählt alle Werte auf, die der Code schreibt, und schlägt bei einem neuen Wert ohne Regel fehl.
  - Bezug gelöscht: nur mit `firma.lesen_alle` sichtbar (wie gelöschte Datensätze in `GET /protokoll`, Vertrag R5), sonst ausgeblendet.
- Wirkung auf die Endpunkte:
  - `GET /benachrichtigungen`: ausgeblendete fehlen in `eintraege` **und** in `gesamt` (der Filter läuft in der Abfrage, nicht nach dem Blättern);
  - `GET /benachrichtigungen/anzahl`: zählt nur sichtbare ungelesene (Zahl an der Glocke);
  - `POST /benachrichtigungen/{id}/gelesen`: ausgeblendete → 404 `nicht_gefunden` wie fremde;
  - `POST /benachrichtigungen/alle-gelesen`: markiert nur sichtbare; `markiert` zählt nur diese. Ausgeblendete bleiben ungelesen und erscheinen bei zurückgegebenem Recht wieder als ungelesen.
- Neue Benachrichtigungen werden wie bisher geschrieben. Gefiltert wird beim Lesen.

**E6. Aufgaben mit nicht sichtbarer Firma, Person oder Projekt: bestätigt [P-14] [R-02]**
- Entscheidung: bestätigt wie gebaut (Vertrag, Ergänzungen Block R Teil 2). Jede der drei Verknüpfungen wird nach ihrer **eigenen** Sichtbarkeitsregel geprüft und ist sonst `null`: `firma` (Firma sichtbar), `person` (Person sichtbar), `projekt` (Projekt sichtbar). `?firma_id=`/`?projekt_id=` auf nicht Sichtbares liefert eine leere Liste.
- `titel`, `beschreibung` und `ort` bleiben. Die Aufgabe ist der Person ausdrücklich zugewiesen (selbst angelegt oder als Arbeitsauftrag), sie braucht den Text, um sie zu erledigen. Wer ohne Zuständigkeit nur über die fremde Firma an die Aufgabe käme, sieht sie gar nicht (Sichtbarkeitsregel P-14).
- Die Benachrichtigungen zu solchen Aufgaben sind nach E5 ausgeblendet.

**Was der backend ändert (Zusammenfassung):** E1 (Nachkalkulation, 1 Test), E2 (Angebot-Kalkulation, 1 Test), E4 (Touren, Tests neu), E5 (Benachrichtigungen, Tests neu). E3 und E6: nichts. Jede Änderung mit Kennung `[R-02]` und der Kennung des Blocks. Keine Migration.

**Tests des backend (neu):**
- `[R-02] [K-18]`: Tour mit Stopps E, F, G (E und G eigene Firmen, F danach nicht sichtbar) → zwei Stopps, `gesamt_km`/`dauer_minuten` `null`, `km_vom_vorherigen` beim Stopp G `null`, beim Stopp E unverändert, `stopps_ausgeblendet: true`; Tour mit F am Ende → `rueckweg_km` `null`; Tour ohne fremde Stopps → Werte wie bisher, `stopps_ausgeblendet: false`.
- `[R-02]`: Benachrichtigung mit Bezug auf ein nicht sichtbares Projekt fehlt in Liste, `gesamt` und `anzahl`, `…/gelesen` 404, `alle-gelesen` markiert sie nicht; Recht zurück → wieder da und ungelesen. Je `bezug_tabelle` der Tabelle oben ein Fall; Aufgabe mit fremder Firma; gelöschter Bezug mit und ohne `firma.lesen_alle`.

---

## 15. Nachträge Phase 4 (Block W)

Agent: architekt · Stand 23.12.2026 · Anlass: Start von Block W (W-01 bis W-05) und K-06 (Konzernumsatz, wartet auf W-02).
Grundsatz: Es gibt **keine neue Tabelle**. `soll_wert`, `team`, `bericht`, `rechnung`, `bestellung` und die Sichten aus 0001/0003/0007 reichen. Neu sind zwei Sichten, eine Einstellung, kleine Prüfungen und eine Typänderung an `bericht` (unbenutzte Tabelle). Alles kommt als **Revision 0010** (`backend/alembic/versions/0010_block_w.py`, Vorgabe 15.11). Der Pflicht-Test zur Trigger-Abdeckung (10.1) ist nicht betroffen: `bericht` bleibt in der Ausnahmeliste, `soll_wert` und `team` haben den Protokoll-Trigger seit 0001. Die Endpunkte stehen in `backend/API-VERTRAG.md`, Abschnitt „# Block W“. Jeder Startwert gilt, bis Samuel entscheidet (Frage 4 und neue Fragen 45–50 in Abschnitt 9).

**Wichtigste Regel des Blocks:** Jede Auswertung rechnet **nur über Datensätze**, die die anfragende Person auch einzeln lesen dürfte (15.2). Es gibt keine Summe, keine Restzeile und kein Merkmal, aus dem sich etwas über nicht sichtbare Firmen ableiten lässt. Ohne `preise.ek_sehen` **fehlen** alle EK- und Margenschlüssel (Grundregel 14.13).

### 15.1 Frage 4: Grundlage für „Ist“, „Umsatz“ und „Marge“ [W-01] [W-02] [P-10] – Startwert, Umbau-frei

**Befund:** Frage 4 ist unbeantwortet. Es gibt zwei fachlich verschiedene Größen, und beide liegen im Datenmodell schon vor:

| Größe | Quelle | Datum | Gutschrift / Storno | Marge |
|---|---|---|---|---|
| **Auftragseingang** | `bestellung.vk_netto` | `bestelldatum` | stornierte Bestellungen zählen nie (13.4, 13.7) | **Bestellmarge** = VK − EK, nur über Bestellungen mit EK (`kennzahlen()`, 13.7), dazu `anzahl_ohne_ek` |
| **Umsatz laut Rechnungen** | `rechnung` mit `art = 'ausgang'` | `rechnungsdatum` | Gutschriften sind negativ und zählen im Monat ihres Datums (11.6) | **Rechnungsmarge** = Ausgangs- minus Eingangsrechnungen im Zeitraum, nur Rechnungen mit Gegenstück (15.14), dazu zwei Anzahlen ohne Gegenstück |

**Entscheidung:** Die API berechnet und liefert **immer beide** Größen nebeneinander (Felder `auftragseingang` und `umsatz_rechnung`, mit EK-Recht dazu beide Margen). Eine neue Einstellung **`auswertung_ist_basis`** (`"auftragseingang"` | `"rechnung"`) bestimmt nur:
- welche Größe in W-01 als „Ist“ gegen das Soll läuft (Feld `ist`);
- welche Größe in W-02 und im Monatsbericht (W-05) als Hauptwert vorne steht und die Standardsortierung bestimmt.

Antwortet Samuel anders als der Startwert, wird nur die Einstellung geändert. Code, Schema und Oberfläche bleiben gleich. Will er nur eine Größe sehen, blendet die Oberfläche die andere aus. Das ist eine Anzeige-Änderung ohne Umbau.

**Startwert `auftragseingang`.** Begründung (prüfbar, kein Raten):
- Nach Phase 5 hat voraussichtlich nur die Bestellbasis Daten: B-01 nennt für die Bestellliste (Liste 3) Datum, EK, VK und Verkäufer, und sie wird importiert (Z-01), erwartbar mit Vorjahreswerten. Das bestätigt erst die noch ausstehende Datenanalyse von Liste 3. Ohne Vorjahr wäre W-01 („mit Vorjahresvergleich“) leer.
- `rechnung` hat keine Importquelle. Die Rechnungen entstehen in Lexware (A-01, 13.11). Im CRM werden sie bisher nur von Hand und projektbezogen für die Nachkalkulation erfasst (11.6). Ein „Ist“ nach Rechnungen wäre heute fast leer.
- B-03 nutzt schon dieselbe Grundlage (Vorjahresvergleich der Bestellungen). Beide Zahlen stimmen so überein.

Die zweite Teilfrage aus Frage 4 (wie Rechnungsbeträge ins CRM kommen: von Hand, Lexware-Export oder Import) bleibt offen. `rechnung.quelle` kennt `lexware` und `import` seit 0001, ein späterer Import braucht keine Schemaänderung. **Frage 45.**

**Rechnungsmarge im Zeitraum:** Eine Eingangsrechnung zählt im Monat ihres eigenen Datums. Monatswerte der Rechnungsmarge schwanken dadurch. Es zählen nur Rechnungen, deren Gegenstück im abgefragten Zeitraum liegt (15.14, dort auch die Grenzen). Die Marge je Projekt über alle Zeiträume bleibt die Nachkalkulation (P-10, unverändert).

### 15.2 R-02 für Summen: eine Regel für alle Auswertungen [R-02] [K-06] [W-01] … [W-05]

**Basisfilter (verbindlich, keine eigene neue Sichtbarkeitsregel):** Eine Auswertung summiert nur Zeilen, die beide Bedingungen erfüllen:
1. Der Datensatz ist nach **seiner** vorhandenen Lese-Regel sichtbar:
   - Bestellung: `bestellung_sichtbar` (13.10);
   - Rechnung: `rechnung_sichtbar` (heute in `routers/rechnungen.py`; wird in ein Dienstmodul verschoben und auf Spalten parametrisiert, damit sie auch auf der Sicht `v_rechnung_zuordnung` gilt). Eingangsrechnungen sind ohne `preise.ek_sehen` damit schon ausgeschlossen;
   - Projekt (Forecast, Pipeline, Verlust, Lead-Quellen): `projekt_sichtbar`;
   - Lead: `lead_sichtbar`; Firma (neue Firmen je Lead-Quelle): `firma_sichtbar`.
2. **Hat der Datensatz einen Kunden** (Bestellung: `kunde_firma_id`; Rechnung: Kunde aus `v_rechnung_zuordnung`), muss dieser Kunde sichtbar sein (`firma_sichtbar`). Grund: Eine Bestellung ist z. B. auch für ihren Verkäufer sichtbar, wenn er den Kunden nicht sehen darf (13.10). In einer Auswertung je Kunde oder Konzern stünde der Kunde dann mit Namen und Betrag da. Mit Bedingung 2 gibt es dafür keine Ausnahme und keine Sammelzeile „nicht sichtbar“, die sich als Differenz zurückrechnen ließe. Und alle Gruppierungen einer Person ergeben dieselbe Gesamtsumme.

Mit `firma.lesen_alle` sind beide Bedingungen `true`. Der Filter läuft in der SQL-Abfrage, nicht nach dem Blättern.

**Konzernumsatz (K-06):** Summe über die **sichtbaren** Gesellschaften, also über die Zeilen, die den Basisfilter erfüllen. Wie bei `anzahl_firmen` in `GET /konzerne` (Block K) gibt es **kein** Datenmerkmal „weitere Gesellschaften ausgeblendet“, denn es würde ihre Existenz verraten. Die Antwort trägt stattdessen `nur_sichtbare_firmen: true|false`. Der Wert nennt nur das **eigene** Recht der Person (`= nicht firma.lesen_alle`), wie `ek_sichtbar` (14.13 E1). Die Oberfläche schreibt dann „Umsatz der für dich sichtbaren Gesellschaften“.

**`auswertung.alle` ohne `firma.lesen_alle`:** kein 403 (anders als die Protokoll-Gesamtliste in 14.6). Grund: Hier gibt es keine fremden Freitexte (`alt`/`neu`), nur Summen über sichtbare Zeilen, und die lassen sich mit dem Basisfilter genau eingrenzen. Die Person bekommt die Auswertung über ihre sichtbaren Daten mit `nur_sichtbare_firmen: true`.

**`auswertung.eigene` (je Quelle festgelegt):**

| Quelle | „eigen“ heißt |
|---|---|
| Bestellung | `verkaeufer_id` = ich |
| Rechnung | mein **Anteil** laut `v_rechnung_zuordnung` (`benutzer_id` = ich, Betrag × `anteil_pct`) |
| Projekt (Forecast, Pipeline, Ampel) | `verantwortlich_id` = ich |
| Soll | eigenes Verkäufer-Soll |

- Gruppen `verkaeufer`: nur die eigene Zeile. `kunde`, `konzern`, `lieferant`, `monat`: erlaubt, aber nur mit den eigenen Anteilen.
- Gruppe `team` und Ebene `gesamt` in W-01: **403** `keine_berechtigung` mit `details.recht = "auswertung.alle"`. Ein Team- oder Firmenziel ist keine eigene Auswertung.
- W-04 (Lead-Quellen, Verlust): nur `auswertung.alle`. Das Recht `auswertung.eigene` nennt seit 0001 nur W-01 bis W-03.
- Ohne beide Rechte: 403.

**Pipeline-Ampel (P-09) zieht nach:** `GET /auswertungen/pipeline-ampel` rechnet heute über `v_pipeline_ampel` **ohne** Sichtbarkeitsfilter. Ab Block W gilt auch dort der Basisfilter (nur sichtbare Projekte). Das ist eine Code-Änderung ohne Migration: Die Werte werden aus `v_projekt_forecast` und `v_wiedervorlage` mit `projekt_sichtbar` gebildet. Die Sicht `v_pipeline_ampel` bleibt bestehen und gibt für Personen mit `firma.lesen_alle` dieselben Zahlen (Test). Die Antwort bleibt gleich (ergänzt um den optionalen Filter `team_id`).

**EK und Marge (R-02):** Ohne `preise.ek_sehen` fehlen die neun Schlüssel `ek_rechnung`, `marge_rechnung_eur`, `marge_rechnung_pct`, `marge_rechnung_anzahl_ohne_ek`, `marge_rechnung_anzahl_ohne_umsatz` (beide 15.14), `ek_bestellung`, `marge_bestellung_eur`, `marge_bestellung_pct` und `anzahl_ohne_ek` ganz. Sortierung oder Filter danach ergeben 403 `ek_recht_noetig` (wie 13.10). Es gibt **eine** Funktion `auswertung_dienst.ohne_ek(zeile)` mit **einer** Schlüsselliste. API, Export und Monatsbericht nutzen sie. Ein Test vergleicht die Liste mit allen Feldern der Ausgabe-Schemas, die auf die Muster aus 14.7 passen.

**Planwerte im Forecast (Frage 41, Startwert):** `erwartete_marge` und `erwartete_marge_gewichtet` sind Schätzungen des Verkäufers, keine Einkaufspreise. Sie bleiben in W-03 (Forecast und Pipeline je Phase) für alle sichtbar, wie im Projekt. Dafür bekommt 14.7 eine **an den Ort gebundene** Ausnahme: nur in den Zeilen und Summen von `GET /auswertungen/forecast` und `GET /auswertungen/pipeline` sowie in `bericht.inhalt.forecast`/`.pipeline`. Die Namen sind die der Projekt-API (`erwartete_marge_gewichtet`, nicht `gewichtete_marge` aus der Sicht). Die Alternative wäre, die Planmarge im Forecast ohne EK-Recht wegzulassen, im Projekt aber zu zeigen. Das widerspräche dem Startwert von Frage 41. Entscheidet Samuel bei Frage 41 „verbergen“, entfallen beide Stellen gemeinsam über eine Funktion `planwerte_sichtbar(angemeldet)` (heute immer `true`).

**Lieferant als Gruppe (W-02):** Eine Zeile nennt den Lieferanten nur als Objekt `lieferant: {id, name, sichtbar}`, genau wie in Bestellungen (14.13 E3). Grund: Die Zeile summiert sichtbare Bestellungen, deren Lieferant die Person dort ohnehin mit Namen sieht. 14.7 bekommt `GET /auswertungen/umsatz-marge?gruppe=lieferant` als weitere Stelle dieser Ausnahme. Mehr Schlüssel (Ort usw.) sind ein Fund.

**Schlüsselnamen:** Kein Ausgabeschlüssel enthält `gruende`, `faktor` oder `unter_mindestmarge` (Muster aus 14.7, auch mit vollem Recht ein Fund). Verlustgründe heißen in der Ausgabe `grund` und `je_grund`.

### 15.3 Zuordnung zum Verkäufer, Kunden und Lieferanten [W-02] [P-10] [P-11] [B-01] – Frage 47, Startwert

| Quelle | Verkäufer | Kunde | Lieferant |
|---|---|---|---|
| Bestellung | `bestellung.verkaeufer_id`, 100 % (eigene Angabe der Bestellung, B-01, 13.6) | `kunde_firma_id` | `lieferant_firma_id` |
| Ausgangsrechnung | über das Projekt: Provisionsaufteilung (P-11) → sonst Verantwortlicher → ohne Projekt: Verkäufer der Bestellung (`bestellung_id`) → sonst „nicht zugeordnet“ | `rechnung.firma_id` | Lieferant der Bestellung (`bestellung_id`), sonst keiner |
| Eingangsrechnung | wie Ausgangsrechnung | Kunde der Bestellung, sonst Kunde des Projekts (`v_projekt_kunde`), sonst keiner | `rechnung.firma_id` |
| Projekt (Forecast, Pipeline) | `verantwortlich_id` (wie Ampel P-09) | – | – |

- **Eine Stelle für die Rechnungsregel:** neue Sicht `v_rechnung_zuordnung` (15.11). Sie liefert je Rechnung eine Zeile je Anteil (`benutzer_id`, `partner_firma_id`, `anteil_pct`, `betrag_anteil`, `zuordnung` = `provision` | `verantwortlich` | `bestellung` | `keine`), dazu `kunde_firma_id` und `lieferant_firma_id`. `betrag_anteil` wird in der Sicht **nicht** gerundet. Gerundet wird erst die Summe, damit Σ Anteile = Rechnungsbetrag bleibt (die Provision ist 100 % je Projekt, Constraint-Trigger seit 0001).
- Die Regel folgt `v_nachkalkulation_verkaeufer` (11.6), damit P-10 und W-02 denselben Verkäufer nennen.
- **Kunde eines Projekts** (`v_projekt_kunde`): die Beteiligung mit `ist_rechnungsempfaenger` (P-04), sonst die Rolle `auftraggeber` mit der kleinsten Id. Das ist abgeleitet, nicht gespeichert (3.1).
- **Partneranteile** (Provision an `partner_firma_id`) erscheinen in der Gruppe `verkaeufer` als **eine** Zeile `art: "partneranteile"` ohne Firmennamen. Der Anteil gehört der Firma EcoCan, nicht einem Verkäufer. Rechnungen mit `zuordnung = 'keine'` und Bestellungen ohne Verkäufer (Import) stehen in `art: "nicht_zugeordnet"`. So ist Σ Zeilen = Gesamtsumme.
- **Team** = aktuelles `benutzer.team_id` des Verkäufers. Es gibt keine Team-Historie. Wechselt jemand das Team, wandern auch seine früheren Zahlen mit (wie heute in `v_projekt_forecast.team_id`). Startwert, **Frage 48**.
- **Konzern** = aktuelles `firma.konzern_id` des Kunden. Ordnet jemand eine Gesellschaft einem Konzern zu, zählt ihr ganzer Umsatz dorthin, auch rückwirkend. Das ist gewollt: K-06 fragt nach dem Umsatz der Gesellschaften des Konzerns.
- Warum Bestellungen nicht nach Provision aufgeteilt werden: Die Bestellung trägt ihren Verkäufer selbst (B-01), und er darf vom Projekt abweichen (13.6). Eine zweite Regel darüber würde dieselbe Angabe doppelt bestimmen. Will Samuel auch den Auftragseingang nach Provision aufteilen, betrifft das nur die Gruppierungsfunktion. **Frage 47.**

### 15.4 W-01: Ist-Soll je Monat und Geschäftsjahr [W-01] [B-03] – Frage 46, Startwert

**Soll-Werte (`soll_wert`, seit 0001):** ein Betrag je Geschäftsjahr, Kalendermonat und Ebene: gesamt (`benutzer_id` und `team_id` leer), Team oder Verkäufer. `monat` ist der **Kalendermonat**: GJ 2026 mit Monat 1 ist Januar 2027. Die API spricht nur `"JJJJ-MM"` und rechnet beides um.
- **Jahres-Soll wird nicht gespeichert**, es ist Σ der zwölf Monate (3.1). Die Oberfläche bietet „Jahressoll gleichmäßig verteilen“ an (Rechnung im Browser: Betrag / 12 auf Cent gerundet, die Rundungsdifferenz in den Juni). Gespeichert werden danach zwölf Monatswerte.
- **Das Gesamt-Soll ist eine eigene Vorgabe**, nicht die Summe der Verkäufer- oder Teamziele. Grund: Ein Unternehmensziel ist eine eigene Entscheidung der Geschäftsführung und enthält auch Umsatz ohne Verkäufer (Partneranteile, nicht zugeordnet). Würde es aus den Verkäuferzielen gerechnet, gäbe es zwei Quellen für dieselbe Zahl. Die Oberfläche zeigt daneben Σ Verkäufer-Soll und Σ Team-Soll als Hinweis („Summe der Verkäuferziele: …“). **Frage 46.**
- Soll nur für Benutzer mit `ist_verkaeufer` (422 `kein_verkaeufer`).
- **Pflegen:** Recht `einstellungen.verwalten` (Bezeichnung nennt Soll-Werte seit 0001, Kachel in 14.5). Lesen über die Auswertung (Rechte 15.2).
- Neu in 0010: CHECK `geschaeftsjahr BETWEEN 2000 AND 2098` wie bei Bestellungen (Befund B-B1).

**Ist:** nach `auswertung_ist_basis` (15.1), mit Basisfilter (15.2). Für Verkäufer nach 15.3, für Teams Σ der aktuellen Teammitglieder (ohne Partneranteile und Nicht-Zugeordnetes), für gesamt alle sichtbaren Zeilen.

**Vorjahresvergleich (wie B-03, Frage 34):**
- Laufendes Geschäftsjahr: gleicher Zeitraum (1.7. bis Stichtag gegen 1.7. bis zum selben Tag im Vorjahr). Abgeschlossenes Jahr: ganzes Jahr. Umschalter `vergleich=zeitraum|ganzes_jahr`.
- **Eine Umsetzung:** `bestellung_dienst.zeitraeume()` und `tag_im_gj()` werden wiederverwendet (nicht kopiert). Stichtag aus `stichtag_oder_heute` (testbar). Der Auftragseingang kommt aus `bestellung_dienst.kennzahlen()`, das um einen Parameter `gruppe` (Spaltenausdruck) erweitert wird. Die Regel aus 13.7 bleibt: Summen über Bestellungen rechnet nur diese Funktion.
- **Monatsreihe** Juli bis Juni: je Monat Soll, Ist (beide Größen), Vorjahres-Ist (beide), Erreichung %. Im laufenden Monat endet das Vorjahr am selben Tag. Künftige Monate haben `ist: 0`, `abgeschlossen: false`.
- **Soll bis Stichtag** (für die Kachel „Erreichung bis heute“): Σ Soll der vergangenen Monate + Soll des laufenden Monats × (Tag / Tage des Monats). Bei abgeschlossenem Jahr das ganze Soll. Teil von **Frage 46**.
- **Gutschriften** zählen negativ im Monat ihres Datums. **Stornierte Bestellungen** zählen nie, auch rückwirkend nicht. Ein vergangener Monat kann sich also durch ein Storno noch ändern. Der Monatsbericht hält den Stand zum Zeitpunkt seiner Erstellung fest (15.8).

### 15.5 W-02 und K-06: Umsatz und Marge je Verkäufer, Kunde, Konzern, Lieferant [W-02] [K-06]

- Ein Endpunkt `GET /auswertungen/umsatz-marge` mit `gruppe = verkaeufer | team | kunde | konzern | lieferant | monat` (Standard `verkaeufer`), Zeitraum `gj` **oder** `von`/`bis`, Filter `benutzer_id`, `team_id`, `kunde_id`, `konzern_id`, `lieferant_id`. Jede Zeile hat beide Größen (15.1), mit EK-Recht beide Margen. Rechnungsmarge bei fehlenden Rechnungen: 15.14.
- **Sonderzeilen** (Feld `art`, ohne Firmennamen), damit Σ Zeilen = `summe`:
  - `verkaeufer`: `partneranteile`, `nicht_zugeordnet`;
  - `team`: `ohne_team`;
  - `konzern`: `ohne_konzern`;
  - `kunde`: `ohne_kunde` (nur Eingangsrechnungen ohne Kundenbezug, also nur mit EK-Recht);
  - `lieferant`: `ohne_lieferant` (Ausgangsrechnungen ohne Bestellung).
  Sonderzeilen enthalten nur Zeilen, die den Basisfilter erfüllen. Sie sind keine „Rest“-Zeilen über Verborgenes.
- **Lieferant:** Auftragseingang, EK und Bestellmarge der Bestellungen bei diesem Lieferanten; `umsatz_rechnung` = Ausgangsrechnungen mit Bestellung bei ihm; `ek_rechnung` = seine Eingangsrechnungen (nur mit EK-Recht).
- Kunden und Lieferanten können viele sein: Seitenblättern, `summe` immer über alle Zeilen. Standardsortierung: Hauptwert nach `auswertung_ist_basis` absteigend, dann Name.
- **K-06 auf der Konzern-Seite:** `GET /auswertungen/umsatz-marge?gruppe=konzern&konzern_id=…` (eine Zeile: Konzernumsatz) und `?gruppe=kunde&konzern_id=…` (je Gesellschaft). Die Kachel „Konzernumsatz“ in Konzern-Detail zeigt beides für das gewählte Geschäftsjahr. Ohne Auswertungsrecht fehlt die Kachel (die API gibt 403). K-06 ist damit erfüllt: Jede Gesellschaft bleibt eine Firma, der Konzernumsatz ist die Summe ihrer Umsätze, nicht gespeichert.

### 15.6 W-03: Forecast und Pipeline-Dashboard [W-03] [P-06] [P-09] – Fragen 3 und 13, Startwert

- **Forecast** `GET /auswertungen/forecast?gruppe=monat|verkaeufer|team|gesamt` aus `v_projekt_forecast`, Basisfilter `projekt_sichtbar`, Zuordnung `verantwortlich_id`.
- Werte je Zeile: `anzahl`, `budget`, `gewichteter_umsatz`, `erwartete_marge`, `erwartete_marge_gewichtet` (Startwert Frage 3: beide Margen, beschriftet wie 11.4).
- **Umfang (Startwert Frage 13):** `umfang=pipeline` (Standard: Anfrage bis Verhandlung) oder `umfang=offen` (mit Auftrag/Lieferung).
- **Gruppe `monat`** nach `vergabemonat` (P-05): alle Monate von `von` bis `bis` (Standard: laufender Monat und die elf folgenden), auch leere. Dazu Sonderzeilen `ueberfaellig` (Vergabemonat vor dem laufenden Monat, Projekt noch offen), `spaeter` (nach `bis`) und `ohne_monat`. So ist nichts verloren, und Σ Zeilen = `summe`.
- **Andere Gruppen** zählen alle Projekte des Umfangs. Mit `von`/`bis` nur Projekte mit Vergabemonat im Bereich.
- **Pipeline-Dashboard:** `GET /auswertungen/pipeline` liefert je offener Phase (Reihenfolge P-03) Anzahl, Budget, gewichteten Umsatz, beide Planmargen und überfällige Wiedervorlagen, dazu Summen „Pipeline“ und „alle offenen“. Das erledigt auch den offenen Punkt aus Block P („Pipeline über 200 Projekte braucht einen Summen-Endpunkt je Phase“). Das Dashboard kombiniert diesen Endpunkt mit der Ampel (P-09) und dem Forecast der nächsten drei Monate.

### 15.7 W-04: Lead-Quellen und Verlustgründe [W-04] [K-12] [P-07] – Frage 50, Startwert

**Lead-Quellen** (`GET /auswertungen/lead-quellen`, Zeitraum `gj` oder `von`/`bis`), je Wert der Liste `lead_quelle` (auch inaktive, wenn benutzt) und Sonderzeile `ohne_quelle`:
- **Leads:** Anzahl nach `lead.eingang_am` im Zeitraum, davon `umgewandelt`, `verworfen`, `offen` (`neu` + `in_bearbeitung`), jeweils der heutige Status;
- **neue Firmen** mit dieser Quelle (`firma.lead_quelle_id`, `erstellt_am` im Zeitraum);
- **Projekte** mit dieser Quelle (`projekt.lead_quelle_id`), angelegt im Zeitraum (Kohorte): `neu`, `gewonnen` (heutige Phase `auftrag`, `lieferung` oder `abgeschlossen`), `verloren`, `offen`; `gewinnquote_pct` = gewonnen / (gewonnen + verloren);
- **Umsatz:** beide Größen im Zeitraum aus Projekten mit dieser Quelle, unabhängig vom Anlagedatum des Projekts. Auftragseingang über `v_bestellung_projekt` (Teillieferungen beim richtigen Projekt, B-02), Rechnungen über `rechnung.projekt_id`. Umsatz ohne Projekt hat keine Quelle (keine Zuordnung über die Quelle der Firma, sonst gäbe es zwei Regeln für dieselbe Zahl).
- „Gewonnen“ als feste Phasenliste ist ein Startwert. **Frage 50.** Importierte Projekte haben als `erstellt_am` den Importzeitpunkt. Die Kohorte ist für Altdaten daher nur eingeschränkt aussagekräftig (Phase 5).

**Verlustgründe** (`GET /auswertungen/verlustgruende`): Projekte in Phase `verloren` mit `phase_seit` im Zeitraum (Zeitpunkt des Verlusts). Ausgabe:
- Summe: Anzahl, Budget (Σ `budgetpreis`), Σ bekannter Vergabepreise und deren Anzahl;
- `je_grund`: je `verlustgrund` Anzahl, Budget, Vergabepreise, Anteil %; Sonderzeile `ohne_grund` (nur Altdaten, P-07 verlangt den Grund);
- `je_mitbewerber`: je `mitbewerber` Anzahl, Budget, Vergabepreise; `mitbewerber: null` = unbekannt. Offene Mitbewerber-Vorschläge (11.3) zählen als unbekannt.

### 15.8 W-05: Monatsbericht [W-05] [R-02] [T-06] – Frage 49, Startwert

**Empfänger (Startwert, Frage 8 bleibt offen):** alle **aktiven** Personen mit `bericht.empfangen`. Die „Verkaufsleitung“ gibt es nicht als Rollenvorlage. Sie bekommt das Recht je Person (R-01), so wie heute schon die Überfälligkeitswarnung (P-08).

**Volle Sicht ist Voraussetzung (R-02):** Der Bericht wird **einmal** gespeichert und mit voller Sicht berechnet (Job, alle Firmen, mit EK). Er enthält Firmennamen (Top-Kunden, Konzerne) und Summen über alle Firmen. Deshalb gilt für Empfang und Ansicht:
- **Berichtsberechtigt** = `bericht.empfangen` **und** `auswertung.alle` **und** `firma.lesen_alle` (eine Funktion `darf_berichte`).
- Wer `bericht.empfangen` hat, aber eines der beiden anderen nicht, bekommt **keine** Mail. In `bericht.empfaenger` steht `status: "ausgelassen"`, `grund: "recht_fehlt:<code>"`. Die Seite „Berichte“ zeigt Berichtsberechtigten diese Auslassungen, damit ein Admin das Recht vergeben kann. `GET /berichte` gibt ihnen 403 mit dem fehlenden Recht.
- **Ohne `preise.ek_sehen`** wird je Leser gefiltert, beim Lesen und beim Versand: `ohne_ek()` (15.2) entfernt die EK-Schlüssel aus `inhalt`, und Hinweise mit `ek: true` fehlen.

**Inhalt** (`bericht.inhalt`, `version: 1`): Vormonat (`zeitraum_von` = 1. des Monats, `zeitraum_bis` = Monatsende = Stichtag):
- Ist-Soll des Monats und kumuliert im Geschäftsjahr mit Vorjahr (gesamt, je Verkäufer, je Team);
- Umsatz und Marge: gesamt (Monat und GJ), Top 10 Kunden und Top 5 Konzerne (GJ kumuliert), je Verkäufer (Monat);
- Forecast der nächsten drei Monate (gesamt und je Verkäufer), Pipeline je Phase, Ampel;
- Lead-Quellen und Verlust des Monats.

Jeder Teil besteht aus genau den Zeilen der Auswertungs-Endpunkte (gleiche Funktionen, gleiche Schlüssel), berechnet mit voller Sicht. So gibt es nur eine Rechenregel.

**KI-Hinweise zu Auffälligkeiten** über den vorhandenen KI-Adapter, neue Methode `bericht_hinweise(kennzahlen, kontext) -> list[str]`:
- **Datenschutz:** Die KI bekommt nur Kennzahlen **ohne** Firmen-, Konzern- und Personennamen. Verkäufer erscheinen nur mit Kürzel, Lead-Quellen und Verlustgründe mit ihrer Bezeichnung. Top-Kunden und Top-Konzerne gehen nicht an die KI. Bei einem externen KI-Dienst gehen also nur Beträge und Kürzel hinaus (gehört zu Frage 8).
- **Zwei Aufrufe:** Der erste bekommt die Kennzahlen ohne EK-Schlüssel, seine Hinweise sind `ek: false`. Der zweite bekommt nur die Margen-Kennzahlen, seine Hinweise sind `ek: true`. So lässt sich jeder Hinweis je Leser sicher filtern, ohne den Text zu deuten.
- **Testmodus** (Adapter `test`, deterministisch, feste Regeln mit Beispieltext):
  - Ist kumuliert unter 90 % des Solls bis Stichtag;
  - Monat ±20 % oder mehr gegen den Vorjahresmonat;
  - Verkäufer mit roter Ampel;
  - Verlustgrund mit mindestens drei Verlusten im Monat oder dem größten Anteil;
  - Lead-Quelle mit Leads, aber ohne Umwandlung;
  - (`ek: true`) Bestellmarge des Monats unter `mindestmarge_pct`;
  - (`ek: true`) Bestellungen ohne EK im Monat.
- **Fehler:** Scheitert der Adapter, wird der Bericht ohne Hinweise erstellt und versendet (`ki_status = 'fehler'`, die Mail sagt „KI-Hinweise nicht verfügbar“).
- Gespeichert in `bericht.ki_hinweise` als Liste `[{text, ek}]`. Die Spalte wird in 0010 von `text` auf `jsonb` umgestellt. Die Tabelle ist leer, weil der Job bisher ein Platzhalter ist.

**Ablauf, Idempotenz** (Nachholen, gespeicherte Namen und KI-Adapter: geändert durch 15.13):
- Job `monatsbericht` erstellt den Bericht des Vormonats, wenn es ihn noch nicht gibt (UNIQUE (`art`, `zeitraum_von`) seit 0001), und versendet ihn dann einmal. Er läuft vom 1. bis 7. des Monats um 06:30 (15.13, Punkt 3). Ein weiterer Lauf erzeugt nichts Neues und versendet nichts.
- **Manuell:** `POST /berichte/monatsbericht` (berichtsberechtigt) für einen vergangenen Monat. Gibt es ihn schon: 409 `bericht_vorhanden`. Mit `neu_berechnen: true` nur, solange noch an niemanden versendet wurde (sonst 409 `bericht_versendet`): Die Zahlen eines versendeten Berichts bleiben, wie sie verschickt wurden (Namen werden beim Lesen aufgelöst, 15.13). `POST /berichte/{id}/versenden` holt fehlgeschlagene oder neu hinzugekommene Empfänger nach.
- **Versand** über den Mail-Adapter (A-07). Die Mail enthält eine kurze Zusammenfassung (Kacheln Ist/Soll, Vorjahr, Forecast, rote Ampeln, Top 5 Kunden, Hinweise) und den Link auf `/berichte/{id}`. Je Empfänger wird nach EK-Recht gefiltert. Empfänger ohne E-Mail: `ausgelassen`, `grund: "keine_email"`.
- **T-06:** `bericht` bleibt ohne Protokoll-Trigger (10.1). Er ist erzeugter Inhalt, keine Eingabe. `empfaenger` hält Versand und Auslassungen je Person fest. Neue Spalte `erstellt_von` (NULL = Job).

### 15.9 Teams pflegen [W-03] [R-01] – Frage 48, Startwert

**Befund:** `team` und `benutzer.team_id` gibt es seit 0001, und `PATCH /benutzer/{id}` prüft `team_id` (422 `team_unbekannt`). Es gibt aber keinen Endpunkt und keine Oberfläche, um Teams anzulegen (Hinweis des frontend aus Block R).

**Entscheidung:**
- `GET /teams` für alle Angemeldeten (Name und Mitglieder als Kürzel/Name, gebraucht für Filter und Benutzerformular).
- `POST`, `PATCH`, `DELETE /teams` mit `benutzer.verwalten`. Grund: Teamzugehörigkeit ist eine Personenangabe wie die Rollenvorlage.
- Löschen nur, solange kein Benutzer und kein Soll-Wert das Team nutzt (409 `team_in_verwendung` mit Anzahlen).
- Name eindeutig ohne Groß/Klein (neuer Index in 0010, 409 `team_vorhanden`).
- Mitglieder werden im Benutzerformular gesetzt (Auswahl „Team“), nicht doppelt auf der Team-Seite. Die Team-Seite zeigt sie nur an.
- Oberfläche: Kachel „Teams“ in der Verwaltung (`/verwaltung/teams`, Recht `benutzer.verwalten`).
- Keine Team-Historie (15.3). **Frage 48.**

### 15.10 Exporte, MCP, Oberfläche [W-01] … [W-04] [T-01] [T-04] [T-08] [R-02]

**Exporte:** Die Auswertungen ersetzen Auswertungen, die heute in Excel entstehen. Deshalb bekommen `ist-soll`, `umsatz-marge`, `forecast`, `lead-quellen` und `verlustgruende` den Parameter `format=json|csv|xlsx` (Standard `json`).
- Gleiche Filter und dieselbe Ausgabefunktion. Die Spalten sind die Schlüssel der Zeilen (Objekte flach: `kunde.name`, `verkaeufer.kuerzel`).
- **Ohne EK-Recht fehlen die EK-Spalten** (`ohne_ek`).
- csv: Semikolon, Dezimalkomma, UTF-8 mit BOM. xlsx über die vorhandene Bibliothek der Referenzliste.
- Alle Zeilen ohne Blättern (höchstens 10 000, sonst 422 `zu_viele_zeilen`).
- Der R-02-Querschnitt muss die xlsx-Zellen lesen wie bei der Referenzliste (eine gezippte Datei wäre sonst ungeprüft).

**MCP (T-08):** zwei lesende Werkzeuge für die Sprachnutzung unterwegs:
- `ist_soll_lesen(gj?, benutzer_id?)` → `GET /auswertungen/ist-soll`;
- `forecast_lesen(gruppe?)` → `GET /auswertungen/forecast`.

Beide mit `readOnlyHint` und den Rechten des Token-Inhabers. Schreibende Endpunkte dieses Blocks (Soll, Teams, Berichte) ergeben mit MCP-Token 403 `mcp_nur_ueber_entwurf`.

**Oberfläche (Vorgabe für den frontend):**
- **Auswertungen** (`/auswertungen`), Reiter:
  - Übersicht mit Kennzahlen-Kacheln (Ist/Soll GJ bis heute mit Erreichung %, Ist Monat, Vorjahr und Veränderung, Forecast der nächsten 3 Monate gewichtet, Anzahl roter Ampeln);
  - Ist-Soll (Monatsreihe als Balken und Tabelle, Ebene gesamt/Team/Verkäufer);
  - Umsatz & Marge (Gruppe wählbar, beide Größen, die Hauptgröße nach Einstellung hervorgehoben und beschriftet „Ist-Basis: Auftragseingang“);
  - Forecast & Pipeline (Phasen, Ampel, Monate);
  - Lead-Quellen & Verlust (nur `auswertung.alle`);
  - Referenzliste wie bisher.
- Geschäftsjahr-Wahl wie in der Bestellliste. Export-Knopf je Reiter. Hinweis bei `nur_sichtbare_firmen`.
- **Handy (T-01):** Kacheln einspaltig, Tabellen als Karten. Keine neue Diagramm-Abhängigkeit ohne Not (einfache Balken reichen).
- **Konzern-Detail:** Kachel „Konzernumsatz“ mit Gesellschaften (K-06).
- **Verwaltung:**
  - Kachel „Soll-Werte“ (`/verwaltung/soll-werte`, `einstellungen.verwalten`): GJ, Ebene, zwölf Monatsfelder, „Jahressoll verteilen“, Summen der Verkäufer- und Teamziele als Hinweis;
  - Kachel „Teams“ (15.9);
  - Einstellung `auswertung_ist_basis` als Auswahl mit Erklärung.
- **Berichte** (`/berichte`): Liste, Detail (Kennzahlen, Hinweise, Empfänger mit Status), „Bericht erstellen“ und „Erneut versenden“ für Berichtsberechtigte. Ohne volle Sicht ein Hinweis statt der Liste.
- Alle Texte in `de.json` (T-04).

### 15.11 Vorgabe für Migration 0010 (SQL-Skizze)

Alles in einer Transaktion, Kontext `app.kanal = 'job'`, ohne `app.benutzer_id` (Startwert-Markierung wie 11.2).

```sql
-- 0010_block_w  [W-01] [W-02] [W-03] [W-04] [W-05] [K-06] [R-02]

-- 1. Ist-Basis (Frage 4, 15.1)
INSERT INTO einstellung (schluessel, wert, beschreibung, kennungen) VALUES
  ('auswertung_ist_basis', '"auftragseingang"',
   'Welche Größe als Ist gegen das Soll läuft und in Umsatz/Marge vorne steht: auftragseingang (Bestellungen) oder rechnung (Ausgangsrechnungen). Beide werden immer berechnet.',
   'W-01, W-02, W-05')
ON CONFLICT (schluessel) DO NOTHING;

-- 2. Soll-Werte (15.4)
ALTER TABLE soll_wert ADD CONSTRAINT soll_wert_gj_ck CHECK (geschaeftsjahr BETWEEN 2000 AND 2098);
COMMENT ON COLUMN soll_wert.monat IS 'Kalendermonat; GJ 2026 + Monat 1 = Januar 2027. Jahres-Soll = Summe, nicht gespeichert. [W-01]';

-- 3. Teams (15.9)
CREATE UNIQUE INDEX team_name_lower_uk ON team (lower(btrim(name)));

-- 4. Bericht (15.8); Tabelle bisher leer
ALTER TABLE bericht
  ALTER COLUMN ki_hinweise TYPE jsonb USING CASE WHEN ki_hinweise IS NULL THEN '[]'::jsonb
       ELSE jsonb_build_array(jsonb_build_object('text', ki_hinweise, 'ek', true)) END,
  ALTER COLUMN ki_hinweise SET DEFAULT '[]',
  ALTER COLUMN ki_hinweise SET NOT NULL,
  ADD COLUMN ki_status text NOT NULL DEFAULT 'ok' CHECK (ki_status IN ('ok', 'fehler', 'aus')),
  ADD COLUMN erstellt_von bigint REFERENCES benutzer(id),
  ADD CONSTRAINT bericht_monat_ck CHECK (
    extract(day FROM zeitraum_von) = 1
    AND zeitraum_bis = (zeitraum_von + interval '1 month' - interval '1 day')::date);
COMMENT ON COLUMN bericht.ki_hinweise IS 'Liste [{text, ek}]; ek = nur für Leser mit preise.ek_sehen. [W-05] [R-02]';
COMMENT ON COLUMN bericht.empfaenger IS 'Liste [{benutzer_id, status: versendet|fehler|ausgelassen, grund, zeitpunkt}]. [W-05]';

-- 5. Kunde eines Projekts (15.3): Rechnungsempfänger (P-04), sonst erster Auftraggeber
CREATE VIEW v_projekt_kunde AS
SELECT DISTINCT ON (b.projekt_id) b.projekt_id, b.firma_id AS kunde_firma_id
FROM projekt_beteiligung b
JOIN auswahlwert r ON r.id = b.rolle_id
WHERE b.ist_rechnungsempfaenger OR r.code = 'auftraggeber'
ORDER BY b.projekt_id, b.ist_rechnungsempfaenger DESC, b.id;
COMMENT ON VIEW v_projekt_kunde IS 'Kunde eines Projekts für Auswertungen: Rechnungsempfänger, sonst erster Auftraggeber. [W-02] [P-04]';

-- 6. Rechnung -> Kunde, Lieferant, Verkäufer-Anteile (15.3); Anteile ungerundet
CREATE VIEW v_rechnung_zuordnung AS
WITH r AS (
  SELECT r.id AS rechnung_id, r.art, r.firma_id, r.projekt_id, r.bestellung_id, r.rechnungsdatum, r.geschaeftsjahr, r.betrag_netto,
         CASE WHEN r.art = 'ausgang' THEN r.firma_id ELSE coalesce(bs.kunde_firma_id, pk.kunde_firma_id) END AS kunde_firma_id,
         CASE WHEN r.art = 'eingang' THEN r.firma_id ELSE bs.lieferant_firma_id END AS lieferant_firma_id,
         bs.verkaeufer_id AS bestell_verkaeufer_id
  FROM rechnung r
  LEFT JOIN bestellung bs ON bs.id = r.bestellung_id
  LEFT JOIN v_projekt_kunde pk ON pk.projekt_id = r.projekt_id
), p AS (
  SELECT r.*, pr.verantwortlich_id,
         EXISTS (SELECT 1 FROM projekt_provision pv WHERE pv.projekt_id = r.projekt_id) AS hat_provision
  FROM r LEFT JOIN projekt pr ON pr.id = r.projekt_id
)
SELECT p.rechnung_id, p.art, p.firma_id, p.projekt_id, p.bestellung_id, p.rechnungsdatum, p.geschaeftsjahr, p.betrag_netto, p.kunde_firma_id,
       p.lieferant_firma_id, pv.benutzer_id, pv.partner_firma_id, pv.anteil_pct, p.betrag_netto * pv.anteil_pct / 100 AS betrag_anteil, 'provision'::text AS zuordnung
FROM p JOIN projekt_provision pv ON pv.projekt_id = p.projekt_id
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       verantwortlich_id, NULL::bigint, 100::numeric(5,2), betrag_netto, 'verantwortlich'
FROM p WHERE projekt_id IS NOT NULL AND NOT hat_provision AND verantwortlich_id IS NOT NULL
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       bestell_verkaeufer_id, NULL::bigint, 100::numeric(5,2), betrag_netto, 'bestellung'
FROM p WHERE projekt_id IS NULL AND bestell_verkaeufer_id IS NOT NULL
UNION ALL
SELECT rechnung_id, art, firma_id, projekt_id, bestellung_id, rechnungsdatum, geschaeftsjahr, betrag_netto, kunde_firma_id, lieferant_firma_id,
       NULL::bigint, NULL::bigint, 100::numeric(5,2), betrag_netto, 'keine'
FROM p WHERE (projekt_id IS NULL AND bestell_verkaeufer_id IS NULL)
          OR (projekt_id IS NOT NULL AND NOT hat_provision AND verantwortlich_id IS NULL);
COMMENT ON VIEW v_rechnung_zuordnung IS
  'Je Rechnung eine Zeile je Anteil: Provision (P-11) -> Verantwortlicher -> Verkäufer der Bestellung -> keine; Kunde und Lieferant abgeleitet. Summe betrag_anteil = betrag_netto. [W-01] [W-02] [P-10]';

-- 7. Indizes für Zeitraum-Abfragen
CREATE INDEX IF NOT EXISTS rechnung_art_datum_idx ON rechnung (art, rechnungsdatum);
CREATE INDEX IF NOT EXISTS bestellung_datum_idx   ON bestellung (bestelldatum);
CREATE INDEX IF NOT EXISTS projekt_lead_quelle_idx ON projekt (lead_quelle_id);
CREATE INDEX IF NOT EXISTS lead_quelle_eingang_idx ON lead (quelle_id, eingang_am);

-- 8. Rechte-Bezeichnungen (keine neuen Rechte)
UPDATE recht SET bezeichnung = 'Auswertungen aller Verkäufer und Teams', kennungen = 'W-01 bis W-05, K-06, P-09' WHERE code = 'auswertung.alle';
UPDATE recht SET bezeichnung = 'Eigene Auswertungen (eigene Bestellungen, eigene Rechnungsanteile, eigene Projekte)', kennungen = 'W-01 bis W-03, P-09' WHERE code = 'auswertung.eigene';
UPDATE recht SET bezeichnung = 'Monatsbericht empfangen (mit allen Kunden lesen und Auswertungen aller) und Überfälligkeitswarnungen', kennungen = 'W-05, P-08' WHERE code = 'bericht.empfangen';
```

**Downgrade:**
- Sichten `v_rechnung_zuordnung`, `v_projekt_kunde` und die vier Indizes entfernen.
- `bericht`: CHECK und neue Spalten entfernen, `ki_hinweise` zurück auf `text` (`string_agg` der Texte). Abbruch, wenn Berichte existieren und `ki_hinweise` mehr als einen Eintrag hat (sonst ginge etwas verloren).
- `team_name_lower_uk`, `soll_wert_gj_ck` und den Spaltenkommentar entfernen.
- `einstellung.auswertung_ist_basis` löschen. Die Rechte-Bezeichnungen auf den Stand aus 0001/0008 zurücksetzen.

**Code-Anpassungen, die zur Migration gehören (backend):**
- `routers/einstellungen.py`: neuer Typ `auswahl` mit erlaubten Werten. `auswertung_ist_basis` nur `"auftragseingang"` oder `"rechnung"`, sonst 422 `validierung`; nicht `null` (in `PFLICHT`). Heute gehen unbekannte Schlüssel ungeprüft durch (`not in TYPEN`), darum muss der Schlüssel in `TYPEN`.
- `modelle.py`: `Bericht` (ki_hinweise jsonb, ki_status, erstellt_von), `SollWert`. `Team` ist vorhanden.
- `rechnung_sichtbar` aus `routers/rechnungen.py` in ein Dienstmodul, parametrisiert auf Spalten (15.2).
- `bestellung_dienst.kennzahlen()` um `gruppe` erweitern (15.4).
- Worker: `monatsbericht` statt Platzhalter (15.8).
- KI-Adapter: `bericht_hinweise` in der Schnittstelle, im Test-Adapter (Regeln 15.8) und mit `_fehlt` im echten Adapter, bis Frage 8 entschieden ist.

### 15.12 Umsetzung in Scheiben

**Teil 1 – W-01, W-02, K-06, Teams, Soll (Migration 0010)**
- Backend:
  - 0010 nach 15.11;
  - Dienstmodul `app/auswertung_dienst.py` mit Basisfilter (15.2), Zuordnung (15.3), `ohne_ek`, `planwerte_sichtbar`;
  - `GET /auswertungen/ist-soll`, `GET /auswertungen/umsatz-marge`;
  - `GET/PUT /soll-werte`; `GET/POST/PATCH/DELETE /teams`;
  - Einstellung `auswertung_ist_basis`;
  - Beispieldaten: zwei Teams, Soll-Werte für das laufende GJ, Rechnungen mit Gutschrift, Vorjahresbestellungen, ein Konzern mit zwei Gesellschaften (erfundene Namen).
- Frontend:
  - Auswertungen: Übersicht-Kacheln, Reiter Ist-Soll und Umsatz & Marge;
  - Konzern-Detail: Kachel Konzernumsatz;
  - Verwaltung: Soll-Werte, Teams, Team-Auswahl im Benutzerformular, Einstellung Ist-Basis.
- Tests je Kennung:
  - `[W-01]`:
    - Soll je Monat speichern, Kalendermonat ↔ `JJJJ-MM` (GJ 2026, `2027-01`);
    - Jahres-Soll = Σ;
    - Ist nach beiden Basen, Umschalten der Einstellung ändert nur `ist`;
    - Gutschrift mindert den Monat; stornierte Bestellung zählt nicht;
    - Vorjahr gleicher Zeitraum am Stichtag und ganzes Jahr (wie B-03, auch 29.2.);
    - Soll bis Stichtag anteilig;
    - Ebene Team = Σ Mitglieder;
    - `eigene`: Ebene gesamt/Team 403, fremder `benutzer_id` 403;
    - PUT ohne `einstellungen.verwalten` 403; Soll für Nicht-Verkäufer 422;
    - Einstellung mit unbekanntem Wert 422.
  - `[W-02]`:
    - je Gruppe Σ Zeilen = `summe`;
    - Rechnung mit Provision 60/40 verteilt (auch ungerade Beträge: Σ = Betrag);
    - ohne Provision → Verantwortlicher; ohne Projekt → Verkäufer der Bestellung; sonst `nicht_zugeordnet`;
    - Partneranteil in `partneranteile`;
    - Bestellmarge nur über Bestellungen mit EK;
    - Lieferant-Zeile `{id, name, sichtbar}`;
    - ohne `preise.ek_sehen` fehlen alle Schlüssel aus `ohne_ek` (`not in`), Sortierung nach Marge 403.
  - `[K-06]`:
    - Konzernumsatz = Σ Umsatz der Gesellschaften;
    - ohne `firma.lesen_alle` = Σ nur der sichtbaren Gesellschaften, kein Betrag der fremden im Antworttext, `nur_sichtbare_firmen: true`;
    - Abnahmetest `test_abnahme_k06_konzernumsatz_auswertbar` (tester) prüft zusätzlich die Summe, nicht nur 200.
  - `[R-02]`:
    - Basisfilter (eigene Bestellung mit nicht sichtbarem Kunden zählt nicht);
    - Ampel ohne `firma.lesen_alle` zählt nur sichtbare Projekte, mit dem Recht gleich `v_pipeline_ampel`;
    - Querschnitt (tester) mit den neuen Pfadparametern `team_id` und `bericht_id` und den Ausnahmen aus 15.2.
  - `[R-01]`: Teams nur mit `benutzer.verwalten`; Löschen eines benutzten Teams 409.
  - `[T-06]`: Änderungen an `soll_wert` und `team` stehen im Protokoll; `upgrade → downgrade → upgrade`.

**Teil 2 – W-03, W-04, Exporte, MCP**
- Backend: `GET /auswertungen/forecast`, `GET /auswertungen/pipeline`, `GET /auswertungen/lead-quellen`, `GET /auswertungen/verlustgruende`; Ampel mit Basisfilter und `team_id`; `format=csv|xlsx`; MCP `ist_soll_lesen`, `forecast_lesen`.
- Frontend: Reiter Forecast & Pipeline (Dashboard) und Lead-Quellen & Verlust; Export-Knöpfe.
- Tests je Kennung:
  - `[W-03]`:
    - Monatsreihe mit Sonderzeilen `ueberfaellig`, `spaeter`, `ohne_monat`, Σ = `summe`;
    - `umfang=pipeline` ohne Auftrag/Lieferung;
    - je Team, je Verkäufer, gesamt;
    - Phasen in P-03-Reihenfolge;
    - Planmargen vorhanden (Frage 41).
  - `[W-04]`:
    - Leads je Quelle mit Status, Kohorte gewonnen/verloren, Gewinnquote;
    - Umsatz je Quelle über `v_bestellung_projekt` (Teillieferung beim anderen Projekt zählt dort);
    - Verlust je Grund und Mitbewerber, `phase_seit` im Zeitraum, Vergabepreis nur bekannte;
    - kein Schlüssel mit `gruende`;
    - `eigene` 403.
  - `[R-02]`: Export ohne EK hat keine EK-Spalten (Zellen gelesen); MCP-Werkzeuge im Querschnitt.
  - `[T-08]`: Werkzeuge mit `readOnlyHint`, Rechte des Token-Inhabers.

**Teil 3 – W-05**
- Backend: Job `monatsbericht`, `GET /berichte`, `GET /berichte/{id}`, `POST /berichte/monatsbericht`, `POST /berichte/{id}/versenden`; KI-Methode `bericht_hinweise` mit Test-Regeln; Mail-Vorlage.
- Frontend: Seite Berichte (Liste, Detail, Erstellen, Erneut versenden).
- Tests je Kennung:
  - `[W-05]`:
    - Job am 1. erstellt den Bericht des Vormonats genau einmal, zweiter Lauf erzeugt nichts und versendet nicht doppelt;
    - Mail an alle aktiven Berichtsberechtigten (Test-Mailadapter);
    - Inhalt = Zeilen der Auswertungs-Endpunkte;
    - Test-KI liefert die Regel-Hinweise;
    - KI-Fehler → Bericht trotzdem, `ki_status = 'fehler'`;
    - manuell 409 `bericht_vorhanden`, `neu_berechnen` nach Versand 409 `bericht_versendet`;
    - laufender oder künftiger Monat 422.
  - `[R-02]`:
    - Empfänger mit `bericht.empfangen` ohne `firma.lesen_alle` → `ausgelassen` mit Grund, keine Mail;
    - ohne `preise.ek_sehen` fehlen EK-Schlüssel und Hinweise mit `ek: true` in Mail und `GET`;
    - KI-Eingabe enthält keinen Firmennamen (Test-Adapter zeichnet die Eingabe auf).
  - `[T-06]`: Trigger-Abdeckung unverändert grün (`bericht` bleibt Ausnahme).

### 15.13 Monatsbericht: Namen, KI-Adapter, Nachholen [W-05] [T-06] – Fragen 51–53, Startwerte

Agent: architekt · Stand 25.12.2026 · **Keine Migration nötig.** 0011 kommt erst, wenn Samuel eine Löschfrist für Berichte will (Punkt 1).

#### Punkt 1 – Kunden- und Verkäufernamen in `bericht.inhalt` [T-06] [W-05]: **Ids speichern, Namen beim Lesen auflösen**

**Warum nicht schwärzen?** Die Textsuche des DSGVO-Dienstes trifft schon den bloßen Nachnamen. Eine Person „Huber“ würde im Bericht auch die fremde „Huber GmbH“ schwärzen. Mit Ids gibt es keine zweite Kopie des Namens (Grundsatz 3.1), und Berichtigungen (Art. 16) wirken sofort.

**Regel:**
- Vor dem Speichern entfällt der Schlüssel `name` in den Objekten `kunde`, `konzern`, `verkaeufer` und `benutzer`, an jeder Stelle in `inhalt`. `id` und `kuerzel` bleiben. Teamnamen bleiben (kein Personenbezug, Teams sind löschbar).
- `GET /berichte/{id}` und die Mail setzen den **heutigen** Namen aus `firma`, `konzern` und `benutzer` ein. Fehlt der Datensatz, steht `"?"` (wie in `auswertung_dienst`). Die Ausgabeform bleibt gleich, `version` bleibt 1.
- Aufgelöst wird immer auf einer Kopie, nie auf dem ORM-Objekt. Sonst speichert der nächste Commit die Namen wieder.
- **Altbestand:** Der nächtliche Job `loeschfristen_entwuerfe` entfernt die Namen aus schon gespeicherten Berichten, auch aus versendeten. Der Schritt ist idempotent.
- Zahlen, Hinweise und Empfänger bleiben wie erstellt. Ein versendeter Bericht belegt also die Zahlen, nicht die damalige Schreibweise der Namen.

**Was damit erreicht ist und was nicht:**
- Der Bericht ist keine eigene Fundstelle für Kunden- und Verkäufernamen mehr. Wird der Name am Stammdatensatz geändert, zeigt ihn auch kein alter Bericht mehr.
- **Offen, unabhängig vom Bericht:** `anonymisieren` ändert `firma.name` nicht, und die Vorschau weist nicht darauf hin. Bei Einzelunternehmern bleibt der Personenname an der Firma stehen, damit auch im aufgelösten Bericht. Ein von Hand geänderter Firmenname bleibt außerdem im Änderungsprotokoll. Art. 17 ist für Einzelunternehmer also noch nicht vollständig umgesetzt. Ob und wann der Firmenname weichen darf, hängt an der Aufbewahrungspflicht (Frage 44): **Frage 51**. Startwert: unverändert.
- **Mitbewerber** bleiben mit `code` und `bezeichnung` im Bericht. Der Code entsteht aus dem Namen und steht dauerhaft in `auswahlwert`. Nur die Bezeichnung zu entfernen, würde den Namen nicht entfernen.
- **Verschickte Mails** enthalten die Top 5 Kunden mit Namen. Sie liegen in den Postfächern der Empfänger und eventuell auf dem Mailserver. Das CRM kann sie weder zurückholen noch schwärzen und speichert selbst keine Kopie. EcoCan muss sie nach eigener Regel löschen. Ob die Mail künftig ohne Kundennamen auskommt: **Frage 52**. Startwert: wie gebaut.
- **Backups** enthalten alte Stände, bis `backup_aufbewahrung_tage` abläuft (14.11).

**Löschfrist (Art. 5 Abs. 1 lit. e):** Umsatz und Ampel je Verkäufer bleiben personenbezogen, auch nur mit Id und Kürzel. Es braucht also eine Frist. Sie ist fachlich offen (**Frage 51**, gehört zu Frage 7). Bis zur Antwort wird nichts gelöscht, wie bei allen Löschregeln. Diese Teilanforderung ist damit **nicht erfüllt**, bis eine Frist gesetzt ist.

Skizze, erst nach der Antwort bauen:

```sql
-- 0011_bericht_loeschfrist  [T-06] [W-05]
INSERT INTO loeschregel (objekt, frist_monate, bezugsdatum, aktion, aktiv)
VALUES ('bericht', NULL, 'zeitraum_bis (Ende des Berichtsmonats)', 'loeschen', false);
-- Downgrade: DELETE FROM loeschregel WHERE objekt = 'bericht';
-- _LOESCHFRIST_SQL: DELETE FROM bericht WHERE zeitraum_bis < CAST(:grenze AS date)
```

Der Vergleich läuft auf `date`, damit auch bei einer Frist von einem Monat nie der Vormonat gelöscht und danach neu erstellt und versendet wird.

#### Punkt 2 – Mit welchem KI-Adapter erstellt [W-05] [T-03]: **`inhalt.ki_adapter`, ohne Migration**

- Beim Erstellen und Neuberechnen wird `inhalt.ki_adapter` gespeichert: `adapter.name` (`test`, `ollama`, `anthropic`). Ist der Dienst nicht wählbar (unbekannter Name) oder abgeschaltet (`aus`), steht `null`. Bei `ki_status = 'fehler'` steht der Adapter, der versucht wurde.
- **Altbestand, ohne Raten:** Fehlt der Schlüssel und ist `ki_status = 'ok'`, gilt `test`. Bis heute kann nur der Test-Adapter Hinweise liefern, `ollama` und `anthropic` brechen immer ab. Sonst `null` (unbekannt).
- Die API liefert `ki_adapter` in `BerichtKurz` und `Bericht`, nicht in `inhalt`.
- Die Oberfläche kennzeichnet nach diesem Wert, nicht nach dem heutigen Adapter-Status.
- Auch die Mail kennzeichnet: Mit `test` heißt der Abschnitt „Auffälligkeiten (KI-Hinweise, Testmodus)“.

#### Punkt 3 – Nachholen nach einem Ausfall [W-05]: **Job läuft vom 1. bis 7., versendet nur, was er selbst neu erstellt** (Frage 53)

**Befund:** Der Planer hält seine Termine nur im Speicher. Ist der Worker am 1. um 06:30 nicht gestartet, entfällt der Lauf, auch bei wenigen Minuten Ausfall. `misfire_grace_time` hilft nur, wenn der Prozess läuft und verspätet dran ist.

**Regel:**
- Cron `{"day": "1-7", "hour": 6, "minute": 30}`. Jeder Lauf betrifft nur den Vormonat.
- **Bericht fehlt:** erstellen und genau einen Versandlauf starten.
- **Bericht vorhanden**, gleich von wem und mit welchem Versandstand: nichts tun. So geht ein von Hand mit `versenden: false` erstellter Bericht nicht am nächsten Morgen ungewollt hinaus.
- Fehlgeschlagene, ausgelassene und neue Empfänger holt nur der Knopf „Versenden“ nach.
- **Neue Installation:** Vom 2. bis 7. wird nur nachgeholt, wenn das CRM schon vor dem Monatsersten in Betrieb war (`min(benutzer.erstellt_am)` vor dem 1. des laufenden Monats). Sonst ginge nach der Installation ein leerer Bericht hinaus.
- Ab dem 8. und für ältere Monate nur von Hand. Grund: Forecast, Pipeline und Ampel zeigen den Stand beim Erstellen und passen später nicht mehr zum Berichtsmonat.

**Höchstens einmal je Monat** sichert UNIQUE (`art`, `zeitraum_von`), auch bei gleichzeitigen Läufen: Nur der Lauf, der den Bericht angelegt hat, versendet. **Kein doppelter Versand** durch den Job, denn er versucht keinen Versand ein zweites Mal.
- Preis dafür: Fällt der Mailserver aus oder bricht der Worker zwischen Erstellen und Versand ab, bleibt der Versand liegen. Die Seite „Berichte“ zeigt das als „nicht versendet“ oder „Fehler“, ein Mensch versendet nach.
- Restrisiko beim Nachversand von Hand: Bricht der Prozess zwischen Annahme durch den Mailserver und Speichern ab, ist der Empfänger nicht als `versendet` vermerkt und kann die Mail ein zweites Mal bekommen. SMTP erlaubt hier keine Garantie. Die feste `message_id` je Bericht und Person macht das Duplikat erkennbar.

#### Punkt 4 – Skizze `v_rechnung_zuordnung` [W-02]

Der erste Zweig in 15.11 ist jetzt mit `p.` qualifiziert, wie in der angewendeten Migration 0010. Inhaltlich ändert sich nichts.

#### Tests mit Kennung

- `[T-06]` `bericht.inhalt::text` enthält keinen Kunden-, Konzern- oder Verkäufernamen, `GET` und Mail zeigen sie.
- `[T-06]` Firma und Benutzer umbenennen: `GET` und Nachversand zeigen den neuen Namen, die Zahlen bleiben. Nach `GET` und Versand steht weiter kein Name in der Datenbank.
- `[T-06]` Altbericht mit Namen: Der nächtliche Job entfernt sie, ein zweiter Lauf ändert nichts.
- `[W-05]` `ki_adapter` bleibt `test`, nachdem der Adapter umgestellt wurde; Altbericht ohne Schlüssel: `ok` → `test`, `fehler`/`aus` → `null`. Die Mail nennt den Testmodus.
- `[W-05]` Lauf am 3. holt nach, der Lauf am 4. tut nichts. Lauf am 3. bei neuer Installation: kein Bericht.
- `[W-05]` Von Hand mit `versenden: false` erstellt: Der Job versendet nicht. Alle Empfänger auf `fehler`: Der nächste Lauf versendet nicht, `POST …/versenden` schon.

### 15.14 Rechnungsmarge bei fehlenden Rechnungen [W-02] [W-05] [K-06] [P-10] [R-02] – Frage 54, Startwert

**Befund:** Ohne erfasste Eingangsrechnung war die Marge gleich dem Umsatz („100 %“). Die Zahl sah aus wie ein Ergebnis, es fehlte aber nur der Einkauf.

**Regel: Die Rechnungsmarge zählt nur Rechnungen mit Gegenstück.** Das entspricht der Bestellmarge, die nur Bestellungen mit EK zählt (13.7).

- **Vollständiger Bezug:** Ein Projekt (`projekt_id`) oder eine Bestellung (`bestellung_id`) ist vollständig, wenn es dazu mindestens eine Ausgangsrechnung **und** mindestens eine Eingangsrechnung gibt. Beide müssen
  - `betrag_netto > 0` haben (eine Gutschrift allein belegt weder Einkauf noch Umsatz);
  - ihr Rechnungsdatum im **abgefragten Zeitraum** haben (`von` bis `bis` der ganzen Abfrage, auch bei `gruppe=monat`);
  - den Basisfilter aus 15.2 erfüllen (beide Bedingungen). Verborgene Rechnungen verraten sich so nicht.
- **Mit Gegenstück** ist jede Rechnung oder Gutschrift, deren Projekt **oder** Bestellung vollständig ist. Gutschriften mindern dann Umsatz bzw. EK.
- Die Filter nach Verkäufer, Team, Kunde, Konzern und Lieferant gelten für die Prüfung auf Vollständigkeit **nicht**, ebenso wenig die Beschränkung auf eigene Anteile. Sonst fiele z. B. beim Filter auf einen Lieferanten der Bezug über das Projekt weg.
- Ein Bezug über `bestellung.projekt_id` wird **nicht** hergestellt. Es zählen nur die Angaben an der Rechnung (wie 11.6). Rechnungen ohne Projekt und ohne Bestellung haben nie ein Gegenstück.

| Wert | Berechnung |
|---|---|
| `umsatz_rechnung`, `anzahl_rechnungen`, `ek_rechnung` | unverändert und vollständig, über alle Rechnungen |
| `marge_rechnung_eur` | Umsatz der Ausgangsrechnungen mit Gegenstück − EK der Eingangsrechnungen mit Gegenstück |
| `marge_rechnung_pct` | `marge_rechnung_eur` / Umsatz mit Gegenstück × 100. **`null`**, wenn dieser Umsatz ≤ 0 ist oder der angerechnete EK der Zeile ≤ 0 ist |
| `marge_rechnung_anzahl_ohne_ek` (neu) | Zahl verschiedener Ausgangsrechnungen ohne Gegenstück |
| `marge_rechnung_anzahl_ohne_umsatz` (neu) | Zahl verschiedener Eingangsrechnungen ohne Gegenstück |

**Warum auf beiden Seiten?** Würde nur der Umsatz ohne EK weggelassen, der EK ohne Umsatz aber abgezogen, entstünden falsche Verluste, sobald beide Rechnungen ohne Bezug erfasst sind. Die Marge ist deshalb nicht mehr `umsatz_rechnung − ek_rechnung`. Die beiden Anzahlen erklären den Unterschied.

**Wo die Regel gilt:**
- **Zeile und Summe:** dieselbe Regel. Σ Zeilen = `summe` bleibt für `marge_rechnung_eur` auf den Cent: Umsatz und EK mit Gegenstück werden je für sich mit `verteilt_runden` verteilt, die Summe wird getrennt gerundet (B-W1). Die Anzahlen sind bei Provisionsaufteilung nicht addierbar, eine Rechnung zählt in jeder Zeile mit Anteil.
- **Sortierung** `marge_rechnung_eur`: nach dem neuen Wert. Keine Sortierung nach den Anzahlen.
- **Export** (csv, xlsx): zwei neue Spalten, `null` als leere Zelle.
- **Ist-Soll:** keine Änderung, dort gibt es keine Marge.
- **Monatsbericht:** übernimmt die Werte für seinen Zeitraum. Die Mail nennt nur die Bestellmarge und bleibt gleich. Gespeicherte Berichte werden nicht umgerechnet. Ihnen fehlen die neuen Schlüssel, daran erkennt die Oberfläche die alte Berechnung.
- **KI-Eingabe:** Die Schlüssel gehen über `EK_SCHLUESSEL` in den Teil „margen“. Die Test-KI bekommt keine neue Regel. Ein echter Adapter muss im Prompt erklären, dass die Marge nur Rechnungen mit Gegenstück umfasst.
- **R-02:** Beide neuen Schlüssel stehen in `EK_SCHLUESSEL` (jetzt neun) und fehlen ohne `preise.ek_sehen`.

**Grenzen, die bleiben:**
- **Teilweise erfasste Rechnungen sind nicht erkennbar.** Fehlt eine von zwei Lieferantenrechnungen, ist die Marge zu hoch. Fehlt eine von zwei Kundenrechnungen, ist sie zu niedrig. Kein Feld sagt, ob ein Projekt vollständig erfasst ist. **Frage 54.** Startwert: Eine Rechnung der Gegenseite genügt.
- **Zeitraum:** Liegen Kunden- und Lieferantenrechnung in verschiedenen Monaten, fehlt das Paar in beiden Monatsberichten, in der Jahresauswertung zählt es. Die Monatsberichte ergeben zusammen also nicht die Jahresmarge. Paare über den 30.6. hinweg fehlen in beiden Geschäftsjahren. Beides ist an den Anzahlen zu sehen.
- **`gruppe=monat` und `gruppe=lieferant`:** Umsatz und EK eines Paares können in verschiedenen Zeilen stehen. Der Eurobetrag der Zeile ist dann nur ein Teil des Paares und bleibt stehen, damit die Summe stimmt. Steht in der Zeile kein EK, ist der Prozentwert `null`. Aussagekräftig ist hier die Summe ohne weitere Filter. Mit Filter `lieferant_id` enthält auch sie nur einen Teil der Paare.

**Nachkalkulation (P-10):** Derselbe Fall tritt je Projekt auf. Formel, Sicht und API bleiben, denn P-10 verlangt Kunden- minus Lieferantenrechnungen, und die Seite zeigt die Rechnungen daneben. Die Oberfläche kennzeichnet Materialmarge und Margenanteile mit EK-Recht als **vorläufig**, wenn in `rechnungen` nur eine der beiden Arten vorkommt. Ohne EK-Recht erscheint kein Hinweis.

**Keine Migration.** Die Regel ist eine Abfrage auf `v_rechnung_zuordnung`.

#### Tests mit Kennung

- `[W-02]` Ausgangsrechnung 25.000 ohne Eingangsrechnung: Umsatz 25.000, Marge 0, % `null`, ohne EK 1.
- `[W-02]` Bezug über Projekt und über Bestellung; beide Seiten ohne Bezug: Marge 0, Anzahlen 1 und 1.
- `[W-02]` Gutschriften im selben Projekt: Ausgang 1000 mit nur Eingangsgutschrift −50, ebenso Eingang 500 mit nur Ausgangsgutschrift −500: jeweils Marge 0, % `null`, Anzahlen 1 und 1.
- `[W-02]` Alle Gruppen: Σ Zeilen = Summe. `ohne_lieferant` und Monatszeilen ohne EK haben % `null`, nie 100.
- `[W-05]` Eingang im Oktober, Ausgang im November: im Novemberbericht kein Prozentwert, in der Jahresauswertung zählt das Paar.
- `[R-02]` Ohne `preise.ek_sehen` fehlen alle neun Schlüssel in API, Export und Bericht. Ein nicht sichtbares Gegenstück zählt nicht.

### 15.15 Ist-Soll: Zeilen auf den Cent verteilen [W-01] [W-05] – Befund B-W2

**Regel:** `ist-soll` ohne Id (`ebene=verkaeufer` oder `team`) verteilt `umsatz_rechnung` wie `umsatz-marge` mit `verteilt_runden`.
- Verteilt wird über **alle** Gruppen, auch über die Sonderzeilen (`partneranteile`, `nicht_zugeordnet`, `ohne_team`), die `ist-soll` nicht ausgibt. Die Reihenfolge der Schlüssel ist dieselbe wie in `umsatz-marge`. Bei gleichem Zeitraum nennen beide Auswertungen daher je Person und Team denselben Betrag.
- Es gilt: Σ Zeilen + nicht ausgegebene Sonderzeilen = Gesamtwert. Ohne Sonderzeilen ergeben die Zeilen genau den Gesamtwert.
- **Vorjahr:** eigene Verteilung über den Vorjahreszeitraum, nach derselben Regel.
- `ist`, `vorjahr_ist`, `erreichung_pct` und `veraenderung_pct` rechnen mit den verteilten Beträgen. Der Auftragseingang wird nicht aufgeteilt und bleibt unverändert.
- **Einzelansicht** (mit `benutzer_id` oder `team_id`) und `ebene=gesamt` runden ihren eigenen exakten Wert. Eine Zeile der Liste kann davon um 1 Cent abweichen. Das ist gewollt: Eine Liste muss in sich aufgehen, und der halbe Cent lässt sich nicht in beiden Ansichten gleich runden.
- **Monatsbericht:** `ist_soll.je_verkaeufer` und `je_team` kommen aus derselben Funktion und folgen der Regel ohne eigenen Code. Gespeicherte Berichte bleiben, wie sie sind.

---

## 16. Nachträge Phase 4/5 (Block Z)

Agent: architekt · Stand 25.12.2026 · Anlass: Start von Block Z (Z-01, Z-02, Z-04). Z-03 (Handbuch) schreibt doku, dafür ist nichts zu entwerfen.

**Grundsatz:** Es gibt **keine neue Tabelle**, nur vier Spalten, drei Indizes und einen CHECK (Migration 0011, 16.9). Endpunkte: `backend/API-VERTRAG.md`, „# Block Z“. Startwerte gelten, bis Samuel entscheidet (Fragen 55–61 in Abschnitt 9).

**Stand der Daten:** Nur Liste 1 ist analysiert, als jsonl aus der Ollama-Harmonisierung. Für Liste 2 und 3 gibt es keinen Spaltenplan, und es wird keiner erfunden. **Z-01 und Z-02 gelten erst als erfüllt, wenn alle drei Listen importiert sind.**

### 16.1 Bedienung und Ort des Codes [Z-01] [T-02]

- Der Import läuft über die Seite **„Import und Prüfliste“** (`/import`): Liste wählen, Datei aus `daten/` auswählen, „Prüfen“, „Übernehmen“, danach die Prüfliste abarbeiten. Es braucht kein Terminal.
- Der Code liegt in `backend/app/importe/`. Der Wurzelordner `import/` ist nicht im Container-Image, und `import` ist in Python als Paketname nicht möglich. Der geplante Befehl `python -m app.import` entfällt.
- Die hochgeladene Datei wird nicht gespeichert. Es bleiben Dateiname, Prüfsumme und die Rohdaten je Zeile.
- Es gibt kein MCP-Werkzeug für den Import.

| Baustein | Aufgabe |
|---|---|
| `importe/listen.py` | Verzeichnis der Listen: Code, Bezeichnung, erlaubte Formate, Leser oder „noch nicht eingerichtet“ |
| `importe/leser_liste1.py` | liest die jsonl (6 Felder laut Datenanalyse) und liefert die Zwischenform |
| `importe/zwischenform.py` | gemeinsame Zwischenform je Zeile |
| `importe/abgleich.py` | Firma, Projekt und Kürzel gegen Bestand und frühere Entscheidungen (Z-02) |
| `importe/uebernahme.py` | legt Datensätze über die vorhandenen Dienste an, eine Transaktion je Zeile |
| `importe/lauf.py` | Probelauf, Übernahme, Fortsetzen, Bericht |

**Zwischenform je Zeile:** Zeilennummer, Rohdaten, optionaler fachlicher Schlüssel (16.3), erkannte Teile (Kürzel, Firma, Projekt, Verlauf, Aufgabe), offene Punkte und Hinweise. Der Leser entscheidet nichts und liest nicht aus der Datenbank. Teile für Person und Bestellung kommen erst dazu, wenn Liste 2 und 3 analysiert sind.

**Neue Liste einrichten:** Datenanalyse, dann ein Leser mit Spaltenplan und ein Eintrag in `listen.py`. Bis dahin antwortet die API 422 `liste_nicht_eingerichtet` und zeigt die gefundenen Blätter und Kopfzeilen, damit der analyst weiß, was in der Datei steht. Dasselbe gilt für die Original-Excel von Liste 1.
- Fehlt später eine erwartete Spalte, kommt 422 `spalten_unbekannt`.
- Eine zusätzliche, nicht zugeordnete Spalte bleibt in den Rohdaten und ergibt den Hinweis `spalte_nicht_zugeordnet`. Nichts geht still verloren.

### 16.2 Ablauf eines Laufs [Z-01] [T-06] [K-02] [K-03] [K-04]

1. **Lesen:** alle Zeilen in die Zwischenform.
2. **Auflösen über die ganze Datei:** Projektnummer → Firma. Steht die Firma nur in einer anderen Zeile derselben Nummer, gilt sie auch hier. Nennt keine Zeile eine Firma, gilt der Auftraggeber des Projekts im CRM. Gibt es auch den nicht: **ein** Eintrag `firma_fehlt` je Projektnummer, die gewählte Firma wird Auftraggeber. Mehrere Firmen je Nummer: siehe 16.5.
3. **Übernehmen je Zeile, ganz oder gar nicht.** Fehlt eine Entscheidung, wartet die ganze Zeile (Status `pruefliste`). So entsteht kein Verlaufseintrag ohne sein Projekt, der sich später nicht mehr zuordnen ließe.
4. **Herkunft:** `import_zuordnung` entsteht in derselben Transaktion wie der Datensatz. Lauf → Liste und Datei, Zeile → Zeilennummer. Vermerkt werden auch bestehende Datensätze, denen die Zeile zugeordnet wurde.

**Über die vorhandenen Dienste, ohne Umgehung:** `firma_anlegen` (`zusatz="ohne_pflicht"`), `projekt_anlegen` und zwei neue Dienstfunktionen `verlauf_anlegen` und `aufgabe_anlegen`, die backend aus den Routern herauslöst. Kein direktes INSERT in Fachtabellen. K-02 bleibt eine harte Sperre, die Pflichtregeln aus P-07, P-08 und K-08 gelten.
- Kanal `import`, Benutzer = angemeldete Person. Das gilt auch für die Zeilen, die nach einer Entscheidung übernommen werden.
- **Jede wartende Zeile hat mindestens einen offenen Prüflisten-Eintrag**, sonst könnte niemand sie lösen. Lehnt ein Dienst eine Zeile unerwartet ab, entsteht `wert_unklar` mit Grund `dienst_abgelehnt` und `meldung = fehler:<code>`. Der Lauf geht weiter. Jeder Durchgang versucht die Zeile erneut, sonst lässt sie sich verwerfen.

**Probelauf:** `POST /importe` mit `probelauf=true` (Standard) führt denselben Code aus und schreibt nichts. Er ist **zustandslos**: Die Antwort ist der Bericht, zum Übernehmen sendet die Oberfläche dieselbe Datei noch einmal mit `probelauf=false`.
- Technik: Verbindung mit äußerer Transaktion, darauf `Session(bind=verbindung, join_transaction_mode="create_savepoint")`, je Zeile `SET CONSTRAINTS ALL IMMEDIATE`, am Ende Rollback der äußeren Transaktion. Grund: `firma_anlegen` ruft bei einem Eindeutigkeitsfehler selbst `rollback()` auf und würde sonst den ganzen Probelauf verwerfen.
- Die Hilfsfunktion `probelauf_sitzung(kanal, benutzer_id)` liegt in `app/db.py`.

**Kein paralleler Lauf:** Sitzungssperre (`pg_try_advisory_lock`) auf einer eigenen Verbindung für die ganze Dauer, auch beim Probelauf und beim Entscheiden. Belegt: 409 `import_laeuft`. Eine Transaktionssperre reicht nicht, weil je Zeile ein Commit erfolgt. Die Sperre wird im `finally` ausdrücklich freigegeben, sonst behält sie die Verbindung im Pool.

**Rechte:** Lesen von Läufen und Prüfliste: `import.ausfuehren` **und** `firma.lesen_alle`, denn Rohdaten und Kandidaten nennen beliebige Firmen. Prüfen, Übernehmen und Entscheiden zusätzlich `firma.anlegen`, `firma.bearbeiten` und `projekt.bearbeiten`. Die Vorlage Innendienst hat alle, die Geschäftsführung nicht (Frage 60).
- [R-02] Der Leser kennzeichnet EK-Spalten. Ohne `preise.ek_sehen` fehlen sie in `rohdaten` ganz. EK-Werte stehen nie in `pruefliste_eintrag`, weil dessen Protokoll keinen EK-Filter hat. Ein unklarer EK in Liste 3 bleibt leer und ergibt einen Hinweis.

**Bericht:** gelesen, bekannt, übernommen, auf der Prüfliste, verworfen, dazu angelegte Datensätze je Art und eine Zeile je Quellzeile mit Gründen als Code. `import_zeile.meldung` enthält nur Codes, keine Inhalte.

### 16.3 Wiederholen ohne Doppelanlage [Z-01]

| Fall | Verhalten |
|---|---|
| dieselbe Datei noch einmal | derselbe Lauf wird fortgesetzt, nur noch offene Zeilen. Übernommene Zeilen werden nie angefasst |
| Datei mit neuen Zeilen | neuer Lauf. Bekannte Zeilen werden übersprungen und als „bekannt“ gezählt, nicht noch einmal gespeichert |
| Zeilen umsortiert | keine Wirkung, die Zeilennummer zählt nicht zum Vergleich |
| gleiche Zeile mehrfach in der Datei | das n-te Vorkommen ist bekannt, wenn es schon n gespeicherte Zeilen mit diesem Fingerabdruck gibt |
| Zeile in der Excel geändert | Prüfliste, siehe unten |
| Zeile aus der Excel gelöscht | keine Wirkung, der Import löscht nie |

- **Fingerabdruck:** SHA-256 über Listencode und Zellwerte (Leerzeichen am Rand entfernt). Ein Vergleich über `rohdaten` genügt nicht: Nach einer DSGVO-Schwärzung wären die Werte anders, und der nächste Import legte die Angaben zur Person wieder an.
- **Geänderte Zeile:** Hat eine früher übernommene Zeile denselben fachlichen Schlüssel und fehlt ihr Fingerabdruck in der neuen Datei, gilt die neue Zeile als geändert. Sie kommt als `wert_unklar` (Grund `zeile_geaendert`) auf die Prüfliste: „als neuen Eintrag übernehmen“ oder „verwerfen“ und von Hand im CRM ändern. Überschrieben wird nie. Schlüssel in Liste 1: Projektnummer und Datum. Fehlt eines davon, gibt es keinen Schlüssel, und die Zeile gilt als neu. Der Schlüssel wird nicht gespeichert, der Leser berechnet ihn aus den gespeicherten `rohdaten`.
- **Bestehende Felder:** Der Import überschreibt keine gefüllten Felder im CRM.

**jsonl und Original-Excel derselben Liste (Frage 55):** Aus einer Ollama-Zeile und einer Excel-Zeile lässt sich nicht erkennen, dass sie dasselbe meinen. Startwert: Der Import der jsonl ist eine **Probe in einer eigenen lokalen Datenbank**. Der Echtimport beginnt in einer leeren Datenbank mit der Original-Excel. Technisch gesichert: Gibt es zu einer Liste schon übernommene oder offene Zeilen aus einem anderen Dateiformat (Endung von `import_lauf.dateiname`), kommt 409 `quellformat_gemischt`.

Echte Daten gehören nie in die Online-Vorführung.

### 16.4 Regeln für Liste 1 [Z-01] [K-08] [P-03] [P-05] [P-08] [P-14] – Fragen 57–59

Grundlage ist `docs/datenanalyse.md`, Abschnitte 1 und 4. Festgelegt oder ergänzt wird hier:

| Teil | Regel |
|---|---|
| Kürzel | vorhandenes `benutzer.kuerzel` → `erfasst_von`. Unbekannt: **ein** Prüflisten-Eintrag je Kürzel. Wahl: Mitarbeiter (vorher in der Verwaltung anlegen, auch ohne Login), „kein Mitarbeiter“ (`erfasst_von` leer) oder „ist ein Firmenname“ |
| Mischform `Kürzel/Name` | Kürzel wie oben. Der Name kann Firma oder Person sein (Datenanalyse Frage 4), daher `firma_fehlt` (Grund `firma_oder_person`) mit dem Namen als Vorschlag |
| Möglicher Personenname | Genau zwei Wörter, keine Rechtsform, keine Ziffer, kein Treffer im Abgleich → ebenfalls `firma_oder_person`. Das trifft auch manche echte Firma, dann genügt „neu“. Wird eine andere Firma zugeordnet, kommt „Kontakt laut Liste: …“ in den Verlaufstext. Keine Namensliste im Code |
| Firma neu | Kundenstatus aus der Phase des Projekts der Zeile: Angebot/Verhandlung → `angebot`, Anfrage/Lichtplanung → `chance`, Verloren → `kein_bedarf`, sonst und ohne Projekt → `kontakt_halten`. Nächster Kontakt: Importdatum + 14 Tage. Kein Firmentyp |
| Projekt neu | Nummer unverändert. Name „Projekt <Nummer>“, weil Liste 1 keinen nennt. Firma als Auftraggeber |
| Phase | `beauftragt` → Auftrag, aber nur mit bekanntem aktivem Verantwortlichen (P-08), sonst nur als Vorschlag. Alles andere: **ein** Eintrag `phase_unklar` je Projekt mit Vorschlag aus dem Text. Dort werden auch Verantwortlicher, Wiedervorlage, Verlustgrund und bei widersprüchlichen Beträgen das Budget festgelegt |
| Wiedervorlage | Daten in der Vergangenheit werden nie Wiedervorlage, sonst lösen sie sofort Warnungen aus (P-08). Startwert: Importdatum + 14 Tage, das alte Datum steht in `wiedervorlage_notiz` |
| Betrag | an Zeilen mit Projekt → Budgetpreis. Ohne Projekt → Zusatz „Betrag laut Liste: …“ im Verlaufstext. 0 und 10: **ein** Eintrag je Wert mit der Wahl „kein Betrag“ oder „Betrag stimmt so“, die Entscheidung gilt für alle Zeilen |
| Sonstige Referenz in `auftragsnummer` | mit Projekt → `fremdreferenz`, ohne Projekt → Zusatz „Referenz laut Liste: …“ im Verlaufstext |
| Verlauf | Text unverändert, Quelle `import`, Art `telefon` oder `email` bei eindeutigem Muster, sonst `import`. Nur Datum bekannt: 12:00 Uhr. Kein Datum oder kein Text: `pflichtfeld_fehlt` je Zeile. Es wird kein Datum erfunden |
| Nächster Schritt | Aufgabe **ohne Fälligkeit**, wenn ein aktiver Verantwortlicher bekannt ist (Kürzel, sonst Projekt). Sonst steht er als „Nächster Schritt: …“ im Verlaufstext. Nie an beiden Stellen |
| `AG…`-Nummern, Mitbewerber | bleiben im Text. Angebote nach 12.15 entstehen erst, wenn Datenanalyse-Frage 5 beantwortet ist |
| Zeile ohne Firma und Projekt | `firma_fehlt` je Zeile |
| unlesbare Zeile | `verworfen` mit `zeile_unlesbar`, im Bericht sichtbar |

### 16.5 Dublettencheck und Prüfliste [Z-02] [K-02] [K-03]

**Wann ist es dieselbe Firma? (Frage 56)** Der Abgleich läuft **vor** der Anlage gegen den ganzen Bestand. Darin stehen auch die Firmen aus früheren Listen und aus früheren Zeilen derselben Datei. Reihenfolge:

1. **Frühere Entscheidung** zu diesem Schlüssel → gilt. Gibt es nur eine Entscheidung zum selben Namen mit weniger Angaben (z. B. Liste 1 ohne PLZ, Liste 2 mit PLZ), gilt sie ebenfalls, sofern PLZ, UID und Firmenbuchnummer der gewählten Firma nicht widersprechen.
2. **Gleiche UID oder Firmenbuchnummer** → dieselbe Firma (K-02), abweichender Name als Hinweis. Zeigen UID und Firmenbuchnummer auf verschiedene Firmen: Prüfliste.
3. **Wörtlich gleicher Name** (nur Groß/Klein und Leerzeichen egal) → dieselbe Firma, wenn es genau eine solche gibt und PLZ, UID und Firmenbuchnummer nicht widersprechen.
4. **Ähnlich** nach K-03, auch wenn nur die Rechtsform abweicht → `dublette_firma` auf die Prüfliste.
5. **Kein Treffer** → neue Firma.

Zusammengelegt wird sonst nie ohne Entscheidung. Gleiche Projektnummer heißt gleiches Projekt (3.3).

**Mehrere Firmen zu einer Projektnummer** sind entweder Beteiligte (z. B. der Elektriker, P-01) oder ein Nummernfehler. Dafür gibt es genau einen Weg: Die Firma der ersten Zeile mit dieser Nummer wird Auftraggeber, falls das Projekt noch nicht existiert. Jede weitere, nicht beteiligte Firma ergibt `dublette_projekt` (Schlüssel: Nummer und Firma). „Zuordnen“ verlangt eine `rolle` und trägt die Firma als Beteiligte ein, „neu“ legt ein eigenes Projekt mit CRM-Nummer an. Ist der Auftraggeber falsch, wird er danach im Projekt geändert.

Regeln für Personen (`dublette_person`) folgen mit der Analyse von Liste 2.

**Entscheiden in der Oberfläche, nicht in einer Datei.** Eine Datei enthielte echte Namen neben einem öffentlichen Repository und müsste zurückgelesen werden. `docs/dublettenpruefliste.md` entfällt.

| Aktion | Wirkung | Status |
|---|---|---|
| zuordnen | vorhandene Firma, vorhandenes Projekt oder vorhandener Mitarbeiter | `zusammengelegt` |
| neu | neue Firma anlegen, trotz ähnlicher (`aehnliche_bestaetigt`, K-03) | `getrennt_lassen` |
| wert | fehlende oder unklare Werte eintragen | `korrigiert` |
| verwerfen | wartende Zeilen nicht übernehmen | `verworfen` |

**Eine Entscheidung gilt für den Namen, nicht für ein Paar.** „Dieser Name (mit UID, Firmenbuchnummer, PLZ, falls vorhanden) ist Firma X“ oder „ist eine neue Firma“. Ein Name ergibt also einen Eintrag, auch bei mehreren Kandidaten.

**Wie die Entscheidung erhalten bleibt:**
- `pruefliste_eintrag.schluessel` ist ein SHA-256 aus Art und Merkmal und eindeutig. Merkmale:
  - Firma: Name, UID, Firmenbuchnummer, PLZ, **ohne** Liste, gilt also für alle drei Listen
  - Kürzel: das Kürzel, ebenfalls für alle Listen
  - Projekt: die Nummer
  - Betrag: Liste und Wert
  - Zeile: der Fingerabdruck und das Vorkommen
- Die gewählte Firma steht in `kandidat_id`. Bei „neu“ wird dort nach der Anlage die neue Firma eingetragen, damit weitere Zeilen und Listen sie finden. `entscheidung` hält die eingetragenen Werte.
- `import_zeile.wartet_auf` nennt die offenen Einträge einer Zeile. Nach jeder Entscheidung laufen alle Zeilen mit Status `pruefliste` erneut durch, denn eine Entscheidung kann auch andere Zeilen lösen.
- Offene Einträge, auf die keine Zeile mehr wartet, werden gelöscht. Das Protokoll behält sie.
- **Korrigieren:** Nur `verworfen` lässt sich wieder öffnen, die betroffenen Zeilen warten dann erneut. Nach einer Übernahme wird der Datensatz im CRM geändert.
- `vorschlag` enthält nur Ids, Codes und Feldnamen. Namen liest die API aus Rohdaten und Firma. So stehen sie nicht zusätzlich im Änderungsprotokoll.

**Grenze:** Zwei Firmen, die schon beide im CRM stehen, kann das CRM nicht verschmelzen. Wird bei einer Dublette „neu“ gewählt, bleibt sie, bis jemand sie von Hand bereinigt. Vor dem Echtimport deshalb ein Backup ziehen (`scripts/backup.sh`). Es gibt keine Rücknahme eines Laufs.

**Empfohlene Reihenfolge:** Übersichtsliste, dann Kunden- und Projektliste, dann Bestellliste, falls Liste 2 wie erwartet die Stammdaten enthält. Das bestätigt erst ihre Analyse.

### 16.6 Veranstaltungen und Messen [Z-04] [K-12] [R-02] – Frage 61

- **Rechte:** Lesen dürfen alle Angemeldeten, schreiben mit `firma.bearbeiten`. Kein neues Recht, kein MCP-Werkzeug.
- **Teilnehmer** ist genau eines: eine Person (optional mit Firma), eine Firma ohne Person oder ein eigener Mitarbeiter. Status: eingeladen, zugesagt, teilgenommen, abgesagt.
- **Einzelne Endpunkte je Teilnehmer** statt `PUT` der ganzen Liste (ändert Abschnitt 5). Wer nicht alle Teilnehmer sieht, würde mit einem `PUT` die ausgeblendeten löschen.
- **Sichtbarkeit:** Die Veranstaltung selbst sehen alle. Ein Teilnehmer erscheint nur, wenn Person und Firma sichtbar sind, soweit angegeben. Eigene Mitarbeiter erscheinen immer. Fehlt jemand, steht `teilnehmer_ausgeblendet: true`, ohne Anzahl. Die Notiz der Veranstaltung ist für alle lesbar, das Formular sagt das.
- **Löschen** nur ohne Teilnehmer, Leads und Projekte, sonst 409 `veranstaltung_in_verwendung` ohne Angabe, was daran hängt. Die Datenbank würde Teilnehmer sonst mitlöschen, auch ausgeblendete.
- **Leads:** `veranstaltung_id` bei Neuanlage und Änderung. Bei der Neuanlage wird der Kanal `veranstaltung`, eine Änderung lässt den Kanal stehen. Die Lead-Quelle bleibt Pflicht, das Formular schlägt bei einer Messe „Messe“ vor.
- **Projekte:** `veranstaltung_id` bei Neuanlage und Änderung. Die Umwandlung eines Leads übernimmt sie, wenn das Projekt keine eigene Angabe hat.
- Leads und Projekte einer Veranstaltung kommen über die vorhandenen Listen mit dem Filter `veranstaltung_id`. Damit gilt deren Sichtbarkeit.
- **Kein Export der Teilnehmerliste** (Startwert). Er wäre eine Datei mit Personendaten außerhalb von Auskunft und Löschung, und Z-04 verlangt ihn nicht. Einladungen per Mail sind nicht Teil von Z-04.

### 16.7 DSGVO [T-06]

- Die Auskunft enthält Teilnahmen schon. Nach dem Anonymisieren zeigt der Teilnehmer auf „Gelöschte Person“.
- **Lücke, die Block Z schließen muss:** In die Freitext-Suche kommen `import_zeile.rohdaten`, `pruefliste_eintrag.entscheidung` und `begruendung` sowie `veranstaltung.notiz`. Die beiden jsonb-Spalten kommen auch in `JSON_FELDER`. Sonst überdauern Namen aus den Excel-Listen eine Löschung.
- Eine geschwärzte, noch wartende Zeile gilt als Zeile ohne Firma. Der Fingerabdruck bleibt, die Zeile wird also nicht neu importiert.
- Aufbewahrung der Rohdaten: Startwert keine Frist, nichts wird gelöscht (Frage 57 b, ergänzt Frage 7).

**Fehler im Bestand (Block R), im Schema geprüft:** `angebot.ansprechpartner_id` und `projekt_beteiligung.ansprechpartner_id` zeigen auf `beschaeftigung.id`. `dsgvo_dienst.py` vergleicht sie an fünf Stellen mit der **Person**-Id.
- Folgen: Die Auskunft kann Angebote und Projekte anderer Personen enthalten und eigene auslassen. `angenommen_name` kann falsch zugeordnet werden. Die Löschfrist kann Personen mit laufender Beziehung treffen (ab Werk ist sie aus).
- Korrektur: `ansprechpartner_id IN (SELECT id FROM beschaeftigung WHERE person_id = :p)`. Test mit absichtlich verschiedenen Ids.

### 16.8 Tests mit Kennung

- `[Z-01]` Probelauf: Zeilenzahl aller Tabellen unverändert, auch wenn ein Dienst intern `rollback()` aufruft. Bericht von Probelauf und Übernahme stimmen in den Zahlen überein.
- `[Z-01]` Zweimal dieselbe Datei: keine neuen Datensätze. Datei mit einer Zeile mehr, umsortiert: genau eine neue. Zwei gleiche Zeilen: beide, beim zweiten Lauf keine.
- `[Z-01]` Abbruch nach der halben Datei, erneut gesendet: Ergebnis wie ohne Abbruch.
- `[Z-01]` Geänderte Zeile: Prüfliste, der alte Eintrag bleibt. jsonl, danach anderes Format: 409.
- `[Z-01]` Projektnummer in Zeile 1 ohne Firma, Firma in Zeile 5: beide übernommen, ein Projekt, zwei Verlaufseinträge.
- `[Z-01]` `[T-06]` Jeder Datensatz hat eine Herkunft und Protokolleinträge mit Kanal `import`, auch nach einer Entscheidung.
- `[Z-01]` `[P-08]` Wiedervorlage aus 2021: nach der Übernahme ist nichts überfällig.
- `[Z-02]` Name mit anderer Rechtsform: Prüfliste, keine zweite Firma, keine Zusammenlegung. Gleicher Name mit anderer PLZ und zwei gleichnamige Bestandsfirmen: Prüfliste.
- `[Z-02]` Eine Entscheidung löst alle Zeilen mit diesem Namen, gilt beim nächsten Lauf und für eine zweite Liste (im Test mit einem erfundenen Leser).
- `[Z-02]` Entscheidung zu einem Namen ohne PLZ gilt für denselben Namen mit PLZ, bei widersprechender PLZ kommt ein neuer Eintrag.
- `[Z-02]` Keine Zeile auf `pruefliste` ohne offenen Eintrag, auch wenn ein Dienst ablehnt oder der Verantwortliche fehlt.
- `[Z-02]` `[P-01]` Zwei Firmen zu einer Projektnummer: ein Eintrag, nach der Entscheidung ein Projekt mit zwei Beteiligten.
- `[Z-02]` Zwei Wörter ohne Rechtsform werden nicht automatisch als Firma angelegt.
- `[Z-02]` Verwerfen und wieder öffnen.
- `[R-02]` Ohne `firma.lesen_alle` 403 auf Läufe und Prüfliste. EK-Spalten fehlen ohne `preise.ek_sehen`.
- `[T-06]` Name aus `rohdaten` wird gefunden und geschwärzt, der Fingerabdruck bleibt, ein neuer Import legt nichts an.
- `[Z-04]` Drei Arten von Teilnehmern, Doppelte abgelehnt, Lead und Projekt verknüpft, Umwandlung übernimmt die Veranstaltung. `[R-02]` Verborgener Teilnehmer fehlt in Antwort und Fehlermeldung.

Testdateien enthalten nur erfundene Namen. Ein Lauf mit der echten jsonl geschieht nur lokal in einer eigenen Datenbank, im Bericht stehen nur Anzahlen.

### 16.9 Migration 0011 (Skizze) [Z-01] [Z-02] [Z-04]

```sql
-- Wiedererkennen einer Zeile, auch nach einer Schwärzung [Z-01] [T-06] (16.3)
ALTER TABLE import_zeile
  ADD COLUMN fingerabdruck char(64) NOT NULL,
  ADD COLUMN wartet_auf    bigint[] NOT NULL DEFAULT '{}';
CREATE INDEX import_zeile_fingerabdruck_idx ON import_zeile (fingerabdruck);

-- Entscheidung je Merkmal, gültig für alle Läufe und Listen [Z-02] (16.5)
ALTER TABLE pruefliste_eintrag
  ADD COLUMN schluessel   char(64),
  ADD COLUMN entscheidung jsonb;
CREATE UNIQUE INDEX pruefliste_schluessel_uk ON pruefliste_eintrag (schluessel) WHERE schluessel IS NOT NULL;

-- Firma ohne Person nur einmal je Veranstaltung; Mitarbeiter ohne Person und Firma [Z-04] (16.6)
CREATE UNIQUE INDEX veranstaltung_firma_uk ON veranstaltung_teilnehmer (veranstaltung_id, firma_id)
  WHERE firma_id IS NOT NULL AND person_id IS NULL;
ALTER TABLE veranstaltung_teilnehmer ADD CONSTRAINT veranstaltung_teilnehmer_art_ck
  CHECK (benutzer_id IS NULL OR (person_id IS NULL AND firma_id IS NULL));
```

- **Warum nötig:** Ohne Fingerabdruck und Schlüssel lassen sich „wiederholbar ohne Doppelanlage“ und „Entscheidung bleibt erhalten“ nicht sicher erfüllen, sobald Rohdaten geschwärzt wurden. Der dritte Teil verhindert doppelte Teilnehmer.
- Die Import-Tabellen wurden bisher von keinem Code benutzt. Enthält `import_zeile` wider Erwarten Zeilen, bricht die Migration ab, statt etwas zu erfinden.
- Der Pflicht-Test zur Trigger-Abdeckung (10.1) ist nicht betroffen, es gibt keine neue Tabelle.
- Downgrade entfernt Spalten, Indizes und CHECK. Entscheidungen gehen dabei verloren.

### 16.10 Umsetzung und Dateigrenzen

**Schritt 1, backend allein:** Migration 0011, Modelle (`modelle.py`), `probelauf_sitzung` in `db.py`, `verlauf_dienst.py` und `aufgaben_dienst.py` (ohne Commit, die Router nutzen sie, das Verhalten der API bleibt gleich), Router `veranstaltungen` und ein leerer Router `importe` in `main.py`.

**Schritt 2, parallel:**

| Agent | ändert |
|---|---|
| backend | `routers/veranstaltungen.py`, `schemas_veranstaltungen.py`, `routers/leads.py`, `routers/projekte.py`, `projekt_dienst.py`, `schemas_erfassung.py`, `schemas_projekte.py`, `dsgvo_dienst.py`, eigene Tests |
| import | `app/importe/`, `routers/importe.py`, `schemas_importe.py`, `tests/test_z01_*`, `tests/test_z02_*` |
| frontend | nur `frontend/`: Seiten Veranstaltungen und Import, Lead- und Projektformular, `de.json` |
| tester | nur `tests/abnahme/` und `docs/abnahme-block-z.md` |

Braucht import eine Änderung an einem Dienst, meldet er sie, und backend macht sie. Jeder Agent nutzt eine eigene Test-Datenbank.

**R-02-Querschnittsprüfung (14.7):** Sie wird rot, sobald die neuen Pfade in der OpenAPI stehen, bis der tester `veranstaltung_id`, `teilnehmer_id`, `import_id` und `eintrag_id` ergänzt. Das ist gewollt. Im zweiten Durchlauf bekommt die Prüferin zusätzlich `import.ausfuehren` und muss trotzdem 403 erhalten.
