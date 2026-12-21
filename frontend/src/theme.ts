import { createTheme, type MantineColorsTuple } from '@mantine/core';

const ecocan: MantineColorsTuple = [
  '#ebf8ef',
  '#d8eedf',
  '#addcbd',
  '#80ca99',
  '#5bba7b',
  '#43b068',
  '#36ab5d',
  '#2f7d4f',
  '#1e8442',
  '#0b7235',
];

export const theme = createTheme({
  primaryColor: 'ecocan',
  colors: { ecocan },
  defaultRadius: 'md',
  fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
});
