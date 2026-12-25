// Synthetische Testdaten für Block W (Auswertungen) nach backend/API-VERTRAG.md „# Block W“. Nur erfundene Werte.
import type { Bericht, BerichtKurz, Forecast, IstSoll, IstSollMonat, LeadQuellen, LeadQuellenWerte, Pipeline, PlanWerte, UmsatzMarge, UmsatzZeile, Verlustgruende } from '../api/auswertungen';
import { betragAnzeigen } from '../seiten/projekt/werkzeug';
import { monateDesGj } from '../seiten/verwaltung/SollWerte';

export const KOPF = { ist_basis: 'auftragseingang' as const, nur_sichtbare_firmen: false, ek_sichtbar: true, nur_eigene: false, stichtag: '2026-12-23' };

export function istSollMonate(gj = 2026): IstSollMonat[] {
  return monateDesGj(gj).map((monat, i) => ({
    monat,
    abgeschlossen: i < 5,
    soll: 25000,
    ist: i <= 5 ? 20000 + i * 1000 : 0,
    auftragseingang: i <= 5 ? 20000 + i * 1000 : 0,
    umsatz_rechnung: i <= 5 ? 11000 + i * 100 : 0,
    vorjahr_ist: i <= 5 ? 18000 : 0,
    vorjahr_auftragseingang: i <= 5 ? 18000 : 0,
    vorjahr_umsatz_rechnung: i <= 5 ? 9000 : 0,
    erreichung_pct: i <= 5 ? 80 + i : null,
  }));
}

export function istSoll(teil: Partial<IstSoll> = {}): IstSoll {
  return {
    ...KOPF,
    gj: 2026,
    vorjahr: 2025,
    vergleich: 'zeitraum',
    zeitraum: { von: '2026-07-01', bis: '2026-12-23' },
    vorjahr_zeitraum: { von: '2025-07-01', bis: '2025-12-23' },
    ebene: 'gesamt',
    benutzer: null,
    team: null,
    summe: {
      soll: 300000,
      soll_bis_stichtag: 143548.39,
      ist: 135000,
      auftragseingang: 135000,
      umsatz_rechnung: 67500,
      vorjahr_ist: 108000,
      vorjahr_auftragseingang: 108000,
      vorjahr_umsatz_rechnung: 54000,
      erreichung_pct: 94.05,
      veraenderung_pct: 25,
    },
    monate: istSollMonate(),
    zeilen: null,
    ...teil,
  };
}

export const EK_WERTE = {
  ek_bestellung: 8000,
  marge_bestellung_eur: 4000,
  marge_bestellung_pct: 33.33,
  anzahl_ohne_ek: 1,
  ek_rechnung: 5000,
  marge_rechnung_eur: 3000,
  marge_rechnung_pct: 37.5,
  marge_rechnung_anzahl_ohne_ek: 0,
  marge_rechnung_anzahl_ohne_umsatz: 0,
};

export function umsatzZeile(teil: Partial<UmsatzZeile>, mitEk = true): UmsatzZeile {
  return {
    art: 'eintrag',
    ist: 12000,
    auftragseingang: 12000,
    anzahl_bestellungen: 3,
    umsatz_rechnung: 8000,
    anzahl_rechnungen: 2,
    ...(mitEk ? EK_WERTE : {}),
    ...teil,
  };
}

export function umsatzMarge(eintraege: UmsatzZeile[], teil: Partial<UmsatzMarge> = {}, mitEk = true): UmsatzMarge {
  const summe = eintraege.reduce(
    (s, z) => ({ ...s, ist: s.ist + z.ist, auftragseingang: s.auftragseingang + z.auftragseingang, umsatz_rechnung: s.umsatz_rechnung + z.umsatz_rechnung, anzahl_bestellungen: s.anzahl_bestellungen + z.anzahl_bestellungen, anzahl_rechnungen: s.anzahl_rechnungen + z.anzahl_rechnungen }),
    { ist: 0, auftragseingang: 0, umsatz_rechnung: 0, anzahl_bestellungen: 0, anzahl_rechnungen: 0, ...(mitEk ? EK_WERTE : {}) },
  );
  return {
    ...KOPF,
    ek_sichtbar: mitEk,
    gruppe: 'verkaeufer',
    zeitraum: { von: '2026-07-01', bis: '2027-06-30' },
    summe,
    eintraege,
    gesamt: eintraege.length,
    seite: 1,
    pro_seite: 50,
    ...teil,
  };
}

