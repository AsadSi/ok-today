// The backend client. Auth is a bearer token from POST /accounts (same as the Us app).
import Constants from 'expo-constants';
import { getRandomBytes } from 'expo-crypto';
import { Platform } from 'react-native';

import { generateKeyPair, setRandomSource, type Kind, type Sealed } from '@/lib/crypto';
import { getItem, removeItem, setItem } from '@/lib/storage';

if (Platform.OS !== 'web') setRandomSource((n) => getRandomBytes(n));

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
export type StoredNote = Sealed & { kind: Kind; sender_pubkey: string };
export type Person = {
  contact_id: string;
  public_key: string;
  status: 'ok' | 'due_soon' | 'missed' | 'on_it' | 'paused';
  last_checkin: string | null;
  alert_id: string | null;
  notes: StoredNote[];
};
export type Me = {
  id: string;
  recovery_email: string | null;
  recovery_email_verified: boolean;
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
  contacts: { id: string; display_name: string; status: 'invited' | 'active'; has_app: boolean; public_key: string | null; key_proof: string; notes: StoredNote[] }[];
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

let secretKey: string | null = null;

/** This phone's X25519 secret key. Available after ensureAccount(). */
export function mySecretKey(): string {
  if (!secretKey) throw new Error('No key loaded');
  return secretKey;
}

/** Loads this phone's account, registering it on first launch. */
export async function ensureAccount(language: Language, timezone: string): Promise<void> {
  token = await getItem('ok.token');
  if (token) {
    secretKey = await getItem('ok.secretKey');
    return;
  }
  // The secret key never leaves the phone.
  const keys = generateKeyPair();
  await setItem('ok.secretKey', keys.secretKey);
  secretKey = keys.secretKey;
  const created = await request<{ token: string }>('POST', '/accounts', { public_key: keys.publicKey, language, timezone });
  await setItem('ok.token', created.token);
  token = created.token;
}

/** Forgets this phone's account (after deleting it, or when the server no longer knows it). */
export async function forgetAccount(): Promise<void> {
  token = null;
  secretKey = null;
  await Promise.all(['ok.token', 'ok.secretKey', 'ok.name', 'ok.city', 'ok.onboarded'].map(removeItem));
}

/** Moves an existing account to this phone, with a new key pair. */
export async function finishRecovery(linkToken: string): Promise<void> {
  const keys = generateKeyPair();
  const result = await request<{ token: string }>('POST', '/recovery/finish', { token: linkToken, public_key: keys.publicKey });
  await setItem('ok.secretKey', keys.secretKey);
  await setItem('ok.token', result.token);
  secretKey = keys.secretKey;
  token = result.token;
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
  deleteAccount: () => request<void>('DELETE', '/accounts/me'),
  setRecoveryEmail: (email: string) => request<void>('POST', '/me/recovery-email', { email }),
  startRecovery: (email: string) => request<void>('POST', '/recovery/start', { email }),
  checkIn: (source: 'app' | 'notification') => request<Me>('POST', '/me/checkin', { source }),
  saveSchedule: (body: ScheduleBody) => request<Me>('PUT', '/me/schedule', body),
  pause: (until: Date) => request<Me>('POST', '/me/pause', { until: until.toISOString() }),
  resume: () => request<Me>('DELETE', '/me/pause'),
  invite: (displayName: string, email: string | null) =>
    request<{ invite_url: string; contact_id: string }>('POST', '/contacts/invites', { display_name: displayName, email }),
  removeContact: (id: string) => request<void>('DELETE', `/contacts/${id}`),
  peekInvite: (inviteToken: string) => request<{ public_key: string }>('GET', `/contacts/invites/${encodeURIComponent(inviteToken)}`),
  accept: (inviteToken: string, proof: string) =>
    request<{ contact_id: string }>('POST', `/contacts/invites/${encodeURIComponent(inviteToken)}/accept`, { proof }),
  lookingAfter: () => request<{ people: Person[] }>('GET', '/looking-after'),
  onIt: (alertId: string) => request<unknown>('POST', `/alerts/${alertId}/on-it`, {}),
  putNote: (contactId: string, kind: Kind, sealed: Sealed, senderPubkey: string) =>
    request<void>('PUT', `/contacts/${contactId}/notes`, { kind, ...sealed, sender_pubkey: senderPubkey }),
  pushToken: (expoToken: string, platform: 'ios' | 'android') => request<void>('POST', '/me/push-token', { expo_token: expoToken, platform }),
};
