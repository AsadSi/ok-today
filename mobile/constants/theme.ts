const light = {
  bg: '#FAF8F3',
  card: '#FFFFFF',
  text: '#1D2420',
  muted: '#5B645E',
  border: '#E6E2D8',
  accent: '#1F7A4D',
  onAccent: '#FFFFFF',
  amber: '#8A5300',
  amberBg: '#FCEBC5',
  red: '#B3261E',
  onRed: '#FFFFFF',
};

const dark: typeof light = {
  bg: '#111412',
  card: '#1C211E',
  text: '#F1F3EF',
  muted: '#A9B2AB',
  border: '#313833',
  accent: '#5FCB95',
  onAccent: '#062515',
  amber: '#F5C266',
  amberBg: '#3A2D0B',
  red: '#FF8A80',
  onRed: '#3B0907',
};

export const themes = { light, dark };
export type Theme = typeof light;
