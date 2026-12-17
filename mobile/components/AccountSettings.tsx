import { router } from 'expo-router';
import { useState } from 'react';

import { api } from '@/lib/api';
import { useApp } from '@/state/app';
import { Button, Card, ErrorText, Field, T } from './ui';

export function AccountSettings() {
  const { t, me, reload, reset, errorText } = useApp();
  const [email, setEmail] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!me) return null;
  const value = email ?? me.recovery_email ?? '';

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorText(e));
    }
  }

  return (
    <>
      <T variant="heading">{t.recoveryEmail}</T>
      <Card>
        <T variant="small" muted>{t.recoveryEmailBody}</T>
        <Field label={t.email} value={value} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} />
        {me.recovery_email && email === null ? <T variant="small">{me.recovery_email_verified ? t.emailConfirmed : t.emailWaiting}</T> : null}
        {value.trim() && (value.trim() !== me.recovery_email || !me.recovery_email_verified) ? (
          <Button kind="quiet" label={t.sendConfirm} onPress={() => void run(async () => { await api.setRecoveryEmail(value.trim()); await reload(); setEmail(null); })} />
        ) : null}
      </Card>

      {confirming ? (
        <Card>
          <T>{t.deleteConfirm}</T>
          <Button kind="danger" label={t.deleteYes} onPress={() => void run(async () => { await api.deleteAccount(); router.replace('/'); await reset(); })} />
          <Button kind="quiet" label={t.cancel} onPress={() => setConfirming(false)} />
        </Card>
      ) : (
        <Button kind="danger" label={t.deleteAccount} onPress={() => setConfirming(true)} />
      )}
      <ErrorText>{error}</ErrorText>
    </>
  );
}
