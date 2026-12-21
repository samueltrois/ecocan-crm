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
| 8 | **Änderungsprotokoll per Datenbank-Trigger** (`protokoll_schreiben`). Die API setzt je Transaktion `SET LOCAL app.benutzer_id` und `app.kanal` (web, mcp, job, import) | Lückenlos, auch für Import und Worker | T-06 |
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
| **Outlook / Microsoft Graph** | K-14, P-15, A-07, A-08 | `mails_abgleichen(benutzer, delta) -> [Mail]`, `mail_senden(nachricht)`, `kalender_abgleichen(benutzer, delta) -> [Termin]`, `termin_schreiben(aufgabe)` | `M365_ADAPTER=test\|graph`, `M365_TENANT_ID`, `M365_CLIENT_ID`, `M365_CLIENT_SECRET`, `M365_MAIL_UMFANG=crm\|alle_bekannten` | JSON-Postfach und -Kalender mit Beispiel-Mails (Absender aus Beispielfirmen) |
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
| E-Mail-Umfang (alle oder nur aus dem System) | K-14 | `email_nachricht.herkunft` (`crm` / `outlook_sync`) und die Variable `M365_MAIL_UMFANG`. Gespeichert wird in beiden Fällen gleich |
| Telefonanlage | K-17 | Allgemeines Ereignis-Endpunkt-Format plus Tabelle `anruf.anlage_ref`. Für eine konkrete Anlage kommt nur ein Adapter dazu |
| Website-System | K-20 | Endpunkt mit konfigurierbarer Feldzuordnung, Originaldaten in `lead.rohdaten`. Falls die Website nur Mails schickt, liest ein Mail-Adapter sie in denselben Endpunkt ein |
| KI-Dienst (Ollama oder Claude API) | A-06, K-15, W-05, P-19, K-21 | Nur der Adapter wechselt. Ergebnisse landen in vorhandenen Feldern (`ki_zusammenfassung`, `ki_wahrscheinlichkeit_pct`, `bericht.ki_hinweise`, `freigabe.daten`) |

---

## 3. Datenmodell

Konventionen: Primärschlüssel `id bigint identity`. `erstellt_am`, `geaendert_am` und `geaendert_von` werden per Trigger gesetzt. `zusatzfelder jsonb` enthält benutzerdefinierte Felder (R-03). Alle Fach-Tabellen haben den Protokoll-Trigger (T-06).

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
- Listen und Startwerte: `firmentyp` (kunde, interessent, lieferant, partner_planer, partner_architekt, partner_elektriker), `kundenstatus` (angebot, chance, interesse, kontakt_halten, kein_bedarf), `klassifizierung` (a, b, c), `lead_quelle` (messe, website, planer, telefonakquise, partner, **kundentipp** für K-21), `projektrolle` (auftraggeber, architekt, planer, elektriker, lieferant – erweiterbar), `projektphase` (die 8 Phasen aus P-03), `vertriebsweg` (direkt, elektriker), `verlustgrund`, `mitbewerber`, `verlaufsart`, `dokumentkategorie`, `foerderprogramm`, `veranstaltungsart`
- Ein Trigger (`auswahl_pruefen`) stellt sicher, dass jede FK-Spalte auf einen Wert der richtigen Liste zeigt

**feld_definition** – [R-03]
- `id` PK · `objekt` (firma, person, beschaeftigung, projekt, angebot, bestellung, lead) · `code` · UK (`objekt`, `code`) · `bezeichnung` · `uebersetzungen` · `datentyp` (text, zahl, datum, ja_nein, auswahl, mehrfachauswahl) · `auswahlliste` FK · `pflicht` · `aktiv` · `sortierung` · `erstellt_von`
- Die Werte stehen in `<objekt>.zusatzfelder[code]`. Die API prüft Typ und Pflicht

**einstellung** – [A-03] [P-08] [P-09] [P-16] [P-18] [A-08] [T-06]
- `schluessel` PK · `wert` jsonb (NULL = noch nicht festgelegt) · `beschreibung` · `kennungen`
- Schlüssel: `mindestmarge_pct`, `ampel_rot_ab_ueberfaellig`, `wiedervorlage_warnung_tage`, `co2_faktor_g_kwh_standard`, `nachfass_tage`, `garantie_monate_standard`, `backup_aufbewahrung_tage`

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
| `nummer` text | **UK**, Pflicht (Liste 1: 3-stellige Nummern, „PN380“) | Z-01 |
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
**anruf** – [K-17]: `anlage_ref` UK, `richtung`, `rufnummer`, `benutzer_id`, `beginn`, `dauer_sekunden`, `erkannt_firma_id`, `erkannt_person_id`
**Sicht v_telefonverzeichnis** – [K-17]: alle Nummern aus `firma`, `beschaeftigung`, `person`
**mailing**, **mailing_empfaenger** – [K-19]: gespeicherter Zielgruppenfilter, Empfänger je Person (UK je Mailing). Ohne `werbung_erlaubt` bzw. nach Widerspruch → `ausgeschlossen`

