// [B-01] [B-02] Knopf „Bestellung anlegen“ mit Dialog (nur mit bestellung.bearbeiten). Nach dem Anlegen das Detail mit
// Nummer und den Hinweisen der API (typ_kunde_ergaenzt, projekt_phase_pruefen).
import { Button, Modal } from '@mantine/core';
import { IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import type { Bestellung } from '../../api/typenBestellung';
import { useAuth } from '../../auth/kontext';
import { BestellungFormular, type BestellVorlage } from './BestellungFormular';

/** Zustand für das Detail nach dem Anlegen. */
export interface AngelegtZustand {
  angelegt: string;
  hinweise: string[];
}

export function nachAnlegen(navigate: ReturnType<typeof useNavigate>, b: Bestellung): void {
  const zustand: AngelegtZustand = { angelegt: b.nummer, hinweise: b.hinweise ?? [] };
  navigate(`/bestellungen/${b.id}`, { state: zustand });
}

export function BestellungAnlegenKnopf({ vorlage }: { vorlage?: BestellVorlage }) {
  const { t } = useTranslation();
  const { hatEinesDerRechte } = useAuth();
  const navigate = useNavigate();
  const [offen, setOffen] = useState(false);
  if (!hatEinesDerRechte(['bestellung.bearbeiten'])) return null;
  return (
    <>
      <Button variant="light" leftSection={<IconPlus size={16} />} w="fit-content" onClick={() => setOffen(true)}>
        {t('bestellungen.anlegen')}
      </Button>
      <Modal opened={offen} onClose={() => setOffen(false)} title={t('bestellungen.anlegen')} size="lg" centered>
        {offen && (
          <BestellungFormular
            vorlage={vorlage}
            abbrechen={() => setOffen(false)}
            fertig={(b) => {
              setOffen(false);
              nachAnlegen(navigate, b);
            }}
          />
        )}
      </Modal>
    </>
  );
}
