// [R-01] [R-02] Benutzer und Rechte (§14.1): Liste mit Kürzel, Name, E-Mail, Rollenvorlage, Login, aktiv und Zahl der
// Abweichungen; Filter aktiv / inaktiv / ohne Login (GET /benutzer?aktiv=&hat_login=). Am PC Tabelle, am Handy Karten (T-01).
// „Benutzer anlegen“ (POST /benutzer): ohne Passwort kein Login.
import { Anchor, Badge, Button, Card, Group, Loader, Modal, SegmentedControl, Stack, Table, Text } from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { benutzerListeLaden, type BenutzerAusgabe } from '../../api/verwaltung';
import { Fehlerhinweis } from '../../komponenten/Fehlerhinweis';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { HANDY_MEDIA_QUERY } from '../../layout/navigation';
import { useAnfrage } from '../../werkzeuge/useAnfrage';
import { BenutzerFormular } from './BenutzerFormular';

type Filter = 'aktiv' | 'inaktiv' | 'ohneLogin' | 'alle';

const FILTER_PARAMETER: Readonly<Record<Filter, { aktiv?: boolean; hat_login?: boolean }>> = {
  aktiv: { aktiv: true },
  inaktiv: { aktiv: false },
  ohneLogin: { hat_login: false },
  alle: {},
};

function Merkmale({ b }: { b: BenutzerAusgabe }) {
  const { t } = useTranslation();
  return (
    <Group gap={4}>
      <Badge variant="light" color={b.aktiv ? 'green' : 'gray'} style={{ textTransform: 'none' }}>
        {b.aktiv ? t('verwaltung.benutzer.aktiv') : t('verwaltung.benutzer.inaktiv')}
      </Badge>
      <Badge variant="light" color={b.hat_login ? 'blue' : 'gray'} style={{ textTransform: 'none' }}>
        {b.hat_login ? t('verwaltung.benutzer.mitLogin') : t('verwaltung.benutzer.ohneLogin')}
      </Badge>
      {b.abweichungen.length > 0 && (
        <Badge variant="light" color="orange" style={{ textTransform: 'none' }} data-testid="abweichungen-zahl">
          {t('verwaltung.benutzer.abweichungen', { count: b.abweichungen.length })}
        </Badge>
      )}
    </Group>
  );
}

export function BenutzerListe() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [filter, setFilter] = useState<Filter>('aktiv');
  const [anlegen, setAnlegen] = useState(false);
  const liste = useAnfrage(`benutzer|${filter}`, (signal) => benutzerListeLaden(FILTER_PARAMETER[filter], signal));
  const eintraege = liste.daten ?? [];

  return (
    <Stack gap="md" data-ansicht="verwaltungBenutzer">
      <Seitenkopf
        titel={t('ansichten.verwaltungBenutzer.titel')}
        aktionen={
          <>
            <Button variant="default" component={Link} to="/verwaltung/rollenvorlagen">
              {t('ansichten.rollenvorlagen.titel')}
            </Button>
            <Button leftSection={<IconPlus size={16} />} onClick={() => setAnlegen(true)}>
              {t('verwaltung.benutzer.anlegen')}
            </Button>
          </>
        }
      />
      <SegmentedControl
        value={filter}
        onChange={(v) => setFilter(v as Filter)}
        aria-label={t('verwaltung.benutzer.filter')}
        data={[
          { value: 'aktiv', label: t('verwaltung.benutzer.filterAktiv') },
          { value: 'inaktiv', label: t('verwaltung.benutzer.filterInaktiv') },
          { value: 'ohneLogin', label: t('verwaltung.benutzer.filterOhneLogin') },
          { value: 'alle', label: t('allgemein.alle') },
        ]}
        fullWidth={istHandy}
      />
      <Fehlerhinweis fehler={liste.fehler} />
      {liste.laden && !liste.daten && <Loader aria-label={t('allgemein.laden')} />}
      {liste.daten && eintraege.length === 0 && <Text c="dimmed">{t('verwaltung.benutzer.leer')}</Text>}
      {eintraege.length > 0 &&
        (istHandy ? (
          <Stack gap="sm">
            {eintraege.map((b) => (
              <Card key={b.id} withBorder padding="sm" radius="md" component={Link} to={`/verwaltung/benutzer/${b.id}`} data-testid="benutzer">
                <Stack gap={4}>
                  <Text fw={600}>
                    {b.name} ({b.kuerzel})
                  </Text>
                  <Text size="sm" c="dimmed" style={{ wordBreak: 'break-word' }}>
                    {[b.rollenvorlage.bezeichnung, b.email].filter(Boolean).join(' · ')}
                  </Text>
                  <Merkmale b={b} />
                </Stack>
              </Card>
            ))}
          </Stack>
        ) : (
          <Table.ScrollContainer minWidth={700}>
            <Table highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('verwaltung.benutzer.kuerzel')}</Table.Th>
                  <Table.Th>{t('verwaltung.benutzer.name')}</Table.Th>
                  <Table.Th>{t('verwaltung.benutzer.email')}</Table.Th>
                  <Table.Th>{t('verwaltung.benutzer.rollenvorlage')}</Table.Th>
                  <Table.Th>{t('verwaltung.benutzer.zustand')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {eintraege.map((b) => (
                  <Table.Tr key={b.id} data-testid="benutzer">
                    <Table.Td>{b.kuerzel}</Table.Td>
                    <Table.Td>
                      <Anchor component={Link} to={`/verwaltung/benutzer/${b.id}`}>
                        {b.name}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>{b.email ?? '–'}</Table.Td>
                    <Table.Td>{b.rollenvorlage.bezeichnung}</Table.Td>
                    <Table.Td>
                      <Merkmale b={b} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        ))}
      <Modal opened={anlegen} onClose={() => setAnlegen(false)} title={t('verwaltung.benutzer.anlegen')} size="lg" fullScreen={istHandy} centered>
        {anlegen && (
          <BenutzerFormular
            abbrechen={() => setAnlegen(false)}
            gespeichert={(b) => {
              setAnlegen(false);
              void navigate(`/verwaltung/benutzer/${b.id}`);
            }}
          />
        )}
      </Modal>
    </Stack>
  );
}
