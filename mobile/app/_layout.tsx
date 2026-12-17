import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { Onboarding } from '@/components/Onboarding';
import { AppProvider, useApp } from '@/state/app';

function Root() {
  const { onboarded, theme } = useApp();
  return (
    <>
      <StatusBar style="auto" />
      {onboarded ? <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.bg } }} /> : <Onboarding />}
    </>
  );
}

export default function RootLayout() {
  return (
    <AppProvider>
      <Root />
    </AppProvider>
  );
}
