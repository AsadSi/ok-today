import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Button, Card, ErrorText, Field, Screen, T } from '@/components/ui';
import { api, type Person } from '@/lib/api';
import { readPerson } from '@/lib/private';
import { useApp } from '@/state/app';

export default function LookingAfter() {
  const { t, theme, me, time, date, errorText } = useApp();
  const [people, setPeople] = useState<(Person & { name: string | null })[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [link, setLink] = useState('');
  const ready = !!me;

  useFocusEffect(
    useCallback(() => {
      if (!ready) return;
      let live = true;
      const load = () =>
        api.lookingAfter().then(
          async (r) => {
            const read = await Promise.all(r.people.map(async (p) => ({ ...p, name: (await readPerson(p)).name })));
            if (live) { setPeople(read); setError(null); }
          },
          (e) => { if (live) setError(errorText(e)); },
        );
      void load();
      const timer = setInterval(load, 15_000);
      return () => { live = false; clearInterval(timer); };
    }, [ready, errorText]),
  );

  function openLink() {
    const m = /invite\/([A-Za-z0-9_-]+)#f=([A-Za-z0-9_-]+)&s=([A-Za-z0-9_-]+)$/.exec(link.trim());
    if (!m) return setError(t.badLink);
    setError(null);
    setLink('');
    router.push({ pathname: '/invite/[token]', params: { token: m[1], f: m[2], s: m[3] } });
  }

  const order = ['missed', 'on_it', 'due_soon', 'ok', 'paused'];
  const sorted = [...(people ?? [])].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));

  return (
    <Screen>
      <T variant="title">{t.tabLooking}</T>
      <ErrorText>{error}</ErrorText>
      {people?.length === 0 ? (
        <View style={{ gap: 8, paddingVertical: 24 }}>
          <T center variant="heading">{t.lookingEmptyTitle}</T>
          <T center muted>{t.lookingEmptyBody}</T>
        </View>
      ) : null}
      {sorted.map((p) => {
        const name = p.name ?? t.someone;
        const status = t[`status_${p.status}`];
        const last = p.last_checkin ? t.lastCheckin(`${date(new Date(p.last_checkin))} ${time(new Date(p.last_checkin))}`) : t.neverCheckedIn;
        const color = p.status === 'missed' ? theme.red : p.status === 'on_it' || p.status === 'due_soon' ? theme.amber : theme.accent;
        return (
          <Pressable key={p.contact_id} accessibilityRole="button" accessibilityLabel={`${name}. ${status}. ${last}`} onPress={() => router.push(`/person/${p.contact_id}`)}
            style={({ pressed }) => ({ opacity: pressed ? 0.8 : 1 })}>
            <Card>
              <T variant="heading">{name}</T>
              <T color={color} style={{ fontWeight: '600' }}>{status}</T>
              <T variant="small" muted>{last}</T>
            </Card>
          </Pressable>
        );
      })}
      <View style={{ gap: 8, paddingTop: 16 }}>
        <Field label={t.pasteLink} value={link} onChangeText={setLink} autoCapitalize="none" autoCorrect={false} />
        {link.trim() ? <Button kind="quiet" label={t.openInvite} onPress={openLink} /> : null}
      </View>
    </Screen>
  );
}