**verlaufseintrag** – [K-07] [K-10] [K-14] [K-15] [K-17] [K-21] [Z-01]
- `firma_id` und/oder `projekt_id` (mindestens eines) · `person_id` · `art_id` (`verlaufsart`: notiz, telefon, email, besuch, sprachnotiz, import) · `zeitpunkt` · `betreff`, `text` (K-10), `ki_zusammenfassung` (K-15) · `quelle` (manuell, import, outlook, telefonanlage, website, sprachnotiz, mcp) · `email_nachricht_id`, `anruf_id` · `erfasst_von` (Kürzel → benutzer)
- UK (`email_nachricht_id`, `firma_id`): dieselbe Mail nur einmal je Firma

**aufgabe** – [P-14] [P-15] [Z-01]: `art` (aufgabe/termin), `titel`, `faellig_am` oder `beginn`/`ende`, `verantwortlich_id`, `firma_id` und/oder `projekt_id`, `person_id`, `erledigt_am`, `outlook_event_id` UK, `outlook_aenderung`, `outlook_sync_am`

**lead** – [K-12] [K-20] [K-21] [W-04] [Z-04] [T-08]: Eingang (`kanal`: website, mcp, sprachnotiz, manuell, veranstaltung), `quelle_id` (`lead_quelle`), `tippgeber_firma_id`, `tippgeber_person_id`, `veranstaltung_id`, Rohangaben (`firmenname`, `kontaktname`, `email`, `telefon`, `nachricht`, `rohdaten`), nach Bearbeitung `firma_id`/`projekt_id`, `status` (neu, in_bearbeitung, umgewandelt, verworfen). Bei der Umwandlung prüft die API K-02/K-03 und verlangt bei neuer Firma die Freigabe nach K-04

**veranstaltung**, **veranstaltung_teilnehmer** – [Z-04]: Messe/Veranstaltung mit Datum und Ort, Teilnehmer = Person, Firma oder eigener Mitarbeiter

#### Entwürfe und Freigaben

**erfassung_entwurf** – [T-08] [K-21] [K-15]
- `benutzer_id` · `kanal` (mcp, app_sprachnotiz) · `werkzeug` · `eingabe_text` (Transkript; Audio wird nicht gespeichert) · `erkannt_firma_id` · `zusammenfassung` (wird vorgelesen) · `aktionen` jsonb (Liste geplanter Schritte, z. B. `notiz`, `person_vorschlag`, `person_aenderung_vorschlag`, `lead`, `naechster_kontakt`) · `status` (entwurf, bestaetigt, verworfen, ausgefuehrt, fehler, abgelaufen) · `ablauf_am` (30 min) · `bestaetigt_am` · `ergebnis`

**freigabe** – [K-04] [K-16] [K-21] [A-03] [A-06]
- `typ` (firma_anlage, person_anlage, person_aenderung, mindestmarge, ki_angebot) · `status` (offen, freigegeben, abgelehnt, zurueckgezogen) · `erforderliches_recht` FK recht · `daten` jsonb (Vorschlag) · `bezug_tabelle`/`bezug_id` (z. B. Angebot) · `ergebnis_tabelle`/`ergebnis_id` (angelegter Datensatz) · `entwurf_id` · `beantragt_von`/`_am` · `entschieden_von`/`_am` (Pflicht bei freigegeben/abgelehnt) · `kommentar`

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

**aenderungsprotokoll** – [T-06]: `zeitpunkt`, `benutzer_id`, `kanal`, `tabelle`, `datensatz_id`, `aktion`, `alt`/`neu` jsonb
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
| felder.verwalten (R-03) | offen | offen | offen | offen |

### 4.2 Freigabe-Workflows

