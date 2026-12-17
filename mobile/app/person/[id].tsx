import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { Linking, Pressable, View } from 'react-native';

import { Button, Card, ErrorText, Screen, T } from '@/components/ui';
import { api, type Person } from '@/lib/api';
import { readPerson, type Readable } from '@/lib/private';
import { useApp } from '@/state/app';

export default function PersonScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, theme, me, time, date, errorText } = useApp();
  const [person, setPerson] = useState<(Person & Readable) | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const ready = !!me;
  const leave = () => (router.canGoBack() ? router.back() : router.replace('/looking-after'));

  const load = useCallback(async () => {
    try {
      const { people } = await api.lookingAfter();
      const found = people.find((p) => p.contact_id === id);
      setPerson(found ? { ...found, ...(await readPerson(found)) } : null);
      setError(null);
    } catch (e) {
      setError(errorText(e));
    }
  }, [id, errorText]);

  useFocusEffect(
    useCallback(() => {
      if (!ready) return;
      void load();
      const timer = setInterval(() => void load(), 15_000);
      return () => clearInterval(timer);
    }, [ready, load]),
  );

  async function act(action: () => Promise<unknown>, after: () => unknown) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await after();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  if (!person) {
    return (
      <Screen>
        <Button kind="quiet" label={t.back} onPress={leave} />
        <ErrorText>{error}</ErrorText>
      </Screen>
    );
  }

  const { name: decrypted, note } = person;
  const name = decrypted ?? t.someone;
  const last = person.last_checkin ? t.lastCheckin(`${date(new Date(person.last_checkin))} ${time(new Date(person.last_checkin))}`) : t.neverCheckedIn;
  const alertId = person.alert_id;

  return (
    <Screen>
      <Button kind="quiet" label={t.back} onPress={leave} />
      {person.status === 'missed' && alertId ? (
        <View style={{ alignItems: 'center', gap: 16 }}>
          <T center variant="title" color={theme.red}>{t.missedTitle(name)}</T>
          <T center>{t.missedBody}</T>
          <T center muted variant="small">{last}</T>
          <Pressable accessibilityRole="button" accessibilityLabel={t.onItButton} disabled={busy} onPress={() => void act(() => api.onIt(alertId), load)}
            style={({ pressed }) => ({ width: 220, height: 220, borderRadius: 110, alignItems: 'center', justifyContent: 'center', padding: 24, backgroundColor: theme.red, opacity: busy ? 0.6 : pressed ? 0.85 : 1 })}>
            <T center adjustsFontSizeToFit numberOfLines={2} color={theme.onRed} style={{ fontSize: 32, fontWeight: '700' }}>{t.onItButton}</T>
          </Pressable>
        </View>
      ) : (
        <View style={{ gap: 8 }}>
          <T variant="title">{name}</T>
          <T color={person.status === 'on_it' || person.status === 'due_soon' ? theme.amber : theme.accent} style={{ fontWeight: '600' }}>
            {person.status === 'on_it' ? t.onItDone : t[`status_${person.status}`]}
          </T>
          <T muted variant="small">{last}</T>
        </View>
      )}
      <ErrorText>{error}</ErrorText>
      {note?.phone ? <Button label={t.callThem} onPress={() => void Linking.openURL(`tel:${note.phone.replace(/[^0-9+]/g, '')}`)} /> : null}
      <Card>
        <T variant="heading">{t.privateNote}</T>
        {note === undefined ? <T muted>{t.noNote}</T> : note === null ? <T muted>{t.noteUnreadable}</T> : (
          <>
            {note.text ? <T selectable>{note.text}</T> : note.phone ? null : <T muted>{t.noNote}</T>}
            {note.phone ? <T selectable>{note.phone}</T> : null}
          </>
        )}
      </Card>
      <T muted variant="small">{t.notEmergency}</T>
      {stopping ? (
        <Card>
          <T>{t.stopLookingConfirm(name)}</T>
          <Button kind="danger" label={t.stop} disabled={busy} onPress={() => void act(() => api.removeContact(person.contact_id), leave)} />
          <Button kind="quiet" label={t.cancel} onPress={() => setStopping(false)} />
        </Card>
      ) : (
        <Button kind="quiet" label={t.stopLooking} onPress={() => setStopping(true)} />
      )}
    </Screen>
  );
}
