import * as Haptics from 'expo-haptics';
import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Platform, Pressable, View } from 'react-native';

import { Button, ErrorText, Screen, T } from '@/components/ui';
import { api } from '@/lib/api';
import { useApp } from '@/state/app';

const GRACE_MS = 30 * 60_000;

function useNow() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 15_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

export default function Today() {
  const { t, theme, me, update, loadError, reload, time, date, restartOnboarding, signedOut, reset } = useApp();
  const now = useNow();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [pop] = useState(() => new Animated.Value(1));
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  async function checkIn() {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      update(await api.checkIn('app'));
      setConfirmed(true);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setConfirmed(false), 4000);
      if (Platform.OS !== 'web') void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      if (!(await AccessibilityInfo.isReduceMotionEnabled())) {
        pop.setValue(0.9);
        Animated.spring(pop, { toValue: 1, friction: 4, useNativeDriver: Platform.OS !== 'web' }).start();
      }
    } catch {
      // Never look checked in unless the server said so.
      setConfirmed(false);
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  if (signedOut) {
    return (
      <Screen>
        <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
          <T center variant="heading">{t.signedOutTitle}</T>
          <T center muted>{t.signedOutBody}</T>
          <Button label={t.startOver} onPress={() => void reset()} />
        </View>
      </Screen>
    );
  }

  if (me && !me.schedule) {
    return (
      <Screen>
        <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
          <T center muted>{t.setUpOwnBody}</T>
          <Button label={t.setUpOwn} onPress={restartOnboarding} />
        </View>
      </Screen>
    );
  }

  const s = me?.schedule;
  const deadline = s ? new Date(s.next_deadline) : null;
  const paused = s?.paused_until ? new Date(s.paused_until) : null;
  const isPaused = !!paused && paused > now;
  const alert = me?.open_alert;

  let late: string | null = null;
  if (alert?.state === 'handled') late = t.handledTitle;
  else if (alert?.state === 'alerted') late = t.alertedTitle;
  else if (deadline && !isPaused && (alert || deadline <= now)) {
    const toldAt = new Date(deadline.getTime() + GRACE_MS);
    late = toldAt > now ? t.graceTitle(time(toldAt)) : t.overdueTitle;
  }

  function when(d: Date) {
    const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    if (d.toDateString() === now.toDateString()) return t.today(time(d));
    if (d.toDateString() === tomorrow.toDateString()) return t.tomorrow(time(d));
    return `${date(d)} ${time(d)}`;
  }

  const active = me?.contacts.filter((c) => c.status === 'active').length ?? 0;
  const contactLine = !me ? null : me.contacts.length === 0 ? t.contactsNone : active === 0 ? t.contactsNoneActive : t.contactsCount(active);
  const color = late ? theme.amber : theme.accent;

  return (
    <Screen>
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center', gap: 24 }}>
        {late ? (
          <View accessibilityLiveRegion="polite" style={{ backgroundColor: theme.amberBg, borderRadius: 20, padding: 16, alignSelf: 'stretch' }}>
            <T center variant="heading" color={theme.amber}>{late}</T>
          </View>
        ) : null}
        <Animated.View style={{ transform: [{ scale: pop }] }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t.imOk}
            accessibilityState={{ busy }}
            disabled={busy || !me}
            onPress={() => void checkIn()}
            style={({ pressed }) => ({ width: 240, height: 240, borderRadius: 120, alignItems: 'center', justifyContent: 'center', padding: 24, backgroundColor: color, borderWidth: 12, borderColor: late ? theme.amberBg : theme.border, opacity: busy || !me ? 0.6 : pressed ? 0.85 : 1 })}
          >
            <T center adjustsFontSizeToFit numberOfLines={2} color={late ? theme.bg : theme.onAccent} style={{ fontSize: 38, fontWeight: '700' }}>
              {confirmed ? '✓' : t.imOk}
            </T>
          </Pressable>
        </Animated.View>
        <View accessibilityLiveRegion="polite" style={{ gap: 6, alignItems: 'center' }}>
          {confirmed ? <T center variant="heading" color={theme.accent}>{t.checkedIn}</T> : null}
          {isPaused ? <T center variant="heading">{t.pausedTitle(date(paused))}</T> : null}
          {deadline && !late ? <T center muted>{t.nextCheckin(when(deadline))}</T> : null}
        </View>
        {failed ? <ErrorText>{t.checkinFailed}</ErrorText> : null}
        {loadError && !failed ? (
          <View style={{ gap: 4 }}>
            <ErrorText>{t.errorOffline}</ErrorText>
            <Button kind="quiet" label={t.retry} onPress={() => void reload()} />
          </View>
        ) : null}
      </View>
      {contactLine ? (
        <View style={{ alignItems: 'center' }}>
          <T center variant="small" color={active ? theme.muted : theme.amber}>{contactLine}</T>
          <Button kind="quiet" label={t.manageContacts} onPress={() => router.push('/contacts')} />
        </View>
      ) : null}
    </Screen>
  );
}
