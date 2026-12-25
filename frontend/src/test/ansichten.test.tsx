import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ANSICHTEN } from '../ansichten';
import i18n from '../i18n';
import { SEITEN } from '../seiten/register';
import { apiAttrappe, appRendern, de, RECHTE_GF, testBenutzer } from './hilfen';

const ALLE_RECHTE = [...RECHTE_GF, 'firma.anlegen', 'import.ausfuehren', 'felder.verwalten'];

describe('Leere Ansichten aus architektur.md Abschnitt 6 [T-01]', () => {
  it('[T-01] alle 21 Ansichten aus Abschnitt 6 plus Konzernliste (K-06) Meine Vorschläge (K-04), Anrufe (K-17), Projekt anlegen (P-03), Einstellungen (P-08, P-09), Angebotsliste und Angebot anlegen (A-01) sowie Produktgruppen (A-02) Lexware-Exportprofile (A-01) und Textvorlagen (A-07) sind konfiguriert', () => {
    expect(ANSICHTEN.map((a) => a.code).sort()).toEqual(
      [
        'heute',
        'firmen',
        'firmaAnlegen',
        'firmaDetail',
        'personDetail',
        'konzern',
        'projekte',
        'projektDetail',
        'projektAnlegen',
        'wiedervorlagen',
        'angebotEditor',
        'bestellungen',
        'bestellungDetail',
        'lieferungDetail',
        'karte',
        'leads',
        'freigaben',
        'mailings',
        'auswertungen',
        'berichte',
        'berichtDetail',
        'veranstaltungen',
        'verwaltung',
        'import',
        'hilfe',
        'konzerne',
        'meineVorschlaege',
        'anrufe',
        'einstellungen',
        'angebote',
        'angebotAnlegen',
        'produktgruppen',
        'exportprofile',
        'textvorlagen',
        'verwaltungBenutzer',
        'verwaltungBenutzerDetail',
        'rollenvorlagen',
        'auswahllisten',
        'felder',
        'referenzliste',
        'sollWerte',
        'teams',
        'protokoll',
        'datenschutz',
      ].sort(),
    );
  });

  // Gebaute Ansichten (seiten/register.ts) haben eigene Tests; hier nur die Platzhalter.
  const platzhalter = ANSICHTEN.filter((a) => !(a.code in SEITEN));

  it('Block K: gebaute Ansichten sind registriert', () => {
    expect(Object.keys(SEITEN).every((code) => ANSICHTEN.some((a) => a.code === code))).toBe(true);
  });

  it.each(platzhalter.map((a) => [a.kennungen.map((k) => `[${k}]`).join(' '), a.code, a] as const))(
    '%s Ansicht %s zeigt Titel, Beschreibung und Hinweis „noch nicht verfügbar“',
    async (_kennungen, _code, a) => {
    apiAttrappe({ angemeldet: testBenutzer(ALLE_RECHTE) });
    const pfad = a.pfad.replace(':id', '7');
    appRendern(pfad);
    expect(await screen.findByRole('heading', { level: 1, name: i18n.t(a.titelSchluessel) })).toBeInTheDocument();
    expect(screen.getByText(i18n.t(a.beschreibungSchluessel))).toBeInTheDocument();
    expect(screen.getByText(de.allgemein.nochNichtVerfuegbar)).toBeInTheDocument();
    if (a.pfad.includes(':id')) {
      expect(screen.getByText(i18n.t('allgemein.kennung', { id: '7' }))).toBeInTheDocument();
    }
    },
  );

  it('Startseite ist „Heute anrufen“ [K-09]', () => {
    expect(ANSICHTEN.find((a) => a.pfad === '/')?.code).toBe('heute');
  });

  it('[T-01] unbekannte Adresse zeigt „Seite nicht gefunden“', async () => {
    apiAttrappe({ angemeldet: testBenutzer(ALLE_RECHTE) });
    appRendern('/gibt-es-nicht');
    expect(await screen.findByRole('heading', { name: de.fehler.nichtGefunden.titel })).toBeInTheDocument();
  });
});
