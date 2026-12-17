import { router } from 'expo-router';
import { useState } from 'react';
import { Switch, View } from 'react-native';

import { AccountSettings } from '@/components/AccountSettings';
import { HeatMode } from '@/components/HeatMode';
import { SchedulePicker } from '@/components/SchedulePicker';
import { Button, Card, Choice, ErrorText, Screen, T } from '@/components/ui';
import { api, type Me, type Rhythm } from '@/lib/api';
import { useApp } from '@/state/app';

const DAY = 86_400_000;

export default function Settings() {
  const { t, theme, me, update, lang, setLang, largeText, setLargeText, date, errorText } = useApp();
  const s = me?.schedule;
  const [draft, setDraft] = useState<{ rhythm: Rhythm; time: string } | null>(null);
  const [days, setDays] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now] = useState(() => Date.now());

  async function run(action: () => Promise<Me | void>, after?: () => void) {
    setError(null);
    try {
      const result = await action();
      if (result) update(result);
      after?.();
    } catch (e) {
      setError(errorText(e));
    }
  }

  const rhythm = draft?.rhythm ?? s?.rhythm ?? 'daily';
  const time = draft?.time ?? s?.due_time ?? '10:00';
  const pausedUntil = s?.paused_until && new Date(s.paused_until).getTime() > now ? new Date(s.paused_until) : null;
  const pauseFor = (n: number) => void run(() => api.pause(new Date(Date.now() + n * DAY)), () => setDays(null));

  return (
    <Screen>
      <T variant="title">{t.tabSettings}</T>
      <ErrorText>{error}</ErrorText>

      {s ? (
        <>
          <T variant="heading">{t.settingsCheckin}</T>
          <SchedulePicker rhythm={rhythm} time={time} onChange={(r, v) => setDraft({ rhythm: r, time: v })} />
          {draft ? (
            <View style={{ gap: 8 }}>
              <Button label={t.save} onPress={() => void run(() => api.saveSchedule({ rhythm, due_time: time, heat_mode: s.heat_mode, city: s.city }), () => setDraft(null))} />
              <Button kind="quiet" label={t.cancel} onPress={() => setDraft(null)} />
            </View>
          ) : null}

          <T variant="heading">{t.pause}</T>
          <Card>
            {pausedUntil ? (
              <>
                <T>{t.pausedTitle(date(pausedUntil))}</T>
                <Button label={t.resume} onPress={() => void run(api.resume)} />
              </>
            ) : days !== null ? (
              <>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                  <Button kind="quiet" label="−" accessibilityLabel={t.earlier} disabled={days <= 1} onPress={() => setDays(days - 1)} />
                  <Button kind="quiet" label="+" accessibilityLabel={t.later} disabled={days >= 365} onPress={() => setDays(days + 1)} />
                </View>
                <Button label={t.pauseUntil(date(new Date(now + days * DAY)))} onPress={() => pauseFor(days)} />
                <Button kind="quiet" label={t.cancel} onPress={() => setDays(null)} />
              </>
            ) : (
              <>
                <T muted>{t.pauseBody}</T>
                <Button kind="quiet" label={t.pauseDay} onPress={() => pauseFor(1)} />
                <Button kind="quiet" label={t.pauseWeek} onPress={() => pauseFor(7)} />
                <Button kind="quiet" label={t.pauseDate} onPress={() => setDays(14)} />
              </>
            )}
          </Card>

          <HeatMode />
        </>
      ) : null}

      <T variant="heading">{t.language}</T>
      <Choice value={lang} onChange={(l) => void run(() => setLang(l))} options={[{ value: 'en', label: 'English' }, { value: 'da', label: 'Dansk' }]} />

      <Card>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 48, gap: 12 }}>
          <T style={{ flexShrink: 1 }}>{t.largeText}</T>
          <Switch accessibilityLabel={t.largeText} value={largeText} onValueChange={setLargeText} trackColor={{ true: theme.accent }} />
        </View>
      </Card>

      <AccountSettings />

      <T variant="heading">{t.privacy}</T>
      <Card>
        <T muted>{t.privacyBody}</T>
        <T muted>{t.notEmergency}</T>
      </Card>
      <Button kind="quiet" label={t.licenses} onPress={() => router.push('/licenses')} />
    </Screen>
  );
}
