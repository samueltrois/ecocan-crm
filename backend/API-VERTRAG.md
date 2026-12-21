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
- Andere Freigabetypen (`person_anlage`, `mindestmarge`, …) lassen sich ablehnen; Freigeben folgt mit
  K-21/A-03 (bis dahin 422 `freigabetyp_nicht_unterstuetzt`).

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
 "quelle": "manuell"|"mcp"|"import"|…, "email_nachricht_id": null, "anruf_id": null,
 "erfasst_von": {"id": 2, "kuerzel": "TVK", "name": "…"}, "erstellt_am": "…", "geaendert_am": "…"}
```

`quelle` ist `mcp` bei Anmeldung mit MCP-Token, sonst `manuell`. Änderungen stehen im Änderungsprotokoll.

## Heute anrufen [K-09]

| Methode | Pfad | Recht | Antwort |
|---|---|---|---|
| GET | `/heute-anrufen?benutzer=&seite=&pro_seite=` | angemeldet, R-02 | 200 `Seite[HeuteAnrufenEintrag]` (pro_seite Standard 100, max. 500) |

- Fällig = Firma aktiv und `naechster_kontakt <= heute` (Datum der Datenbank, Sicht `v_heute_anrufen`).
- Sortierung: Status nach `auswahlwert.sortierung` (Angebot, Chance, Interesse, Kontakt halten, derzeit
  kein Bedarf), dann `naechster_kontakt` aufsteigend (am längsten fällig zuerst), dann Name.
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
