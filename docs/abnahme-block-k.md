# Abnahme Block K (K-01 bis K-21) und T-08

Unabhängige Prüfung durch den **tester** gegen den Wortlaut von `ANFORDERUNGEN.md` (T-08: `PLAN.md`).
Gelesen wurden nur `CLAUDE.md`, `ANFORDERUNGEN.md`, `PLAN.md` (T-08), `backend/API-VERTRAG.md`,
`backend/tests/conftest.py`, `backend/tests/hilfen.py`. Ausnahme: In `backend/mcp_server/server.py` wurden die
Funktionssignaturen (per grep) sowie die Zeilen 26–70 (Anweisungstext, Server-Beschreibung, Token-Weitergabe,
`transport_setzen()`) und `app_erzeugen()` gelesen, um den MCP-Server im Test echt zu starten. Keine Prüfung stützt sich
auf diesen Text über den API-Vertrag hinaus (z. B. dass `anweisung` „zugestimmt“ enthält, steht im Vertrag).
Der Code unter `backend/app` und die Tests der Entwickler wurden nicht gelesen.

- Tests: `backend/tests/abnahme/` (89 Tests, Name enthält die Kennung, nur synthetische Daten)
- Ausführung: `scripts/dev-db.sh start`, dann `cd backend && .venv/bin/pytest tests/abnahme -q`
- Stand 2026-12-22: **87 grün, 2 rot** (K-06 Konzernumsatz, K-12 Lead-Quelle je Projekt; beide hängen von späteren Blöcken ab)
- Nachtrag 2026-12-22 (Abnahme Block P): K-12 je Projekt **grün** (Test an die Pflichtfelder aus P-03/P-08 angepasst, siehe Befund 2). Stand: 88 grün, 1 rot (K-06).
- Fremdsysteme laufen mit Adapter `test`. Je Dienst prüft ein Test, dass ein echter, noch nicht angebundener Adapter
  mit 503 `<dienst>_nicht_konfiguriert` antwortet („konfigurierbar“).
- Die Test-Datenbank `ecocan_test` wird von mehreren Agenten gleichzeitig benutzt; parallele Läufe stören sich
  (TRUNCATE je Test). Verlässliche Läufe daher mit eigener Datenbank:
  `TEST_DATABASE_URL=postgresql+psycopg://ecocan@localhost:54329/ecocan_tester .venv/bin/pytest tests/abnahme -q`.
- Gesamtlauf `backend` (eigene Datenbank, Stand vor Block P): 345 grün, 4 rot = die 2 offenen Abnahmetests (K-06, K-12) und 2 Entwicklertests
  (`test_system.py::test_T02_migration_0001…`, `test_worker_backup.py::test_T06_T02_backup…`: erwarten Migration `0001`,
  Stand ist `0002`; schlagen auch ohne die Abnahmetests fehl).

Abkürzungen der Testdateien: `f` = `test_abnahme_k01_k04_firmen.py`, `k` = `test_abnahme_k05_k13_kontakte.py`,
`i` = `test_abnahme_k14_k20_integrationen.py`, `s` = `test_abnahme_k21_sprache.py`, `m` = `test_abnahme_t08_mcp.py`.

## Ergebnis je Kennung

