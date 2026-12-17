import { Tabs } from 'expo-router';
import { SymbolView, type SymbolViewProps } from 'expo-symbols';

import { useApp } from '@/state/app';

const icon = (name: SymbolViewProps['name']) => {
  function TabIcon({ color }: { color: unknown }) {
    return <SymbolView name={name} size={24} tintColor={color as string} />;
  }
  return TabIcon;
};

export default function TabsLayout() {
  const { t, theme } = useApp();
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: theme.accent, tabBarInactiveTintColor: theme.muted, tabBarStyle: { backgroundColor: theme.card, borderTopColor: theme.border }, sceneStyle: { backgroundColor: theme.bg } }}>
      <Tabs.Screen name="index" options={{ title: t.tabToday, tabBarIcon: icon({ ios: 'sun.max', android: 'wb_sunny', web: 'wb_sunny' }) }} />
      <Tabs.Screen name="looking-after" options={{ title: t.tabLooking, tabBarIcon: icon({ ios: 'heart', android: 'favorite', web: 'favorite' }) }} />
      <Tabs.Screen name="settings" options={{ title: t.tabSettings, tabBarIcon: icon({ ios: 'gearshape', android: 'settings', web: 'settings' }) }} />
    </Tabs>
  );
}
