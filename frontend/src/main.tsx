import '@mantine/core/styles.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { registerSW } from 'virtual:pwa-register';
import { App } from './App';
import { Wurzel } from './Wurzel';

// [T-01] PWA: Service Worker für Installation am Handy.
registerSW({ immediate: true });

const wurzelElement = document.getElementById('root');
if (!wurzelElement) {
  throw new Error('#root fehlt in index.html');
}

createRoot(wurzelElement).render(
  <StrictMode>
    <BrowserRouter>
      <Wurzel>
        <App />
      </Wurzel>
    </BrowserRouter>
  </StrictMode>,
);