| Kennung | Gesamt | Offen / Bemerkung |
|---|---|---|
| K-01 | grün | – |
| K-02 | grün | – |
| K-03 | API grün, Prüfschritt Frontend offen | Anzeige „beim Tippen“ in der Oberfläche noch nicht geprüft |
| K-04 | grün | – |
| K-05 | grün | – |
| K-06 | **teilweise, rot** | Konzernverknüpfung grün; Konzernumsatz nicht auswertbar (404), folgt mit W-02 |
| K-07 | grün | – |
| K-08 | grün | – |
| K-09 | API grün, Prüfschritt Frontend offen | Ansicht „Heute anrufen“ in der Oberfläche noch nicht geprüft |
| K-10 | grün | – |
| K-11 | grün | – |
| K-12 | grün | je Firma und je Projekt (seit Block P), auch Übernahme aus dem Lead |
| K-13 | grün | – |
| K-14 | grün im Testmodus | echte Microsoft-365-Anbindung (Graph, OAuth) nur mit Zugangsdaten prüfbar |
| K-15 | grün im Testmodus | Qualität der echten KI-Zusammenfassung nur mit KI-Dienst prüfbar |
| K-16 | grün im Testmodus | echte Web-Recherche und VIES nur mit echter Anbindung |
| K-17 | grün im Testmodus | echte Telefonanlage (Ereignisse, Wählen) nur mit Anlage prüfbar |
| K-18 | API grün im Testmodus, Prüfschritt Frontend offen | Karte im Browser noch nicht geprüft; echtes Geocoding/Routing nur mit Dienst |
| K-19 | grün im Testmodus | echter Versand (SMTP/Graph) nur mit Zugangsdaten |
| K-20 | grün im Testmodus | echtes Website-Formular nur mit Website-Anbindung |
| K-21 | API/MCP grün im Testmodus, Prüfschritt Frontend offen | Knopf „Sprachnotiz“ in der mobilen Oberfläche noch nicht geprüft; freie Sprache mit echter KI/Claude-App nur mit echter Anbindung |
| T-08 | grün (Protokoll) | OAuth 2.1 für die Claude-Apps (Handy/Desktop) folgt Phase 6, nur mit echter Anbindung |

## Kriterien und Tests

