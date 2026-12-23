# Abnahme Block R (R-01 bis R-03, T-06 Teile 1–3)

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md` und `PLAN.md` (T-06), Stand 23.12.2026.
Für Details zusätzlich: `docs/architektur.md` §14 (mit §14.7 Querschnittsprüfung und §14.13 Entscheidungen) und
`backend/API-VERTRAG.md`, Abschnitt „# Block R“ mit allen Ergänzungen (Teil 1–3, §14.13, Umsetzung §14.13). Keine Entscheidung
schwächt den Wortlaut ab.

Wortlaut der geprüften Anforderungen:

| Kennung | Wortlaut | Prio |
|---|---|---|
| R-01 | Rechte je Person, Rollenvorlagen: Geschäftsführung, Verkauf, Innendienst/Technik, externe Akquise | 1 |
| R-02 | Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten. | 1 |
| R-03 | Neue Felder und Auswahlwerte darf nur eine eigene Berechtigung anlegen. Wer sie bekommt, ist offen. | 1 |
| T-06 | DSGVO: tägliches Backup (Skript), Änderungsprotokoll (wer hat was wann geändert), Löschfristen, Auskunft und Löschung je Person auf Knopfdruck | – |

**Gelesen außerhalb von Vertrag und Anforderungen.** Nur zum Auslösen und Beobachten:
- `backend/app/worker/jobs.py`: Name und Signatur `loeschfristen_entwuerfe()` (der Job wird im Test direkt aufgerufen).
- `backend/tests/conftest.py`, `backend/tests/hilfen.py` (`feld_anlegen`), `backend/app/seed_test.py` (Vorlagen der Testnutzer),
  `backend/mcp_server/server.py` (Liste der Werkzeuge mit `readOnlyHint`, nur Namen und Parameter).
- `backend/tests/test_r02_luecken_block_r.py` und `test_r02_benachrichtigungen.py`: nur, wie Touren, Aufgaben und
  Benachrichtigungen per SQL angelegt werden (Spaltennamen); die Erwartungen stammen aus §14.13.
- Spalten und CHECKs der Tabellen (`information_schema`, `pg_constraint`), um Anrufe, E-Mails, Mailing-Empfänger, Freigaben,
  Ausschreibung, Förderung, Benachrichtigungen und Aufgaben per SQL anzulegen (wie Telefonanlage, Outlook, Worker es täten).
- Sondenläufe (vorübergehende Datei, wieder gelöscht): Sichtbarkeit einer selbst angelegten Person (H-R1), Bestätigen eines
  eigenen Entwurfs nach Rechteentzug (B-R1), Zählung der Querschnitt-Aufrufe und Selbstprüfung der Querschnittsprüfung mit vollen
  Rechten (358 Funde aller Arten: Merkmal, Lieferant, EK-Schlüssel, EK-Wert, Datei; also greifen alle Regeln).

Die Fachlogik unter `backend/app` (Router, Dienste, Migrationen 0008/0009) und die Entwicklertests wurden nicht gelesen.

**Rahmen der Tests**
- Ort: `backend/tests/abnahme/`, nur erfundene Daten, jeder Testname enthält die Kennung.
- Ausführung: `cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests/abnahme -q`.
- Die Querschnittsprüfung liegt (anders als in §14.7 genannt, `tests/test_r02_querschnitt.py`) bei den übrigen Abnahmetests unter
  `backend/tests/abnahme/test_abnahme_r02_querschnitt.py`, weil sie unabhängig vom backend gebaut ist.

Abkürzungen der Testdateien:
- `r` = `test_abnahme_r01_r03_rechte_felder.py` (13 Tests)
- `t` = `test_abnahme_t06_protokoll_dsgvo.py` (7 Tests + 1 strict xfail B-R2)
- `q` = `test_abnahme_r02_querschnitt.py` (4 Tests + 1 strict xfail B-R1)
- nachgezogen: `test_abnahme_p08_p14_ablauf.py` (P-10), `test_abnahme_a06_a08_prio23.py` (A-03/R-02)

## Ergebnis je Kennung

| Kennung | Gesamt | Bemerkung |
|---|---|---|
| R-01 | API grün, Prüfschritt Frontend offen | Vier Vorlagen mit den Namen aus dem Wortlaut, Rechte je Person in beide Richtungen wirksam, überflüssige Abweichungen bereinigt, Vorlagenwechsel behält Entzug, Token-Widerruf. Letzter Admin: alle Wege 409 (API) bzw. abgelehnt (Datenbank), Wettlauf genau einer scheitert |
| R-02 | **grün mit einem Befund (B-R1, niedrig)** | Beide Rechte in allen vier Vorlagen, je Person einzeln abschaltbar. Querschnitt über 187 GET-Aufrufe aus `app.openapi()` (125 × 200), lesende POST/Downloads, alle 11 lesenden MCP-Werkzeuge: kein Merkmal von F, kein EK-Schlüssel, Lieferant nur in der Form aus E3; einzige Ausnahme B-R1 (eigener Entwurf) |
| R-03 | API grün, Prüfschritt Frontend offen | `felder.verwalten` in keiner Vorlage, ohne das Recht 403 an allen sechs Schreibwegen (auch GF und Admin), Vorschlag ist kein Wert und nur mit dem Recht freizugeben; unbekannter Schlüssel an allen 17 Schreib-Endpunkten der sieben Objekte 422 und in allen sieben Tabellen per SQL abgelehnt |
| T-06 | **API grün mit einem Befund (B-R2, mittel)** | Protokoll „wer, was, wann“ mit allen Filtern, unveränderlich; Kanal `api`; Auskunft mit allen Bereichen und Vorgang; Anonymisieren: kein Originalwert mehr in irgendeiner Tabelle (Suche über alle Tabellen der Datenbank) – **außer** in Benachrichtigungen, die über den echten Weg „Ansprechpartner-Vorschlag“ entstehen (B-R2); Löschfrist leer löscht nichts |

## Kriterien und Tests

| Kennung | Kriterium (aus dem Wortlaut) | Test | Ergebnis | Bemerkung |
|---|---|---|---|---|
| R-01 | **Rollenvorlagen GF, Verkauf, Innendienst/Technik, externe Akquise:** genau vier mit diesen Bezeichnungen, vier verschiedene Rechtelisten, nur lesend (POST/PUT/PATCH/DELETE 404/405). Testpersonen: wirksame Rechte = Vorlage, `rechte_detail` vollständig (alle Rechte aus `GET /rechte`) mit `vorlage`/`abweichung`/`wirksam` stimmig | r `test_abnahme_r01_vier_rollenvorlagen_mit_namen_aus_dem_wortlaut` | grün | Frage 8/38 (Zuordnung) offen |
| R-01 | **Rechte je Person:** externe Akquise bekommt `firma.bearbeiten` zusätzlich (PATCH Firma 403 → 200), Verkauf verliert es (200 → 403); zweite Person derselben Vorlage unberührt; `rechte_detail` zeigt beide Abweichungen; leere Liste = Vorlage | r `test_abnahme_r01_abweichung_je_person_wirkt_in_beide_richtungen` | grün | |
| R-01 | **Nur echte Abweichungen:** überflüssige verworfen mit Hinweis `abweichung_ueberfluessig:<code>`; `recht_unbekannt`, `recht_doppelt` 422. Vorlagenwechsel Verkauf → Innendienst: Entzug `preise.ek_sehen` bleibt (Faktoren weiter 403), `import.ausfuehren` bereinigt (`abweichungen_bereinigt:`). Filter `hat_login`; ohne `benutzer.verwalten` 403 | r `test_abnahme_r01_ueberfluessige_abweichungen_und_vorlagenwechsel` | grün | |
| R-01 | **Zugänge:** Deaktivieren widerruft API-Token (401), Reaktivieren belebt ihn nicht; Admin setzt Passwort → MCP-Token 401; `POST /auth/passwort`: altes falsch 422 `passwort_falsch`, zu kurz 422, sonst 204, laufende Sitzung bleibt | r `test_abnahme_r01_deaktivieren_und_passwort_widerrufen_alle_token` | grün | |
| R-01 | **Letzter Admin, vier Wege (API):** Login entfernen, Vorlage ohne Recht, Recht entziehen und Zusatz weglassen je 409 `letzter_admin` mit `details.grund` und `benutzer_id`, auch an sich selbst; Deaktivieren durch sich selbst 409 `selbst_deaktivieren` (greift zuerst). Nichts geändert. Mit zwei Admins geht Vorlagenwechsel bzw. Entzug | r `test_abnahme_r01_letzter_admin_alle_vier_wege_409` | grün | H-R2 |
| R-01 | **Datenbank sichert jeden Weg:** direkte SQL-Änderungen am letzten Admin (aktiv, Passwort, Vorlage, Entzug, Recht aus der Vorlage löschen) scheitern beim COMMIT mit `letzter_admin` | r `test_abnahme_r01_letzter_admin_datenbank_sichert_jeden_weg` | grün | |
| R-01 | **Wettlauf:** zwei Verbindungen entziehen sich gleichzeitig (Barriere) gegenseitig das Recht → genau eine scheitert, danach genau ein Admin | r `test_abnahme_r01_letzter_admin_gleichzeitiger_entzug_genau_einer_scheitert` | grün | |
| R-02 | **„Vorerst sehen alle alles“, je Person abschaltbar:** beide Rechte in allen vier Vorlagen; alle vier Testpersonen sehen fremde Firma und Faktoren. Nur TEA abgeschaltet: fremde Firma 404, eigene 200, Liste nur eigene, Faktoren 403; TVK unberührt; Rechte einzeln wieder einschaltbar | r `test_abnahme_r02_beide_rechte_in_allen_vorlagen_und_je_person_abschaltbar` | grün | |
| R-02 | **Querschnitt §14.7, alle GET-Pfade:** Pfad- und Pflicht-Query-Parameter aus `app.openapi()` (unbekannter Name = Fund), je Parameter Fremd- und eigener Datensatz, Listen mit `pro_seite` = Maximum des Endpunkts, ohne Filter und mit `firma_id`/`projekt_id` von F sowie `suche`/`text` = Merkmal. 187 Aufrufe (125 × 200, 39 × 404, 21 × 403, 2 × 422 ausdrücklich erwartet; jedes andere 422 ist ein Fund, weil der Aufruf nichts prüft). Kein `R02FREMD` (Ausnahmen: Dublettenprüfung Name/PLZ/Ort ohne `id`, Anruferkennung Name ohne `id`), `R02LIEF` nur als `name` unter `lieferant` mit Schlüsseln ⊆ `{id, name, sichtbar, ist_lieferant}` oder in `/lieferanten` mit genau `{id, name, ort}`, kein Schlüssel `^ek_`/`marge`/`faktor`/`materialmarge`/`lieferantenrechnungen`/`anzahl_ohne_ek`/`gruende`/`unter_mindestmarge` (auch nicht mit `null`; Planwerte nur in Projekt-Objekten, `ek_sichtbar` nur bool), kein EK-Wert im Text (mit Zifferngrenzen), kein Merkmal auch in 403/404. 39 Aufrufe müssen 200 liefern. Gezielt: Tour E/F/G (E4), Aufgaben (E6), Benachrichtigungen (E5, Liste, `gesamt`, `anzahl`, `gelesen` 404), Nachkalkulation (E1) | q `test_abnahme_r02_querschnitt_alle_get_pfade_aus_openapi` | grün bis auf B-R1 | B-R1 als bekannter Fund |
| R-02 | **Zweiter Durchlauf** mit zusätzlich `protokoll.lesen`, `dsgvo.ausfuehren`, `mailing.versenden`: Protokoll-Reiter (Firma, Bestellung, Angebot von E), Auskunft der eigenen Person, Mailing und Empfängervorschau (Person von F ist Empfängerin, Vorschau enthält die Person von E), DSGVO-Vorgänge ohne Fund; Reiter nicht leer; Reiter und Auskunft von F 404. 187 Aufrufe (133 × 200, 43 × 404, 9 × 403, 2 × 422) | q `test_abnahme_r02_querschnitt_erweiterte_rechte_protokoll_auskunft_mailing` | grün bis auf B-R1 | |
| R-02 | **Lesende POST und Downloads:** Tourvorschlag mit F 404, mit E/G 200 ohne Fund; Export des Angebots von E ohne EK-Wert und ohne EK-/Marge-/Faktor-Spalte, Export von F 404; Referenzliste als xlsx (Zellen gelesen) ohne Fund; Dokument-Download von F und L 404, von E 200 | q `test_abnahme_r02_querschnitt_lesende_post_und_downloads` | grün | |
| R-02, T-08 | **Alle lesenden MCP-Werkzeuge** (`readOnlyHint`, vom laufenden Server gelistet; ein Werkzeug ohne Testaufruf = Fehler): 11 Werkzeuge mit Fremd- und eigenen Ids, Token der Prüferin; kein Fund, eigene Datensätze lesbar | q `test_abnahme_r02_t08_querschnitt_alle_lesenden_mcp_werkzeuge` | grün | |
| R-02 | **B-R1:** eigener Entwurf nach Rechteentzug ohne Name der nicht sichtbaren Firma | q `test_abnahme_r02_befund_br1_eigener_entwurf_ohne_nicht_sichtbare_firma` | **strict xfail** | Befund B-R1 |
| R-03 | **Eigene Berechtigung:** `felder.verwalten` in keiner Vorlage (DB), `GET /rechte/inhaber` leer. Ohne das Recht 403 (`details.recht`) auf `POST /felddefinitionen`, `POST /auswahllisten`, `POST …/werte`, `PATCH …/werte/{id}`, `PATCH /auswahllisten/{liste}`, `PUT …/reihenfolge` für ADM, TGF, TVK, TID, TEA; nichts angelegt. Vorschlag (`…/vorschlaege`) legt keinen Wert an, Freigabe ohne das Recht 403/404 (auch GF). **„Wer sie bekommt, ist offen“:** Admin vergibt es an TID → Freigabe, Feld, Liste, Wert, Umbenennen gehen; MCP-Token 403 `mcp_nur_ueber_entwurf` | r `test_abnahme_r03_felder_verwalten_in_keiner_vorlage_und_ohne_recht_403` | grün | Frage 4/17 offen |
| R-03 | **Kein Feld ohne Definition, alle sieben Objekte:** unbekannter Schlüssel an allen 17 Endpunkten (Firma POST/PATCH/Vorschlag, Person POST/PATCH, Beschäftigung in `POST /personen`, `POST …/beschaeftigungen`, PATCH, Firmenwechsel, Projekt, Angebot, Bestellung, Lead je POST/PATCH) 422 `zusatzfeld_unbekannt` mit `details.feld`; direktes SQL-UPDATE in allen sieben Tabellen abgelehnt, Wert bleibt `{}`. Mit Definition: PATCH führt zusammen, `null` entfernt, Typ (`"drei"`, `true` für Zahl) 422 | r `test_abnahme_r03_unbekannter_zusatzfeld_schluessel_an_allen_sieben_objekten_abgelehnt` | grün | |
| R-03, R-02 | **Feldregeln:** Codes `ek_`, `marge`, `materialmarge`, `faktor`, Spaltenname `name` → 422 `feldcode_reserviert`, in der DB per CHECK; `liste_vorhanden`, `feld_vorhanden`; Auswahl-Code unbekannt, ungültiges Datum, Datum vor 1900, falscher Typ je 422; Kern unveränderlich (API, DB `feld_unveraenderlich`); Löschen mit Wert 409 `feld_in_verwendung` (`anzahl` 1); Pflicht im Formular-Weg 422 `zusatzfeld_pflicht`; deaktiviertes Feld: Wert bleibt in `zusatzfelder_inaktiv`, neuer Wert 422, Reaktivieren bringt ihn zurück | r `test_abnahme_r03_felder_typen_pflicht_unveraenderlich_reserviert` | grün | |
| R-03 | **Auswahllisten:** Systemwert nicht deaktivierbar (409), Umbenennen sichtbar in der Firmenliste; Reihenfolge `kundenstatus`/`projektphase` 409 `reihenfolge_fest`, freie Liste änderbar; Code unveränderlich (DB); kein DELETE (405); deaktivierter Wert bleibt am Datensatz, `anzahl_verwendet` 1, neu wählen 422 | r `test_abnahme_r03_auswahllisten_verwalten_regeln` | grün | |
| T-06, R-01 | **Kanal `api`:** Änderung mit API-Token → Protokolleintrag `kanal = api`, Benutzer = Token-Inhaber, `geaenderte_felder = [ort]` | r `test_abnahme_t06_r01_aenderung_mit_api_token_kanal_api_im_protokoll` | grün | |
| T-06, R-01 | **Wer hat was wann geändert:** ohne `protokoll.lesen` 403 (TVK, TID, TEA); Reiter Firma neueste zuerst, Benutzer, `geaenderte_felder`, alt/neu, Zeitpunkt, Kanal; Filter Tabelle, Datensatz, Benutzer, Aktion, Kanal, Zeitraum, Seitenblättern; ungültige Parameter 422; UPDATE und DELETE am Protokoll ohne DSGVO-Kontext abgelehnt (`protokoll_unveraenderlich`) | t `test_abnahme_t06_protokoll_wer_was_wann_mit_filtern` | grün | |
| T-06 | **Unterdaten:** Reiter Angebot enthält Positionen, Reiter Bestellung enthält Lieferungen | t `test_abnahme_t06_protokoll_unterdaten_angebot_und_bestellung` | grün | |
| T-06, R-02, R-01 | **Protokoll ohne `preise.ek_sehen`:** kein EK-Wert (Bestellung, Position, Faktor, Eingangsrechnung), keine Schlüssel `ek_*`/`faktor*`, keine Einträge `aufschlagsfaktor`, `projekt_faktor`, Eingangsrechnung; `gesamt` stimmt; ohne `benutzer.verwalten` keine Benutzer-/Rechte-Einträge; `/protokoll/tabellen` ebenso. Gegenprobe GF. Ohne `firma.lesen_alle`: Gesamtliste und Tabellen 403 (`details.recht`), Reiter fremd 404, eigen 200 | t `test_abnahme_t06_r02_protokoll_ohne_ek_recht_und_ohne_alle_kunden` | grün | schließt H-B2 |
| T-06, R-01, R-02 | **Auskunft auf Knopfdruck:** ohne `dsgvo.ausfuehren` 403 (Auskunft, Vorschau, Vorgänge, Löschregeln). Auskunft enthält Stammdaten, Zusatzfeld, Beschäftigung, Verlauf, Aufgabe, beide E-Mails, beide Anrufe (erkannt und per Durchwahl), Mailing, Freigabe, Lead als Tippgeber, Protokoll, Backup-Hinweis, `vollstaendig`; je Abruf genau ein Vorgang; Download als Anhang. Person einer nicht sichtbaren Firma 404 | t `test_abnahme_t06_dsgvo_auskunft_alle_bereiche_und_vorgang` | grün | H-R1 |
| T-06 | **Löschung je Person (Anonymisieren):** Vorschau mit Freitext-Treffern (auch Rufnummer in anderer Schreibweise); Bestätigung falsch 422. Danach steht **in keiner Tabelle der Datenbank** mehr Nachname, Vorname, E-Mail-Adresse, Mobilnummer oder Durchwahl (Suche `row::text ILIKE` über alle Tabellen, auch `aenderungsprotokoll` und Vorgangs-Notiz); im ausgewählten Freitext auch die Schreibweise „0664 / 987 65 43“ nicht mehr (Ziffern verglichen). Einzige zugelassene Stelle: der bewusst nicht ausgewählte Verlaufseintrag und dessen eigene Protokolleinträge. Person „Gelöschte Person“, Funktion bleibt, Anruf-Zuordnung bleibt, E-Mail-Betreff bleibt (Frage 44), Mailing-Status bleibt. Zweiter Aufruf und Vorschau 409 | t `test_abnahme_t06_dsgvo_anonymisieren_kein_originalwert_mehr_auffindbar` | grün | |
| T-06, T-08, R-02 | MCP-Token: Auskunft, Vorschau, Anonymisieren 403 `mcp_nur_ueber_entwurf`; ohne Recht 403; ohne `firma.lesen_alle` 404, Person unverändert | t `test_abnahme_t06_dsgvo_rechte_mcp_und_ohne_firma_lesen_alle` | grün | |
| T-06 | **B-R2:** Name der Person in Benachrichtigungen, die der echte Weg erzeugt (Entwurf `person_vorschlag` → Freigabe → Benachrichtigung an alle mit `person.freigeben` → Freigabe → Person), nach dem Anonymisieren mit allen schwärzbaren Freitext-Treffern nirgends mehr | t `test_abnahme_t06_befund_br2_benachrichtigung_mit_namen_wird_geschwaerzt` | **strict xfail** | Befund B-R2; Vorbedingungen als `RuntimeError` (nicht vom xfail verdeckt) |
| T-06 | **Löschfristen:** Startwerte leer und inaktiv; Job mit 10 Jahre alten Anrufen, E-Mails, verworfenem Lead löscht **nichts**, kein Vorgang. `aktiv` ohne Frist 422; Frist ohne `aktiv` wirkt nicht; aktiv mit Frist löscht nur Anrufe (Sammeleintrag), andere Regeln unberührt; unbekanntes Objekt 404 | t `test_abnahme_t06_loeschfrist_leer_loescht_nichts` | grün | Frage 7 offen |
| P-10, R-02 | Nachgezogen (§14.13 E1): ohne `preise.ek_sehen` fehlen `lieferantenrechnungen`, `materialmarge`, `materialmarge_anteil` (statt `null`), `ek_sichtbar` false; `"6000"` und neu `"4000.0"` nicht im Text. Positivtest mit Recht unverändert | `test_abnahme_p08_p14_ablauf.py::test_abnahme_p10_r02_ohne_ek_recht_keine_lieferantenrechnungen` | grün | strenger als vorher |
| A-03, R-02 | Nachgezogen (§14.13 E2): `anzahl_ohne_ek` in `EK_SCHLUESSEL` (Kommentar H-A4 gestrichen) | `test_abnahme_a06_a08_prio23.py` (R-02-Test Block A) | grün | H-A4 erledigt |

**Prüfpunkte:** 28 Kriterienzeilen (26 neue Tests, 2 nachgezogene): 26 grün, 2 strict xfail (B-R1, B-R2).

## Befunde

**B-R1 – R-02, eigener Entwurf nennt eine nicht (mehr) sichtbare Firma (niedrig).**
- Ablauf: Die Prüferin legt einen Entwurf (`POST /entwuerfe`, K-21/T-08) mit Firma F an, solange sie alle Kunden sieht. Danach
  wird ihr `firma.lesen_alle` entzogen.
- `GET /entwuerfe` und `GET /entwuerfe/{id}` liefern weiter `erkannte_firma: {"id", "name": "R02FREMD …"}`, die
  `zusammenfassung` („Firma: R02FREMD …“) und `aktionen[].beschreibung` mit dem Firmennamen.
- Schreiben ist gesperrt: `POST /entwuerfe/{id}/bestaetigen` ergibt 404 (geprüft). Es geht nur um die Anzeige; der Entwurf läuft
  nach `ablauf_am` ab.
- Maßstab: §14.7 (kein Merkmal in einer 200-Antwort, keine Ausnahme für Entwürfe) und sinngemäß §14.13 E6 (Verknüpfung auf
  Nicht-Sichtbares wird `null`).
- Vorschlag (backend, ggf. architekt): `erkannte_firma` wie bei Aufgaben `null`, wenn die Firma nicht sichtbar ist; die
  gespeicherte `zusammenfassung`/`beschreibung` beim Lesen neutralisieren oder den Entwurf ausblenden. Alternativ eine
  ausdrückliche Ausnahme in §14.7 (eigener, kurzlebiger Entwurf) – Entscheidung architekt.
- Beleg: `test_abnahme_r02_befund_br1_eigener_entwurf_ohne_nicht_sichtbare_firma` (strict xfail) und die sechs Einträge in
  `BEKANNT` der Querschnittsprüfung. Nach der Behebung schlagen beide an (XPASS bzw. „bekannt, nicht mehr aufgetreten“); dann
  Markierung und Einträge entfernen.

**B-R2 – T-06, Benachrichtigungen behalten den Namen nach dem Anonymisieren (mittel).**
- Ablauf (echter Weg, keine SQL-Abkürzung): Verkauf schlägt per Entwurf einen Ansprechpartner vor (`person_vorschlag`,
  K-21/T-08). Daraus entstehen die Freigabe `person_anlage` und je eine Benachrichtigung an alle mit `person.freigeben`; ihr
  `text` nennt den Namen. Der Innendienst gibt frei, die Person entsteht. Danach anonymisiert die GF die Person und wählt alle
  schwärzbaren Freitext-Treffer der Vorschau aus.
- Ergebnis: Person, Beschäftigung, Freigabe, Entwurf und Protokoll sind geschwärzt, aber **4 Zeilen in `benachrichtigung`**
  enthalten den Nachnamen weiter. Die Vorschau bietet sie nicht als Treffer an.
- Maßstab: T-06 „Löschung je Person auf Knopfdruck“ und §14.11 („kein ursprünglicher Name … mehr“). Ausgenommen sind dort nur
  Belege mit Aufbewahrungspflicht (Frage 44); Benachrichtigungen sind keine Belege. Der Vertrag (Teil 3) nennt das als
  „bekannten Rest“ mit Frage an den orchestrator; eine Entscheidung dazu gibt es nicht.
- Folge: Nach einer Löschung nach DSGVO steht der Name noch in der Glocke anderer Personen (und in deren Liste „alle“).
- Vorschlag: `benachrichtigung.text`/`titel` beim Anonymisieren nach Name, Adresse und Nummer durchsuchen und schwärzen (wie die
  Freitexte, ggf. ohne Auswahl), oder Benachrichtigungen mit Bezug auf die Freigaben der Person mitschwärzen; dazu in die Vorschau
  aufnehmen.
- Beleg: `test_abnahme_t06_befund_br2_benachrichtigung_mit_namen_wird_geschwaerzt` (strict xfail). Nach der Behebung XPASS, dann
  Markierung entfernen.

## Hinweise (kein Befund gegen eine Anforderung)

- **H-R1 (R-02, Person der eigenen Anlage):** Ohne `firma.lesen_alle` sieht eine Person die von ihr selbst angelegte Person
  (Name, Mobil, Notiz) weiter, auch wenn deren einzige Firma nicht sichtbar ist; die Beschäftigungen fehlen. Die Daten hat sie
  selbst eingegeben, es wird nichts Neues sichtbar. Der Vertrag definiert die Sichtbarkeit von Personen nicht genau. Die Tests zu
  „Person einer nicht sichtbaren Firma 404“ nutzen deshalb eine Prüferin, die die Person nicht angelegt hat. Bitte im Vertrag
  festhalten (architekt).
- **H-R2 (R-01, Weg „Deaktivieren“):** Über die API erreicht man den Grund `deaktivieren` nur im Wettlauf (zwei Admins
  deaktivieren sich gleichzeitig gegenseitig; an sich selbst greift `selbst_deaktivieren` zuerst). Diesen Fall fängt der
  verzögerte Trigger; die Datenbank-Sicherung für diesen Weg ist geprüft (grün), der Wettlauf über den Entzug ebenfalls.
- **H-R3 (R-02, Freigaben `person_anlage` ohne `firma.lesen_alle`):** Nach §14.13 E5 ist eine Freigabe sichtbar, wer
  `erforderliches_recht` hat; die Firma wird nur bei Bezug `angebot` geprüft. Eine Person mit `person.freigeben` ohne
  `firma.lesen_alle` sähe also einen Personen-Vorschlag bei einer fremden Firma. Die Querschnittsprüfung gibt `person.freigeben`
  nicht (§14.7 sieht es nicht vor); die Kombination hat heute keine Vorlage. Zur Entscheidung an den architekt.
- **H-R4 (T-06, `angebot.angenommen_name`):** bleibt beim Anonymisieren stehen (Beleg, Frage 44). Die Testperson hatte keine
  Angebotsannahme. Benachrichtigungen siehe B-R2.
- **H-R5 (Tests, Fixture `sauber`):** `loeschregel` wird je Test nicht zurückgesetzt. Ein Test, der Löschfristen ändert, muss
  selbst aufräumen (der Abnahmetest tut es per Fixture). Vorschlag an den backend: `loeschregel` in `sauber` aufnehmen.
- **Frontend:** Die Oberflächen aus §14.8 (Benutzer und Rechte mit den drei Schaltern, Eigene Felder, Auswahllisten, Protokoll,
  Datenschutz, Komponente `Zusatzfelder`) sind nicht Teil dieser Backend-Abnahme. Prüfschritt am PC und am Handy offen.
- **Backup (T-06, „tägliches Backup“):** nicht Teil von Block R (Skript und Job seit Phase 3, `test_worker_backup.py`).

## Gesamtlauf

Gesamtlauf der Backend-Suite auf der eigenen Datenbank `ecocan_tester` (Schema je Lauf neu aus `alembic upgrade head`), Stand
nach `4a24e84`:

- **946 Tests: 943 grün, 2 strict xfail (B-R1, B-R2), 1 rot.**
- Rot ist nur `test_abnahme_k05_k13_kontakte.py::test_abnahme_k06_konzernumsatz_auswertbar` (Konzernumsatz, folgt mit W-02).
  Vorbestehend und nicht Teil von Block R, so geführt in `docs/abnahme-block-k.md`.
- Vorlauf: Der erste Gesamtlauf hatte zusätzlich zwei rote Entwicklertests in `test_t06_dsgvo.py`. Ursache war der neue
  Löschfristen-Abnahmetest, der `loeschregel` aktiv hinterließ (die Fixture `sauber` setzt sie nicht zurück, H-R5). Behoben in
  `b8bdbf3` (Fixture `loeschregeln_zurueck`); danach grün.
