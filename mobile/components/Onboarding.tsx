import { router, usePathname } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { api, type Rhythm } from '@/lib/api';
import { askForPermission } from '@/lib/reminders';
import { useApp } from '@/state/app';
import { Invite } from './Invite';
import { SchedulePicker } from './SchedulePicker';
import { Button, ErrorText, Screen, T } from './ui';

type Step = 0 | 1 | 2 | 'schedule' | 'contact' | 'notifications';

export function Onboarding() {
  const { t, theme, me, update, reload, loadError, finishOnboarding, errorText } = useApp();
  const path = usePathname();
  const [step, setStep] = useState<Step>(0);
  const [rhythm, setRhythm] = useState<Rhythm>('daily');
  const [time, setTime] = useState('10:00');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (path === '/recover') return null;

  if (step === 0 || step === 1 || step === 2) {
    const slide = [
      { icon: '👋', title: t.welcome1Title, body: t.welcome1Body },
      { icon: '☎️', title: t.welcome2Title, body: t.notEmergency },
      { icon: '🔒', title: t.welcome3Title, body: t.welcome3Body },
    ][step];
    return (
      <Screen footer={<>
        <Button label={step === 2 ? t.getStarted : t.next} onPress={() => setStep(step === 2 ? 'schedule' : ((step + 1) as Step))} />
        {step > 0 ? <Button kind="quiet" label={t.back} onPress={() => setStep((step - 1) as Step)} /> : null}
        {step === 2 ? <Button kind="quiet" label={t.invitedMe} onPress={() => { finishOnboarding(); setTimeout(() => router.replace('/looking-after')); }} /> : null}
        {step === 2 ? <Button kind="quiet" label={t.hadBefore} onPress={() => router.replace('/recover')} /> : null}
      </>}>
        <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
          <T center aria-hidden style={{ fontSize: 72 }}>{slide.icon}</T>
          <T center variant="title">{slide.title}</T>
          <T center muted>{slide.body}</T>
          <View aria-hidden style={{ flexDirection: 'row', justifyContent: 'center', gap: 8, paddingTop: 16 }}>
            {[0, 1, 2].map((i) => (
              <View key={i} style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: i === step ? theme.accent : theme.border }} />
            ))}
          </View>
        </View>
      </Screen>
    );
  }

  if (step === 'schedule') {
    const save = async () => {
      setBusy(true);
      setError(null);
      try {
        if (!me) {
          await reload();
        }
        update(await api.saveSchedule({ rhythm, due_time: time }));
        setStep('contact');
      } catch (e) {
        setError(errorText(e));
      } finally {
        setBusy(false);
      }
    };
    return (
      <Screen footer={<>
        <ErrorText>{error ?? (loadError ? t.errorOffline : null)}</ErrorText>
        <Button label={t.next} disabled={busy} onPress={() => void save()} />
        <Button kind="quiet" label={t.back} onPress={() => setStep(2)} />
      </>}>
        <T variant="title">{t.scheduleTitle}</T>
        <T muted>{t.scheduleBody}</T>
        <SchedulePicker rhythm={rhythm} time={time} onChange={(r, v) => { setRhythm(r); setTime(v); }} />
      </Screen>
    );
  }

  if (step === 'contact') {
    const invited = (me?.contacts.length ?? 0) > 0;
    return (
      <Screen footer={<>
        <Button label={t.next} disabled={!invited} onPress={() => setStep('notifications')} />
        <Button kind="quiet" label={t.back} onPress={() => setStep('schedule')} />
      </>}>
        <T variant="title">{t.contactTitle}</T>
        <T muted>{t.contactBody}</T>
        <Invite />
      </Screen>
    );
  }

  return (
    <Screen footer={<>
      <Button label={t.notifAllow} onPress={() => void askForPermission().finally(async () => { finishOnboarding(); await reload(); })} />
      <Button kind="quiet" label={t.notifSkip} onPress={finishOnboarding} />
    </>}>
      <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
        <T center aria-hidden style={{ fontSize: 72 }}>🔔</T>
        <T center variant="title">{t.notifTitle}</T>
        <T center muted>{t.notifBody}</T>
      </View>
    </Screen>
  );
}