| Kennung | Kriterium (aus dem Wortlaut) | Test | Ergebnis | Bemerkung |
|---|---|---|---|---|
| K-01 | Typen Kunde, Interessent, Lieferant, Partner (Planer, Architekt, Elektriker) vorhanden | f `test_abnahme_k01_alle_firmentypen_auswaehlbar` | grün | |
| K-01 | Jeder Typ an einer Firma speicherbar, auch mehrere zugleich | f `test_abnahme_k01_firma_mit_jedem_typ_anlegbar` | grün | |
| K-01 | Unbekannter Typ abgelehnt | f `test_abnahme_k01_unbekannter_typ_abgelehnt` | grün | |
| K-01 | Firmen nach Typ filterbar | f `test_abnahme_k01_filter_nach_typ` | grün | |
| K-02 | Doppelte UID sperrt die Anlage (auch andere Schreibweise) | f `test_abnahme_k02_doppelte_uid_sperrt_auch_in_anderer_schreibweise` | grün | |
| K-02 | Doppelte Firmenbuchnummer sperrt die Anlage | f `test_abnahme_k02_doppelte_firmenbuchnummer_sperrt` | grün | |
| K-02 | Sperre ist hart: Bestätigung hebt sie nicht auf | f `test_abnahme_k02_bestaetigung_hebt_harte_sperre_nicht_auf` | grün | |
| K-02 | Doppelte Nummer auch bei Änderung gesperrt | f `test_abnahme_k02_doppelte_nummer_auch_bei_aenderung_gesperrt` | grün | |
| K-02 | Doppelte Nummer auch beim Vorschlag (K-04) gesperrt | f `test_abnahme_k02_doppelte_nummer_auch_beim_vorschlag_gesperrt` | grün | |
| K-02 | Gemeinde ohne Nummer: gleicher Name + PLZ gesperrt, andere PLZ erlaubt | f `test_abnahme_k02_gemeinde_ohne_nummer_nach_name_und_plz` | grün | |
| K-02 | Verschiedene Nummern sind keine Dublette | f `test_abnahme_k02_ohne_nummer_keine_harte_sperre_fuer_firmen` | grün | |
| K-03 | Ähnliche Firmen beim Tippen, Vergleich ohne GmbH/AG/KG, auch Teilname | f `test_abnahme_k03_aehnliche_beim_tippen_ohne_rechtsform` | grün | API; Anzeige im Formular = Prüfschritt Frontend |
| K-03 | Bei Treffern Neuanlage nur mit ausdrücklicher Bestätigung, Bestätigung wird festgehalten | f `test_abnahme_k03_neuanlage_bei_treffern_nur_mit_bestaetigung` | grün | |
| K-03 | Ohne Treffer keine Bestätigung nötig | f `test_abnahme_k03_ohne_treffer_keine_bestaetigung_noetig` | grün | |
| K-04 | Verkauf und Externe Akquise legen nicht direkt an, Innendienst schon | f `test_abnahme_k04_verkauf_und_akquise_duerfen_nicht_direkt_anlegen` | grün | |
| K-04 | Verkäufer reicht Vorschlag ein, Firma entsteht erst nach Freigabe durch Innendienst; Verkäufer kann nicht selbst freigeben | f `test_abnahme_k04_vorschlag_wird_vom_innendienst_freigegeben` | grün | |
| K-04 | Abgelehnter Vorschlag legt keine Firma an, Antragsteller sieht Ergebnis | f `test_abnahme_k04_abgelehnter_vorschlag_legt_keine_firma_an` | grün | |
| K-04 | Innendienst wird über offenen Vorschlag benachrichtigt | f `test_abnahme_k04_innendienst_wird_benachrichtigt` | grün | |
| K-04 | Anlagerecht ist je Person steuerbar (1–2 Personen) | f `test_abnahme_k04_nur_wenige_personen_mit_anlagerecht` | grün | |
| K-05 | Beliebig viele Ansprechpartner je Firma (22 angelegt, alle gelistet) | k `test_abnahme_k05_zwanzig_ansprechpartner_je_firma` | grün | |
| K-06 | Jede Gesellschaft eigener Kunde mit Feld „gehört zu Konzern“, Filter je Konzern | k `test_abnahme_k06_gesellschaften_eigene_kunden_mit_konzernfeld` | grün | |
| K-06 | Konzern nicht doppelt (Name ohne Rechtsform) | k `test_abnahme_k06_konzern_doppelt_gesperrt` | grün | |
| K-06 | Konzernumsatz auswertbar | k `test_abnahme_k06_konzernumsatz_auswertbar` | **rot (offen)** | `GET /auswertungen/umsatz-marge?gruppe=konzern` → 404; laut API-Vertrag folgt es mit W-02 |
| K-07 | Person wechselt zur neuen Firma (dieselbe Person, Mobilnummer wandert mit, alte Beschäftigung beendet, bei alter Firma nur unter „ehemalige“), Verlauf bleibt bei der alten Firma | k `test_abnahme_k07_firmenwechsel_person_geht_mit_verlauf_bleibt` | grün | |
| K-08 | Fünf Status vorhanden und speicherbar | k `test_abnahme_k08_alle_status_vorhanden_und_speicherbar` | grün | |
| K-08 | „Nächster Kontakt“ und Status Pflicht (Anlage und Änderung) | k `test_abnahme_k08_naechster_kontakt_und_status_pflicht` | grün | |
| K-09 | Nur fällige, aktive Firmen; sortiert nach Status, Angebote zuerst, innerhalb am längsten fällig zuerst | k `test_abnahme_k09_heute_anrufen_faellige_angebote_zuerst` | grün | API; Ansicht = Prüfschritt Frontend |
| K-09 | Liste je Betreuer | k `test_abnahme_k09_heute_anrufen_je_betreuer` | grün | |
| K-10 | Manuelle Notizen im Kontaktverlauf, neueste zuerst, korrigierbar | k `test_abnahme_k10_manuelle_notiz_im_verlauf` | grün | |
| K-10 | Leere Notiz abgelehnt | k `test_abnahme_k10_leere_notiz_abgelehnt` | grün | |
| K-11 | Klassifizierung A/B/C speicherbar und filterbar, andere Werte abgelehnt | k `test_abnahme_k11_klassifizierung_abc` | grün | |
| K-12 | Lead-Quelle je Firma (Messe, Website, Planer, Telefonakquise, Partner) | k `test_abnahme_k12_lead_quelle_je_firma` | grün | |
| K-12 | Lead-Quelle je Projekt: alle 5 Quellen speicherbar, änderbar, filterbar, unbekannte abgelehnt, Quelle des Leads geht bei der Umwandlung auf das Projekt über | k `test_abnahme_k12_lead_quelle_je_projekt` | grün | seit Block P; Projekt mit Pflichtfeldern aus P-03/P-08 |
| K-13 | Dokumentenablage je Firma: Hochladen, Liste nur bei dieser Firma, Download unverändert, keine Doppelablage | k `test_abnahme_k13_dokumentenablage_je_firma` | grün | |
| K-14 | Empfangene und gesendete Mails automatisch der Firma (und dem Ansprechpartner) zugeordnet, Verlaufseintrag; Mails ohne bekannte Firma nicht abgelegt | i `test_abnahme_k14_empfangene_und_gesendete_mails_automatisch_zugeordnet` | grün (Testmodus) | Postfach als synthetische JSON-Datei (`M365_TEST_DATEI`); Dateiformat aus den Feldern von `EmailAusgabe` abgeleitet |
| K-14 | Keine Doppelten (gleiche Mail in zwei Postfächern) | i `test_abnahme_k14_keine_doppelten_mails_bei_erneutem_abgleich` | grün (Testmodus) | |
| K-14 | Offene Frage „alle oder nur aus dem System“ als Schalter: `nur_crm` legt fremde Mails nicht ab | i `test_abnahme_k14_schalter_nur_crm_mails` | grün (Testmodus) | Entscheidung Samuels weiter offen |
| K-14 | `nur_crm`: Antwort auf eine aus dem CRM gesendete Mail wird abgelegt | i `test_abnahme_k14_nur_crm_legt_antwort_auf_crm_mail_ab` | grün (Testmodus) | |
| K-14 | Echte Anbindung konfigurierbar (Graph → 503) | i `test_abnahme_k14_echte_anbindung_nicht_konfiguriert` | grün | echte Outlook-Anbindung: nur mit echter Anbindung |
| K-15 | KI-Zusammenfassung einer Notiz in den Verlauf, ohne Gesundheitsangaben | i `test_abnahme_k15_ki_zusammenfassung_in_den_verlauf` | grün (Testmodus) | |
| K-15 | Sprachnotiz landet mit Zusammenfassung im Verlauf | i `test_abnahme_k15_sprachnotiz_landet_mit_zusammenfassung_im_verlauf` | grün (Testmodus) | |
| K-15 | KI-Dienst konfigurierbar (ollama → 503) | i `test_abnahme_k15_ki_dienst_nicht_konfiguriert` | grün | Qualität mit echter KI: nur mit echter Anbindung |
| K-16 | Name eingeben → Daten vorgeschlagen, UID über EU-Prüfung, nichts angelegt bis Mensch bestätigt; Übernahme legt an | i `test_abnahme_k16_vorschlag_aus_dem_internet_mit_uid_pruefung` | grün (Testmodus) | |
| K-16 | Website eingeben → Vorschlag | i `test_abnahme_k16_suche_nach_website` | grün (Testmodus) | |
| K-16 | Vorhandene UID als Dublette gemeldet (K-02) | i `test_abnahme_k16_vorhandene_uid_wird_als_dublette_gemeldet` | grün (Testmodus) | |
| K-16 | Verkauf übernimmt als Vorschlag zur Freigabe (K-04), VIES-Ergebnis dabei | i `test_abnahme_k16_verkauf_reicht_vorschlag_ein` | grün (Testmodus) | |
| K-16 | EU-UID-Prüfung gültig/ungültig | i `test_abnahme_k16_eu_uid_pruefung` | grün (Testmodus) | |
| K-16 | VIES und Web-Recherche konfigurierbar (→ 503) | i `test_abnahme_k16_echte_dienste_nicht_konfiguriert` | grün | echte Dienste: nur mit echter Anbindung |
| K-17 | Anrufer erkannt (Person über Mobilnummer, Zentrale mit unbekannter Durchwahl, Nebenstelle → Verkäufer) | i `test_abnahme_k17_anrufer_wird_erkannt` | grün (Testmodus) | |
| K-17 | Ereignis ohne gültiges Geheimnis abgelehnt | i `test_abnahme_k17_ereignis_ohne_geheimnis_abgelehnt` | grün | |
| K-17 | Klick zum Wählen (Test-Adapter, `tel:`-Link; echte Anlage → 503) | i `test_abnahme_k17_klick_zum_waehlen` | grün (Testmodus) | |
| K-17 | Telefonnotiz als Verlaufseintrag Art Telefon beim erkannten Anrufer | i `test_abnahme_k17_telefonnotiz_im_verlauf` | grün (Testmodus) | echte Telefonanlage: nur mit echter Anbindung |
| K-18 | Karte mit Fähnchen je Kunde: aktiv, Besuch fällig, inaktiv (Besuch setzt fällig zurück), Filter | i `test_abnahme_k18_karte_mit_faehnchen_je_kunde` | grün (Testmodus) | Anzeige der Karte = Prüfschritt Frontend |
| K-18 | Routenvorschlag: alle Stopps, sinnvolle Reihenfolge, deterministisch, Tour speicherbar | i `test_abnahme_k18_routenvorschlag` | grün (Testmodus) | |
| K-18 | Routing konfigurierbar (osrm → 503) | i `test_abnahme_k18_routing_nicht_konfiguriert` | grün | echtes Geocoding/Routing: nur mit echter Anbindung |
| K-19 | Serien-E-Mail an Zielgruppe (Firmentyp), Platzhalter, ohne Einwilligung ausgeschlossen, Versand, Verlaufseintrag, kein zweiter Versand | i `test_abnahme_k19_serienmail_an_zielgruppe` | grün (Testmodus) | |
| K-19 | Abmelde-Link wirkt, unbekannter Platzhalter abgelehnt | i `test_abnahme_k19_abmeldung_und_platzhalter` | grün (Testmodus) | |
| K-19 | Mailversand konfigurierbar (graph → 503) | i `test_abnahme_k19_mailversand_nicht_konfiguriert` | grün | echter Versand: nur mit echter Anbindung |
| K-20 | Website-Anfrage wird automatisch Lead (Kanal/Quelle Website), keine Doppelten, Innendienst benachrichtigt | i `test_abnahme_k20_website_anfrage_wird_automatisch_lead` | grün (Testmodus) | |
| K-20 | Falsche Signatur abgelehnt, kein Lead | i `test_abnahme_k20_falsche_signatur_abgelehnt` | grün | |
| K-20 | Lead wird Firma, Lead-Quelle übernommen, Anfrage im Verlauf | i `test_abnahme_k20_lead_wird_firma` | grün | |
| K-20 | Ohne Geheimnis → 503 | i `test_abnahme_k20_ohne_geheimnis_nicht_konfiguriert` | grün | echte Website: nur mit echter Anbindung |
| K-21 | Beispielsatz: Firma erkannt; Notiz, neuer Ansprechpartner (Herr Z, Einkaufsleiter), Tipp als Lead (Y, „baut neue Halle“, Kundentipp, Tippgeber X), nächster Kontakt im März | s `test_abnahme_k21_beispielsatz_wird_vollstaendig_zugeordnet` | grün (Testmodus) | |
| K-21 | Vor dem Speichern Zusammenfassung zum Vorlesen mit Rückfrage; nichts gespeichert | s `test_abnahme_k21_vor_dem_speichern_zusammenfassung_und_nichts_gespeichert` | grün | |
| K-21 | Nach Bestätigung: Notiz im Verlauf, Lead „Kundentipp“ mit Tippgeber, nächster Kontakt März, Ansprechpartner nur als Vorschlag zur Freigabe (K-04), nach Freigabe angelegt | s `test_abnahme_k21_nach_bestaetigung_alles_zugeordnet` | grün | |
| K-21 | Geänderte Ansprechpartner als Änderungsvorschlag, wirksam erst nach Freigabe | s `test_abnahme_k21_geaenderter_ansprechpartner_als_aenderungsvorschlag` | grün | |
| K-21 | Geschäftlich relevante Privatangaben (Pension, Nachfolger) bleiben | s `test_abnahme_k21_geschaeftlich_relevante_privatangaben_bleiben` | grün | |
| K-21 | Gesundheit nicht gespeichert: nicht im Entwurf, nicht in Zusammenfassung, nirgends in der Datenbank; nur Kategorie gemeldet | s `test_abnahme_k21_gesundheit_wird_nicht_gespeichert` | grün | |
| K-21 | Andere sensible Daten (Gewerkschaft) nicht gespeichert | s `test_abnahme_k21_andere_sensible_daten_nicht_gespeichert` | grün | |
| K-21 | Nutzer korrigiert vor dem Speichern, gespeichert wird die Korrektur | s `test_abnahme_k21_nutzer_korrigiert_vor_dem_speichern` | grün | |
| K-21 | Firma nicht erkannt → Hinweis, Speichern erst nach Auswahl | s `test_abnahme_k21_firma_nicht_erkannt_nutzer_waehlt` | grün | |
| K-21 | Verwerfen speichert nichts | s `test_abnahme_k21_verwerfen_speichert_nichts` | grün | |
| K-21 | Doppelt bestätigen bzw. denselben Tipp erneut erzählen erzeugt keine Doppeleinträge | s `test_abnahme_k21_doppelt_bestaetigen_speichert_nicht_doppelt` | grün | |
| K-21 | Abgelaufener Entwurf nicht mehr bestätigbar | s `test_abnahme_k21_abgelaufener_entwurf` | grün | |
| K-21 | Fremder Entwurf unsichtbar | s `test_abnahme_k21_fremder_entwurf_unsichtbar` | grün | |
| K-21 | Rechte des Nutzers gelten (Externe Akquise: 403, nichts gespeichert) | s `test_abnahme_k21_rechte_des_nutzers_gelten` | grün | |
| K-21 | Knopf „Sprachnotiz“: Aufnahme mit derselben Auswertung, Audio nicht abgelegt | s `test_abnahme_k21_knopf_sprachnotiz_mit_audio_gleiche_auswertung` | grün (Testmodus, API) | Knopf in der mobilen Oberfläche = Prüfschritt Frontend |
| K-21 | Sprachnotiz auf der Firmenseite (Firma vorgegeben) | s `test_abnahme_k21_sprachnotiz_auf_der_firmenseite` | grün | |
| K-21 | KI und Transkription konfigurierbar (→ 503) | s `test_abnahme_k21_ki_dienst_nicht_konfiguriert` | grün | freie Sprache mit echter KI/Whisper: nur mit echter Anbindung |
| K-21 | Über Claude (MCP): Beispielsatz, Zusammenfassung, Verwerfen/Bestätigen | m `test_abnahme_t08_k21_besuch_erfassen_per_claude` | grün (Protokoll) | Vorlesen in der Claude-App: nur mit echter Anbindung |
| T-08 | MCP-Server bietet alle 7 Werkzeuge, lesende als read-only gekennzeichnet | m `test_abnahme_t08_mcp_werkzeuge_vorhanden` | grün | echter MCP-Server über Streamable HTTP |
| T-08 | Lesen: Firma suchen, Verlauf lesen, fällige Kunden | m `test_abnahme_t08_mcp_lesen` | grün | |
| T-08 | Schreiben (Notiz, Ansprechpartner vorschlagen, Lead, nächster Kontakt) erst nach Bestätigung | m `test_abnahme_t08_mcp_schreiben_erst_nach_bestaetigung` | grün | |
| T-08 | API-Fehler (fehlendes Recht) als Werkzeugfehler, nichts gespeichert | m `test_abnahme_t08_mcp_fehler_der_api_als_werkzeugfehler` | grün | |
| T-08 | MCP-Token schreibt nur über Entwürfe (direkte Schreibaufrufe 403) | m `test_abnahme_t08_mcp_token_schreibt_nur_ueber_entwurf` | grün | |
| T-08 | MCP-Token entscheidet keine Freigaben, auch wenn die Person es darf | m `test_abnahme_t08_mcp_token_entscheidet_keine_freigaben` | grün | |
| T-08 | Mit den Rechten des Nutzers (fehlendes Recht → 403) | m `test_abnahme_t08_mcp_mit_rechten_des_nutzers` | grün | |
| T-08 | Mit der Sichtbarkeit des Nutzers (R-02 → 404) | m `test_abnahme_t08_mcp_sichtbarkeit_des_nutzers` | grün | |
| T-08 | Ohne gültiges Token kein Zugriff | m `test_abnahme_t08_ohne_token_kein_zugriff` | grün | Anmeldung der Claude-Apps per OAuth 2.1: Phase 6 |

