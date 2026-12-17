import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, ErrorText, Screen, T } from '@/components/ui';
import { ApiError, finishRecovery } from '@/lib/api';
import { useApp } from '@/state/app';

export default function FinishRecovery() {
  const { token } = useLocalSearchParams<{ token: string }>();
  const { t, reload, finishOnboarding, errorText } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function go() {
    setBusy(true);
    setError(null);
    try {
      await finishRecovery(token);
      await reload();
      finishOnboarding();
      router.replace('/');
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? t.recoverGone : errorText(e));
      setBusy(false);
    }
  }

  return (
    <Screen footer={<>
      <ErrorText>{error}</ErrorText>
      <Button label={t.recoverConfirm} disabled={busy} onPress={() => void go()} />
      <Button kind="quiet" label={t.cancel} onPress={() => router.replace('/')} />
    </>}>
      <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
        <T center variant="title">{t.recoverConfirmTitle}</T>
        <T center muted>{t.recoverConfirmBody}</T>
      </View>
    </Screen>
  );
}
