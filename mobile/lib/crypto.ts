/**
 * End-to-end encryption for the private note and the checker's name.
 * Same primitives as the Us app. Pure TypeScript: runs in Expo Go, on web and in Node.
 *
 *   key        = HKDF-SHA256(X25519(mySecret, theirPublic), salt = nonce, info = "ok-note-v1|<kind>|<contactId>")
 *   ciphertext = XChaCha20-Poly1305(key, nonce, aad = info)
 *
 * The kind and contact id are bound in, so the server can't pass a name off as a note
 * or move a note to another contact. The shared secret is the same from both ends, so
 * the checker can also read back what they wrote.
 */
import { xchacha20poly1305 } from '@noble/ciphers/chacha.js';
import { x25519 } from '@noble/curves/ed25519.js';
import { hkdf } from '@noble/hashes/hkdf.js';
import { hmac } from '@noble/hashes/hmac.js';
import { sha256 } from '@noble/hashes/sha2.js';

export type Kind = 'name' | 'note';
export type Sealed = { ciphertext: string; nonce: string };

type RandomSource = (n: number) => Uint8Array;
let random: RandomSource = (n) => globalThis.crypto.getRandomValues(new Uint8Array(n));

/** Hermes has no crypto.getRandomValues: the app passes expo-crypto's getRandomBytes. */
export function setRandomSource(fn: RandomSource) {
  random = fn;
}

export function toB64u(bytes: Uint8Array): string {
  let s = '';
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function fromB64u(s: string): Uint8Array {
  if (!/^[A-Za-z0-9_-]*$/.test(s)) throw new Error('Invalid base64url');
  return Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
}

export function generateKeyPair() {
  const secretKey = random(32);
  return { secretKey: toB64u(secretKey), publicKey: toB64u(x25519.getPublicKey(secretKey)) };
}

export function publicKeyOf(secretKey: string): string {
  return toB64u(x25519.getPublicKey(fromB64u(secretKey)));
}

function derive(mySecret: string, theirPublic: string, nonce: Uint8Array, kind: Kind, contactId: string) {
  const info = new TextEncoder().encode(`ok-note-v1|${kind}|${contactId}`);
  const shared = x25519.getSharedSecret(fromB64u(mySecret), fromB64u(theirPublic));
  return { info, key: hkdf(sha256, shared, nonce, info, 32) };
}

export function seal(text: string, mySecret: string, theirPublic: string, kind: Kind, contactId: string): Sealed {
  const nonce = random(24);
  const { key, info } = derive(mySecret, theirPublic, nonce, kind, contactId);
  return {
    ciphertext: toB64u(xchacha20poly1305(key, nonce, info).encrypt(new TextEncoder().encode(text))),
    nonce: toB64u(nonce),
  };
}

/** Throws if the data was changed, or wasn't made for these keys, this kind and this contact. */
export function open(sealed: Sealed, mySecret: string, theirPublic: string, kind: Kind, contactId: string): string {
  const nonce = fromB64u(sealed.nonce);
  const { key, info } = derive(mySecret, theirPublic, nonce, kind, contactId);
  return new TextDecoder().decode(xchacha20poly1305(key, nonce, info).decrypt(fromB64u(sealed.ciphertext)));
}

/*
 * Key verification. The server hands out public keys, so on its own it could hand out its own.
 * An invite link therefore carries, after the #, a fingerprint of the checker's key and a one-time
 * secret. The contact checks the checker's key against the fingerprint; the checker checks the
 * contact's key against an HMAC made with the secret. The server sees neither value from the link.
 */
export function fingerprint(publicKey: string): string {
  return toB64u(sha256(fromB64u(publicKey)).slice(0, 16));
}

export function newSecret(): string {
  return toB64u(random(16));
}

export function pairProof(secret: string, checkerPublic: string, contactPublic: string): string {
  return toB64u(hmac(sha256, fromB64u(secret), new TextEncoder().encode(`ok-pair-v1|${checkerPublic}|${contactPublic}`)));
}

/** What goes inside a "note": free text plus an optional phone number for the "Call them" button. */
export type Note = { text: string; phone: string };

export function parseNote(plain: string): Note {
  const v = JSON.parse(plain) as Partial<Note>;
  return { text: typeof v.text === 'string' ? v.text : '', phone: typeof v.phone === 'string' ? v.phone : '' };
}