## Rote Befunde

1. **K-06 Konzernumsatz** – erwartet: Umsatz je Konzern auswertbar (z. B. `GET /api/v1/auswertungen/umsatz-marge?gruppe=konzern` → 200).
   Tatsächlich: 404 `nicht_gefunden`. Laut API-Vertrag geplant mit W-02. K-06 bleibt offen bis dahin.
2. **K-12 Lead-Quelle je Projekt – erledigt mit Block P (22.12.2026).** Der ursprüngliche Test legte ein Projekt nur mit
   Name, Lead-Quelle und Firma an und bekam 422 (`phase` fehlt). Das ist kein Fehler: P-03 verlangt eine Phase je Projekt,
   P-08 eine Pflicht-Wiedervorlage je offenem Projekt in der Liste „je Verkäufer“, also auch einen Verantwortlichen.
   Der Test sendet jetzt `phase: anfrage`, `verantwortlich_id` und `wiedervorlage_am` mit. K-12 selbst ist nicht
   abgeschwächt: geprüft werden alle 5 Quellen je Projekt, Änderung, Filter, Ablehnung unbekannter Werte und die
   Übernahme der Quelle bei der Lead-Umwandlung. Ergebnis grün.

## Nur mit echter Anbindung prüfbar (fehlende Zugangsdaten)

