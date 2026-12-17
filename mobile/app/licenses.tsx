import { router } from 'expo-router';

import { Button, Card, Screen, T } from '@/components/ui';
import { licenses } from '@/constants/licenses';
import { useApp } from '@/state/app';

export default function Licenses() {
  const { t } = useApp();
  return (
    <Screen>
      <Button kind="quiet" label={t.back} onPress={() => (router.canGoBack() ? router.back() : router.replace('/settings'))} />
      <T variant="title">{t.licenses}</T>
      <T muted>{t.licensesBody}</T>
      <Card>
        {licenses.map((l) => (
          <T key={l.name} variant="small">{`${l.name} ${l.version} · ${l.license}`}</T>
        ))}
      </Card>
    </Screen>
  );
}
