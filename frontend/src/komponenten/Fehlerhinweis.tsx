import { Alert } from '@mantine/core';
import { IconAlertCircle } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { fehlerText } from '../werkzeuge/fehler';

/** Zeigt einen API-Fehler verständlich auf Deutsch (T-04). */
export function Fehlerhinweis({ fehler, children }: { fehler: unknown; children?: ReactNode }) {
  const { t } = useTranslation();
  if (!fehler) {
    return null;
  }
  return (
    <Alert color="red" variant="light" icon={<IconAlertCircle size={18} />} role="alert">
      {fehlerText(t, fehler)}
      {children}
    </Alert>
  );
}
