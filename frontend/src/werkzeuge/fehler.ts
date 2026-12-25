// API-Fehlercodes -> Text aus der Sprachdatei (T-04). Unbekannte Codes: deutsche Server-Meldung.
import i18next, { type TFunction } from 'i18next';
import { ApiFehler } from '../api/client';

/** Schlüssel je Fehlercode laut API-Vertrag. Alle Werte stehen in de.json (Test in fehler.test.ts). */
export const FEHLER_SCHLUESSEL: Readonly<Record<string, string>> = {
  keine_berechtigung: 'fehler.api.keine_berechtigung',
  // Block W [W-01] [W-03] [W-05]
  team_vorhanden: 'fehler.api.team_vorhanden',
  team_in_verwendung: 'fehler.api.team_in_verwendung',
  monat_ausserhalb_gj: 'fehler.api.monat_ausserhalb_gj',
  kein_verkaeufer: 'fehler.api.kein_verkaeufer',
  zu_viele_zeilen: 'fehler.api.zu_viele_zeilen',
  bericht_vorhanden: 'fehler.api.bericht_vorhanden',
  bericht_versendet: 'fehler.api.bericht_versendet',
  monat_nicht_abgeschlossen: 'fehler.api.monat_nicht_abgeschlossen',
  // Block R, Teil 3 [T-06]
  bereits_anonymisiert: 'fehler.api.bereits_anonymisiert',
  bestaetigung_falsch: 'fehler.api.bestaetigung_falsch',
  nicht_gefunden: 'fehler.api.nicht_gefunden',
  validierung: 'fehler.api.validierung',
  konflikt: 'fehler.api.konflikt',
  serverfehler: 'fehler.api.serverfehler',
  auswahlwert_unbekannt: 'fehler.api.auswahlwert_unbekannt',
  uid_ungueltig: 'fehler.api.uid_ungueltig',
  firmenbuchnummer_ungueltig: 'fehler.api.firmenbuchnummer_ungueltig',
  konzern_unbekannt: 'fehler.api.konzern_unbekannt',
  benutzer_unbekannt: 'fehler.api.benutzer_unbekannt',
  firma_unbekannt: 'fehler.api.firma_unbekannt',
  person_unbekannt: 'fehler.api.person_unbekannt',
  vorschlag_ungueltig: 'fehler.api.vorschlag_ungueltig',
  freigabetyp_nicht_unterstuetzt: 'fehler.api.freigabetyp_nicht_unterstuetzt',
  dublette_uid: 'fehler.api.dublette_uid',
  dublette_firmenbuchnummer: 'fehler.api.dublette_firmenbuchnummer',
  dublette_gemeinde: 'fehler.api.dublette_gemeinde',
  aehnliche_firmen: 'fehler.api.aehnliche_firmen',
  vorschlag_vorhanden: 'fehler.api.vorschlag_vorhanden',
  freigabe_entschieden: 'fehler.api.freigabe_entschieden',
  datei_fehlt: 'fehler.api.datei_fehlt',
  beschaeftigung_vorhanden: 'fehler.api.beschaeftigung_vorhanden',
  person_in_verwendung: 'fehler.api.person_in_verwendung',
  konzern_vorhanden: 'fehler.api.konzern_vorhanden',
  dokument_doppelt: 'fehler.api.dokument_doppelt',
  datei_zu_gross: 'fehler.api.datei_zu_gross',
  bezug_fehlt: 'fehler.api.bezug_fehlt',
  inhalt_fehlt: 'fehler.api.inhalt_fehlt',
  datei_leer: 'fehler.api.datei_leer',
  zeitraum_ungueltig: 'fehler.api.zeitraum_ungueltig',
  keine_aktuelle_beschaeftigung: 'fehler.api.keine_aktuelle_beschaeftigung',
  beschaeftigung_angeben: 'fehler.api.beschaeftigung_angeben',
  gleiche_firma: 'fehler.api.gleiche_firma',
  // Scheibe C [K-21] [K-12] [T-08]
  mcp_nur_ueber_entwurf: 'fehler.api.mcp_nur_ueber_entwurf',
  entwurf_abgelaufen: 'fehler.api.entwurf_abgelaufen',
  entwurf_nicht_offen: 'fehler.api.entwurf_nicht_offen',
  ansprechpartner_vorhanden: 'fehler.api.ansprechpartner_vorhanden',
  beschaeftigung_beendet: 'fehler.api.beschaeftigung_beendet',
  lead_umgewandelt: 'fehler.api.lead_umgewandelt',
  audio_zu_gross: 'fehler.api.audio_zu_gross',
  audio_format_unbekannt: 'fehler.api.audio_format_unbekannt',
  eingabe_fehlt: 'fehler.api.eingabe_fehlt',
  aktion_ungueltig: 'fehler.api.aktion_ungueltig',
  firma_fehlt: 'fehler.api.firma_fehlt',
  entwurf_leer: 'fehler.api.entwurf_leer',
  ki_nicht_konfiguriert: 'fehler.api.ki_nicht_konfiguriert',
  transkription_nicht_konfiguriert: 'fehler.api.transkription_nicht_konfiguriert',
  // Block K, Prio 2 [K-14] bis [K-20]
  email_fehlt: 'fehler.api.email_fehlt',
  nicht_verbunden: 'fehler.api.nicht_verbunden',
  m365_nicht_konfiguriert: 'fehler.api.m365_nicht_konfiguriert',
  kein_text: 'fehler.api.kein_text',
  nummer_ungueltig: 'fehler.api.nummer_ungueltig',
  nur_im_testmodus: 'fehler.api.nur_im_testmodus',
  telefon_nicht_konfiguriert: 'fehler.api.telefon_nicht_konfiguriert',
  uid_pruefung_passt_nicht: 'fehler.api.uid_pruefung_passt_nicht',
  vies_nicht_konfiguriert: 'fehler.api.vies_nicht_konfiguriert',
  recherche_nicht_konfiguriert: 'fehler.api.recherche_nicht_konfiguriert',
  lead_verworfen: 'fehler.api.lead_verworfen',
  freigabe_offen: 'fehler.api.freigabe_offen',
  umwandlung_ungueltig: 'fehler.api.umwandlung_ungueltig',
  platzhalter_unbekannt: 'fehler.api.platzhalter_unbekannt',
  vorlage_unbekannt: 'fehler.api.vorlage_unbekannt',
  mailing_nicht_offen: 'fehler.api.mailing_nicht_offen',
  mailversand_nicht_konfiguriert: 'fehler.api.mailversand_nicht_konfiguriert',
  stopp_doppelt: 'fehler.api.stopp_doppelt',
  geo_nicht_konfiguriert: 'fehler.api.geo_nicht_konfiguriert',
  routing_nicht_konfiguriert: 'fehler.api.routing_nicht_konfiguriert',
  // Block P, Scheibe A [P-01] [P-03] [P-04] [P-07] [P-08] [P-11]
  verantwortlich_fehlt: 'fehler.api.verantwortlich_fehlt',
  wiedervorlage_fehlt: 'fehler.api.wiedervorlage_fehlt',
  verlustgrund_fehlt: 'fehler.api.verlustgrund_fehlt',
  beteiligung_doppelt: 'fehler.api.beteiligung_doppelt',
  rechnungsempfaenger_mehrfach: 'fehler.api.rechnungsempfaenger_mehrfach',
  ansprechpartner_ungueltig: 'fehler.api.ansprechpartner_ungueltig',
  provision_summe_ungueltig: 'fehler.api.provision_summe_ungueltig',
  provision_doppelt: 'fehler.api.provision_doppelt',
  // Block P, Scheibe B [P-10] [P-12] [P-14]
  rechnung_doppelt: 'fehler.api.rechnung_doppelt',
  projekt_unbekannt: 'fehler.api.projekt_unbekannt',
  beginn_fehlt: 'fehler.api.beginn_fehlt',
  // Block P, Scheibe C [P-18] [R-03]
  lieferung_unbekannt: 'fehler.api.lieferung_unbekannt',
  liste_nicht_erweiterbar: 'fehler.api.liste_nicht_erweiterbar',
  auswahlwert_doppelt: 'fehler.api.auswahlwert_doppelt',
  // Block A [A-01] bis [A-08] [R-02]
  ek_recht_noetig: 'fehler.api.ek_recht_noetig',
  angebot_gesperrt: 'fehler.api.angebot_gesperrt',
  angebot_status: 'fehler.api.angebot_status',
  status_wechsel_unzulaessig: 'fehler.api.status_wechsel_unzulaessig',
  angebot_nicht_loeschbar: 'fehler.api.angebot_nicht_loeschbar',
  mindestmarge_freigabe_noetig: 'fehler.api.mindestmarge_freigabe_noetig',
  keine_freigabe_noetig: 'fehler.api.keine_freigabe_noetig',
  freigabe_veraltet: 'fehler.api.freigabe_veraltet',
  bereits_exportiert: 'fehler.api.bereits_exportiert',
  bereits_versendet: 'fehler.api.bereits_versendet',
  bereits_angenommen: 'fehler.api.bereits_angenommen',
  nicht_annehmbar: 'fehler.api.nicht_annehmbar',
  abgelaufen: 'fehler.api.abgelaufen',
  nachfass_ende: 'fehler.api.nachfass_ende',
  pdf_vorhanden: 'fehler.api.pdf_vorhanden',
  artikel_doppelt: 'fehler.api.artikel_doppelt',
  aehnliche_artikel: 'fehler.api.aehnliche_artikel',
  lexware_nummer_doppelt: 'fehler.api.lexware_nummer_doppelt',
  profil_benutzt: 'fehler.api.profil_benutzt',
  name_doppelt: 'fehler.api.name_doppelt',
  code_doppelt: 'fehler.api.code_doppelt',
  preis_fehlt: 'fehler.api.preis_fehlt',
  faktor_ohne_ek: 'fehler.api.faktor_ohne_ek',
  vertriebsweg_fehlt: 'fehler.api.vertriebsweg_fehlt',
  ansprechpartner_falsche_firma: 'fehler.api.ansprechpartner_falsche_firma',
  keine_positionen: 'fehler.api.keine_positionen',
  empfaenger_fehlt: 'fehler.api.empfaenger_fehlt',
  anhang_unbekannt: 'fehler.api.anhang_unbekannt',
  zeichen_nicht_darstellbar: 'fehler.api.zeichen_nicht_darstellbar',
  quelle_unbekannt: 'fehler.api.quelle_unbekannt',
  format_unbekannt: 'fehler.api.format_unbekannt',
  profil_fehlt: 'fehler.api.profil_fehlt',
  kein_pdf: 'fehler.api.kein_pdf',
  pdf_leer: 'fehler.api.pdf_leer',
  artikel_unbekannt: 'fehler.api.artikel_unbekannt',
  produktgruppe_unbekannt: 'fehler.api.produktgruppe_unbekannt',
  wert_pflicht: 'fehler.api.wert_pflicht',
  adapter_nicht_konfiguriert: 'fehler.api.adapter_nicht_konfiguriert',
  mailversand_fehlgeschlagen: 'fehler.api.mailversand_fehlgeschlagen',
  // Block B [B-01] [B-02] [B-03] [P-18] [P-10]
  bestellung_storniert: 'fehler.api.bestellung_storniert',
  bestellung_hat_lieferungen: 'fehler.api.bestellung_hat_lieferungen',
  keine_lieferung: 'fehler.api.keine_lieferung',
  bestellung_geliefert: 'fehler.api.bestellung_geliefert',
  lieferschein_doppelt: 'fehler.api.lieferschein_doppelt',
  lieferung_in_reklamation: 'fehler.api.lieferung_in_reklamation',
  bestellung_vorhanden: 'fehler.api.bestellung_vorhanden',
  kein_lieferant: 'fehler.api.kein_lieferant',
  kunde_nicht_beteiligt: 'fehler.api.kunde_nicht_beteiligt',
  projekt_verloren: 'fehler.api.projekt_verloren',
  angebot_passt_nicht: 'fehler.api.angebot_passt_nicht',
  geschaeftsjahr_wechsel: 'fehler.api.geschaeftsjahr_wechsel',
  anteil_zu_hoch: 'fehler.api.anteil_zu_hoch',
  lieferdatum_vor_bestellung: 'fehler.api.lieferdatum_vor_bestellung',
  garantie_monate_fehlt: 'fehler.api.garantie_monate_fehlt',
  lieferung_passt_nicht: 'fehler.api.lieferung_passt_nicht',
  bestellung_unbekannt: 'fehler.api.bestellung_unbekannt',
  bestellung_passt_nicht: 'fehler.api.bestellung_passt_nicht',
  verkaeufer_fehlt: 'fehler.api.verkaeufer_fehlt',
  // Block R [R-01] [R-02] [R-03]
  letzter_admin: 'fehler.api.letzter_admin',
  selbst_deaktivieren: 'fehler.api.selbst_deaktivieren',
  kuerzel_vergeben: 'fehler.api.kuerzel_vergeben',
  email_vergeben: 'fehler.api.email_vergeben',
  rollenvorlage_unbekannt: 'fehler.api.rollenvorlage_unbekannt',
  team_unbekannt: 'fehler.api.team_unbekannt',
  recht_unbekannt: 'fehler.api.recht_unbekannt',
  recht_doppelt: 'fehler.api.recht_doppelt',
  passwort_falsch: 'fehler.api.passwort_falsch',
  feld_vorhanden: 'fehler.api.feld_vorhanden',
  feld_unveraenderlich: 'fehler.api.feld_unveraenderlich',
  feld_in_verwendung: 'fehler.api.feld_in_verwendung',
  feldcode_reserviert: 'fehler.api.feldcode_reserviert',
  auswahlliste_unbekannt: 'fehler.api.auswahlliste_unbekannt',
  liste_vorhanden: 'fehler.api.liste_vorhanden',
  systemwert_gesperrt: 'fehler.api.systemwert_gesperrt',
  reihenfolge_fest: 'fehler.api.reihenfolge_fest',
  zusatzfeld_unbekannt: 'fehler.api.zusatzfeld_unbekannt',
  zusatzfeld_inaktiv: 'fehler.api.zusatzfeld_inaktiv',
  zusatzfeld_typ: 'fehler.api.zusatzfeld_typ',
  zusatzfeld_pflicht: 'fehler.api.zusatzfeld_pflicht',
};

