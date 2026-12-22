// Routen. [R-01] Ohne Anmeldung -> Anmeldeseite; ohne Recht -> Hinweis „Keine Berechtigung“.
import { Suspense, type ComponentType, type ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router';
import { ANSICHTEN, type Ansicht } from './ansichten';
import { useAuth } from './auth/kontext';
import { Hauptlayout } from './layout/Hauptlayout';
import { Annahmeseite } from './seiten/Annahmeseite';
import { Anmeldung } from './seiten/Anmeldung';
import { Hinweisseite } from './seiten/Hinweisseite';
import { Laden } from './seiten/Laden';
import { Platzhalter } from './seiten/Platzhalter';
import { SEITEN } from './seiten/register';

export const ANMELDE_PFAD = '/anmelden';
/** [A-08] Öffentliche Annahmeseite: ohne Anmeldung, außerhalb von Hauptlayout (keine Navigation, kein Testmodus-Band). */
export const ANNAHME_PFAD = '/annahme/:token';

function NurAngemeldet({ children }: { children: ReactNode }) {
  const { zustand } = useAuth();
  const location = useLocation();
  if (zustand === 'laden') {
    return <Laden />;
  }
  if (zustand === 'abgemeldet') {
    return <Navigate to={ANMELDE_PFAD} replace state={{ von: location.pathname + location.search }} />;
  }
  return <>{children}</>;
}

function MitRecht({ ansicht }: { ansicht: Ansicht }) {
  const { hatEinesDerRechte } = useAuth();
  if (!hatEinesDerRechte(ansicht.rechte)) {
    return <Hinweisseite art="keineBerechtigung" />;
  }
  const Seite: ComponentType | undefined = SEITEN[ansicht.code];
  return Seite ? (
    <Suspense fallback={<Laden />}>
      <Seite />
    </Suspense>
  ) : (
    <Platzhalter ansicht={ansicht} />
  );
}

export function App() {
  const { zustand } = useAuth();
  return (
    <Routes>
      <Route path={ANMELDE_PFAD} element={zustand === 'laden' ? <Laden /> : <Anmeldung />} />
      <Route path={ANNAHME_PFAD} element={<Annahmeseite />} />
      <Route
        element={
          <NurAngemeldet>
            <Hauptlayout />
          </NurAngemeldet>
        }
      >
        {ANSICHTEN.map((a) =>
          a.pfad === '/' ? (
            <Route key={a.code} index element={<MitRecht ansicht={a} />} />
          ) : (
            <Route key={a.code} path={a.pfad} element={<MitRecht ansicht={a} />} />
          ),
        )}
        <Route path="*" element={<Hinweisseite art="nichtGefunden" />} />
      </Route>
    </Routes>
  );
}
