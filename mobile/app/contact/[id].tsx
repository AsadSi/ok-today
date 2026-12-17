import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { Button, ErrorText, Field, Screen, T } from '@/components/ui';
import { readMyNote, writeMyNote } from '@/lib/private';
import { useApp } from '@/state/app';

export default function NoteEditor() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, me, reload, errorText } = useApp();
  const contact = me?.contacts.find((c) => c.id === id);
  const [edits, setEdits] = useState<{ text?: string; phone?: string }>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const leave = () => (router.canGoBack() ? router.back() : router.replace('/contacts'));

  if (!contact) return <Screen><Button kind="quiet" label={t.back} onPress={leave} /></Screen>;
  const note = { ...readMyNote(contact), ...edits };

  async function save() {
    if (!contact) return;
    setBusy(true);
    setError(null);
    try {
      await writeMyNote(contact, { text: note.text.trim(), phone: note.phone.trim() });
      await reload();
      leave();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <Screen footer={<>
      <ErrorText>{error}</ErrorText>
      <Button label={t.save} disabled={busy} onPress={() => void save()} />
      <Button kind="quiet" label={t.cancel} onPress={leave} />
    </>}>
      <T variant="title">{t.noteFor(contact.display_name)}</T>
      <T muted>{t.noteHint}</T>
      <Field label={t.noteText} value={note.text} onChangeText={(text) => setEdits({ ...edits, text })} multiline maxLength={4000} />
      <Field label={t.notePhone} value={note.phone} onChangeText={(phone) => setEdits({ ...edits, phone })} keyboardType="phone-pad" maxLength={40} />
    </Screen>
  );
}