/** [A-02] Gründe von 422 preis_fehlt (details.grund) */
export const PREIS_FEHLT_GRUND: Readonly<Record<string, string>> = {
  ohne_produktgruppe: 'fehler.preisFehltGrund.ohne_produktgruppe',
  faktor_fehlt: 'fehler.preisFehltGrund.faktor_fehlt',
  ek_fehlt: 'fehler.preisFehltGrund.ek_fehlt',
};

/** Feldnamen in details.feld (Block B) */
const FELD_SCHLUESSEL: Readonly<Record<string, string>> = {
  kunde_firma_id: 'fehler.feld.kunde_firma_id',
  lieferant_firma_id: 'fehler.feld.lieferant_firma_id',
  projekt_id: 'fehler.feld.projekt_id',
  verkaeufer_id: 'fehler.feld.verkaeufer_id',
  bestelldatum: 'fehler.feld.bestelldatum',
  liefertermin: 'fehler.feld.liefertermin',
  konditionen: 'fehler.feld.konditionen',
  vk_netto: 'fehler.feld.vk_netto',
  ek_netto: 'fehler.feld.ek_netto',
  firma_id: 'fehler.feld.firma_id',
  status: 'fehler.feld.status',
  angebot_id: 'fehler.feld.angebot_id',
};

