import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';
import { bildschirmSetzen } from './bildschirm';

// jsdom kennt weder matchMedia noch ResizeObserver; Mantine braucht beides.
class ResizeObserverAttrappe {
  observe() {}
  unobserve() {}
  disconnect() {}
}
window.ResizeObserver = ResizeObserverAttrappe;
Element.prototype.scrollIntoView = () => {};

bildschirmSetzen('pc');

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  bildschirmSetzen('pc');
  window.localStorage.clear();
});
