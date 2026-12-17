// Sage (light) and forest (dark). See DESIGN.md.
const light = {
  bg: '#F5F4EE',
  card: '#FFFFFF',
  text: '#2E3830',
  muted: '#5F6B61',
  border: '#E4EAE0',
  accent: '#56745F',
  onAccent: '#FFFFFF',
  amber: '#7A5818',
  amberBg: '#F3EAD3',
  red: '#A4453D',
  onRed: '#FFFFFF',
};

const dark: typeof light = {
  bg: '#141A16',
  card: '#1C241E',
  text: '#E6ECE5',
  muted: '#9CA99E',
  border: '#222D25',
  accent: '#9DBBA5',
  onAccent: '#16231A',
  amber: '#E2C184',
  amberBg: '#332F1C',
  red: '#E59A91',
  onRed: '#3B100C',
};

export const themes = { light, dark };
export type Theme = typeof light;
