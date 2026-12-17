// The backend client. Auth is a bearer token from POST /accounts (same as the Us app).
import { x25519 } from '@noble/curves/ed25519.js';
import Constants from 'expo-constants';
import { getRandomBytes } from 'expo-crypto';
import { Platform } from 'react-native';

import { getItem, setItem } from '@/lib/storage';

function baseUrl(): string {
  if (process.env.EXPO_PUBLIC_API_URL) return process.env.EXPO_PUBLIC_API_URL;
  // In development the backend runs on the same machine that serves the app.
  if (__DEV__) {
    const host = Platform.OS === 'web' ? window.location.hostname : Constants.expoConfig?.hostUri?.split(':')[0];
    if (host) return `http://${host}:8000`;
  }
  return 'http://localhost:8000';
}

export type Rhythm = 'daily' | 'every_2_days';
export type Language = 'en' | 'da';
export type Me = {
  id: string;
  language: Language;
  timezone: string;
  schedule: null | {
    rhythm: Rhythm;
    due_time: string;
    next_deadline: string;
    paused_until: string | null;
    heat_mode: boolean;
    city: { lat: number; lon: number } | null;
  };
  last_checkin: string | null;
  contacts: { id: string; display_name: string; status: 'invited' | 'active'; has_app: boolean; public_key: string | null }[];
  open_alert: null | { id: string; state: 'grace' | 'alerted' | 'handled'; deadline: string };
};

export class ApiError extends Error {
  /** status 0 = the server could not be reached */
  constructor(public status: number) {
    super(`API error ${status}`);
  }
}

let token: string | null = null;

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15_000);
  let response: Response;
  try {
    response = await fetch(`${baseUrl()}/api/v1${path}`, {
      method,
      signal: controller.signal,
      headers: {
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0);
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) throw new ApiError(response.status);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function base64url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

/** Loads this phone's account, registering it on first launch. */
export async function ensureAccount(language: Language, timezone: string): Promise<void> {
  token = await getItem('ok.token');
  if (token) return;
  // The secret key stays on the phone. Phase 3 uses it for the private note.
  const secretKey = getRandomBytes(32); // any 32 random bytes are a valid X25519 secret key
  await setItem('ok.secretKey', base64url(secretKey));
  const created = await request<{ token: string }>('POST', '/accounts', {
    public_key: base64url(x25519.getPublicKey(secretKey)),
    language,
    timezone,
  });
  await setItem('ok.token', created.token);
  token = created.token;
}

type ScheduleBody = {
  rhythm: Rhythm;
  due_time: string;
  heat_mode?: boolean;
  city?: { lat: number; lon: number } | null;
  language?: Language;
  timezone?: string;
};

export const api = {
  me: () => request<Me>('GET', '/me'),
  checkIn: (source: 'app' | 'notification') => request<Me>('POST', '/me/checkin', { source }),
  saveSchedule: (body: ScheduleBody) => request<Me>('PUT', '/me/schedule', body),
  pause: (until: Date) => request<Me>('POST', '/me/pause', { until: until.toISOString() }),
  resume: () => request<Me>('DELETE', '/me/pause'),
  invite: (displayName: string, email: string | null) =>
    request<{ invite_url: string }>('POST', '/contacts/invites', { display_name: displayName, email }),
  removeContact: (id: string) => request<void>('DELETE', `/contacts/${id}`),
};