| Kennung | Dienst | Was fehlt |
|---|---|---|
| K-14 | Microsoft 365 / Outlook (Graph) | App-Registrierung (Tenant-ID, Client-ID, Secret), Postfächer |
| K-15, K-21 | KI-Dienst (Ollama oder Anthropic) | Entscheidung, URL/Modell bzw. API-Key; Qualität der Auswertung freier Sprache |
| K-21 | Transkription (Whisper lokal) | Dienst und URL |
| K-21, T-08 | Claude-Apps (Handy/Desktop, Sprachmodus) | OAuth 2.1 (Phase 6), öffentliche URL des MCP-Servers; Vorlesen/Bestätigen im echten Gespräch |
| K-16 | VIES (EU-UID-Prüfung), Web-Recherche | VIES-URL (öffentlich), Recherche-Dienst |
| K-17 | Telefonanlage | Anlagentyp, Ereignis-Webhook, Wähl-Schnittstelle, Nebenstellen |
| K-18 | Geocoding (Nominatim), Routing (OSRM), Kartenkacheln | Dienst-URLs |
| K-19 | Mailversand (SMTP oder Graph) | SMTP-Host/Zugang bzw. Graph, Absenderadresse |
| K-20 | Website-Formular | Website-System, gemeinsames Geheimnis, Feldnamen |