function betragText(wert: number): string {
  return new Intl.NumberFormat(i18next.language || 'de', { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 }).format(wert);
}

/** Felder mit Jahresgrenzen (Ergänzung backend Block B) -> Text */
const JAHR_GRENZEN: Readonly<Record<string, string>> = {
  gj: 'fehler.grenzen.gj',
  stichtag: 'fehler.grenzen.stichtag',
  lieferdatum: 'fehler.grenzen.lieferdatum',
  bestelldatum: 'fehler.grenzen.bestelldatum',
  datum_von: 'fehler.grenzen.datumFilter',
  datum_bis: 'fehler.grenzen.datumFilter',
};

/** Ohne JSON-Antwort (z. B. 413 vom Proxy) zählt der HTTP-Status. */
const STATUS_CODE: Readonly<Record<number, string>> = {
  403: 'keine_berechtigung',
  404: 'nicht_gefunden',
  413: 'datei_zu_gross',
  415: 'audio_format_unbekannt',
  500: 'serverfehler',
};

export function fehlerCode(fehler: unknown): string | null {
  if (!(fehler instanceof ApiFehler)) {
    return null;
  }
  return fehler.code ?? STATUS_CODE[fehler.status] ?? null;
}

/** Details eines Fehlers als Objekt (oder leeres Objekt). */
export function fehlerDetails(fehler: unknown): Record<string, unknown> {
  if (fehler instanceof ApiFehler && fehler.details && typeof fehler.details === 'object' && !Array.isArray(fehler.details)) {
    return fehler.details as Record<string, unknown>;
  }
  return {};
}

