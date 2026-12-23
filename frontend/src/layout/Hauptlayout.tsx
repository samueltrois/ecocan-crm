// [T-01] Mobil-first: am Handy untere Navigationsleiste + „Mehr“ + Knopf „Sprachnotiz“ (K-21),
// am PC Seitenleiste. [R-01] Menüpunkte abhängig von den Rechten.
import { AppShell, Drawer, Group, Menu, NavLink, ScrollArea, Stack, Text, UnstyledButton } from '@mantine/core';
import { useDisclosure, useMediaQuery } from '@mantine/hooks';
import { IconDots, IconKey, IconLogout, IconUserCircle } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Outlet, useLocation } from 'react-router';
import { useAuth } from '../auth/kontext';
import { PasswortAendernDialog } from '../komponenten/PasswortAendern';
import { TestmodusBand } from '../komponenten/Testmodus';
import { TelefonProvider } from '../telefon/TelefonProvider';
import { AuswahlProvider } from '../werkzeuge/AuswahlProvider';
import { aktiverPfad, HANDY_MEDIA_QUERY, navigationsSchluessel, sichtbareAnsichten } from './navigation';
import { Benachrichtigungen } from './Benachrichtigungen';
import { SprachnotizKnopf } from './Sprachnotiz';

const FUSS_HOEHE = 64;

function Benutzermenue() {
  const { t } = useTranslation();
  const { benutzer, abmelden } = useAuth();
  const [passwort, setPasswort] = useState(false);
  if (!benutzer) {
    return null;
  }
  return (
    <>
    <Menu position="bottom-end" withinPortal>
      <Menu.Target>
        <UnstyledButton aria-label={t('benutzer.menue')} p={4}>
          <Group gap={6} wrap="nowrap">
            <IconUserCircle size={26} stroke={1.5} />
            <Text size="sm" fw={600} visibleFrom="sm">
              {benutzer.kuerzel}
            </Text>
          </Group>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{benutzer.name}</Menu.Label>
        <Menu.Label>{t('benutzer.rolle', { rolle: benutzer.rollenvorlage.bezeichnung })}</Menu.Label>
        <Menu.Divider />
        {/* [R-01] eigenes Passwort ändern */}
        <Menu.Item leftSection={<IconKey size={16} />} onClick={() => setPasswort(true)}>
          {t('benutzer.passwortAendern')}
        </Menu.Item>
        <Menu.Item leftSection={<IconLogout size={16} />} onClick={() => void abmelden()}>
          {t('benutzer.abmelden')}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
    <PasswortAendernDialog offen={passwort} schliessen={() => setPasswort(false)} />
    </>
  );
}

export function Hauptlayout() {
  const { t } = useTranslation();
  const auth = useAuth();
  const location = useLocation();
  const istHandy = useMediaQuery(HANDY_MEDIA_QUERY, false, { getInitialValueInEffect: false });
  const [mehrOffen, mehr] = useDisclosure(false);

  const ansichten = sichtbareAnsichten(auth.hatEinesDerRechte);
  const aktiv = aktiverPfad(location.pathname, ansichten);
  const hauptpunkte = ansichten.filter((a) => a.nav === 'haupt');
  const mehrpunkte = ansichten.filter((a) => a.nav === 'mehr');
  const mehrAktiv = mehrpunkte.some((a) => a.pfad === aktiv);

  // Auswahllisten auch für die Sprachnotiz (Kopfzeile bzw. schwebender Knopf) [K-21] [R-03]
  return (
    <AuswahlProvider>
      <TelefonProvider>
        <AppShell
          header={{ height: 56 }}
          navbar={istHandy ? undefined : { width: 260, breakpoint: 0 }}
          footer={istHandy ? { height: FUSS_HOEHE } : undefined}
          padding="md"
        >
          <AppShell.Header>
            <Group h="100%" px="md" justify="space-between" wrap="nowrap">
              <Text component={Link} to="/" fw={700} size="lg" c="ecocan.7" style={{ textDecoration: 'none' }}>
                {t('app.name')}
              </Text>
              <Group gap="sm" wrap="nowrap">
                {!istHandy && <SprachnotizKnopf schwebend={false} />}
                <Benachrichtigungen />
                <Benutzermenue />
              </Group>
            </Group>
          </AppShell.Header>

          {!istHandy && (
            <AppShell.Navbar p="xs" aria-label={t('navigation.haupt')} component="nav" data-testid="seitenleiste">
              <AppShell.Section grow component={ScrollArea}>
                {ansichten.map((a) => {
                  const Symbol = a.icon;
                  return (
                    <NavLink
                      key={a.code}
                      component={Link}
                      to={a.pfad}
                      label={t(navigationsSchluessel(a, auth.hatEinesDerRechte).titel)}
                      leftSection={<Symbol size={20} stroke={1.6} />}
                      active={a.pfad === aktiv}
                      data-ansicht={a.code}
                    />
                  );
                })}
              </AppShell.Section>
            </AppShell.Navbar>
          )}

          <AppShell.Main pb={istHandy ? FUSS_HOEHE + 80 : undefined}>
            <TestmodusBand />
            <Outlet />
          </AppShell.Main>

          {istHandy && (
            <>
              <AppShell.Footer
                component="nav"
                aria-label={t('navigation.haupt')}
                data-testid="untere-navigation"
                style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
              >
                <Group h={FUSS_HOEHE} grow gap={0} wrap="nowrap">
                  {hauptpunkte.map((a) => {
                    const Symbol = a.icon;
                    const istAktiv = a.pfad === aktiv;
                    return (
                      <UnstyledButton
                        key={a.code}
                        component={Link}
                        to={a.pfad}
                        data-ansicht={a.code}
                        aria-current={istAktiv ? 'page' : undefined}
                        h="100%"
                        c={istAktiv ? 'ecocan.7' : 'dimmed'}
                      >
                        <Stack gap={2} align="center" justify="center" h="100%">
                          <Symbol size={24} stroke={1.6} />
                          <Text size="xs" fw={istAktiv ? 700 : 500} lh={1}>
                            {t(navigationsSchluessel(a, auth.hatEinesDerRechte).kurz)}
                          </Text>
                        </Stack>
                      </UnstyledButton>
                    );
                  })}
                  <UnstyledButton onClick={mehr.open} h="100%" c={mehrAktiv ? 'ecocan.7' : 'dimmed'} data-ansicht="mehr">
                    <Stack gap={2} align="center" justify="center" h="100%">
                      <IconDots size={24} stroke={1.6} />
                      <Text size="xs" fw={mehrAktiv ? 700 : 500} lh={1}>
                        {t('navigation.mehr')}
                      </Text>
                    </Stack>
                  </UnstyledButton>
                </Group>
              </AppShell.Footer>

              <SprachnotizKnopf schwebend />

              <Drawer opened={mehrOffen} onClose={mehr.close} position="bottom" size="auto" title={t('navigation.mehr')}>
                <Stack gap={0} pb="md">
                  {mehrpunkte.map((a) => {
                    const Symbol = a.icon;
                    return (
                      <NavLink
                        key={a.code}
                        component={Link}
                        to={a.pfad}
                        label={t(navigationsSchluessel(a, auth.hatEinesDerRechte).titel)}
                        leftSection={<Symbol size={22} stroke={1.6} />}
                        active={a.pfad === aktiv}
                        onClick={mehr.close}
                        data-ansicht={a.code}
                        py="sm"
                      />
                    );
                  })}
                </Stack>
              </Drawer>
            </>
          )}
        </AppShell>
      </TelefonProvider>
    </AuswahlProvider>
  );
}
