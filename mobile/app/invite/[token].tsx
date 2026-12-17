import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, ErrorText, Screen, T } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { useApp } from '@/state/app';

export default function AcceptInvite() {
  const { token } = useLocalSearchParams<{ token: string }>();
  const { t, me, finishOnboarding, reload, errorText } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function leave() {
    finishOnboarding();
    router.replace('/looking-after');
  }

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      await api.accept(token);
      await reload();
      leave();
    } catch (e) {
      const status = e instanceof ApiError ? e.status : -1;
      setError(status === 404 ? t.acceptGone : status === 400 ? t.acceptOwn : status === 409 ? t.acceptAlready : errorText(e));
      setBusy(false);
    }
  }

  return (
    <Screen footer={<>
      <ErrorText>{error}</ErrorText>
      <Button label={t.acceptYes} disabled={busy || !me} onPress={() => void accept()} />
      <Button kind="quiet" label={t.acceptNo} onPress={leave} />
    </>}>
      <View style={{ flex: 1, justifyContent: 'center', gap: 16 }}>
        <T center aria-hidden style={{ fontSize: 72 }}>💚</T>
        <T center variant="title">{t.acceptTitle}</T>
        <T center muted>{t.acceptBody}</T>
        <T center muted variant="small">{t.notEmergency}</T>
      </View>
    </Screen>
  );
}