export function fehlerText(t: TFunction, fehler: unknown): string {
  if (!fehler) {
    return '';
  }
  const code = fehlerCode(fehler);
  if (code === 'datei_zu_gross' || code === 'audio_zu_gross') {
    const max = fehlerDetails(fehler).max_bytes;
    const mb = typeof max === 'number' ? Math.round((max / 1024 / 1024) * 10) / 10 : null;
    if (code === 'audio_zu_gross') {
      return mb !== null ? t('fehler.api.audio_zu_gross_mit', { mb }) : t('fehler.api.audio_zu_gross');
    }
    return mb !== null ? t('fehler.api.datei_zu_gross_mit', { mb }) : t('fehler.api.datei_zu_gross');
  }
  if (code === 'provision_summe_ungueltig') {
    const summe = fehlerDetails(fehler).summe;
    if (typeof summe === 'number') {
      return t('fehler.api.provision_summe_ungueltig_mit', { summe });
    }
  }
  if (code === 'preis_fehlt') {
    // [A-02] Position ohne Preis: welche Position und warum (details {pos_nr, grund})
    const d = fehlerDetails(fehler);
    const grund = (typeof d.grund === 'string' && PREIS_FEHLT_GRUND[d.grund]) || 'fehler.preisFehltGrund.unbekannt';
    if (typeof d.pos_nr === 'number') {
      return t('fehler.api.preis_fehlt_mit', { pos: d.pos_nr, grund: t(grund) });
    }
  }
  // Block B [B-01] [B-02] [P-18]: Details aus dem Vertrag (Feld, Summe, vorhandene Bestellung)
  if (code === 'anteil_zu_hoch') {
    const d = fehlerDetails(fehler);
    if (typeof d.summe === 'number' && typeof d.bestellwert === 'number') {
      return t('fehler.api.anteil_zu_hoch_mit', { summe: betragText(d.summe), bestellwert: betragText(d.bestellwert) });
    }
  }
  if (code === 'bestellung_storniert' || code === 'lieferung_passt_nicht') {
    const feld = fehlerDetails(fehler).feld;
    if (typeof feld === 'string') {
      const name = FELD_SCHLUESSEL[feld] ? t(FELD_SCHLUESSEL[feld]) : feld;
      return code === 'bestellung_storniert'
        ? t('fehler.api.bestellung_storniert_mit', { feld: name })
        : t('fehler.api.lieferung_passt_nicht_mit', { feld: name });
    }
  }
  if (code === 'feld_in_verwendung') {
    // [R-03] Löschen eines Feldes mit Werten: Anzahl aus details.anzahl
    const anzahl = fehlerDetails(fehler).anzahl;
    if (typeof anzahl === 'number') return t('fehler.api.feld_in_verwendung_mit', { count: anzahl, anzahl });
  }
  if (code === 'bestellung_vorhanden') {
    const nummer = fehlerDetails(fehler).nummer;
    if (typeof nummer === 'string') {
      return t('fehler.api.bestellung_vorhanden_mit', { nummer });
    }
  }
  // [B-01] [B-02] [B-03] Jahresgrenzen der API: 422 validierung an Datums-/Jahresfeldern verständlich
  if (code === 'validierung' && fehler instanceof ApiFehler && Array.isArray(fehler.details)) {
    for (const eintrag of fehler.details as unknown[]) {
      const e = (eintrag ?? {}) as { feld?: unknown; fehler?: unknown };
      const feld = typeof e.feld === 'string' ? e.feld.replace(/^(query|body)\./, '') : '';
      const grenze = JAHR_GRENZEN[feld];
      if (grenze && (e.fehler === 'greater_than_equal' || e.fehler === 'less_than_equal')) {
        return t(grenze);
      }
    }
  }
  const schluessel = code ? FEHLER_SCHLUESSEL[code] : undefined;
  if (schluessel) {
    return t(schluessel);
  }
  if (fehler instanceof ApiFehler && fehler.code && fehler.message) {
    return fehler.message;
  }
  return t('fehler.api.allgemein');
}

/** 422 validierung: details = [{feld, fehler, hinweis}] -> {feld: hinweis}. */
export function feldFehler(fehler: unknown): Record<string, string> {
  if (!(fehler instanceof ApiFehler) || !Array.isArray(fehler.details)) {
    return {};
  }
  const ergebnis: Record<string, string> = {};
  for (const eintrag of fehler.details as unknown[]) {
    if (eintrag && typeof eintrag === 'object' && 'feld' in eintrag) {
      const e = eintrag as { feld: unknown; hinweis?: unknown; fehler?: unknown };
      const feld = String(e.feld).split('.').pop() ?? String(e.feld);
      const grenze = JAHR_GRENZEN[feld];
      // [B-01] [B-02] [B-03] Jahresgrenze: konkrete Grenzen statt allgemeinem „Der Wert ist zu klein/groß.“
      ergebnis[feld] =
        grenze && (e.fehler === 'greater_than_equal' || e.fehler === 'less_than_equal')
          ? i18next.t(grenze)
          : String(e.hinweis ?? e.fehler ?? '');
    }
  }
  return ergebnis;
}