| Workflow | Auslöser | Ablage | Wer entscheidet | Ergebnis |
|---|---|---|---|---|
| **Firmenvorschlag** (K-04) | Person ohne `firma.anlegen` legt eine Firma an, oder Lead-Umwandlung, oder K-16-Recherche | `freigabe` typ `firma_anlage`, `daten` = Firmendaten inkl. VIES-Ergebnis | Recht `firma.anlegen` | Freigabe legt `firma` an (mit Prüfung K-02/K-03), `ergebnis_id` gesetzt, Benachrichtigung an den Antragsteller |
| **Mindestmarge** (A-03) | Angebot soll versendet/exportiert werden, Marge < `mindestmarge_pct` | `freigabe` typ `mindestmarge`, Bezug `angebot` | Recht `angebot.marge_freigeben` (GF) | `angebot.status` freigegeben; ohne Freigabe sperrt die API Versand und Export |
| **Vorschläge aus Sprachnotiz** (K-21) | bestätigter `erfassung_entwurf` mit neuem oder geändertem Ansprechpartner | `freigabe` typ `person_anlage` / `person_aenderung`, `entwurf_id` gesetzt | Recht `person.freigeben` | `person` + `beschaeftigung` angelegt bzw. geändert |
| **KI-Angebot aus PDF** (A-06) | Lieferanten-PDF hochgeladen und ausgelesen | `freigabe` typ `ki_angebot`, `daten` = Positionen mit Faktor | Recht `angebot.bearbeiten` | Positionen werden ins Angebot übernommen |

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
| Konzern | Gesellschaften, Konzernumsatz | K-06, W-02 |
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
| **K-06** | konzern, firma.konzern_id | /konzerne, /auswertungen/umsatz-marge?gruppe=konzern | Konzern | – |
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
| **K-17** | anruf, v_telefonverzeichnis, benutzer.nebenstelle, verlaufseintrag.anruf_id | /integrationen/telefon/ereignis, /telefon/erkennen, /telefon/waehlen | Anruf-Hinweis, Telefonnotiz, Klick zum Wählen | Telefon-Adapter |
| **K-18** | firma.geo_*, firma.besuchsintervall_tage, firma.aktiv, tour, tour_stopp | /karte/firmen, /touren | Karte & Tour | Geocoding |
| **K-19** | mailing, mailing_empfaenger, person.werbung_*, textvorlage | /mailings, /abmelden/{token} | Mailings | Mailing-Versand |
| **K-20** | lead (kanal website, rohdaten) | POST /integrationen/website/anfrage | Leads-Eingang | – |
| **K-21** | erfassung_entwurf, freigabe (person_*), lead (kundentipp, tippgeber_*), verlaufseintrag, firma.naechster_kontakt | /sprachnotizen, /entwuerfe/{id}/bestaetigen, MCP besuch_erfassen | Knopf „Sprachnotiz“ | MCP-Server, KI-Adapter |
| **P-01** | projekt_beteiligung, auswahlwert (projektrolle, erweiterbar) | PUT /projekte/{id}/beteiligte, /auswahllisten | Projekt-Detail | – |
| **P-02** | v_firma_projekte | GET /firmen/{id}/projekte | Firma-Detail Projekte | – |
| **P-03** | projekt.phase_id, auswahlwert (projektphase) | PATCH /projekte/{id} | Pipeline (Kanban) | – |
| **P-04** | projekt.vertriebsweg_id, projekt_beteiligung.ist_rechnungsempfaenger | /projekte | Projekt-Detail | – |
| **P-05** | projekt.budgetpreis, wahrscheinlichkeit_pct, marge_pct, vergabemonat, umsetzung_von/bis | /projekte | Projekt-Detail | – |
| **P-06** | v_projekt_forecast (gewichteter_umsatz, erwartete_marge) | GET /projekte/{id}, /auswertungen/forecast | Projekt-Detail, Dashboard | – |
| **P-07** | projekt.verlustgrund_id, mitbewerber_id, vergabepreis, Trigger | PATCH /projekte/{id} | Projekt-Detail | – |
| **P-08** | projekt.wiedervorlage_am, verantwortlich_id, Trigger, v_wiedervorlage, benachrichtigung | GET /wiedervorlagen | Meine Wiedervorlagen | täglicher Warn-Job |
| **P-09** | v_pipeline_ampel, einstellung ampel_rot_ab_ueberfaellig | GET /auswertungen/pipeline-ampel | Dashboard | – |
| **P-10** | rechnung, v_nachkalkulation, v_nachkalkulation_verkaeufer | GET /projekte/{id}/nachkalkulation, /rechnungen | Projekt-Detail | – |
| **P-11** | projekt_provision (Summe 100 %, Constraint-Trigger) | PUT /projekte/{id}/provisionen | Projekt-Detail | – |
| **P-12** | ausschreibung, benachrichtigung | /ausschreibungen | Projekt-Detail | Fristen-Job |
| **P-13** | dokument.projekt_id, auswahlwert (dokumentkategorie) | /dokumente | Projekt-Detail Dokumente | Backup Volume |
| **P-14** | aufgabe | /aufgaben | Meine Aufgaben, Firma/Projekt | – |
| **P-15** | aufgabe.outlook_*, benutzer_verbindung | /integrationen/outlook/verbinden | Meine Aufgaben | Kalender-Abgleich |
| **P-16** | projekt.verbrauch_*, einsparung_* (generiert), als_referenz_freigegeben | GET /referenzliste | Projekt-Detail, Auswertungen | – |
| **P-17** | foerderung | /foerderungen | Projekt-Detail | Fristen-Job |
| **P-18** | lieferung.garantie_bis, reklamation | /reklamationen, /bestellungen/{id}/lieferungen | Projekt-Detail | Garantie-Job |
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
| T-06 | `scripts/backup.sh` + Worker, `aenderungsprotokoll`, `loeschregel`, `dsgvo_vorgang`, Auskunft/Löschung je Person |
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

Technischer Prüfpunkt für Phase 3 (keine Frage an Samuel): Die Anmeldung der Claude-Apps an entfernten MCP-Servern per OAuth wird vor dem Bau gegen die aktuelle Dokumentation geprüft.
