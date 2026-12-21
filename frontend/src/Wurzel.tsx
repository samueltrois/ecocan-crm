import { MantineProvider } from '@mantine/core';
import type { ReactNode } from 'react';
import { I18nextProvider } from 'react-i18next';
import { AuthProvider } from './auth/AuthProvider';
import i18n from './i18n';
import { theme } from './theme';

/** Gemeinsame Hülle für App und Tests (ohne Router). */
export function Wurzel({ children }: { children: ReactNode }) {
  return (
    <I18nextProvider i18n={i18n}>
      <MantineProvider theme={theme} defaultColorScheme="light">
        <AuthProvider>{children}</AuthProvider>
      </MantineProvider>
    </I18nextProvider>
  );
}
