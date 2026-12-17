import { getCalendars, getLocales } from 'expo-localization';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState, useColorScheme } from 'react-native';

import { themes, type Theme } from '@/constants/theme';
import { da } from '@/i18n/da';
import { en, type Strings } from '@/i18n/en';
import { api, ApiError, ensureAccount, forgetAccount, type Language, type Me } from '@/lib/api';
import { syncName } from '@/lib/private';
import { registerForPush } from '@/lib/push';
import { onCheckInAction, syncReminders } from '@/lib/reminders';
import { getItem, setItem } from '@/lib/storage';

type Ctx = {
  t: Strings;
  theme: Theme;
  lang: Language;
  setLang: (l: Language) => Promise<void>;
  largeText: boolean;
  setLargeText: (v: boolean) => void;
  me: Me | null;
  loadError: boolean;
  reload: () => Promise<void>;
  update: (me: Me) => void;
  onboarded: boolean;
  finishOnboarding: () => void;
  restartOnboarding: () => void;
  signedOut: boolean;
  reset: () => Promise<void>;
  name: string;
  setName: (v: string) => Promise<void>;
  time: (d: Date) => string;
  date: (d: Date) => string;
  errorText: (e: unknown) => string;
};

const Context = createContext<Ctx | null>(null);

export function useApp(): Ctx {
  const ctx = useContext(Context);
  if (!ctx) throw new Error('useApp outside AppProvider');
  return ctx;
}

const deviceLanguage = (): Language => (getLocales()[0]?.languageCode === 'da' ? 'da' : 'en');
const deviceTimezone = () => getCalendars()[0]?.timeZone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;

export function AppProvider({ children }: { children: ReactNode }) {
  const scheme = useColorScheme();
  const [loaded, setLoaded] = useState(false);
  const [lang, setLangState] = useState<Language>(deviceLanguage);
  const [largeText, setLargeTextState] = useState(false);
  const [onboarded, setOnboarded] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [name, setNameState] = useState('');
  const [loadError, setLoadError] = useState(false);
  const [signedOut, setSignedOut] = useState(false);
  const langRef = useRef(lang);
  useEffect(() => {
    langRef.current = lang;
  }, [lang]);
  // Only one account may be created, even if reload() is called twice at once.
  const account = useRef<Promise<void> | null>(null);

  const reload = useCallback(async () => {
    try {
      account.current ??= ensureAccount(langRef.current, deviceTimezone()).catch((e) => {
        account.current = null;
        throw e;
      });
      await account.current;
      setMe(await api.me());
      setLoadError(false);
      setSignedOut(false);
    } catch (e) {
      // 401: the account was deleted, or moved to another phone.
      if (e instanceof ApiError && e.status === 401) setSignedOut(true);
      else setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      const [l, big, done, myName] = await Promise.all([getItem('ok.lang'), getItem('ok.largeText'), getItem('ok.onboarded'), getItem('ok.name')]);
      setNameState(myName ?? '');
      if (l === 'en' || l === 'da') {
        setLangState(l);
        langRef.current = l;
      }
      setLargeTextState(big === '1');
      setOnboarded(done === '1');
      setLoaded(true);
      await reload();
    })();
    const sub = AppState.addEventListener('change', (s) => s === 'active' && void reload());
    const timer = setInterval(() => void reload(), 30_000);
    return () => {
      sub.remove();
      clearInterval(timer);
    };
  }, [reload]);

  useEffect(
    () =>
      onCheckInAction(() => {
        void (async () => {
          await account.current;
          setMe(await api.checkIn('notification'));
        })().catch(() => setLoadError(true));
      }),
    [],
  );

  // A contact who accepted after the name was typed still needs their copy of it.
  useEffect(() => {
    if (me && name) void syncName(me, name).catch(() => {});
  }, [me, name]);

  const hasAccount = !!me;
  useEffect(() => {
    if (hasAccount && onboarded) void registerForPush();
  }, [hasAccount, onboarded]);

  const t = lang === 'da' ? da : en;
  const locale = lang === 'da' ? 'da-DK' : 'en-GB';
  const time = useCallback((d: Date) => d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }), [locale]);
  const date = useCallback((d: Date) => d.toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' }), [locale]);

  const reminderKey = me ? `${me.schedule?.next_deadline}|${me.open_alert?.id}|${lang}` : null;
  const meRef = useRef(me);
  useEffect(() => {
    meRef.current = me;
  }, [me]);
  useEffect(() => {
    if (reminderKey && meRef.current) void syncReminders(meRef.current, t, time);
  }, [reminderKey, t, time]);

  const errorText = useCallback((e: unknown) => (e instanceof ApiError && e.status === 0 ? t.errorOffline : t.errorGeneric), [t]);

  const value = useMemo<Ctx>(
    () => ({
      t, lang, largeText, me, loadError, reload, onboarded, time, date, name,
      setName: async (v) => {
        setNameState(v);
        await setItem('ok.name', v);
      },
      restartOnboarding: () => setOnboarded(false),
      signedOut,
      reset: async () => {
        await forgetAccount();
        account.current = null;
        setMe(null);
        setNameState('');
        setSignedOut(false);
        setOnboarded(false);
        await reload();
      },
      theme: themes[scheme === 'dark' ? 'dark' : 'light'],
      update: setMe,
      setLang: async (l) => {
        // The server writes emails and pushes in this language, so it has to know.
        if (me?.schedule) {
          const { rhythm, due_time, heat_mode, city } = me.schedule;
          setMe(await api.saveSchedule({ rhythm, due_time, heat_mode, city, language: l }));
        }
        setLangState(l);
        await setItem('ok.lang', l);
      },
      setLargeText: (v) => {
        setLargeTextState(v);
        void setItem('ok.largeText', v ? '1' : '0');
      },
      finishOnboarding: () => {
        setOnboarded(true);
        void setItem('ok.onboarded', '1');
      },
      errorText,
    }),
    [t, lang, largeText, me, loadError, reload, onboarded, time, date, name, scheme, errorText, signedOut],
  );

  if (!loaded) return null;
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
