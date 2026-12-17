import { router } from 'expo-router';
import { useEffect, useState } from 'react';

import { Invite } from '@/components/Invite';
import { Button, Card, ErrorText, Field, Screen, T } from '@/components/ui';
import { api } from '@/lib/api';
import { isVerified } from '@/lib/private';
import { useApp } from '@/state/app';

export default function Contacts() {
  const { t, me, reload, errorText, name, setName } = useApp();
  const [draft, setDraft] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const contacts = me?.contacts ?? [];
  const [unverified, setUnverified] = useState<string[]>([]);
  useEffect(() => {
    let live = true;
    const app = (me?.contacts ?? []).filter((c) => c.status === 'active' && c.has_app);
    void Promise.all(app.map(async (c) => ((await isVerified(c)) ? null : c.id))).then((ids) => {
      if (live) setUnverified(ids.filter((id): id is string => !!id));
    });
    return () => {
      live = false;
    };
  }, [me]);

  async function remove(id: string) {
    setError(null);
    try {
      await api.removeContact(id);
      setRemoving(null);
      await reload();
    } catch (e) {
      setError(errorText(e));
    }
  }

  return (
    <Screen>
      <Button kind="quiet" label={t.done} onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />
      <T variant="title">{t.contacts}</T>
      {contacts.length === 0 ? <T muted>{t.contactsNone}</T> : null}
      <ErrorText>{error}</ErrorText>
      <Card>
        <Field label={t.yourName} value={draft ?? name} onChangeText={setDraft} maxLength={60} />
        <T variant="small" muted>{t.yourNameHint}</T>
        {draft !== null && draft.trim() !== name ? (
          <Button label={t.save} disabled={!draft.trim()} onPress={() => void setName(draft.trim()).then(() => setDraft(null))} />
        ) : null}
      </Card>
      {contacts.map((c) => (
        <Card key={c.id}>
          <T variant="heading">{c.display_name}</T>
          <T variant="small" muted>{c.status === 'invited' ? t.statusInvited : c.has_app ? t.statusApp : t.statusEmail}</T>
          {unverified.includes(c.id) ? <T variant="small">{t.unverified}</T> : null}
          {c.status === 'active' && c.has_app && !unverified.includes(c.id) && removing !== c.id ? (
            <Button kind="quiet" label={t.editNote} accessibilityLabel={t.noteFor(c.display_name)} onPress={() => router.push(`/contact/${c.id}`)} />
          ) : null}
          {removing === c.id ? (
            <>
              <T>{t.removeConfirm(c.display_name)}</T>
              <Button kind="danger" label={t.remove} onPress={() => void remove(c.id)} />
              <Button kind="quiet" label={t.cancel} onPress={() => setRemoving(null)} />
            </>
          ) : (
            <Button kind="quiet" label={t.remove} accessibilityLabel={`${t.remove}: ${c.display_name}`} onPress={() => setRemoving(c.id)} />
          )}
        </Card>
      ))}
      {contacts.length < 5 ? <Invite /> : null}
    </Screen>
  );
}