/** Betrag wie in der Oberfläche, Leerzeichen normalisiert (toHaveTextContent fasst Leerraum zusammen). */
export function euroText(n: number): string {
  return betragAnzeigen(n, 'de').replace(/\s/g, ' ');
}

// ---------- Teil 2: Forecast, Pipeline, Lead-Quellen, Verlustgründe (W5–W7) ----------
export function planWerte(anzahl: number, mitMarge = true): PlanWerte {
  const w: PlanWerte = { anzahl, budget: anzahl * 10000, gewichteter_umsatz: anzahl * 4000 };
  return mitMarge ? { ...w, erwartete_marge: anzahl * 2500, erwartete_marge_gewichtet: anzahl * 1000 } : w;
}

/** Monate Dezember 2026 bis November 2027 mit 1, 2, 3, … Projekten; Sonderzeilen mit auffällig großen Werten. */
export function forecast(teil: Partial<Forecast> = {}, mitMarge = true): Forecast {
  const monate = ['2026-12', ...Array.from({ length: 11 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}`)];
  return {
    ...KOPF,
    gruppe: 'monat',
    umfang: 'pipeline',
    von: '2026-12',
    bis: '2027-11',
    summe: planWerte(1278, mitMarge),
    zeilen: [
      ...monate.map((monat, i) => ({ art: 'eintrag', monat, ...planWerte(i + 1, mitMarge) })),
      { art: 'ueberfaellig', ...planWerte(300, mitMarge) },
      { art: 'spaeter', ...planWerte(400, mitMarge) },
      { art: 'ohne_monat', ...planWerte(500, mitMarge) },
    ],
    ...teil,
  };
}

export function pipeline(teil: Partial<Pipeline> = {}): Pipeline {
  const phase = (code: string, bezeichnung: string, anzahl: number, ist_pipeline = true) => ({
    phase: { code, bezeichnung },
    ist_pipeline,
    ...planWerte(anzahl),
    anzahl_ueberfaellig: anzahl > 2 ? 1 : 0,
  });
  return {
    ...KOPF,
    phasen: [
      phase('anfrage', 'Anfrage', 5),
      phase('lichtplanung', 'Lichtplanung', 0),
      phase('angebot', 'Angebot', 3),
      phase('verhandlung', 'Verhandlung', 2),
      phase('auftrag', 'Auftrag', 4, false),
      phase('lieferung', 'Lieferung', 1, false),
    ],
    summe_pipeline: { ...planWerte(10), anzahl_ueberfaellig: 2 },
    summe_offen: { ...planWerte(15), anzahl_ueberfaellig: 3 },
    ...teil,
  };
}

const LEAD_WERTE: LeadQuellenWerte = {
  leads: 12, leads_umgewandelt: 5, leads_verworfen: 3, leads_offen: 4, firmen_neu: 4,
  projekte_neu: 6, projekte_gewonnen: 2, projekte_verloren: 1, projekte_offen: 3, gewinnquote_pct: 66.67,
  ist: 40000, auftragseingang: 40000, umsatz_rechnung: 25000,
};

export function leadQuellen(teil: Partial<LeadQuellen> = {}): LeadQuellen {
  return {
    ...KOPF,
    zeitraum: { von: '2026-07-01', bis: '2027-06-30' },
    zeilen: [
      { art: 'eintrag', quelle: { code: 'messe', bezeichnung: 'Messe', aktiv: true }, ...LEAD_WERTE },
      { art: 'eintrag', quelle: { code: 'alt', bezeichnung: 'Alte Quelle', aktiv: false }, ...LEAD_WERTE, gewinnquote_pct: null },
      { art: 'ohne_quelle', ...LEAD_WERTE, leads: 0 },
    ],
    summe: { ...LEAD_WERTE, leads: 24, gewinnquote_pct: 60 },
    ...teil,
  };
}

export function verlustgruende(teil: Partial<Verlustgruende> = {}): Verlustgruende {
  return {
    ...KOPF,
    zeitraum: { von: '2026-07-01', bis: '2027-06-30' },
    summe: { anzahl: 9, budget: 410000, vergabepreis_summe: 150000, anzahl_mit_vergabepreis: 3 },
    je_grund: [
      { art: 'eintrag', grund: { code: 'preis', bezeichnung: 'Preis zu hoch' }, anzahl: 4, budget: 200000, vergabepreis_summe: 90000, anzahl_mit_vergabepreis: 2, anteil_pct: 44.44 },
      { art: 'ohne_grund', anzahl: 5, budget: 210000, vergabepreis_summe: 60000, anzahl_mit_vergabepreis: 1, anteil_pct: 55.56 },
    ],
    je_mitbewerber: [
      { art: 'eintrag', mitbewerber: { code: 'licht_beispiel', bezeichnung: 'Licht Beispiel AG' }, anzahl: 3, budget: 130000, vergabepreis_summe: 90000, anzahl_mit_vergabepreis: 2 },
      { art: 'unbekannt', anzahl: 6, budget: 280000, vergabepreis_summe: 60000, anzahl_mit_vergabepreis: 1 },
    ],
    ...teil,
  };
}

// ---------- Teil 3: Monatsbericht (W8) ----------
export function berichtKurz(teil: Partial<BerichtKurz> = {}): BerichtKurz {
  return {
    id: 4,
    monat: '2026-11',
    zeitraum: { von: '2026-11-01', bis: '2026-11-30' },
    erstellt_am: '2026-12-01T06:30:00+01:00',
    erstellt_von: null,
    versendet_am: '2026-12-01T06:31:00+01:00',
    anzahl_versendet: 2,
    anzahl_ausgelassen: 2,
    anzahl_fehler: 1,
    ki_status: 'ok',
    ki_adapter: 'test',
    ...teil,
  };
}

export function bericht(teil: Partial<Bericht> = {}, mitEk = true): Bericht {
  const tv = { id: 1, kuerzel: 'TV', name: 'Test Verkauf' };
  const verlust = verlustgruende();
  const werte = umsatzZeile({}, mitEk);
  return {
    ...berichtKurz(),
    ist_basis: 'auftragseingang',
    ek_sichtbar: mitEk,
    inhalt: {
      version: 1,
      monat: '2026-11',
      gj: 2026,
      stichtag: '2026-11-30',
      ist_basis: 'auftragseingang',
      ist_soll: {
        monat: { soll: 25000, ist: 24000, auftragseingang: 24000, umsatz_rechnung: 11400, vorjahr_ist: 18000, erreichung_pct: 96 },
        gj_kumuliert: istSoll().summe,
        je_verkaeufer: [{ benutzer: tv, summe: istSoll().summe }],
        je_team: [{ team: { id: 5, name: 'Team Süd' }, summe: istSoll().summe }],
      },
      umsatz_marge: {
        gesamt_monat: werte,
        gesamt_gj: { ...werte, auftragseingang: 135000 },
        top_kunden: [umsatzZeile({ kunde: { id: 7, name: 'Muster Licht GmbH' } }, mitEk)],
        top_konzerne: [umsatzZeile({ konzern: { id: 3, name: 'Muster Holding' } }, mitEk)],
        je_verkaeufer: [umsatzZeile({ verkaeufer: tv }, mitEk)],
      },
      forecast: { naechste_monate: forecast().zeilen.slice(0, 3), je_verkaeufer: [{ art: 'eintrag', verkaeufer: tv, ...planWerte(7) }] },
      pipeline: {
        phasen: pipeline().phasen,
        summe_pipeline: pipeline().summe_pipeline,
        ampel: [{ benutzer: tv, anzahl_pipeline: 1, volumen_pipeline: 1000, volumen_pipeline_gewichtet: 500, anzahl_offen: 1, volumen: 1000, volumen_gewichtet: 500, anzahl_ueberfaellig: 3, rot: true }],
      },
      lead_quellen: leadQuellen().zeilen,
      verlust: { zeitraum: verlust.zeitraum, summe: verlust.summe, je_grund: verlust.je_grund, je_mitbewerber: verlust.je_mitbewerber },
    },
    ki_hinweise: [{ text: 'Beispielhinweis: Verkäufer TV hat eine rote Ampel.' }, { text: 'Beispielhinweis: Der Monat liegt über dem Vorjahr.' }],
    empfaenger: [
      { benutzer: tv, status: 'versendet', grund: null, zeitpunkt: '2026-12-01T06:31:00+01:00' },
      { benutzer: { id: 2, kuerzel: 'AB', name: 'Anna Beispiel' }, status: 'ausgelassen', grund: 'recht_fehlt:firma.lesen_alle', zeitpunkt: '2026-12-01T06:31:00+01:00' },
      { benutzer: { id: 3, kuerzel: 'CD', name: 'Clara Demo' }, status: 'ausgelassen', grund: 'keine_email', zeitpunkt: '2026-12-01T06:31:00+01:00' },
      { benutzer: { id: 4, kuerzel: 'EF', name: 'Emil Fiktiv' }, status: 'fehler', grund: 'Postfach nicht erreichbar', zeitpunkt: '2026-12-01T06:31:00+01:00' },
    ],
    ...teil,
  };
}
