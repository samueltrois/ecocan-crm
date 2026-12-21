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
