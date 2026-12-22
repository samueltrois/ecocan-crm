# Abnahme Block A (A-01 bis A-08)

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md`, Stand 22.12.2026.
Die Schnittstellen stammen aus `backend/API-VERTRAG.md` (Block A mit den Ergänzungen der Scheiben B und C). Sie dienen nur dazu,
die API anzusprechen. Die Startwerte und Auslegungen aus `docs/architektur.md` §12 und `STATUS.md` Punkt 12 wurden gegen den
Wortlaut gehalten. Wo sie ihn abschwächen, steht unten ein Befund.

Wortlaut der geprüften Anforderungen:

| Kennung | Wortlaut | Prio |
|---|---|---|
| A-01 | Lexware bleibt. Das CRM exportiert Angebotspositionen als CSV/Excel zum Import. Das Format ist konfigurierbar (Lexware-Version noch offen). | 1 |
| A-02 | Aufschlagsfaktor: Standard je Produktgruppe und Vertriebsweg (direkt höher, über Elektriker niedriger), im Projekt anpassbar | 1 |
| A-03 | Mindestmarge: Liegt ein Angebot darunter, braucht es eine Freigabe durch die Geschäftsführung | 1 |
| A-04 | Beim neuen Angebot werden gleiche oder ähnliche Produkte aus früheren Angeboten mit Preis angezeigt | 1 |
| A-05 | Angebot duplizieren und Stückzahl anpassen (Standardprodukte großer Kunden) | 1 |
| A-06 | KI liest Lieferanten-PDF aus, wendet den Faktor an, glättet die Texte. Ein Mensch gibt frei. | 2 |
| A-07 | E-Mail-Vorlagen und Textbausteine | 2 |
| A-08 | Automatische Nachfass-Mails, Öffnung verfolgen, digitale Angebotsannahme | 3 |
| R-02 (Block A) | Vorerst sehen alle alle Kunden lesend und auch die Einkaufspreise. Beides lässt sich je Person abschalten. | 1 |

**Gelesen außerhalb von Vertrag und Anforderungen.** Diese Stellen dienten nur zum Auslösen und Beobachten von Abläufen. Die
Kriterien stammen aus dem Wortlaut.
- `backend/app/integrationen/mailversand.py`: die Klassen `Nachricht` (Felder `an`, `betreff`, `text`, `html`, `antwort_an`)
  und `TestVersand.GESENDET`. Daran sehen die Tests, welche Mails der Testadapter „verschickt“ hätte. Den Annahme-Link und das
  Öffnungspixel lesen sie aus dem Mailtext wie ein Kunde.
- `backend/app/worker/jobs.py`: die Signaturen von `nachfass_versenden(stichtag)` und `jobs_registrieren(planer)`, dazu die
  Zeilen 216–222 (Aufruf `planer.add_job`). Der Job läuft im Test direkt mit einem festen Stichtag. Ob er eingeplant ist,
  prüft ein Ersatz-Planer.
- `backend/app/seed_test.py` (Testnutzer TGF, TVK, TID, TEA), `backend/schema.sql` Zeilen 1578–1596 (Rechte der
  Rollenvorlagen), `backend/app/config.py` (Namen der Umgebungsvariablen `KI_ADAPTER`, `KI_DOKUMENTE_EXTERN`, `KI_API_KEY`).
- `backend/tests/conftest.py` (Fixtures `startvorlagen` und `sauber`: `produktgruppe` und `textvorlage` werden je Test geleert)
  und `backend/tests/hilfen.py`.
- Der Text des synthetischen Beispiel-PDFs `backend/app/integrationen/beispieldaten/lieferantenangebot_beispiel.pdf`
  (mit pypdf ausgelesen; fiktiver Lieferant, 5 Zeilen).
- Ein Testlauf zur Beobachtung (vorübergehende Datei, wieder gelöscht): Nach dem Nachfass zeigt `GET /emails?firma_id=` eine
  Mail und `GET /firmen/{id}/verlauf` einen Eintrag (Befund B-A2). Ein zweiter Testlauf hat gezeigt, dass
  `PATCH gueltig_bis` auf gestern bei einem versendeten Angebot mit 200 antwortet. Der Ablauf-Test braucht daher keinen
  Zugriff auf die Datenbank.

Die Unabhängigkeit bleibt gewahrt. Die Fachlogik unter `backend/app` und die Entwicklertests `backend/tests/test_a0*.py` wurden
nicht gelesen.

**Rahmen der Tests**
- Ort: `backend/tests/abnahme/`, nur erfundene Daten. Jeder Testname enthält die Kennung.
- Ausführung:
  `cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests/abnahme -q`.
  Das Schema wird je Lauf neu aus `alembic upgrade head` aufgebaut.
- Fremdsysteme laufen nur im Testmodus: `MAIL_ADAPTER=test` und `KI_ADAPTER=test` (pypdf und feste Glättungsregeln).
- **Ergebnis Block A (Nachprüfung 22.12.2026, alembic head 0006): 40 Tests, alle grün.** Der frühere xfail-Test zu B-A2
  ist jetzt ein normaler Abnahmetest. Der Test zu B-A1 prüft das neue Verhalten (Gruppenvorschlag), zwei Tests kamen dazu.
- Gesamtlauf `backend/tests` auf `ecocan_tester`: siehe Abschnitt „Gesamtlauf“.

Abkürzungen der Testdateien:
- `a` = `test_abnahme_a01_a05_angebote.py` (22 Tests)
- `b` = `test_abnahme_a06_a08_prio23.py` (18 Tests)
- Hilfen: `_angebot_basis.py`

## Ergebnis je Kennung

| Kennung | Gesamt | Bemerkung |
|---|---|---|
| A-01 | API grün, Prüfschritt Frontend offen | CSV und XLSX ladbar, Format konfigurierbar. Das echte Lexware-Format ist offen (Frage 31), siehe „Nur mit echter Anbindung prüfbar“ |
| A-02 | grün, **mit Befund B-A3** (Auslegung) und B-A4 (fehlende Daten) | Direkt höher als über Elektriker, Projektfaktor gilt. Echte Gruppen und Faktoren fehlen (Frage 24) |
| A-03 | grün | Alle Fallen geprüft: fehlender EK, Änderung nach Freigabe, Sperre von Versand und Export, Option mit Verlust, Rabatt, Grenze 20 % |
| A-04 | API grün, Prüfschritt Frontend offen | Preise stammen aus früheren Angeboten, nicht aus dem Artikelstamm. Die Anzeige beim Erfassen ist ein Prüfschritt im Frontend |
| A-05 | API grün, Prüfschritt Frontend offen | Stückzahl je Position und per Faktor, Preise bleiben, die Vorlage bleibt unverändert |
| A-06 | **im Testmodus nachgewiesen** (B-A1 behoben) | Faktor auch bei neuen Produkten: Die KI schlägt die Produktgruppe vor, der Server wendet den Faktor an, der Mensch bestätigt oder korrigiert. Ohne passende Gruppe kein erfundener Preis. Ohne Freigabe gelangt nichts ins Angebot. Echte KI nur mit Zugangsdaten |
| A-07 | API grün, Prüfschritt Frontend offen | Vorlagen (E-Mail, Nachfass) und Textbausteine gepflegt und verwendet. Das Einfügen eines Bausteins im Editor ist ein Prüfschritt im Frontend |
| A-08 | **im Testmodus nachgewiesen** | Nachfass automatisch und nicht doppelt, Öffnung gezählt, Annahme ohne Login genau einmal und nur innerhalb der Gültigkeit |
| K-14 (aus A-08) | grün (B-A2 behoben) | Nachfass-Mail steht in den Mails und im Verlauf der Firma und des Projekts, genau einmal je Stufe, Quelle `system` (nicht als manuelle Notiz) |
| R-02 (Block A) | grün | Ohne `preise.ek_sehen` steht der EK in keiner der 22 geprüften Antworten (auch nicht über Faktor oder Marge), darunter Mail, Annahmeseite und zwei Abrufe mit MCP-Token |

## Kriterien und Tests

| Kennung | Kriterium (aus dem Wortlaut) | Test | Ergebnis | Bemerkung |
|---|---|---|---|---|
| A-01 | CSV mit dem Standardprofil: Content-Type mit windows-1252, Download-Dateiname, `X-Export-Id`. Die Datei lässt sich im konfigurierten Zeichensatz und mit dem konfigurierten Trennzeichen laden. Die Kopfzeile entspricht den Spalten des Profils. „ü“, „ß“, „€“, „–“, „×“ und typografische Anführungszeichen stehen korrekt in der Datei (Bytes `0x80` und `0xFC`). Dezimalkomma, `122,53` (84,50 × 1,45 kaufmännisch gerundet), Optional ja/nein. Nach dem ersten Export sind die Positionen gesperrt. Ein zweiter Export geht nur mit `erneut`, mit gleichem Inhalt | a `test_abnahme_a01_export_csv_standardprofil_ladbar_mit_umlauten_und_euro` | grün | |
| A-01 | Format konfigurierbar: Verkauf darf keine Profile anlegen (403). Unbekannte Quelle ergibt 422. Eigenes CSV-Profil (Komma, Punkt, UTF-8, eigene Spalten und Reihenfolge) und XLSX-Profil, beide geladen (XLSX mit openpyxl), Umlaute und € enthalten | a `test_abnahme_a01_format_konfigurierbar_csv_und_xlsx` | grün | |
| A-01 | „≥“ ist in windows-1252 nicht darstellbar: 422 `zeichen_nicht_darstellbar`, es wird nichts exportiert (`exportiert_am` bleibt leer). Formelschutz für `=` und `-` am Textanfang | a `test_abnahme_a01_nicht_darstellbare_zeichen_und_formelschutz` | grün | |
| A-01 | Grenzfälle: ohne Positionen und nur mit optionalen Positionen 422 `keine_positionen`; storniertes Angebot 409 | a `test_abnahme_a01_export_ohne_positionen_und_im_falschen_status` | grün | |
| A-02 | Standardfaktor je Produktgruppe und Vertriebsweg (zwei Gruppen): direkt 1,45 bzw. 1,50 und Elektriker 1,30 bzw. 1,35. Der VK ist **direkt höher** als über Elektriker, je Position und in der Summe. `faktor_quelle = standard`. Matrix lesbar | a `test_abnahme_a02_standard_je_gruppe_und_vertriebsweg_direkt_hoeher` | grün | |
| A-02 | Standardfaktor nur mit `einstellungen.verwalten` pflegbar (Verkauf 403). Ungültige Faktoren (0, negativ, 4 Nachkommastellen) ergeben 422. Eine Änderung wirkt nicht rückwirkend, erst über „Faktoren anwenden“. Ein manueller Faktor und ein direkter VK bleiben erhalten | a `test_abnahme_a02_faktor_pflege_nur_mit_recht_und_nicht_rueckwirkend` | grün | |
| A-02 | **Projektfaktor gilt:** Projekt mit Vertriebsweg direkt, Projektfaktor 1,38. Das Angebot im Projekt übernimmt den Vertriebsweg, VK 116,61, `faktor_quelle = projekt`. Projektfaktor geändert: neu gerechnet. Projektfaktor entfernt: zurück auf den Standard | a `test_abnahme_a02_projektfaktor_gilt` | grün | |
| A-02 | Angebot über Elektriker in einem Projekt mit Vertriebsweg direkt: Es gilt der Standardfaktor, nicht der Projektfaktor. Ein Projekt ohne Vertriebsweg: Der Projektfaktor gilt für beide Wege | a `test_abnahme_a02_projektfaktor_bei_anderem_vertriebsweg` | grün | Befund B-A3 |
| A-02 | Kein stiller Rückfall auf den Faktor 1,0: Gruppe ohne Faktor oder Position ohne Gruppe ergibt 422 `preis_fehlt`. Ein Faktor ohne EK ergibt 422. Ein Angebot ohne Projekt braucht einen Vertriebsweg | a `test_abnahme_a02_kein_faktor_kein_stiller_rueckfall` | grün | |
| A-03 | Marge 9,09 % < 20 %: `unter_mindestmarge`, Grund `marge_zu_niedrig`. **Versand und Export** ergeben 409 `mindestmarge_freigabe_noetig`. Nichts wird versendet oder exportiert, keine Mail geht hinaus. Den Status `freigegeben`/`versendet` kann niemand von Hand setzen | a `test_abnahme_a03_unter_mindestmarge_sperrt_versand_und_export` | grün | |
| A-03 | Freigabe anfordern: Status `freigabe_noetig`, kein zweiter Antrag. **Weder Verkauf noch Innendienst** können freigeben. Die GF wird benachrichtigt und gibt frei. Danach `gilt_fuer_aktuellen_stand`, Export und Versand möglich, der Antragsteller wird benachrichtigt | a `test_abnahme_a03_freigabe_durch_geschaeftsfuehrung` | grün | |
| A-03 | **Änderung nach der Freigabe** (Menge, danach Vertriebsweg): Status zurück auf `entwurf`, `gilt_fuer_aktuellen_stand = false`, Versand und Export wieder gesperrt | a `test_abnahme_a03_aenderung_nach_freigabe_macht_freigabe_ungueltig` | grün | |
| A-03 | Änderung, während die Freigabe offen ist: Die GF kann den alten Stand nicht freigeben (409). Der Export bleibt gesperrt | a `test_abnahme_a03_aenderung_waehrend_offener_freigabe` | grün | |
| A-03 | **Eine Position ohne EK umgeht die Prüfung nicht** (Pflicht und optional, Grund `ek_fehlt`). Eine verlustreiche Option neben hoher Pflichtmarge wird gesperrt. Ein Rabatt drückt die Marge darunter. EK 0 ist eine Angabe und keine Lücke. Genau 20 % sind nicht darunter, Versand möglich | a `test_abnahme_a03_position_ohne_ek_umgeht_mindestmarge_nicht` | grün | |
| A-03 | Die Grenze ist nur für die GF einstellbar. `null`, −1 und 101 werden abgelehnt (die Prüfung lässt sich nicht abschalten). Mit 5 % ist ein Angebot mit 9 % frei | a `test_abnahme_a03_mindestmarge_einstellbar_nicht_abschaltbar` | grün | |
| A-03 | Die GF lehnt ab: Status `entwurf`, weiter gesperrt, der Verkäufer wird benachrichtigt | a `test_abnahme_a03_ablehnung_durch_gf` | grün | |
| A-03 | Verkäufer **ohne EK-Recht**: kein Margen-Anzeiger und keine Gründe. Die Sperre greift trotzdem (409 ohne Gründe). Er kann die Freigabe anfordern, die GF sieht die Gründe und gibt frei, danach Versand | a `test_abnahme_a03_verkaeufer_ohne_ek_recht_kann_a03_befolgen` | grün | Hinweis H-A1 |
| A-04 | Gleicher Artikel zuerst, dann ähnlicher Text, jeweils mit Angebotsnummer, Datum und Firma. **Der Preis stammt aus dem früheren Angebot** (129,00 mit 5 % Rabatt, netto 122,55), nicht aus dem Artikelstamm (70,00). Stornierte Angebote und das aktuelle Angebot werden nicht gezeigt, ein anderes Produkt auch nicht. Ganz anderer Text: keine Treffer. Ohne Text und Artikel: 422 | a `test_abnahme_a04_aehnliche_produkte_mit_preis_aus_frueheren_angeboten` | grün | |
| A-04 | Ohne `firma.lesen_alle` keine Preise nicht sichtbarer Firmen (R-02). Mit dem Recht wird der Treffer gezeigt | a `test_abnahme_a04_nur_preise_sichtbarer_firmen` | grün | |
| A-05 | **Duplizieren mit geänderter Stückzahl:** eigene Menge je Position (30), Menge 0 lässt die Position weg, Mengenfaktor 1,5 für die übrigen (Stk kaufmännisch 4,5 → 5, m auf 3,75). Neue Nummer, `entwurf`, Verweis auf die Vorlage. Ansprechpartner, Einleitung und Schlusstext werden übernommen. Preise und Faktorherkunft bleiben, die Summe stimmt. Die Vorlage bleibt unverändert, das Duplikat ist bearbeitbar | a `test_abnahme_a05_duplizieren_mit_geaenderter_stueckzahl` | grün | |
| A-05 | Aus einem freigegebenen, versendeten und exportierten Angebot: Das Duplikat ist ein Entwurf ohne Export, Lexware-Nummer, Link, Mails und Freigabe. **Die Freigabe der Vorlage gilt nicht** (Versand 409). Ungültig sind: negative Menge, fremde Positions-Id, Mengenfaktor 0, alle Positionen weggelassen. Andere Firma ohne Ansprechpartner, ein fremder Ansprechpartner ergibt 422 | a `test_abnahme_a05_duplizieren_aus_versendetem_angebot_und_grenzen` | grün | |
| A-05 | Ohne `angebot.bearbeiten` kein Duplizieren (403) | a `test_abnahme_a05_duplizieren_nur_mit_recht` | grün | |
| A-06 | Beispiel-PDF: 5 Zeilen ausgelesen (Nummer, Menge, Einheit, EK auch mit Tausenderpunkt 1.250,00). **Faktor angewendet** für den bekannten Artikel (Gruppe Leuchten, 1,45, VK 122,53). Alle Texte geglättet, alle Ziffernfolgen bleiben. **Ohne Freigabe nichts im Angebot.** Freigabe mit Korrekturen: Zeile 2 bekommt eine Gruppe, der Server rechnet 189,00 × 1,45 = 274,05. Drei Zeilen werden weggelassen, zwei Positionen angehängt | b `test_abnahme_a06_pdf_auslesen_faktor_anwenden_texte_glaetten` | grün (Testmodus) | |
| A-06 | **Neue Produkte (kein Artikel im Stamm), nur Gruppe Leuchten:** Zeile 1 und 2 bekommen die vorgeschlagene Gruppe `leuchten` (`produktgruppe_quelle = vorschlag`, Hinweis `gruppe_vorgeschlagen`), Faktor 1,45, VK 122,53 bzw. 274,05. Zeilen 3–5 ohne passende Gruppe: kein Faktor, kein VK, `faktor_fehlt`. Ohne Freigabe nichts im Angebot. Freigabe mit Zeilen ohne Preis ergibt 422, die Freigabe bleibt offen. Bestätigung ohne Korrektur: zwei Positionen `standard`, 1,45 | b `test_abnahme_a06_neue_produkte_gruppe_vorgeschlagen_faktor_angewendet` | grün (Testmodus) | Nachprüfung B-A1 |
| A-06 | **Drei Gruppen** (Leuchten, Lichtsteuerung, Zubehör): Zeile 5 „Lichtsteuerung DALI“ bekommt `lichtsteuerung`, 1,40, VK 1.750,00. Jede Zeile hat entweder Gruppe mit Faktor und VK oder `faktor_fehlt`. **Der Mensch korrigiert:** andere Gruppe bei unverändert mitgesendetem Faktor/VK → neu gerechnet (84,50 × 1,50 = 126,75); Gruppe entfernt mit direktem VK 250; Gruppe für Zeilen ohne Vorschlag gewählt (46,06 und 11,18). Neu angelegte Artikel bekommen die bestätigte Gruppe | b `test_abnahme_a06_vorschlag_mit_drei_gruppen_mensch_korrigiert` | grün (Testmodus) | Nachprüfung B-A1 |
| A-06, A-02 | Vorgeschlagene Gruppe nutzt im Projekt den Projektfaktor (1,38, `projekt`, 116,61). Eine inaktive Gruppe wird nicht vorgeschlagen. Datenschutz-Sperre `KI_DOKUMENTE_EXTERN` gilt auch für den Vorschlag (503) | b `test_abnahme_a06_vorschlag_projektfaktor_inaktive_gruppe_und_datenschutz` | grün | Nachprüfung B-A1 |
| A-06 | Keine PDF-Datei und falscher MIME-Typ ergeben 422. Dasselbe PDF zweimal ergibt 409. Ohne `preise.ek_sehen` weder Freigabe noch Upload (403), ohne `angebot.bearbeiten` kein Upload. Ablehnung durch einen Menschen: keine Positionen | b `test_abnahme_a06_ablehnung_rechte_und_grenzen` | grün | |
| A-06 | Echte KI konfigurierbar: `anthropic` ohne `KI_DOKUMENTE_EXTERN=true` ergibt 503 mit Hinweis, es wird kein Dokument gespeichert. Mit der Freigabe, aber ohne Schlüssel: 503 | b `test_abnahme_a06_externe_ki_nur_mit_freigabe_datenschutz` | grün | echte KI nur mit Zugangsdaten |
| A-07 | Textbaustein, E-Mail- und Nachfass-Vorlage anlegen (Innendienst) und ändern. Verkauf darf nicht anlegen (403), aber lesen. Doppelter Name 409, unbekannter Platzhalter 422, Mailing-Platzhalter im Baustein 422. Filter nach Art. Platzhalterliste für Angebote | b `test_abnahme_a07_vorlagen_und_textbausteine_pflegen` | grün | |
| A-07 | Versand aus einer eigenen Vorlage: Vorschau und Mail mit ersetzten Platzhaltern (Betreff mit Nummer und Firma, Anrede, **1.548,00 €**, Datum TT.MM.JJJJ, Verkäufer). Kein `{{` bleibt übrig. Der Annahme-Link wird angehängt, Reply-To ist der Verkäufer. Verlaufseintrag `email` an der Firma | b `test_abnahme_a07_versand_aus_vorlage_mit_platzhaltern` | grün (Testmodus) | |
| A-07 | Bausteintext in Einleitung und Schlusstext: Auf der Annahmeseite stehen die aktuellen Werte. Ein unbekannter Platzhalter in der Einleitung ergibt 422. Allgemeine Mail aus Vorlage an einen Ansprechpartner (`POST /emails`), Angebots-Platzhalter ohne Angebot 422 | b `test_abnahme_a07_textbaustein_in_einleitung_und_allgemeine_mail` | grün (Testmodus) | Einfügen im Editor: Prüfschritt Frontend |
| A-08 | **Nachfass automatisch und nicht doppelt:** am 6. Tag nichts. Am 7. Tag läuft der Job zweimal, am 8. Tag noch einmal: genau eine Mail an den Kunden, Platzhalter ersetzt. Am 14. Tag zweimal und am 21. Tag: genau eine weitere. Danach `alle_stufen` und genau eine Benachrichtigung „Nachfass zu Ende“ | b `test_abnahme_a08_nachfass_automatisch_und_nicht_doppelt` | grün (Testmodus) | |
| A-08 | „Automatisch“: Der Job `nachfass` ist im Worker eingeplant (Cron, täglich 08:00), genau einmal | b `test_abnahme_a08_nachfass_job_ist_eingeplant` | grün | |
| A-08 | Kein Nachfass nach digitaler Annahme, nach Ablehnung oder nach einem Stopp von Hand (Stichtage 7, 14, 21). Nach „Fortsetzen“ genau eine Mail, auch bei doppeltem Lauf | b `test_abnahme_a08_nachfass_stoppt_bei_annahme_ablehnung_und_von_hand` | grün (Testmodus) | |
| A-08 | **Öffnung gezählt:** Pixel aus der Mail ohne Login, `image/gif`, `no-store`. Zwei Abrufe ergeben 2 Öffnungen (am Angebot und an der Mail). Die erste Öffnung erzeugt genau eine Benachrichtigung an den Ersteller. Ein unbekannter oder kaputter Token liefert dieselbe Antwort. Abschaltbar: ohne Verfolgung kein Pixel | b `test_abnahme_a08_oeffnung_wird_gezaehlt` | grün (Testmodus) | rechtliche Prüfung offen (Frage 28) |
| A-08 | **Annahme ohne Login, genau einmal:** Link aus der Mail. Die Seite zeigt Nummer, Positionen und 1.548,00. Leerer Name, nur Leerzeichen, `bestaetigt` false oder fehlend und unbekannte Felder ergeben 422. Annahme: Name ohne Randleerzeichen. Eine zweite Annahme mit anderem Namen ergibt 409 `bereits_angenommen`, der erste Name bleibt. Das Angebot ist angenommen, mit Bemerkung. Je eine Benachrichtigung an den Ersteller und den Projektverantwortlichen, ein Verlaufseintrag mit Quelle `kunde`. Danach keine Statusänderung von Hand | b `test_abnahme_a08_digitale_annahme_ohne_login_genau_einmal` | grün | |
| A-08 | **Nur innerhalb der Gültigkeit:** am letzten Tag (`gueltig_bis` = heute) möglich. Nach Ablauf zeigt die Seite `abgelaufen`, der POST ergibt 409 `abgelaufen`, auch die Annahme von Hand ergibt 409. Storniert: 409 `nicht_annehmbar`. Unbekannter und ungültiger Token: 404. Ein Entwurf hat keinen Link | b `test_abnahme_a08_annahme_nur_innerhalb_der_gueltigkeit` | grün | |
| K-14, A-08, K-10 | **Nachfass-Mail der Firma zugeordnet:** ohne Mail-Adapter weder Mail noch Eintrag. Doppelter Joblauf: genau eine Mail und genau ein Eintrag je Stufe. `GET /emails?firma_id=` zeigt 2 Mails, der Firmenverlauf 2 Einträge. Der Nachfass-Eintrag: Art `email`, Quelle `system`, Betreff „Angebot … Nachfass (Stufe 1): …“, Person = Empfänger, „im Namen von“ dem Ersteller, verknüpft mit der Mail, auch im Projektverlauf. Eine von Hand erfasste Notiz hat Quelle `manuell`. `quelle: "system"` lässt sich über `POST /verlauf` nicht setzen (wird ignoriert, Eintrag `manuell`). Stufe 2 ergibt genau einen weiteren Eintrag | b `test_abnahme_k14_a08_nachfass_mail_der_firma_zugeordnet` | grün | Nachprüfung B-A2 |
| R-02 | TVK ohne `preise.ek_sehen`, EK 73,1234, Faktor 1,437, Projektfaktor 1,389, Listen-EK 61,4321. Weder diese Werte noch einer der Schlüssel `ek_*`, `faktor*`, `marge_*`, `gruende`, `unter_mindestmarge`, `mindestmarge_pct`, `stand` erscheinen in: Angebot, Liste, Positionen speichern, Faktoren anwenden, ähnliche Positionen (Text und Artikel), Duplikat, Artikel, Projektfaktoren, Produktgruppen, Versandvorschau, 409 Versand, 409 Export, Freigabe anfordern, Freigabenliste, Freigabe, KI-Freigaben, Export (Standardprofil), versendete Mail (Text und HTML), Annahmeseite (auch keine Artikel- und Projektdaten). 403: EK- oder Faktor-Eingabe, Neuberechnung beim Duplizieren, Listen-EK, Faktormatrix, Projektfaktor setzen, Export mit EK-Profil, PDF-Upload. Jede Liste enthält das geprüfte Objekt (kein Grün durch leere Antworten), auch die KI-Freigabe ist für TVK ohne EK-Recht sichtbar. Der verborgene EK bleibt beim Speichern erhalten | b `test_abnahme_r02_block_a_kein_ek_ohne_recht_in_keiner_antwort` | grün | Hinweis H-A4 |
| R-02, T-08 | MCP-Token einer Person ohne EK-Recht: Angebot und Liste ohne EK. Anlegen, Positionen, Versand und Export ergeben 403 `mcp_nur_ueber_entwurf` | b `test_abnahme_r02_mcp_token_block_a_lesen_ohne_ek_schreiben_gesperrt` | grün | |

**Prüfpunkte:** 40 Kriterienzeilen (je Zeile ein Test, der jeden Teil des Kriteriums prüft), alle grün (Nachprüfung 22.12.2026).

## Befunde (Auslegungen, die den Wortlaut abschwächen)

**B-A1 – A-06, Faktor nur bei bekannten Artikeln automatisch (mittel). BEHOBEN am 22.12.2026.**
- Behebung: §12.16, Commits `f2c3268` (Backend) und `d9170c1` (Frontend), ohne Schemaänderung. Der KI-Adapter schlägt für
  Zeilen ohne Artikel eine Produktgruppe vor (nur aktive Gruppen, nur Code und Name, hinter `KI_DOKUMENTE_EXTERN`). Der Server
  wendet damit den Faktor nach §12.3 an. Herkunft und Hinweis `gruppe_vorgeschlagen` stehen in der Freigabe.
- Nachprüfung (Tests `…a06_neue_produkte_…`, `…a06_vorschlag_mit_drei_gruppen_…`, `…a06_vorschlag_projektfaktor_…`, grün):
  - Für neue Produkte wird der Faktor angewendet, **sobald es eine passende aktive Gruppe gibt** (auch der Projektfaktor).
  - Passt keine Gruppe, gibt es wie bisher keinen Preis (`faktor_fehlt`). Es wird nichts erfunden.
  - **Der Mensch muss nicht korrigieren, kann aber:** Eine bestätigte Freigabe übernimmt den Vorschlag. Jede vorgeschlagene
    Gruppe lässt sich ändern oder entfernen, der Server rechnet dann neu. Zeilen ohne Vorschlag bekommen in der Freigabe eine
    Gruppe. Die Vorrangregel Korrektur > Artikel > Vorschlag ist geprüft (Korrektur gegen Vorschlag).
  - A-06 „wendet den Faktor an“ ist damit im Testmodus erfüllt. Wie gut die Gruppen im Echtbetrieb erkannt werden, hängt von
    der echten KI und den echten Gruppen ab (Frage 24, Zugangsdaten). Der Test-Adapter arbeitet mit festen Stichwörtern.
- Ursprünglicher Befund:
- Wortlaut: „KI liest Lieferanten-PDF aus, **wendet den Faktor an**, glättet die Texte. Ein Mensch gibt frei.“
- Nach §12.8 Schritt 4 kommt die Produktgruppe nur aus einem vorhandenen Artikel. Der KI-Adapter schlägt keine Gruppe vor.
- Folge: Bei einem Lieferanten-PDF mit neuen Produkten, dem häufigen Fall, hat **keine** Zeile einen Faktor oder VK. Alle
  Zeilen haben den Hinweis `faktor_fehlt` (Test `…a06_ohne_artikel_kein_faktor_ohne_zuordnung`). Den Faktor wendet der Server
  erst an, wenn der Mensch in der Freigabe je Zeile die Produktgruppe wählt (Test `…a06_pdf_auslesen_…`, Zeile 2).
- Das ist sicher, denn es wird kein Preis erfunden. Der Wortlaut ist aber nur für Artikel erfüllt, die schon im Stamm stehen.
- Vorschlag: Die KI bzw. eine Regel schlägt die Produktgruppe vor, z. B. aus Text und Lieferant oder aus einer Standardgruppe
  je Lieferant. Der Mensch bestätigt sie in der Freigabe. Entscheidung Samuel: Reicht „Gruppe wählen in der Freigabe“?
- Stelle: `POST /api/v1/angebote/{id}/lieferanten-pdf`, `freigabe.daten.positionen[].produktgruppe`, `docs/architektur.md`
  §12.8 Schritt 4 und §12.13.

**B-A2 – K-14 (aus A-08), Nachfass-Mail nicht der Firma zugeordnet (niedrig). BEHOBEN am 22.12.2026.**
- Behebung: §12.16, Migration 0006 (neue Quelle `system`, Nachtrag für vorhandene Nachfass-Mails), Commits `cb46223`
  (Backend) und `e29a2de` (Frontend).
- Nachprüfung (Test `test_abnahme_k14_a08_nachfass_mail_der_firma_zugeordnet`, vorher strict xfail, jetzt normal und grün):
  Die Nachfass-Mail steht in `GET /emails?firma_id=` und im Verlauf von Firma und Projekt, genau einmal je Stufe, auch bei
  doppeltem Lauf, und ohne Mail-Adapter gar nicht.
- K-10 („Kontaktverlauf mit manuellen Notizen“): Der Eintrag hat Quelle `system` und zählt nicht als manuelle Notiz. Eine
  Notiz von Hand bleibt `manuell`. `system` kann eine Person über die API nicht setzen. Der Nachtrag für alte Nachfass-Mails
  aus 0006 ist nicht per Test belegt (Schema wird je Lauf neu aufgebaut, es gibt keine Altdaten).
- Frontend (Code gelesen, Commit `e29a2de`, `Verlauf.tsx`): `system` zeigt „automatisch“ mit Symbol und „im Namen von
  {Kürzel}“. Alle anderen nicht manuellen Quellen (`import`, `outlook`, `telefonanlage`, `website`, `sprachnotiz`, `mcp`,
  `kunde`) bekommen ein graues Kennzeichen mit ihrer Herkunft. `manuell` bleibt ohne Kennzeichen. Kein Widerspruch zu K-10:
  Es wird nichts ausgeblendet, manuelle Notizen sehen unverändert aus, und Bearbeiten hängt weiter nur an `firma.bearbeiten`.
  Einträge aus Sprachnotiz und MCP hat ein Mensch bestätigt. Das Kennzeichen nennt nur den Erfassungsweg und macht sie nicht
  zu „nicht manuellen“ Notizen (Hinweis H-A8).
- Nicht unabhängig geprüft: dass `system`-Einträge bei der KI-Bewertung (P-19) nicht als Kontakt zählen. Das betrifft P-19,
  nicht Block A.
- Ursprünglicher Befund:
- A-08 selbst ist erfüllt: Die Nachfass-Mails gehen automatisch hinaus (grün).
- Der Job legt **keinen Verlaufseintrag** an (Vertrag Scheibe C: „offene Frage, siehe Bericht“). Die Nachfass-Mail fehlt
  außerdem in `GET /emails?firma_id=`. Sichtbar ist sie nur im Angebot unter `mails`.
- Die Erstversand-Mail steht dagegen im Verlauf (Art `email`) und in den Mails der Firma.
- Bezug zum Wortlaut: K-14 „…werden automatisch der Firma zugeordnet, **gesendete** und empfangene“. Die Nachfass-Mail ist
  eine gesendete Mail an einen Ansprechpartner der Firma und erscheint nicht bei der Firma. K-14 spricht von Mails aus
  Outlook. Im Echtbetrieb (Phase 6, Versand über Microsoft 365) könnte die Mail über den Outlook-Abgleich doch noch bei der
  Firma landen. Mit `EMAIL_ABLAGE=nur_crm` ist das aber offen. Daher nur „niedrig“.
- K-10 („Kontaktverlauf mit manuellen Notizen“) verlangt keine automatischen Einträge und ist kein Bezug.
- Folge: Wer den Kunden anruft und die Mails oder den Verlauf der Firma ansieht, erfährt nicht, dass EcoCan schon nachgefasst hat.
- Beleg damals: `test_abnahme_a08_befund_nachfass_mail_beim_kunden_sichtbar`, strikt als xfail markiert. Mit `--runxfail` schlug
  er an der letzten Zeile fehl (eine Mail bei der Firma, ein Verlaufseintrag; zwei Mails wurden versendet).
- Entscheidung Samuel (offene Frage aus Scheibe C): Soll jede Nachfass-Mail wie der Erstversand der Firma zugeordnet werden
  und einen Verlaufseintrag (Art `email`) an Firma und Projekt bekommen?

**B-A3 – A-02, Projektfaktor nur für den Vertriebsweg des Projekts (niedrig).**
- Wortlaut: „…im Projekt anpassbar“.
- §12.3 Stufe 2: Der Projektfaktor gilt nur, wenn der Vertriebsweg des Angebots dem des Projekts entspricht oder das Projekt
  keinen hat (Test `…a02_projektfaktor_bei_anderem_vertriebsweg`).
- Begründung der Architektur: Sonst würde „direkt höher, über Elektriker niedriger“ in einem Projekt aufgehoben. Das ist
  nachvollziehbar.
- Folge: In einem Projekt mit Vertriebsweg „direkt“ lässt sich der Faktor für ein Vergleichsangebot über den Elektriker nicht
  im Projekt anpassen, nur je Position von Hand (`manuell`). Das ist enger als der Wortlaut.
- Entscheidung Samuel: Reicht ein Projektfaktor je Projekt, oder braucht es ihn je Projekt und Vertriebsweg?
- Stelle: `PUT /api/v1/projekte/{id}/faktoren`, `docs/architektur.md` §12.3.

**B-A4 – A-02, nur Beispielwerte für Gruppen und Faktoren (niedrig, fehlende Daten).**
- Die Mechanik ist vollständig geprüft (grün). Die Migration legt **keine** Produktgruppen und Faktoren an. Nur die
  Beispieldaten enthalten `leuchten`, `lichtsteuerung` und `zubehoer` mit Beispielfaktoren (Frage 24).
- Folge: Mit echten Daten, aber ohne gepflegte Faktoren rechnet das CRM keinen VK aus dem EK. Jede Position braucht dann
  einen direkten VK (422 `preis_fehlt`, kein stiller Faktor 1,0, geprüft). Die „Standardfaktoren je Produktgruppe“ aus A-02
  gibt es erst, wenn EcoCan sie einträgt.
- `ABNAHME.md` darf A-02 als erfüllt führen (Funktion nachgewiesen). Die echten Werte stehen unter „fehlende Daten“.

## Hinweise (kein Befund gegen eine Anforderung)

- **H-A1 (A-03, Verkäufer ohne EK-Recht sehen keinen Mindestmarge-Hinweis):** Der Wortlaut von A-03 verlangt eine Freigabe,
  keinen Hinweis im Editor. Die Sperre greift auch ohne Recht. Die Person erfährt es beim Versand oder Export (409) und kann
  die Freigabe anfordern, die GF sieht die Gründe (Test `…a03_verkaeufer_ohne_ek_recht_kann_a03_befolgen`). Der Hinweis würde
  sonst über Probieren den EK verraten (R-02, §12.10). Keine Abschwächung. Heute haben alle Rollen `preise.ek_sehen` (R-02
  „vorerst sehen alle“). Der Fall betrifft also nur Personen, denen das Recht entzogen wurde.
- **H-A2 (A-01, das CRM erzeugt kein eigenes Angebots-PDF):** A-01 sagt „Lexware bleibt“ und verlangt den Export der
  Positionen. Das Beleg-PDF erzeugt Lexware, es lässt sich als Anhang (Kategorie `angebot_pdf`) mitschicken. Keine
  Abschwächung. Die Annahmeseite zeigt die Positionen aus dem CRM. Sie stimmen mit Lexware überein, weil die Positionen nach
  dem Export gesperrt sind (geprüft in `…a01_export_csv_…`).
- **H-A3 (A-08, keine Ablehnung über die Annahmeseite):** A-08 verlangt nur die „digitale Angebotsannahme“. „Abgelehnt“ setzt
  der Verkäufer von Hand, das stoppt den Nachfass (geprüft). Keine Abschwächung.
- **H-A4 (R-02, `kalkulation.anzahl_ohne_ek`):** Die Anzahl der Positionen ohne EK steht laut Vertrag auch ohne
  `preise.ek_sehen` in der Kalkulation. Sie nennt keinen Preis und lässt keinen errechnen. In `freigabe.daten` fehlt sie ohne
  Recht. Kein Befund, aber bei Gelegenheit vereinheitlichen.
- **H-A5 (A-07 vollständig?):** „E-Mail-Vorlagen“ sind abgedeckt: Art `email` für Angebote und allgemeine Mails, Art
  `nachfass`, Standardvorlage je Art, Platzhalter mit Prüfung beim Speichern und beim Verwenden. „Textbausteine“ sind als Art
  `textbaustein` gespeichert, gelistet, mit Recht gepflegt, und ihre Platzhalter werden in Einleitung und Schlusstext ersetzt.
  Das **Einfügen** eines Bausteins ins Angebot ist reine Oberfläche (§12.12: Kopie des Textes, keine Verknüpfung). Daher steht
  A-07 bis zum Prüfschritt im Browser auf „API grün, Prüfschritt Frontend offen“. Textbausteine gibt es nur für Einleitung und
  Schlusstext, nicht für Positionstexte. Der Wortlaut verlangt das nicht. Wünscht Samuel Bausteine für Positionen, ist das
  eine Erweiterung.
- **H-A6 (A-08, Projektphase):** Die Annahme stellt das Projekt nicht auf „Auftrag“ (Frage 32). Sie benachrichtigt den
  Verantwortlichen (geprüft). Das betrifft P-03/P-08 und keine Anforderung aus Block A.
- **H-A7 (A-08, öffentliche Routen):** Es gibt kein Rate-Limit auf `/annahme/` und `/t/`. Der Schutz beruht auf 122-Bit-Tokens
  und gleichen Antworten für unbekannte Tokens (geprüft). Vor dem Echtbetrieb im Internet sollte der Reverse-Proxy ein Limit
  setzen.

- **H-A8 (K-10, Kennzeichen der Quelle):** `POST /verlauf` ignoriert ein mitgesendetes Feld `quelle` still und legt
  `manuell` an. Das ist sicher. Für Klarheit wäre 422 bei unbekannten Feldern einheitlicher (wie bei `PATCH`). Die Kennzeichen
  „aus einer Sprachnotiz“ und „über den KI-Assistenten (MCP)“ nennen nur den Erfassungsweg. Es sind trotzdem von einem
  Menschen bestätigte Notizen im Sinne von K-10.

## Nur mit echter Anbindung prüfbar (fehlende Zugangsdaten und Daten)

| Bereich | Was fehlt | Heute |
|---|---|---|
| A-01 Lexware | Lexware-Version und eine Beispiel-Importdatei (Frage 31). Erst damit lässt sich prüfen, ob Lexware die Datei ohne Nacharbeit importiert | Standardprofil „Lexware Standard (Annahme)“, beliebig umkonfigurierbar (geprüft) |
| A-02 Faktoren | Echte Produktgruppen und Faktoren direkt/Elektriker (Frage 24) | nur Beispielwerte (B-A4) |
| A-03 Mindestmarge | Bestätigung der 20 % (Frage 6) | Startwert 20, einstellbar (geprüft) |
| A-06 KI | `KI_ADAPTER` (`ollama` mit `KI_URL`/`KI_MODELL` oder `anthropic` mit `KI_API_KEY`). Für einen externen Dienst zusätzlich die Entscheidung `KI_DOKUMENTE_EXTERN=true` (Datenschutz, Frage 29). Echte Lieferanten-PDFs unterschiedlicher Lieferanten für die Erkennungsquote | Testadapter (pypdf und feste Regeln), 503 ohne Zugang (geprüft) |
| A-07/A-08 Mailversand | `MAIL_ADAPTER=smtp` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORT`, `SMTP_ABSENDER`) oder Microsoft 365 (`graph`, Phase 6: `M365_TENANT_ID`, `M365_CLIENT_ID`, `M365_CLIENT_SECRET`) | Testadapter merkt sich die Mails |
| A-08 Öffnung und Annahme | `OEFFENTLICHE_URL`: öffentlich erreichbare Adresse (HTTPS) für den Annahme-Link und das Pixel. Rechtliche Prüfung der Öffnungsverfolgung und Datenschutzerklärung (Frage 28) | `http://localhost:8080` |

## Prüfschritte Frontend (T-01, macht der orchestrator im Browser)

1. A-01: Export-Knopf im Angebot lädt die Datei (Name `<nummer>_<profil>.csv`). Profilverwaltung unter Verwaltung, nur mit
   `einstellungen.verwalten`.
2. A-02: Faktor-Matrix in der Verwaltung. Reiter „Faktoren“ im Projekt (nur mit EK-Recht). Hinweis „Kein Faktor hinterlegt“
   an der Position.
3. A-03: Gründe im Editor, „Freigabe anfordern“. Die Freigabe erscheint bei der GF. Nach einer Änderung steht „Freigabe vom …
   gilt nicht mehr“.
4. A-04: Beim Erfassen einer Position erscheinen gleiche und ähnliche frühere Positionen mit Preis, „Übernehmen“ funktioniert.
5. A-05: Dialog „Duplizieren“ mit Mengen je Position und Mengenfaktor.
6. A-06: PDF hochladen, Freigabe-Ansicht mit Original- und geglättetem Text, Gruppe wählen, Zeile weglassen, Freigeben.
7. A-07: Vorlagen und Textbausteine verwalten. **Baustein in Einleitung/Schlusstext einfügen**, Vorschau vor dem Versand.
8. A-08: Annahmeseite `/annahme/<token>` am Handy ohne Login (Annehmen, zweiter Versuch, abgelaufen). Anzeige „geöffnet
   (ungefähr)“, Nachfass-Status mit Stopp und Fortsetzen.

## Gesamtlauf

`cd backend && TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests -q`

- Nachprüfung 22.12.2026 (alembic head 0006, Schema je Lauf neu aufgebaut): **748 Tests: 747 grün, 1 rot.**
- Rot ist nur K-06 (`test_abnahme_k06_konzernumsatz_auswertbar`, Konzernumsatz, folgt mit W-02). Das ist erwartet.
- Alle Abnahmetests der Blöcke K, P und A sind grün.
- Vorher (alembic head 0005): 730 Tests, 728 grün, 1 rot (K-06), 1 xfail (B-A2).
