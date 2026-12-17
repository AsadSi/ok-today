// Remote push through Expo. Needs a real phone and an EAS project id (phase 4); silently off until then.
import Constants from 'expo-constants';
import { router } from 'expo-router';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

import { api } from '@/lib/api';

export async function registerForPush(): Promise<void> {
  if (Platform.OS !== 'ios' && Platform.OS !== 'android') return;
  try {
    if (!(await Notifications.getPermissionsAsync()).granted) return;
    const projectId = Constants.expoConfig?.extra?.eas?.projectId as string | undefined;
    const { data } = await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
    await api.pushToken(data, Platform.OS);
  } catch {
    // No push on this device or build. Email alerts to other contacts are unaffected.
  }
}

/** Opens the right screen when a push about someone you look after is tapped. */
export function onPushTap(): () => void {
  if (Platform.OS === 'web') return () => {};
  const handle = (r: Notifications.NotificationResponse | null) => {
    const data = r?.notification.request.content.data;
    if (typeof data?.template !== 'string') return;
    Notifications.clearLastNotificationResponse();
    if (['alert', 'alert_reminder', 'on_it', 'back_ok'].includes(data.template)) router.push('/looking-after');
  };
  handle(Notifications.getLastNotificationResponse());
  const sub = Notifications.addNotificationResponseReceivedListener(handle);
  return () => sub.remove();
}
