import { router } from 'expo-router';
import { useState } from 'react';

import { Button, ErrorText, Field, Screen, T } from '@/components/ui';
import { api } from '@/lib/api';
import { useApp } from '@/state/app';

export default function Recover() {
  const { t, errorText } = useApp();
  const [email, setEmail] = useState('');
  const [link, setLink] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    setError(null);
    try {
      await api.startRecovery(email.trim());
      setSent(true);
    } catch (e) {
      setError(errorText(e));
    }
  }

  function open() {
    const token = /recover\/([A-Za-z0-9_.:-]+)$/.exec(link.trim())?.[1];
    if (!token) return setError(t.recoverBadLink);
    router.push({ pathname: '/recover/[token]', params: { token } });
  }

  return (
    <Screen>
      <Button kind="quiet" label={t.back} onPress={() => router.replace('/')} />
      <T variant="title">{t.recoverTitle}</T>
      <T muted>{t.recoverBody}</T>
      <Field label={t.email} value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} />
      <Button label={t.recoverSend} disabled={!email.trim()} onPress={() => void send()} />
      {sent ? <T center accessibilityLiveRegion="polite">{t.recoverSent}</T> : null}
      <Field label={t.recoverPaste} value={link} onChangeText={setLink} autoCapitalize="none" autoCorrect={false} />
      {link.trim() ? <Button kind="quiet" label={t.recoverOpen} onPress={open} /> : null}
      <ErrorText>{error}</ErrorText>
    </Screen>
  );
}
