// Local reminders, 3 h and 1 h before the deadline. They work without the server.
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

import type { Me } from '@/lib/api';
import type { Strings } from '@/i18n/en';

export const CHECK_IN_ACTION = 'check-in';
const CATEGORY = 'reminder';
const supported = Platform.OS !== 'web';

if (supported) {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
  });
}

export async function askForPermission(): Promise<void> {
  if (!supported) return;
  if (Platform.OS === 'android') {
    // eslint-disable-next-line import/namespace -- exported, but through a re-export eslint can't follow
    await Notifications.setNotificationChannelAsync('default', { name: 'OK Today', importance: Notifications.AndroidImportance.HIGH });
  }
  await Notifications.requestPermissionsAsync();
}

let queue: Promise<void> = Promise.resolve();

/** Replaces all scheduled reminders with the ones for this state. Calls run one after another. */
export function syncReminders(me: Me, t: Strings, formatTime: (d: Date) => string): Promise<void> {
  if (!supported) return Promise.resolve();
  queue = queue
    .then(async () => {
      await Notifications.cancelAllScheduledNotificationsAsync();
      if (!me.schedule || me.open_alert) return;
      await Notifications.setNotificationCategoryAsync(CATEGORY, [
        { identifier: CHECK_IN_ACTION, buttonTitle: t.imOk, options: { opensAppToForeground: true } },
      ]);
      const deadline = new Date(me.schedule.next_deadline);
      for (const hours of [3, 1]) {
        const date = new Date(deadline.getTime() - hours * 3_600_000);
        if (date.getTime() <= Date.now()) continue;
        await Notifications.scheduleNotificationAsync({
          content: { title: t.reminderTitle, body: t.reminderBody(formatTime(deadline)), categoryIdentifier: CATEGORY, sound: 'default' },
          trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date },
        });
      }
    })
    .catch(() => {});
  return queue;
}

/** Calls back when the "I'm OK" action on a reminder is tapped. Returns an unsubscribe function. */
export function onCheckInAction(callback: () => void): () => void {
  if (!supported) return () => {};
  const handle = (r: Notifications.NotificationResponse | null) => {
    if (r?.actionIdentifier !== CHECK_IN_ACTION) return;
    Notifications.clearLastNotificationResponse();
    callback();
  };
  handle(Notifications.getLastNotificationResponse());
  const sub = Notifications.addNotificationResponseReceivedListener(handle);
  return () => sub.remove();
}
