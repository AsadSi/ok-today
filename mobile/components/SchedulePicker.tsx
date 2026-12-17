import { Pressable, View } from 'react-native';

import type { Rhythm } from '@/lib/api';
import { useApp } from '@/state/app';
import { Card, Choice, T } from './ui';

const pad = (n: number) => String(n).padStart(2, '0');

function Stepper({ label, value, step, max, onChange }: { label: string; value: number; step: number; max: number; onChange: (v: number) => void }) {
  const { t, theme } = useApp();
  const button = (delta: number, symbol: string, verb: string) => (
    <Pressable accessibilityRole="button" accessibilityLabel={`${label}: ${verb}`} onPress={() => onChange((value + delta + max) % max)}
      style={({ pressed }) => ({ width: 64, height: 52, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.bg, opacity: pressed ? 0.6 : 1 })}>
      <T variant="heading" color={theme.accent}>{symbol}</T>
    </Pressable>
  );
  return (
    <View style={{ alignItems: 'center', gap: 4 }}>
      {button(step, '+', t.later)}
      <T style={{ fontSize: 48, fontWeight: '600', fontVariant: ['tabular-nums'] }}>{pad(value)}</T>
      {button(-step, '−', t.earlier)}
      <T variant="small" muted>{label}</T>
    </View>
  );
}

export function SchedulePicker({ rhythm, time, onChange }: { rhythm: Rhythm; time: string; onChange: (rhythm: Rhythm, time: string) => void }) {
  const { t } = useApp();
  const [h, m] = time.split(':').map(Number);
  return (
    <>
      <Choice value={rhythm} onChange={(r) => onChange(r, time)} options={[{ value: 'daily', label: t.daily }, { value: 'every_2_days', label: t.every2 }]} />
      <Card>
        <T center muted>{t.by}</T>
        <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 32 }}>
          <Stepper label={t.hour} value={h} step={1} max={24} onChange={(v) => onChange(rhythm, `${pad(v)}:${pad(m)}`)} />
          <Stepper label={t.minute} value={m} step={5} max={60} onChange={(v) => onChange(rhythm, `${pad(h)}:${pad(v)}`)} />
        </View>
      </Card>
    </>
  );
}
