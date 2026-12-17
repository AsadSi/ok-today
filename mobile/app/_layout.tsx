import { Stack, usePathname } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import { Onboarding } from '@/components/Onboarding';
import { onPushTap } from '@/lib/push';
import { AppProvider, useApp } from '@/state/app';

function Root() {
  const { onboarded, theme } = useApp();
  // Someone opening an invite link goes straight to it, set up or not.
  const path = usePathname();
  const invited = path.startsWith('/invite/') || path === '/recover' || path.startsWith('/recover/');
  useEffect(() => (onboarded ? onPushTap() : undefined), [onboarded]);
  return (
    <>
      <StatusBar style="auto" />
      {onboarded || invited ? <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.bg } }} /> : <Onboarding />}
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