## Prüfschritte Frontend (nicht über die API prüfbar)

- K-03: Vorschläge erscheinen im Formular schon beim Tippen, Bestätigungsdialog.
- K-09: Ansicht „Heute anrufen“ am PC und Handy.
- K-18: Karte mit Fähnchen und Route im Browser.
- K-21: Knopf „Sprachnotiz“ in der mobilen Oberfläche (Aufnahme, Zusammenfassung, Bestätigen/Korrigieren).

## Hinweise zum Vertrag

- `POST /mailings` verlangt das Feld `zielgruppe` (fehlt es → 422 `validierung`); der Vertrag nennt nur dessen Inhalt
  als optional. Kein Befund gegen die Anforderung, aber im Vertrag präzisieren.
- Das Format von `M365_TEST_DATEI` steht nicht im Vertrag; der Test nutzt die Felder von `EmailAusgabe` (Mailtext-Feld
  unbekannt, daher ohne Text).

## Prüfung der Oberfläche im Browser (orchestrator, 22.12.2026)

Echtes Backend (Migration 0002) und Vite-Dev-Server, Daten nur synthetisch. Geprüft im In-App-Browser, Handy-Größe 375×812 und PC-Größe.

| Kennung | Schritt | Ergebnis |
|---|---|---|
| K-09 | TVK, Startseite „Heute anrufen“ (Handy) mit 4 fälligen Firmen | Reihenfolge Angebot, Chance, Interesse, Kontakt halten; Telefon als Knopf |
| K-21 | TVK, Knopf „Sprachnotiz“ (Handy), Beispielsatz aus K-21 mit Gesundheitsangabe eingetippt, „Auswerten“ | Zusammenfassung mit 4 Aktionen, „Angabe zur Gesundheit“ als nicht übernommen gemeldet, Hinweis „ohne Bestätigung wird nichts gespeichert“ |
| K-21 | „Bestätigen und speichern“ | Notiz im Verlauf, Ansprechpartner zur Freigabe, Lead angelegt, nächster Kontakt 01.03.2027. Verlauf über die API enthält „Knie“ nicht |
| K-04, K-21 | TID, Freigaben → Neue Ansprechpartner → „Freigeben“ | Herr Beispielmann (Einkaufsleiter) erscheint unter Testbau Nord → Ansprechpartner |
| K-10, K-15 | Firmendetail → Verlauf | Besuchsnotiz mit KI-Zusammenfassung (Testadapter), Knopf „Neu zusammenfassen“ |
| K-12, K-21 | Leads → Hallenbau Süd | Quelle Kundentipp, Tippgeber Testbau Nord GmbH als Link, Dialog „Umwandeln“ (vorhandene oder neue Firma) öffnet sich |
| K-18 | Karte (Handy) → „Koordinaten ergänzen“ | 4 Fähnchen auf der Karte, Legende aktiv/fällig/inaktiv, Tourplanung sichtbar |
| K-03, K-04 | TVK, „Firma vorschlagen“ (Menü heißt ohne Recht so), Name „Testbau Nord“ getippt | Hinweis „Eine ähnliche Firma gefunden“ und Pflicht-Checkbox zur Bestätigung |
| K-14 | Firmendetail → E-Mails | Postfach-Status, Ablage-Modus `nur_crm` angezeigt, Testmodus gekennzeichnet |
| K-17 | Anrufe → Testanruf mit 0732 1004020 | Anruf als Testanruf erkannt: Testbau Nord GmbH, Knopf Telefonnotiz |
| K-19 | Mailings | Ansicht mit Mailings und Textvorlagen lädt ohne Fehler |

Keine Fehler in der Browser-Konsole während der Prüfung. Die 401/404 stammen von einem früheren Seitenaufruf vor der Anmeldung.

Noch offen für die Abnahme der Oberfläche: Playwright-Tests in Handy-Größe (T-07, Architektur Zeile 15) als wiederholbarer Nachweis statt Handprüfung. Lead-Umwandlung, Dokument-Upload und Mailing-Versand sind in der Oberfläche nur geöffnet, nicht bis zum Speichern durchgeführt. Über die API sind sie geprüft.
