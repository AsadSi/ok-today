import { View } from 'react-native';

import { Screen, T } from '@/components/ui';
import { useApp } from '@/state/app';

// The list itself is phase 3.
export default function LookingAfter() {
  const { t } = useApp();
  return (
    <Screen>
      <T variant="title">{t.tabLooking}</T>
      <View style={{ flex: 1, justifyContent: 'center', gap: 8 }}>
        <T center variant="heading">{t.lookingEmptyTitle}</T>
        <T center muted>{t.lookingEmptyBody}</T>
      </View>
    </Screen>
  );
}
