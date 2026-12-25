# API-Vertrag Phase 3 (Anmeldung, Benutzer, Rechte)

Basis: `/api/v1`. Maßgeblich ist die OpenAPI unter `/api/v1/openapi.json` [T-05].
Fehler immer als `{"code": str, "meldung": str (deutsch), "details": any|null}`.

## Abweichungen und Präzisierungen gegenüber dem Auftrag

Der vereinbarte Vertrag gilt unverändert. Präzisierungen, die sich aus `schema.sql` ergeben:

- `BenutzerIch.name` ist berechnet: `vorname + " " + nachname` (Tabelle `benutzer` hat kein Feld `name`).
- `login` ist **E-Mail** (enthält `@`, Groß-/Kleinschreibung egal) **oder Kürzel** (`benutzer.kuerzel`,
  wird in Großbuchstaben verglichen, z. B. `adm` = `ADM`).
- `email` kann `null` sein (Benutzer ohne E-Mail, z. B. Kürzel aus dem Import).

## Anmeldung [R-01] [T-05] [T-08]

| Methode | Pfad | Anmeldung | Antwort |
|---|---|---|---|
| POST | `/auth/anmelden` | nein | 200 `{"benutzer": BenutzerIch}` + Cookie `ecocan_sitzung` (httpOnly, SameSite=Lax, Path=/, 12 h); 401 `anmeldung_fehlgeschlagen`; 422 `validierung` |
| POST | `/auth/abmelden` | nein (Cookie optional) | 204, Cookie gelöscht, Sitzung serverseitig widerrufen |
| GET | `/auth/ich` | ja | 200 `BenutzerIch`; 401 `nicht_angemeldet` |
| POST | `/auth/token` | ja | 201 `TokenAntwort` |
| GET | `/auth/token` | ja | 200 `[TokenInfo]` (eigene API-/MCP-Token, ohne Klartext) |
| DELETE | `/auth/token/{id}` | ja | 204 (widerrufen); 404 |
| GET | `/gesundheit` | nein | 200 `{"status":"ok","datenbank":"ok"}`; 503 `{"status":"fehler","datenbank":"fehler"}` |

Anmeldung erfolgt per Cookie **oder** `Authorization: Bearer <token>` (nur Token der Art `api`/`mcp`).

```jsonc
// AnmeldenEingabe
{"login": "admin@ecocan.example", "passwort": "…"}

// BenutzerIch
{"id": 1, "name": "Ada Administra", "kuerzel": "ADM", "email": "admin@ecocan.example",
 "rollenvorlage": {"code": "geschaeftsfuehrung", "bezeichnung": "Geschäftsführung"},
 "rechte": ["angebot.bearbeiten", "benutzer.verwalten", "…"]}   // sortiert, aus v_benutzer_recht

// TokenEingabe (alle Felder optional)
{"name": "Claude Desktop", "art": "api" | "mcp", "gueltig_tage": 90}   // 1–365

// TokenAntwort – token wird nur hier einmal im Klartext geliefert
{"id": 3, "name": "Claude Desktop", "art": "mcp", "gueltig_bis": "2027-03-21T…Z", "token": "…"}

// TokenInfo
{"id": 3, "name": "…", "art": "mcp", "erstellt_am": "…", "gueltig_bis": "…",
 "zuletzt_genutzt_am": "…"|null, "widerrufen_am": null}
```

## Benutzer und Rechte [R-01] [R-02] [R-03]

Alle Endpunkte verlangen das Recht `benutzer.verwalten` (sonst 403 `keine_berechtigung`,
`details: {"recht": "benutzer.verwalten"}`; ohne Anmeldung 401).

| Methode | Pfad | Body | Antwort |
|---|---|---|---|
| GET | `/benutzer` | – | 200 `[BenutzerAusgabe]` |
| GET | `/benutzer/{id}` | – | 200 `BenutzerAusgabe`; 404 |
| POST | `/benutzer` | `BenutzerNeu` | 201 `BenutzerAusgabe`; 409 `kuerzel_vergeben` / `email_vergeben`; 422 `rollenvorlage_unbekannt` / `team_unbekannt` / `validierung` |
| PATCH | `/benutzer/{id}` | `BenutzerAenderung` (nur gesendete Felder) | 200 `BenutzerAusgabe`; 404; 409 (auch `selbst_deaktivieren`) |
| PUT | `/benutzer/{id}/rechte` | `{"abweichungen": [{"recht_code": str, "erlaubt": bool}]}` | 200 `BenutzerAusgabe`; 422 `recht_unbekannt` / `recht_doppelt` |
| GET | `/rollenvorlagen` | – | 200 `[{"id","code","bezeichnung","rechte":[str]}]` |
| GET | `/rechte` | – | 200 `[{"code","bezeichnung","kennungen"}]` |

`PUT /benutzer/{id}/rechte` **ersetzt** alle Abweichungen der Person von ihrer Rollenvorlage:
`erlaubt: false` entzieht ein Recht der Vorlage (R-02: `preise.ek_sehen`, `firma.lesen_alle`),
`erlaubt: true` gibt ein zusätzliches Recht (R-03: `felder.verwalten`). Leere Liste = genau die Vorlage.

```jsonc
// BenutzerAusgabe
{"id": 2, "kuerzel": "TVK", "vorname": "Viktor", "nachname": "Probst", "name": "Viktor Probst",
 "email": "verkauf.test@ecocan.example",
 "rollenvorlage": {"code": "verkauf", "bezeichnung": "Verkauf"},
 "team_id": null, "ist_verkaeufer": true, "nebenstelle": null, "sprache": "de", "aktiv": true,
 "hat_login": true,
 "abweichungen": [{"recht_code": "preise.ek_sehen", "erlaubt": false}],
 "rechte": ["angebot.bearbeiten", "…"]}

// BenutzerNeu
{"kuerzel": "NV",              // 1–6 Buchstaben, wird groß gespeichert
 "vorname": "…", "nachname": "…",
 "email": "…"|null,            // wird klein gespeichert
 "passwort": "…"|null,         // mind. 8 Zeichen; null = kein Login
 "rollenvorlage": "verkauf",   // Code
 "team_id": null, "ist_verkaeufer": false, "nebenstelle": null, "sprache": "de"|"it", "aktiv": true}

// BenutzerAenderung: dieselben Felder, alle optional. "passwort": null entfernt den Login.
```

Rollenvorlagen-Codes: `geschaeftsfuehrung`, `verkauf`, `innendienst`, `externe_akquise`.

## Fehlercodes (Auswahl)

| HTTP | code |
|---|---|
| 401 | `nicht_angemeldet`, `anmeldung_fehlgeschlagen` |
| 403 | `keine_berechtigung` |
| 404 | `nicht_gefunden` |
| 405 | `methode_nicht_erlaubt` |
| 409 | `konflikt`, `kuerzel_vergeben`, `email_vergeben`, `selbst_deaktivieren` |
| 422 | `validierung` (details = Liste `{"feld","fehler","hinweis"}`), `rollenvorlage_unbekannt`, `team_unbekannt`, `recht_unbekannt`, `recht_doppelt` |
| 500 | `serverfehler` |

---

# Block K, Scheibe A: Firmen, Dublettenschutz, Freigaben [K-01] [K-02] [K-03] [K-04] [K-08] [K-11] [K-12] [R-02]

## Allgemein

- **Auswahlwerte werden als Code übergeben** (z. B. `"status": "angebot"`), nicht als ID. Antworten
  liefern `{"code", "bezeichnung"}`. Unbekannter/inaktiver Code → 422 `auswahlwert_unbekannt`,
  `details: {"feld", "liste", "wert"}`.
- **Listen mit Seitenblättern** (`?seite=1&pro_seite=50`, max. 200) antworten immer mit
  `{"eintraege": [...], "gesamt": int, "seite": int, "pro_seite": int}`.
- **R-02:** Ohne `firma.lesen_alle` sieht eine Person nur Firmen mit `betreuer_id` = sie selbst oder
  Firmen, die an einem Projekt beteiligt sind, für das sie verantwortlich ist oder eine Provision hat.
  Nicht sichtbare Firmen ergeben **404** (nicht 403). Gilt für Liste, Detail und Änderung.
  Ausnahme: Dublettenprüfungen (K-02, K-03) laufen über alle Firmen; nicht sichtbare Treffer kommen
  ohne `id` (`"id": null, "sichtbar": false`), nur mit Name, PLZ, Ort.

## Auswahllisten [R-03] [T-04]

| Methode | Pfad | Anmeldung | Antwort |
|---|---|---|---|
| GET | `/auswahllisten?nur_aktive=true` | ja | 200 `[{"code","bezeichnung","erweiterbar","system","werte":[{"id","code","bezeichnung","uebersetzungen","sortierung","aktiv","system","merkmale"}]}]` |

Werte je Liste nach `sortierung`. Listen u. a.: `firmentyp` (K-01), `kundenstatus` (K-08, Reihenfolge =
„Heute anrufen“, Angebote zuerst), `klassifizierung` (K-11: a, b, c), `lead_quelle` (K-12), `verlaufsart`
(K-10), `dokumentkategorie` (K-13).

## Firmen

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/firmen` | angemeldet, R-02 | 200 `Seite[FirmaAusgabe]` |
| GET | `/firmen/aehnliche?name=…&ausser_id=` | angemeldet | 200 `{"suchbegriff_normalisiert": str, "treffer": [AehnlicheFirma]}` |
| POST | `/firmen` | `firma.anlegen` | 201 `FirmaAusgabe`; 403; 409 `dublette_uid` / `dublette_firmenbuchnummer` / `dublette_gemeinde` / `aehnliche_firmen`; 422 |
| GET | `/firmen/{id}` | angemeldet, R-02 | 200 `FirmaAusgabe`; 404 |
| PATCH | `/firmen/{id}` | `firma.bearbeiten`, R-02 | 200 `FirmaAusgabe`; 403; 404; 409 `dublette_*`; 422 |

**Filter `GET /firmen`:** `suche` (Teil des Namens, auch ohne Rechtsform, oder UID/Firmenbuchnummer),
`typ`, `status`, `klassifizierung`, `lead_quelle` (Codes), `konzern_id`, `betreuer_id`, `aktiv`,
`ist_gemeinde`, `sortierung` = `name` (Standard) | `naechster_kontakt` | `geaendert_am` | `erstellt_am`,
jeweils mit `-` davor absteigend.

```jsonc
// FirmaNeu (POST /firmen und POST /firmenvorschlaege)
{"name": "Muster Licht GmbH",                 // Pflicht
 "status": "interesse",                       // Pflicht [K-08], Liste kundenstatus
 "naechster_kontakt": "2027-01-15",           // Pflicht [K-08]
 "typen": ["kunde", "lieferant"],             // [K-01] mehrere, Liste firmentyp (optional, Standard [])
 "klassifizierung": "a"|null,                 // [K-11]
 "lead_quelle": "messe"|null,                 // [K-12]
 "uid": "ATU 123 45678"|null,                 // [K-02] wird zu "ATU12345678"; Format ^[A-Z]{2}[A-Z0-9]{2,13}$ sonst 422 uid_ungueltig
 "firmenbuchnummer": "FN 123456 a"|null,      // [K-02] wird zu "123456A"; sonst 422 firmenbuchnummer_ungueltig
 "ist_gemeinde": false,                       // [K-02] Gemeinde ohne Nummer: Name (normalisiert) + PLZ eindeutig
 "konzern_id": null, "betreuer_id": null, "tippgeber_firma_id": null, "tippgeber_person_id": null,
 "strasse": null, "plz": null, "ort": null, "land": "AT",
 "telefon": "+43123456789"|null,              // E.164
 "email": null, "website": null, "geo_breite": null, "geo_laenge": null,   // geo nur paarweise
 "besuchsintervall_tage": null, "aktiv": true,
 "aehnliche_bestaetigt": false}               // [K-03] true = trotz ähnlicher Firmen anlegen

// FirmaAenderung (PATCH): dieselben Felder, alle optional; "typen" ersetzt alle Typen.
// name, status, naechster_kontakt, ist_gemeinde, land, aktiv, typen dürfen nicht null sein (422).

// FirmaAusgabe
{"id": 1, "name": "Muster Licht GmbH", "name_normalisiert": "muster licht", "ist_gemeinde": false,
 "uid": "ATU12345678", "firmenbuchnummer": "123456A",
 "konzern": {"id": 2, "name": "…"}|null,
 "strasse": …, "plz": …, "ort": …, "land": "AT", "telefon": …, "email": …, "website": …,
 "geo_breite": null, "geo_laenge": null,
 "status": {"code": "interesse", "bezeichnung": "Interesse"}, "naechster_kontakt": "2027-01-15",
 "klassifizierung": {"code": "a", "bezeichnung": "A"}|null, "lead_quelle": {…}|null,
 "typen": [{"code": "kunde", "bezeichnung": "Kunde"}],
 "tippgeber_firma_id": null, "tippgeber_person_id": null,
 "betreuer": {"id": 3, "kuerzel": "TVK", "name": "Viktor Probst"}|null,
 "besuchsintervall_tage": null, "aktiv": true,
 "aehnliche_bestaetigt_von": 4|null, "aehnliche_bestaetigt_am": "…"|null,   // [K-03] Nachweis
 "zusatzfelder": {}, "erstellt_am": "…", "erstellt_von": 4, "geaendert_am": "…"}

// AehnlicheFirma (in /firmen/aehnliche und in details.treffer der 409-Antworten)
{"id": 1|null, "name": "…", "plz": …, "ort": …, "aehnlichkeit": 0.0–1.0, "sichtbar": true}
```

**Ablauf „Firma anlegen“ (K-02/K-03):**
1. Beim Tippen `GET /firmen/aehnliche?name=` (Vergleich ohne GmbH, AG, KG …; ab 2 Zeichen nach
   Normalisierung, sonst leere Liste; Schwelle `AEHNLICHKEIT_SCHWELLE`, Standard 0,4).
2. `POST /firmen`. Reihenfolge der Prüfungen:
   - **409 `dublette_uid` / `dublette_firmenbuchnummer` / `dublette_gemeinde`** = harte Sperre,
     `aehnliche_bestaetigt` hilft nicht. `details: {"feld", "wert", "treffer": [AehnlicheFirma]}`.
   - **409 `aehnliche_firmen`** = weiche Sperre, `details: {"treffer": [...]}`. Nach Bestätigung durch
     den Nutzer dieselbe Anfrage mit `"aehnliche_bestaetigt": true` erneut senden. Die Firma speichert
     dann `aehnliche_bestaetigt_von/_am`. Ohne Treffer bleiben diese Felder leer.
3. Fehlt `firma.anlegen` (Verkauf, Externe Akquise, auch Geschäftsführung laut Rollenvorlage):
   403 `keine_berechtigung` → stattdessen `POST /firmenvorschlaege`.

`PATCH` prüft nur K-02 erneut (doppelte Nummer, Gemeinde Name+PLZ), nicht K-03.

## Firmenvorschläge und Freigaben [K-04]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/firmenvorschlaege` | `firma.vorschlagen` | 201 `FreigabeAusgabe`; 403; 409 `dublette_*` / `aehnliche_firmen` / `vorschlag_vorhanden`; 422 |
| GET | `/freigaben?status=offen&typ=firma_anlage&seite=&pro_seite=` | angemeldet | 200 `Seite[FreigabeAusgabe]` (älteste zuerst) |
| GET | `/freigaben/{id}` | angemeldet | 200 `FreigabeAusgabe`; 404 |
| POST | `/freigaben/{id}/entscheiden` | Recht aus `erforderliches_recht` | 200 `FreigabeAusgabe`; 403; 404; 409 `freigabe_entschieden` / `dublette_*` / `aehnliche_firmen`; 422 `vorschlag_ungueltig` / `freigabetyp_nicht_unterstuetzt` |

- Body von `POST /firmenvorschlaege` = `FirmaNeu`. Schon beim Einreichen gelten K-02 (hart) und K-03
  (mit `aehnliche_bestaetigt`). Liegt für dieselbe Firma (gleicher normalisierter Name, UID oder
  Firmenbuchnummer) schon ein offener Vorschlag vor: 409 `vorschlag_vorhanden`, `details.freigabe_id`.
- Sichtbar sind Freigaben, die man entscheiden darf (`erforderliches_recht`) oder selbst beantragt hat.
  Fremde → 404.
- Entscheidung: `{"entscheidung": "freigeben"|"ablehnen", "kommentar": str|null, "aehnliche_bestaetigt": bool}`.
  Beim Freigeben wird die Firma mit **denselben Prüfungen wie `POST /firmen`** angelegt (K-02 hart,
  K-03 verlangt `aehnliche_bestaetigt: true` der entscheidenden Person). Schlägt eine Prüfung fehl,
  bleibt die Freigabe `offen`. `erstellt_von` der Firma = entscheidende Person.
- Benachrichtigungen (Tabelle `benachrichtigung`): beim Einreichen an alle aktiven Personen mit
  `firma.anlegen` (`art = freigabe_offen`), nach der Entscheidung an den Antragsteller
  (`art = freigabe_entschieden`). Ein Endpunkt zum Lesen folgt.
- `person_anlage` und `person_aenderung` (K-21) lassen sich freigeben, siehe Scheibe C. Andere Typen
  (`mindestmarge`, `ki_angebot`) lassen sich ablehnen; Freigeben folgt mit A-03/A-06 (bis dahin 422
  `freigabetyp_nicht_unterstuetzt`).

```jsonc
// FreigabeAusgabe
{"id": 1, "typ": "firma_anlage", "status": "offen"|"freigegeben"|"abgelehnt"|"zurueckgezogen",
 "erforderliches_recht": "firma.anlegen",
 "daten": { /* FirmaNeu, uid/firmenbuchnummer bereits normalisiert */ },
 "bezug_tabelle": null, "bezug_id": null,
 "ergebnis_tabelle": "firma"|null, "ergebnis_id": 7|null,
 "beantragt_von": {"id": 2, "kuerzel": "TVK", "name": "Viktor Probst"}, "beantragt_am": "…",
 "entschieden_von": {…}|null, "entschieden_am": "…"|null, "kommentar": null}
```

## Neue Fehlercodes (Scheibe A)

| HTTP | code |
|---|---|
| 404 | `nicht_gefunden` (auch: Firma nach R-02 nicht sichtbar) |
| 409 | `dublette_uid`, `dublette_firmenbuchnummer`, `dublette_gemeinde`, `aehnliche_firmen`, `vorschlag_vorhanden`, `freigabe_entschieden` |
| 422 | `auswahlwert_unbekannt`, `uid_ungueltig`, `firmenbuchnummer_ungueltig`, `konzern_unbekannt`, `benutzer_unbekannt`, `firma_unbekannt`, `person_unbekannt`, `vorschlag_ungueltig`, `freigabetyp_nicht_unterstuetzt` |

---

# Block K, Scheibe B: Personen, Konzerne, Verlauf, Heute anrufen, Dokumente [K-05] [K-06] [K-07] [K-09] [K-10] [K-13]

Schreibende Endpunkte dieser Scheibe verlangen `firma.bearbeiten` (Rollenvorlagen GF, Verkauf,
Innendienst; **nicht** Externe Akquise), sonst 403 `keine_berechtigung`. Lesen darf jede angemeldete
Person im Rahmen von R-02. Nicht sichtbare Firmen, Personen, Einträge oder Dokumente → 404.

## Personen und Ansprechpartner [K-05] [K-07]

Ein Mensch = eine `person`. Firmenbezogene Daten stehen in der **Beschäftigung** (Ansprechpartner bei
einer Firma, `bis = null` = aktuell). Eine Person kann gleichzeitig bei mehreren Firmen tätig sein.

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/firmen/{id}/ansprechpartner?ehemalige=false` | angemeldet, R-02 | 200 `[AnsprechpartnerAusgabe]` (Hauptkontakt zuerst, dann Nachname; `ehemalige=true` zeigt beendete zusätzlich, am Ende); 404 |
| GET | `/personen?suche=&firma_id=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[PersonAusgabe]` |
| POST | `/personen` | `firma.bearbeiten` | 201 `PersonAusgabe`; 404 (Firma nicht sichtbar); 409 `beschaeftigung_vorhanden`; 422 |
| GET | `/personen/{id}` | angemeldet, R-02 | 200 `PersonAusgabe`; 404 |
| PATCH | `/personen/{id}` | `firma.bearbeiten` | 200 `PersonAusgabe`; 404; 422 (unbekannte Felder: `extra_forbidden`) |
| DELETE | `/personen/{id}` | `firma.bearbeiten` | 204; 409 `person_in_verwendung` (z. B. Verlauf vorhanden). Nur für versehentlich angelegte Personen; DSGVO-Löschung folgt mit T-06 |
| POST | `/personen/{id}/beschaeftigungen` | `firma.bearbeiten` | 201 `BeschaeftigungAusgabe`; 404; 409 `beschaeftigung_vorhanden` (bei dieser Firma schon aktuell) |
| PATCH | `/beschaeftigungen/{id}` | `firma.bearbeiten` | 200 `BeschaeftigungAusgabe`; 404; 409; 422 `zeitraum_ungueltig` (bis < von) |
| POST | `/personen/{id}/firmenwechsel` | `firma.bearbeiten` | 200 `PersonAusgabe`; 404; 409 `beschaeftigung_vorhanden`; 422 `keine_aktuelle_beschaeftigung` / `beschaeftigung_angeben` / `gleiche_firma` / `zeitraum_ungueltig` |

```jsonc
// PersonNeu
{"anrede": "Frau"|null, "titel": "Dr."|null, "vorname": "Anna"|null, "nachname": "Beispiel",   // nachname Pflicht
 "mobil": "+436641234567"|null,          // E.164, gehört zur Person (wandert bei K-07 mit)
 "notiz": null,                          // nur geschäftlich Relevantes
 "beschaeftigung": {"firma_id": 5, "funktion": "Einkauf", "abteilung": null,      // optional
                    "telefon": "+43…"|null, "email": null, "ist_hauptkontakt": false, "von": null}}

// PersonAenderung: anrede, titel, vorname, nachname, mobil, notiz (alle optional)

// PersonAusgabe
{"id": 1, "anrede": …, "titel": …, "vorname": …, "nachname": …, "name": "Dr. Anna Beispiel",
 "mobil": …, "notiz": …, "werbung_erlaubt": false, "anonymisiert_am": null,
 "beschaeftigungen": [BeschaeftigungAusgabe],      // aktuelle zuerst; nur bei sichtbaren Firmen
 "erstellt_am": "…", "geaendert_am": "…"}

// BeschaeftigungAusgabe
{"id": 7, "person_id": 1, "firma": {"id": 5, "name": "…"}, "funktion": …, "abteilung": …,
 "telefon": …, "email": …, "ist_hauptkontakt": false, "von": "2026-01-01"|null, "bis": null, "aktuell": true}

// BeschaeftigungAenderung: funktion, abteilung, telefon, email, ist_hauptkontakt, von, bis (bis setzen = beenden)

// AnsprechpartnerAusgabe
{"beschaeftigung_id": 7, "person": {"id": 1, "name": "Dr. Anna Beispiel"},
 "anrede", "titel", "vorname", "nachname", "mobil",
 "funktion", "abteilung", "telefon", "email", "ist_hauptkontakt", "von", "bis", "aktuell"}

// FirmenwechselEingabe [K-07]
{"neue_firma_id": 9,
 "beschaeftigung_id": 7|null,   // welche endet; nur nötig, wenn mehrere aktuell sind
 "datum": "2027-02-01"|null,    // Standard heute: alte bis = datum, neue von = datum
 "funktion": …, "abteilung": …, "telefon": …, "email": …, "ist_hauptkontakt": …}   // für die neue Beschäftigung
```

Firmenwechsel: dieselbe Person (keine Kopie), alte Beschäftigung bekommt `bis`, neue entsteht bei der
neuen Firma. **Verlaufseinträge behalten ihre `firma_id`** und erscheinen weiter unter
`/firmen/{alt}/verlauf`.

## Konzerne [K-06]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/konzerne?suche=&seite=&pro_seite=` | angemeldet | 200 `Seite[KonzernAusgabe]` |
| POST | `/konzerne` | `firma.bearbeiten` | 201 `KonzernAusgabe`; 409 `konzern_vorhanden` (Name ohne Rechtsform gleich, `details.treffer`) |
| GET | `/konzerne/{id}` | angemeldet | 200 `KonzernAusgabe`; 404 |
| PATCH | `/konzerne/{id}` | `firma.bearbeiten` | 200; 404; 409 |
| GET | `/konzerne/{id}/firmen?seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[FirmaAusgabe]`; 404 |

- `KonzernNeu` = `{"name": str, "notiz": str|null}`; `KonzernAusgabe` = `{"id","name","name_normalisiert","notiz","anzahl_firmen","erstellt_am","geaendert_am"}`
  (`anzahl_firmen` zählt nur für Sie sichtbare Gesellschaften).
- Zuordnung einer Gesellschaft: `PATCH /firmen/{id}` mit `{"konzern_id": 3}` (lösen: `null`); Filter
  `GET /firmen?konzern_id=`. Jede Gesellschaft bleibt eine eigene Firma.
- **Konzernumsatz:** noch nicht enthalten, kommt mit den Auswertungen (W-02,
  `/auswertungen/umsatz-marge?gruppe=konzern`).

## Kontaktverlauf [K-10]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/firmen/{id}/verlauf?art=&person_id=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[VerlaufAusgabe]`, neueste zuerst; 404 |
| POST | `/verlauf` | `firma.bearbeiten` | 201 `VerlaufAusgabe`; 404 (Firma/Projekt/Person nicht sichtbar); 422 `bezug_fehlt` / `inhalt_fehlt` / `auswahlwert_unbekannt` |
| GET | `/verlauf/{id}` | angemeldet, R-02 | 200; 404 |
| PATCH | `/verlauf/{id}` | `firma.bearbeiten` | 200; 404; 422 (`firma_id`/`projekt_id` sind nicht änderbar → `extra_forbidden`) |

```jsonc
// VerlaufNeu
{"firma_id": 5|null, "projekt_id": null,    // mindestens eines (422 bezug_fehlt)
 "person_id": 1|null,
 "art": "notiz",                            // Liste verlaufsart: notiz, telefon, email, besuch, sprachnotiz, import
 "zeitpunkt": "2026-12-21T10:00:00+01:00"|null,   // Standard jetzt
 "betreff": null, "text": "Angebot besprochen"}   // text oder betreff Pflicht (422 inhalt_fehlt)

// VerlaufAenderung: person_id, art, zeitpunkt, betreff, text (alle optional)

// VerlaufAusgabe
{"id": 1, "firma": {"id": 5, "name": "…"}|null, "projekt_id": null,
 "person": {"id": 1, "name": "…"}|null, "art": {"code": "notiz", "bezeichnung": "Notiz"},
 "zeitpunkt": "…", "betreff": …, "text": …, "ki_zusammenfassung": null,
 "quelle": "manuell"|"mcp"|"import"|"outlook"|"kunde"|"system"|…, "email_nachricht_id": null, "anruf_id": null,
 "erfasst_von": {"id": 2, "kuerzel": "TVK", "name": "…"}, "erstellt_am": "…", "geaendert_am": "…"}
```

`quelle` ist `manuell`; Einträge aus bestätigten Entwürfen haben `sprachnotiz` bzw. `mcp` (Scheibe C). `system` (ab Migration 0006) kennzeichnet Einträge, die ein Worker-Job anlegt, z. B. Nachfass-Mails (Block A, §12.16). Mit einem MCP-Token ist `POST /verlauf` gesperrt (403 `mcp_nur_ueber_entwurf`). Änderungen stehen im Änderungsprotokoll.

## Heute anrufen [K-09]

| Methode | Pfad | Recht | Antwort |
|---|---|---|---|
| GET | `/heute-anrufen?benutzer=&bis=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[HeuteAnrufenEintrag]` (pro_seite Standard 100, max. 500) |

- Fällig = Firma aktiv und `naechster_kontakt <= heute` (Datum der Datenbank, Sicht `v_heute_anrufen`).
- Sortierung: Status nach `auswahlwert.sortierung` (Angebot, Chance, Interesse, Kontakt halten, derzeit
  kein Bedarf), dann `naechster_kontakt` aufsteigend (am längsten fällig zuerst), dann Name.
- `bis` (JJJJ-MM-TT, optional, Scheibe C): fällig bis zu diesem Tag statt heute (MCP `faellige_kunden(datum)`);
  `ueberfaellig_tage` ist dann für spätere Tage negativ.
- `benutzer` = `benutzer.id` des Betreuers (z. B. die eigene id aus `/auth/ich`); leer = alle sichtbaren.
- Erledigt wird ein Eintrag, indem `naechster_kontakt` per `PATCH /firmen/{id}` in die Zukunft gesetzt wird.

```jsonc
// HeuteAnrufenEintrag
{"firma_id": 5, "name": "…", "naechster_kontakt": "2026-12-19", "ueberfaellig_tage": 2,
 "status": {"code": "angebot", "bezeichnung": "Angebot"}, "status_sortierung": 10,
 "klassifizierung": "a"|null, "telefon": "+43…"|null, "betreuer_id": 3|null}
```

## Dokumente [K-13]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/dokumente` (multipart/form-data) | `firma.bearbeiten` | 201 `DokumentAusgabe`; 404 (Firma/Projekt nicht sichtbar); 409 `dokument_doppelt`; 413 `datei_zu_gross`; 422 `bezug_fehlt` / `datei_leer` / `auswahlwert_unbekannt` |
| GET | `/dokumente?firma_id=&projekt_id=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[DokumentAusgabe]`, neueste zuerst; 404 (Firma nicht sichtbar) |
| GET | `/dokumente/{id}` | angemeldet, R-02 | 200 `DokumentAusgabe`; 404 |
| GET | `/dokumente/{id}/datei` | angemeldet, R-02 | 200 Datei (`Content-Type` = `mime_typ`, `Content-Disposition: attachment; filename*=utf-8''…`); 404 `nicht_gefunden` / `datei_fehlt` |

- Formularfelder: `datei` (Pflicht), `firma_id` (K-13) und/oder `projekt_id`, `kategorie` (Code der
  Liste `dokumentkategorie`: plan, lichtberechnung, foto, datenblatt, lieferanten_pdf, sonstiges),
  `beschreibung`.
- Größenlimit `DOKUMENT_MAX_BYTES` (Standard 25 MB) → 413, `details: {"max_bytes": n}`.
- Dieselbe Datei (gleicher SHA-256) zweimal bei derselben Firma/demselben Projekt → 409
  `dokument_doppelt`, `details: {"dokument_id", "dateiname"}`.
- Ablage: `<DATEIEN_VERZEICHNIS>/dokumente/JJJJ/MM/<zufälliger Name>` (Docker: Volume `dateien` =
  `/daten`, lokal Standard `uploads/`). Der Dateiname des Nutzers wird nie als Pfad verwendet.

```jsonc
// DokumentAusgabe
{"id": 1, "dateiname": "Prüfbericht.pdf", "mime_typ": "application/pdf", "groesse_bytes": 12345,
 "sha256": "…64 hex…", "kategorie": {"code": "datenblatt", "bezeichnung": "Datenblatt"}|null,
 "beschreibung": null, "firma_id": 5, "projekt_id": null,
 "hochgeladen_von": {"id": 2, "kuerzel": "TVK", "name": "…"}, "hochgeladen_am": "…"}
```

## Neue Fehlercodes (Scheibe B)

| HTTP | code |
|---|---|
| 404 | `datei_fehlt` |
| 409 | `beschaeftigung_vorhanden`, `person_in_verwendung`, `konzern_vorhanden`, `dokument_doppelt` |
| 413 | `datei_zu_gross` |
| 422 | `bezug_fehlt`, `inhalt_fehlt`, `datei_leer`, `zeitraum_ungueltig`, `keine_aktuelle_beschaeftigung`, `beschaeftigung_angeben`, `gleiche_firma`; Validierungsfehler `extra_forbidden` (Feld nicht erlaubt) |

---

# Block K, Scheibe C: Erfassung per Sprache, Entwürfe, Leads, MCP-Server [K-21] [T-08] [K-12] [K-04]

## Grundsatz

- **Ohne Bestätigung wird nichts gespeichert** (außer dem Entwurf selbst). Sprachnotiz und MCP-Werkzeuge
  erzeugen einen `erfassung_entwurf` mit `zusammenfassung` zum Vorlesen. Erst
  `POST /entwuerfe/{id}/bestaetigen` führt aus – serverseitig erzwungen.
- Einen Entwurf sieht, korrigiert, bestätigt oder verwirft **nur der Ersteller** (alle anderen: 404).
  Ausgeführt wird mit den **aktuellen Rechten** dieser Person (R-01, R-02).
- Entwürfe **verfallen nach 30 Minuten** (`ablauf_am`; jede Korrektur startet die 30 Minuten neu).
  Danach: Status `abgelaufen`, Bestätigen → 409 `entwurf_abgelaufen`.
- `kanal` des Entwurfs: `mcp` bei MCP-Token, sonst `app_sprachnotiz`. Daraus folgen `verlaufseintrag.quelle`
  (`mcp` / `sprachnotiz`) und `lead.kanal` (`mcp` / `sprachnotiz`). Das Änderungsprotokoll trägt den Kanal
  der bestätigenden Anfrage (`mcp`, `web`, `api`).
- **Datenschutz (K-21, Art. 9 DSGVO):** Vor jeder Auswertung und vor jedem Speichern werden Satzteile mit
  sensiblen Angaben entfernt (Begriffsliste in `app/datenschutz.py`: Gesundheit, Religion, Politik,
  Gewerkschaft, Sexualleben/Orientierung, ethnische Herkunft, genetische Daten, Straftaten; nur auf Personen bezogen, Einrichtungen wie Krankenhaus, OP-Saal oder Pfarre bleiben). Das gilt
  für `/sprachnotizen`, `POST /entwuerfe` und jede Korrektur (`PATCH`). Im Entwurf steht unter `entfernt`
  nur die **Kategorie** (`{"kategorie", "hinweis", "anzahl"}`), nie der Text. Geschäftlich relevante
  Privatangaben bleiben (Pensionierung, Nachfolger, Elternkarenz als Abwesenheit) und landen bei Änderungen
  in `person.notiz`. Audio wird nie gespeichert (nur im Speicher, Transkript ohne sensible Angaben).

## Sprachnotiz und Entwürfe [K-21] [T-08]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/sprachnotizen` (multipart/form-data) | angemeldet | 201 `EntwurfAusgabe`; 404 (`firma_id` nicht sichtbar); 413 `audio_zu_gross`; 422 `eingabe_fehlt`; 503 `ki_nicht_konfiguriert` / `transkription_nicht_konfiguriert` |
| POST | `/entwuerfe` | angemeldet | 201 `EntwurfAusgabe`; 404 (Firma/Person nicht sichtbar); 422 `aktion_ungueltig`, `keine_aktuelle_beschaeftigung`, `auswahlwert_unbekannt`, `validierung` |
| GET | `/entwuerfe?status=entwurf&seite=&pro_seite=` | angemeldet | 200 `Seite[EntwurfAusgabe]`, nur eigene, neueste zuerst (`status` leer = alle) |
| GET | `/entwuerfe/{id}` | Ersteller | 200 `EntwurfAusgabe`; 404 |
| PATCH | `/entwuerfe/{id}` | Ersteller | 200 `EntwurfAusgabe`; 404; 409 `entwurf_abgelaufen` / `entwurf_nicht_offen`; 422 |
| POST | `/entwuerfe/{id}/bestaetigen` | Ersteller + Rechte je Aktion | 200 `EntwurfAusgabe` (`status: ausgefuehrt`, `ergebnis`); 403 `keine_berechtigung` (`details: {"recht", "rechte"}`); 404; 409 `entwurf_abgelaufen` / `entwurf_nicht_offen` (z. B. doppelt bestätigt); 422 `firma_fehlt` / `entwurf_leer` / `keine_aktuelle_beschaeftigung` |
| POST | `/entwuerfe/{id}/verwerfen` | Ersteller | 200 (`status: verworfen`); 404; 409 |

**`POST /sprachnotizen`** – Formularfelder: `text` (diktiert) und/oder `audio` (Datei, wird mit dem
Transkriptions-Adapter umgewandelt), optional `firma_id` (Firma vorgeben, z. B. Knopf auf der Firmenseite),
`werkzeug`. Ablauf: Datenschutz-Filter → KI-Adapter (Text → Firmenname, Notiz, Personen, Tipps, Datum) →
Zuordnung mit den Rechten des Nutzers: Firma über die Ähnlichkeitssuche (K-03) bzw. einen im Text
vorkommenden Firmennamen, nur sichtbare Firmen (R-02); Ansprechpartner: gibt es die Person bei der Firma
schon (aktuelle Beschäftigung, gleicher Name) → `person_aenderung_vorschlag`, sonst `person_vorschlag`.
Nicht eindeutige oder nicht gefundene Firma → `erkannte_firma: null` und Hinweis; Bestätigen gibt dann
422 `firma_fehlt`, bis die Firma per `PATCH` gesetzt ist.

**Rechte beim Bestätigen** (alle werden vorab geprüft; bei Fehlern wird nichts gespeichert und der
Entwurf bleibt offen):

| Aktion (`typ`) | Wirkung nach Bestätigung | Recht |
|---|---|---|
| `notiz` | `verlaufseintrag` (Art laut `art`, z. B. `besuch`; `quelle` sprachnotiz/mcp; `erfasst_von` = Ersteller) | `firma.bearbeiten` + Firma sichtbar |
| `naechster_kontakt` | `firma.naechster_kontakt = datum` | `firma.bearbeiten` + Firma sichtbar |
| `person_vorschlag` | **nur** `freigabe` `person_anlage` (`erforderliches_recht = person.freigeben`, `entwurf_id`, `bezug = firma`); Benachrichtigung an alle mit `person.freigeben`. Gleicher Name schon offen für dieselbe Firma → kein zweiter Vorschlag (`bereits_offen`) | `firma.vorschlagen` |
| `person_aenderung_vorschlag` | **nur** `freigabe` `person_aenderung` (`daten.aenderungen`, `daten.vorher`) | `firma.vorschlagen` |
| `lead` | `lead` (`status neu`, `quelle` Standard `kundentipp`, `tippgeber_firma_id` = erkannte Firma, falls nicht angegeben). Gleicher offener Tipp (gleiche Firma bzw. gleicher Name, gleicher Tippgeber) → kein zweiter Lead (`bereits_offen`) | `firma.vorschlagen` |

```jsonc
// EntwurfNeu (POST /entwuerfe)
{"werkzeug": "notiz_anlegen"|null,
 "firma_id": 5|null,                     // für Aktionen ohne eigene firma_id
 "aktionen": [Aktion, …]}                // mind. 1

// Aktion (Feld "typ" unterscheidet)
{"typ": "notiz", "firma_id": 5|null, "person_id": null, "art": "notiz", "betreff": null, "text": "…"}
{"typ": "naechster_kontakt", "firma_id": 5|null, "datum": "2027-03-01"}
{"typ": "person_vorschlag", "firma_id": 5|null, "anrede": "Herr", "titel": null, "vorname": null, "nachname": "Beispielmann",
 "funktion": "Einkaufsleiter", "abteilung": null, "telefon": "+43…"|null, "mobil": null, "email": null, "notiz": null}
{"typ": "person_aenderung_vorschlag", "firma_id": 5|null, "person_id": 7, "beschaeftigung_id": 9|null,
 "aenderungen": {"funktion", "abteilung", "telefon", "email", "ist_hauptkontakt", "bis": "2027-01-31", "notiz"}}   // nur gesetzte Felder
{"typ": "lead", "quelle": "kundentipp", "firmenname": "Musterhallen GmbH", "firma_id": null, "kontaktname": null,
 "telefon": null, "email": null, "nachricht": "baut neue Halle", "tippgeber_firma_id": 5|null, "tippgeber_person_id": null}

// EntwurfKorrektur (PATCH) – mindestens ein Feld
{"text": "…"|absent,       // neu auswerten, ersetzt alle Aktionen
 "firma_id": 5|absent,     // Firma setzen; Text-Entwürfe werden mit dieser Firma neu zugeordnet
 "aktionen": [Aktion]|absent}   // Aktionen ersetzen

// EntwurfAusgabe
{"id": 1, "status": "entwurf"|"ausgefuehrt"|"verworfen"|"abgelaufen"|…, "kanal": "app_sprachnotiz"|"mcp",
 "werkzeug": "sprachnotiz"|"besuch_erfassen"|…,
 "eingabe_text": "War gerade bei Firma Testbau Nord, …"|null,    // ohne sensible Angaben
 "erkannte_firma": {"id": 5, "name": "Testbau Nord GmbH"}|null,
 "zusammenfassung": "Firma: Testbau Nord GmbH.\nIch speichere nach Ihrer Bestätigung:\n1. Notiz im Verlauf …\n…\nNicht übernommen (Datenschutz): Angabe zur Gesundheit.\nSoll ich das so speichern?",
 "aktionen": [{…Aktion…, "beschreibung": "Neuer Lead (Kundentipp von Testbau Nord GmbH): Musterhallen GmbH – baut neue Halle"}],
 "entfernt": [{"kategorie": "gesundheit", "hinweis": "Angabe zur Gesundheit", "anzahl": 1}],
 "hinweise": ["Es wurde keine Firma erkannt. Bitte die Firma auswählen."],
 "erstellt_am": "…", "ablauf_am": "…", "bestaetigt_am": null, "ausgefuehrt_am": null,
 "ergebnis": [{"typ": "notiz", "tabelle": "verlaufseintrag", "id": 12},
              {"typ": "person_vorschlag", "tabelle": "freigabe", "id": 3},
              {"typ": "lead", "tabelle": "lead", "id": 4, "bereits_offen": true},
              {"typ": "naechster_kontakt", "tabelle": "firma", "id": 5, "datum": "2027-03-01"}]|null}
```

## Freigaben für Ansprechpartner [K-21] [K-04]

`POST /freigaben/{id}/entscheiden` (Recht `person.freigeben`, Rollenvorlagen GF und Innendienst):

- `person_anlage` freigeben → neue `person` + `beschaeftigung` bei `daten.firma_id`; `ergebnis_tabelle =
  beschaeftigung`. Optional `"person_id": 7` im Body: vorhandene Person verwenden (z. B. Firmenwechsel), keine
  neue anlegen. Ist dieselbe Person (gleicher Name) bei der Firma schon aktuell → 409
  `ansprechpartner_vorhanden` (`details.person_id`), Freigabe bleibt offen.
- `person_aenderung` freigeben → Beschäftigung ändern (`funktion`, `abteilung`, `telefon`, `email`,
  `ist_hauptkontakt`, `bis` = beendet); `notiz` wird mit Datum an `person.notiz` angehängt. Ist die
  Beschäftigung inzwischen beendet → 409 `beschaeftigung_beendet`.
- `FreigabeAusgabe` hat zusätzlich `entwurf_id` (Herkunft). Benachrichtigungen wie bei Firmenvorschlägen.

## Leads [K-12] [K-21]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/leads?status=&quelle=&tippgeber_firma_id=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[LeadAusgabe]`, neueste zuerst |
| POST | `/leads` | `firma.vorschlagen` | 201 `LeadAusgabe` (`kanal manuell`); 404 (Firma/Person nicht sichtbar); 422 `inhalt_fehlt` / `auswahlwert_unbekannt` / `benutzer_unbekannt` |
| GET | `/leads/{id}` | angemeldet, R-02 | 200; 404 |
| PATCH | `/leads/{id}` | `firma.bearbeiten` | 200; 404; 409 `lead_umgewandelt`; 422 (`status: umgewandelt` nicht erlaubt) |

- R-02: Mit `firma.lesen_alle` alle Leads, sonst eigene (`erstellt_von`/`zugewiesen_an`) und Leads, deren
  Firma oder Tippgeber-Firma sichtbar ist.
- `POST /leads/{id}/umwandeln` folgt (nicht Teil dieser Scheibe).

```jsonc
// LeadNeu
{"quelle": "kundentipp", "firmenname": "…"|null, "kontaktname": null, "email": null, "telefon": null, "nachricht": null,
 "firma_id": null, "tippgeber_firma_id": 5|null, "tippgeber_person_id": null, "zugewiesen_an": null}
// LeadAenderung: dieselben Felder optional, dazu "status": "neu"|"in_bearbeitung"|"verworfen"

// LeadAusgabe
{"id": 4, "eingang_am": "…", "kanal": "sprachnotiz"|"mcp"|"manuell"|"website"|"veranstaltung",
 "quelle": {"code": "kundentipp", "bezeichnung": "Kundentipp"},
 "tippgeber_firma": {"id": 5, "name": "Testbau Nord GmbH"}|null, "tippgeber_person": {"id", "name"}|null,
 "firmenname": "Musterhallen GmbH", "kontaktname": null, "email": null, "telefon": null, "nachricht": "baut neue Halle",
 "firma": null, "projekt_id": null, "zugewiesen_an": null, "status": "neu",
 "erstellt_von": {"id", "kuerzel", "name"}, "erstellt_am": "…", "geaendert_am": "…"}
```

## MCP-Token: Schreiben nur über Entwürfe [T-08]

Mit einem Token der Art `mcp` sind nur erlaubt: lesende Aufrufe (GET/HEAD/OPTIONS), alles unter
`/entwuerfe` und `/sprachnotizen` (inkl. Bestätigen) sowie `DELETE /auth/token/{id}`. Jeder andere
schreibende Aufruf (z. B. `POST /verlauf`, `PATCH /firmen/{id}`, `POST /personen`, `POST /leads`,
`POST /freigaben/{id}/entscheiden`, `POST /auth/token`) → **403 `mcp_nur_ueber_entwurf`**. Token der Art
`api` und die Browser-Sitzung sind davon nicht betroffen.

## MCP-Server [T-08] [K-21]

Streamable HTTP unter `http://<host>:8001/mcp` (stateless), Gesundheit unter `/gesundheit`. Anmeldung:
`Authorization: Bearer <persönliches Token der Art mcp>` (anlegen mit `POST /auth/token {"art": "mcp"}`).
Der Server reicht das Token an die REST-API (`API_BASIS_URL`) weiter und hat keine eigenen Rechte.
OAuth 2.1 für die Claude-Apps folgt in Phase 6. Fehler der API kommen als Werkzeugfehler (`isError`) mit
deutscher Meldung und Code zurück.

| Werkzeug | Art (Annotation) | Parameter | REST-Aufruf | Antwort |
|---|---|---|---|---|
| `firma_suchen` | lesen (`readOnlyHint`) | `text` | `GET /firmen?suche=`, `GET /firmen/aehnliche?name=` | `{"treffer": [{id, name, plz, ort, status, naechster_kontakt}], "aehnliche": [...]}` |
| `verlauf_lesen` | lesen | `firma_id`, `anzahl` (10, max. 50) | `GET /firmen/{id}/verlauf` | `{"gesamt", "eintraege": [{zeitpunkt, art, betreff, text, person, erfasst_von}]}` |
| `faellige_kunden` | lesen | `datum` (optional, JJJJ-MM-TT) | `GET /heute-anrufen[?bis=]` | `{"gesamt", "firmen": [{id, name, status, naechster_kontakt, ueberfaellig_tage, telefon}]}` |
| `notiz_anlegen` | Entwurf (`destructiveHint`) | `firma_id`, `text`, `art` | `POST /entwuerfe` | Entwurf-Antwort |
| `ansprechpartner_vorschlagen` | Entwurf → Freigabe | `firma_id`, `nachname`, `vorname`, `anrede`, `titel`, `funktion`, `telefon`, `email`, `notiz`, `person_id` (gesetzt = Änderung) | `POST /entwuerfe` | Entwurf-Antwort |
| `lead_anlegen` | Entwurf | `beschreibung`, `firmenname`, `tippgeber_firma_id`, `tippgeber_person_id`, `kontaktname`, `quelle` (kundentipp) | `POST /entwuerfe` | Entwurf-Antwort |
| `naechsten_kontakt_setzen` | Entwurf | `firma_id`, `datum` | `POST /entwuerfe` | Entwurf-Antwort |
| `besuch_erfassen` | Entwurf (K-21) | `freitext`, `firma_id` (optional) | `POST /sprachnotizen` | Entwurf-Antwort |
| `entwurf_bestaetigen` | Ausführung | `entwurf_id` | `POST /entwuerfe/{id}/bestaetigen` | Entwurf-Antwort mit `ergebnis` |
| `entwurf_verwerfen` | Ausführung | `entwurf_id` | `POST /entwuerfe/{id}/verwerfen` | Entwurf-Antwort |
| `entwurf_korrigieren` | Ausführung | `entwurf_id`, `text`, `firma_id`, `aktionen` | `PATCH /entwuerfe/{id}` | Entwurf-Antwort |

```jsonc
// Entwurf-Antwort der schreibenden Werkzeuge
{"entwurf_id": 1, "status": "entwurf", "zusammenfassung": "…zum Vorlesen…", "ablauf_am": "…",
 "erkannte_firma": {"id", "name"}|null, "aktionen": ["Notiz im Verlauf von …", "…"],
 "nicht_uebernommen": ["Angabe zur Gesundheit"], "hinweise": [],
 "anweisung": "Lies dem Nutzer die Zusammenfassung vor. Rufe entwurf_bestaetigen erst auf, wenn der Nutzer ausdrücklich zugestimmt hat. …",
 "ergebnis": null}
```

## KI- und Transkriptions-Adapter [K-21] [K-15]

| Variable | Werte | Standard |
|---|---|---|
| `KI_ADAPTER` | `test` (regelbasiert, ohne Netz), `ollama`, `anthropic` (Alias `claude`) | `test` |
| `KI_URL`, `KI_MODELL`, `KI_API_KEY` | für `ollama` / `anthropic` (Phase 6) | leer |
| `TRANSKRIPTION_ADAPTER` | `test` (UTF-8-Inhalt = Text, sonst fester Beispielsatz), `whisper_lokal` | `test` |
| `AUDIO_MAX_BYTES` | Größengrenze der Aufnahme | 26214400 (25 MB) |

`ollama`, `anthropic` und `whisper_lokal` sind bis zur Entscheidung über den KI-Dienst nicht angebunden
und antworten mit 503 `ki_nicht_konfiguriert` bzw. `transkription_nicht_konfiguriert` („… ist nicht
konfiguriert …“). Der Test-Adapter erkennt: besuchte Firma („War gerade bei Firma X“, „Besuch/Termin bei X“,
„Telefonat mit X“), Tipps („Tipp: Nachbarfirma Y baut …“, „Tipp von Herrn Z: …“), Personen („Herr Z ist
neuer Einkaufsleiter“, „neue Einkaufsleiterin ist Frau Z“, Nachfolger, Pension, Elternkarenz, „ist nicht mehr
bei …“, neue Durchwahl/E-Mail) und Datumsangaben („im März“, „Mitte März“, „15.3.“, „15. März“, „nächste
Woche“, „in zwei Wochen“, „morgen“, „am Freitag“, „im Frühjahr“).

## Neue Fehlercodes (Scheibe C)

| HTTP | code |
|---|---|
| 403 | `mcp_nur_ueber_entwurf` |
| 409 | `entwurf_abgelaufen`, `entwurf_nicht_offen`, `ansprechpartner_vorhanden`, `beschaeftigung_beendet`, `lead_umgewandelt` |
| 413 | `audio_zu_gross` |
| 422 | `eingabe_fehlt`, `aktion_ungueltig`, `firma_fehlt`, `entwurf_leer` |
| 503 | `ki_nicht_konfiguriert`, `transkription_nicht_konfiguriert` |

---

# Block K, Prio 2: E-Mail, KI-Zusammenfassung, Recherche, Telefonie, Karte, Mailings, Website [K-14] bis [K-20]

Grundsatz: Jede Fremdsystem-Funktion ist auf CRM-Seite vollständig gebaut, hinter einer Adapter-Schnittstelle,
per Umgebungsvariable wählbar, mit Adapter `test` (Beispieldaten, ohne Netz). Echte Anbindungen
(Microsoft Graph, Telefonanlage, Website-System, VIES, Geocoding/Routing) folgen in Phase 6; bis dahin
antworten sie mit **503 `<dienst>_nicht_konfiguriert`** und einer Meldung „… ist nicht konfiguriert …“.

## Lücken aus dem Frontend

| Methode | Pfad | Recht | Antwort |
|---|---|---|---|
| GET | `/benutzer/auswahl?alle=false` | angemeldet | 200 `[{"id", "kuerzel", "name", "ist_verkaeufer", "aktiv"}]`, sortiert nach Nachname; `alle=true` auch inaktive [K-09] [R-02] |
| GET | `/benachrichtigungen?filter=alle\|ungelesen\|gelesen&seite=&pro_seite=` | angemeldet, nur eigene | 200 `Seite[{"id", "art", "titel", "text", "bezug_tabelle", "bezug_id", "erstellt_am", "gelesen_am"}]`, neueste zuerst |
| GET | `/benachrichtigungen/anzahl` | angemeldet | 200 `{"ungelesen": 3}` |
| POST | `/benachrichtigungen/{id}/gelesen?ungelesen=false` | nur eigene | 200 Benachrichtigung; 404 (fremd/unbekannt); `ungelesen=true` setzt zurück |
| POST | `/benachrichtigungen/alle-gelesen` | angemeldet | 200 `{"markiert": 3}` |
| GET | `/freigaben?meine=true` | angemeldet | nur selbst beantragte Freigaben (mit `status`, `kommentar`, `entschieden_von`) [K-04] |

Arten (`art`) der Benachrichtigungen bisher: `freigabe_offen`, `freigabe_entschieden`, `website_anfrage` (K-20).
`bezug_tabelle`/`bezug_id` zeigen auf `freigabe` bzw. `lead`.

**`HeuteAnrufenEintrag.klassifizierung`** ist jetzt `{"code": "a", "bezeichnung": "A"} | null` wie überall.
Abwärtskompatibel steht der reine Code zusätzlich in `klassifizierung_code` (veraltet, entfällt später).

### Codes der Auswahllisten und Status (Systemwerte aus schema.sql)

Auswahllisten (`GET /auswahllisten`, die API nimmt immer den `code`):

| Liste | Codes (Bezeichnung) |
|---|---|
| `kundenstatus` (K-08, Sortierung = Reihenfolge „Heute anrufen“) | `angebot` (Angebot), `chance` (Chance), `interesse` (Interesse), `kontakt_halten` (Kontakt halten), `kein_bedarf` (derzeit kein Bedarf) |
| `klassifizierung` (K-11) | `a` (A), `b` (B), `c` (C) |
| `firmentyp` (K-01, erweiterbar) | `kunde` (Kunde), `interessent` (Interessent), `lieferant` (Lieferant), `partner_planer`, `partner_architekt`, `partner_elektriker` (Merkmal `partner`) |
| `lead_quelle` (K-12, erweiterbar) | `messe`, `website`, `planer`, `telefonakquise`, `partner`, `kundentipp` (Merkmal `tippgeber`) |
| `verlaufsart` (K-10, erweiterbar) | `notiz` (Notiz), `telefon` (Telefonat), `email` (E-Mail), `besuch` (Besuch), `sprachnotiz` (Sprachnotiz), `import` (Import) |
| `projektrolle` (P-01) | `auftraggeber`, `architekt`, `planer`, `elektriker`, `lieferant` |
| `projektphase` (P-03) | `anfrage`, `lichtplanung`, `angebot`, `verhandlung`, `auftrag`, `lieferung`, `abgeschlossen`, `verloren` |
| `vertriebsweg` (P-04) | `direkt`, `elektriker` |
| `dokumentkategorie` (K-13) | `plan`, `lichtberechnung`, `foto`, `datenblatt`, `lieferanten_pdf`, `sonstiges` |
| `veranstaltungsart` (Z-04) | `messe`, `veranstaltung` |

Feste Status (keine Auswahllisten, CHECK in der Datenbank):

| Feld | Werte |
|---|---|
| `lead.status` | `neu`, `in_bearbeitung`, `umgewandelt`, `verworfen` |
| `lead.kanal` | `website`, `mcp`, `sprachnotiz`, `manuell`, `veranstaltung` |
| `freigabe.status` / `.typ` | `offen`, `freigegeben`, `abgelehnt`, `zurueckgezogen` / `firma_anlage`, `person_anlage`, `person_aenderung`, `mindestmarge`, `ki_angebot` |
| `erfassung_entwurf.status` | `entwurf`, `bestaetigt`, `verworfen`, `ausgefuehrt`, `fehler`, `abgelaufen` |
| `verlaufseintrag.quelle` | `manuell`, `import`, `outlook`, `telefonanlage`, `website`, `sprachnotiz`, `mcp` |
| `email_nachricht.richtung` / `.herkunft` | `eingehend`, `ausgehend` / `crm`, `outlook_sync` |
| `anruf.richtung` | `eingehend`, `ausgehend` |
| `mailing.status` | `entwurf`, `geplant`, `versendet`, `abgebrochen` |
| `mailing_empfaenger.status` | `offen`, `gesendet`, `fehler`, `ausgeschlossen` |
| Kartenfähnchen (`fahne`, K-18) | `aktiv`, `faellig`, `inaktiv` |

## Allgemein: Adapter und 503

Ist für einen Dienst ein Adapter gewählt, der noch nicht angebunden ist (z. B. `M365_ADAPTER=graph`,
`VIES_ADAPTER=vies`, `KI_ADAPTER=ollama`), antwortet jeder betroffene Endpunkt mit
**503 `{"code": "<dienst>_nicht_konfiguriert", "meldung": "… ist nicht konfiguriert …", "details": {"adapter": "graph"}}`**.
Dienste: `ki`, `m365`, `mailversand`, `telefon`, `vies`, `recherche`, `geo`, `routing`, `website`.

## KI-Zusammenfassung im Verlauf [K-15]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/verlauf/{id}/zusammenfassen` | `firma.bearbeiten`, Eintrag sichtbar (R-02) | 200 `VerlaufAusgabe` + `"entfernt": [{"kategorie", "hinweis", "anzahl"}]`; 403; 404; 422 `kein_text`; 503 `ki_nicht_konfiguriert` |

- Quelle: `text` des Eintrags, bei E-Mail-Einträgen ohne Text der Mailtext (`betreff` + `inhalt_text`), sonst `betreff`.
- Datenschutz-Filter (K-21) vor und nach dem KI-Adapter; gespeichert wird nur die bereinigte Kurzfassung in
  `ki_zusammenfassung` (überschreibt eine vorhandene; Änderungsprotokoll T-06).
- Test-Adapter (deterministisch): Aufzählung mit `• ` je Zeile: erster Satz (max. 200 Zeichen), „Besuch bei X“,
  „Ansprechpartner Herr Z: Einkaufsleiter“, „Tipp: Firma – …“, „Nächster Kontakt: TT.MM.JJJJ“.
- **Sprachnotiz (K-21):** Beim Bestätigen eines Text-Entwurfs (Sprachnotiz, `besuch_erfassen`) bekommt der
  Verlaufseintrag automatisch `ki_zusammenfassung` aus dem (bereinigten) Transkript. Ist der KI-Dienst nicht
  konfiguriert, wird die Notiz trotzdem gespeichert (`ki_zusammenfassung: null`, nachholbar per Endpunkt oben).
  Im `ergebnis` des Entwurfs steht bei `notiz` zusätzlich `"ki_zusammenfassung": true|false`.

## Telefonie [K-17]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/integrationen/telefon/ereignis` | **ohne Login**, Kopf `X-Telefon-Geheimnis` = `TELEFON_EREIGNIS_GEHEIMNIS` | 201 neu / 200 gleiche `anlage_ref` aktualisiert: `{"anruf_id", "neu", "rufnummer", "benutzer_id", "treffer": [Treffer]}`; 401 `geheimnis_ungueltig`; 422; 503 `telefon_nicht_konfiguriert` (kein Geheimnis gesetzt) |
| GET | `/telefon/erkennen?nummer=` | angemeldet, R-02 | 200 `{"nummer": "+43…", "erkannt": Treffer\|null, "treffer": [Treffer]}`; 422 `nummer_ungueltig` |
| POST | `/telefon/waehlen` `{"nummer", "firma_id"?, "person_id"?}` | angemeldet | 200 `{"adapter": "test"\|"tel_link"\|…, "status": "gewaehlt"\|"tel_link", "nummer", "tel_link": "tel:+43…", "anruf_id"}`; 404; 422 `nummer_ungueltig`; 503 `telefon_nicht_konfiguriert` |
| POST | `/telefon/testanruf` `{"rufnummer"}` | angemeldet, nur `TELEFON_ADAPTER=test` | 201 `AnrufAusgabe` (eingehend an mich); 409 `nur_im_testmodus` |
| GET | `/anrufe?alle=false&richtung=&seit=&firma_id=&seite=&pro_seite=` | angemeldet | 200 `Seite[AnrufAusgabe]`, neueste zuerst; `alle=false` = nur eigene; zum Abfragen neuer Anrufe `seit=<ISO-Zeitpunkt>` |
| GET | `/anrufe/{id}` | eigene oder Firma sichtbar | 200 `AnrufAusgabe`; 404 |
| POST | `/anrufe/{id}/notiz` `{"text", "betreff"?, "firma_id"?, "person_id"?}` | `firma.bearbeiten` | 201 `VerlaufAusgabe` (Art `telefon`, `anruf_id`, Quelle `telefonanlage`); 422 `firma_fehlt` (Anrufer unbekannt → `firma_id` angeben); 403; 404 |

```jsonc
// Ereignis der Telefonanlage (weitere Felder werden ignoriert)
{"richtung": "eingehend"|"ausgehend", "rufnummer": "0316 123456-22", "nebenstelle": "22"|null,
 "zeitpunkt": "2026-12-21T10:15:00+01:00"|null, "anlage_ref": "anl-4711"|null, "dauer_sekunden": 95|null, "angenommen": true|null}
// Treffer
{"art": "person"|"firma"|"zentrale", "firma": {"id", "name"}|null, "person": {"id", "name"}|null}
// AnrufAusgabe
{"id", "richtung", "rufnummer": "+43…", "benutzer": {"id", "kuerzel", "name"}|null, "beginn", "dauer_sekunden", "angenommen",
 "anlage_ref", "herkunft": "ereignis"|"waehlen"|"testanruf", "erkannt_firma": {"id", "name"}|null, "erkannt_person": {"id", "name"}|null,
 "verlauf_ids": [12]}
```

- **E.164:** `0664 / 123 45 67` → `+436641234567`, `0043 1 …` / `00…` → `+…`, `+43 (0) 1 …` → `+431…`, `43…` (ohne +, ab 10
  Ziffern) → `+43…`. Landesvorwahl für führende `0`: `TELEFON_LANDESVORWAHL` (Standard 43).
- **Erkennung** über `v_telefonverzeichnis` (Firmennummer, Durchwahl der aktuellen Beschäftigung, Mobilnummer der Person).
  Reihenfolge: Person, Firma, dann **Zentrale** (eine Firmennummer ist der Anfang der gewählten Nummer = unbekannte Durchwahl).
  Beim Ereignis werden alle Firmen durchsucht (die Anlage hat keine Rechte), bei `GET /telefon/erkennen` und in
  `AnrufAusgabe` nur sichtbare (R-02).
- **`herkunft`** (neu mit Migration 0002, Spalte `anruf.herkunft`, immer gesetzt): wie der Anruf entstanden ist –
  `ereignis` (Meldung der Telefonanlage, auch ohne `anlage_ref`), `waehlen` (`POST /telefon/waehlen`), `testanruf`
  (`POST /telefon/testanruf`). Meldet die Anlage einen gewählten Anruf später mit derselben `anlage_ref`, bleibt `waehlen`.
  Quelle der Telefonnotiz: `telefonanlage` bei `ereignis`/`testanruf` und bei `waehlen` mit `anlage_ref` (über die Anlage
  gewählt), sonst `manuell` (reiner `tel:`-Link).
- **Nebenstelle** → `benutzer.nebenstelle` (über `PATCH /benutzer/{id}`). Anrufe ohne bekannte Nebenstelle haben `benutzer: null`.
- **Telefon-Adapter** `TELEFON_ADAPTER`: `test` (merkt sich den Wählauftrag, `anlage_ref` `test-…`), `tel_link` (Oberfläche
  öffnet `tel:`), jeder andere Name = konkrete Anlage, Phase 6 → 503.

## Firmenanlage aus dem Internet [K-16]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/firmen/recherche` `{"name"?, "website"?}` | `firma.anlegen` oder `firma.vorschlagen` | 200 `{"adapter": "test", "vorschlaege": [Vorschlag]}`; 403; 422 `eingabe_fehlt`; 503 `recherche_nicht_konfiguriert` / `vies_nicht_konfiguriert` |
| GET | `/uid/{uid}/pruefung` | angemeldet | 200 `UidPruefung` (gespeichert als Nachweis); 422 `uid_ungueltig`; 503 `vies_nicht_konfiguriert` |

```jsonc
// Vorschlag
{"daten": {"name": "Beispiel Leuchten GmbH", "strasse", "plz", "ort", "land": "AT", "uid": "ATU99000001",
           "firmenbuchnummer": "999001A", "telefon": "+43…", "email", "website"},
 "quelle": "https://…/impressum",
 "uid_pruefung": UidPruefung|null,
 "dublette": {"code": "dublette_uid"|"dublette_firmenbuchnummer", "meldung", "treffer": [...]}|null,   // K-02: Anlage gesperrt
 "aehnliche": [{"id", "name", "plz", "ort", "aehnlichkeit", "sichtbar"}],                            // K-03
 "uebernahme": "anlegen"|"vorschlagen"|"keine"}
// UidPruefung
{"id": 3, "uid": "ATU99000001", "gueltig": true|false|null, "name": "BEISPIEL LEUCHTEN GMBH", "adresse": "Lichtgasse 1, 1010 Wien",
 "geprueft_am": "…", "adapter": "test"}
```

- **Es wird keine Firma angelegt.** Übernahme durch den Menschen: `daten` (ggf. korrigiert) + `status`, `naechster_kontakt` an
  `POST /firmen` (Recht `firma.anlegen`) bzw. `POST /firmenvorschlaege` (Freigabe K-04) schicken, dazu
  **`uid_pruefung_id`** = `uid_pruefung.id`. Beide prüfen K-02/K-03 wie immer; `uid_pruefung_id` muss zur UID passen
  (sonst 422 `uid_pruefung_passt_nicht`). Beim Vorschlag steht das VIES-Ergebnis in `freigabe.daten.vies`
  (`{"gueltig", "name", "adresse", "geprueft_am"}`).
- `FirmaNeu` hat dafür das neue optionale Feld `uid_pruefung_id`.
- Test-Adapter: Beispielfirmen „Beispiel Leuchten GmbH“ (beispiel-leuchten.example, ATU99000001), „Musterhallen Bau GmbH“
  (musterhallen.example, ATU99000002), „Probe Elektrotechnik e.U.“ (ATU99000004), „Testwerk Licht AG“ (DE999000003).
  Suche nach Wort im Namen oder nach Domain. VIES-Test: diese UIDs gültig, jede andere UID `gueltig: false`.
- Variablen: `RECHERCHE_ADAPTER=test|web`, `VIES_ADAPTER=test|vies`, `VIES_URL` (Phase 6).

## Website-Anfragen und Lead-Umwandlung [K-20] [K-12]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| POST | `/integrationen/website/anfrage` (JSON-Objekt) | **ohne Login**, Kopf `X-Signatur: sha256=<hex>` = HMAC-SHA256(`WEBSITE_SECRET`, unveränderter Körper) | 201 `{"lead_id", "neu": true, "status": "angenommen"}`; 200 gleiche Anfrage schon da (`neu: false`); 401 `signatur_ungueltig`; 422 `anfrage_ungueltig` / `inhalt_fehlt`; 503 `website_nicht_konfiguriert` |
| POST | `/leads/{id}/umwandeln` | `firma.bearbeiten` (+ für neue Firma `firma.anlegen` oder `firma.vorschlagen`) | 200 `UmwandlungAntwort`; 403; 404; 409 `lead_umgewandelt`, `lead_verworfen`, `freigabe_offen`, `dublette_*` (K-02), `aehnliche_firmen` (K-03); 422 `umwandlung_ungueltig` |

- **Website:** Lead mit `kanal: website`, `quelle: website`, `status: neu`, `erstellt_von: null`, Original in `rohdaten`.
  Feldzuordnung Standard (Groß/Klein egal): `firmenname` ← firmenname/firma/unternehmen/company, `kontaktname` ←
  kontaktname/name/ansprechpartner (sonst vorname + nachname), `email` ← email/e-mail/mail, `telefon` ← telefon/tel/phone,
  `nachricht` ← nachricht/anfrage/message/text. Abweichend per `WEBSITE_FELDZUORDNUNG='{"firmenname": "org", "nachricht": ["msg", "kommentar"]}'`.
  **Keine Doppelten:** gleiche ID (erster nicht leerer Wert aus `anfrage_id`, `id`, `submission_id`, Groß/Klein egal) oder ohne
  ID gleiche Daten (Reihenfolge der Schlüssel egal) → derselbe Lead (200, `neu: false`), auch bei gleichzeitigen Anfragen.
  Technisch (Migration 0002): `lead.extern_ref` = `id:<ID>` (ungekürzt) bzw. `sha256:<Hash der Daten als jsonb>`, eindeutig
  je `kanal`; Anlage per `INSERT … ON CONFLICT DO NOTHING`. Nur die Anfrage, die den Lead wirklich anlegt, erzeugt
  Benachrichtigungen. `extern_ref` ist intern und nicht Teil von `LeadAusgabe`.
  Alle aktiven Personen mit `firma.anlegen` bekommen eine Benachrichtigung `website_anfrage` (`bezug_tabelle: lead`).
  Die Website erhält keine internen Daten zurück. Beispielaufruf siehe `backend/tests/test_k20_website_leads.py` (Signatur berechnen).
- **`LeadAusgabe.dubletten_hinweis`** (neu, für alle Leads ohne Firma, nicht bei umgewandelt/verworfen):
  `[{"id"|null, "name", "plz", "ort", "grund": "email_ansprechpartner"|"email_firma"|"email_domain"|"name", "aehnlichkeit": 0.71|null, "sichtbar"}]`.
  Domain nur bei genau einer passenden Firma, nie bei Freemail (gmail.com, gmx.at, aon.at …) oder eigenen Domains.
  Nicht sichtbare Firmen (R-02) mit `id: null`.

```jsonc
// LeadUmwandlung – genau eines von firma_id / firma
{"firma_id": 5|null, "firma": FirmaNeu|null, "notiz_uebernehmen": true}
// UmwandlungAntwort
{"lead": LeadAusgabe, "ergebnis": "umgewandelt"|"freigabe_beantragt", "firma": {"id", "name"}|null, "freigabe_id": 9|null, "verlauf_id": 12|null}
```

- Bestehende Firma: Lead `umgewandelt`, `firma` gesetzt; mit `notiz_uebernehmen` Verlaufseintrag Art `notiz` bei der Firma
  (Betreff „Website-Anfrage“ bzw. „Lead (Quelle)“, Text = Nachricht + Kontakt, `quelle` website/mcp/sprachnotiz/manuell, Zeitpunkt = Eingang).
- Neue Firma mit `firma.anlegen`: sofort angelegt (K-02/K-03 wie `POST /firmen`, Lead-Quelle und Tippgeber werden übernommen).
- Neue Firma ohne `firma.anlegen`: **Freigabe `firma_anlage`** mit `bezug_tabelle: "lead"`, `bezug_id` (K-04); Lead → `in_bearbeitung`.
  Freigeben legt die Firma an und wandelt den Lead automatisch um (inkl. Verlaufseintrag); Ablehnen setzt den Lead wieder auf `neu`.
- `projekt_id` bleibt leer, bis es Projekte gibt (Block P).

## Mailings und Serien-E-Mails [K-19]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/mailings?status=&seite=&pro_seite=` | `mailing.versenden` | 200 `Seite[MailingAusgabe]` |
| POST | `/mailings` | `mailing.versenden` | 201 `MailingAusgabe`; 422 `platzhalter_unbekannt` (`details.platzhalter`, `details.erlaubt`), `auswahlwert_unbekannt`, `vorlage_unbekannt`, `inhalt_fehlt`, Validierungsfehler (z. B. `zielgruppe` fehlt) |
| GET | `/mailings/{id}` | `mailing.versenden` | 200; 404 |
| PATCH | `/mailings/{id}` | `mailing.versenden` | 200; 409 `mailing_nicht_offen`; 422 |
| POST | `/mailings/{id}/abbrechen` | `mailing.versenden` | 200 (`status: abgebrochen`); 409 |
| GET | `/mailings/{id}/empfaenger-vorschau` | `mailing.versenden` | 200 `Vorschau` |
| POST | `/mailings/{id}/senden` | `mailing.versenden` | 200 `MailingAusgabe` (`status: versendet`, `zaehler`); 409 `mailing_nicht_offen`; 503 `mailversand_nicht_konfiguriert` |
| GET | `/mailings/platzhalter` | `mailing.versenden` | 200 `{"briefanrede": "…", "person.anrede": …}` |
| GET / POST | `/textvorlagen?art=` | `mailing.versenden` | Vorlagen `{"id", "art": "email"\|"textbaustein"\|"nachfass", "name", "betreff", "inhalt", "sprache", "aktiv"}`; 422 `platzhalter_unbekannt` |
| GET / POST | `/abmelden/{token}` | **ohne Login** | 200 HTML „Abmeldung bestätigt“ (mehrfach aufrufbar); 404 HTML „Link ungültig“ |

```jsonc
// MailingNeu: Pflicht sind `name` und `zielgruppe` (ohne `zielgruppe` → 422; `{}` = keine Einschränkung);
// MailingAenderung: dieselben Felder optional, ohne textvorlage_id
{"name": "Frühjahr 2027", "textvorlage_id": null, "betreff": "Neuheiten für {{firma.name}}",
 "inhalt": "{{briefanrede}},\n…", "geplant_fuer": null|"2027-03-01T08:00:00+01:00",
 "zielgruppe": {"firmentypen": ["kunde"], "status": ["angebot"], "klassifizierung": ["a", "b"], "plz_beginnt_mit": ["1", "80"],
                "laender": ["AT"], "betreuer_ids": [3], "firma_ids": [], "funktion_enthaelt": "Einkauf",
                "nur_hauptkontakt": false, "nur_aktive_firmen": true}}      // Feld Pflicht; Inhalt alles optional, leer = keine Einschränkung
// MailingAusgabe
{"id", "name", "textvorlage_id", "betreff", "inhalt", "zielgruppe", "status": "entwurf"|"geplant"|"versendet"|"abgebrochen",
 "geplant_fuer", "versendet_am", "erstellt_von": {"id", "kuerzel", "name"}, "erstellt_am", "geaendert_am",
 "zaehler": {"offen": 0, "gesendet": 12, "fehler": 0, "ausgeschlossen": 3}}
// Vorschau
{"gesamt": 15, "anzahl_empfaenger": 12, "anzahl_ausgeschlossen": 3,
 "empfaenger": [{"person": {"id", "name"}, "firma": {"id", "name"}, "email", "status": "offen"|"gesendet"|"fehler"|"ausgeschlossen",
                 "grund": "kein_einverstaendnis"|"widerspruch"|null}],
 "beispiel": {"an", "betreff", "text"}|null}     // fertige Mail an den ersten Empfänger (nur vor dem Versand)
```

- **Empfänger:** aktuelle Beschäftigungen mit E-Mail bei Firmen, die die Zielgruppe trifft und die die Person sehen darf
  (R-02); anonymisierte Personen nie. **Je Person genau einmal** (Hauptkontakt-Beschäftigung zuerst).
  **Ausgeschlossen:** ohne `werbung_erlaubt` (`kein_einverstaendnis`) oder nach Widerspruch (`widerspruch`).
- **Platzhalter** `{{…}}`: `briefanrede` („Sehr geehrte Frau Dr. Muster“ / „Sehr geehrter Herr …“ / „Sehr geehrte Damen und Herren“),
  `person.anrede`, `person.titel`, `person.vorname`, `person.nachname`, `person.name`, `person.funktion`, `firma.name`, `firma.ort`,
  `abmelde_link`. Unbekannte → 422. **Abmelde-Link** steht in jeder Mail (ohne Platzhalter automatisch als Fußzeile),
  dazu Kopfzeilen `List-Unsubscribe` und `List-Unsubscribe-Post`. Link: `OEFFENTLICHE_URL` + `/api/v1/abmelden/{person.abmelde_token}`.
- **Versand:** je Empfänger eine `email_nachricht` (`herkunft: crm`, `richtung: ausgehend`, eindeutige `internet_message_id`),
  `mailing_empfaenger.status: gesendet` und ein Verlaufseintrag Art `email` bei der Firma (Betreff „Mailing: <Name>“,
  `email_nachricht_id`). Fehler je Empfänger → `fehler`, der Rest läuft weiter. Nie ein zweites Mal an dieselbe Person.
  Mit `geplant_fuer` versendet der Worker (alle 5 Minuten) mit den Rechten der anlegenden Person.
- **Abmeldung:** setzt `person.werbung_widerspruch_am` und `werbung_erlaubt = false` (Änderungsprotokoll mit Kanal `abmeldung`).
- **Einwilligung pflegen:** `PATCH /personen/{id}` hat jetzt `"werbung_erlaubt": true|false` (true setzt
  `werbung_einwilligung_am` und hebt einen Widerspruch auf; false setzt `werbung_widerspruch_am`). `PersonAusgabe` hat
  zusätzlich `werbung_einwilligung_am`, `werbung_widerspruch_am`.
- `MAIL_ADAPTER=test|smtp|graph`: `test` versendet nicht (merkt sich die Mails), `smtp` an `SMTP_HOST:SMTP_PORT` (z. B. Mailpit,
  `SMTP_USER`, `SMTP_PASSWORT`, `SMTP_STARTTLS`), Absender `SMTP_ABSENDER`; `graph` Phase 6 → 503. `smtp` ohne `SMTP_HOST` → 503.

## Ergänzungen zu Scheibe C (Vertragslücken aus dem Frontend)

**1. `freigabe.daten` bei Ansprechpartner-Vorschlägen [K-21] [K-04]**

```jsonc
// typ person_anlage (bezug_tabelle "firma", bezug_id = firma_id, erforderliches_recht person.freigeben)
{"firma_id": 5, "firma_name": "Testbau Nord GmbH",
 "name": "Herr Dr. Max Beispielmann",            // Anzeige: Anrede, Titel, Vorname, Nachname
 "anrede": "Herr"|null, "titel": "Dr."|null, "vorname": "Max"|null, "nachname": "Beispielmann",
 "funktion": "Einkaufsleiter"|null, "abteilung": null, "telefon": "+43…"|null, "mobil": "+43…"|null, "email": null,
 "notiz": "geht im Juni in Pension"|null}
// typ person_aenderung
{"firma_id": 5, "firma_name": "Testbau Nord GmbH", "person_id": 7, "beschaeftigung_id": 9, "name": "Max Beispielmann",
 "aenderungen": {"funktion"?, "abteilung"?, "telefon"?, "email"?, "ist_hauptkontakt"?, "bis"?: "2027-01-31", "notiz"?},   // nur geänderte Felder
 "vorher": {…dieselben Schlüssel wie aenderungen, Werte vor der Änderung (Datum als JJJJ-MM-TT, notiz = bisherige person.notiz)…}}
// typ firma_anlage: Felder von FirmaNeu (name, status, naechster_kontakt, typen, uid, …, aehnliche_bestaetigt, uid_pruefung_id)
//   + optional "vies": {"gueltig", "name", "adresse", "geprueft_am"} (K-16), bei Lead-Umwandlung bezug_tabelle "lead" und "notiz_uebernehmen" (K-20)
```

**2. Codes für `entfernt[].kategorie`** (Datenschutz-Filter, `app/datenschutz.py`):

| kategorie | hinweis |
|---|---|
| `gesundheit` | Angabe zur Gesundheit |
| `religion` | Angabe zu Religion oder Weltanschauung |
| `politik` | Angabe zur politischen Meinung |
| `gewerkschaft` | Angabe zur Gewerkschaftszugehörigkeit |
| `sexualleben` | Angabe zu Sexualleben oder sexueller Orientierung |
| `herkunft` | Angabe zur ethnischen Herkunft |
| `genetik` | Genetische Angabe |
| `strafrecht` | Angabe zu Straftaten |

**3. Audio bei `POST /sprachnotizen`:** erlaubte MIME-Typen (ohne Parameter wie `;codecs=opus`): `audio/webm`, `audio/mp4`,
`audio/m4a`, `audio/x-m4a`, `audio/ogg`, `audio/wav`, `audio/x-wav`, `audio/wave`, `audio/mpeg`, `audio/aac`, `video/webm`.
Anderes → **415 `audio_format_unbekannt`** (`details: {"mime_typ", "erlaubt": [...]}`). Zu groß → 413 `audio_zu_gross` mit
`details: {"max_bytes": 26214400}` (`AUDIO_MAX_BYTES`).

**4. `LeadAusgabe.firma`** ist `{"id": 5, "name": "…"}` oder `null` (wie `tippgeber_firma`); `tippgeber_person` und `zugewiesen_an`
entsprechend `{"id", "name"}` bzw. `{"id", "kuerzel", "name"}` oder `null`.

**5. `GET /freigaben?typ=`** ist wiederholbar: `?typ=person_anlage&typ=person_aenderung` (ein einzelner `typ` wie bisher).
Unbekannter Typ → 422.

## E-Mail aus Outlook [K-14]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/emails?firma_id=&richtung=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[EmailAusgabe]`, neueste zuerst; 404 (Firma nicht sichtbar) |
| GET | `/emails/{id}` | Mail einer sichtbaren Firma | 200 `EmailAusgabe`; 404 |
| GET | `/integrationen/outlook` | angemeldet | 200 `{"adapter": "test"\|"graph", "verbunden", "konto", "verbunden_am", "delta", "ablage": "nur_crm"\|"alle"}` |
| POST | `/integrationen/outlook/verbinden` | angemeldet | 201 Status; 422 `email_fehlt`; 503 `m365_nicht_konfiguriert` |
| DELETE | `/integrationen/outlook/verbinden` | angemeldet | 204 (abgelegte Mails bleiben) |
| POST | `/integrationen/outlook/abgleichen` | angemeldet | 200 `{"neu", "doppelt", "nicht_zugeordnet", "nicht_aus_crm", "verlaufseintraege"}`; 409 `nicht_verbunden`; 503 |

```jsonc
// EmailAusgabe
{"id", "internet_message_id", "richtung": "eingehend"|"ausgehend", "herkunft": "crm"|"outlook_sync", "absender": "a@b.example",
 "empfaenger": ["…"], "betreff", "inhalt_text", "gesendet_am", "postfach_benutzer_id",
 "firmen": [{"id", "name"}],      // nur sichtbare
 "verlauf_ids": [12, 13]}
```

- **Abgleich:** Worker alle 10 Minuten für alle verbundenen Postfächer (Delta-Stand je Postfach), sofort per `abgleichen`.
- **Zuordnung** über die Gegenseite (empfangen: Absender; gesendet: alle Empfänger): 1. Adresse eines Ansprechpartners
  (`beschaeftigung.email`, aktuelle Beschäftigung → Firma **und Person**), 2. `firma.email`, 3. Domain, wenn genau eine Firma
  passt (`firma.email`, `firma.website`, Adressen der Ansprechpartner); nie bei Freemail-Domains und eigenen Domains
  (`EIGENE_DOMAINS`, Domain von `SMTP_ABSENDER`). Mails ohne Firma werden **nicht gespeichert**.
- **Keine Doppelten:** jede Mail einmal (`internet_message_id`), auch wenn sie in mehreren Postfächern liegt; je betroffener Firma
  ein Verlaufseintrag (Art `email`, Quelle `outlook`, Betreff, Person, `email_nachricht_id`). Im Verlauf erscheint die Mail mit
  `email_nachricht_id`; den Text liefert `GET /emails/{id}`. K-15: `POST /verlauf/{id}/zusammenfassen` fasst den Mailtext zusammen.
- **Schalter `EMAIL_ABLAGE`** (offene Frage K-14): `nur_crm` (Standard) = nur Mails, die zu einer aus dem CRM gesendeten Mail gehören
  (Antwort mit `In-Reply-To`/`References` auf eine Mail mit `herkunft: crm`); `alle` = alle Mails mit bekannten Firmen.
- `M365_ADAPTER=test|graph`; `test` liefert ein Beispiel-Postfach (oder `M365_TEST_DATEI`, JSON-Liste wie
  `app/integrationen/m365.py` `BEISPIEL_MAILS`). `graph` (OAuth-Anmeldung je Nutzer, Microsoft Graph) folgt in Phase 6 → 503.
- **Format `M365_TEST_DATEI`** (UTF-8, JSON-Liste, eine Mail je Objekt; Pflicht: `internet_message_id`, `richtung`, `absender`,
  `gesendet_am`; der Mailtext steht in **`text`**, gespeichert als `email_nachricht.inhalt_text`):

```jsonc
[{"internet_message_id": "<id-1@beispiel.example>",     // Pflicht, eindeutig (keine Doppelten)
  "richtung": "eingehend"|"ausgehend",                  // Pflicht, aus Sicht des Postfachs
  "absender": "Anna Einkauf <einkauf@beispiel.example>",// Pflicht
  "empfaenger": ["verkauf@ecocan.example"],             // optional, Standard []
  "betreff": "Anfrage"|null,                            // optional
  "text": "Mailtext als Klartext"|null,                 // optional: Mailtext
  "gesendet_am": "2026-12-01T09:15:00+01:00",           // Pflicht, ISO 8601
  "graph_id": null, "in_reply_to": "<id-0@ecocan.example>"|null, "references": [],  // optional
  "konto": "verkauf@ecocan.example"|null}]              // optional: nur für dieses Postfach, null = jedes
```

## Karte und Touren [K-18]

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/karte/einstellungen` | angemeldet | 200 `{"kachel_url": "https://…/{z}/{x}/{y}.png", "geo_adapter", "routing_adapter"}` |
| GET | `/karte/firmen?fahne=&status=&betreuer_id=` | angemeldet, R-02 | 200 `KarteAntwort`; 422 (unbekanntes Fähnchen). `fahne` und `status` wiederholbar |
| POST | `/karte/geokodieren` `{"firma_ids"?: [..]}` | `firma.bearbeiten` | 200 `{"ergaenzt": 3, "nicht_gefunden": [7]}`; 503 `geo_nicht_konfiguriert` |
| POST | `/touren/vorschlag` | angemeldet | 200 `TourVorschlag` (speichert nichts); 404 (Firma nicht sichtbar); 422 `stopp_doppelt`; 503 `geo_…` / `routing_nicht_konfiguriert` |
| GET | `/touren?datum=&von=&bis=` | angemeldet | 200 `[TourAusgabe]` – eigene, mit `auswertung.alle` alle |
| POST | `/touren` | angemeldet | 201 `TourAusgabe`; 404; 422; 503 |
| GET | `/touren/{id}` | eigene / `auswertung.alle` | 200; 404 |
| DELETE | `/touren/{id}` | nur eigene | 204; 404 |

```jsonc
// KarteAntwort
{"heute": "2026-12-21", "zaehler": {"aktiv": 120, "faellig": 14, "inaktiv": 9},
 "firmen": [{"id", "name", "strasse", "plz", "ort", "breite": 48.2085, "laenge": 16.3721,
             "fahne": "aktiv"|"faellig"|"inaktiv", "status": {"code", "bezeichnung"}, "klassifizierung": {"code", "bezeichnung"}|null,
             "letzter_besuch": "2026-11-11"|null, "besuch_faellig_ab": "2026-12-11"|null, "besuchsintervall_tage": 30|null,
             "naechster_kontakt", "betreuer_id", "telefon"}],
 "ohne_koordinaten": [{"id", "name", "plz", "ort", "fahne"}]}
// TourVorschlagEingabe
{"firma_ids": [3, 8, 5], "start": {"breite": 48.2082, "laenge": 16.3738}|null, "rueckkehr": true}
// TourVorschlag
{"adapter": "test", "gesamt_km": 412.3, "dauer_minuten": 412.3, "rueckweg_km": 160.2|null,
 "stopps": [{"reihenfolge": 1, "firma": {"id", "name"}, "breite", "laenge", "km_vom_vorherigen", "minuten_vom_vorherigen"}],
 "ohne_koordinaten": [{"id", "name"}]}
// TourNeu
{"datum": "2027-01-10", "firma_ids": [3, 8, 5], "start_adresse": "Büro"|null, "start": {…}|null, "rueckkehr": true, "optimieren": false}
// TourAusgabe
{"id", "benutzer_id", "datum", "start_adresse", "route": {…TourVorschlag…, "start", "rueckkehr"}, "stopps": [{"id", "name"}], "erstellt_am"}
```

- **Fähnchen:** `inaktiv` = `firma.aktiv` false; `faellig` = aktiv, `besuchsintervall_tage` gesetzt und noch nie besucht bzw.
  letzter Besuch (jüngster Verlaufseintrag Art `besuch`) + Intervall ≤ heute; sonst `aktiv`. `besuchsintervall_tage` wird über
  `PATCH /firmen/{id}` gepflegt.
- **Koordinaten:** fehlende `geo_breite`/`geo_laenge` ergänzt der Worker stündlich (bzw. `POST /karte/geokodieren`). Für den
  Vorschlag werden fehlende Koordinaten zusätzlich nur für die Berechnung ermittelt.
- **Routenvorschlag:** Nächster Nachbar ab Start (ohne Start ab dem ersten Stopp der Eingabe) und 2-opt-Verbesserung auf
  der Luftlinie; deterministisch. Strecke/Zeit je Abschnitt vom Routing-Adapter (`test`: Luftlinie × 1,3, 60 km/h).
  Höchstens 50 Stopps. Firmen ohne Koordinaten hängt `POST /touren` am Ende an.
- `GEO_ADAPTER=test|nominatim` (`test`: feste Koordinaten je österreichischer PLZ), `ROUTING_ADAPTER=test|osrm`,
  `GEO_URL`, `ROUTING_URL` (Phase 6) → 503. `KARTE_KACHEL_URL` für die Kartenkacheln im Browser.

---

# Block P, Scheibe A: Projekte, Beteiligte, Provisionen, Forecast, Verlust [P-01] [P-02] [P-03] [P-04] [P-05] [P-06] [P-07] [P-11] [K-12] [K-21] [R-02] [R-03]

Grundlage: `docs/architektur.md` §3 (projekt*-Tabellen) und §11 (Migration 0003). Es gelten die Regeln aus Block K
(Auswahlwerte als `code`, Antworten `{"code","bezeichnung"}`, Seitenblättern `Seite[...]`, Fehler `{code, meldung, details}`).

**Zahlen:** Beträge und Prozente sind in Antworten **JSON-Zahlen** (`125000.0`, `35.5`). Eingaben als Zahl, höchstens
2 Nachkommastellen (sonst 422 `validierung`).

## Rechte und Sichtbarkeit [R-01] [R-02] [P-11]

- Lesen: angemeldet. **R-02:** Mit `firma.lesen_alle` alle Projekte, sonst nur Projekte, für die man **verantwortlich** ist,
  an denen man eine **Provision** hat oder an denen eine **sichtbare Firma beteiligt** ist. Nicht sichtbar → **404**.
- Schreiben (`POST`, `PATCH`, `PUT …/beteiligte`): Recht `projekt.bearbeiten` (GF, Verkauf, Innendienst; nicht externe Akquise).
- `PUT …/provisionen`: Recht **`provision.bearbeiten`** (neu ab 0003, Startwert nur GF). Lesen dürfen alle, die das Projekt sehen.
- Mit einem MCP-Token sind alle schreibenden Projekt-Endpunkte gesperrt (403 `mcp_nur_ueber_entwurf`, T-08).

## Endpunkte

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/projekte` | angemeldet, R-02 | 200 `Seite[ProjektAusgabe]` |
| POST | `/projekte` | `projekt.bearbeiten` | 201 `ProjektAusgabe`; 403; 404 (Firma nicht sichtbar); 422 |
| GET | `/projekte/{id}` | angemeldet, R-02 | 200 `ProjektAusgabe`; 404 |
| PATCH | `/projekte/{id}` | `projekt.bearbeiten`, R-02 | 200 `ProjektAusgabe`; 403; 404; 422 |
| PUT | `/projekte/{id}/beteiligte` | `projekt.bearbeiten`, R-02 | 200 `ProjektAusgabe`; 403; 404; 422 |
| PUT | `/projekte/{id}/provisionen` | `provision.bearbeiten`, R-02 | 200 `ProjektAusgabe`; 403; 404; 422 |
| GET | `/projekte/{id}/verlauf?seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[VerlaufAusgabe]` (wie `/firmen/{id}/verlauf`, nur Einträge mit `projekt_id`), neueste zuerst; 404 |
| GET | `/firmen/{id}/projekte` | angemeldet, R-02 | 200 `[FirmaProjekt]`; 404 (Firma nicht sichtbar) |
| GET | `/auswahllisten/{liste}/aehnliche?text=` | angemeldet | 200 `[{"id","code","bezeichnung","aehnlichkeit"}]` – ähnliche aktive Werte beim Tippen (z. B. Mitbewerber), 404 unbekannte Liste |

**Filter `GET /projekte`:** `phase` (Code, wiederholbar), `offen` (true = nur offene Phasen Anfrage…Lieferung, false = nur
Abgeschlossen/Verloren), `verantwortlich_id`, `firma_id` (Firma in beliebiger Rolle beteiligt), `lead_quelle` (Code),
`suche` (Teil von Name, Nummer oder Fremdreferenz), `sortierung` = `-erstellt_am` (Standard) | `erstellt_am` | `nummer` |
`name` | `wiedervorlage_am` | `vergabemonat` | `geaendert_am`, jeweils mit `-` absteigend; `seite`, `pro_seite` (max. 200).

## Projekt anlegen und ändern [P-03] [P-04] [P-05] [P-07] [K-12] [K-21] [Z-01]

```jsonc
// ProjektNeu (POST /projekte)
{"name": "Hallenbeleuchtung Nord",          // Pflicht
 "phase": "anfrage",                         // Pflicht, Liste projektphase [P-03]
 "verantwortlich_id": 3|null,                // Pflicht bei offener Phase [P-08] (aktiver Benutzer)
 "wiedervorlage_am": "2027-01-15"|null,      // Pflicht bei offener Phase [P-08]
 "wiedervorlage_notiz": null,
 "beschreibung": null, "fremdreferenz": null,
 "vertriebsweg": "direkt"|"elektriker"|null, // [P-04] direkt fakturiert / über Elektriker
 "lead_quelle": "messe"|null,                // [K-12] Liste lead_quelle
 "tippgeber_firma_id": null, "tippgeber_person_id": null,   // [K-21]
 "budgetpreis": 125000|null,                 // [P-05] >= 0
 "wahrscheinlichkeit_pct": 40|null,          // [P-05] ganze Zahl 0–100
 "marge_pct": 22.5|null,                     // [P-05] -100 bis 100
 "vergabemonat": "2027-03-17"|null,          // [P-05] wird IMMER auf den 1. des Monats gesetzt -> "2027-03-01"
 "umsetzung_von": null, "umsetzung_bis": null,   // [P-05] bis >= von
 "verlustgrund": null, "mitbewerber": null, "mitbewerber_vorschlag": null, "vergabepreis": null, "verlust_bemerkung": null,  // [P-07] siehe unten
 "firma_id": 5|null,                         // optional: diese Firma gleich als Beteiligte eintragen
 "firma_rolle": "auftraggeber"}              // Rolle dazu (Liste projektrolle, Standard auftraggeber)

// ProjektAenderung (PATCH): dieselben Felder ohne firma_id/firma_rolle, alle optional; nur gesendete Felder ändern sich.
// name und phase dürfen nicht null sein (422 validierung).
```

- **`nummer` wird nie angenommen** (Z-01, §11.1): Das System vergibt `P-JJJJ-NNN` je Geschäftsjahr (1.7.–30.6.), z. B.
  `P-2627-001`. Ein mitgeschicktes Feld `nummer` (POST oder PATCH) → **422 `validierung`** mit
  `details: [{"feld": "nummer", "fehler": "extra_forbidden", …}]`. Unbekannte Felder generell ebenso.
- **Pflicht nach dem Speichern** (geprüft auf den Werten *nach* der Änderung, daher auch beim Phasenwechsel):
  - offene Phase (`anfrage` … `lieferung`) ohne Verantwortlichen → **422 `verantwortlich_fehlt`**
  - offene Phase ohne Wiedervorlage → **422 `wiedervorlage_fehlt`**
  - Phase `verloren` ohne Verlustgrund → **422 `verlustgrund_fehlt`**

  `details: {"feld": "verantwortlich_id"|"wiedervorlage_am"|"verlustgrund", "phase": "anfrage"}`.
- **Phasenwechsel** [P-03]: `PATCH {"phase": "verhandlung"}`; `phase_seit` setzt die Datenbank auf heute.
  Abgeschlossen/Verloren brauchen keine Wiedervorlage (bleibt gespeichert, zählt aber nicht mehr).
- **Verlust** [P-07]: `PATCH {"phase": "verloren", "verlustgrund": "preis", "mitbewerber": "<code>"|null,
  "mitbewerber_vorschlag": "Neuer Mitbewerber"|null, "vergabepreis": 98000|null, "verlust_bemerkung": "…"|null}`.
  - `verlustgrund`-Codes (Startwerte 0003): `preis`, `technik`, `termin`, `kein_bedarf`, `beziehung_mitbewerber`, `sonstiges`.
  - `verlust_bemerkung` wird **kein Feld**, sondern ein Verlaufseintrag am Projekt (Art `notiz`, Betreff „Projekt verloren“),
    sichtbar unter `GET /projekte/{id}/verlauf`. Nur zusammen mit Phase `verloren` (sonst 422 `validierung`, `feld: verlust_bemerkung`).
  - `mitbewerber` = vorhandener Code der Liste `mitbewerber` (startet leer; leer heißt „unbekannt“).
- **Neuer Mitbewerber** [P-07] [R-03] (§11.3): `mitbewerber_vorschlag` ist ein Name (Text). Ablauf:
  1. Gibt es schon einen aktiven Wert mit gleichem Namen (Groß/Klein, Akzente und Leerzeichen egal) → wird direkt zugeordnet.
  2. Sonst mit Recht `felder.verwalten` → Wert wird angelegt und zugeordnet.
  3. Sonst → **Freigabe** `typ: auswahlwert_anlage`, `erforderliches_recht: felder.verwalten`, `bezug_tabelle: projekt`,
     `daten: {"liste": "mitbewerber", "bezeichnung": "…", "ziel_spalte": "mitbewerber_id", "weitere_bezuege": [projekt_ids]}`.
     `mitbewerber_id` bleibt leer; das Projekt zeigt `mitbewerber_vorschlag: {"freigabe_id", "bezeichnung"}`.
     Ist für denselben Namen schon eine Freigabe offen, entsteht **keine zweite**; das Projekt kommt in `weitere_bezuege`.
  - Gleichzeitig `mitbewerber` und `mitbewerber_vorschlag` → 422 `validierung`.
  - Ähnliche vorhandene Werte vorher anzeigen: `GET /auswahllisten/mitbewerber/aehnliche?text=…`.
- Verstößt eine Änderung trotz dieser Vorprüfungen gegen eine Regel der Datenbank (Trigger/CHECK), kommt
  **422 `validierung`** mit der Meldung der Datenbank und `details: {"constraint"}`, nie 409/500.
- Weitere 422-Codes: `auswahlwert_unbekannt` (`details: {"feld","liste","wert"}`), `benutzer_unbekannt` (Verantwortlicher
  fehlt oder inaktiv), `firma_unbekannt` / `person_unbekannt` (Tippgeber), `validierung` (z. B. `umsetzung_bis` vor `umsetzung_von`).
  `firma_id` einer nicht sichtbaren Firma → 404.

```jsonc
// ProjektAusgabe (Liste und Detail)
{"id": 7, "nummer": "P-2627-001", "fremdreferenz": null, "name": "Hallenbeleuchtung Nord", "beschreibung": null,
 "phase": {"code": "angebot", "bezeichnung": "Angebot"}, "phase_seit": "2026-12-22",
 "ist_offen": true, "ist_pipeline": true,          // aus projektphase.merkmale (Pipeline = Anfrage bis Verhandlung)
 "verantwortlich": {"id": 3, "kuerzel": "TVK", "name": "Viktor Probst"}|null,
 "vertriebsweg": {"code": "elektriker", "bezeichnung": "über Elektriker"}|null,          // [P-04]
 "rechnungsempfaenger": {"id": 9, "name": "Elektro Beispiel GmbH"}|null,                // [P-04] aus beteiligte
 "lead_quelle": {"code": "messe", "bezeichnung": "Messe"}|null,                          // [K-12]
 "tippgeber_firma": {"id", "name"}|null, "tippgeber_person": {"id", "name"}|null,      // [K-21]
 "budgetpreis": 125000.0|null, "wahrscheinlichkeit_pct": 40|null, "marge_pct": 22.5|null,
 "vergabemonat": "2027-03-01"|null, "umsetzung_von": null, "umsetzung_bis": null,     // [P-05]
 "gewichteter_umsatz": 50000.0|null,            // [P-06] „Gewichteter Umsatz (Budget × Wahrscheinlichkeit)“
 "erwartete_marge": 28125.0|null,               // [P-06] „Erwartete Marge (Budget × Marge %)“ – ungewichtet
 "erwartete_marge_gewichtet": 11250.0|null,     // [P-06] „Erwartete Marge gewichtet (× Wahrscheinlichkeit)“
 "ki_wahrscheinlichkeit_pct": null, "ki_begruendung": null, "ki_bewertet_am": null,   // [P-19] nur lesen, „KI-Schätzung“
 "wiedervorlage_am": "2027-01-15"|null, "wiedervorlage_notiz": null,
 "wiedervorlage_ueberfaellig": false,           // offene Phase und wiedervorlage_am < heute
 "verlustgrund": {"code": "preis", "bezeichnung": "Preis zu hoch"}|null,
 "mitbewerber": {"code", "bezeichnung"}|null,
 "mitbewerber_vorschlag": {"freigabe_id": 4, "bezeichnung": "Neuer Mitbewerber"}|null,   // offene Freigabe (§11.3)
 "vergabepreis": 98000.0|null,
 "beteiligte": [Beteiligung], "provisionen": [Provision],
 "erstellt_am": "…", "erstellt_von": {"id", "kuerzel", "name"}|null, "geaendert_am": "…"}
```

Die drei Forecast-Werte kommen aus der Sicht `v_projekt_forecast` und werden **nicht gespeichert**. Sie sind `null`,
solange Budget bzw. Wahrscheinlichkeit/Marge fehlen. Das Frontend zeigt sie getrennt mit den Beschriftungen oben und die
KI-Schätzung daneben, klar als solche gekennzeichnet.

## Beteiligte [P-01] [P-02] [P-04]

`PUT /projekte/{id}/beteiligte` **ersetzt die ganze Liste** (leere Liste = keine Beteiligten). Unveränderte Zeilen bleiben
unverändert (kein Protokolleintrag).

```jsonc
// Body
{"beteiligte": [
  {"firma_id": 5, "rolle": "auftraggeber", "ansprechpartner_id": 12|null, "ist_rechnungsempfaenger": false, "notiz": null},
  {"firma_id": 9, "rolle": "elektriker", "ansprechpartner_id": null, "ist_rechnungsempfaenger": true, "notiz": null}]}

// Beteiligung (in ProjektAusgabe.beteiligte, sortiert nach Rolle, dann Firmenname)
{"id": 3, "firma": {"id": 5, "name": "…"}, "rolle": {"code": "auftraggeber", "bezeichnung": "Auftraggeber"},
 "ansprechpartner": {"id": 12, "person_id": 4, "name": "Max Beispielmann"}|null,   // id = beschaeftigung.id
 "ist_rechnungsempfaenger": false, "notiz": null}
```

- `rolle`: Liste **`projektrolle`** (erweiterbar, R-03): `auftraggeber`, `architekt`, `planer`, `elektriker`, `lieferant` und
  später angelegte Werte. Eine Firma darf mehrere Rollen haben, dieselbe Kombination Firma + Rolle nur einmal
  (422 `beteiligung_doppelt`, `details: {"firma_id","rolle"}`).
- **Höchstens ein Rechnungsempfänger** je Projekt (P-04: fakturiert über diesen Elektriker) → sonst 422 `rechnungsempfaenger_mehrfach`.
- `ansprechpartner_id` = `beschaeftigung.id` einer Person **bei dieser Firma** (`GET /firmen/{id}/ansprechpartner`), sonst
  422 `ansprechpartner_ungueltig`.
- Unbekannte oder nicht sichtbare Firma → 422 `firma_unbekannt` (`details: {"firma_id"}`).

```jsonc
// FirmaProjekt (GET /firmen/{id}/projekte) [P-02] – je Projekt und Rolle eine Zeile, neueste Projekte zuerst
{"projekt_id": 7, "nummer": "P-2627-001", "name": "…", "rolle": {"code": "elektriker", "bezeichnung": "Elektriker"},
 "phase": {"code": "auftrag", "bezeichnung": "Auftrag"}, "ist_rechnungsempfaenger": true}
```

Ist die Firma sichtbar, sind es nach R-02 auch alle ihre Projekte.

## Provisionen [P-11]

`PUT /projekte/{id}/provisionen` **ersetzt die ganze Aufteilung** in einer Transaktion.

```jsonc
// Body
{"provisionen": [
  {"benutzer_id": 3, "partner_firma_id": null, "anteil_pct": 60},
  {"benutzer_id": null, "partner_firma_id": 9, "anteil_pct": 40}]}

// Provision (in ProjektAusgabe.provisionen)
{"id": 2, "benutzer": {"id", "kuerzel", "name"}|null, "partner_firma": {"id", "name"}|null, "anteil_pct": 60.0}
```

- Je Zeile **genau eines** von `benutzer_id` (Verkäufer) oder `partner_firma_id` (Partnerfirma), sonst 422 `validierung`.
  `anteil_pct` > 0 und ≤ 100, höchstens 2 Nachkommastellen.
- **Summe = 100 %** (geprüft von der Datenbank am Ende der Transaktion) → sonst **422 `provision_summe_ungueltig`**,
  `details: {"summe": 99.0}`. Nichts wird gespeichert.
- **Leere Liste ist erlaubt** (keine Aufteilung; die Marge geht dann zu 100 % an den Verantwortlichen, §11.6).
- Doppelter Verkäufer oder doppelte Partnerfirma → 422 `provision_doppelt`. Unbekannter Benutzer → 422 `benutzer_unbekannt`,
  unbekannte Firma → 422 `firma_unbekannt`.
- R-02: Wer eine Provision hat, sieht das Projekt (und dessen beteiligte Firmen), auch ohne `firma.lesen_alle`.

## Freigabe neuer Auswahlwerte [R-03] [P-07]

Neuer Freigabe-Typ **`auswahlwert_anlage`** (ab 0003). `GET /freigaben?typ=auswahlwert_anlage` funktioniert.

- Benachrichtigung `freigabe_offen` an alle aktiven Personen mit `felder.verwalten`. **Hat niemand dieses Recht**, geht sie an
  alle mit `benutzer.verwalten` (`art: recht_vergeben`, Titel „Recht felder.verwalten vergeben“, `bezug_tabelle: freigabe`). Diese Personen
  sehen die Freigabe selbst nicht (404), bis sie sich oder jemand anderem `felder.verwalten` geben.
- `POST /freigaben/{id}/entscheiden` (Recht `felder.verwalten`), Body wie bisher plus:

```jsonc
{"entscheidung": "freigeben"|"ablehnen", "kommentar": null,
 "auswahlwert_id": 17|null,     // vorhandenen Wert der Liste zuordnen statt neu anlegen (keine Doppeleinträge)
 "bezeichnung": "Korrigierter Name"|null}   // nur beim Neuanlegen: Name korrigieren
```

- Freigeben: Wert anlegen (Code aus dem Namen, z. B. `licht_mueller`) **oder** vorhandenen zuordnen; gibt es schon einen Wert
  mit gleichem Namen, wird dieser genommen. `ergebnis_tabelle: auswahlwert`, `ergebnis_id`. Danach wird `mitbewerber_id`
  in **allen** bezogenen Projekten (`bezug_id` + `daten.weitere_bezuege`) gesetzt, **sofern dort noch leer**.
- `auswahlwert_id` aus einer anderen Liste oder inaktiv → 422 `auswahlwert_unbekannt`.
- Ablehnen: kein Wert, Projekte bleiben ohne Mitbewerber; der Antragsteller wird benachrichtigt.

## Lead-Umwandlung mit Projekt [K-12] [K-21] [K-20]

`POST /leads/{id}/umwandeln` akzeptiert zusätzlich **`"projekt": ProjektNeu | null`** (ohne `firma_id`/`firma_rolle`).
Dafür ist zusätzlich `projekt.bearbeiten` nötig (sonst 403). Das Projekt wird über denselben Dienst wie `POST /projekte` angelegt:

- `lead_quelle`, `tippgeber_firma_id`, `tippgeber_person_id` werden **aus dem Lead übernommen**, wenn im Projekt nicht angegeben.
- Die (zugeordnete oder neue) Firma wird **Auftraggeber**; `lead.projekt_id` wird gesetzt.
- Bei Firmenvorschlag (ohne `firma.anlegen`) werden die Projektdaten vorab geprüft und in `freigabe.daten.projekt`
  gespeichert; das Projekt entsteht bei der Freigabe der Firma.
- `UmwandlungAntwort` hat zusätzlich `"projekt_id": 7|null`.
- Bei der Freigabe ist `erstellt_von` des Projekts die **entscheidende Person** (sie legt Firma und Projekt an); ihr
  `projekt.bearbeiten` wird dabei nicht gesondert geprüft (Prüfung war beim Einreichen).
- Dieselben 422-Codes wie `POST /projekte` (z. B. `wiedervorlage_fehlt`).

## Codes

| Liste / Feld | Codes |
|---|---|
| `projektphase` | `anfrage`, `lichtplanung`, `angebot`, `verhandlung` (offen, Pipeline), `auftrag`, `lieferung` (offen), `abgeschlossen`, `verloren` (geschlossen) |
| `projektrolle` (erweiterbar) | `auftraggeber`, `architekt`, `planer`, `elektriker`, `lieferant` |
| `vertriebsweg` | `direkt`, `elektriker` |
| `verlustgrund` (erweiterbar) | `preis`, `technik`, `termin`, `kein_bedarf`, `beziehung_mitbewerber`, `sonstiges` |
| `mitbewerber` (erweiterbar) | startet leer |
| `foerderprogramm` | `sonstiges` (ab 0003; Förderungen folgen in einer späteren Scheibe) |
| `freigabe.typ` | zusätzlich `auswahlwert_anlage` |
| Benachrichtigung `art` | zusätzlich `recht_vergeben` |

## Neue Fehlercodes (Block P, Scheibe A)

| HTTP | code |
|---|---|
| 403 | `keine_berechtigung` (`projekt.bearbeiten` / `provision.bearbeiten`), `mcp_nur_ueber_entwurf` |
| 404 | `nicht_gefunden` (Projekt nach R-02 nicht sichtbar) |
| 422 | `verantwortlich_fehlt`, `wiedervorlage_fehlt`, `verlustgrund_fehlt`, `beteiligung_doppelt`, `rechnungsempfaenger_mehrfach`, `ansprechpartner_ungueltig`, `provision_summe_ungueltig`, `provision_doppelt`, `auswahlwert_unbekannt`, `benutzer_unbekannt`, `firma_unbekannt`, `person_unbekannt`, `validierung` |

**Bewusst noch nicht in Scheibe A:** Energie/CO₂ (P-16), KI-Bewertung auslösen (P-19), Wiedervorlage-Liste und Ampel (P-08/P-09),
Nachkalkulation (P-10), Ausschreibungen, Förderungen, Aufgaben, Reklamationen. MCP: Die Werkzeuge kennen noch keine Projekte.

---

# Block P, Scheibe B: Wiedervorlagen, Ampel, Einstellungen, Rechnungen, Nachkalkulation, Ausschreibungen, Projektdokumente, Aufgaben [P-08] [P-09] [P-10] [P-12] [P-13] [P-14] [R-01] [R-02] [T-06] [T-08]

Grundlage: `docs/architektur.md` §3, §5, §7 und §11 (11.2, 11.4, 11.6, 11.9). Es gelten die Regeln aus Scheibe A
(Codes statt IDs für Auswahlwerte, Beträge als JSON-Zahl, Eingaben höchstens 2 Nachkommastellen, `Seite[...]`,
Fehler `{code, meldung, details}`, unbekannte Felder → 422 `validierung`/`extra_forbidden`). Mit einem MCP-Token sind
alle schreibenden Endpunkte dieser Scheibe gesperrt (403 `mcp_nur_ueber_entwurf`, T-08).

## Endpunkte

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/wiedervorlagen?benutzer=&faellig_bis=&alle=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[WiedervorlageEintrag]` |
| GET | `/auswertungen/pipeline-ampel?benutzer=` | `auswertung.alle` (alle Verkäufer) oder `auswertung.eigene` (nur eigene Zeile) | 200 `PipelineAmpel`; 403 |
| GET | `/einstellungen` | angemeldet | 200 `[Einstellung]` |
| GET | `/einstellungen/{schluessel}` | angemeldet | 200 `Einstellung`; 404 |
| PATCH | `/einstellungen/{schluessel}` | `einstellungen.verwalten` | 200 `Einstellung`; 403; 404; 422 |
| GET | `/rechnungen?projekt_id=&firma_id=&art=&gj=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Rechnung]` |
| GET | `/rechnungen/{id}` | angemeldet, R-02 | 200 `Rechnung`; 404 |
| POST | `/rechnungen` | `rechnung.bearbeiten` (+ `preise.ek_sehen` bei `eingang`) | 201 `Rechnung`; 403; 409 `rechnung_doppelt`; 422 |
| PATCH | `/rechnungen/{id}` | wie POST | 200 `Rechnung`; 403; 404; 409; 422 |
| DELETE | `/rechnungen/{id}` | wie POST | 204; 403; 404 |
| GET | `/projekte/{id}/nachkalkulation` | angemeldet, R-02 | 200 `Nachkalkulation`; 404 |
| GET | `/ausschreibungen?projekt_id=&offen=&frist_bis=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Ausschreibung]` |
| GET | `/ausschreibungen/{id}` | angemeldet, R-02 | 200 `Ausschreibung`; 404 |
| POST | `/ausschreibungen` | `projekt.bearbeiten`, R-02 | 201 `Ausschreibung`; 403; 422 |
| PATCH | `/ausschreibungen/{id}` | `projekt.bearbeiten`, R-02 | 200 `Ausschreibung`; 403; 404; 422 |
| GET | `/aufgaben?meine=&verantwortlich_id=&offen=&faellig_bis=&projekt_id=&firma_id=&art=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Aufgabe]` |
| GET | `/aufgaben/{id}` | angemeldet, R-02 | 200 `Aufgabe`; 404 |
| POST | `/aufgaben` | `projekt.bearbeiten` (mit Projekt) bzw. `firma.bearbeiten` (nur Firma) | 201 `Aufgabe`; 403; 422 |
| PATCH | `/aufgaben/{id}` | wie POST (für den Stand nach der Änderung) | 200 `Aufgabe`; 403; 404; 422 |
| POST | `/aufgaben/{id}/erledigt` | wie POST | 200 `Aufgabe`; 403; 404 |
| POST | `/dokumente` | `firma.bearbeiten` (mit Firma) bzw. **`projekt.bearbeiten` (nur Projekt)** | wie Block K (P-13) |
| GET | `/dokumente?projekt_id=` | angemeldet, R-02 | wie Block K; 404, wenn das Projekt nicht sichtbar ist |

## Wiedervorlagen [P-08]

Tägliche Liste je Verkäufer aus der Sicht `v_wiedervorlage` (nur **offene** Projekte, Anfrage bis Lieferung).

- `benutzer` = `benutzer.id` des Verantwortlichen, **Standard: die eigene id**. `alle=true` = alle Verantwortlichen.
- `faellig_bis` (JJJJ-MM-TT), **Standard: heute**. Es erscheinen Projekte mit `wiedervorlage_am <= faellig_bis`.
- Sortierung: `wiedervorlage_am` aufsteigend (überfällige zuerst), dann Nummer. `pro_seite` Standard 100, max. 500.
- R-02: nur sichtbare Projekte (fremde Wiedervorlagen nur mit `firma.lesen_alle` oder wenn man das Projekt sieht).
- Erledigt wird ein Eintrag, indem `wiedervorlage_am` per `PATCH /projekte/{id}` in die Zukunft gesetzt wird.

```jsonc
// WiedervorlageEintrag
{"projekt_id": 7, "nummer": "P-2627-001", "name": "Hallenbeleuchtung Nord",
 "phase": {"code": "angebot", "bezeichnung": "Angebot"},
 "verantwortlich": {"id": 3, "kuerzel": "TVK", "name": "Viktor Probst"},
 "auftraggeber": {"id": 5, "name": "…"}|null,          // erste beteiligte Firma mit Rolle auftraggeber
 "wiedervorlage_am": "2026-12-19", "wiedervorlage_notiz": "Angebot nachfassen"|null,
 "ueberfaellig": true,               // wiedervorlage_am < heute
 "ueberfaellig_tage": 3,             // heute - wiedervorlage_am (0 = heute fällig, negativ = später)
 "budgetpreis": 125000.0|null}
```

**Worker-Job `wiedervorlagen` (täglich 06:00, Stichtag = heute):**
- Je Verkäufer mit mindestens einer fälligen Wiedervorlage (`wiedervorlage_am <= Stichtag`) **eine** Benachrichtigung
  `art: wiedervorlage_faellig`, Titel „N Wiedervorlagen fällig“, `bezug_tabelle: null`,
  Schlüssel `wv_faellig:{benutzer_id}:{stichtag}`.
- **Warnung an alle aktiven Personen mit `bericht.empfangen`** (Startwert: Geschäftsführung), wenn
  `Stichtag − wiedervorlage_am > einstellung.wiedervorlage_warnung_tage` (Startwert 0 ab Migration 0004, also ab dem 1. überfälligen Tag; vorher 3, Befund B-1 Abnahme Block P):
  `art: wiedervorlage_ueberfaellig`, `bezug_tabelle: projekt`, `bezug_id`, Schlüssel
  `wv_warnung:{projekt_id}:{wiedervorlage_am}:{empfaenger_id}` (§11.2). Je Wiedervorlage-Datum und Empfänger genau
  einmal; wird die Wiedervorlage verschoben und ist wieder überfällig, kommt eine neue Warnung. Ist die Einstellung leer,
  gibt es keine Warnung.
- Mehrfaches Ausführen am selben Tag erzeugt keine Dubletten. Lesen über `GET /benachrichtigungen` (Block K).

## Pipeline-Ampel [P-09]

Je Verkäufer (`benutzer.ist_verkaeufer`) aus der Sicht `v_pipeline_ampel`. Mit `auswertung.alle` alle Verkäufer
(optional `benutzer=` zum Filtern), mit nur `auswertung.eigene` nur die eigene Zeile (leer, wenn man kein Verkäufer
ist), ohne beides 403 `keine_berechtigung`.

```jsonc
// PipelineAmpel
{"schwelle_rot": 3|null,            // einstellung.ampel_rot_ab_ueberfaellig
 "verkaeufer": [
  {"benutzer": {"id": 3, "kuerzel": "TVK", "name": "Viktor Probst"},
   "anzahl_pipeline": 4,            // Anfrage bis Verhandlung (Startwert Frage 13, Anzeige standardmäßig)
   "volumen_pipeline": 380000.0,    // Summe Budget
   "volumen_pipeline_gewichtet": 152000.0,   // Summe Budget × Wahrscheinlichkeit
   "anzahl_offen": 6,               // inkl. Auftrag/Lieferung (eigene Zeile „Auftrag/Lieferung“ = offen − pipeline)
   "volumen": 520000.0, "volumen_gewichtet": 292000.0,
   "anzahl_ueberfaellig": 3,        // überfällige Wiedervorlagen aller offenen Projekte
   "rot": true}]}                   // anzahl_ueberfaellig >= schwelle_rot; false, wenn keine Schwelle festgelegt
```

Sortierung nach Kürzel. Die Schwelle ändert man über `PATCH /einstellungen/ampel_rot_ab_ueberfaellig`.

## Einstellungen [P-08] [P-09] [P-16] [P-18] [P-19] [A-03] [A-08] [T-06]

```jsonc
// Einstellung
{"schluessel": "ampel_rot_ab_ueberfaellig", "wert": 3|null, "beschreibung": "…", "kennungen": "P-09",
 "geaendert_am": "…", "geaendert_von": {"id", "kuerzel", "name"}|null,
 "startwert_unbestaetigt": true}    // wert gesetzt, aber noch nie von einer Person gespeichert (§11.2) -> Hinweis „Startwert – noch nicht bestätigt“

// PATCH /einstellungen/{schluessel}
{"wert": 4}                         // null = „nicht festgelegt“
```

- Auch ein **unveränderter** Wert wird gespeichert und gilt dann als bestätigt (`geaendert_von` gesetzt, Protokoll T-06).
- Typprüfung je Schlüssel (sonst 422 `validierung`, `details: {"feld": "wert", "schluessel"}`):

| Schlüssel | Typ |
|---|---|
| `ampel_rot_ab_ueberfaellig` | ganze Zahl ≥ 1 |
| `wiedervorlage_warnung_tage` | ganze Zahl ≥ 0 |
| `garantie_monate_standard`, `nachfass_tage`, `backup_aufbewahrung_tage` | ganze Zahl ≥ 0 bzw. ≥ 1 (nachfass, backup) – **`nachfass_tage` ab 0005: Liste, siehe Block A** |
| `mindestmarge_pct` | Zahl −100 … 100 – **ab 0005: 0 … 100, nicht null, siehe Block A** |
| `co2_faktor_g_kwh_standard` | Zahl ≥ 0 |
| `ki_bewertung_nachts` | true/false |
| `foerderung_erinnerung_tage` (ab 0004) | Liste ganzer Zahlen 0 … 365, nicht leer, ohne Doppelte; gespeichert absteigend (`typ: liste_ganzzahl`) |
| `garantie_erinnerung_tage` (ab 0004) | ganze Zahl ≥ 0 |

## Rechnungen [P-10] [R-02]

Manuelle Erfassung von Kunden- (`ausgang`) und Lieferantenrechnungen (`eingang`), `quelle` immer `manuell`.

```jsonc
// RechnungNeu (POST)
{"art": "ausgang"|"eingang", "nummer": "RE-2026-0042", "firma_id": 5, "projekt_id": 7|null,
 "rechnungsdatum": "2026-12-01", "betrag_netto": 12500.00}      // negativ = Gutschrift, 0 nicht erlaubt
// RechnungAenderung (PATCH): nummer, firma_id, projekt_id, rechnungsdatum, betrag_netto (alle optional); art ist fest.

// Rechnung
{"id": 1, "art": "ausgang", "nummer": "RE-2026-0042", "firma": {"id": 5, "name": "…"},
 "projekt": {"id": 7, "nummer": "P-2627-001", "name": "…"}|null,
 "rechnungsdatum": "2026-12-01", "betrag_netto": 12500.0, "ist_gutschrift": false,
 "geschaeftsjahr": 2026,              // Startjahr des Geschäftsjahres 1.7.–30.6. (2026 = 1.7.2026–30.6.2027, B-03)
 "quelle": "manuell", "erstellt_am": "…", "geaendert_am": "…"}
```

- **Eindeutig je Art, Firma und Nummer.** Doppelt → **409 `rechnung_doppelt`**, `details: {"rechnung_id"}`.
- **R-02:** Ohne `preise.ek_sehen` sind Eingangsrechnungen unsichtbar (Liste ohne sie, Einzelabruf 404) und nicht
  anlegbar (403 `keine_berechtigung`, `details: {"recht": "preise.ek_sehen"}`).
- Sichtbar ist eine Rechnung, wenn ihre Firma (R-02) oder ihr Projekt sichtbar ist.
- `firma_id` unbekannt/nicht sichtbar → 422 `firma_unbekannt`; `projekt_id` unbekannt/nicht sichtbar → 422 `projekt_unbekannt`;
  `betrag_netto` 0 → 422 `validierung`.
- Filter: `art`, `projekt_id`, `firma_id`, `gj` (Startjahr des Geschäftsjahres, z. B. `2026` für 1.7.2026–30.6.2027). Sortierung: Rechnungsdatum absteigend.
- `DELETE` nur für Fehleingaben; das Protokoll (T-06) hält die gelöschte Rechnung fest.

## Nachkalkulation [P-10] [P-11]

`GET /projekte/{id}/nachkalkulation` aus `v_nachkalkulation` und `v_nachkalkulation_verkaeufer` (§11.6).

```jsonc
{"projekt_id": 7, "nummer": "P-2627-001",
 "kundenrechnungen": 20000.0,          // Summe ausgang
 "lieferantenrechnungen": 14000.0,      // Summe eingang; FEHLT ohne preise.ek_sehen (Block R, §14.13 E1; früher null)
 "materialmarge": 6000.0,               // Kunden − Lieferanten; FEHLT ohne preise.ek_sehen (§14.13 E1)
 "ek_sichtbar": true,                   // false ohne preise.ek_sehen
 "aufteilung": [                         // Provisionsaufteilung; ohne Provisionszeilen 100 % beim Verantwortlichen
   {"benutzer": {"id", "kuerzel", "name"}|null, "partner_firma": {"id", "name"}|null, "anteil_pct": 60.0,
    "materialmarge_anteil": 3600.0, "zuordnung": "provision"|"verantwortlich"}],   // materialmarge_anteil FEHLT ohne preise.ek_sehen (§14.13 E1)
 "rechnungen": [Rechnung]}               // die Rechnungen des Projekts (ohne eingang, wenn ek nicht sichtbar)
```

Ohne Provision und ohne Verantwortlichen ist `aufteilung` leer (Marge „nicht zugeordnet“).

Kommt in `rechnungen` nur `ausgang` oder nur `eingang` vor, sind `materialmarge` und `materialmarge_anteil` vorläufig. Die API ändert die Werte nicht, die Oberfläche kennzeichnet sie bei `ek_sichtbar: true` (§15.14).

## Ausschreibungen [P-12]

```jsonc
// AusschreibungNeu (POST)
{"projekt_id": 7, "bezeichnung": "LV Beleuchtung Halle 3", "ausschreibende_firma_id": 5|null,
 "abgabefrist": "2027-01-20T12:00:00+01:00",
 "erinnerung_tage_vorher": [7, 2],      // optional, Standard [7, 2]; je 0–365, ohne Doppelte (0 = am Tag der Frist), absteigend gespeichert
 "notiz": null}
// AusschreibungAenderung (PATCH): bezeichnung, ausschreibende_firma_id, abgabefrist, erinnerung_tage_vorher,
//   abgegeben_am ("2027-01-19T10:00:00+01:00" | null), notiz. projekt_id ist fest.

// Ausschreibung
{"id": 1, "projekt": {"id": 7, "nummer": "P-2627-001", "name": "…"},
 "bezeichnung": "…", "ausschreibende_firma": {"id": 5, "name": "…"}|null,
 "abgabefrist": "…", "erinnerung_tage_vorher": [7, 2], "abgegeben_am": null, "notiz": null,
 "tage_bis_frist": 12,                  // Datum der Frist − heute (negativ = abgelaufen)
 "status": "offen"|"abgegeben"|"frist_abgelaufen", "erstellt_am": "…", "geaendert_am": "…"}
```

- Filter: `projekt_id`, `offen=true` (nicht abgegeben), `frist_bis` (Datum). Sortierung: Abgabefrist aufsteigend.
- `ausschreibende_firma_id` unbekannt → 422 `firma_unbekannt`; `projekt_id` → 422 `projekt_unbekannt`.

**Worker-Job `fristen` (täglich 06:05):** Für jede nicht abgegebene Ausschreibung mit offenem Fristdatum ≥ Stichtag
erinnert er den **Verantwortlichen des Projekts**, sobald `Frist − Stichtag <= n` für ein `n` aus
`erinnerung_tage_vorher` gilt (bei mehreren erreichten Stufen nur die kleinste, z. B. nach einem ausgefallenen Lauf).
`art: ausschreibung_frist`, `bezug_tabelle: ausschreibung`, Schlüssel
`ausschreibung:{id}:{frist_datum}:{n}:{empfaenger_id}` (verschobene Frist = neue Erinnerungen). Nach Abgabe keine
Erinnerung mehr. Projekt ohne Verantwortlichen → keine Erinnerung. Förderungen (P-17) und Garantie (P-18) folgen.

## Projektdokumente [P-13]

Wie Block K (`POST /dokumente` multipart): Mit **nur `projekt_id`** (ohne `firma_id`) ist das Recht
**`projekt.bearbeiten`** nötig (§11.9), mit `firma_id` weiterhin `firma.bearbeiten`. Kategorien (Liste
`dokumentkategorie`): `plan`, `lichtberechnung`, `foto`, `datenblatt` (dazu `lieferanten_pdf`, `sonstiges`).
`GET /dokumente?projekt_id=` liefert die Dokumente des Projekts; nicht sichtbares Projekt → 404.

## Aufgaben und Termine [P-14]

Eigene Liste (nicht in „Heute anrufen“ oder der Wiedervorlagenliste); die Oberfläche zeigt sie in „Meine
Wiedervorlagen & Aufgaben“ neben den Wiedervorlagen.

```jsonc
// AufgabeNeu (POST)
{"art": "aufgabe"|"termin", "titel": "Lichtberechnung schicken",
 "beschreibung": null, "faellig_am": "2027-01-10"|null,       // Aufgabe
 "beginn": "2027-01-12T09:00:00+01:00"|null, "ende": "…"|null, "ort": null,   // Termin: beginn Pflicht
 "verantwortlich_id": 3|null,          // Standard: man selbst (aktiver Benutzer)
 "projekt_id": 7|null, "firma_id": 5|null,   // mindestens eines
 "person_id": 4|null}
// AufgabeAenderung (PATCH): dieselben Felder optional, dazu "erledigt": true|false (false = wieder öffnen).

// Aufgabe
{"id": 1, "art": "termin", "titel": "…", "beschreibung": null, "faellig_am": null,
 "beginn": "…", "ende": "…", "ort": null,
 "faellig": "2027-01-12",              // faellig_am bzw. Datum von beginn
 "ueberfaellig": false,                // offen und faellig < heute
 "verantwortlich": {"id", "kuerzel", "name"},
 "projekt": {"id", "nummer", "name"}|null, "firma": {"id", "name"}|null, "person": {"id", "name"}|null,
 "erledigt_am": null, "erledigt": false,
 "outlook_event_id": null, "outlook_sync_am": null,   // nur lesen, Abgleich folgt (P-15, Scheibe C)
 "erstellt_am": "…", "erstellt_von": {…}|null, "geaendert_am": "…"}
```

- Filter: `meine=true` (Verantwortlicher = man selbst), `verantwortlich_id`, `offen=true|false`, `faellig_bis` (Datum,
  über `faellig`), `projekt_id`, `firma_id`, `art`. Sortierung: offene zuerst, `faellig` aufsteigend (ohne Datum zuletzt).
- Sichtbar (R-02): Projekt sichtbar oder Firma sichtbar oder man ist selbst verantwortlich.
- 422: `bezug_fehlt` (weder Projekt noch Firma), `beginn_fehlt` (Termin ohne Beginn), `zeitraum_ungueltig` (Ende vor Beginn),
  `projekt_unbekannt`, `firma_unbekannt`, `person_unbekannt`, `benutzer_unbekannt`.
- `POST /aufgaben/{id}/erledigt` setzt `erledigt_am` (bleibt beim zweiten Aufruf unverändert).

## MCP-Werkzeuge (lesend) [T-08] [P-08]

| Werkzeug | Parameter | REST-Aufruf | Antwort |
|---|---|---|---|
| `projekt_suchen` | `text` | `GET /projekte?suche=&pro_seite=10` | `{"treffer": [{id, nummer, name, phase, verantwortlich, wiedervorlage_am, budgetpreis}]}` |
| `meine_wiedervorlagen` | `datum` (optional, JJJJ-MM-TT) | `GET /wiedervorlagen[?faellig_bis=]` | `{"gesamt", "wiedervorlagen": [{projekt_id, nummer, name, wiedervorlage_am, notiz, ueberfaellig_tage}]}` |

Beide mit `readOnlyHint` und den Rechten des Nutzers (R-02).

## Neue Fehlercodes (Block P, Scheibe B)

| HTTP | code |
|---|---|
| 403 | `keine_berechtigung` (`rechnung.bearbeiten`, `preise.ek_sehen`, `einstellungen.verwalten`, `auswertung.*`, `projekt.bearbeiten`, `firma.bearbeiten`) |
| 404 | `nicht_gefunden` (Rechnung, Ausschreibung, Aufgabe, Einstellung, Projekt) |
| 409 | `rechnung_doppelt` |
| 422 | `projekt_unbekannt`, `firma_unbekannt`, `person_unbekannt`, `benutzer_unbekannt`, `bezug_fehlt`, `beginn_fehlt`, `zeitraum_ungueltig`, `validierung` |

Benachrichtigung `art` zusätzlich: `wiedervorlage_faellig`, `wiedervorlage_ueberfaellig`, `ausschreibung_frist`.

---

# Block P, Scheibe C: Outlook-Kalender, Energie/CO₂ und Referenzliste, Förderungen, Reklamationen, KI-Abschlusschance, Adapter-Status [P-15] [P-16] [P-17] [P-18] [P-19] [P-01] [P-14] [R-01] [R-02] [R-03] [T-06] [T-08]

Grundlage: `docs/architektur.md` §2, §7, §11.2, §11.3, §11.5, §11.7, §11.8, §11.9. Es gelten die Regeln aus Scheibe A/B
(Codes statt IDs, Beträge als JSON-Zahl, `Seite[...]`, Fehler `{code, meldung, details}`, unbekannte Felder → 422).
Mit einem MCP-Token sind alle schreibenden Endpunkte gesperrt (403 `mcp_nur_ueber_entwurf`, T-08).

## Endpunkte

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/system/adapter` | angemeldet | 200 `AdapterStatus` |
| DELETE | `/aufgaben/{id}` | wie PATCH (`projekt.bearbeiten` mit Projekt, sonst `firma.bearbeiten`) | 204; 403; 404 |
| POST | `/integrationen/outlook/kalender/abgleichen` | angemeldet | 200 `KalenderAbgleich`; 409 `nicht_verbunden`; 503 `m365_nicht_konfiguriert` |
| PATCH | `/projekte/{id}` (neue Felder P-16) | `projekt.bearbeiten` | wie Scheibe A |
| GET | `/referenzliste?format=json\|xlsx\|pdf` | angemeldet, R-02 | 200 JSON `Referenzliste` bzw. Datei (Download) |
| POST | `/projekte/{id}/ki-bewertung` | `projekt.bearbeiten`, R-02 | 200 `ProjektAusgabe`; 403; 404; 503 `ki_nicht_konfiguriert` |
| GET | `/foerderungen?projekt_id=&status=&frist_bis=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Foerderung]` |
| GET | `/foerderungen/{id}` | angemeldet, R-02 | 200 `Foerderung`; 404 |
| POST | `/foerderungen` | `projekt.bearbeiten`, R-02 | 201 `Foerderung`; 403; 422 |
| PATCH | `/foerderungen/{id}` | `projekt.bearbeiten`, R-02 | 200 `Foerderung`; 403; 404; 422 |
| GET | `/reklamationen?projekt_id=&firma_id=&art=&status=&offen=&verantwortlich_id=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Reklamation]` |
| GET | `/reklamationen/{id}` | angemeldet, R-02 | 200 `Reklamation`; 404 |
| POST | `/reklamationen` | `projekt.bearbeiten` (§11.9) | 201 `Reklamation`; 403; 422 |
| PATCH | `/reklamationen/{id}` | `projekt.bearbeiten` | 200 `Reklamation`; 403; 404; 422 |
| POST | `/dokumente` (neu: Formfeld `reklamation_id`) | `firma.bearbeiten` mit `firma_id`, sonst `projekt.bearbeiten` | wie Block K; 404, wenn die Reklamation nicht sichtbar ist |
| GET | `/dokumente?reklamation_id=` | angemeldet, R-02 | wie Block K; 404, wenn die Reklamation nicht sichtbar ist |
| POST | `/verlauf` (geändert) | `firma.bearbeiten` mit `firma_id`; **nur `projekt_id`: `projekt.bearbeiten`** | wie Block K |
| POST | `/auswahllisten/{liste}/werte` | `felder.verwalten` | 201 `Auswahlwert`; 403; 404; 409 `auswahlwert_doppelt`; 422 `liste_nicht_erweiterbar` |
| POST | `/auswahllisten/{liste}/vorschlaege` | angemeldet | 200 `WertVorschlagErgebnis`; 404; 422 `liste_nicht_erweiterbar` |

## Adapter-Status (Testmodus sichtbar) [T-03] [K-14] bis [K-20] [P-15] [P-19]

`GET /system/adapter` zeigt jeder angemeldeten Person, welche Anbindung aktiv ist und ob sie im Testmodus läuft.
**Es werden nie Zugangsdaten, Schlüssel, Tokens oder URLs ausgegeben**, nur die Namen der gewählten Adapter.

```jsonc
// AdapterStatus
{"adapter": [
  {"dienst": "m365", "bezeichnung": "Outlook / Microsoft 365 (E-Mail, Kalender)", "adapter": "test",
   "testmodus": true,      // Beispieldaten, keine Verbindung nach außen
   "bereit": true,         // false = gewählt, aber noch nicht eingerichtet (Aufrufe ergeben 503) oder unbekannt
   "kennungen": "K-14, P-15"}, …]}
```

Dienste in dieser Reihenfolge: `m365` (test/graph), `mailversand` (test/smtp/graph), `ki` (test/ollama/anthropic),
`transkription` (test/whisper_lokal), `telefon` (test/tel_link/Anlage), `website` (`hmac`, bereit nur mit
`WEBSITE_SECRET`, sonst `adapter: "nicht_konfiguriert"`), `vies` (test/vies), `recherche` (test/web),
`geo` (test/nominatim), `routing` (test/osrm). Unbekannter Wert in der Umgebung → `bereit: false`, `testmodus: false`.
- **[A-06] (Block A, Scheibe C):** Nur der Eintrag `ki` hat zusätzlich `"dokumente_extern": true|false` (Wert von `KI_DOKUMENTE_EXTERN`; Lieferanten-PDFs dürfen nur mit `true` an einen externen KI-Dienst). Bei allen anderen Einträgen fehlt das Feld. Die Kennungen von `ki` sind `K-15, K-21, P-19, A-06`.

## Outlook-Kalender [P-15] (§11.7)

Abgeglichen werden **nur Aufgaben und Termine des CRM**, deren Verantwortlicher sein Outlook verbunden hat
(`POST /integrationen/outlook/verbinden`, Block K). Ein Termin wird ein Kalendereintrag (Beginn/Ende), eine Aufgabe mit
`faellig_am` ein ganztägiger Eintrag; Aufgaben ohne Datum werden nicht abgeglichen. Termine, die nur in Outlook
entstehen, kommen nicht ins CRM. Erledigte Aufgaben bleiben in Outlook stehen (werden aber nicht neu angelegt).

- **Takt:** Worker-Job `outlook_abgleich` alle 10 Minuten (Mail K-14 + Kalender P-15); sofort für das eigene Konto mit
  `POST /integrationen/outlook/kalender/abgleichen`:
  ```jsonc
  // KalenderAbgleich
  {"angelegt": 1,              // neu in Outlook angelegt
   "aktualisiert": 0,          // CRM-Änderung nach Outlook geschrieben
   "uebernommen": 1,           // Outlook-Änderung ins CRM übernommen (wird protokolliert, T-06)
   "konflikte": 0,             // beide geändert, jüngere Änderung hat gewonnen
   "in_outlook_geloescht": 0,  // Eintrag in Outlook gelöscht -> Aufgabe bleibt, Verknüpfung gelöst
   "geloescht_nachgeholt": 0}  // ausstehende Löschungen in Outlook nachgeholt
  ```
- **Beide Richtungen, jüngere Änderung gewinnt:** Im CRM geändert = `geaendert_am > outlook_sync_am`; in Outlook geändert =
  anderer changeKey. Sind beide geändert, gewinnt die jüngere Änderung (`lastModifiedDateTime` gegen `geaendert_am`).
  Gewinnt Outlook, steht der überschriebene CRM-Stand im Änderungsprotokoll (`alt`). Gewinnt das CRM, steht der
  überschriebene Outlook-Stand im Text der Benachrichtigung. Der Verantwortliche bekommt in beiden Fällen
  `art: kalender_konflikt`, `bezug_tabelle: aufgabe`, Schlüssel `kal_konflikt:{aufgabe_id}:{changeKey}`.
- **In Outlook gelöscht:** Die Aufgabe bleibt, `outlook_event_id` und `outlook_aenderung` werden geleert (kein Merker,
  §11.11), `outlook_sync_am` = Zeitpunkt der Lösung. Hinweis `art: kalender_geloescht`, Schlüssel
  `kal_geloescht:{aufgabe_id}:{event_id}`. Neu in Outlook eingetragen wird eine offene Aufgabe mit Datum ohne Verknüpfung
  nur, wenn `outlook_sync_am` leer ist oder `geaendert_am > outlook_sync_am`, also erst nach einer Änderung im CRM
  (sonst käme der gelöschte Eintrag nach 10 Minuten zurück).
- **`DELETE /aufgaben/{id}`** löscht die Aufgabe (Protokoll T-06 behält sie) und danach den Outlook-Eintrag. Ist Outlook
  nicht erreichbar oder nicht eingerichtet, antwortet die API trotzdem 204; der Job holt das Löschen nach: Er liest das
  Änderungsprotokoll seit dem letzten erfolgreichen Lauf (`benutzer_verbindung.kalender_nachgeholt_bis`, sonst
  `verbunden_am`, minus 15 Minuten Überlappung). Der Stand wird nur weitergesetzt (auf die Startzeit des Laufs), wenn alle
  Löschungen gelungen sind; ein nicht mehr vorhandener Eintrag gilt als gelöscht. Auch ein Ausfall über Tage wird so
  nachgeholt (§11.11). `kalender_nachgeholt_bis` erzeugt keinen Protokolleintrag (T-06).
- **Wechsel des Verantwortlichen** (`PATCH /aufgaben/{id}` mit neuem `verantwortlich_id`): Der Eintrag wird im alten
  Kalender gelöscht (wie oben, mit Nachholen) und beim nächsten Abgleich im neuen angelegt. `outlook_event_id` ist danach `null`.
- **Protokoll ohne Rauschen (T-06):** Ein Abgleich ohne fachliche Änderung erzeugt keinen Eintrag. Einmalig protokolliert
  wird das Verknüpfen (`outlook_event_id` gesetzt), weil das Nachholen von Löschungen diese Spalte aus dem Protokoll liest (§11.7).
- `Aufgabe.outlook_event_id`/`outlook_sync_am` bleiben nur lesbar.
- **Testmodus:** `M365_ADAPTER=test` führt einen JSON-Kalender je Konto (Datei `M365_TEST_KALENDER`, Standard
  `<DATEIEN_VERZEICHNIS>/m365_test_kalender.json`) mit simuliertem changeKey, Änderungszeit und Löschung.
  `graph` → 503 `m365_nicht_konfiguriert` bis Phase 6.

## Energie und CO₂, Referenzliste [P-16] (§11.2)

`POST /projekte` und `PATCH /projekte/{id}` nehmen zusätzlich (nicht bei der Lead-Umwandlung):

```jsonc
{"verbrauch_alt_kwh_jahr": 120000|null,   // >= 0, 2 Nachkommastellen
 "verbrauch_neu_kwh_jahr": 45000|null,    // >= 0
 "co2_faktor_g_kwh": 250|null,            // >= 0, je Projekt; Standard siehe unten
 "als_referenz_freigegeben": true}        // Kunde hat der Nennung als Referenz zugestimmt
```

`ProjektAusgabe` enthält zusätzlich diese vier Felder sowie (berechnet, nur lesen):
`"einsparung_kwh_jahr": 75000.0|null` (alt − neu, sobald beide Werte da sind) und
`"einsparung_co2_kg_jahr": 18750.0|null` (**nur mit Faktor**, sonst `null`; die Oberfläche zeigt „Faktor fehlt“).

- Bei `POST /projekte` ohne `co2_faktor_g_kwh` übernimmt die API `einstellung.co2_faktor_g_kwh_standard`, **nur wenn
  einer festgelegt ist** (Startwert: leer, Frage 19). Spätere Änderungen des Standards ändern bestehende Projekte nicht.

`GET /referenzliste?format=json` (Standard) – nur Projekte mit `als_referenz_freigegeben = true` **und** Phase
`abgeschlossen`, die die Person sehen darf (R-02), sortiert nach Ende der Umsetzung (neueste zuerst), dann Nummer:

```jsonc
// Referenzliste
{"erstellt_am": "2026-12-22T10:00:00+01:00",
 "eintraege": [
  {"projekt_id": 7, "nummer": "P-2627-001", "name": "Hallenbeleuchtung Nord",
   "auftraggeber": {"id": 5, "name": "…"}|null,   // erste beteiligte Firma mit Rolle auftraggeber
   "ort": "Graz"|null,                             // Ort des Auftraggebers (Projekte haben keine eigene Adresse)
   "umsetzung_bis": "2026-10-31"|null,
   "einsparung_kwh_jahr": 75000.0|null,
   "einsparung_co2_kg_jahr": 18750.0|null,
   "co2_faktor_fehlt": false}],
 "summe": {"einsparung_kwh_jahr": 75000.0, "einsparung_co2_kg_jahr": 18750.0,
           "projekte": 3, "projekte_mit_co2": 2}}   // Anzeige „CO₂: n von m Projekten“
```

`format=xlsx` liefert eine Excel-Datei (`referenzliste.xlsx`), `format=pdf` eine PDF (`referenzliste.pdf`), beide als
Download (`Content-Disposition: attachment`) mit denselben Spalten und der Summenzeile; ohne Faktor steht „Faktor fehlt“.

## Förderungen [P-17] (§11.3)

```jsonc
// FoerderungNeu (POST)
{"projekt_id": 7, "programm": "sonstiges",     // Code der Liste foerderprogramm (Startwert nur „sonstiges“, Name in die Notiz)
 "status": "geplant",                          // geplant | beantragt | bewilligt | abgelehnt | ausbezahlt (Standard geplant)
 "frist_antrag": "2027-02-01"|null, "frist_nachweis": "2027-09-30"|null,
 "betrag_beantragt": 12000|null, "betrag_bewilligt": null,   // >= 0
 "notiz": "Programm XY"|null}
// FoerderungAenderung (PATCH): alle Felder außer projekt_id optional; programm und status nicht null.

// Foerderung
{"id": 1, "projekt": {"id", "nummer", "name"}, "programm": {"code", "bezeichnung"}, "status": "geplant",
 "frist_antrag": "2027-02-01", "frist_nachweis": null, "betrag_beantragt": 12000.0, "betrag_bewilligt": null,
 "notiz": "…", "naechste_frist": {"art": "antrag"|"nachweis", "datum": "2027-02-01", "tage": 41}|null,
 "erstellt_am": "…", "geaendert_am": "…"}
```

- **Aktive Frist (Startwert):** Antragsfrist solange Status `geplant`; Nachweisfrist solange Status `beantragt` oder
  `bewilligt`. Bei `abgelehnt`/`ausbezahlt` keine Frist. `naechste_frist` = aktive Frist (auch wenn abgelaufen, dann `tage` negativ).
- Filter: `projekt_id`, `status`, `frist_bis` (aktive Frist ≤ Datum). Sortierung: aktive Frist aufsteigend (ohne zuletzt).
- 422: `projekt_unbekannt`, `auswahlwert_unbekannt` (programm), `validierung`.
- **Worker-Job `fristen` (täglich 06:05)** erinnert zusätzlich an die aktive Frist, sobald `Frist − Stichtag <= n` für
  `n` aus der Einstellung **`foerderung_erinnerung_tage`** (Liste ganzer Zahlen ≥ 0, Startwert `[7, 2]`; fehlt sie oder ist
  sie ungültig, gilt `[7, 2]` mit Warnung im Log; bei mehreren erreichten Stufen nur die kleinste), nicht nach der Frist.
  Empfänger (nur aktive Nutzer, §11.11): der Verantwortliche des Projekts, sonst alle mit `bericht.empfangen` (je
  Empfänger genau einmal; ist niemand da, Warnung im Log): `art: foerderung_frist`, `bezug_tabelle: foerderung`, Schlüssel
  `foerderung:{id}:{antrag|nachweis}:{frist}:{n}:{empfaenger_id}` (idempotent).

## Reklamationen und Garantiefälle [P-18] (§11.5, teilweise bis Block B)

```jsonc
// ReklamationNeu (POST)
{"art": "reklamation"|"garantiefall", "firma_id": 5,          // Kunde, Pflicht
 "projekt_id": 7|null, "lieferung_id": null,                 // lieferung erst mit Block B auswählbar
 "lieferant_firma_id": 9|null, "gemeldet_am": "2026-12-20"|null,   // Standard heute
 "beschreibung": "Zwei Leuchten flackern", "status": "offen",      // offen | in_bearbeitung | erledigt | abgelehnt
 "verantwortlich_id": 3|null}                                 // Standard: man selbst
// ReklamationAenderung (PATCH): alle Felder optional, dazu "erledigt_am" (Datum). art, firma_id, beschreibung, status nicht null.

// Reklamation
{"id": 1, "art": "garantiefall", "firma": {"id", "name"}, "projekt": {"id", "nummer", "name"}|null,
 "lieferung_id": null, "lieferant": {"id", "name"}|null, "gemeldet_am": "2026-12-20",
 "beschreibung": "…", "status": "offen", "offen": true, "erledigt_am": null,
 "verantwortlich": {"id", "kuerzel", "name"}|null, "dokumente": 2,   // Anzahl Dokumente mit reklamation_id
 "erstellt_am": "…", "geaendert_am": "…"}
```

- Sichtbar (R-02): Firma sichtbar oder Projekt sichtbar oder man ist selbst verantwortlich.
- `status: erledigt` oder `abgelehnt` setzt `erledigt_am` auf heute (sofern nicht gesendet); zurück auf
  `offen`/`in_bearbeitung` leert es.
- Filter: `projekt_id`, `firma_id`, `art`, `status`, `offen=true|false`, `verantwortlich_id`. Sortierung: offene zuerst,
  `gemeldet_am` absteigend.
- 422: `firma_unbekannt` (firma_id, lieferant_firma_id), `projekt_unbekannt`, `lieferung_unbekannt`, `benutzer_unbekannt`, `validierung`.
- **Dokumente:** `POST /dokumente` mit `reklamation_id` (optional zusätzlich zu Firma/Projekt). Ohne `firma_id` gilt
  `projekt.bearbeiten`. `GET /dokumente?reklamation_id=` listet sie. Ein Dokument ist auch sichtbar, wenn seine Reklamation sichtbar ist.
  `DokumentAusgabe` enthält zusätzlich `"reklamation_id": 1|null`. Gleiche Datei an derselben Reklamation → 409 `dokument_doppelt`.
- **Garantieablauf (vorbereitet, wirksam erst mit Block B):** Der Job `fristen` erinnert vor Ablauf der Garantie einer
  Lieferung (Ende = `garantie_bis`, sonst `lieferdatum + garantie_monate`), sobald das Ende in **`garantie_erinnerung_tage`** Tagen
  (Einstellung, ganze Zahl ≥ 0, Startwert 30; ungültig → 30 mit Warnung im Log) oder weniger erreicht ist. Empfänger (nur
  aktive Nutzer, §11.11): der Verantwortliche des Projekts der Lieferung, sonst der Verkäufer der Bestellung, sonst alle
  mit `bericht.empfangen` (je Empfänger genau einmal; ist niemand da, Warnung im Log).
  `art: garantie_ablauf`, `bezug_tabelle: lieferung`, Schlüssel `garantie:{lieferung_id}:{ende}:{empfaenger_id}`.
  Lieferungen anlegen und auswählen kommt mit Block B.

## KI-Bewertung der Abschlusschance [P-19] (§11.8)

`POST /projekte/{id}/ki-bewertung` (ohne Body) bewertet das Projekt sofort und liefert `ProjektAusgabe` mit
`ki_wahrscheinlichkeit_pct` (0–100), `ki_begruendung` (Text) und `ki_bewertet_am`. **`wahrscheinlichkeit_pct` (Schätzung
des Verkäufers) wird nie geändert**; beide Werte stehen nebeneinander, die Oberfläche kennzeichnet die KI-Schätzung.

- An den KI-Adapter gehen nur Kennzahlen ohne Namen (Phase, Tage in der Phase, Tage seit dem letzten Kontakt, Anzahl
  Kontakte der letzten 90 Tage, Überfälligkeit der Wiedervorlage, Budget vorhanden, offene Ausschreibung).
  Testadapter: feste Regeln, deterministisch.
- **Nächtlicher Job `ki_abschlusschance` (03:00)**, nur wenn `einstellung.ki_bewertung_nachts = true`: Pipeline-Projekte
  (Anfrage bis Verhandlung), die noch nie bewertet wurden oder seit der letzten Bewertung geändert wurden (jüngerer Wert
  aus `projekt.geaendert_am` und dem letzten Verlaufseintrag). Unveränderte Projekte werden nicht erneut bewertet.

## Ergänzungen aus dem Frontend (Scheibe A)

- **`POST /verlauf` nur mit `projekt_id`** (ohne `firma_id`): Recht **`projekt.bearbeiten`** und Sichtbarkeit über das
  Projekt (wie Projektdokumente P-13). Mit `firma_id` weiterhin `firma.bearbeiten`. Dasselbe gilt für `PATCH /verlauf/{id}`
  und `POST /verlauf/{id}/zusammenfassen` bei Einträgen ohne Firma.
- **`firma_rolle` bei `POST /projekte`** wird nur zusammen mit `firma_id` ausgewertet; ohne `firma_id` wird sie ignoriert.
- **Neue Auswahlwerte [R-03] (§11.3, alle Listen mit `erweiterbar = true`):**
  - `POST /auswahllisten/{liste}/werte` `{"bezeichnung": "Lichtplaner", "sortierung": 70|null}` – nur mit
    `felder.verwalten`. Code wird aus der Bezeichnung gebildet. Gleicher Name (Groß/Klein, Akzente, Leerzeichen egal) →
    409 `auswahlwert_doppelt`, `details: {"auswahlwert_id", "code"}`. Antwort 201 `{"id", "code", "bezeichnung",
    "uebersetzungen", "sortierung", "aktiv", "system", "merkmale"}`.
  - `POST /auswahllisten/{liste}/vorschlaege` `{"bezeichnung": "Lichtplaner"}` – jede angemeldete Person:
    ```jsonc
    // WertVorschlagErgebnis
    {"ergebnis": "vorhanden"|"angelegt"|"freigabe",
     "wert": {"id", "code", "bezeichnung"}|null,   // vorhanden: gleicher Name existiert; angelegt: mit felder.verwalten
     "freigabe_id": 12|null}                       // sonst Freigabe typ auswahlwert_anlage (je Liste und Name nur eine offene)
    ```
    Die Freigabe entscheidet jemand mit `felder.verwalten` wie bei Mitbewerbern (`POST /freigaben/{id}/entscheiden`,
    anlegen oder mit `auswahlwert_id` zuordnen). Allgemeine Vorschläge haben keinen Projektbezug; der Wert wird danach
    in der Oberfläche ausgewählt. Mitbewerber laufen weiter über `mitbewerber_vorschlag` am Projekt (setzt den Wert automatisch).
  - Liste nicht erweiterbar → 422 `liste_nicht_erweiterbar`; unbekannte Liste → 404.

## Ergänzungen aus dem Frontend (Scheibe B)

- **`DELETE /aufgaben/{id}`** siehe Outlook-Kalender oben (204; 403; 404).
- **`DELETE /ausschreibungen/{id}`** [P-12]: Recht `projekt.bearbeiten`, nur sichtbare Projekte → 204; 403; 404. Für
  Fehleingaben; das Änderungsprotokoll behält die Ausschreibung (T-06), weitere Fristerinnerungen entfallen.
- **Benachrichtigungen mit Projekt** [P-12] [P-15] [P-17] [P-18]: `GET /benachrichtigungen` und
  `POST /benachrichtigungen/{id}/gelesen` liefern zusätzlich `"projekt_id": 7|null`, abgeleitet aus dem Bezug
  (`projekt` → selbst; `ausschreibung`, `foerderung`, `reklamation`, `aufgabe` → deren Projekt; `lieferung` → Projekt der
  Lieferung bzw. der Bestellung). Damit kann die Oberfläche bei `ausschreibung_frist`, `foerderung_frist`,
  `garantie_ablauf`, `kalender_konflikt` und `kalender_geloescht` auf das Projekt verlinken.
- **Einstellungen mit Typ** [P-08] [P-09]: `Einstellung` enthält zusätzlich `"typ": "ganzzahl"|"dezimal"|"bool"|"liste_ganzzahl"|"text"`,
  `"min": 0|null`, `"max": 100|null` (Grenzen einschließlich, wie in der Tabelle in Scheibe B; z. B.
  `garantie_monate_standard` ganzzahl, min 0; `mindestmarge_pct` dezimal −100 … 100; `ki_bewertung_nachts` bool). Ab Migration 0004 (§11.11):
  `foerderung_erinnerung_tage` liste_ganzzahl, je Eintrag 0 … 365, nicht leer, ohne doppelte Werte (wird absteigend
  gespeichert, z. B. `[3, 14]` → `[14, 3]`); `garantie_erinnerung_tage` ganzzahl, min 0. Falsches Format → 422 `validierung`.
- **Wer `benutzer=`/`alle=` bei `GET /wiedervorlagen` nutzen darf** [P-08] [R-02] (Ist-Verhalten): jede angemeldete
  Person, ohne eigenes Recht. Die Liste enthält aber immer nur Projekte, die die Person sehen darf (mit
  `firma.lesen_alle` alle, sonst eigene, Provision oder beteiligte sichtbare Firma). Ohne `firma.lesen_alle` ergibt
  `benutzer=<andere Person>` daher meist eine leere Liste.
- **Überholte Zeilen:** Die Rechte für `POST /verlauf` und `POST /dokumente` in Block K sowie der Kommentar „Abgleich
  folgt“ bei `Aufgabe` (Scheibe B) gelten in der Fassung dieser Scheibe C.
- `PATCH /reklamationen/{id}`: auch `gemeldet_am` darf nicht `null` sein (422 `validierung`).

## MCP-Werkzeug (lesend) [T-08] [P-06] [P-19]

| Werkzeug | Parameter | REST-Aufruf | Antwort |
|---|---|---|---|
| `projekt_details` | `projekt_id` | `GET /projekte/{id}` | `{id, nummer, name, phase, verantwortlich, budgetpreis, wahrscheinlichkeit_pct, gewichteter_umsatz, erwartete_marge, erwartete_marge_gewichtet, ki_wahrscheinlichkeit_pct, ki_begruendung, ki_bewertet_am, wiedervorlage_am, beteiligte: [{firma, rolle}], einsparung_kwh_jahr, einsparung_co2_kg_jahr}` |

`readOnlyHint`, Rechte des Nutzers (R-02).

## Neue Fehlercodes und Benachrichtigungen (Block P, Scheibe C)

| HTTP | code |
|---|---|
| 404 | `nicht_gefunden` (Förderung, Reklamation, Aufgabe, Auswahlliste) |
| 409 | `nicht_verbunden` (Kalenderabgleich), `auswahlwert_doppelt` |
| 422 | `lieferung_unbekannt`, `liste_nicht_erweiterbar`, `projekt_unbekannt`, `firma_unbekannt`, `benutzer_unbekannt`, `auswahlwert_unbekannt`, `validierung` |
| 503 | `m365_nicht_konfiguriert`, `ki_nicht_konfiguriert` |

Benachrichtigung `art` zusätzlich: `kalender_konflikt`, `kalender_geloescht`, `foerderung_frist`, `garantie_ablauf`.

---

# Block A: Angebote, Faktoren, Mindestmarge, ähnliche Positionen, Duplizieren, KI aus Lieferanten-PDF, Vorlagen, Nachfass, Annahme, Lexware-Export [A-01] [A-02] [A-03] [A-04] [A-05] [A-06] [A-07] [A-08] [R-01] [R-02] [T-05] [T-06] [T-08]

Grundlage: `docs/architektur.md` §12 (Migration 0005). Es gelten die Regeln aus Block K und P:
- Auswahlwerte als `code`, Antworten `{"code", "bezeichnung"}`;
- `Seite[...]`, Fehler `{code, meldung, details}`;
- unbekannte Felder ergeben 422 `validierung`;
- Beträge als JSON-Zahl.

Zusätzlich gilt:
- **Eingaben:** `ek_einzel` und `vk_einzel` höchstens 4 Nachkommastellen, `faktor` höchstens 3, `menge` höchstens 3, `rabatt_pct` höchstens 2 (sonst 422 `validierung`).
- **MCP-Token:** Alle schreibenden Endpunkte dieses Blocks sind gesperrt (403 `mcp_nur_ueber_entwurf`, T-08). Lesend gibt es die MCP-Werkzeuge `angebote_suchen` und `angebot_lesen`.
- **Datenbankfehler:** Eine Regel, die die Datenbank ablehnt (Trigger aus 0005, `check_violation`), übersetzt die API in den passenden Code unten. Ein solcher Fehler darf nie als 500 ankommen. Die API prüft vorher selbst. Die Datenbank ist die zweite Sicherung (§12, „Wichtigste Regel“).

## Rechte und Sichtbarkeit [R-01] [R-02] (§12.1)

- **Lesen:**
  - Angebote sieht, wer die **Firma des Angebots** sieht (`firma_sichtbar`). Sonst kommt **404**. Es gibt kein eigenes Leserecht.
  - Positionen, Kalkulation, Freigaben und Dokumente eines Angebots folgen derselben Regel.
- **Schreiben:** `angebot.bearbeiten`.
  - PDF-Import und KI-Freigabe zusätzlich `preise.ek_sehen`.
  - Mindestmarge-Freigabe `angebot.marge_freigeben`.
  - Faktoren und Exportprofile `einstellungen.verwalten`.
  - Textvorlagen `textvorlagen.verwalten` (neu).
- **Ohne `preise.ek_sehen` (R-02):** Die API **entfernt** folgende Felder. Sie sind nicht `null`, sie fehlen ganz:
  - an Positionen: `ek_einzel`, `ek_gesamt`, `faktor`, `faktor_quelle`;
  - in der Kalkulation: `ek_netto`, `marge_eur`, `marge_pct`, `min_marge_pct_optional`, `unter_mindestmarge`, `gruende`, `mindestmarge_pct`;
  - am Artikel: `ek_listenpreis`;
  - alle Faktoren (Standard und Projekt);
  - EK, Faktor und Marge in `freigabe.daten`.
  - Eingaben von `ek_einzel` oder `faktor` ergeben 403 `ek_recht_noetig`.
  - Grund: VK geteilt durch Faktor ergibt den EK (§12.10).

## Endpunkte

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/angebote?firma_id=&projekt_id=&status=&ersteller_id=&suche=&sortierung=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[AngebotKurz]` |
| POST | `/angebote` | `angebot.bearbeiten` | 201 `Angebot`; 403; 404 (Firma/Projekt nicht sichtbar); 422 |
| GET | `/angebote/{id}` | angemeldet, R-02 | 200 `Angebot` (mit Positionen, Kalkulation, Freigaben, Mails); 404 |
| PATCH | `/angebote/{id}` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 403; 404; 409 `angebot_gesperrt`, `status_wechsel_unzulaessig`, `abgelaufen`; 422 |
| DELETE | `/angebote/{id}` | `angebot.bearbeiten`, R-02 | 204; 403; 404; 409 `angebot_nicht_loeschbar` (nicht `entwurf`, exportiert, oder es hängen Dokumente, Mails oder Freigaben daran; Fremdschlüsselfehler werden auf diesen Code abgebildet, nie 500) |
| PUT | `/angebote/{id}/positionen` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 403 `ek_recht_noetig`; 404; 409 `angebot_gesperrt`; 422 `preis_fehlt`, `artikel_unbekannt`, `produktgruppe_unbekannt`, `faktor_ohne_ek` |
| POST | `/angebote/{id}/faktoren-anwenden` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 404; 409 `angebot_gesperrt` |
| GET | `/angebotspositionen/aehnliche?text=&artikel_id=&ohne_angebot_id=&limit=` | angemeldet, R-02 | 200 `[AehnlichePosition]`; 422 (weder `text` noch `artikel_id`) |
| POST | `/angebote/{id}/duplizieren` | `angebot.bearbeiten`, R-02 | 201 `Angebot`; 403 `ek_recht_noetig` (bei `neu_berechnen`); 404; 422 `ansprechpartner_falsche_firma`, `keine_positionen` |
| POST | `/angebote/{id}/freigabe-anfordern` | `angebot.bearbeiten`, R-02 | 201 `Freigabe`; 404; 409 `keine_freigabe_noetig`, `freigabe_offen`, `angebot_status` |
| POST | `/angebote/{id}/lieferanten-pdf` (multipart `datei`, `lieferant_firma_id?`) | `angebot.bearbeiten` + `preise.ek_sehen`, R-02 | 201 `Freigabe` (Typ `ki_angebot`); 403; 404; 409 `angebot_gesperrt`, `pdf_vorhanden`; 413 `datei_zu_gross`; 422 `kein_pdf`, `pdf_leer`; 503 `adapter_nicht_konfiguriert` |
| POST | `/angebote/{id}/export` | `angebot.bearbeiten` (+ `preise.ek_sehen` bei EK-Spalten), R-02 | 200 Datei (`text/csv; charset=windows-1252` bzw. XLSX, `Content-Disposition`); 403; 404; 409 `mindestmarge_freigabe_noetig`, `bereits_exportiert`, `angebot_status`; 422 `zeichen_nicht_darstellbar`, `keine_positionen` |
| GET | `/angebote/{id}/versand-vorschau?textvorlage_id=&an_beschaeftigung_id=` | `angebot.bearbeiten`, R-02 | 200 `{an, betreff, text, html}`; 404; 422 `empfaenger_fehlt`, `platzhalter_unbekannt` |
| POST | `/angebote/{id}/versenden` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 404; 409 `mindestmarge_freigabe_noetig`, `angebot_status`, `bereits_versendet`, `abgelaufen`; 422 `empfaenger_fehlt`, `keine_positionen`, `platzhalter_unbekannt`, `anhang_unbekannt`; 503 `mailversand_nicht_konfiguriert` |
| POST | `/angebote/{id}/nachfass-stoppen` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 404; 409 `angebot_status` |
| POST | `/angebote/{id}/nachfass-fortsetzen` | `angebot.bearbeiten`, R-02 | 200 `Angebot`; 404; 409 `angebot_status`, `nachfass_ende` |
| GET | `/produktgruppen` | angemeldet | 200 `[{id, code, name, aktiv}]` |
| POST / PATCH | `/produktgruppen`, `/produktgruppen/{id}` | `einstellungen.verwalten` | 201/200; 403; 409 `code_doppelt`; 422 |
| GET | `/produktgruppen/faktoren` | `preise.ek_sehen` | 200 `[{produktgruppe, vertriebsweg, faktor}]` (Matrix); 403 |
| PUT | `/produktgruppen/{id}/faktoren` | `einstellungen.verwalten` + `preise.ek_sehen` | 200 `[{vertriebsweg, faktor}]`; 403; 404; 422 |
| GET | `/projekte/{id}/faktoren` | angemeldet, R-02 | 200 `[{produktgruppe, faktor?}]` (`faktor` nur mit `preise.ek_sehen`); 404 |
| PUT | `/projekte/{id}/faktoren` | `projekt.bearbeiten` + `preise.ek_sehen`, R-02 | 200; 403; 404; 422 |
| GET | `/artikel?suche=&lieferant_id=&produktgruppe=&aktiv=&seite=&pro_seite=` | `angebot.bearbeiten` | 200 `Seite[Artikel]` |
| POST / PATCH | `/artikel`, `/artikel/{id}` | `angebot.bearbeiten` (`ek_listenpreis` nur mit `preise.ek_sehen`) | 201/200; 403; 409 `artikel_doppelt`, `aehnliche_artikel`; 422 |
| GET | `/lexware-exportprofile` | `angebot.bearbeiten` | 200 `[Exportprofil]` |
| GET | `/lexware-exportprofile/quellen` | `angebot.bearbeiten` | 200 `[{quelle, bezeichnung, ek: bool}]` |
| POST / PATCH / DELETE | `/lexware-exportprofile`, `/lexware-exportprofile/{id}` | `einstellungen.verwalten` | 201/200/204; 403; 409 `profil_benutzt` (DELETE nach Export), `name_doppelt`; 422 `quelle_unbekannt`, `format_unbekannt` |
| GET | `/textvorlagen?art=&aktiv=` | `angebot.bearbeiten` oder `mailing.versenden` oder `textvorlagen.verwalten` | 200 `[Textvorlage]` (**geändert**, bisher nur `mailing.versenden`) |
| GET | `/textvorlagen/platzhalter?verwendung=angebot\|mailing` | wie GET | 200 `{name: beispiel}` |
| POST | `/textvorlagen` | **`textvorlagen.verwalten`** (geändert) | 201; 403; 409 `name_doppelt`; 422 `platzhalter_unbekannt` |
| PATCH | `/textvorlagen/{id}` | `textvorlagen.verwalten` | 200; 403; 404; 409; 422 |
| POST | `/emails` | `firma.bearbeiten`, R-02 | 201 `EmailAusgabe`; 404; 422 `empfaenger_fehlt`, `platzhalter_unbekannt`; 503 |
| GET | `/t/{token}.gif` | **ohne Login** | 200 `image/gif` (immer, auch bei unbekanntem Token), `Cache-Control: no-store` |
| GET | `/annahme/{token}` | **ohne Login** | 200 `AnnahmeSeite`; 404 `nicht_gefunden` |
| POST | `/annahme/{token}` | **ohne Login** | 200 `AnnahmeSeite`; 404; 409 `bereits_angenommen`, `nicht_annehmbar`, `abgelaufen`; 422 |
| POST | `/freigaben/{id}/entscheiden` | wie Block K; bei `ki_angebot` zusätzlich `preise.ek_sehen` | wie Block K; zusätzlich 409 `freigabe_veraltet`, `angebot_gesperrt`, `aehnliche_artikel`, `artikel_doppelt` |

**Filter `GET /angebote`:**
- `status`: wiederholbar.
- `suche`: Teil von `nummer`, `lexware_nummer` oder Firmenname.
- `sortierung`: `-datum` (Standard) | `datum` | `nummer` | `-geaendert_am` | `gueltig_bis`.
- `pro_seite`: max. 200.

## Angebot [A-01] [A-02] [A-03] [A-05] [A-07] [A-08]

```jsonc
// AngebotNeu (POST /angebote)
{"firma_id": 12,                          // Pflicht, sichtbar
 "ansprechpartner_id": 34|null,           // beschaeftigung.id bei dieser Firma (sonst 422 ansprechpartner_falsche_firma)
 "projekt_id": 7|null,                    // sichtbar; die Firma muss nicht am Projekt beteiligt sein
 "vertriebsweg": "direkt"|"elektriker"|null,   // null = Vertriebsweg des Projekts; ohne Projekt Pflicht (422 vertriebsweg_fehlt)
 "datum": "2026-12-22"|null,              // Standard heute; bestimmt das Geschäftsjahr der Nummer
 "gueltig_bis": "2027-01-21"|null,        // Standard datum + einstellung angebot_gueltig_tage (30); >= datum
 "einleitung": "…"|null, "schlusstext": "…"|null,   // Platzhalter der Verwendung "angebot" erlaubt (422 platzhalter_unbekannt)
 "zusatzfelder": {}}
// keine "nummer": die vergibt der Server (A-JJJJ-NNN); ein mitgesendetes Feld nummer -> 422 validierung

// AngebotAenderung (PATCH) – alles optional
{"ansprechpartner_id", "projekt_id", "vertriebsweg", "gueltig_bis", "einleitung", "schlusstext",
 "lexware_nummer": "AG3459"|null,         // jederzeit änderbar; 409 lexware_nummer_doppelt
 "zusatzfelder",
 "status": "abgelehnt"|"storniert"|"angenommen",   // nur diese von Hand; andere Übergänge über Aktionen
 "angenommen_name": "…"}                  // Pflicht bei status=angenommen (Annahme z. B. telefonisch), nur aus versendet, nur bis gueltig_bis
```

Sperren (§12.6), sonst 409 `angebot_gesperrt` mit `details.feld`:
- `vertriebsweg` und Firma nach Export oder Versand;
- `einleitung` und `schlusstext` nach dem Versand;
- `gueltig_bis` nach angenommen, abgelehnt oder storniert.

Unerlaubter Statuswechsel: 409 `status_wechsel_unzulaessig` mit `details: {von, nach}`.

```jsonc
// Angebot (Antwort)
{"id": 5, "nummer": "A-2627-001", "lexware_nummer": "AG3459"|null, "version": 1,
 "firma": {"id", "name"}, "ansprechpartner": {"id", "person_id", "name", "email"}|null,
 "projekt": {"id", "nummer", "name"}|null, "vorlage_angebot": {"id", "nummer"}|null,
 "vertriebsweg": {"code", "bezeichnung"}, "datum", "gueltig_bis",
 "status": "entwurf"|"freigabe_noetig"|"freigegeben"|"versendet"|"angenommen"|"abgelehnt"|"storniert",
 "abgelaufen": false,                     // gueltig_bis < heute (abgeleitet)
 "einleitung", "schlusstext", "ersteller": {"id", "kuerzel", "name"},
 "exportiert_am": null|"…", "versendet_am": null|"…",   // versendet_am abgeleitet aus email_nachricht (§12.12)
 "bearbeitbar": true,                     // Positionen änderbar (§12.6)
 "nachfass": {"stufe": 0, "naechstes_am": "2026-12-29"|null, "stufen_gesamt": 2},
 "annahme": {"link": "https://…/annahme/<token>"|null, "angenommen_am": null, "angenommen_name": null, "bemerkung": null},
 "oeffnung": {"erste_oeffnung_am": null|"…", "oeffnungen": 0},   // über alle Mails des Angebots; Text „geöffnet (ungefähr)“
 "positionen": [Position],
 "kalkulation": Kalkulation,
 "freigabe": {"id", "status", "beantragt_von": {"id", "kuerzel", "name"}, "beantragt_am", "entschieden_von", "entschieden_am",
              "kommentar", "begruendung": "…"|null, "gilt_fuer_aktuellen_stand": true}|null,  // jüngste Mindestmarge-Freigabe
 "mails": [{"id", "betreff", "gesendet_am", "empfaenger": ["…"], "erste_oeffnung_am": null|"…", "oeffnungen": 0}],  // alle Mails des Angebots, älteste zuerst
 "zusatzfelder": {}, "erstellt_am", "geaendert_am"}

// AngebotKurz (Liste): id, nummer, lexware_nummer, firma, projekt, datum, gueltig_bis, status, abgelaufen,
//                      summe_netto (= kalkulation.vk_netto), ersteller, versendet_am, nachfass.naechstes_am
```

## Positionen und Faktoren [A-02] [A-04] [R-02] (§12.3, §12.10)

`PUT /angebote/{id}/positionen` ersetzt die **ganze Liste**. Der Body ist eingepackt: `{"positionen": [PositionEingabe, …]}` (höchstens 500).
- Positionen mit `id` werden geändert, ohne `id` neu angelegt.
- Fehlende Positionen werden gelöscht.
- `pos_nr` vergibt der Server aus der Reihenfolge der Liste (1, 2, 3 …).

```jsonc
// PositionEingabe
{"id": 77|null,
 "artikel_id": 9|null,                    // EK, Einheit, Produktgruppe werden vom Artikel vorgeschlagen, wenn nicht angegeben
 "produktgruppe": "leuchten"|null,        // Code; null = vom Artikel
 "text": "LED-Panel 60×60, 4000 K",        // Pflicht
 "menge": 12, "einheit": "Stk",
 "ek_einzel": 84.5|null,                  // nur mit preise.ek_sehen (sonst 403 ek_recht_noetig)
 "faktor": 1.45|null,                     // nur mit preise.ek_sehen; gesetzt = faktor_quelle "manuell"
 "vk_einzel": 129.0|null,                 // direkt eingegebener VK -> faktor null ("VK direkt")
 "rabatt_pct": 0, "ist_optional": false}
```

**Preisregel** (je Position, in dieser Reihenfolge):
1. Ist `faktor` gesetzt: `vk_einzel = round(ek_einzel × faktor, 2)`. Ohne EK kommt 422 `faktor_ohne_ek`. Ein zugleich gesendeter, abweichender `vk_einzel` ergibt 422 `validierung`.
2. Ist `vk_einzel` gesetzt: VK direkt, `faktor` = null.
3. Sonst wird der Faktor ermittelt: Projekt (nur bei gleichem Vertriebsweg), dann Standard (§12.3). VK = EK × Faktor.
4. Sonst 422 `preis_fehlt` mit `details: {pos_nr, grund: "ohne_produktgruppe"|"faktor_fehlt"|"ek_fehlt"}`.

**Position mit `id` behält ihre Herkunft** (Umsetzung `position_berechnen`, ergänzt Scheibe A):
- Wird derselbe `faktor` zurückgeschickt, bleibt `faktor_quelle` (`standard`/`projekt`) erhalten; nur ein geänderter Faktor wird `manuell`.
- Wird ohne `faktor` derselbe `vk_einzel` zurückgeschickt (EK und Produktgruppe unverändert), bleibt die Position gerechnet (Faktor und Herkunft bleiben). Nur ein geänderter VK macht sie zu „VK direkt“.
- Fehlen `faktor` und `vk_einzel` und war die Position aus Standard/Projekt gerechnet, bleibt ihr gespeicherter Faktor (kein stilles Neuanwenden, §12.3); neu gerechnet wird nur über `faktoren-anwenden`.
- Ein nicht mitgesendetes `produktgruppe` bedeutet bei einer Position mit `id` „unverändert“, ein mitgesendetes `null` „vom Artikel bzw. keine“. `artikel_id` wird immer übernommen wie gesendet.

**Rundung:** Der VK wird kaufmännisch gerundet, wie PostgreSQL `round(…, 2)`. Im Code also `Decimal.quantize(Decimal('0.01'), ROUND_HALF_UP)`, **nie** Pythons `round()`. Beispiel: 84,5 × 1,45 = 122,525 ergibt 122,53. Sonst scheitert der CHECK `angebot_position_faktor_ck`.

**Ohne `preise.ek_sehen`:**
- Bei Positionen mit `id` übernimmt der Server den gespeicherten EK, Faktor und `faktor_quelle`, statt sie zu leeren.
- Ändert die Person den `vk_einzel` einer gerechneten Position, wird sie „VK direkt“, und der EK bleibt.

```jsonc
// Position (Antwort)
{"id", "pos_nr", "artikel": {"id", "artikelnummer", "hersteller", "bezeichnung"}|null,
 "produktgruppe": {"code", "name"}|null, "text", "menge", "einheit",
 "vk_einzel", "rabatt_pct", "vk_gesamt", "ist_optional",
 // nur mit preise.ek_sehen:
 "ek_einzel", "ek_gesamt", "faktor", "faktor_quelle": "standard"|"projekt"|"manuell"|null,
 "marge_pct": 34.5|null}                  // je Position, null bei vk_gesamt = 0

// Kalkulation (aus v_angebot_kalkulation; die Felder unter "nur mit ek_sehen" fehlen sonst)
{"vk_netto": 1548.0,                      // Pflichtteil (ohne optionale Positionen)
 "vk_optional": 240.0,
 "anzahl_pflicht": 3,
 // nur mit preise.ek_sehen (anzahl_ohne_ek seit Block R, §14.13 E2; H-A4 erledigt):
 "anzahl_ohne_ek": 0,
 "ek_netto": 1014.0, "marge_eur": 534.0, "marge_pct": 34.5|null, "min_marge_pct_optional": 28.0|null,
 "mindestmarge_pct": 20.0|null,
 "unter_mindestmarge": false,
 "gruende": []}                           // mindestmarge_fehlt | ek_fehlt | keine_positionen | marge_zu_niedrig | option_unter_mindestmarge
```

- `POST /angebote/{id}/faktoren-anwenden` rechnet Positionen mit `faktor_quelle` `standard`/`projekt` nach den aktuellen Faktoren neu. `manuell` und „VK direkt“ bleiben. Die Antwort enthält zusätzlich `"geaendert": [pos_nr…]`.
- **Jede Positionsänderung** setzt ein Angebot in `freigabe_noetig`/`freigegeben` zurück auf `entwurf`. Eine offene Mindestmarge-Freigabe wird `zurueckgezogen` (Datenbank-Trigger, §12.5). Die Antwort zeigt den neuen Status.
- **Faktoren:** `PUT /produktgruppen/{id}/faktoren` mit Body `[{"vertriebsweg": "direkt", "faktor": 1.45}, …]`. Fehlende Vertriebswege werden gelöscht. `faktor > 0`, höchstens 3 Nachkommastellen.
- **Projektfaktoren:** `PUT /projekte/{id}/faktoren` mit Body `[{"produktgruppe": "leuchten", "faktor": 1.38}]`. Die Liste ersetzt alle Projektfaktoren.
- **Formen (ergänzt Scheibe A):**
  - Eingaben nehmen Codes: `vertriebsweg` (Liste `vertriebsweg`), `produktgruppe` (Code der Produktgruppe). Doppelte Einträge ergeben 422 `validierung`, unbekannte Codes 422 `auswahlwert_unbekannt` bzw. `produktgruppe_unbekannt`.
  - Antworten: `GET /produktgruppen/faktoren` → `[{"produktgruppe": {"code", "name"}, "vertriebsweg": {"code", "bezeichnung"}, "faktor"}]`; `PUT /produktgruppen/{id}/faktoren` → `[{"vertriebsweg": {"code", "bezeichnung"}, "faktor"}]`; `GET`/`PUT /projekte/{id}/faktoren` → `[{"produktgruppe": {"code", "name"}, "faktor"}]` (`faktor` fehlt ohne `preise.ek_sehen`).
  - Produktgruppen-Code: Muster `^[a-z][a-z0-9_]*$`, höchstens 50 Zeichen, eindeutig (409 `code_doppelt`). `name` 1 … 200 Zeichen. `PATCH` ändert `code`, `name`, `aktiv`.

## Ähnliche frühere Positionen [A-04] [R-02] (§12.10)

```jsonc
// AehnlichePosition
{"angebot": {"id", "nummer", "datum", "status"}, "firma": {"id", "name"},
 "gleicher_artikel": true, "aehnlichkeit": 0.82,
 "artikel_id": 9|null, "produktgruppe": {"code", "name"}|null,   // zum Verknüpfen beim „Übernehmen“ (ergänzt Scheibe A)
 "text", "menge", "einheit", "vk_einzel", "rabatt_pct", "vk_einzel_netto",
 // nur mit preise.ek_sehen:
 "ek_einzel", "faktor", "marge_pct"}
```

- Gleicher Artikel kommt zuerst, dann Trigramm ≥ 0,3, je nach Ähnlichkeit und neuestem Datum.
- `limit`: Standard 10, max. 50.
- Nur Angebote mit **sichtbarer Firma**. Stornierte Angebote zählen nicht. `ohne_angebot_id` schließt das aktuelle Angebot aus.

## Duplizieren [A-05] (§12.7)

```jsonc
// POST /angebote/{id}/duplizieren
{"firma_id": 15|null,                     // null = gleiche Firma; andere Firma muss sichtbar sein (sonst 404)
 "ansprechpartner_id": 40|null,           // bei anderer Firma sonst leer
 "projekt_id": 8|null,                    // bei anderer Firma sonst leer
 "vertriebsweg": "elektriker"|null,       // null = wie Vorlage
 "mengenfaktor": 2,                       // > 0, Standard 1
 "mengen": {"77": 30, "78": 0},           // position_id -> Menge; 0 = weglassen; gewinnt gegen mengenfaktor
 "preise": "uebernehmen"|"neu_berechnen"} // neu_berechnen nur mit preise.ek_sehen
```

- **Fehlend oder `null` (ergänzt Scheibe A):** Bei gleicher Firma (ohne `firma_id` oder mit der Firma der Vorlage) bedeutet ein **fehlendes** `ansprechpartner_id` bzw. `projekt_id` „wie in der Vorlage“, ein ausdrückliches `null` leert das Feld. Bei anderer Firma werden beide geleert, sofern sie nicht mitgegeben werden.
- `mengen`: Schlüssel sind Positions-Ids der Vorlage; eine fremde Id ergibt 422 `validierung`. Mengen ≥ 0, höchstens 3 Nachkommastellen.
- `preise = neu_berechnen`: Manuelle Faktoren bleiben (mit neuem EK), „VK direkt“ bleibt. Positionen aus Standard/Projekt bekommen den aktuellen Faktor; gibt es keinen (oder keinen EK), bleiben sie mit dem bisherigen VK als „VK direkt“.
- Rundung: Bei `Stk` kaufmännisch auf ganze Stück, mindestens 1. Sonst 3 Nachkommastellen.
- Bleibt keine Position übrig: 422 `keine_positionen`.
- Antwort: das neue `Angebot` (Status `entwurf`, neue Nummer, `vorlage_angebot`, `version` 1). Nicht übernommen werden Lexware-Nummer, Token, Annahme, Nachfass, Export, Freigaben, Mails und Dokumente.

## Mindestmarge-Freigabe [A-03] (§12.4, §12.5)

- `POST /angebote/{id}/freigabe-anfordern` mit `{"kommentar": "…"|null}`. Erlaubt aus `entwurf` (sonst 409 `angebot_status`).
  - Liegt das Angebot nicht unter der Mindestmarge: 409 `keine_freigabe_noetig`, **aber nur mit `preise.ek_sehen`**. Ohne dieses Recht wird die Freigabe immer angelegt (kein Margen-Orakel, §12.10).
  - Ist schon eine offen: 409 `freigabe_offen` mit `freigabe_id`.
  - Ergebnis: `freigabe` mit Typ `mindestmarge` und `erforderliches_recht = angebot.marge_freigeben`. `daten = {stand, vk_netto, ek_netto, marge_pct, min_marge_pct_optional, mindestmarge_pct, gruende, anzahl_ohne_ek, angebot_nummer, begruendung}`. `begruendung` ist der `kommentar` des Antrags (getrimmt, sonst `null`); `freigabe.kommentar` bleibt der Kommentar zur Entscheidung. Das Angebot wechselt in `freigabe_noetig`, und die Benachrichtigung `freigabe_offen` geht an alle mit dem Recht.
- **Ohne `preise.ek_sehen`** ist die Anforderung erlaubt. `daten` enthält dann (in der Antwort und in `GET /freigaben`) nur `angebot_nummer` und `begruendung`; auch `stand` fehlt (die Prüfsumme über EK-Werte wäre durch Probieren umkehrbar). **Eine Regel für alle Stellen:** Ohne `preise.ek_sehen` gibt es nirgends `gruende` (Kalkulation, `freigabe.daten`, Fehlerdetails von 409 `mindestmarge_freigabe_noetig`).
- `POST /freigaben/{id}/entscheiden` (Typ `mindestmarge`):
  - Passt `daten.stand` nicht mehr zu `angebot_pruefsumme`, kommt 409 `freigabe_veraltet`, und die Freigabe wird `zurueckgezogen`.
  - Freigeben setzt `angebot.status = freigegeben`, Ablehnen `entwurf`.
  - Der Antragsteller bekommt `freigabe_entschieden`.
- **`GET /freigaben` für Bezug `angebot`:** nur mit sichtbarer Firma (sonst nicht in der Liste bzw. 404). `daten` ohne EK, Faktor und Marge, wenn `preise.ek_sehen` fehlt. `FreigabeAusgabe` bekommt zusätzlich `bezug: {"tabelle": "angebot", "id", "nummer", "firma": {"id", "name"}}|null`. `bezug.nummer` und `bezug.firma` sind `null`, wenn das Angebot nicht mehr existiert.

## KI aus Lieferanten-PDF [A-06] (§12.8, §12.9, §12.13)

`POST /angebote/{id}/lieferanten-pdf` (multipart):
- Datei nur PDF (MIME `application/pdf` und Anfang `%PDF`), höchstens 20 MB.
- Ergebnis: ein `dokument` (Kategorie `lieferanten_pdf`, `angebot_id`) und eine Freigabe:

```jsonc
// freigabe.daten (Typ ki_angebot)
{"dokument_id": 31, "adapter": "test",
 "lieferant": {"firma_id": 20|null, "name_erkannt": "Leuchten Muster GmbH", "uid_erkannt": "ATU12345678"|null},
 "hinweise": ["Seite 3 nicht lesbar"],
 "positionen": [
   {"zeile": 1, "text_original": "LED-PL. 60X60 4000K", "text": "LED-Panel 60×60, 4000 K",
    "artikelnummer": "P6060-40", "hersteller": "Muster", "menge": 12, "einheit": "Stk",
    "ek_einzel": 84.5, "produktgruppe": "leuchten"|null,
    "produktgruppe_quelle": "artikel"|"vorschlag"|null,   // §12.16: vorschlag = vom KI-Adapter, Mensch prüft
    "faktor": 1.45|null, "faktor_quelle": "standard"|"projekt"|null, "vk_einzel": 122.53|null,
    "artikel_id": 9|null,
    "artikel_kandidaten": [{"id": 11, "artikelnummer": null, "bezeichnung": "…", "aehnlichkeit": 0.71}],
    "artikel_aktion": "verknuepfen"|"neu"|"keiner",
    "hinweise": ["faktor_fehlt"|"glaettung_verworfen"|"menge_unklar"|"gruppe_vorgeschlagen"|"gruppe_vorschlag_verworfen"]}]}
```

`POST /freigaben/{id}/entscheiden` (Typ `ki_angebot`), Body wie Block K, zusätzlich:

```jsonc
{"entscheidung": "freigeben", "kommentar": null,
 "positionen": [ /* optional: korrigierte Liste; je Zeile wie oben, zusätzlich "weglassen": true|false,
                   "artikel_preis_aktualisieren": false */ ],
 "aehnliche_bestaetigt": false,           // neue Artikel trotz ähnlicher Kandidaten
 "lieferant_firma_id": 20|null}           // bestätigter Lieferant für neue Artikel
```

- Rechte: `angebot.bearbeiten` und `preise.ek_sehen`, Firma sichtbar.
- Bei Freigabe werden die Positionen hinten angehängt. Artikel werden nach §12.9 verknüpft oder angelegt (409 `aehnliche_artikel` / `artikel_doppelt` mit Zeile, die Freigabe bleibt offen). `ergebnis_tabelle = angebot`.
- Ist das Angebot gesperrt: 409 `angebot_gesperrt`.
- `KI_ADAPTER=anthropic` ohne `KI_DOKUMENTE_EXTERN=true`: 503 `adapter_nicht_konfiguriert` (Datenschutz-Hinweis in `meldung`).

## Artikel [A-04] [A-06] (§12.9)

```jsonc
// Artikel
{"id", "lieferant": {"id", "name"}|null, "artikelnummer": "P6060-40"|null, "hersteller", "bezeichnung",
 "produktgruppe": {"code", "name"}|null, "einheit", "aktiv",
 "ek_listenpreis": 84.5|null}            // nur mit preise.ek_sehen
// ArtikelNeu: lieferant_firma_id?, artikelnummer? (Rand-Leerzeichen entfernt, leer -> null), hersteller?, bezeichnung,
//             produktgruppe?, einheit = "Stk", ek_listenpreis?, aehnliche_bestaetigt = false
```

Fehler:
- 409 `artikel_doppelt`: gleiche Nummer beim selben Lieferanten (ohne Groß-/Kleinschreibung) oder gleiche Bezeichnung ohne Nummer. `details.artikel_id` ist der vorhandene Artikel.
- 409 `aehnliche_artikel`: Ohne Nummer gibt es ähnliche Bezeichnungen beim selben Lieferanten (≥ 0,6). Mit `aehnliche_bestaetigt = true` erneut senden. `details.treffer[]`.

## Lexware-Export [A-01] (§12.11)

- `POST /angebote/{id}/export` mit `{"profil_id": 1|null, "erneut": false}`. `null` = Standardprofil (keins vorhanden: 422 `profil_fehlt`).
- Beim ersten Export wird `exportiert_am` gesetzt, und die Positionen sind gesperrt.
- Ein zweiter Export ohne `erneut=true` ergibt 409 `bereits_exportiert` mit `{exportiert_am, exportiert_von}`.
- Jeder Export erzeugt eine Zeile in `lexware_export`. Die Antwort-Kopfzeile `X-Export-Id` nennt sie.
- 422 `zeichen_nicht_darstellbar` mit `details: [{"pos_nr": 2, "spalte": "Bezeichnung", "zeichen": "≥"}]`. In diesem Fall wird nichts gesetzt.
- Formelschutz: Textzellen, die mit `= + - @ \t \r` beginnen, bekommen ein vorangestelltes `'`. Zahlenzellen werden nicht verändert.

```jsonc
// Exportprofil
{"id", "name": "Lexware Standard (Annahme)", "format": "csv"|"xlsx", "trennzeichen": ";", "dezimaltrenner": ",",
 "zeichensatz": "windows-1252", "kopfzeile": true, "ist_standard": true,
 "spalten": [{"ueberschrift": "Menge", "quelle": "position.menge", "format": "zahl:3"}],
 "enthaelt_ek": false}                    // abgeleitet: eine Spalte mit EK-Quelle
// format: text (Standard) | zahl:N (N = 0..4) | datum | ja_nein
// zeichensatz: windows-1252 | utf-8 | iso-8859-15; trennzeichen: ; , | Tab
// ist_standard=true setzt das bisherige Standardprofil auf false (in einer Transaktion)
```

## Versand, Vorlagen, Nachfass [A-07] [A-08] (§12.12)

```jsonc
// POST /angebote/{id}/versenden
{"textvorlage_id": 3|null,                // null = Standardvorlage art=email; betreff/inhalt überschreiben die Vorlage
 "betreff": "…"|null, "inhalt": "…"|null,
 "an_beschaeftigung_id": 34|null,         // null = ansprechpartner_id des Angebots
 "anhaenge": [41],                        // dokument_ids dieses Angebots (z. B. Kategorie angebot_pdf), sonst 422 anhang_unbekannt
 "erneut": false}                         // aus versendet nur mit true (sonst 409 bereits_versendet); Token und Nachfass bleiben
```

- **Voraussetzungen:**
  - Status `entwurf` oder `freigegeben` (beim Erstversand);
  - Marge ok (409 `mindestmarge_freigabe_noetig` mit `details.gruende`, nur mit `preise.ek_sehen`);
  - mindestens eine Pflichtposition;
  - Empfänger mit E-Mail;
  - `gueltig_bis >= heute` (409 `abgelaufen`).
- **Wirkung:**
  - Token, `status = versendet`, Nachfass-Plan;
  - `email_nachricht` mit `tracking_token`, Verlaufseintrag (Art `email`) an Firma und Projekt;
  - Mail mit Text- und HTML-Teil, Pixel nur bei `angebot_oeffnung_verfolgen = true`, `Reply-To` = Ersteller.
  - `{{angebot.annahme_link}}` wird angehängt, wenn er fehlt.
- **Fehler beim Mail-Adapter:** 503. Dann wird nichts gespeichert.
- **Platzhalter der Verwendung `angebot`:** `briefanrede`, `person.anrede`, `person.titel`, `person.vorname`, `person.nachname`, `person.name`, `person.funktion`, `firma.name`, `firma.ort`, `angebot.nummer`, `angebot.lexware_nummer`, `angebot.datum`, `angebot.gueltig_bis`, `angebot.summe_netto`, `angebot.annahme_link`, `projekt.name`, `verkaeufer.name`, `verkaeufer.email`. Formate: Datum `TT.MM.JJJJ`, Betrag `1.548,00 €`.
- **Mailing (K-19):** nur die bisherigen Platzhalter. Eine Vorlage mit `angebot.*` in einem Mailing ergibt 422 `platzhalter_unbekannt`.
- **Textvorlage:**
  - `{id, art: "email"|"nachfass"|"textbaustein", name, betreff, inhalt, sprache, aktiv, ist_standard}`.
  - Beim Speichern prüft der Server die Platzhalter je `art` (§12.12).
  - `ist_standard = true` setzt den bisherigen Standard derselben Art und Sprache auf false.
- **Nachfass (Worker, täglich 08:00):**
  - Stufen aus `einstellung.nachfass_tage` (Startwert `[7, 14]`, Tage nach dem Versand). Standardvorlage `art = nachfass`.
  - Je Stufe genau eine Mail (deterministische `internet_message_id`).
  - Stopp bei angenommen, abgelehnt, storniert, abgelaufen oder von Hand.
  - `nachfass-fortsetzen` plant die nächste offene Stufe ab heute + (Abstand zur vorigen Stufe). Sind alle Stufen gesendet: 409 `nachfass_ende`.
- **`POST /emails`** (A-07, allgemeine Mail aus Vorlage): `{beschaeftigung_id, textvorlage_id?, betreff?, inhalt?, angebot_id?}`. Platzhalter: `angebot` mit `angebot_id`, sonst nur `briefanrede`, `person.*` und `firma.*`. Es entstehen `email_nachricht` und Verlaufseintrag. Ein Pixel gibt es nur mit `angebot_id`.

## Öffentliche Annahmeseite [A-08] (§12.12)

- Oberfläche: öffentliche Route `/annahme/:token` ohne Anmeldung, mobil bedienbar (T-01).
- API: `GET/POST /api/v1/annahme/{token}`.
- Protokoll-Kanal `kunde`.

```jsonc
// AnnahmeSeite – NIE EK, Faktor, Marge, Artikel-Ids, Projektdaten
{"firma": {"name"}, "angebot": {"nummer", "lexware_nummer", "datum", "gueltig_bis"},
 "einleitung": "…", "schlusstext": "…",   // Platzhalter ersetzt
 "positionen": [{"pos_nr", "text", "menge", "einheit", "vk_einzel", "rabatt_pct", "vk_gesamt", "ist_optional"}],
 "summe_netto": 1548.0, "hinweis_preise": "Alle Preise netto zuzüglich USt.",
 "kontakt": {"name", "email"},             // Ersteller bei EcoCan
 "status": "offen"|"angenommen"|"abgelaufen"|"nicht_mehr_gueltig",
 "angenommen_am": null, "angenommen_name": null}

// POST /annahme/{token}
{"name": "Maria Beispiel", "bestaetigt": true, "bemerkung": "bitte inkl. Option 4"|null}
// 422 validierung: name leer oder bestaetigt != true; Annahme genau einmal (bedingtes UPDATE)
```

- **Wirkung der Annahme:**
  - Status `angenommen`, Nachfass stoppt;
  - Verlaufseintrag (Quelle `kunde`);
  - Benachrichtigung `angebot_angenommen` an Ersteller und Projektverantwortlichen.
- Die Projektphase bleibt (Frage 32).
- `GET /t/{token}.gif`: zählt `oeffnungen` und setzt `erste_oeffnung_am`. Beim ersten Mal geht `angebot_geoeffnet` an den Ersteller. IP und User-Agent werden nicht gespeichert und nicht geloggt.

## Ergänzungen aus Block A, Scheibe B (Backend, Stand 22.12.2026)

Die folgenden Punkte präzisieren den Vertrag oder ergänzen Lücken. Am Datenmodell ändert sich nichts.

**Lexware-Export [A-01] (§12.11)**
- `details.exportiert_von` bei 409 `bereits_exportiert` ist `{id, kuerzel, name}` des ersten Exports (aus `lexware_export`).
- Die Zeichensatzprüfung gilt auch für **XLSX**, denn jedes Profil nennt einen Zeichensatz. Steuerzeichen, die XLSX nicht speichern kann, ergeben ebenfalls 422 `zeichen_nicht_darstellbar`.
- In `details` steht je Zelle und Zeichen ein Eintrag `{pos_nr, spalte, zeichen}`. Für die Kopfzeile ist `pos_nr = null`.
- Auch Überschriften bekommen den Formelschutz.
- 422 `keine_positionen` heißt: keine **Pflicht**position (nur optionale Positionen reichen nicht).
- Ungültiges `trennzeichen` oder ungültiger `zeichensatz` ergibt 422 `validierung`. `format_unbekannt` gilt für Datei- und Spaltenformat.
- Reihenfolge der Prüfungen: Status, `bereits_exportiert`, Profil (`profil_fehlt`/404), EK-Recht (403), Positionen, Mindestmarge (409, `details.gruende` nur mit `preise.ek_sehen`), Zeichensatz. Erst danach werden `exportiert_am` und `lexware_export` geschrieben.
- Die Kopfzeile `Access-Control-Expose-Headers` nennt `Content-Disposition, X-Export-Id`.

- **Exportprofile, Feldwerte:**
  - `trennzeichen` ist genau eines der Zeichen `;` `,` `|` oder der Tabulator. Der Tabulator wird in JSON als `"\t"` übertragen (ein Zeichen, U+0009). Die Texte `"Tab"` oder `"\\t"` (zwei Zeichen) ergeben 422 `validierung`.
  - `dezimaltrenner` ist `,` oder `.` (sonst 422 `validierung`).
  - `PATCH` mit `spalten` **ersetzt die ganze Liste** (geordnet, mindestens eine Spalte). Ohne `spalten` bleiben sie unverändert.
  - In der Antwort hat jede Spalte immer `format` (Standard `text`).

**Textvorlagen [A-07] (§12.12)**
- `GET /textvorlagen?aktiv=`: Standard `true` (nur aktive, wie bisher). `aktiv=false` liefert nur inaktive. Die Standardvorlage steht je `art` zuerst.
- `POST /textvorlagen` nimmt zusätzlich `aktiv` (Standard true) und `ist_standard` (Standard false).
- `PATCH /textvorlagen/{id}`: `name`, `betreff`, `inhalt`, `sprache`, `aktiv`, `ist_standard`. `art` ist nicht änderbar (422 `validierung`). Eine inaktive Vorlage ist nie Standard (`ist_standard` wird false).
- 409 `name_doppelt` bei gleichem Namen je `art` und `sprache`.
- `GET /mailings/platzhalter` bleibt unverändert (Verwendung `mailing`).

**Versand [A-07] [A-08] (§12.12)**
- Ohne `gueltig_bis`: 422 `validierung` mit `details[0].feld = "gueltig_bis"` (kein Versand, Frage 23).
- Ein Empfänger (`an_beschaeftigung_id` oder Ansprechpartner) bei einer **anderen Firma**: 422 `ansprechpartner_falsche_firma`. Ohne E-Mail oder anonymisiert: 422 `empfaenger_fehlt`.
- Unbekannte oder inaktive `textvorlage_id`: 404 `nicht_gefunden`. Ohne Vorlage, ohne Standardvorlage und ohne Betreff/Text: 422 `validierung`.
- Scheitert der Mail-Adapter beim Senden: 503 **`mailversand_fehlgeschlagen`** (neu). Es wird nichts gespeichert. `mailversand_nicht_konfiguriert` bleibt für einen fehlenden Adapter.
- `email_nachricht.textvorlage_id` ist die Vorlage, aus der Betreff/Text stammen. Ohne Vorlage (eigener Betreff und Text, keine Standardvorlage) ist sie `null`.
- Fehlt `{{angebot.annahme_link}}`, wird der Link als Satz „Ihr Angebot online ansehen und annehmen: …“ angehängt.
- Das Öffnungspixel steht im HTML-Teil, wenn `angebot_oeffnung_verfolgen = true`. Die Route `GET /t/{token}.gif` gibt es seit Scheibe C.
- `GET /angebote/{id}/versand-vorschau`: Vor dem ersten Versand steht statt des Links der Text „[Link zur Annahmeseite – wird beim ersten Versand erzeugt]“. Die Vorschau enthält kein Pixel.

**Angebot-Antwort [A-03] [A-07]**
- `freigabe` enthält zusätzlich `beantragt_von` (`{id, kuerzel, name}`), `beantragt_am` und `begruendung`. `begruendung` ist der Kommentar aus `freigabe-anfordern` (ohne EK, R-02 erlaubt), sonst `null`.
- `mails[]`: `{id, betreff, gesendet_am, empfaenger[], erste_oeffnung_am, oeffnungen}` je Mail mit `angebot_id`, älteste zuerst.

**Positionen: `ek_einzel = null` mit `artikel_id` [A-04] (§12.9, §12.10), Festlegung**
- Bei einem **neu gewählten** Artikel (neue Position oder geänderte `artikel_id`) gilt `ek_einzel: null` wie „nicht angegeben“. Der Server übernimmt den Listen-EK des Artikels (`ek_listenpreis`) und rechnet den Faktor nach 12.3.
- Bleibt der Artikel einer bestehenden Position gleich, **löscht** ein ausdrücklich gesendetes `ek_einzel: null` den EK. Dann ist ein direkter VK Pflicht (422 `preis_fehlt`).
- Ein angegebener `ek_einzel` geht immer vor dem Listen-EK.

**Dokumente am Angebot [A-07] (§12.12, Anhang `angebot_pdf`)**
- `POST /dokumente` nimmt zusätzlich `angebot_id` (Form-Feld).
  - Recht: `angebot.bearbeiten`.
  - Angebot nicht sichtbar: 404.
  - `firma_id` wird die Firma des Angebots. Eine abweichende `firma_id` ergibt 422 `validierung`.
- `GET /dokumente?angebot_id=` listet die Dokumente eines Angebots. `DokumentAusgabe` hat zusätzlich `angebot_id`.

**`POST /emails` [A-07]**
- Antwort 201 `EmailAusgabe` (wie `GET /emails/{id}`).
- Empfänger bei nicht sichtbarer Firma: 404. Mit `angebot_id` muss der Empfänger zur Firma des Angebots gehören (422 `ansprechpartner_falsche_firma`).
- `{{angebot.annahme_link}}` vor dem ersten Versand des Angebots: 409 `angebot_status`. Der Link wird hier **nicht** automatisch angehängt.
- Ohne `textvorlage_id` gibt es keine Standardvorlage; Betreff und Text sind dann Pflicht (422 `validierung`).
- 503 wie beim Versand (`mailversand_nicht_konfiguriert`, `mailversand_fehlgeschlagen`).

**Artikel [A-04] (§12.9)**
- R-02: Die Liste zeigt nur Artikel ohne Lieferant oder mit sichtbarem Lieferanten. PATCH auf einen anderen Artikel ergibt 404. Ein nicht sichtbarer `lieferant_firma_id` ergibt 404.
- `PATCH /artikel/{id}`: `lieferant_firma_id`, `artikelnummer`, `hersteller`, `bezeichnung`, `produktgruppe`, `einheit`, `ek_listenpreis`, `aktiv`, `aehnliche_bestaetigt`.
  - Ändern sich Lieferant, Nummer oder Bezeichnung, wird erneut abgeglichen (409 `artikel_doppelt` / `aehnliche_artikel`).
  - `ek_listenpreis` (auch `null`) ohne `preise.ek_sehen`: 403 `ek_recht_noetig`.
- `details.treffer[]` bei `aehnliche_artikel`: `{id, artikelnummer, bezeichnung, aehnlichkeit}`.
- `GET /artikel?suche=` sucht in Bezeichnung, Artikelnummer und Hersteller.

## Ergänzungen aus Block A, Scheibe C (Backend, Stand 22.12.2026)

Öffnung, Annahme, Nachfass und KI aus Lieferanten-PDF. Am Datenmodell ändert sich nichts.

**Öffentliche Routen ohne Login [A-08] (§12.12)**
- Beide Tokens sind UUIDs (122 Zufallsbits). Ein Token, das keine UUID ist, wird wie ein unbekanntes behandelt (keine Datenbankabfrage). Ein eigenes Rate-Limit gibt es nicht: §12.12 setzt auf die Länge der Tokens, die gleichbleibende Pixel-Antwort und 404 für jedes unbekannte Token. Eine Ablehnung über die Seite gibt es nicht.
- Das Zugriffslog der API (uvicorn) schreibt bei `/api/v1/t/` und `/api/v1/annahme/` statt der Client-Adresse `-`. Gespeichert werden weder IP noch User-Agent.
- Proxy: Caddy (`frontend/Caddyfile`) leitet `/api/*` schon an die API weiter. `/annahme/:token` ist eine Route der Oberfläche. Es war keine Änderung nötig.
- `GET /t/{token}.gif`: Gezählt wird nur, wenn `angebot_oeffnung_verfolgen = true` ist (auch für früher versendete Mails). Antwort immer `image/gif` (43 Bytes) mit `Cache-Control: no-store`, auch bei jedem internen Fehler. `angebot_geoeffnet` hat `bezug_tabelle = angebot`.
- `GET /annahme/{token}`: Platzhalter in Einleitung und Schlusstext mit dem Ansprechpartner des Angebots. Fehlt er oder ist er anonymisiert: Anrede „Sehr geehrte Damen und Herren“, `person.*` leer. `kontakt.email` kann `null` sein.
- `POST /annahme/{token}`: `name` 1 … 200 Zeichen (Rand-Leerzeichen werden entfernt), `bemerkung` höchstens 2000, `bestaetigt` muss `true` sein, unbekannte Felder ergeben 422 `validierung`. Reihenfolge der 409: `bereits_angenommen`, dann `abgelaufen` (Status versendet, aber nach `gueltig_bis`), sonst `nicht_annehmbar`.
- Verlaufseintrag der Annahme: Art `notiz`, Quelle `kunde`, `erfasst_von = null`, Text „Angenommen von … / Bemerkung: …“. Benachrichtigungen `angebot_angenommen` mit `bezug_tabelle = angebot`, an Ersteller und Projektverantwortlichen (eine je Person, auch wenn es dieselbe ist).

**Nachfass [A-08] (§12.12)**
- Worker-Job `nachfass` täglich 08:00 (vorher Platzhalter 07:00).
- Je Angebot eine eigene Transaktion (`FOR UPDATE SKIP LOCKED`). Scheitert der Mail-Adapter, bleibt das Angebot unverändert fällig (neuer Versuch beim nächsten Lauf); die anderen Angebote laufen weiter. Ist kein Mail-Adapter konfiguriert, ändert der Lauf nichts.
- Nächster Termin = erster Versandtag (Europe/Vienna) + `nachfass_tage[stufe]`, **frühestens am Folgetag**. So gehen nie zwei Stufen am selben Tag hinaus, auch wenn der Job länger nicht lief.
- Die Nachfass-Mail: `email_nachricht` mit `postfach_benutzer_id` = Ersteller, `textvorlage_id` = Standardvorlage `nachfass`, neuem `tracking_token`, `Reply-To` = Ersteller. Sie steht in `Angebot.mails`. **Geändert mit §12.16 (Befund B-A2, ab Migration 0006):** Der Job legt je Nachfass-Mail genau einen Verlaufseintrag an, siehe „Nachträge aus der Abnahme Block A“ unten. Damit steht sie auch im Firmenverlauf und in `GET /emails?firma_id=`.
- Ohne Standardvorlage `nachfass` (oder mit unbekannten Platzhaltern) gilt dasselbe wie ohne Empfänger: kein Versand, `angebot_nachfass_fehler`, `naechstes_nachfassen_am = null`.
- `nachfass-stoppen`: ohne Wirkung, wenn schon gestoppt (dann auch kein Verlaufseintrag). `nachfass-fortsetzen`: zusätzlich 409 `abgelaufen` nach `gueltig_bis`; ein Verlaufseintrag nur, wenn der Nachfass gestoppt war.

**KI aus Lieferanten-PDF [A-06] (§12.8, §12.9, §12.13)**
- Upload: Reihenfolge der Prüfungen `angebot.bearbeiten` (403), `preise.ek_sehen` (403 `ek_recht_noetig`), Sichtbarkeit (404), bearbeitbar (409 `angebot_gesperrt`), `lieferant_firma_id` sichtbar (404), Größe (413), leer (422 `pdf_leer`), MIME `application/pdf` und Anfang `%PDF` (422 `kein_pdf`), gleiches PDF am Angebot (409 `pdf_vorhanden`, `details.dokument_id`, `details.freigabe_id` oder `null`), Datenschutz-Sperre (503), Adapter (503), keine Zeile erkannt (422 `pdf_leer`). Erst danach werden Datei, Dokument und Freigabe gespeichert.
- `dokument.firma_id` ist der mit `lieferant_firma_id` angegebene Lieferant, sonst die Firma des Angebots. Ein über UID oder Namen erkannter Lieferant ist nur ein Vorschlag.
- `daten` zusätzlich: `angebot_nummer`; `lieferant.name` (Name der zugeordneten Firma) und `lieferant.zuordnung` (`eingabe` | `uid` | `name` | `null`). Name ähnlich heißt Trigramm ≥ 0,6 auf `name_normalisiert`, nur sichtbare Firmen.
- Vorschlag `artikel_aktion`: `verknuepfen` (gleiche Nummer beim Lieferanten bzw. ohne Nummer gleiche Bezeichnung), `keiner` (es gibt ähnliche Kandidaten, ein Mensch wählt), `neu` (sonst). `hinweise` je Zeile zusätzlich `ek_fehlt`. `artikel_kandidaten[].ek_listenpreis` fehlt ohne `preise.ek_sehen`.
- Glätten: Ändert der Adapter eine Ziffernfolge oder liefert er eine andere Anzahl Texte, bleibt der Originaltext (`glaettung_verworfen`).
- Entscheiden (`ki_angebot`): `positionen` sind Korrekturen je `zeile` (`weglassen`, `text`, `menge`, `einheit`, `ek_einzel`, `faktor`, `vk_einzel`, `produktgruppe`, `rabatt_pct`, `ist_optional`, `artikel_aktion`, `artikel_id`, `artikel_preis_aktualisieren`). Nicht gesendete Felder und nicht aufgeführte Zeilen gelten wie vorgeschlagen. Eine unbekannte oder doppelte `zeile` ergibt 422 `validierung`.
  - Preis: geänderter Faktor = `manuell`; geänderter VK = VK direkt (ohne Faktor); sonst rechnet der Server beim Freigeben nach §12.3 (`standard`/`projekt`). Ohne Faktor und ohne VK: 422 `preis_fehlt` mit `details.pos_nr` = Zeile.
  - Artikel: `neu` mit Nummer, die es beim Lieferanten schon gibt, verknüpft den vorhandenen Artikel (§12.9, Regel 1). Ohne Nummer: gleiche Bezeichnung 409 `artikel_doppelt`, ähnliche ohne `aehnliche_bestaetigt` 409 `aehnliche_artikel` (je mit `details.zeile`). `verknuepfen` mit unbekanntem oder nicht sichtbarem Artikel: 422 `artikel_unbekannt`. Neue Artikel bekommen Lieferant, Nummer, Hersteller, geglättete Bezeichnung, Produktgruppe, Einheit und den EK als `ek_listenpreis`.
  - Alle Zeilen weggelassen: 422 `keine_positionen`. Angebot oder PDF gelöscht: 409 `freigabe_veraltet`.
  - Ohne `preise.ek_sehen` ergeben Freigeben und Ablehnen 403 `ek_recht_noetig`. Jeder Fehler lässt die Freigabe offen.
  - `freigabe_entschieden` an die beantragende Person nur, wenn jemand anderes entschieden hat.
- Neue Umgebungsvariable `KI_DOKUMENTE_EXTERN` (Standard `false`, siehe `.env.example`). `GET /system/adapter` zeigt beim Eintrag `ki` zusätzlich `dokumente_extern: bool` und die Kennung A-06.
- Beispiel-PDF: `backend/app/integrationen/beispieldaten/lieferantenangebot_beispiel.pdf` (fiktiver Lieferant), erzeugt mit `uv run python -m app.integrationen.beispieldaten.lieferantenangebot_erzeugen`.

### Klärungen aus dem Frontend (Scheibe C)

1. **[A-08] `Angebot.nachfass.gestoppt_grund`** (abgeleitet, keine neue Spalte): `null`, solange ein Nachfass geplant ist oder das Angebot noch nicht versendet wurde. Sonst:
   - `angenommen` | `abgelehnt` | `storniert` aus dem Status;
   - `alle_stufen`: alle Stufen aus `nachfass_tage` sind versendet;
   - `keine_email`: der Job konnte nicht senden (Ansprechpartner ohne E-Mail, anonymisiert, falsche Firma oder keine Standardvorlage `nachfass`), Benachrichtigung `angebot_nachfass_fehler`;
   - `abgelaufen`: nach `gueltig_bis` (Benachrichtigung `angebot_abgelaufen`);
   - `von_hand`: `nachfass-stoppen`.
   - Gibt es mehrere dieser Ereignisse, gilt das jüngste (z. B. Fehler, dann fortgesetzt, dann von Hand gestoppt: `von_hand`).
   - `{"stufe", "naechstes_am", "stufen_gesamt", "gestoppt_grund"}`.
2. **[A-06] `GET /freigaben`** hat zusätzlich die Filter `bezug_tabelle` und `bezug_id`. Beispiel: `?typ=ki_angebot&status=offen&bezug_tabelle=angebot&bezug_id=7`. Es gelten weiter die Sichtbarkeitsregeln (Firma sichtbar).
3. **[A-06] `dokumente_extern`** steht im Abschnitt „Adapter-Status“ (Block P, Scheibe C).
4. **[A-08] Annahme-Bemerkung:** Die Ausgabe heißt `Angebot.annahme.bemerkung` (Spalte `annahme_bemerkung`). Eingabe ist das Feld `bemerkung` im Body von `POST /annahme/{token}`. Die öffentliche `AnnahmeSeite` zeigt die Bemerkung nicht.
5. **[A-06] Entscheiden über `ki_angebot`, Preisregeln je Zeile** (Vergleich mit dem Vorschlag):
   - `faktor` anders als im Vorschlag: VK = EK × Faktor, `faktor_quelle = manuell`. Ein gleichzeitig gesendeter `vk_einzel` wird **ignoriert**.
   - Sonst `vk_einzel` anders als im Vorschlag: VK direkt, Faktor leer (`faktor: null` darf mitkommen).
   - Sonst rechnet der Server nach §12.3 (Faktor aus Projekt bzw. Produktgruppe, `standard`/`projekt`).
   - Weder Faktor noch VK ermittelbar (z. B. `faktor_fehlt` und kein VK): 422 `preis_fehlt`, `details.pos_nr` = Zeile. Die Freigabe bleibt offen.
   - **Unbekannte Felder in `positionen[]` werden ignoriert.** Die ganze Vorschlagszeile (mit `artikel_kandidaten`, `hinweise`, `text_original`, `faktor_quelle`, `artikelnummer`, `hersteller`) darf also gesendet werden. Ausgewertet werden nur die Felder aus dem Abschnitt oben. `artikelnummer` und `hersteller` sind beim Entscheiden nicht änderbar.
6. **[A-06] `lieferant_firma_id` beim Entscheiden** ist immer erlaubt, auch wenn kein Lieferant erkannt wurde (`lieferant.firma_id = null`). Sie überschreibt den Vorschlag und gilt für den Abgleich und die Anlage neuer Artikel (§12.9). Ist die Firma nicht sichtbar oder unbekannt: 404.
7. **[A-06] 409 `pdf_vorhanden`:** `details = {"dokument_id": 31, "freigabe_id": 12|null}` (`null`, wenn die Freigabe zu diesem PDF schon entschieden ist).
8. **[A-08] Benachrichtigungen `angebot_angenommen`, `angebot_geoeffnet`, `angebot_abgelaufen`, `angebot_nachfass_ende`, `angebot_nachfass_fehler`** haben `bezug_tabelle = "angebot"` und `bezug_id` = Angebot. `GET /benachrichtigungen` liefert dazu `projekt_id` (Projekt des Angebots oder `null`).
9. **[A-08] „Projekt auf Auftrag setzen“** (§12.12): Es gibt **keinen eigenen Endpunkt**. §12.12 sieht nur vor, dass die Benachrichtigung die Aktion anbietet. Die Phase ändert ein Mensch, weil P-03/P-08 beim Wechsel auf „Auftrag“ eine Wiedervorlage und einen Verantwortlichen verlangen. Die Oberfläche nimmt `projekt_id` aus der Benachrichtigung und ruft `PATCH /projekte/{projekt_id}` mit `{"phase": "auftrag", "wiedervorlage_am": …}` auf (Regeln und Fehler wie in Block P).

## Nachträge aus der Abnahme Block A (Befunde B-A1, B-A2) [K-14] [A-06] [A-08] [P-19] (§12.16)

**Nachfass-Mail bei der Firma [K-14] [A-08] (B-A2, Migration 0006)**
- Neuer Wert `verlaufseintrag.quelle = "system"`: Eintrag aus einem Worker-Job.
- Der Job `nachfass` legt je gesendeter Nachfass-Mail genau einen Verlaufseintrag an. Er liegt in derselben Transaktion wie die Mail und wird vor dem Senden geschrieben. Scheitert der Versand, gibt es weder Mail noch Eintrag. Ein doppelter Lauf ergibt keinen zweiten Eintrag.
  - Art `email`, Quelle `system`;
  - `firma` und `projekt_id` aus dem Angebot, `person` = Empfänger;
  - `zeitpunkt` = `gesendet_am`;
  - `betreff` = „Angebot {nummer} Nachfass (Stufe {n}): {Betreff der Mail}“;
  - `email_nachricht_id` = die Mail;
  - `erfasst_von` = Ersteller des Angebots (die Mail geht in seinem Namen hinaus).
- Folge: Die Nachfass-Mail steht im Firmenverlauf (`GET /firmen/{id}/verlauf`) und in `GET /emails?firma_id=`, wie die Mail beim Erstversand.
- 0006 trägt für schon versendete Nachfass-Mails einen Eintrag nach (`person = null`).
- [P-19] Einträge mit `quelle = system` zählen nicht als „letzter Kontakt“ für die KI-Bewertung.

**Produktgruppe als Vorschlag [A-06] (B-A1, ohne Schemaänderung)**
- Beim Hochladen schlägt der KI-Adapter für Zeilen ohne Gruppe aus einem Artikel eine Produktgruppe vor (nur aktive Gruppen, nur Code und Name gehen an den Adapter). Mit dieser Gruppe rechnet der Server Faktor und VK nach §12.3 (`faktor_quelle` `standard`/`projekt`).
- `freigabe.daten.positionen[]` zusätzlich:
  - `produktgruppe_quelle`: `"artikel"` (aus dem gefundenen Artikel), `"vorschlag"` (vom Adapter) oder `null` (keine Gruppe);
  - Hinweis `gruppe_vorgeschlagen`, wenn die Gruppe ein Vorschlag ist;
  - Hinweis `gruppe_vorschlag_verworfen`, wenn der Adapter einen unbekannten Code geliefert hat. Bei einer Antwort mit falscher Länge steht er in `daten.hinweise`. Die Zeile bleibt ohne Gruppe.
- Passt keine Gruppe oder gibt es zur Gruppe keinen Faktor: wie bisher `faktor_fehlt`, kein VK.
- Datenschutz: Die Sperre `KI_DOKUMENTE_EXTERN` gilt auch für den Vorschlag (503 wie bisher).
- Entscheiden (`ki_angebot`), Vorrang für die Gruppe je Zeile:
  1. `produktgruppe` aus der Korrektur, auch `null`;
  2. sonst die Gruppe des tatsächlich verknüpften Artikels, wenn er eine hat;
  3. sonst der Vorschlag aus `daten`.
  - Ein neu angelegter Artikel bekommt diese Gruppe. Ein verknüpfter Artikel wird nicht geändert.
  - „Korrektur“ heißt: Das Feld `produktgruppe` ist in der Zeile **mitgesendet**. Fehlt es, gibt es keine Korrektur (dann Schritt 2 und 3). Ein mitgesendetes `null` heißt „keine Gruppe“; die Gruppe des verknüpften Artikels wird dann auch für die Position nicht übernommen.
  - Wird nur die Gruppe geändert und kommen `faktor` und `vk_einzel` unverändert aus dem Vorschlag mit, gelten sie als nicht von Hand geändert (Vergleich mit dem Vorschlag, Klärung 5). Der Server rechnet Faktor und VK mit der neuen Gruppe nach §12.3 neu (`faktor_quelle` `standard`/`projekt`).
  - Reihenfolge der Hinweise je Zeile: `glaettung_verworfen`, `menge_unklar`, `gruppe_vorgeschlagen` bzw. `gruppe_vorschlag_verworfen`, `ek_fehlt`, `faktor_fehlt`.
- Test-Adapter: Er arbeitet regelbasiert über Stichwörter (Name und Code der Gruppe, feste Liste für die Codes `leuchten` und `steuerung`, §12.16). Genau ein Treffer ergibt einen Vorschlag, sonst keinen.
- Erwartung mit dem Beispiel-PDF und nur der Gruppe `leuchten` (mit Standardfaktor): Die Zeilen 1 und 2 bekommen `leuchten` mit Faktor und VK. Die Zeilen 3 bis 5 bekommen `faktor_fehlt`.

## Einstellungen (Ergänzung zu Block P, Scheibe B)

| Schlüssel | Typ | Startwert (0005) |
|---|---|---|
| `mindestmarge_pct` | Zahl 0 … 100, **nicht null** (422 `wert_pflicht`) | 20 |
| `nachfass_tage` | `liste_ganzzahl` 1 … 365, nicht leer, ohne Doppelte, **aufsteigend** gespeichert (**geändert**, bisher Zahl). Die API **sortiert** beim Speichern; eine absteigende Eingabe wird angenommen und aufsteigend zurückgegeben | [7, 14] |
| `angebot_gueltig_tage` | ganze Zahl 1 … 365 | 30 |
| `angebot_oeffnung_verfolgen` | true/false | true |

## Neue Fehlercodes und Benachrichtigungen (Block A)

| HTTP | code |
|---|---|
| 403 | `ek_recht_noetig` |
| 404 | `nicht_gefunden` (Angebot, Position, Artikel, Produktgruppe, Exportprofil, Textvorlage, Token) |
| 409 | `angebot_gesperrt`, `angebot_status`, `status_wechsel_unzulaessig`, `angebot_nicht_loeschbar`, `mindestmarge_freigabe_noetig`, `keine_freigabe_noetig`, `freigabe_offen`, `freigabe_veraltet`, `bereits_exportiert`, `bereits_versendet`, `bereits_angenommen`, `nicht_annehmbar`, `abgelaufen`, `nachfass_ende`, `pdf_vorhanden`, `artikel_doppelt`, `aehnliche_artikel`, `lexware_nummer_doppelt`, `profil_benutzt`, `name_doppelt`, `code_doppelt` |
| 413 | `datei_zu_gross` |
| 422 | `preis_fehlt`, `faktor_ohne_ek`, `vertriebsweg_fehlt`, `ansprechpartner_falsche_firma`, `keine_positionen`, `empfaenger_fehlt`, `anhang_unbekannt`, `platzhalter_unbekannt`, `zeichen_nicht_darstellbar`, `quelle_unbekannt`, `format_unbekannt`, `profil_fehlt`, `kein_pdf`, `pdf_leer`, `artikel_unbekannt`, `produktgruppe_unbekannt`, `wert_pflicht`, `validierung` |
| 503 | `adapter_nicht_konfiguriert` (KI, auch Datenschutz-Sperre `KI_DOKUMENTE_EXTERN`), `mailversand_nicht_konfiguriert`, `mailversand_fehlgeschlagen` (Adapter hat beim Senden einen Fehler gemeldet, nichts gespeichert) |

Benachrichtigung `art` zusätzlich:
- `angebot_angenommen` (Schlüssel `angebot_angenommen:{angebot_id}:{benutzer_id}`);
- `angebot_geoeffnet` (`angebot_geoeffnet:{email_id}`);
- `angebot_abgelaufen` (`angebot_abgelaufen:{angebot_id}`);
- `angebot_nachfass_ende` (`angebot_nachfass_ende:{angebot_id}`);
- `angebot_nachfass_fehler` (`angebot_nachfass_fehler:{angebot_id}:{stufe}`);
- `freigabe_offen` / `freigabe_entschieden` auch für `mindestmarge` und `ki_angebot`.

---

# Block B: Bestellungen, Lieferungen, Vorjahresvergleich, Garantie je Lieferung [B-01] [B-02] [B-03] [P-18] [A-01] [P-10] [R-01] [R-02] [T-05] [T-06] [T-08]

Grundlage: `docs/architektur.md` §13 (Migration 0007). Es gelten die Regeln aus Block K, P und A:
- Auswahlwerte als `code`, Antworten `{"code", "bezeichnung"}`;
- `Seite[...]`, Fehler `{code, meldung, details}`;
- unbekannte Felder ergeben 422 `validierung`;
- Beträge als JSON-Zahl, höchstens 2 Nachkommastellen, ≥ 0 (sonst 422 `validierung`);
- Geschäftsjahr `gj` = Startjahr (2026 = 1.7.2026–30.6.2027).

Zusätzlich gilt:
- **MCP-Token:** Alle schreibenden Endpunkte dieses Blocks ergeben 403 `mcp_nur_ueber_entwurf` (T-08). Lesend gibt es `bestellungen_suchen`, `bestellung_lesen`, `bestellungen_vergleich`.
- **Datenbankfehler:** Trigger aus 0007 melden `check_violation`, die Meldung beginnt mit dem Code (z. B. `bestellung_hat_lieferungen: …`). Die API bildet sie auf den Code unten ab, Fremdschlüsselfehler auf 409. Nie 500. Die API prüft vorher selbst. `anteil_zu_hoch` kommt aus einem **verzögerten** Constraint-Trigger und erscheint erst beim `COMMIT`: Die Abbildung muss `commit()` ebenso umschließen wie `flush()`.
- **Werte vom Bezug (§13.1):** `lieferung.projekt_id = null` heißt „wie die Bestellung“. Bei einer Reklamation mit Lieferung kommen Projekt und Lieferant aus der Lieferung.

## Rechte und Sichtbarkeit [R-01] [R-02] (§13.10)

- **Lesen:** Eine Bestellung ist sichtbar, wenn der Kunde sichtbar ist **oder** ihr Projekt **oder** das wirksame Projekt einer ihrer Lieferungen **oder** man selbst Verkäufer ist. Sonst **404**. Kein eigenes Leserecht. Lieferungen folgen ihrer Bestellung.
- Der **Lieferant** einer sichtbaren Bestellung wird immer mit Id und Name gezeigt, dazu `sichtbar: true|false` (nur dann verlinken).
- **Schreiben:** `bestellung.bearbeiten` (Bestellungen und Lieferungen). `kunde_beteiligen` zusätzlich `projekt.bearbeiten`. Reklamationen weiter `projekt.bearbeiten`, Rechnungen `rechnung.bearbeiten`.
- **Ohne `preise.ek_sehen` (R-02):** Die API **entfernt** (Felder fehlen ganz):
  - Bestellung: `ek_netto`, `marge_eur`, `marge_pct`, `ek_aufgeteilt`;
  - Lieferung: `ek_netto`;
  - Vergleich: `ek_netto`, `marge_eur`, `marge_pct`, `anzahl_ohne_ek` und deren Veränderungen, ebenso in `monate[]`;
  - Bestellvorschlag: alle `ek_*`;
  - `GET /protokoll` bei `tabelle` `bestellung`/`lieferung`: `ek_netto` in `alt`/`neu`.
  - Eingabe `ek_netto` (Bestellung, Lieferung): 403 `ek_recht_noetig`. `PATCH` lässt einen verborgenen EK unverändert.
  - `sortierung` nach `ek_netto`, `marge_eur`, `marge_pct`: 403 `ek_recht_noetig`.
  - `anteil_zu_hoch` beim EK: `details` nur `{feld}`.

## Endpunkte

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/bestellungen?gj=&kunde_id=&lieferant_id=&firma_id=&projekt_id=&ohne_projekt=&verkaeufer_id=&konzern_id=&lieferstatus=&suche=&datum_von=&datum_bis=&sortierung=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[BestellungKurz]`; 403 `ek_recht_noetig` (Sortierung) |
| GET | `/bestellungen/vergleich?gj=&vergleich=zeitraum\|ganzes_jahr&<Filter wie Liste>` | angemeldet, R-02 | 200 `Vergleich`; 422 `validierung` |
| GET | `/bestellungen/{id}` | angemeldet, R-02 | 200 `Bestellung`; 404 |
| POST | `/bestellungen` | `bestellung.bearbeiten` | 201 `Bestellung`; 403 `ek_recht_noetig`, `keine_berechtigung` (`kunde_beteiligen` ohne `projekt.bearbeiten`); 404 (Angebot nicht sichtbar); 409 `angebot_status`, `bestellung_vorhanden`; 422 `firma_unbekannt`, `kein_lieferant`, `projekt_unbekannt`, `projekt_verloren`, `kunde_nicht_beteiligt`, `verkaeufer_fehlt`, `benutzer_unbekannt`, `angebot_passt_nicht`, `auswahlwert_unbekannt`, `validierung` |
| PATCH | `/bestellungen/{id}` | `bestellung.bearbeiten`, R-02 | 200 `Bestellung`; 403; 404; 409 `bestellung_storniert`, `bestellung_hat_lieferungen`, `keine_lieferung`, `status_wechsel_unzulaessig`; 422 wie POST, dazu `geschaeftsjahr_wechsel`, `anteil_zu_hoch` |
| POST | `/bestellungen/{id}/stornieren` | `bestellung.bearbeiten`, R-02 | 200 `Bestellung`; 404; 409 `bestellung_hat_lieferungen`, `bestellung_storniert`, `status_wechsel_unzulaessig`; 422 `validierung` (Grund fehlt) |
| GET | `/bestellungen/{id}/lieferungen` | angemeldet, R-02 | 200 `[Lieferung]`; 404 |
| POST | `/bestellungen/{id}/lieferungen` | `bestellung.bearbeiten`, R-02 | 201 `Lieferung`; 403 `ek_recht_noetig`; 404; 409 `bestellung_storniert`, `lieferschein_doppelt`; 422 `projekt_unbekannt`, `projekt_verloren`, `kunde_nicht_beteiligt`, `lieferdatum_vor_bestellung`, `garantie_monate_fehlt`, `anteil_zu_hoch`, `validierung` |
| GET | `/lieferungen?firma_id=&projekt_id=&bestellung_id=&in_garantie=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[Lieferung]` |
| GET | `/lieferungen/{id}` | angemeldet, R-02 | 200 `Lieferung`; 404 |
| PATCH | `/lieferungen/{id}` | `bestellung.bearbeiten`, R-02 | 200 `Lieferung`; 403; 404; 409 `bestellung_storniert`, `lieferschein_doppelt`; 422 wie POST |
| DELETE | `/lieferungen/{id}` | `bestellung.bearbeiten`, R-02 | 204; 403; 404; 409 `lieferung_in_reklamation`, `bestellung_geliefert` |
| GET | `/angebote/{id}/bestellvorschlag` | `bestellung.bearbeiten`, R-02 | 200 `Bestellvorschlag`; 404; 409 `angebot_status` |
| GET | `/lieferanten?suche=&limit=` | `bestellung.bearbeiten` oder `angebot.bearbeiten` | 200 `[{"id", "name", "ort"}]` – alle Firmen mit Typ `lieferant`, **ohne** Zeilenfilter R-02 (Auswahl beim Anlegen, §13.6); `limit` Standard 20, max. 100; 403 |
| POST / PATCH | `/reklamationen`, `/reklamationen/{id}` | wie Block P | zusätzlich 422 `lieferung_unbekannt` (auch: nicht sichtbar), `lieferung_passt_nicht` |
| POST / PATCH | `/rechnungen`, `/rechnungen/{id}` | wie Block P | zusätzlich 422 `bestellung_unbekannt`, `bestellung_passt_nicht` |

Es gibt **kein** `DELETE /bestellungen/{id}` (405). Fehleingaben werden storniert (§13.4).

**Filter `GET /bestellungen`:**
- `firma_id`: als Kunde **oder** Lieferant (Reiter in Firma-Detail; `BestellungKurz.rolle` sagt, welche).
- `projekt_id`: Projekt der Bestellung **oder** wirksames Projekt einer Lieferung (Reiter in Projekt-Detail).
- `ohne_projekt=true`: `projekt_id IS NULL` an der Bestellung.
- `konzern_id`: Konzern des Kunden.
- `lieferstatus`: wiederholbar, `offen` | `teilgeliefert` | `geliefert` | `storniert`. Ohne Angabe: alle.
- `suche`: Teil von Nummer, Konditionen, Name von Kunde oder Lieferant.
- `sortierung`: `-bestelldatum` (Standard) | `bestelldatum` | `nummer` | `-nummer` | `-vk_netto` | `vk_netto` | `-marge_eur` | `-marge_pct` (Marge nur mit `preise.ek_sehen`).
- `pro_seite`: max. 200.

## Bestellung [B-01] [B-02] (§13.2–§13.6)

```jsonc
// BestellungNeu (POST /bestellungen)
{"kunde_firma_id": 12,                    // Pflicht (bei aus_angebot Vorschlag = angebot.firma_id); sichtbar
 "lieferant_firma_id": 9,                 // Pflicht; muss existieren (422 firma_unbekannt) und Typ lieferant haben (422 kein_lieferant); Sichtbarkeit NICHT nötig (§13.6); ≠ Kunde
 "projekt_id": 7|null,                    // optional (B-02); sichtbar, nicht verloren; Kunde am Projekt beteiligt
 "kunde_beteiligen": {"rolle": "elektriker"}|null,   // legt die fehlende Beteiligung an (Code der Liste projektrolle); + projekt.bearbeiten
 "verkaeufer_id": 3|null,                 // null = Vorschlag: Verantwortlicher des Projekts → Ersteller des Angebots → man selbst (wenn ist_verkaeufer); sonst 422 verkaeufer_fehlt
 "bestelldatum": "2026-12-22"|null,       // Standard heute; bestimmt Geschäftsjahr und Nummer
 "liefertermin": "2027-02-15"|null,
 "konditionen": "30 Tage netto, frei Baustelle"|null,
 "vk_netto": 18450.00,                    // Pflicht (bei aus_angebot Vorschlag)
 "ek_netto": 12900.00|null,               // nur mit preise.ek_sehen (sonst 403 ek_recht_noetig)
 "angebot_id": 5|null,                    // nur Verknüpfung: Angebot sichtbar; Kunde = Angebotsfirma oder am Projekt des Angebots beteiligt (sonst 422 angebot_passt_nicht)
 "aus_angebot": {"angebot_id": 5, "gruppe_lieferant_id": 9|null, "optionen": [81, 82]}|null,
 "trotzdem": false,                       // nur bei aus_angebot: zweite Bestellung gleicher Lieferant trotzdem anlegen
 "notiz": "…"|null, "zusatzfelder": {}}
// keine "nummer" (422 validierung), kein "status" (neu = offen), kein "garantie_*"
```

**`aus_angebot`** (§13.11):
- Angebot sichtbar (sonst 404) und `status = angenommen` (sonst 409 `angebot_status`).
- `gruppe_lieferant_id`: die Gruppe aus dem Bestellvorschlag (`null` = Positionen ohne Lieferant). `optionen`: Positions-Ids optionaler Positionen **dieser Gruppe** (fremde Id → 422 `validierung`).
- Nicht mitgesendete Felder werden vorgeschlagen: `kunde_firma_id`, `projekt_id`, `verkaeufer_id`, `vk_netto` (Σ Pflichtpositionen der Gruppe + Optionen), `ek_netto` (Σ EK derselben Positionen, nur wenn alle einen EK haben; auch ohne `preise.ek_sehen`, dann unsichtbar gespeichert). `angebot_id` wird gesetzt.
- Gibt es schon eine nicht stornierte Bestellung mit diesem Angebot und diesem `lieferant_firma_id`: 409 `bestellung_vorhanden`, `details: {"bestellung_id", "nummer"}`. Mit `"trotzdem": true` wird angelegt.
- `aus_angebot` und `angebot_id` zugleich: `angebot_id` muss gleich sein (sonst 422 `validierung`).

**Kunde und Firmentyp** (§13.6, Startwert Frage 33): Hat der Kunde weder Typ `kunde` noch einen Partner-Typ, ergänzt die API `kunde` und meldet `hinweise: ["typ_kunde_ergaenzt"]`.

```jsonc
// BestellungAenderung (PATCH) – alles optional
{"kunde_firma_id", "lieferant_firma_id",  // nur ohne Lieferungen (409 bestellung_hat_lieferungen)
 "projekt_id", "kunde_beteiligen", "verkaeufer_id",
 "bestelldatum",                          // nur innerhalb des Geschäftsjahres (422 geschaeftsjahr_wechsel)
 "liefertermin", "konditionen", "vk_netto", "ek_netto", "angebot_id", "notiz", "zusatzfelder",
 "status": "offen"|"geliefert"}           // geliefert nur mit Lieferung (409 keine_lieferung); storniert nur über /stornieren
// Nach Storno sind nur notiz und zusatzfelder änderbar (409 bestellung_storniert mit details.feld)
// Beträge senken unter die Summe der Anteile: 422 anteil_zu_hoch
```

```jsonc
// POST /bestellungen/{id}/stornieren
{"grund": "Fehleingabe"}                  // Pflicht, nicht leer; nur ohne Lieferungen, nur aus offen
```

```jsonc
// Bestellung (Antwort)
{"id": 3, "nummer": "B-2627-001", "geschaeftsjahr": 2026,
 "kunde": {"id", "name"}, "lieferant": {"id", "name", "sichtbar": true},
 "projekt": {"id", "nummer", "name"}|null,
 "angebot": {"id", "nummer", "lexware_nummer"}|null,
 "verkaeufer": {"id", "kuerzel", "name"}|null,
 "bestelldatum": "2026-12-22", "liefertermin": null, "konditionen": "…",
 "vk_netto": 18450.0,
 "status": "offen"|"geliefert"|"storniert",
 "lieferstatus": "offen"|"teilgeliefert"|"geliefert"|"storniert",   // abgeleitet (§13.3)
 "storno_grund": null|"…",
 "anzahl_lieferungen": 2, "letzte_lieferung": "2027-01-10"|null,
 "vk_aufgeteilt": 9000.0,                 // Σ VK-Anteile der Lieferungen
 // nur mit preise.ek_sehen:
 "ek_netto": 12900.0|null, "marge_eur": 5550.0|null, "marge_pct": 30.08|null, "ek_aufgeteilt": 6300.0,
 "lieferungen": [Lieferung],
 "projektwerte": [{"projekt": {"id", "nummer", "name"}|null, "vk_netto": 9000.0, "herkunft": "anteil"|"rest",
                   "ek_netto": 6300.0}],  // aus v_bestellung_projekt; ek_netto nur mit preise.ek_sehen
 "rechnungen": [{"id", "art", "nummer", "rechnungsdatum", "betrag_netto"}],   // art eingang nur mit preise.ek_sehen
 "dokumente": 1,                          // Anzahl mit dokument.bestellung_id
 "hinweise": [],                          // nur in der Antwort auf POST/PATCH: typ_kunde_ergaenzt, projekt_phase_pruefen
 "notiz", "zusatzfelder": {}, "erstellt_am", "geaendert_am"}

// BestellungKurz (Liste): id, nummer, geschaeftsjahr, bestelldatum, kunde, lieferant, projekt, verkaeufer, konditionen,
//                         vk_netto, lieferstatus, anzahl_lieferungen, rolle ("kunde"|"lieferant", nur bei Filter firma_id),
//                         nur mit preise.ek_sehen: ek_netto, marge_eur, marge_pct
```

- `hinweise: ["projekt_phase_pruefen"]`, wenn das Projekt noch in einer Pipeline-Phase ist. Die Phase ändert sich nicht automatisch (§13.6).
- `POST /dokumente` mit `bestellung_id` (Spalte gibt es seit 0001): Recht `bestellung.bearbeiten`, sichtbar wie die Bestellung; `GET /dokumente?bestellung_id=` listet sie. `DokumentAusgabe` enthält zusätzlich `"bestellung_id": 3|null`.

## Lieferungen [B-02] [P-18] (§13.8, §13.9)

```jsonc
// LieferungNeu (POST /bestellungen/{id}/lieferungen)
{"lieferdatum": "2027-01-10",             // Pflicht, nicht vor bestelldatum (422 lieferdatum_vor_bestellung)
 "lieferschein_nr": "LS-4711"|null,       // je Bestellung eindeutig (409 lieferschein_doppelt)
 "umfang": "1. Teil: 40 Hallenstrahler"|null,
 "projekt_id": 8|null,                    // null = Projekt der Bestellung; gleiches Projekt wie Bestellung wird als null gespeichert
 "vk_netto": 9000.00|null,                // Anteil am Bestellwert (Σ ≤ bestellung.vk_netto, sonst 422 anteil_zu_hoch); nur wenn Bestellwert gesetzt
 "ek_netto": 6300.00|null,                // Anteil EK; nur mit preise.ek_sehen
 "garantie_monate": 24|null,              // null = einstellung garantie_monate_standard (leer → 422 garantie_monate_fehlt); 0 = keine Garantie
 "letzte_lieferung": false}               // true: Bestellung danach auf geliefert
// kein "garantie_bis" (422 validierung) – das rechnet die Datenbank
// LieferungAenderung (PATCH /lieferungen/{id}): lieferdatum, lieferschein_nr, umfang, projekt_id, vk_netto, ek_netto, garantie_monate (alle optional; lieferdatum, garantie_monate nicht null)

// Lieferung (Antwort)
{"id": 21, "bestellung": {"id", "nummer", "kunde": {"id", "name"}, "lieferant": {"id", "name"}},
 "lieferdatum": "2027-01-10", "lieferschein_nr": "LS-4711", "umfang": "…",
 "projekt": {"id", "nummer", "name"}|null,   // wirksames Projekt
 "projekt_abweichend": true,              // eigene Zuordnung (lieferung.projekt_id gesetzt)
 "vk_netto": 9000.0|null,
 "ek_netto": 6300.0|null,                 // nur mit preise.ek_sehen
 "garantie_monate": 24, "garantie_bis": "2029-01-10",
 "in_garantie": true,                     // garantie_bis >= heute (Stichtag); bei 0 Monaten false
 "reklamationen": 0,                      // Anzahl Reklamationen mit dieser Lieferung
 "erstellt_am", "geaendert_am"}
```

- **Projekt** (abweichend): sichtbar (422 `projekt_unbekannt`), nicht `verloren` (422 `projekt_verloren`), Kunde der Bestellung daran beteiligt (422 `kunde_nicht_beteiligt`).
- `GET /lieferungen` (Auswahl in der Reklamation, Reiter in Projekt-Detail):
  - `firma_id`: Kunde der Bestellung **oder** am wirksamen Projekt beteiligt;
  - `projekt_id`: wirksames Projekt;
  - `in_garantie=true|false`;
  - stornierte Bestellungen haben keine Lieferungen; Sortierung `lieferdatum` absteigend.

## Vorjahresvergleich [B-03] (§13.7, Startwert Frage 34)

```jsonc
// GET /bestellungen/vergleich?gj=2026  (Stichtag 15.12.2026, laufendes GJ → vergleich "zeitraum")
{"gj": 2026, "vorjahr": 2025, "vergleich": "zeitraum"|"ganzes_jahr", "stichtag": "2026-12-15",
 "zeitraum": {"von": "2026-07-01", "bis": "2026-12-15"},
 "vorjahr_zeitraum": {"von": "2025-07-01", "bis": "2025-12-15"},   // 29.2. → 28.2.
 "aktuell": {"anzahl": 14, "vk_netto": 182400.0,
             "ek_netto": 121300.0, "marge_eur": 52100.0, "marge_pct": 30.05, "anzahl_ohne_ek": 2},   // EK/Marge nur mit preise.ek_sehen
 "vorjahr_werte": {"anzahl": 11, "vk_netto": 150200.0, "ek_netto": 99800.0, "marge_eur": 46900.0, "marge_pct": 31.97, "anzahl_ohne_ek": 0},
 "veraenderung": {"anzahl": 3, "anzahl_pct": 27.27, "vk_netto": 32200.0, "vk_pct": 21.44,
                  "marge_eur": 5200.0, "marge_eur_pct": 11.09, "marge_pct_punkte": -1.92},   // _pct null bei Vorjahr 0
 "monate": [{"monat": "2026-07", "aktuell": {"anzahl": 2, "vk_netto": 24000.0, "marge_eur": 7100.0},
             "vorjahr_werte": {"anzahl": 1, "vk_netto": 9000.0, "marge_eur": 2500.0}}]}   // Juli … Juni; im Modus zeitraum bis zum Stichtagsmonat
```

- Ohne `gj`: laufendes Geschäftsjahr. Ohne `vergleich`: `zeitraum` für das laufende GJ, `ganzes_jahr` sonst.
- Grundlage `bestelldatum`; **stornierte zählen nie**; Marge nur über Bestellungen mit EK (`marge_pct = marge_eur / Σ VK dieser Bestellungen`).
- Dieselben Filter und derselbe Zeilenfilter R-02 wie die Liste (`lieferstatus=storniert` ergibt leere Summen).
- Eine Umsetzung: `bestellung_dienst.kennzahlen()` (§13.7).

## Bestellvorschlag aus dem Angebot [A-01] [B-01] (§13.11)

```jsonc
// GET /angebote/{id}/bestellvorschlag  (nur status angenommen, sonst 409 angebot_status)
{"angebot": {"id", "nummer", "firma": {"id", "name"}, "projekt": {"id", "nummer", "name"}|null, "annahme_bemerkung": "…"|null},
 "vorschlag": {"kunde_firma_id": 12, "projekt_id": 7|null, "verkaeufer_id": 3|null},
 "gruppen": [
   {"lieferant": {"id": 9, "name": "…", "ist_lieferant": true}|null,   // null = Positionen ohne Artikel/Lieferant
    "vk_netto": 15200.0, "anzahl_positionen": 4,
    "ek_netto": 10100.0|null,              // nur mit preise.ek_sehen; null, wenn eine Position keinen EK hat
    "anzahl_ohne_ek": 0,                   // nur mit preise.ek_sehen
    "optionen": [{"position_id": 81, "pos_nr": 5, "text": "…", "vk_gesamt": 1200.0, "ek_gesamt": 800.0}]}],   // ek_gesamt nur mit preise.ek_sehen
 "bestehende_bestellungen": [{"id", "nummer", "lieferant": {"id", "name"}, "vk_netto", "lieferstatus"}]}
```

- `ist_lieferant: false` zeigt an, dass der Firma im Artikelstamm der Typ `lieferant` fehlt. Die Bestellung braucht ihn (422 `kein_lieferant`).
- Das Angebot (`GET /angebote/{id}`) enthält zusätzlich `"bestellungen": [{"id", "nummer", "lieferant": {"id", "name"}, "lieferstatus"}]`.

## Reklamation mit Lieferung [P-18] (§13.9, ersetzt „lieferung erst mit Block B“ aus Block P, Scheibe C)

- `lieferung_id` in `ReklamationNeu`/`ReklamationAenderung` ist auswählbar (Lieferung sichtbar, sonst 422 `lieferung_unbekannt`).
- **Mit `lieferung_id`:** `projekt_id` und `lieferant_firma_id` werden **nicht** gespeichert. Sie kommen aus der Lieferung (wirksames Projekt, Lieferant der Bestellung). Mitgesendete gleiche Werte werden verworfen; abweichende ergeben 422 `lieferung_passt_nicht`, `details: {"feld": "projekt_id"|"lieferant_firma_id"}`. Wer die Lieferung entfernt (`lieferung_id: null`), kann Projekt und Lieferant wieder selbst setzen; die API übernimmt dann die bisher geerbten Werte, sofern nicht anders gesendet.
- **`firma_id`** muss Kunde der Bestellung **oder** am wirksamen Projekt der Lieferung beteiligt sein (sonst 422 `lieferung_passt_nicht`, `feld: firma_id`). So kann der Endkunde melden, auch wenn über den Elektriker bestellt wurde.
- Filter `projekt_id` und Sichtbarkeit nutzen das wirksame Projekt (eigenes oder aus der Lieferung).

```jsonc
// Reklamation (Antwort, ergänzt)
{"id": 1, "art": "garantiefall", "firma": {"id", "name"},
 "projekt": {"id", "nummer", "name"}|null, "lieferant": {"id", "name"}|null,
 "aus_lieferung": true,                    // projekt und lieferant kommen aus der Lieferung
 "lieferung_id": 21,
 "lieferung": {"id": 21, "lieferdatum": "2027-01-10", "lieferschein_nr": "LS-4711",
               "bestellung": {"id": 3, "nummer": "B-2627-001"}, "garantie_bis": "2029-01-10"}|null,
 "in_garantie": true|false|null,           // garantie_monate > 0 und gemeldet_am <= garantie_bis; null ohne Lieferung
 "gemeldet_am", "beschreibung", "status", "offen", "erledigt_am", "verantwortlich", "dokumente", "erstellt_am", "geaendert_am"}
```

- `art = garantiefall` mit `in_garantie = false` wird **nicht** abgelehnt; die Oberfläche zeigt „außerhalb der Garantie“.

## Rechnung mit Bestellung [P-10] (§13.11)

- `RechnungNeu`/`RechnungAenderung` zusätzlich `"bestellung_id": 3|null`. Bestellung sichtbar (sonst 422 `bestellung_unbekannt`).
- `art = ausgang`: `firma_id` = Kunde der Bestellung; `art = eingang`: `firma_id` = Lieferant der Bestellung. Sonst 422 `bestellung_passt_nicht`.
- Ohne mitgesendetes `projekt_id` übernimmt die API `bestellung.projekt_id` (Vorschlag, danach eigene Angabe). `v_nachkalkulation` bleibt unverändert.
- `Rechnung` (Antwort) zusätzlich `"bestellung": {"id", "nummer"}|null`. Filter `GET /rechnungen?bestellung_id=`.

## Garantie-Erinnerung [P-18] (Ergänzung zu Block P, Scheibe C)

- Wirksam ab Block B. Ende = `lieferung.garantie_bis` (generiert). Nur Lieferungen mit `garantie_monate > 0` und Bestellungen, die nicht storniert sind. Sonst unverändert (Vorlauf `garantie_erinnerung_tage`, Empfängerkette, Schlüssel `garantie:{lieferung_id}:{ende}:{empfaenger_id}`).

## Einstellungen (Ergänzung)

| Schlüssel | Typ | Wirkung ab Block B |
|---|---|---|
| `garantie_monate_standard` | ganze Zahl ≥ 0 | Vorschlag für `garantie_monate` bei neuen Lieferungen; leer → `POST` ohne Angabe 422 `garantie_monate_fehlt` |

## MCP-Werkzeuge (lesend) [T-08] [B-01] [B-02] [B-03] [P-18]

| Werkzeug | Parameter | REST-Aufruf | Antwort |
|---|---|---|---|
| `bestellungen_suchen` | `text?`, `firma_id?`, `projekt_id?`, `gj?`, `lieferstatus?` | `GET /bestellungen` | `{"gesamt", "treffer": [BestellungKurz]}` (höchstens 50 Treffer, `gesamt` = alle passenden) |
| `bestellung_lesen` | `bestellung_id` | `GET /bestellungen/{id}` | `Bestellung` mit Lieferungen und `garantie_bis` |
| `bestellungen_vergleich` | `gj?`, `firma_id?`, `verkaeufer_id?` | `GET /bestellungen/vergleich` | `Vergleich` |

`readOnlyHint`, Rechte des Token-Inhabers, EK-Felder nur mit `preise.ek_sehen`.

## Überholte Zeilen

- Block P, Scheibe C, „Reklamationen und Garantiefälle“: `"lieferung_id": null // lieferung erst mit Block B auswählbar` und „Lieferungen anlegen und auswählen kommt mit Block B“ gelten in der Fassung dieses Blocks.
- `docs/architektur.md` §5: `GET /bestellungen?gj=&vorjahr=true` ist ersetzt durch `GET /bestellungen/vergleich`.

## Neue Fehlercodes und Benachrichtigungen (Block B)

| HTTP | code |
|---|---|
| 403 | `ek_recht_noetig` (EK-Eingabe, Sortierung nach EK/Marge), `mcp_nur_ueber_entwurf` |
| 404 | `nicht_gefunden` (Bestellung, Lieferung) |
| 405 | `DELETE /bestellungen/{id}` |
| 409 | `bestellung_storniert`, `bestellung_hat_lieferungen`, `keine_lieferung`, `bestellung_geliefert`, `status_wechsel_unzulaessig`, `lieferschein_doppelt`, `lieferung_in_reklamation`, `bestellung_vorhanden`, `angebot_status` |
| 422 | `kein_lieferant`, `kunde_nicht_beteiligt`, `projekt_verloren`, `projekt_unbekannt`, `firma_unbekannt`, `verkaeufer_fehlt`, `benutzer_unbekannt`, `angebot_passt_nicht`, `geschaeftsjahr_wechsel`, `anteil_zu_hoch`, `lieferdatum_vor_bestellung`, `garantie_monate_fehlt`, `lieferung_unbekannt`, `lieferung_passt_nicht`, `bestellung_unbekannt`, `bestellung_passt_nicht`, `validierung` |

Hinweise (keine Fehler, Feld `hinweise` in der Antwort): `typ_kunde_ergaenzt`, `projekt_phase_pruefen`.
Benachrichtigung `art`: unverändert `garantie_ablauf` (jetzt wirksam).

## Ergänzungen aus Block B, backend

Umgesetzt wie oben, mit diesen Präzisierungen und Ergänzungen (backend-Agent, 22.12.2026):

- **`GET /bestellungen/vergleich?stichtag=JJJJ-MM-TT`** (optional, Standard heute): Stichtag für Zeitraum und Standardmodus. Bestimmt ohne `gj` auch das laufende Geschäftsjahr. Im Modus `zeitraum` wird der Stichtag-Tag auch in ein abgeschlossenes oder späteres GJ übertragen (z. B. `gj=2025&vergleich=zeitraum` → 1.7.2025–15.12.2025 bei Stichtag 15.12.2026).
- **`veraenderung`** enthält zusätzlich `ek_netto`, `ek_pct` und `anzahl_ohne_ek` (Differenz), alle nur mit `preise.ek_sehen`. `marge_eur` in `aktuell`/`vorjahr_werte` ist `0` (nicht `null`), wenn keine Bestellung einen EK hat; `marge_pct` ist dann `null`.
- **`sortierung`** zusätzlich `ek_netto` und `-ek_netto` (nur mit `preise.ek_sehen`, sonst 403 `ek_recht_noetig`). Unbekannte Sortierung oder unbekannter `lieferstatus`: 422 `validierung`.
- **`BestellungKurz`** enthält zusätzlich `status` (gespeichert) und `lieferant.sichtbar` wie `Bestellung` (Frage frontend 2: ja).
- **`BestellungKurz.projektwert`** (Frage frontend 1): nur bei Filter `projekt_id`: `{"vk_netto", "ek_netto"}` = Wert dieser Bestellung für dieses Projekt aus `v_bestellung_projekt` (Anteile der Lieferungen mit diesem wirksamen Projekt plus Rest, wenn die Bestellung selbst an diesem Projekt hängt). `ek_netto` nur mit `preise.ek_sehen`; `null`, wenn nichts aufgeteilt bzw. kein Bestellwert. Stornierte: `vk_netto: null`.
- **Dokument-Upload** (Frage frontend 3): `bestellung_id` allein genügt, ohne `firma_id` (siehe unten).
- **Rechnung** (Frage frontend 4): `POST`/`PATCH /rechnungen` nehmen `bestellung_id` an, wie oben im Abschnitt „Rechnung mit Bestellung“ beschrieben.
- **`PATCH /bestellungen/{id}`**: `bestelldatum` nach dem frühesten Lieferdatum ergibt 422 `lieferdatum_vor_bestellung`. `verkaeufer_id: null` ergibt 422 `verkaeufer_fehlt`; `kunde_firma_id`, `lieferant_firma_id`, `bestelldatum`, `vk_netto`, `status` dürfen nicht `null` sein (422 `validierung`). Ohne `preise.ek_sehen` ergibt jedes gesendete `ek_netto` (auch `null`) 403 `ek_recht_noetig`; beim `POST` nur ein Wert ungleich `null`. Bei 409 `bestellung_storniert` steht das erste gesperrte Feld in `details.feld`.
- **`kunde_beteiligen` ohne Projekt** und **`trotzdem` ohne `aus_angebot`**: 422 `validierung`.
- **`aus_angebot`**: `lieferant_firma_id` ist Pflicht (422 `validierung`, wenn er fehlt). Bei einer Gruppe mit Lieferant muss er gleich `gruppe_lieferant_id` sein (sonst 422 `validierung`); bei `gruppe_lieferant_id: null` ist er frei wählbar. `anzahl_positionen` im Bestellvorschlag zählt die Pflichtpositionen der Gruppe.
- **`POST /bestellungen/{id}/stornieren`** aus `geliefert`: 409 `status_wechsel_unzulaessig`.
- **`GET /lieferanten`**: `suche` durchsucht Name und Ort; sortiert nach Name.
- **`Angebot.bestellungen`**: nur nach R-02 sichtbare Bestellungen; ebenso `bestehende_bestellungen` im Bestellvorschlag.
- **Rechnung `PATCH`**: Eine neu gesetzte `bestellung_id` übernimmt das Projekt der Bestellung nur, wenn die Rechnung noch kein Projekt hat und `projekt_id` nicht mitgesendet wird.
- **Dokumente einer Bestellung** (`POST /dokumente` mit `bestellung_id`) haben **keinen weiteren Bezug** (zusammen mit `firma_id`, `projekt_id`, `angebot_id` oder `reklamation_id`: 422 `validierung`), damit sie genau wie die Bestellung sichtbar sind. Recht `bestellung.bearbeiten` (fehlt es: 403, auch vor der Prüfung, ob es die Bestellung gibt).
- **Reklamation mit Lieferung, `PATCH`**: Die Prüfung der meldenden Firma läuft nur, wenn sich `lieferung_id` oder `firma_id` ändert. Benachrichtigungen mit `bezug_tabelle = reklamation` liefern das wirksame Projekt.
- **`GET /protokoll`** gibt es noch nicht (Architektur §5). Die Regel „ohne `preise.ek_sehen` kein `ek_netto` in `alt`/`neu` für `bestellung`/`lieferung`“ steht als Funktion `app.protokoll.ohne_ek` bereit und ist getestet; ein künftiger Lese-Endpunkt muss sie nutzen.
- **Jahresgrenzen** (Abnahme Block B, Befunde B-B1 und B-B2) [B-01] [B-02] [B-03] [P-18]: Die Bestellnummer trägt das Geschäftsjahr zweistellig (`B-2627`), eindeutig nur innerhalb eines Jahrhunderts. Erlaubt sind daher:
  - `gj` (Liste und Vergleich): 2000 bis 2098;
  - `stichtag` (Vergleich), `lieferdatum` (`POST /bestellungen/{id}/lieferungen`, `PATCH /lieferungen/{id}`): 2000-01-01 bis 2099-12-31;
  - `bestelldatum` (`POST`/`PATCH /bestellungen`): 2000-07-01 bis 2099-06-30, also genau die Geschäftsjahre 2000 bis 2098 (Januar–Juni 2000 gehört zu GJ 1999 mit derselben Kurzform `9900` wie GJ 2099).

  Außerhalb: 422 `validierung`, `details[].feld` = `query.gj`, `query.stichtag` (Query-Parameter mit Präfix `query.`, wie überall) bzw. `bestelldatum`, `lieferdatum` (Body), `fehler` = `greater_than_equal` oder `less_than_equal`. Nie 500. Keine Migration.
- **MCP `bestellungen_suchen`** (Abnahme Block B, Hinweis H-B1) [T-08]: Antwort `{"gesamt", "treffer": [BestellungKurz]}` statt einer reinen Liste, wie die anderen Such-Werkzeuge (`angebote_suchen`, `meine_wiedervorlagen`, `projekt_suchen`); Tabelle oben angepasst.

---

# Block R: Rechte je Person, eigene Felder und Auswahllisten, Admin-Schutz, Änderungsprotokoll, DSGVO [R-01] [R-02] [R-03] [T-06] [T-07] [T-08]

Grundlage: `docs/architektur.md` §14 (Migration 0008, Teil 3 mit 0009). Es gelten die Regeln aus Block K bis B:
- Auswahlwerte als `code`;
- `Seite[...]`;
- Fehler `{code, meldung, details}`;
- unbekannte Felder im Body ergeben 422 `validierung`.

Zusätzlich gilt:
- **MCP-Token:** Alle schreibenden Endpunkte dieses Blocks ergeben 403 `mcp_nur_ueber_entwurf`. Es gibt keine neuen MCP-Werkzeuge.
- **Datenbankfehler:** Trigger aus 0008/0009 melden `check_violation`, die Meldung beginnt mit dem Code (`zusatzfeld_unbekannt:`, `zusatzfeld_inaktiv:`, `zusatzfeld_typ:`, `feld_unveraenderlich:`, `feld_in_verwendung:`, `auswahlwert_unveraenderlich:`, `systemwert_gesperrt:`, `letzter_admin:`, `protokoll_unveraenderlich:`). Die API bildet sie auf die Codes unten ab, nie 500. `letzter_admin` kommt aus einem **verzögerten** Trigger und erscheint erst beim `COMMIT`: Das Mapping muss `commit()` umschließen.

Die Umsetzung kommt in drei Teilen (§14.12): **Teil 1** = Abschnitte R1–R4, **Teil 2** = R5, **Teil 3** = R6.

## R1. Benutzer und Rechte [R-01] [R-02] [R-03] (§14.1, §14.2) – Teil 1

Bestehende Endpunkte aus Phase 3 bleiben. Änderungen und Ergänzungen:

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/benutzer?aktiv=&hat_login=` | `benutzer.verwalten` | 200 `[BenutzerAusgabe]` (neu: Filter, beide optional) |
| GET | `/benutzer/{id}` | `benutzer.verwalten` | 200 `BenutzerAusgabe` |
| POST | `/benutzer` | `benutzer.verwalten` | wie bisher |
| PATCH | `/benutzer/{id}` | `benutzer.verwalten` | 200 `BenutzerAusgabe`; 409 `selbst_deaktivieren`, **`letzter_admin`**, `kuerzel_vergeben`, `email_vergeben`; 422 wie bisher |
| PUT | `/benutzer/{id}/rechte` | `benutzer.verwalten` | 200 `BenutzerAusgabe`; 409 **`letzter_admin`**; 422 `recht_unbekannt`, `recht_doppelt` |
| GET | `/rollenvorlagen` | `benutzer.verwalten` | wie bisher (nur lesend; kein Schreib-Endpunkt, Frage 38) |
| GET | `/rechte` | `benutzer.verwalten` | 200 `[{"code","bezeichnung","kennungen"}]` |
| POST | `/auth/passwort` | angemeldet (nicht MCP) | 204; 422 `passwort_falsch` (altes Passwort), `validierung` (neu < 8 Zeichen) |

```jsonc
// BenutzerAusgabe – neu dazu:
{ …,
 "ist_letzter_admin": false,          // true: Deaktivieren, Login entfernen, Vorlage ohne Recht, Entzug ergeben 409
 "rechte_detail": [                    // alle Rechte aus GET /rechte, sortiert nach code
   {"code": "preise.ek_sehen", "bezeichnung": "Einkaufspreise sehen", "kennungen": "R-02, A-01, B-01, P-10",
    "vorlage": true,                   // steht in der Rollenvorlage
    "abweichung": false,               // true = zusätzlich, false = entzogen, null = keine Abweichung
    "wirksam": false}],                // aus v_benutzer_recht
 "hinweise": []}                       // nur in Antworten auf PATCH/PUT, siehe unten

// POST /auth/passwort
{"altes_passwort": "…", "neues_passwort": "…"}   // neues mind. 8 Zeichen
```

**Regeln:**
- **`PUT /benutzer/{id}/rechte` speichert nur echte Abweichungen.**
  - `erlaubt: true` für ein Recht der Vorlage und `erlaubt: false` für ein Recht außerhalb der Vorlage werden verworfen.
  - Hinweis `abweichung_ueberfluessig:<code>` je verworfenem Eintrag.
  - Leere Liste = genau die Vorlage (wie bisher).
- **`PATCH` mit `rollenvorlage`:** Abweichungen bleiben (z. B. Entzug von `preise.ek_sehen`). Nach dem Wechsel überflüssige werden im selben Aufruf gelöscht. Hinweis `abweichungen_bereinigt:<code>,<code>`. Die wirksamen Rechte ändern sich dadurch nicht.
- **Token widerrufen:** Bei `aktiv: false`, bei `passwort: null` und bei `passwort: "<neu>"` durch den Admin setzt die API für **alle** `zugangstoken` der Person (Sitzung, API, MCP) `widerrufen_am`.
  - Ändert die Person sich selbst (`{id}` = angemeldete Person), bleibt die laufende Sitzung bestehen.
  - `POST /auth/passwort` widerruft alle Token der Person außer der laufenden Sitzung.
- **Letzter Admin** (§14.2):
  - Admin = aktiv **und** mit Login **und** `benutzer.verwalten` wirksam.
  - Die API holt `pg_advisory_xact_lock(hashtext('ecocan:letzter_admin'))`, bevor sie prüft, bei jedem `PATCH` mit `aktiv`, `passwort` oder `rollenvorlage` und bei jedem `PUT …/rechte`.
  - Bleibt danach kein Admin übrig: 409 `letzter_admin`, `details: {"grund": "deaktivieren"|"login_entfernen"|"rollenvorlage"|"recht_entzogen", "benutzer_id": …}`.
  - Gilt auch, wenn die Person sich selbst ändert. `selbst_deaktivieren` greift weiterhin zuerst.

## R2. Eigene Felder [R-03] [R-02] [T-04] (§14.3) – Teil 1

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/felddefinitionen?objekt=&nur_aktive=true` | angemeldet | 200 `[FeldDefinition]`, sortiert nach `objekt`, `sortierung`, `code` |
| POST | `/felddefinitionen` | `felder.verwalten` | 201 `FeldDefinition`; 403; 409 `feld_vorhanden` (gleicher `code` am Objekt); 422 `feldcode_reserviert`, `auswahlliste_unbekannt`, `validierung` |
| PATCH | `/felddefinitionen/{id}` | `felder.verwalten` | 200 `FeldDefinition`; 403; 404; 409 `feld_unveraenderlich`; 422 `validierung` |
| DELETE | `/felddefinitionen/{id}` | `felder.verwalten` | 204; 403; 404; 409 `feld_in_verwendung` (`details.anzahl`) |

```jsonc
// FeldDefinitionNeu (POST)
{"objekt": "firma"|"person"|"beschaeftigung"|"projekt"|"angebot"|"bestellung"|"lead",
 "code": "region",                 // ^[a-z][a-z0-9_]*$, max. 40; nicht ^(ek_|marge|materialmarge|faktor) und kein Spaltenname des Objekts -> 422 feldcode_reserviert
 "bezeichnung": "Region",          // 1–100
 "uebersetzungen": {"it": "Regione"},
 "datentyp": "text"|"zahl"|"datum"|"ja_nein"|"auswahl"|"mehrfachauswahl",
 "auswahlliste": "region"|null,    // Pflicht genau bei auswahl/mehrfachauswahl (sonst 422 validierung); Liste muss existieren (422 auswahlliste_unbekannt)
 "pflicht": false, "sortierung": 100}

// FeldDefinitionAenderung (PATCH) – nur diese Felder; objekt, code, datentyp, auswahlliste -> 409 feld_unveraenderlich
{"bezeichnung": "…", "uebersetzungen": {…}, "pflicht": true, "aktiv": false, "sortierung": 20}

// FeldDefinition
{"id": 4, "objekt": "firma", "code": "region", "bezeichnung": "Region", "uebersetzungen": {},
 "datentyp": "auswahl", "auswahlliste": "region", "pflicht": false, "aktiv": true, "sortierung": 100,
 "erstellt_am": "…", "erstellt_von": {"id", "kuerzel", "name"},
 "anzahl_werte": 12,               // Datensätze mit einem Wert (für "Löschen" vs. "Deaktivieren")
 "anzahl_ohne_wert": 3}            // nur bei pflicht = true: Datensätze, denen der Wert fehlt
```

**Zusatzfelder an den sieben Objekten** (gilt für jeden Schreib-Endpunkt):

| Objekt | Endpunkte mit `zusatzfelder` im Body |
|---|---|
| `firma` | `POST /firmen`, `PATCH /firmen/{id}`, `POST /firmenvorschlaege` (Werte reisen in `freigabe.daten`, werden bei der Freigabe gegen den dann gültigen Stand geprüft) |
| `person` | `POST /personen`, `PATCH /personen/{id}` |
| `beschaeftigung` | `POST /personen` (im Objekt `beschaeftigung`), `POST /personen/{id}/beschaeftigungen`, `PATCH /beschaeftigungen/{id}`, `POST /personen/{id}/firmenwechsel` (Werte für die neue Beschäftigung; die alte behält ihre) |
| `projekt` | `POST /projekte`, `PATCH /projekte/{id}` |
| `angebot` | `POST /angebote`, `PATCH /angebote/{id}` |
| `bestellung` | `POST /bestellungen`, `PATCH /bestellungen/{id}` (auch nach Storno erlaubt, wie bisher) |
| `lead` | `POST /leads` (manuell, Formular-Weg), `PATCH /leads/{id}` |

- **POST:** `zusatzfelder` vollständig (Standard `{}`).
- **PATCH: Zusammenführen je Schlüssel.** Gesendete Schlüssel werden gesetzt, `null` entfernt einen Schlüssel, nicht gesendete bleiben. **Ersetzt** das bisherige Ersetzen bei Angebot und Bestellung.
- **Werte:**
  - `text`: String, getrimmt, max. 2000, `""` = entfernen;
  - `zahl`: JSON-Zahl, kein bool;
  - `datum`: `"JJJJ-MM-TT"`, 1900-01-01 bis 2099-12-31;
  - `ja_nein`: bool;
  - `auswahl`: Code;
  - `mehrfachauswahl`: Liste von Codes, ohne Doppelte, `[]` = entfernen.
- **Fehler** (422, `details.feld` = `"zusatzfelder.<code>"`):
  - `zusatzfeld_unbekannt`;
  - `zusatzfeld_inaktiv` (nur bei neuem/geändertem Wert; `null` zum Entfernen geht);
  - `zusatzfeld_typ` (`details.datentyp`);
  - `auswahlwert_unbekannt` (`details.liste`, `details.wert`);
  - `zusatzfeld_pflicht`.
- **Pflicht** wird nur in den Formular-Wegen geprüft: `POST` der Endpunkte oben (auch `POST /leads` und `POST /firmenvorschlaege`) und `PATCH`, wenn `zusatzfelder` mitgesendet wird (dann für den zusammengeführten Stand).
  - Nicht geprüft bei: Website-Anfrage, Lead aus Anruf, Entwürfen/MCP, Ausführung von Freigaben, Lead-Umwandlung, Import, Duplizieren.
- **Duplizieren** (`POST /angebote/{id}/duplizieren`): kopiert nur Werte **aktiver** Felder.
- **Freigabe-Ausführung** (`firma_anlage`): Die neue Firma bekommt `daten.zusatzfelder` (heute setzt `firmen_dienst.py` fest `{}`, das wird geändert). Werte inzwischen inaktiver oder gelöschter Felder bzw. Auswahlwerte werden verworfen, Hinweis `zusatzfeld_verworfen:<code>`. Pflicht wird hier nicht geprüft.
- **Ausgabe** (alle Detail-Antworten der sieben Objekte; Listen nur `zusatzfelder`):
```jsonc
{"zusatzfelder": {"region": "tirol", "erstkontakt": "2026-03-01"},   // nur aktive Felder
 "zusatzfelder_inaktiv": {"alte_kennung": "X-17"},                  // gespeichert, Feld deaktiviert, nur lesend
 "zusatzfelder_fehlend": ["kundennummer_alt"]}                      // aktive Pflichtfelder ohne Wert
```
  Die Bezeichnung von Auswahl-Codes holt die Oberfläche aus `GET /auswahllisten?nur_aktive=false`.

## R3. Auswahllisten verwalten [R-03] [T-04] (§14.4) – Teil 1

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/auswahllisten?nur_aktive=` | angemeldet | wie bisher |
| POST | `/auswahllisten` | `felder.verwalten` | 201 `Auswahlliste`; 409 `liste_vorhanden`; 422 `validierung` |
| PATCH | `/auswahllisten/{liste}` | `felder.verwalten` | 200 `Auswahlliste`; 404; 409 `systemwert_gesperrt` (Systemliste) |
| POST | `/auswahllisten/{liste}/werte` | `felder.verwalten` | wie bisher (201; 409 `auswahlwert_doppelt`; 422 `liste_nicht_erweiterbar`) |
| PATCH | `/auswahllisten/{liste}/werte/{id}` | `felder.verwalten` | 200 `Auswahlwert` + `anzahl_verwendet`; 404 (auch: Wert gehört nicht zur Liste); 409 `auswahlwert_doppelt`, `systemwert_gesperrt`, `reihenfolge_fest` |
| PUT | `/auswahllisten/{liste}/reihenfolge` | `felder.verwalten` | 200 `Auswahlliste`; 409 `reihenfolge_fest`; 422 `validierung` (nicht genau alle Werte der Liste) |
| POST | `/auswahllisten/{liste}/vorschlaege` | angemeldet | wie bisher (Block P) |

```jsonc
// POST /auswahllisten
{"code": "region", "bezeichnung": "Region"}     // code ^[a-z][a-z0-9_]*$; erweiterbar = true, system = false
// PATCH /auswahllisten/{liste}
{"bezeichnung": "…"}
// PATCH /auswahllisten/{liste}/werte/{id} – alle optional; code und liste sind nicht änderbar (422 validierung)
{"bezeichnung": "…", "uebersetzungen": {"it": "…"}, "sortierung": 30, "aktiv": false}
// PUT /auswahllisten/{liste}/reihenfolge
{"ids": [7, 3, 9, 12]}                            // alle Werte der Liste (auch inaktive); sortierung = 10, 20, 30 …
```

- **Systemwerte** (`system: true`): Erlaubt sind `bezeichnung` und `uebersetzungen`. `aktiv: false` ergibt 409 `systemwert_gesperrt`. `sortierung` richtet sich nach der nächsten Regel.
- **`reihenfolge_fest`:** Listen `kundenstatus` (K-09) und `projektphase` (P-03). Jede Änderung der Sortierung, auch per `PUT …/reihenfolge`, ergibt 409.
- **Deaktivieren eines benutzten Werts** ist erlaubt. `anzahl_verwendet` = Datensätze mit diesem Wert (Fachspalten und `zusatzfelder`). Neu wählen ergibt danach 422 `auswahlwert_unbekannt`.
- **Es gibt kein DELETE** für Werte und Listen (405).

## R4. Navigation, Verwaltung, Kanal `api` [R-01] [T-06] (§14.5) – Teil 1

- **Navigation (Frontend):**
  - `verwaltung` erscheint mit einem der Rechte `benutzer.verwalten`, `felder.verwalten`, `einstellungen.verwalten`, `textvorlagen.verwalten`, `protokoll.lesen`, `dsgvo.ausfuehren`;
  - Unterseiten siehe §14.5;
  - `auswertungen` mit `auswertung.alle` oder `auswertung.eigene`;
  - `berichte` mit `bericht.empfangen`.
- **Backend:** `GET /auswertungen/pipeline-ampel` prüft das schon so (Block P: `auswertung.alle` = alle Verkäufer, `auswertung.eigene` = nur die eigene Zeile, sonst 403). Die Navigation zieht damit nur nach. Alle künftigen `/auswertungen/*` (Block W) folgen derselben Regel.
- **Hinweis „niemand hat `felder.verwalten`“:** `GET /rechte/inhaber?recht=felder.verwalten` (`benutzer.verwalten`) → `[{"id","kuerzel","name"}]` (aktive Personen mit dem wirksamen Recht).
- **Kanal `api`:** keine Änderung. Bearer-Token der Art `api` schreibt `aenderungsprotokoll.kanal = 'api'` (Test, §14.5).

## R5. Änderungsprotokoll lesen [T-06] [R-01] [R-02] (§14.6) – Teil 2

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/protokoll?objekt=&objekt_id=` | `protokoll.lesen`; Datensatz sichtbar | 200 `Seite[Protokolleintrag]`; 403; 404 (Datensatz nicht sichtbar oder nicht vorhanden **und** keine Einträge) |
| GET | `/protokoll?tabelle=&datensatz_id=&benutzer_id=&kanal=&aktion=&von=&bis=` | `protokoll.lesen` **und** `firma.lesen_alle` | 200 `Seite[Protokolleintrag]`; 403 `keine_berechtigung` (`details.recht`) |

- `objekt` ∈ `firma`, `person`, `projekt`, `angebot`, `bestellung`, `lead`.
  - Enthält die Einträge des Datensatzes und der Unterdaten: `firma_typ`; `beschaeftigung`; `projekt_beteiligung`, `projekt_provision`, `projekt_faktor`; `angebot_position`; `lieferung`.
  - Bezug über `coalesce(neu, alt) ->> '<fk>'`.
  - `objekt` zusammen mit `tabelle` ergibt 422 `validierung`.
- Weitere Parameter:
  - `kanal` wiederholbar (`web`, `api`, `mcp`, `job`, `import`, `integration`, `abmeldung`, `kunde`, `ohne`);
  - `aktion` = `INSERT` | `UPDATE` | `DELETE`;
  - `von`/`bis` als Datum (Europe/Vienna, inklusiv, 2000–2099);
  - `seite`, `pro_seite` (max. 200);
  - sortiert nach `id` absteigend.
- **Einträge der Tabellen `benutzer`, `benutzer_recht`, `rollenvorlage_recht`** nur mit `benutzer.verwalten` (sonst aus dem Ergebnis gefiltert).
- **Ohne `preise.ek_sehen`** (Filter in SQL, `gesamt` stimmt):
  - `bestellung`, `lieferung`: `ek_netto` fehlt;
  - `angebot_position`: `ek_einzel`, `ek_gesamt`, `faktor`, `faktor_quelle` fehlen;
  - `artikel`: `ek_listenpreis` fehlt;
  - `aufschlagsfaktor`, `projekt_faktor` und `rechnung` mit `art = 'eingang'` (in `alt` oder `neu`): Eintrag fehlt ganz;
  - `freigabe`: `daten` wie in `GET /freigaben` (`freigabe_daten_filtern`).

```jsonc
// Protokolleintrag
{"id": 812, "zeitpunkt": "2026-12-23T09:14:02Z",
 "benutzer": {"id": 3, "kuerzel": "TVK", "name": "Viktor Probst"}|null,
 "kanal": "web"|"api"|…|null,
 "tabelle": "firma", "datensatz_id": "12"|null, "aktion": "UPDATE",
 "geaenderte_felder": ["status_id", "naechster_kontakt"],   // nur bei UPDATE; ohne geaendert_am, geaendert_von
 "alt": {…}|null, "neu": {…}|null}
```

## R6. DSGVO: Auskunft, Anonymisieren, Löschfristen [T-06] (§14.11) – Teil 3, Migration 0009

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/personen/{id}/auskunft` | `dsgvo.ausfuehren`; Person sichtbar | 200 `Auskunft` (JSON, `Content-Disposition: attachment` mit `?download=true`); 404 |
| GET | `/personen/{id}/anonymisieren/vorschau` | `dsgvo.ausfuehren`; Person sichtbar | 200 `AnonymisierungVorschau`; 404; 409 `bereits_anonymisiert` |
| POST | `/personen/{id}/anonymisieren` | `dsgvo.ausfuehren`; Person sichtbar | 200 `DsgvoVorgang`; 404; 409 `bereits_anonymisiert`; 422 `bestaetigung_falsch`, `validierung` |
| GET | `/dsgvo-vorgaenge?person_id=&art=&seite=&pro_seite=` | `dsgvo.ausfuehren` | 200 `Seite[DsgvoVorgang]` |
| GET | `/loeschregeln` | `dsgvo.ausfuehren` | 200 `[{"objekt","frist_monate","bezugsdatum","aktion","aktiv"}]` |
| PATCH | `/loeschregeln/{objekt}` | `dsgvo.ausfuehren` | 200; 404; 422 `validierung` (`frist_monate` > 0 oder null; `aktiv: true` nur mit Frist) |

```jsonc
// Auskunft
{"erstellt_am": "…", "person": {…, "zusatzfelder": {…}}, "beschaeftigungen": [...],
 "verlauf": [...], "aufgaben": [...], "projekte_als_ansprechpartner": [...], "angebote_als_ansprechpartner": [...],
 "emails": [...], "anrufe": [...], "mailings": [...], "freigaben": [...], "leads_als_tippgeber": [...],
 "veranstaltungen": [...], "dsgvo_vorgaenge": [...], "protokoll": [Protokolleintrag],
 "hinweis_backups": "Sicherungskopien enthalten diese Daten bis zu <n> Tage (backup_aufbewahrung_tage)."}
// Legt dsgvo_vorgang art = auskunft an (erledigt sofort).

// AnonymisierungVorschau
{"aenderungen": {"person": 1, "beschaeftigungen": 2, "anrufe": 4, "emails": 3, "mailing_empfaenger": 1,
                 "freigaben": 1, "protokolleintraege": 37},
 "freitext_treffer": [{"tabelle": "verlaufseintrag"|"lead"|"erfassung_entwurf"|"person"|"beschaeftigung",
                       "id": 55, "feld": "text", "ausschnitt": "… mit [Treffer] besprochen …", "treffer": "nachname"|"email"|"telefon"}],
 "bleibt_unveraendert": ["angebote", "bestellungen", "rechnungen", "email_inhalte"]}   // Frage 44

// POST /personen/{id}/anonymisieren
{"bestaetigung": "<bisheriger Nachname>",      // sonst 422 bestaetigung_falsch
 "freitext_schwaerzen": [{"tabelle": "verlaufseintrag", "id": 55, "feld": "text"}],   // Auswahl aus der Vorschau, sonst 422 validierung
 "notiz": "Anfrage per Mail vom 20.12."|null}

// DsgvoVorgang
{"id": 9, "person_id": 41, "art": "auskunft"|"loeschung"|"berichtigung"|"widerspruch",
 "angefordert_am": "…", "erledigt_am": "…", "erledigt_von": {"id","kuerzel","name"},
 "ergebnis": "anonymisiert: 1 Person, 2 Beschäftigungen, 4 Anrufe, 37 Protokolleinträge geschwärzt", "notiz": …}
```

**Ablauf `POST …/anonymisieren`** (eine Transaktion, `SET LOCAL app.dsgvo = 'schwaerzen'`):
1. Datensätze ändern (Tabelle in §14.11).
2. Ausgewählte Freitexte schwärzen (Name, E-Mail-Adressen und Rufnummern der Person → `[geschwärzt]`).
3. **Zuletzt** in `aenderungsprotokoll` alle Einträge der geänderten Datensätze schwärzen, auch die in Schritt 1 und 2 gerade entstandenen.
4. `dsgvo_vorgang` anlegen.

Danach steht kein ursprünglicher Wert mehr im Protokoll (Pflicht-Test).

**Schutz des Protokolls (0009):** `UPDATE`/`DELETE` auf `aenderungsprotokoll` ohne `app.dsgvo = 'schwaerzen'` (bzw. `'loeschfrist'` mit Kanal `job`) ergibt `protokoll_unveraenderlich`. Über die API gibt es dafür keinen Weg.

## Überholte Zeilen

- Phase 3, „Benutzer und Rechte“: `PUT /benutzer/{id}/rechte` speichert überflüssige Abweichungen nicht mehr (R1). `PATCH /benutzer/{id}` kennt zusätzlich 409 `letzter_admin` und widerruft Token (R1).
- Block A, `AngebotAenderung.zusatzfelder` und Block B, `BestellungAenderung.zusatzfelder`: **ersetzen** gilt nicht mehr. Ab Block R wird **je Schlüssel zusammengeführt**, und jeder Schlüssel braucht eine Felddefinition (R2).
- `docs/architektur.md` §5: `POST /personen/{id}/loeschen` heißt `POST /personen/{id}/anonymisieren` (R6). `GET /protokoll?tabelle=&id=` heißt `datensatz_id` bzw. `objekt`/`objekt_id` (R5).
- Block B, Ergänzungen: „`GET /protokoll` gibt es noch nicht“ ist durch R5 ersetzt.
- Navigation: `auswertungen` und `berichte` waren für alle Angemeldeten sichtbar. Ab Block R gelten die Rechte aus R4.
- Block P, Scheibe B, „Nachkalkulation“: `lieferantenrechnungen`, `materialmarge`, `materialmarge_anteil` „`null` ohne `preise.ek_sehen`“ heißt jetzt „fehlt ohne `preise.ek_sehen`“ (§14.13 E1).
- Block A, „Positionen und Faktoren“, Kalkulation: `anzahl_ohne_ek` steht nur noch mit `preise.ek_sehen` (§14.13 E2). Hinweis H-A4 (`docs/abnahme-block-a.md`) ist damit erledigt.
- Block K, Prio 2, „Karte und Touren“: `TourAusgabe.route` hat `null`-fähige Summen und `stopps_ausgeblendet` (§14.13 E4).
- Block K, Prio 2, Benachrichtigungen (`GET /benachrichtigungen`, `/anzahl`, `…/gelesen`, `alle-gelesen`): nur sichtbare Benachrichtigungen (§14.13 E5).

## Neue Fehlercodes und Hinweise (Block R)

| HTTP | code |
|---|---|
| 403 | `keine_berechtigung` (u. a. `felder.verwalten`, `protokoll.lesen`, `firma.lesen_alle` für die Gesamtliste, `dsgvo.ausfuehren`, `auswertung.eigene`) |
| 404 | `nicht_gefunden` (Felddefinition, Auswahlwert, Protokoll-Objekt nicht sichtbar, Person) |
| 405 | DELETE auf Auswahllisten und -werte |
| 409 | `letzter_admin`, `feld_vorhanden`, `feld_unveraenderlich`, `feld_in_verwendung`, `liste_vorhanden`, `systemwert_gesperrt`, `reihenfolge_fest`, `auswahlwert_doppelt`, `bereits_anonymisiert` |
| 422 | `zusatzfeld_unbekannt`, `zusatzfeld_inaktiv`, `zusatzfeld_typ`, `zusatzfeld_pflicht`, `feldcode_reserviert`, `auswahlliste_unbekannt`, `auswahlwert_unbekannt`, `passwort_falsch`, `bestaetigung_falsch`, `validierung` |
| 500 → nie | `protokoll_unveraenderlich` kommt nur bei einem Programmfehler vor und wird als 409 `konflikt` gemeldet |

Hinweise (Feld `hinweise`): `abweichung_ueberfluessig:<code>`, `abweichungen_bereinigt:<codes>`, `zusatzfeld_verworfen:<code>`.

## Ergänzungen aus Block R, backend (Teil 1, Stand 23.12.2026)

Eigene Felder [R-03]
- Alle Ausgaben der sieben Objekte (Detail **und** Listen) liefern `zusatzfelder`, `zusatzfelder_inaktiv` und `zusatzfelder_fehlend`. Das gilt auch für `BeschaeftigungAusgabe` (in `PersonAusgabe.beschaeftigungen` und als Antwort von `PATCH /beschaeftigungen/{id}`). `AnsprechpartnerAusgabe.zusatzfelder` enthält nur die aktiven Werte der Beschäftigung.
- `GET /felddefinitionen` darf jede angemeldete Person lesen, auch mit `nur_aktive=false`. Anzeigen brauchen die Namen inaktiver Felder. Nur Schreiben braucht `felder.verwalten`.
- `details.feld` nennt das Objekt: `zusatzfelder.<code>` für das Objekt selbst. Bei `POST /personen` mit verschachtelter Beschäftigung steht für deren Werte `beschaeftigung.zusatzfelder.<code>`. Bei `zusatzfeld_pflicht` hat `details.felder` dieselbe Form und enthält alle fehlenden Pflichtfelder, `details.feld` nennt das erste.
- `zusatzfelder: null` im PATCH bedeutet „keine Änderung“. Ein einzelner Schlüssel mit `null` oder `""` entfernt den Wert.
- Doppelte Codes in `mehrfachauswahl` ergeben 422 `zusatzfeld_typ`, `[]` entfernt den Wert.
- Werte inaktiver Felder und inaktive Auswahlwerte, die unverändert mitgeschickt werden, werden akzeptiert. Nur neue oder geänderte Werte werden darauf geprüft.
- `FeldDefinitionAusgabe.anzahl_ohne_wert` ist `null`, wenn das Feld keine Pflicht ist.
- `FreigabeAusgabe.hinweise` (`zusatzfeld_verworfen:<code>`) steht nur in der Antwort auf das Entscheiden eines Firmenvorschlags. Sonst ist es `[]`.
- Ändert jemand per SQL `code` oder `liste` eines Auswahlwerts (Trigger `auswahlwert_unveraenderlich`), meldet die API 422 `validierung`. Über die API sind beide Felder ohnehin nicht änderbar (`extra=forbid`).
- Auswahllisten: `PATCH …/werte/{id}` ändert `sortierung` in `kundenstatus` und `projektphase` nur dann mit 409 `reihenfolge_fest`, wenn sich der Wert tatsächlich ändert. Gleicher Wert ist erlaubt. `PUT …/reihenfolge` mit doppelten, fehlenden oder fremden Ids ergibt 422 `validierung`.
- Beispieldaten: Es gibt keinen Seed für Fachdaten. `python -m app.seed_test` legt deshalb neben den Testnutzern die Liste `messe_kontakt`, das Feld `firma.messe_kontakt` (Auswahl) und `projekt.foerderantrag_bis` (Datum) an, alle mit ausgedachten Namen und idempotent.

Benutzer [R-01]
- `BenutzerAusgabe.hinweise` ist nur in Antworten auf `PATCH /benutzer/{id}` und `PUT /benutzer/{id}/rechte` befüllt, sonst `[]`.
- Für die Prüfung auf den letzten Admin zählt jeder Admin mit Login, auch die eigene laufende Sitzung. `selbst_deaktivieren` wird vor `letzter_admin` geprüft.
- `GET /rechte/inhaber?recht=` mit unbekanntem Code ergibt 422 `recht_unbekannt` (`details.rechte`). Gezählt werden aktive Personen, auch ohne Login.
- `GET /rechte` liefert keine Gruppe. Das Frontend gruppiert nach dem Teil vor dem Punkt (`firma.`, `preise.` …). So ist es bestätigt, ein Umbau ist nicht nötig.
- Token-Widerruf: Ändert der Admin sein eigenes Passwort per PATCH, bleibt seine laufende Sitzung erhalten. Bei `POST /auth/passwort` bleibt ebenfalls nur die laufende Sitzung.

## Ergänzungen aus Block R, backend (Teil 2, Stand 23.12.2026)

Änderungsprotokoll `GET /protokoll` [T-06] [R-01] [R-02] (R5)
- Prüfreihenfolge:
  1. `protokoll.lesen` fehlt → 403 (`details.recht = "protokoll.lesen"`);
  2. Parameter → 422 `validierung` (`details.feld`);
  3. Gesamtliste ohne `firma.lesen_alle` → 403 (`details.recht = "firma.lesen_alle"`);
  4. Reiter: Datensatz nicht sichtbar → 404.
- 422 `validierung` auch bei: `objekt` ohne `objekt_id` (und umgekehrt), `objekt` zusammen mit `tabelle` **oder** `datensatz_id`, `datensatz_id` ohne `tabelle`, `von` > `bis`, Datum außerhalb 2000–2099, unbekannter `kanal` oder `objekt`.
- Standard `pro_seite` = 50.
- **Gelöschter Datensatz im Reiter:** Seine Sichtbarkeit lässt sich nicht mehr prüfen. Der Verlauf erscheint darum nur mit `firma.lesen_alle`, sonst 404. Gibt es den Datensatz nicht und auch keine Einträge, kommt immer 404.
- `kanal=ohne` findet Einträge ohne Kanal (`kanal: null`). Er ist mit anderen Kanälen kombinierbar.
- `datensatz_id` ist `null` bei Tabellen ohne Spalte `id` (`firma_typ`, `projekt_faktor`, `aufschlagsfaktor`). Im Reiter werden sie über den Fremdschlüssel gefunden.
- `geaenderte_felder` wird **nach** dem Feldfilter berechnet und ist alphabetisch sortiert. Ohne `preise.ek_sehen` steht dort also nie ein EK-Feld.
  - Betraf eine Änderung nur EK-Felder, bleibt der Eintrag in der Liste. `geaenderte_felder` ist dann leer (`[]`).
  - Die Oberfläche zeigt dafür z. B. „keine sichtbaren Änderungen“.
  - Begründung, warum der Eintrag nicht entfällt:
    - Dass sich der Datensatz geändert hat, zeigt schon `geaendert_am` in der Lese-API. Der Eintrag verrät also nichts Neues.
    - Entfiele er, müsste die SQL-Abfrage je Tabelle `alt` und `neu` ohne EK-Felder vergleichen, damit `gesamt` stimmt. Das ist mehr Aufwand und mehr Fehlerquellen, ohne Gewinn für R-02.
    - Der Eintrag nennt weder EK-Werte noch EK-Feldnamen.
- `benutzer` ist `{id, kuerzel, name}`, auch bei inaktiven Personen. Ohne Benutzer (`integration`, `abmeldung`, `kunde`, `job` ohne Person) ist er `null`.
- Ohne `benutzer.verwalten` fehlen die Einträge dieser Tabellen ganz, `gesamt` ist entsprechend kleiner:
  - `benutzer`, `benutzer_recht`, `rollenvorlage_recht`;
  - `benutzer_verbindung`: Outlook-Verbindung je Person, personenbezogen;
  - `recht`: Rechte-Katalog;
  - `zugangstoken`, falls es dort einmal Einträge gibt.
- **Neu: `GET /protokoll/tabellen`**
  - Rechte wie bei der Gesamtliste: `protokoll.lesen` und `firma.lesen_alle`, sonst 403.
  - Antwort: `["angebot", "angebot_position", …]`, alphabetisch.
  - Die Liste wird aus den Protokoll-Triggern ermittelt. Das Frontend muss sie also nicht fest führen.
  - Ohne `benutzer.verwalten` fehlen die Benutzer-Tabellen, ohne `preise.ek_sehen` fehlen `aufschlagsfaktor` und `projekt_faktor`.
  - `rechnung` bleibt in der Liste, damit Kundenrechnungen gefunden werden.
- Die Filterlisten stehen in `app/protokoll.py`: `EK_FELDER_JE_TABELLE`, `EK_TABELLEN_GANZ`, `BENUTZER_TABELLEN`, `OBJEKT_TABELLEN`.
  - Der Abdeckungstest prüft alle Spalten echter Tabellen, deren Name mit `ek_` beginnt, auf `_ek` endet oder `faktor`, `marge` oder `einkauf` enthält.
  - Ausnahmen mit Begründung: `projekt.marge_pct` (Planwert, Frage 41) und `projekt.co2_faktor_g_kwh` (P-16).

R-02 aus der Stichprobe des backend (14.7) [R-02]
- **Aufgaben** (`GET /aufgaben`, `GET/PATCH /aufgaben/{id}`, `POST /aufgaben`, `POST …/erledigt`):
  - `firma`, `person` und `projekt` sind `null`, wenn die Person sie nicht sehen darf. Vorbild ist `erkannt_firma` bei Anrufen.
  - Das betrifft eigene Aufgaben mit fremder Firma und Aufgaben eines sichtbaren Projekts mit fremder Firma.
  - `?firma_id=` bzw. `?projekt_id=` einer nicht sichtbaren Firma bzw. eines nicht sichtbaren Projekts liefert eine leere Liste.
- **Touren** (`GET /touren`, `GET /touren/{id}`, Antwort von `POST /touren`):
  - Stopps bei Firmen, die die Person nicht (mehr) sehen darf, fehlen in `stopps`.
  - Sie fehlen auch in `route.stopps` und `route.ohne_koordinaten`, also ohne Name und ohne Koordinaten.
  - ~~Summen wie `gesamt_km` bleiben unverändert.~~ Überholt durch die Entscheidung des architekt (unten, §14.13 E4).
  - Neue Touren und Vorschläge mit einer nicht sichtbaren Firma ergeben wie bisher 404.

## Entscheidungen des architekt nach der R-02-Stichprobe (§14.13, Stand 23.12.2026) [R-02]

Begründungen in `docs/architektur.md` §14.13. Grundregel: Ohne Recht fehlt ein EK-Feld ganz, kein `null`.

- **E1 Nachkalkulation** [P-10]: `lieferantenrechnungen`, `materialmarge` und `aufteilung[].materialmarge_anteil` **fehlen** ohne `preise.ek_sehen` (bisher `null`). `ek_sichtbar` bleibt (`false`). Mit Recht unverändert. Abschnitt „Nachkalkulation“ oben angepasst.
- **E2 Angebot-Kalkulation** [A-03]: `kalkulation.anzahl_ohne_ek` **fehlt** ohne `preise.ek_sehen` (bisher für alle, Hinweis H-A4). Vergleich, Bestellvorschlag und `freigabe.daten` liefern es schon heute nur mit Recht, unverändert.
- **E3 Lieferant** [B-01] [B-02] [P-18]: bestätigt. Unter dem Schlüssel `lieferant` einer sichtbaren Bestellung, Lieferung oder Reklamation stehen höchstens `id`, `name`, `sichtbar` (im Bestellvorschlag `ist_lieferant`), auch wenn die Lieferantenfirma nicht sichtbar ist. Keine weiteren Schlüssel.
- **E4 Touren** [K-18]: Ist mindestens ein Stopp ausgeblendet (`GET /touren`, `GET /touren/{id}`, Antwort von `POST /touren`):
  - `route.gesamt_km` und `route.dauer_minuten` sind `null`;
  - `km_vom_vorherigen` und `minuten_vom_vorherigen` sind `null` beim sichtbaren Stopp direkt nach einem ausgeblendeten;
  - `route.rueckweg_km` ist `null`, wenn der letzte gespeicherte Stopp ausgeblendet ist;
  - Abschnitte zwischen zwei sichtbaren Stopps bleiben;
  - neu `route.stopps_ausgeblendet: true|false`, immer vorhanden, je Person beim Lesen berechnet;
  - `reihenfolge` bleibt die gespeicherte Nummer (Lücken erlaubt). Keine Neuberechnung beim Lesen.
  ```jsonc
  // TourAusgabe.route, ergänzt
  {"adapter", "gesamt_km": 412.3|null, "dauer_minuten": 412.3|null, "rueckweg_km": 160.2|null,
   "stopps_ausgeblendet": false, "stopps": [{"reihenfolge", "firma", "breite", "laenge",
   "km_vom_vorherigen": 12.0|null, "minuten_vom_vorherigen": 12|null}], "ohne_koordinaten", "start", "rueckkehr"}
  ```
- **E5 Benachrichtigungen** [K-04] [P-08] [P-12] [P-17] [P-18] [A-08] [K-20]: Benachrichtigungen, deren Bezug die Person nicht (mehr) sehen darf, sind **ausgeblendet** (nicht gelöscht; mit zurückgegebenem Recht wieder da).
  - Sichtbar, wenn `bezug_tabelle` `null` ist oder der Bezug existiert und nach seiner eigenen Regel sichtbar ist:
    - `firma`: Firma; `projekt`: Projekt; `ausschreibung`, `foerderung`: ihr Projekt;
    - `angebot`, `reklamation`, `lead`: deren Regel; `lieferung`: ihre Bestellung;
    - `freigabe`: Bedingung aus `routers/freigaben._sichtbar` (Recht `erforderliches_recht` oder `beantragt_von`, bei Bezug `angebot` zusätzlich Firma des Angebots sichtbar), als gemeinsame Funktion in derselben SQL-Abfrage. Rückmeldungen an die vorschlagende Person bleiben damit sichtbar;
    - `aufgabe`: Aufgabe sichtbar **und** weder `firma` noch `projekt` der Aufgabe würden nach E6 `null`.
  - Unbekannte `bezug_tabelle`: ausgeblendet. Gelöschter Bezug: nur mit `firma.lesen_alle` sichtbar.
  - `GET /benachrichtigungen`: ausgeblendete fehlen in `eintraege` und `gesamt` (Filter in der Abfrage).
  - `GET /benachrichtigungen/anzahl`: nur sichtbare ungelesene.
  - `POST /benachrichtigungen/{id}/gelesen`: ausgeblendet → 404 `nicht_gefunden`.
  - `POST /benachrichtigungen/alle-gelesen`: markiert und zählt nur sichtbare.
- **E6 Aufgaben** [P-14]: bestätigt wie oben gebaut. `firma`, `person`, `projekt` je nach eigener Sichtbarkeit sonst `null`. `titel`, `beschreibung`, `ort` bleiben.

## Ergänzungen aus Block R, backend (Teil 3, Stand 23.12.2026)

DSGVO: Auskunft, Anonymisieren, Löschfristen [T-06] [R-01] [R-02] (R6)
- Rückfragen des frontend:
  1. **Bestätigung**: Das Backend trimmt Leerzeichen und vergleicht danach exakt (Groß- und Kleinschreibung zählt), wie das Frontend. Sonst 422 `bestaetigung_falsch` (`details.feld = "bestaetigung"`).
  2. **Auskunft**: Jeder Abruf von `GET /personen/{id}/auskunft` legt **genau einen** `dsgvo_vorgang` (`auskunft`, sofort erledigt) an, mit oder ohne `?download=true`. Der neue Vorgang steht schon in `dsgvo_vorgaenge` der Antwort. `?download=true` setzt nur `Content-Disposition: attachment`.
  3. **`DsgvoVorgang.person_name`** ist ergänzt: aktueller Name der Person (nach dem Anonymisieren „Gelöschte Person“), `null` bei Sammeleinträgen ohne Person.
- Prüfreihenfolge bei `POST …/anonymisieren`:
  1. 403 (`dsgvo.ausfuehren`, bzw. MCP-Token);
  2. 404 (Person nicht vorhanden oder nicht sichtbar, R-02);
  3. 409 `bereits_anonymisiert`;
  4. 422 `validierung` bei `freitext_schwaerzen` mit nicht schwärzbarer Tabelle/Feld (`details.feld = "freitext_schwaerzen[i]"`);
  5. 422 `bestaetigung_falsch`;
  6. 422 `validierung`, wenn ein ausgewählter Treffer nicht (mehr) in der Vorschau steht oder doppelt ist (`details.feld = "freitext_schwaerzen[i]"`).
  Unbekannte Felder im Body ergeben wie überall 422 `validierung`.
  Ein zweiter Aufruf ergibt also 409, auch mit dem alten Nachnamen.
- **MCP-Token**: Auch `GET …/auskunft` und `GET …/anonymisieren/vorschau` ergeben 403 `mcp_nur_ueber_entwurf`. Die Auskunft schreibt einen Vorgang und liefert ein ganzes Dossier, das soll nicht über MCP laufen (T-08).
- **R-02 in der Auskunft**: Die Person muss sichtbar sein (sonst 404). Ohne `firma.lesen_alle` fehlen Beschäftigungen, Verlauf, Aufgaben, Projekte, Angebote, E-Mails, Anrufe, Freigaben, Leads und Veranstaltungen nicht sichtbarer Firmen bzw. Projekte, ebenso deren Protokolleinträge. Neues Feld **`vollstaendig`** (bool): `false`, wenn dadurch etwas fehlt. Die Oberfläche sollte das deutlich anzeigen (die Auskunft ist dann nicht vollständig). Im Protokoll fehlen ohne `preise.ek_sehen` die EK-Felder wie bei `GET /protokoll`.
- `hinweis_backups`: Ist `backup_aufbewahrung_tage` nicht gesetzt, lautet der Text „… bis sie gelöscht werden; die Aufbewahrungsdauer (backup_aufbewahrung_tage) ist noch nicht festgelegt.“
- Auskunft, Felder je Bereich: Zeilen mit den fachlichen Spalten (`id`, Daten, `firma_id`/`projekt_id` usw.). `protokoll` hat die Form von `Protokolleintrag` aus R5. Angebote nur mit Kopfdaten (ohne `annahme_token`).
- **`AnonymisierungVorschau.freitext_treffer`**:
  - Je Feld **ein** Treffer (der erste; Reihenfolge `email`, `nachname`, `telefon`). Die Auswahl im POST geschieht über `tabelle`, `id`, `feld`.
  - `ausschnitt`: bis zu 40 Zeichen vor und nach dem Treffer, Treffer in `[…]`, „… “ am abgeschnittenen Rand.
  - Durchsucht werden: `verlaufseintrag` (`betreff`, `text`, `ki_zusammenfassung`), `lead` (`firmenname`, `kontaktname`, `email`, `telefon`, `nachricht`, `rohdaten`), `erfassung_entwurf` (`eingabe_text`, `zusammenfassung`, `aktionen`), `person` (`notiz` anderer Personen), `beschaeftigung` (`funktion`, `abteilung`), **neu** `aufgabe` (`titel`, `beschreibung`), `projekt_beteiligung` (`notiz`), `veranstaltung_teilnehmer` (`notiz`) und `email_nachricht` (`betreff`, `inhalt_text`).
  - **Neues Feld `schwaerzbar`** (bool): `false` nur bei `email_nachricht`. Betreff und Inhalt bleiben (Frage 44), sie erscheinen nur als Hinweis und lassen sich nicht auswählen (sonst 422 `validierung`).
  - Rufnummern werden auch in anderer Schreibweise erkannt („0664 / 987 65 43“, „+43 664 9876543“).
  - Die Oberfläche zeigt unbekannte `tabelle`-Werte bitte mit dem Rohnamen an.
- **Was das Anonymisieren ändert** (Abweichungen von der Tabelle in §14.11, ohne Datenmodelländerung):
  - `person.abmelde_token` ist `NOT NULL UNIQUE`. Statt `NULL` bekommt die Person ein **neues zufälliges Token**. Der alte Abmeldelink ist damit ungültig. `werbung_erlaubt` wird `false` (`NOT NULL`), `werbung_einwilligung_am` `NULL`, `werbung_widerspruch_am` bleibt.
  - `mailing_empfaenger` hat keine eigenen Adress- oder Namensspalten (die Adresse kommt aus `beschaeftigung`). Die Zeile bleibt mit Status, ihre Protokolleinträge werden mitgeschwärzt, die verknüpfte `email_nachricht` wird wie jede Mail der Person geschwärzt.
  - Anrufe: geschwärzt (`rufnummer = "[geschwärzt]"`, die Spalte hat keinen Format-CHECK) werden Anrufe mit `erkannt_person_id` **und** Anrufe mit ihrer Mobilnummer oder Durchwahl, wie in der Auskunft.
  - E-Mails: Mails mit einer ihrer Adressen in `absender` oder `empfaenger`. Dort werden Adresse und Name ersetzt, Betreff und Inhalt bleiben.
  - Freigaben `person_anlage`/`person_aenderung` mit `daten.person_id` = Person, mit `ergebnis_id` = einer ihrer Beschäftigungen, mit gleichem Namen bei einer ihrer Firmen oder mit ihrer Adresse/Nummer in `daten`. Geschwärzt werden `anrede`, `titel`, `vorname`, `nachname`, `name`, `telefon`, `mobil`, `email`, `notiz` (auch in `aenderungen`/`vorher`) und jede Fundstelle in den übrigen Texten.
  - Die `notiz` des Vorgangs wird vor dem Speichern ebenfalls geschwärzt (Name, Adresse, Nummer).
  - Reihenfolge: Datensätze, Freitexte, dann `dsgvo_vorgang` anlegen, **zuletzt** Protokoll schwärzen. So liegt auch der Eintrag des Vorgangs im Umfang. `ergebnis` zählt die Einträge im Umfang („… N Protokolleinträge geschwärzt“).
  - Im Protokoll werden in allen Einträgen dieser Datensätze (Person, Beschäftigungen, Anrufe, Mails, Mailing-Empfänger, Freigaben, ausgewählte Freitexte, DSGVO-Vorgänge der Person) die personenbezogenen Schlüssel durch „[geschwärzt]“ ersetzt. Bei `zusatzfelder` geschieht das je Schlüssel. Danach werden alle Texte nach Name, Adressen und Nummern durchsucht. Der neue Stand („Gelöschte“, `NULL`, neues Token) bleibt lesbar.
  - Datensätze **anderer** Personen, die nur über die Freitext-Auswahl im Umfang sind (z. B. die Notiz von Person B, die A nennt), werden im Protokoll nur per Textsuche geschwärzt. Deren eigener Verlauf (alte Nummern, alter Name von B) bleibt erhalten.
- ~~Bekannter Rest~~ erledigt mit Befund B-R2 (siehe unten „Befunde der Abnahme Block R“): Benachrichtigungen und `angebot.angenommen_name` werden mitgeschwärzt.
- **Löschfristen**:
  - `PATCH /loeschregeln/{objekt}` mit Body `{"frist_monate"?: int > 0 (≤ 1200) | null, "aktiv"?: bool}`. Mindestens ein Feld ist nötig, sonst 422.
  - `aktiv: true` geht nur mit Frist. Das gilt auch, wenn die Frist im selben Aufruf geleert wird, sonst 422 `validierung` (`details.feld` = `aktiv` bzw. `frist_monate`).
  - Unbekanntes Objekt → 404.
- **Worker-Job** `loeschfristen_entwuerfe` (täglich 04:00, bisher Platzhalter):
  - Er wendet nur Regeln mit `aktiv = true` **und** gesetzter Frist an. Frist leer → nichts.
  - Jede Regel läuft in einer eigenen Transaktion (Kanal `job`, `app.dsgvo = 'loeschfrist'`), Grenze = jetzt − Frist.
  - `person_ohne_beziehung`: Personen ohne laufende Beschäftigung, deren Anlage, letzte Beschäftigung, letzter Verlaufseintrag und Angebote/Projekte als Ansprechpartner vor der Grenze liegen, werden **anonymisiert** (ohne Freitext-Auswahl, je Person ein Vorgang, `erledigt_von` = `null`).
  - `lead_verworfen` (Status `verworfen`, `geaendert_am`), `erfassung_entwurf` (`erstellt_am`; Verweis in `freigabe.entwurf_id` wird `NULL`), `email_nachricht` (`gesendet_am`) und `anruf` (`beginn`) werden gelöscht. Verlaufseinträge bleiben ohne Verweis. Steht dort sonst kein Text, wird der Betreff „E-Mail (nach Löschfrist gelöscht)“ bzw. „Anruf (…)“. `aenderungsprotokoll` (`zeitpunkt`) wird ebenfalls gelöscht.
  - Ein Sammeleintrag je Objekt (`person_id` = `null`, `ergebnis` „Löschfrist anruf (12 Monate): 3 gelöscht“) entsteht nur, wenn etwas gelöscht wurde.
  - Derselbe Job schließt abgelaufene Entwürfe (`status entwurf`, `ablauf_am` vorbei → `abgelaufen`) [T-08].
- `GET /dsgvo-vorgaenge`: neueste zuerst, `pro_seite` Standard 50 (max. 200). Ohne `firma.lesen_alle` fehlen Vorgänge nicht sichtbarer Personen, auch mit `?person_id=` (leere Liste statt 404). Sammeleinträge ohne Person sind sichtbar.
- **Schutz des Protokolls (0009)**: `TRUNCATE` bleibt möglich (Tests). Downgrade auf 0008 entfernt nur Trigger und Funktion.

## Umsetzung der Entscheidungen §14.13, backend (Stand 23.12.2026) [R-02]

- E1 und E2 wie beschrieben. Die Nachkalkulation läuft mit `response_model_exclude_unset`. Alle übrigen Schlüssel bleiben, auch mit `null`-Werten.
- E4: Auch ein ausgeblendeter Stopp **ohne Koordinaten** (er steht nur in `route.ohne_koordinaten`) macht `gesamt_km` und `dauer_minuten` zu `null`. Die Regel lautet „mindestens ein Stopp ausgeblendet“. `stopps_ausgeblendet` fehlt nur, wenn die Tour keine gespeicherte Route hat (`route: null`).
- E5: Die gemeinsame Bedingung heißt `routers/freigaben.freigabe_sichtbar` (bisher `_sichtbar`), die Regel je Bezug steht in `routers/benachrichtigungen.bezug_sichtbar`. Ein Test liest alle `bezug_tabelle`-Werte aus dem Code (Benachrichtigungen und Freigaben) und prüft, dass jede eine Regel hat.

## Befunde der Abnahme Block R, backend (Stand 23.12.2026) [R-02] [T-06]

- **B-R1 [R-02] [K-21]** `GET /entwuerfe`, `GET /entwuerfe/{id}` (und alle anderen Antworten mit `EntwurfAusgabe`): Neues Feld `ausgeblendet: bool` (Standard `false`). Es wird `true`, wenn der Entwurf eine Firma (`erkannte_firma` oder ein beliebiges `…firma_id` in den Aktionen) oder eine Person (`…person_id`) nennt, die die angemeldete Person nicht (mehr) sehen darf. Dann fehlen alle Inhalte:
  - `erkannte_firma: null`, `eingabe_text: null`, `aktionen: []`, `entfernt: []`, `hinweise: []`, `ergebnis: null`;
  - `zusammenfassung` = „Dieser Entwurf enthält Daten, die Sie nicht (mehr) sehen dürfen.“
  - `id`, `status`, `kanal`, `werkzeug` und die Zeitstempel bleiben. Bestätigen bleibt 404 (wie bisher); Verwerfen ist weiter möglich.
  - Das frontend zeigt bei `ausgeblendet: true` nur den Hinweis und „Verwerfen“, keine Bearbeitung.
- **H-R3 [R-02]** `freigabe_sichtbar`: Freigaben `person_anlage` und `person_aenderung` (Bezug `firma`) sieht nur, wer die Firma sieht. Das gilt für Liste, Einzelabruf (sonst 404) und die Benachrichtigungen zu diesen Freigaben.
- **B-R2 [T-06]** Anonymisieren schwärzt zusätzlich, per Textsuche nach den Originalwerten (Name, E-Mail-Adressen, Rufnummern) und ohne Auswahl in der Vorschau:
  - `benachrichtigung.titel` und `.text` aller Benutzer;
  - `angebot.angenommen_name`, wenn er den Namen der Person nennt (Angebote, bei denen sie Ansprechpartnerin ist oder bei deren Firma sie beschäftigt ist bzw. war). Die Protokolleinträge dieser Angebote werden per Textsuche geschwärzt.
  - Vorschau `aenderungen` bekommt die Zähler `benachrichtigungen` und `angebote_annahme_name`; `ergebnis` des Vorgangs nennt „N Benachrichtigungen, M Angebote (Name bei Annahme)“.

---

# Block W: Auswertungen, Soll, Teams, Forecast, Lead-Quellen, Monatsbericht [W-01] [W-02] [W-03] [W-04] [W-05] [K-06] [P-09] [R-01] [R-02] [T-05] [T-06] [T-08]

Grundlage: `docs/architektur.md` §15 (Migration 0010). Es gelten die Regeln aus Block K bis R:
- Auswahlwerte als `code`; `Seite[...]`; Fehler `{code, meldung, details}`; unbekannte Felder im Body → 422 `validierung`;
- Beträge als Zahl mit zwei Nachkommastellen (gerundet wird erst die Summe), Prozente mit zwei Nachkommastellen, `null` bei Division durch 0;
- Monate immer als `"JJJJ-MM"`, Geschäftsjahr `gj` = Startjahr (2026 = 1.7.2026–30.6.2027);
- Stichtag aus `stichtag_oder_heute` (testbar).

Zusätzlich gilt:
- **MCP-Token:** Alle schreibenden Endpunkte dieses Blocks → 403 `mcp_nur_ueber_entwurf`. Zwei neue lesende Werkzeuge (W9).
- **Alle Query-Parameter sind optional** und haben einen Standard (für die R-02-Querschnittsprüfung). Neue Pfadparameter: `team_id`, `bericht_id`.
- **Umsetzung in drei Teilen (§15.12):** Teil 1 = W1–W4, Teil 2 = W5–W7 und W9, Teil 3 = W8.

## W0. Gemeinsame Regeln aller Auswertungen [R-02] (§15.2, §15.3)

**Rechte:**

| Endpunkt | `auswertung.alle` | nur `auswertung.eigene` | keines |
|---|---|---|---|
| `ist-soll` | alle Ebenen | nur `ebene=verkaeufer` mit eigener `benutzer_id` (Standard); sonst 403 | 403 |
| `umsatz-marge` | alle Gruppen | nur eigene Anteile (unten); `gruppe=team` 403; `benutzer_id` ≠ ich 403 | 403 |
| `forecast`, `pipeline`, `pipeline-ampel` | alle | nur Projekte mit `verantwortlich_id` = ich; `gruppe=team` bzw. `team_id` 403; `benutzer_id` ≠ ich 403 | 403 |
| `lead-quellen`, `verlustgruende` | ja | 403 | 403 |

403 immer als `keine_berechtigung` mit `details.recht` (`auswertung.alle` bzw. `auswertung.eigene`).

**Basisfilter (immer, in der SQL-Abfrage):**
- Bestellung: `bestellung_sichtbar` **und** Kunde `firma_sichtbar`;
- Rechnung (über `v_rechnung_zuordnung`): `rechnung_sichtbar` (parametrisiert, Eingangsrechnungen nur mit `preise.ek_sehen`) **und** (`kunde_firma_id IS NULL` **oder** Kunde `firma_sichtbar`);
- Projekt: `projekt_sichtbar`; Lead: `lead_sichtbar`; Firma: `firma_sichtbar`.

**„Eigen“** (nur `auswertung.eigene`): Bestellung `verkaeufer_id` = ich; Rechnung nur Zeilen von `v_rechnung_zuordnung` mit `benutzer_id` = ich (Betrag = `betrag_anteil`); Projekt `verantwortlich_id` = ich.

**Größen (§15.1):**
- `auftragseingang` = Σ `bestellung.vk_netto` nach `bestelldatum`, ohne `status = 'storniert'` (`bestellung_dienst.kennzahlen()`, erweitert um `gruppe`); `anzahl_bestellungen`;
- `umsatz_rechnung` = Σ `betrag_anteil` der Ausgangsrechnungen nach `rechnungsdatum` (Gutschriften negativ); `anzahl_rechnungen` (verschiedene Rechnungen);
- **nur mit `preise.ek_sehen`** (sonst fehlen die Schlüssel ganz):
  - `ek_bestellung` (Σ EK der Bestellungen **mit** EK), `marge_bestellung_eur`, `marge_bestellung_pct` (über Bestellungen mit EK), `anzahl_ohne_ek`;
  - `ek_rechnung` (Σ aller Eingangsrechnungen), `marge_rechnung_eur`, `marge_rechnung_pct` (nur Rechnungen mit Gegenstück, **nicht** `umsatz_rechnung − ek_rechnung`), `marge_rechnung_anzahl_ohne_ek`, `marge_rechnung_anzahl_ohne_umsatz`. Regel: „Festlegungen des architekt zur Rechnungsmarge“ am Ende von Block W (§15.14).
- Diese neun EK-Schlüssel stehen in **einer** Liste `auswertung_dienst.EK_SCHLUESSEL`; `ohne_ek()` entfernt sie überall (API, Export, Bericht). Sortierung nach einem davon ohne Recht → 403 `ek_recht_noetig`.

**Kopf jeder Antwort** (W2–W7):
```jsonc
{"ist_basis": "auftragseingang"|"rechnung",   // einstellung.auswertung_ist_basis
 "nur_sichtbare_firmen": false,                // = nicht firma.lesen_alle (eigenes Recht, kein Datenmerkmal)
 "ek_sichtbar": true,                          // = preise.ek_sehen
 "nur_eigene": false,                          // true = nur auswertung.eigene
 "stichtag": "2026-12-23", ...}
```

**Zeitraum (W3, W6, W7):** `gj` **oder** `von`/`bis` (Datum, inklusiv). Beides → 422 `validierung`. Standard: laufendes Geschäftsjahr (1.7. bis 30.6.). `von > bis` → 422. Jahre 2000–2099 (sonst 422, wie Block B).

**Export (Teil 2):** `format=json|csv|xlsx` (Standard `json`) an `ist-soll`, `umsatz-marge`, `forecast`, `lead-quellen`, `verlustgruende`.
- Datei mit denselben Zeilen ohne Blättern (max. 10 000, sonst 422 `zu_viele_zeilen`). Spalten = Zeilenschlüssel, Objekte flach (`kunde.name`, `verkaeufer.kuerzel`), EK-Spalten nur mit Recht.
- csv: `;`, Dezimalkomma, UTF-8 mit BOM, `text/csv`. xlsx: erste Zeile Überschriften (Texte aus der API, deutsch).
- Dateiname `auswertung-<art>-<gj oder von_bis>.<format>`.

## W1. Teams [W-03] [R-01] (§15.9) – Teil 1

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/teams` | angemeldet | 200 `[Team]`, nach Name |
| POST | `/teams` | `benutzer.verwalten` | 201 `Team`; 409 `team_vorhanden` (Name ohne Groß/Klein und Leerzeichen am Rand); 422 `validierung` |
| PATCH | `/teams/{team_id}` | `benutzer.verwalten` | 200 `Team`; 404; 409 `team_vorhanden` |
| DELETE | `/teams/{team_id}` | `benutzer.verwalten` | 204; 404; 409 `team_in_verwendung` mit `details: {"benutzer": 2, "soll_werte": 12}` |

```jsonc
// TeamNeu / TeamAenderung
{"name": "Team Süd"}                           // 1–100 Zeichen, getrimmt
// Team
{"id": 1, "name": "Team Süd", "mitglieder": [{"id": 3, "kuerzel": "TVK", "name": "…"}]}   // aktive und inaktive, nach Kürzel
```
- Mitglieder setzt `PATCH /benutzer/{id}` mit `team_id` (vorhanden, 422 `team_unbekannt`).

## W2. Soll-Werte [W-01] (§15.4) – Teil 1

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/soll-werte?gj=&ebene=gesamt\|team\|verkaeufer` | `einstellungen.verwalten` **oder** `auswertung.alle` | 200 `SollUebersicht` |
| PUT | `/soll-werte` | `einstellungen.verwalten` | 200 `SollZeile`; 422 `validierung`, `monat_ausserhalb_gj`, `kein_verkaeufer`, `benutzer_unbekannt`, `team_unbekannt` |

```jsonc
// PUT /soll-werte – setzt nur die gesendeten Monate; betrag null löscht den Monat
{"gj": 2026,
 "benutzer_id": 3,            // höchstens eines von benutzer_id / team_id; keines = Gesamtziel
 "team_id": null,
 "monate": [{"monat": "2026-07", "betrag": 25000.00}, {"monat": "2027-01", "betrag": null}]}
// betrag >= 0, zwei Nachkommastellen; monat muss im GJ liegen (2026-07 … 2027-06), sonst 422 monat_ausserhalb_gj
// benutzer muss ist_verkaeufer sein (422 kein_verkaeufer); doppelter Monat -> 422 validierung

// SollZeile
{"gj": 2026, "ebene": "gesamt"|"team"|"verkaeufer",
 "benutzer": {"id","kuerzel","name"}|null, "team": {"id","name"}|null,
 "monate": [{"monat": "2026-07", "betrag": 25000.00|null}, …],   // immer 12, Juli bis Juni
 "summe": 300000.00}                                              // Σ der gesetzten Monate (Jahres-Soll, nicht gespeichert)

// SollUebersicht (GET)
{"gj": 2026, "zeilen": [SollZeile, …],     // ohne ebene: alle; Reihenfolge gesamt, Teams (Name), Verkäufer (Kürzel)
 "summe_verkaeufer": 280000.00, "summe_teams": 300000.00}   // Hinweis neben dem Gesamtziel (Frage 46)
```
- Gespeichert wird je Monat eine Zeile in `soll_wert` (Kalendermonat, §15.11). Ein unverändert gesendeter Betrag schreibt nichts (kein Protokolleintrag).
- Verkäufer-Zeilen erscheinen für alle aktiven Verkäufer, auch ohne Soll (dann 12 × `null`, `summe: 0`).

## W3. Ist-Soll [W-01] (§15.4) – Teil 1

`GET /auswertungen/ist-soll?gj=&ebene=gesamt|team|verkaeufer&benutzer_id=&team_id=&vergleich=zeitraum|ganzes_jahr&format=`

- Standard: mit `auswertung.alle` `ebene=gesamt`; nur mit `eigene` `ebene=verkaeufer` und `benutzer_id` = ich.
- `benutzer_id` setzt `ebene=verkaeufer`, `team_id` setzt `ebene=team`. Beides → 422.
- **Eine Einheit** (gesamt, oder mit `benutzer_id`/`team_id`): Antwort mit `monate`.
- **Ebene ohne Id** (`ebene=verkaeufer` oder `team` ohne Id, nur `auswertung.alle`): `zeilen` je Verkäufer bzw. Team, jeweils nur `summe`, keine `monate`.
- `vergleich`: wie `GET /bestellungen/vergleich` (laufendes GJ `zeitraum`, sonst `ganzes_jahr`).

```jsonc
{ /* Kopf W0 */
 "gj": 2026, "vorjahr": 2025, "vergleich": "zeitraum",
 "zeitraum": {"von": "2026-07-01", "bis": "2026-12-23"}, "vorjahr_zeitraum": {"von": "2025-07-01", "bis": "2025-12-23"},
 "ebene": "gesamt", "benutzer": null, "team": null,
 "summe": {
   "soll": 300000.00,              // Σ 12 Monate, null wenn kein Monat gesetzt
   "soll_bis_stichtag": 146774.19, // vergangene Monate + laufender anteilig (Tag/Monatstage); abgeschlossenes GJ = soll
   "ist": 151000.00,               // = auftragseingang oder umsatz_rechnung (ist_basis), im Zeitraum
   "auftragseingang": 151000.00, "umsatz_rechnung": 98000.00,
   "vorjahr_ist": 140000.00, "vorjahr_auftragseingang": 140000.00, "vorjahr_umsatz_rechnung": 90000.00,
   "erreichung_pct": 102.88,       // ist / soll_bis_stichtag × 100; null ohne Soll
   "veraenderung_pct": 7.86},      // ist gegen vorjahr_ist; null bei vorjahr_ist = 0
 "monate": [                       // immer 12, Juli bis Juni
   {"monat": "2026-07", "abgeschlossen": true, "soll": 25000.00|null,
    "ist": 27000.00, "auftragseingang": 27000.00, "umsatz_rechnung": 15000.00,
    "vorjahr_ist": 21000.00, "vorjahr_auftragseingang": 21000.00, "vorjahr_umsatz_rechnung": 12000.00,
    "erreichung_pct": 108.00|null}],
 "zeilen": null}                   // bei Ebene ohne Id: [{"benutzer"|"team": …, "summe": {…}}], dann "monate": null
```
- Monat im laufenden Monat: `abgeschlossen: false`, Ist bis Stichtag, Vorjahr bis zum selben Tag (bei `vergleich=zeitraum`). Künftige Monate: Ist und Vorjahres-Ist 0, bei `zeitraum` ist das Vorjahr dort 0 (außerhalb des Vergleichszeitraums).
- Team = Σ der Verkäufer mit aktuellem `team_id` (Zuordnung §15.3). Gesamt = alle Zeilen des Basisfilters (auch Partneranteile, nicht zugeordnet).
- Kein EK-Schlüssel in dieser Antwort.
- **Rundung der `zeilen` (B-W2, §15.15):** `umsatz_rechnung` und `vorjahr_umsatz_rechnung` werden je Zeitraum mit größtem Rest verteilt, wie in W4 und über dieselben Gruppen samt der hier nicht ausgegebenen Sonderzeilen. Σ Zeilen + Sonderzeilen = Gesamtwert. `ist`, `vorjahr_ist` und die Prozentwerte folgen daraus. Die Einzelansicht mit Id rundet für sich und kann um 1 Cent abweichen.

## W4. Umsatz und Marge, Konzernumsatz [W-02] [K-06] (§15.5) – Teil 1

`GET /auswertungen/umsatz-marge?gruppe=verkaeufer|team|kunde|konzern|lieferant|monat&gj=|von=&bis=&benutzer_id=&team_id=&kunde_id=&konzern_id=&lieferant_id=&sortierung=&seite=1&pro_seite=50&format=`

- `gruppe` Standard `verkaeufer`. `pro_seite` ≤ 200.
- Filter wirken vor dem Gruppieren:
  - `konzern_id` = Kunde gehört zum Konzern;
  - `benutzer_id`/`team_id` = Anteile dieser Verkäufer;
  - `kunde_id` und `lieferant_id` wie Zuordnung §15.3.
- `sortierung`: `ist` (Standard, absteigend), `name`, `auftragseingang`, `umsatz_rechnung`; mit EK-Recht auch `marge_bestellung_eur`, `marge_rechnung_eur` (ohne Recht 403 `ek_recht_noetig`). Präfix `-` = absteigend, z. B. `-umsatz_rechnung`. Sonderzeilen stehen immer am Ende.
- `gruppe=monat`: alle Monate des Zeitraums (auch leere), kein Blättern.

```jsonc
{ /* Kopf W0 */
 "gruppe": "kunde", "zeitraum": {"von": "2026-07-01", "bis": "2027-06-30"},
 "summe": Werte,                    // über alle Zeilen (nicht nur die Seite); Σ zeilen = summe
 "eintraege": [Zeile, …], "gesamt": 37, "seite": 1, "pro_seite": 50}

// Zeile: genau ein Gruppenschlüssel (bei art = "eintrag"), dazu Werte
{"art": "eintrag",
 "verkaeufer": {"id","kuerzel","name"},       // gruppe=verkaeufer
 "team": {"id","name"},                        // gruppe=team
 "kunde": {"id","name"},                       // gruppe=kunde (nur sichtbare Firmen, Basisfilter)
 "konzern": {"id","name"},                     // gruppe=konzern
 "lieferant": {"id","name","sichtbar"},        // gruppe=lieferant, genau diese drei Schlüssel (§14.13 E3)
 "monat": "2026-07",                           // gruppe=monat
 "ist": 12000.00,                              // = Wert der ist_basis
 "auftragseingang": 12000.00, "anzahl_bestellungen": 3,
 "umsatz_rechnung": 8000.00, "anzahl_rechnungen": 2,
 // nur mit preise.ek_sehen:
 "ek_bestellung": 8000.00, "marge_bestellung_eur": 4000.00, "marge_bestellung_pct": 33.33, "anzahl_ohne_ek": 0,
 "ek_rechnung": 5000.00, "marge_rechnung_eur": 2000.00, "marge_rechnung_pct": 28.57|null,   // 7000 − 5000; 1 Rechnung über 1000 ohne EK
 "marge_rechnung_anzahl_ohne_ek": 1, "marge_rechnung_anzahl_ohne_umsatz": 0}                // §15.14
```

**Sonderzeilen** (`art`, ohne Gruppenschlüssel, nur wenn ein Wert ≠ 0):

| Gruppe | `art` | Inhalt |
|---|---|---|
| verkaeufer | `partneranteile` | Rechnungsanteile mit `partner_firma_id` (kein Firmenname) |
| verkaeufer | `nicht_zugeordnet` | `zuordnung = 'keine'`; Bestellungen ohne `verkaeufer_id` |
| team | `ohne_team` | Verkäufer ohne Team, Partneranteile, nicht zugeordnet |
| konzern | `ohne_konzern` | Kunden ohne `konzern_id` |
| kunde | `ohne_kunde` | Eingangsrechnungen ohne ableitbaren Kunden (nur mit EK-Recht) |
| lieferant | `ohne_lieferant` | Ausgangsrechnungen ohne Bestellung |

- **Zuordnung** nach §15.3: Bestellung → `verkaeufer_id`, Kunde, Lieferant der Bestellung; Rechnung → Zeilen von `v_rechnung_zuordnung`. Team = aktuelles `team_id` des Verkäufers. Konzern = aktuelles `konzern_id` des Kunden.
- Mit nur `auswertung.eigene`: `gruppe=verkaeufer` liefert nur die eigene Zeile, keine Sonderzeilen. Andere Gruppen nur über eigene Anteile.
- **K-06 (Konzern-Detail):** `?gruppe=konzern&konzern_id={id}` → eine Zeile `art: "eintrag"` (oder keine, wenn nichts sichtbar ist; `summe` dann 0). Dazu `?gruppe=kunde&konzern_id={id}` → je sichtbarer Gesellschaft. Ohne Auswertungsrecht 403, die Kachel fehlt dann.

## W5. Forecast und Pipeline-Dashboard [W-03] [P-06] [P-09] (§15.6) – Teil 2

`GET /auswertungen/forecast?gruppe=monat|verkaeufer|team|gesamt&von=JJJJ-MM&bis=JJJJ-MM&umfang=pipeline|offen&benutzer_id=&team_id=&format=`

- `gruppe` Standard `monat`, `umfang` Standard `pipeline` (Anfrage bis Verhandlung; `offen` = mit Auftrag/Lieferung).
- `von`/`bis`: bei `gruppe=monat` Standard laufender Monat bis +11, bei anderen Gruppen kein Monatsfilter, wenn nicht gesendet.
- Grundlage `v_projekt_forecast` mit Basisfilter. Zuordnung `verantwortlich_id`, Team über dessen `team_id`.

```jsonc
{ /* Kopf W0 */
 "gruppe": "monat", "umfang": "pipeline", "von": "2026-12", "bis": "2027-11",
 "summe": Werte,
 "zeilen": [
   {"art": "eintrag", "monat": "2026-12", /* bzw. "verkaeufer" | "team" */ ...Werte},
   {"art": "ueberfaellig", ...Werte},   // nur gruppe=monat: Vergabemonat vor dem laufenden Monat
   {"art": "spaeter", ...Werte},        // nur gruppe=monat: nach "bis"
   {"art": "ohne_monat", ...Werte}]}    // nur gruppe=monat: ohne Vergabemonat
// Werte (Planwerte, Frage 3/41: für alle sichtbar, Ausnahme §14.7/§15.2)
{"anzahl": 4, "budget": 220000.00, "gewichteter_umsatz": 88000.00,
 "erwartete_marge": 55000.00, "erwartete_marge_gewichtet": 22000.00}
```
- Bei `gruppe=monat` erscheinen alle Monate von `von` bis `bis`, auch leere. Σ zeilen = summe.
- Andere Gruppen: eine Zeile je Verkäufer/Team mit mindestens einem Projekt. `team`: Sonderzeile `ohne_team`. `gesamt`: eine Zeile `art: "eintrag"` ohne Gruppenschlüssel.

`GET /auswertungen/pipeline?benutzer_id=&team_id=`
```jsonc
{ /* Kopf W0 */
 "phasen": [                          // alle offenen Phasen in der Reihenfolge von P-03, auch leere
   {"phase": {"code": "anfrage", "bezeichnung": "Anfrage"}, "ist_pipeline": true,
    "anzahl": 6, "budget": 310000.00, "gewichteter_umsatz": 62000.00,
    "erwartete_marge": 77500.00, "erwartete_marge_gewichtet": 15500.00, "anzahl_ueberfaellig": 2}],
 "summe_pipeline": Werte + {"anzahl_ueberfaellig"},   // nur ist_pipeline
 "summe_offen": Werte + {"anzahl_ueberfaellig"}}      // alle offenen
```

`GET /auswertungen/pipeline-ampel` (Block P, Scheibe B) **ändert sich**:
- Basisfilter `projekt_sichtbar` (bisher ohne). Mit `firma.lesen_alle` gleiche Werte wie `v_pipeline_ampel`.
- Neuer optionaler Filter `team_id` (nur `auswertung.alle`, sonst 403).
- Ausgabe unverändert.

## W6. Lead-Quellen [W-04] [K-12] (§15.7) – Teil 2

`GET /auswertungen/lead-quellen?gj=|von=&bis=&format=` (nur `auswertung.alle`)

```jsonc
{ /* Kopf W0 */
 "zeitraum": {"von": "2026-07-01", "bis": "2027-06-30"},
 "zeilen": [                         // je Wert der Liste lead_quelle (Sortierung der Liste; inaktive nur, wenn benutzt), dann "ohne_quelle"
   {"art": "eintrag", "quelle": {"code": "messe", "bezeichnung": "Messe", "aktiv": true},
    "leads": 12, "leads_umgewandelt": 5, "leads_verworfen": 3, "leads_offen": 4,   // lead.eingang_am im Zeitraum, heutiger Status
    "firmen_neu": 4,                                                                // firma.lead_quelle_id, erstellt_am im Zeitraum
    "projekte_neu": 6, "projekte_gewonnen": 2, "projekte_verloren": 1, "projekte_offen": 3,  // projekt.lead_quelle_id, erstellt_am im Zeitraum
    "gewinnquote_pct": 66.67,                                                       // gewonnen / (gewonnen + verloren); null bei 0
    "ist": 40000.00, "auftragseingang": 40000.00, "umsatz_rechnung": 25000.00}],   // im Zeitraum aus Projekten mit dieser Quelle
 "summe": {…gleiche Werte…}}
```
- Gewonnen = heutige Phase `auftrag`, `lieferung`, `abgeschlossen`; verloren = `verloren`; offen = übrige offenen Phasen (Frage 50).
- Auftragseingang je Projekt über `v_bestellung_projekt` (Anteile, B-02) mit Datum und Status der Bestellung. Rechnungen über `rechnung.projekt_id`. Umsatz ohne Projekt zählt nirgends.
- `ohne_quelle`: Projekte ohne `lead_quelle_id` (Leads und Firmen haben immer bzw. optional eine Quelle; Firmen ohne Quelle zählen hier).

## W7. Verlustgründe [W-04] [P-07] (§15.7) – Teil 2

`GET /auswertungen/verlustgruende?gj=|von=&bis=&benutzer_id=&format=` (nur `auswertung.alle`). Projekte in Phase `verloren` mit `phase_seit` im Zeitraum, Basisfilter; `benutzer_id` = Verantwortlicher.

```jsonc
{ /* Kopf W0 */
 "zeitraum": {…},
 "summe": {"anzahl": 9, "budget": 410000.00, "vergabepreis_summe": 150000.00, "anzahl_mit_vergabepreis": 3},
 "je_grund": [
   {"art": "eintrag", "grund": {"code": "preis", "bezeichnung": "Preis zu hoch"},
    "anzahl": 4, "budget": 200000.00, "vergabepreis_summe": 90000.00, "anzahl_mit_vergabepreis": 2, "anteil_pct": 44.44},
   {"art": "ohne_grund", …}],                       // nur Altdaten
 "je_mitbewerber": [
   {"art": "eintrag", "mitbewerber": {"code": "…", "bezeichnung": "…"}, "anzahl": 3, "budget": …, "vergabepreis_summe": …, "anzahl_mit_vergabepreis": …},
   {"art": "unbekannt", …}]}                        // ohne mitbewerber_id
```
- Sortierung: Anzahl absteigend, dann Bezeichnung. **Kein Schlüssel** enthält `gruende` (§14.7).
- Export `format=csv|xlsx`: zwei Blätter (`Gründe`, `Mitbewerber`) bzw. bei csv nur `je_grund` und `je_mitbewerber` untereinander mit Spalte `art_tabelle`.

## W8. Monatsbericht [W-05] [R-02] (§15.8) – Teil 3

**Berichtsberechtigt** = `bericht.empfangen` **und** `auswertung.alle` **und** `firma.lesen_alle`. Sonst 403 `keine_berechtigung`, `details.recht` = das erste fehlende Recht.

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/berichte?seite=&pro_seite=` | berichtsberechtigt | 200 `Seite[BerichtKurz]`, neueste zuerst |
| GET | `/berichte/{bericht_id}` | berichtsberechtigt | 200 `Bericht`; 404 |
| POST | `/berichte/monatsbericht` | berichtsberechtigt | 201 `Bericht` (neu) bzw. 200 (neu berechnet); 409 `bericht_vorhanden`, `bericht_versendet`; 422 `monat_nicht_abgeschlossen`, `validierung` |
| POST | `/berichte/{bericht_id}/versenden` | berichtsberechtigt | 200 `Bericht`; 404 |

```jsonc
// POST /berichte/monatsbericht
{"monat": "2026-11",            // Standard: Vormonat; laufender oder künftiger Monat -> 422 monat_nicht_abgeschlossen
 "neu_berechnen": false,        // true nur, solange an niemanden versendet (sonst 409 bericht_versendet)
 "versenden": true}             // false = nur erstellen

// BerichtKurz
{"id": 4, "monat": "2026-11", "zeitraum": {"von": "2026-11-01", "bis": "2026-11-30"},
 "erstellt_am": "…", "erstellt_von": {"id","kuerzel","name"}|null,   // null = Job
 "versendet_am": "…"|null, "anzahl_versendet": 2, "anzahl_ausgelassen": 1, "anzahl_fehler": 0, "ki_status": "ok"|"fehler"|"aus",
 "ki_adapter": "test"|"ollama"|"anthropic"|null}   // Adapter beim Erstellen (§15.13); null = aus oder unbekannt

// Bericht = BerichtKurz +
{"ist_basis": "auftragseingang", "ek_sichtbar": true,
 "inhalt": {                     // für den Leser gefiltert (ohne_ek)
   "version": 1, "monat": "2026-11", "gj": 2026, "stichtag": "2026-11-30", "ist_basis": "auftragseingang",
   "ist_soll": {"monat": {soll, ist, auftragseingang, umsatz_rechnung, vorjahr_ist, erreichung_pct},
                "gj_kumuliert": <summe aus W3>, "je_verkaeufer": [<zeilen aus W3>], "je_team": [<zeilen aus W3>]},
   "umsatz_marge": {"gesamt_monat": <summe W4>, "gesamt_gj": <summe W4>, "top_kunden": [<10 Zeilen W4, gruppe=kunde, GJ>],
                    "top_konzerne": [<5 Zeilen W4, gruppe=konzern, GJ>], "je_verkaeufer": [<Zeilen W4, Monat>]},
   "forecast": {"naechste_monate": [<3 Zeilen W5, gruppe=monat>], "je_verkaeufer": [<Zeilen W5>]},
   "pipeline": {"phasen": [...], "summe_pipeline": {...}, "ampel": [<AmpelZeile>]},
   "lead_quellen": [<Zeilen W6, Monat>], "verlust": {<W7, Monat>}},
 "ki_hinweise": [{"text": "…"}],  // Hinweise mit ek: true nur bei preise.ek_sehen; Schlüssel "ek" wird nicht ausgegeben
 "empfaenger": [{"benutzer": {"id","kuerzel","name"}, "status": "versendet"|"fehler"|"ausgelassen",
                 "grund": null|"recht_fehlt:firma.lesen_alle"|"recht_fehlt:auswertung.alle"|"keine_email"|"<Fehlertext>",
                 "zeitpunkt": "…"}]}
```

**Ablauf:**
- **Job** `monatsbericht` (1. bis 7. des Monats 06:30, Kanal `job`) = `POST /berichte/monatsbericht` mit Standardwerten ohne Person.
  - Gibt es den Bericht schon, tut der Job nichts (kein 409, kein Nachversand; §15.13).
  - Inhalt mit voller Sicht berechnet (alle Firmen, mit EK), Stichtag = Monatsende.
- **Empfänger:** alle aktiven Personen mit `bericht.empfangen`. Ohne `auswertung.alle` oder `firma.lesen_alle` → `ausgelassen` mit Grund, keine Mail. Ohne E-Mail → `ausgelassen`, `keine_email`.
- **Versand** je Empfänger mit Status ≠ `versendet` (idempotent). Fehler des Mail-Adapters → `fehler` mit Text, die anderen werden trotzdem versendet. `versendet_am` = erster erfolgreicher Versand.
- **Mail** (Mail-Adapter, Testmodus wie A-07):
  - Betreff „EcoCan CRM – Monatsbericht November 2026“;
  - HTML und Text: Ist/Soll Monat und GJ, Vorjahr, Forecast der nächsten 3 Monate, rote Ampeln, Top 5 Kunden, Hinweise, Link `/berichte/{id}`;
  - je Empfänger mit `ohne_ek` gefiltert, `ek`-Hinweise nur mit Recht.
- **KI** (`bericht_hinweise`): zwei Aufrufe (ohne EK / nur Margen), Eingabe ohne Firmen-, Konzern- und Personennamen (nur Kürzel). Fehler → `ki_status: "fehler"`, `ki_hinweise: []`, Bericht wird trotzdem erstellt und versendet. Adapter abgeschaltet → `"aus"`.
- **Test-Adapter-Regeln** (deterministisch, deutscher Beispieltext): §15.8, sieben Regeln.

## W9. MCP-Werkzeuge (lesend) [T-08] [W-01] [W-03] – Teil 2

| Werkzeug | REST-Aufruf | Kennungen |
|---|---|---|
| `ist_soll_lesen(gj?, benutzer_id?)` | `GET /auswertungen/ist-soll` | T-08, W-01 |
| `forecast_lesen(gruppe?)` | `GET /auswertungen/forecast` | T-08, W-03 |

`readOnlyHint`, Rechte des Token-Inhabers. Beide gehören in die R-02-Querschnittsprüfung.

## W10. Einstellungen (Ergänzung) [W-01] [W-02] (§15.1) – Teil 1

- `auswertung_ist_basis`: Typ `auswahl` mit den Werten `"auftragseingang"`, `"rechnung"`. Nicht `null` (422 `wert_pflicht`), anderer Wert → 422 `validierung`. Startwert `"auftragseingang"` (Markierung „Startwert – noch nicht bestätigt“ wie §11.2).
- `GET /einstellungen` liefert für Typ `auswahl` zusätzlich `werte: ["auftragseingang", "rechnung"]`, damit die Oberfläche eine Auswahl zeigt.

## W11. Überholte Zeilen

- Block P, Scheibe B, „Pipeline-Ampel“: „ohne Sichtbarkeitsfilter“ gilt nicht mehr; Basisfilter nach W0 (§15.2).
- `bericht.ki_hinweise` ist ab 0010 eine Liste `[{text, ek}]` statt Text.

## W12. Neue Fehlercodes und Benachrichtigungen (Block W)

| Code | Status | Wann |
|---|---|---|
| `team_vorhanden` | 409 | Teamname schon vergeben |
| `team_in_verwendung` | 409 | Team hat Mitglieder oder Soll-Werte |
| `monat_ausserhalb_gj` | 422 | Soll-Monat nicht im Geschäftsjahr |
| `kein_verkaeufer` | 422 | Soll für eine Person ohne `ist_verkaeufer` |
| `zu_viele_zeilen` | 422 | Export über 10 000 Zeilen |
| `bericht_vorhanden` | 409 | Monatsbericht gibt es schon (ohne `neu_berechnen`) |
| `bericht_versendet` | 409 | `neu_berechnen` nach dem ersten Versand |
| `monat_nicht_abgeschlossen` | 422 | Bericht für laufenden oder künftigen Monat |

Keine neuen Benachrichtigungen. Die Auslassungen stehen im Bericht (`empfaenger`).

## Ergänzungen aus Block W, backend (Teil 1, Stand 23.12.2026)

Gebaut: W1 (Teams), W2 (Soll-Werte), W3 (Ist-Soll), W4 (Umsatz/Marge, K-06), W10 (Einstellung). Teile 2 und 3 siehe unten.

- **`stichtag`** (optional, Datum 2000-01-01 … 2099-12-31) zusätzlich an `GET /auswertungen/ist-soll` und `GET /auswertungen/umsatz-marge`, wie an `GET /bestellungen/vergleich` (testbar, Standard heute).
- **Rundung:** Rechnungsanteile werden erst je Zeile summiert und dann mit größtem Rest auf Cent verteilt, sodass Σ Zeilen = `summe` exakt gilt (auch bei 60/40 von 100,01 → 60,01 + 40,00). Ebenso die zwölf Monate in W3 (Σ `monate.umsatz_rechnung` = `summe.umsatz_rechnung`). `anzahl_rechnungen` zählt je Zeile verschiedene Ausgangsrechnungen; eine aufgeteilte Rechnung zählt in jeder Verkäuferzeile, die einen Anteil hat (Σ Anzahl ≠ `summe.anzahl_rechnungen` möglich).
- **`gruppe=konzern`:** Eingangsrechnungen ohne ableitbaren Kunden (nur mit EK-Recht) stehen ebenfalls in `ohne_konzern` (sonst wäre Σ Zeilen ≠ `summe`).
- **Sortierung:** ohne `sortierung` gilt `-ist`; ein Name ohne `-` sortiert aufsteigend (`ist` = aufsteigend). Gleichstand nach Name. Unbekannter Wert → 422 `validierung`. `gruppe=monat` ist immer chronologisch und ohne Blättern (`seite: 1`, `pro_seite` = Anzahl).
- **Zeitraum:** nur `von` → bis Ende des Geschäftsjahres von `von`; nur `bis` → ab 1.7. des Geschäftsjahres von `bis`.
- **Ist-Soll:** `ebene=team` mit `benutzer_id` bzw. `ebene=verkaeufer` mit `team_id` → 422 `validierung`. Nur `auswertung.eigene` mit `ebene=verkaeufer` ohne Id → eigene Zeile. Unbekannter Benutzer/Team → 422 `benutzer_unbekannt`/`team_unbekannt`. `soll_bis_stichtag` ist `null`, wenn kein Monat gesetzt ist; `erreichung_pct` `null`, wenn `soll_bis_stichtag` 0 oder `null`. `abgeschlossen` = Monatsende vor dem Stichtag. Ebene ohne Id (`verkaeufer`): alle aktiven Verkäufer plus jede Person mit Soll oder Werten im GJ.
- **`GET /soll-werte`** ohne beide Rechte: 403 mit `details.recht = "auswertung.alle"`. `gj` 2000–2098 (wie der CHECK aus 0010); `ebene` optional als Filter.
- **`GET /einstellungen`:** `werte` steht in jeder Einstellung (bei anderen Typen `null`). `typ` kennt zusätzlich `"auswahl"`.
- **Migration 0010:** In der Skizze §15.11 war `projekt_id` im ersten Zweig von `v_rechnung_zuordnung` mehrdeutig (`p` und `projekt_provision`). Die Spalten sind dort mit `p.` qualifiziert. Inhaltlich gleich.
- **Beispieldaten:** `app.seed_test.auswertung_beispiele_anlegen()` (über `python -m app.seed_test`): Teams „Team Beispiel Nord“ (TVK, TEA) und „Team Beispiel Süd“, Gesamt-Soll 5 000 € und TVK-Soll 3 000 € je Monat im laufenden GJ, Konzern „Beispiel Sonnenschein Holding“ mit zwei Gesellschaften, Bestellungen in diesem und im Vorjahr, Ausgangsrechnungen mit einer Gutschrift.

## Ergänzungen aus Block W, backend (Teil 2, Stand 24.12.2026)

Gebaut: W5 (Forecast, Pipeline, Ampel), W6 (Lead-Quellen), W7 (Verlust), Exporte aus W0, W9 (MCP).

- **`stichtag`** (optional, wie in Teil 1) auch an `forecast`, `pipeline`, `lead-quellen`, `verlustgruende`. Er bestimmt den laufenden Monat, das laufende Geschäftsjahr und ab wann eine Wiedervorlage überfällig ist. `pipeline-ampel` rechnet immer mit heute. Projekte haben keine Historie: Phase und Planwerte sind immer der heutige Stand.
- **Forecast, `gruppe=monat`:** Jedes Projekt steht in genau einer Zeile. Vorrang: Monatszeile (`von`..`bis`), dann `ueberfaellig` (vor dem laufenden Monat), dann `spaeter` (nach `bis`). Liegt `von` **nach** dem laufenden Monat, gehören Projekte mit Vergabemonat dazwischen nicht zur Auswertung: Sie fehlen in den Zeilen **und** in `summe` (Σ Zeilen = `summe` gilt immer). Die drei Sonderzeilen kommen immer, auch mit 0.
  - Nur `von` → `bis` = `von` + 11 Monate. Nur `bis` → `von` = laufender Monat (oder `bis`, wenn das früher ist). Höchstens 120 Monate, Jahre 2000–2099, sonst 422 `validierung`.
- **Forecast, andere Gruppen:** `von`/`bis` sind `null`, wenn nicht gesendet. `gruppe=verkaeufer` hat zusätzlich die Sonderzeile `nicht_zugeordnet` (Projekt ohne Verantwortlichen, nur Altdaten). `ohne_team` und `nicht_zugeordnet` kommen nur, wenn es solche Projekte gibt. Reihenfolge: Kürzel bzw. Teamname, Sonderzeile am Ende. `gruppe=gesamt` ist auch mit `auswertung.eigene` erlaubt (eigene Projekte).
- **Pipeline-Ampel:** Der Parameter heißt weiter `benutzer`. **Abweichung von W0:** Mit nur `auswertung.eigene` und fremdem `benutzer` kommt wie seit Block P die eigene Zeile (200), kein 403. `team_id` ergibt dann 403. Ein Verkäufer ohne sichtbare Projekte behält seine Zeile mit 0.
- **Lead-Quellen:** `ohne_quelle` kommt immer, als letzte Zeile und ohne Schlüssel `quelle`. Eine inaktive Quelle erscheint nur, wenn sie im Zeitraum einen Wert ungleich 0 hat. Umsatz zählt nur, wenn Bestellung bzw. Rechnung, ihr Kunde **und** das Projekt sichtbar sind.
- **Verlust:** `ohne_grund` und `unbekannt` kommen nur, wenn es solche Projekte gibt, immer am Ende und ohne Schlüssel `grund` bzw. `mitbewerber`.
- **Exporte:** `seite`/`pro_seite` gelten nur für `format=json`.
  - csv: Überschrift = Schlüssel (`kunde.name`). xlsx: deutsche Überschriften, `art` als deutscher Text.
  - Objekte haben die Spalten `kuerzel`/`name` bzw. `code`/`bezeichnung`. Ids, `quelle.aktiv` und `lieferant.sichtbar` stehen nicht in der Datei. Es gibt keine Summenzeile.
  - `ist-soll`: Datei der Monatsreihe, bei `ebene` ohne Id die Zeilen je Verkäufer bzw. Team.
  - Text, der mit `=`, `+`, `-` oder `@` beginnt, bekommt ein `'` davor (Formelschutz wie im Lexware-Export).
  - Dateiname: `<gj>` bei einem ganzen Geschäftsjahr, sonst `<von>_<bis>`; Forecast ohne Zeitraum: Stichtag.
  - 422 `zu_viele_zeilen` mit `details: {"zeilen": n, "maximal": 10000}`.
- **MCP:** `ist_soll_lesen(gj?, benutzer_id?)` und `forecast_lesen(gruppe?)` geben die Antwort der API unverändert zurück.

## Ergänzungen aus Block W, backend (Teil 3, Stand 24.12.2026)

Gebaut: W8 (Monatsbericht, vier Endpunkte, Worker-Job, KI-Hinweise, Mail). Block W ist im Backend damit vollständig.

- **Zeitraum im Inhalt:** Alle Teile enden am Monatsende, auch wenn der Bericht später erstellt wird. `gesamt_gj`, `top_kunden` und `top_konzerne` laufen vom 1.7. bis zum Monatsende. **Projekte haben keine Historie:** Forecast, Pipeline, Ampel und die Zuordnung Projekt → Quelle zeigen den Stand beim Erstellen. Überfällig heißt „Wiedervorlage vor dem Monatsende“.
- **Inhalt:** `forecast.naechste_monate` sind die drei Monate nach dem Berichtsmonat (ohne Sonderzeilen), `forecast.je_verkaeufer` dieselben drei Monate. `top_kunden`/`top_konzerne` ohne Sonderzeilen. `verlust` = `{zeitraum, summe, je_grund, je_mitbewerber}`.
- **`inhalt` ist für den Leser gefiltert:** Ohne `preise.ek_sehen` fehlen die Schlüssel aus `EK_SCHLUESSEL` ganz. Die Planmargen (`erwartete_marge*`) in `forecast` und `pipeline` bleiben (Frage 41).
- **`POST /berichte/monatsbericht`:** Der Body darf fehlen. `monat` 2000–2099, sonst 422 `validierung`. `details` bei `bericht_vorhanden`: `{"monat", "bericht_id"}`, bei `bericht_versendet`: `{"bericht_id"}`. `neu_berechnen: true` ohne vorhandenen Bericht legt ihn an (201). Beim Neuberechnen werden `erstellt_am`, `erstellt_von` und die Empfängerliste neu gesetzt.
- **`empfaenger`** kommt nach Kürzel sortiert. Bei `status: "fehler"` steht der Fehlertext des Mail-Adapters in `grund` (höchstens 300 Zeichen). Fehlt ein Recht und die E-Mail, steht das Recht in `grund`. Ausgelassene und fehlgeschlagene Empfänger prüft nur `POST /berichte/{bericht_id}/versenden` neu, der Job nicht.
- **Mail-Adapter nicht eingerichtet:** Der Bericht entsteht trotzdem, alle Empfänger stehen auf `fehler` (kein 503).
- **KI:** `KI_ADAPTER=aus` schaltet die Hinweise ab (`ki_status: "aus"`). Ein nicht eingerichteter oder fehlerhafter KI-Dienst ergibt `"fehler"`. Die Eingabe besteht nur aus einer festen Feldliste: Beträge, Verkäufer-Kürzel, Phasen-Codes, Bezeichnungen der Lead-Quellen und Verlustgründe. Kunden, Konzerne, Mitbewerber, Teams und Personennamen gehen nicht hinaus.
- **Regel „Verlustgrund“ im Testmodus:** Hinweis für jeden Grund mit mindestens drei Verlusten und für den bzw. die Gründe mit den meisten Verlusten.
- **Job:** erstellt nur den Vormonat. Nachholen nach einem Ausfall: siehe nächster Abschnitt.
- **Einzahl (H-W4):** Hinweise und Mail schreiben „1 Lead“, „1 überfällige Wiedervorlage“ und „aus 1 Projekt“.

### Festlegungen des architekt zum Monatsbericht (Stand 25.12.2026) [W-05] [T-06] (§15.13) – gebaut am 25.12.2026

- **Namen:** `bericht.inhalt` speichert `kunde`, `konzern`, `verkaeufer` und `benutzer` ohne `name` (`id` und `kuerzel` bleiben). `GET /berichte/{id}` und die Mail setzen den heutigen Namen ein, `"?"` bei fehlendem Datensatz. Die Antwort behält ihre Form, `version` bleibt 1. Der Job `loeschfristen_entwuerfe` entfernt Namen aus älteren Berichten.
- **`ki_adapter`** in `BerichtKurz` und `Bericht`: Adapter beim Erstellen. Gespeichert in `inhalt.ki_adapter`, in der Antwort aber nicht in `inhalt`. Fehlt er in einem alten Bericht: `"test"` bei `ki_status: "ok"`, sonst `null`. Die Mail kennzeichnet Hinweise aus dem Testmodus.
- **Nachholen:** Der Job läuft vom 1. bis 7. um 06:30. Fehlt der Bericht des Vormonats, erstellt er ihn und versendet einmal. Gibt es ihn schon, tut er nichts. Vom 2. bis 7. nur, wenn der älteste Benutzer vor dem Monatsersten angelegt wurde. Ab dem 8. entsteht der Bericht nur von Hand.
- **Nachversand** (Fehler, Ausgelassene, neue Empfänger) nur über `POST /berichte/{bericht_id}/versenden`.

### Festlegungen des architekt zur Rechnungsmarge (Stand 25.12.2026) [W-02] [W-05] [K-06] [P-10] [R-02] (§15.14) – gebaut am 25.12.2026

- **Vollständiger Bezug:** eine `projekt_id` oder `bestellung_id` mit mindestens einer Ausgangs- **und** einer Eingangsrechnung, beide mit `betrag_netto > 0`, `rechnungsdatum` in `von`–`bis` der ganzen Abfrage und erfülltem Basisfilter W0. **Mit Gegenstück** ist jede Rechnung oder Gutschrift, deren Projekt oder Bestellung vollständig ist. Die Prüfung läuft ohne die Filter `benutzer_id`, `team_id`, `kunde_id`, `konzern_id`, `lieferant_id` und ohne die Beschränkung auf eigene Anteile.
- `marge_rechnung_eur` = Umsatz mit Gegenstück − EK mit Gegenstück. `marge_rechnung_pct` bezieht sich auf den Umsatz mit Gegenstück und ist `null`, wenn dieser Umsatz oder der angerechnete EK der Zeile ≤ 0 ist.
- `marge_rechnung_anzahl_ohne_ek` und `marge_rechnung_anzahl_ohne_umsatz`: verschiedene Ausgangs- bzw. Eingangsrechnungen ohne Gegenstück. Σ Zeilen kann von `summe` abweichen (Provisionsaufteilung).
- `umsatz_rechnung`, `anzahl_rechnungen` und `ek_rechnung` bleiben vollständig. Σ Zeilen = `summe` gilt weiter auch für `marge_rechnung_eur`.
- Export: zwei neue Spalten nach `marge_rechnung_pct`. Sortierung nach den Anzahlen gibt es nicht (422).
- Bericht: neue Berichte tragen die neuen Schlüssel, `version` bleibt 1. In älteren fehlen sie, dort gilt die alte Berechnung.

### Sicherheit und Datenschutz (Ergänzung Block W, backend) [T-02] [T-06] [A-08]

- **Passwort-Raten (Art. 32 DSGVO):** `POST /auth/anmelden` zählt Fehlversuche je normalisiertem Login (getrimmt, klein) und je Client-IP im gleitenden Fenster. Ab `ANMELDUNG_MAX_VERSUCHE` (Standard 5) Fehlversuchen in `ANMELDUNG_SPERRE_MINUTEN` (Standard 15) → **429 `zu_viele_versuche`** mit Kopf `Retry-After` (Sekunden) und `details: {"retry_after": n}`, auch bei richtigem Passwort. Eine erfolgreiche Anmeldung setzt den Login-Zähler zurück. Antwort und Zählung sind für bekannte und unbekannte Logins gleich (kein Hinweis auf Existenz). Client-IP = Verbindungsadresse; `X-Forwarded-For` (rechter Eintrag) nur, wenn die Verbindung von einer Adresse aus `ANMELDUNG_VERTRAUTE_PROXIES` kommt (im Container setzt uvicorn `--proxy-headers` die Adresse schon aus dem Kopf von Caddy). Der Zähler liegt im Speicher und gilt **je API-Prozess**; ein Neustart leert ihn. Keine Datenmodelländerung.
- **Datenschutz durch Voreinstellung (Art. 25 DSGVO):** Migration 0010 setzt den Startwert `angebot_oeffnung_verfolgen` auf `false`, wenn er noch der unbestätigte Startwert `true` aus 0005 ist. Downgrade setzt ihn zurück. Die Oberfläche zeigt die Einstellung wie bisher; wer das Pixel will, schaltet es bewusst ein.

---

# Block Z: Import, Dublettencheck mit Prüfliste, Veranstaltungen [Z-01] [Z-02] [Z-04] [K-02] [K-03] [K-12] [R-01] [R-02] [T-05] [T-06]

Stand 25.12.2026, Entwurf des architekt, noch nicht gebaut. Begründungen in `docs/architektur.md` §16. Migration 0011. Startwerte gelten bis zur Antwort auf die Fragen 55–61. Alle Beispiele sind erfunden.

## Z1. Import [Z-01] (§16.1–§16.4)

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/importe/listen` | Lesen | 200 `[Liste]` |
| POST | `/importe` (multipart) | Schreiben | 200 `ImportBericht` beim Probelauf und beim Fortsetzen, 201 bei neuem Lauf; 409 `import_laeuft`, `quellformat_gemischt`; 413 `datei_zu_gross`; 422 `liste_unbekannt`, `liste_nicht_eingerichtet`, `spalten_unbekannt`, `datei_unlesbar`, `zu_viele_zeilen` |
| GET | `/importe?seite=&pro_seite=` | Lesen | 200 `Seite[ImportLauf]`, neueste zuerst |
| GET | `/importe/{import_id}?status=` | Lesen | 200 `ImportBericht` mit heutigem Stand; 404 |

- **Rechte:** „Lesen“ = `import.ausfuehren` und `firma.lesen_alle`. „Schreiben“ = zusätzlich `firma.anlegen`, `firma.bearbeiten`, `projekt.bearbeiten`. Fehlt eines: 403 `keine_berechtigung` mit `details.recht`.
- **Formular:** `liste` (Code), `datei`, `probelauf` (Standard `true`). Höchstens 20 MB und 5000 Zeilen.
- **Probelauf** speichert nichts, auch keinen Lauf. `id`, `eintrag_id` und die Ids in `angelegt` sind dann `null`. Zum Übernehmen dieselbe Datei mit `probelauf=false` senden.
- **Dieselbe Datei noch einmal** (gleiche Prüfsumme) setzt den vorhandenen Lauf fort: 200, nur offene Zeilen.
- Bekannte Zeilen aus früheren Läufen zählen in `bekannt` und stehen nicht in `zeilen`.
- `liste_nicht_eingerichtet` liefert `details.blaetter`: `[{"name": "Tabelle1", "kopfzeile": ["…"], "zeilen": 120}]`. `kopfzeile` ist die erste nicht leere Zeile.
- `spalten_unbekannt` liefert `details: {"fehlend": ["…"]}`.

```jsonc
// Liste
{"code": "liste1_kunden_projekte", "bezeichnung": "Kunden- und Projektliste", "formate": ["jsonl"], "eingerichtet": true}
// weitere Codes: liste2_uebersicht, liste3_bestellungen, zunächst "formate": [], "eingerichtet": false

// ImportLauf
{"id": 3, "liste": "liste1_kunden_projekte", "dateiname": "beispiel.jsonl", "status": "laeuft"|"fertig"|"fehler",
 "gestartet_am": "…", "beendet_am": "…"|null, "gestartet_von": {"id", "kuerzel", "name"},
 "anzahl": {"gelesen": 51, "bekannt": 0, "uebernommen": 19, "pruefliste": 31, "verworfen": 1}}

// ImportBericht = ImportLauf, dazu
{"probelauf": false,
 "angelegt": {"firma": 8, "projekt": 5, "verlaufseintrag": 19, "aufgabe": 4},
 "zeilen": [{"zeile": 7, "status": "uebernommen"|"pruefliste"|"verworfen",
             "rohdaten": {"firma": "Musterbau GmbH", "…": "…"},
             "punkte": [{"eintrag_id": 12, "art": "dublette_firma", "grund": "name_aehnlich"}],
             "hinweise": ["name_abweichend"],
             "angelegt": [{"tabelle": "firma", "id": 41}]}]}
```

- `status: "fertig"` heißt, dass die Datei durchgelaufen ist. Offene Zeilen stehen in `anzahl.pruefliste`.
- Es gilt: `gelesen` = Summe der vier anderen Zahlen. `angelegt` zählt nur neue Datensätze, keine Zuordnungen zu vorhandenen.
- `rohdaten` enthält ohne `preise.ek_sehen` keine EK-Spalten (Schlüssel fehlt).
- Hinweise: `name_abweichend`, `spalte_nicht_zugeordnet`, `ek_unklar`, `zeile_unlesbar`, `fehler:<code>` (ein Dienst hat die Zeile abgelehnt, dazu gibt es den Punkt `dienst_abgelehnt`).
- Jede Zeile mit `status: "pruefliste"` hat mindestens einen Eintrag in `punkte`.

## Z2. Prüfliste [Z-02] (§16.5)

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/pruefliste?status=offen&art=&import_id=&seite=&pro_seite=` | Lesen | 200 `Seite[PrueflisteEintrag]`, `status=alle` möglich |
| GET | `/pruefliste/{eintrag_id}` | Lesen | 200; 404 |
| POST | `/pruefliste/{eintrag_id}/entscheiden` | Schreiben | 200 `EntscheidungAntwort`; 404; 409 `bereits_entschieden`, `import_laeuft`, `dublette_*` (K-02); 422 `aktion_ungueltig`, `firma_unbekannt`, `projekt_unbekannt`, `benutzer_unbekannt`, `verlustgrund_fehlt`, `validierung` |
| POST | `/pruefliste/{eintrag_id}/oeffnen` | Schreiben | 200 `PrueflisteEintrag`; 409 `nicht_oeffenbar` (nur `verworfen` lässt sich wieder öffnen) |

```jsonc
// PrueflisteEintrag
{"id": 12, "art": "dublette_firma", "grund": "name_aehnlich", "status": "offen",
 "merkmal": {"name": "Musterbau", "uid": null, "firmenbuchnummer": null, "plz": null},
 "kandidaten": [{"id": 41, "name": "Musterbau GmbH", "plz": "4020", "ort": "Linz", "aehnlichkeit": 0.87}],
 "vorschlag": {"phase": "angebot"}|null,
 "aktionen": ["zuordnen", "neu", "verwerfen"],
 "zeilen": [{"import_id": 3, "liste": "liste1_kunden_projekte", "zeile": 8, "rohdaten": {}}], "zeilen_gesamt": 3,
 "entschieden_von": null, "entschieden_am": null, "begruendung": null}

// Entscheidung (Body)
{"aktion": "zuordnen"|"neu"|"wert"|"verwerfen", "firma_id": 41, "projekt_id": null, "benutzer_id": null,
 "name": null, "werte": null, "begruendung": null}

// EntscheidungAntwort
{"eintrag": {}, "verarbeitet": {"uebernommen": 3, "pruefliste": 28, "verworfen": 0}}
```

| `art` | `grund` | Aktionen |
|---|---|---|
| `dublette_firma` | `name_aehnlich`, `name_mehrfach`, `angaben_widersprechen` | `zuordnen` (`firma_id`), `neu` (optional `name`), `verwerfen` |
| `firma_fehlt` | `keine_firma` (je Projektnummer, ohne Nummer je Zeile), `firma_oder_person` | `zuordnen` (`firma_id`; `projekt_id` nur bei Zeilen ohne Projektnummer), `neu` (`name`), `verwerfen` |
| `dublette_projekt` | `firma_nicht_beteiligt` | `zuordnen` (`werte: {"rolle": "elektriker"}`, Liste `projektrolle`, Pflicht), `neu` (CRM-Nummer, alte Nummer wird `fremdreferenz`), `verwerfen` |
| `kuerzel_unbekannt` | `kuerzel_unbekannt` | `zuordnen` (`benutzer_id`), `wert` (`{"kein_mitarbeiter": true}` oder `{"ist_firmenname": true}`) |
| `phase_unklar` | `phase_unklar` | `wert` (`phase`, `verantwortlich_id`, `wiedervorlage_am`, `verlustgrund`, optional `name`, `budgetpreis`), `verwerfen` |
| `wert_unklar` | `betrag_platzhalter` | `wert` (`{"betrag_gilt": false}` = kein Betrag, `true` = stimmt so) |
| `wert_unklar` | `dienst_abgelehnt` | `verwerfen` (die Zeile wird bei jedem Durchgang erneut versucht) |
| `wert_unklar` | `nummer_reserviert` | `neu` (wie bei `dublette_projekt`), `verwerfen` |
| `wert_unklar` | `zeile_geaendert` | `neu`, `verwerfen` |
| `pflichtfeld_fehlt` | `datum_fehlt`, `text_fehlt` | `wert` (`{"datum": "2021-06-15"}` bzw. `{"text": "…"}`), `verwerfen` |

- `aktionen` nennt die erlaubten Aktionen, die Oberfläche richtet sich danach. Andere Aktion: 422 `aktion_ungueltig`.
- `kandidaten` wird beim Lesen neu berechnet (höchstens 10, nur bei Firmen). `zeilen` nennt höchstens 20 wartende Zeilen, `zeilen_gesamt` alle.
- **`werte` ist je `art` streng geprüft.** Unbekannte Schlüssel: 422. Offene Phasen verlangen `verantwortlich_id` und `wiedervorlage_am` (P-08), `verloren` den `verlustgrund` (P-07).
- Nach dem Speichern der Entscheidung laufen alle wartenden Zeilen erneut durch. Kommt dabei ein Fehler, bleibt die Entscheidung gespeichert, und die Zeile wartet weiter. Eine K-02-Dublette bei „neu“ wird **vor** dem Speichern geprüft.
- Eine Entscheidung gilt für alle späteren Läufe und bei Firma und Kürzel für alle Listen.

## Z3. Veranstaltungen [Z-04] [R-02] (§16.6)

| Methode | Pfad | Recht | Antwort / Fehler |
|---|---|---|---|
| GET | `/veranstaltungen?suche=&art=&von=&bis=&seite=&pro_seite=` | angemeldet | 200 `Seite[VeranstaltungKurz]`, neueste zuerst; `von`/`bis` = Veranstaltungen, die in den Zeitraum fallen |
| POST | `/veranstaltungen` | `firma.bearbeiten` | 201 `Veranstaltung`; 422 `auswahlwert_unbekannt`, `zeitraum_ungueltig` |
| GET | `/veranstaltungen/{veranstaltung_id}` | angemeldet | 200 `Veranstaltung`; 404 |
| PATCH | `/veranstaltungen/{veranstaltung_id}` | `firma.bearbeiten` | 200; 404; 422 |
| DELETE | `/veranstaltungen/{veranstaltung_id}` | `firma.bearbeiten` | 204; 404; 409 `veranstaltung_in_verwendung` (ohne Details) |
| POST | `/veranstaltungen/{veranstaltung_id}/teilnehmer` | `firma.bearbeiten` | 201 `Teilnehmer`; 404 (Person oder Firma nicht sichtbar); 409 `teilnehmer_vorhanden`; 422 `teilnehmer_ungueltig`, `person_nicht_bei_firma`, `benutzer_unbekannt` |
| PATCH | `/veranstaltungen/{veranstaltung_id}/teilnehmer/{teilnehmer_id}` | `firma.bearbeiten` | 200; 404; nur `status` und `notiz` |
| DELETE | `/veranstaltungen/{veranstaltung_id}/teilnehmer/{teilnehmer_id}` | `firma.bearbeiten` | 204; 404 |

```jsonc
// VeranstaltungNeu (Änderung: dieselben Felder optional)
{"name": "Beispielmesse", "art": "messe", "von": "2027-03-10", "bis": "2027-03-12"|null, "ort": "Wels"|null, "notiz": null}
// VeranstaltungKurz
{"id": 2, "name": "Beispielmesse", "art": {"code": "messe", "bezeichnung": "Messe"}, "von": "2027-03-10", "bis": "2027-03-12", "ort": "Wels"}
// Veranstaltung = VeranstaltungKurz, dazu
{"notiz": null, "teilnehmer": [], "teilnehmer_ausgeblendet": false, "erstellt_am": "…", "geaendert_am": "…"}
// TeilnehmerNeu: genau eine Form
{"person_id": 8, "firma_id": 5|null} | {"firma_id": 5} | {"benutzer_id": 3}   // dazu optional "status", "notiz"
// Teilnehmer
{"id": 11, "person": {"id", "name"}|null, "firma": {"id", "name"}|null, "benutzer": {"id", "kuerzel", "name"}|null,
 "status": "eingeladen"|"zugesagt"|"teilgenommen"|"abgesagt", "notiz": null}
```

- Bei `person_id` mit `firma_id` muss die Person dort beschäftigt sein oder gewesen sein.
- [R-02] Ein Teilnehmer erscheint nur, wenn Person und Firma sichtbar sind, soweit angegeben. Mitarbeiter erscheinen immer. Ein ausgeblendeter Teilnehmer ergibt bei PATCH und DELETE 404. `teilnehmer_vorhanden` nennt keine Details.
- `teilnehmer_ausgeblendet` ist nur ja/nein, keine Anzahl.

## Z4. Leads und Projekte mit Veranstaltung [Z-04] [K-12]

- `LeadNeu`, `LeadAenderung`: neu `veranstaltung_id` (optional). `LeadAusgabe`: neu `veranstaltung: {"id", "name"}|null`.
- `POST /leads` mit `veranstaltung_id` setzt `kanal: "veranstaltung"`, sonst wie bisher `manuell`. `PATCH` ändert den Kanal nicht. `quelle` bleibt Pflicht.
- `ProjektNeu`, `ProjektLeadNeu`, `ProjektAenderung`: neu `veranstaltung_id` (optional). `ProjektAusgabe`: neu `veranstaltung`.
- Die Lead-Umwandlung übernimmt die Veranstaltung ins Projekt, wenn das Projekt keine eigene nennt. Das gilt auch, wenn die Firma erst freigegeben wird.
- `GET /leads` und `GET /projekte`: neuer Filter `veranstaltung_id`, unbekannte Id ergibt eine leere Liste.
- Unbekannte Veranstaltung beim Schreiben: 422 `veranstaltung_unbekannt`.

## Z5. DSGVO [T-06] (§16.7)

- `freitext_treffer` nennt zusätzlich `import_zeile` (`rohdaten`), `pruefliste_eintrag` (`entscheidung`, `begruendung`) und `veranstaltung` (`notiz`), alle schwärzbar.
- **Korrektur:** `angebote_als_ansprechpartner` und `projekte_als_ansprechpartner` in der Auskunft, die Suche nach `angenommen_name` und die Löschfrist `person_ohne_beziehung` finden Ansprechpartner über `beschaeftigung`. Bisher wurde die Person-Id mit der Beschäftigungs-Id verglichen. Die Form der Antwort ändert sich nicht.

## Z6. Überholte Zeilen

- „Leads“ (Block K, Scheibe C): „`kanal manuell`“ gilt nur ohne `veranstaltung_id`.
- `PUT /veranstaltungen/{id}/teilnehmer` aus der Architektur-Übersicht wird nicht gebaut.

## Z7. Neue Fehlercodes (Block Z)

| Code | Status | Wann |
|---|---|---|
| `import_laeuft` | 409 | ein anderer Import oder eine Entscheidung läuft gerade |
| `quellformat_gemischt` | 409 | die Liste wurde schon aus einem anderen Dateiformat importiert |
| `liste_unbekannt` | 422 | Listencode gibt es nicht |
| `liste_nicht_eingerichtet` | 422 | für diese Liste oder dieses Format gibt es noch keinen Spaltenplan |
| `spalten_unbekannt` | 422 | erwartete Spalten fehlen |
| `datei_unlesbar` | 422 | keine gültige Datei des Formats |
| `zu_viele_zeilen` | 422 | mehr als 5000 Zeilen (Code besteht seit Block W) |
| `bereits_entschieden` | 409 | der Eintrag ist nicht mehr offen |
| `nicht_oeffenbar` | 409 | der Eintrag ist nicht `verworfen` |
| `aktion_ungueltig` | 422 | Aktion passt nicht zur Art des Eintrags |
| `veranstaltung_in_verwendung` | 409 | Teilnehmer, Leads oder Projekte hängen daran |
| `veranstaltung_unbekannt` | 422 | Veranstaltung gibt es nicht |
| `teilnehmer_vorhanden` | 409 | schon eingetragen |
| `teilnehmer_ungueltig` | 422 | nicht genau eine der drei Formen |
| `person_nicht_bei_firma` | 422 | Person war nie bei dieser Firma beschäftigt |

Keine neuen Benachrichtigungen, keine MCP-Werkzeuge.
