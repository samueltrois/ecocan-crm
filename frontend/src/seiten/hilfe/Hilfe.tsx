// [Z-03] [T-01] Hilfe: das Handbuch aus docs/handbuch.md mit Inhaltsverzeichnis, Suche und Sprungmarken (#kapitel in der Adresse).
// [R-01] Anhänge zu Test, Installation und Betrieb nur mit Verwaltungsrecht; ohne Recht werden sie gar nicht geladen.
import { Alert, Anchor, Card, Divider, List, Loader, Stack, Text, TextInput, Title, Typography } from '@mantine/core';
import { IconArrowUp, IconInfoCircle, IconSearch } from '@tabler/icons-react';
import { memo, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import haupttext from 'virtual:handbuch';
import { useAuth } from '../../auth/kontext';
import { Seitenkopf } from '../../komponenten/Seitenkopf';
import { einleitungLesen, kapitelLesen, suchen, type Kapitel } from './handbuch';
import { Markdown } from './Markdown';

const TECHNIK_RECHTE = ['einstellungen.verwalten', 'benutzer.verwalten'] as const;
const INHALT = 'inhalt';

function Sprung({ slug, children }: { slug: string; children: string }) {
  return (
    <Anchor component={Link} to={{ hash: `#${slug}` }}>
      {children}
    </Anchor>
  );
}

const KapitelAnzeige = memo(function KapitelAnzeige({ k }: { k: Kapitel }) {
  const { t } = useTranslation();
  return (
    <Stack component="section" gap="xs" data-testid="handbuch-kapitel" aria-labelledby={k.slug}>
      <Title order={2} size="h3" id={k.slug} tabIndex={-1} style={{ scrollMarginTop: 80 }}>
        {k.titel}
      </Title>
      <Typography>
        <Markdown text={k.text} />
      </Typography>
      {k.abschnitte.map((a) => (
        <div key={a.slug}>
          <Title order={3} size="h4" id={a.slug} tabIndex={-1} style={{ scrollMarginTop: 80 }}>
            {a.titel}
          </Title>
          <Typography>
            <Markdown text={a.text} />
          </Typography>
        </div>
      ))}
      <Anchor component={Link} to={{ hash: `#${INHALT}` }} size="sm">
        <IconArrowUp size={14} aria-hidden /> {t('hilfe.nachOben')}
      </Anchor>
      <Divider />
    </Stack>
  );
});

export function Hilfe() {
  const { t } = useTranslation();
  const { hash, key } = useLocation();
  const { hatEinesDerRechte } = useAuth();
  const mitTechnik = hatEinesDerRechte(TECHNIK_RECHTE);
  const [technik, setTechnik] = useState<string | null>(null);
  const [technikFehler, setTechnikFehler] = useState(false);
  const [suche, setSuche] = useState('');

  useEffect(() => {
    if (!mitTechnik) return undefined;
    let aktiv = true;
    import('virtual:handbuch-technik').then(
      (m) => aktiv && setTechnik(m.default),
      () => aktiv && setTechnikFehler(true),
    );
    return () => {
      aktiv = false;
    };
  }, [mitTechnik]);

  const einleitung = useMemo(() => einleitungLesen(haupttext), []);
  const kapitel = useMemo(() => [...kapitelLesen(haupttext), ...(mitTechnik && technik ? kapitelLesen(technik) : [])], [mitTechnik, technik]);
  const treffer = useMemo(() => suchen(kapitel, suche), [kapitel, suche]);
  const sucht = suche.trim().length >= 2;

  // Sprungmarke aus der Adresse: auch beim direkten Aufruf und wenn ein Anhang erst nachgeladen wird
  useEffect(() => {
    if (!hash) return;
    const ziel = document.getElementById(decodeURIComponent(hash.slice(1)));
    ziel?.scrollIntoView();
    ziel?.focus({ preventScroll: true });
  }, [hash, key, technik]);

  return (
    <Stack gap="md" data-ansicht="hilfe" maw={860}>
      <Seitenkopf titel={t('ansichten.hilfe.titel')} />
      {kapitel.length === 0 ? (
        <Alert color="yellow" icon={<IconInfoCircle size={18} />} role="note" data-testid="handbuch-fehlt">
          {t('hilfe.fehlt')}
        </Alert>
      ) : (
        <>
          <TextInput
            type="search"
            size="md"
            label={t('hilfe.suche')}
            placeholder={t('hilfe.sucheBeispiel')}
            leftSection={<IconSearch size={18} aria-hidden />}
            value={suche}
            onChange={(e) => setSuche(e.currentTarget.value)}
          />
          {sucht && (
            <Stack gap="xs" data-testid="handbuch-treffer">
              <Text size="sm" role="status">
                {treffer.length === 0 ? t('hilfe.keineTreffer') : t('hilfe.treffer', { count: treffer.length })}
              </Text>
              {treffer.map((x) => (
                <Card key={x.slug} withBorder padding="xs" radius="md">
                  <Sprung slug={x.slug}>{x.abschnitt ? `${x.kapitel} › ${x.abschnitt}` : x.kapitel}</Sprung>
                  <Text size="sm" c="dimmed">
                    {x.auszug}
                  </Text>
                </Card>
              ))}
            </Stack>
          )}
          <Typography>
            <Markdown text={einleitung} />
          </Typography>
          <Card withBorder radius="md" component="nav" aria-labelledby={INHALT}>
            <Title order={2} size="h4" id={INHALT} tabIndex={-1} style={{ scrollMarginTop: 80 }}>
              {t('hilfe.inhalt')}
            </Title>
            <List listStyleType="none" spacing={8} mt="xs" data-testid="handbuch-inhalt">
              {kapitel.map((k) => (
                <List.Item key={k.slug}>
                  <Sprung slug={k.slug}>{k.titel}</Sprung>
                </List.Item>
              ))}
            </List>
          </Card>
          {kapitel.map((k) => (
            <KapitelAnzeige key={k.slug} k={k} />
          ))}
          {mitTechnik && technik === null && !technikFehler && <Loader size="sm" aria-label={t('allgemein.laden')} />}
          {technikFehler && (
            <Text size="sm" c="red.7" role="alert">
              {t('hilfe.technikFehler')}
            </Text>
          )}
        </>
      )}
    </Stack>
  );
}
