// Glue between the crypto and the API: pairing, and reading and writing the encrypted name and note.
// Nothing is encrypted for, or decrypted from, a key that wasn't verified through the invite link.
import { api, mySecretKey, type Me, type Person, type StoredNote } from '@/lib/api';
import { fingerprint, newSecret, open, pairProof, parseNote, publicKeyOf, seal, type Kind, type Note } from '@/lib/crypto';
import { getItem, setItem } from '@/lib/storage';

/** Creates an invite. The secret stays on this phone and in the link's #fragment. */
export async function createInvite(displayName: string, email: string | null): Promise<string> {
  const { invite_url, contact_id } = await api.invite(displayName, email);
  if (email) return invite_url;
  const secret = newSecret();
  await setItem(`ok.secret.${contact_id}`, secret);
  return `${invite_url}#f=${fingerprint(publicKeyOf(mySecretKey()))}&s=${secret}`;
}

export class WrongKeyError extends Error {}

/** Accepts an invite, after checking that the server shows the key the link was made for. */
export async function acceptInvite(token: string, f: string, s: string) {
  const { public_key: checker } = await api.peekInvite(token);
  if (fingerprint(checker) !== f) throw new WrongKeyError();
  const { contact_id } = await api.accept(token, pairProof(s, checker, publicKeyOf(mySecretKey())));
  await setItem(`ok.pin.${contact_id}`, checker);
}

type Contact = Me['contacts'][number];

/** True if this contact's key is the one that was on the phone that opened our invite link. */
export async function isVerified(c: Contact): Promise<boolean> {
  if (!c.public_key) return false;
  const pinned = await getItem(`ok.pin.${c.id}`);
  if (pinned) return pinned === c.public_key;
  const secret = await getItem(`ok.secret.${c.id}`);
  if (!secret || pairProof(secret, publicKeyOf(mySecretKey()), c.public_key) !== c.key_proof) return false;
  await setItem(`ok.pin.${c.id}`, c.public_key);
  return true;
}

function read(notes: StoredNote[], kind: Kind, theirPublic: string, contactId: string): string | null | undefined {
  const n = notes.find((x) => x.kind === kind);
  if (!n) return undefined;
  try {
    return open(n, mySecretKey(), theirPublic, kind, contactId);
  } catch {
    return null; // exists, but can't be opened
  }
}

/** What a contact sees about a person they look after. `note` is null if it can't be trusted or opened. */
export type Readable = { name: string | null; note: Note | null | undefined };

export async function readPerson(p: Person): Promise<Readable> {
  if ((await getItem(`ok.pin.${p.contact_id}`)) !== p.public_key) return { name: null, note: p.notes.length ? null : undefined };
  const name = read(p.notes, 'name', p.public_key, p.contact_id) || null;
  const raw = read(p.notes, 'note', p.public_key, p.contact_id);
  try {
    return { name, note: typeof raw === 'string' ? parseNote(raw) : raw };
  } catch {
    return { name, note: null };
  }
}

export function readMyNote(c: Contact): Note {
  const raw = c.public_key ? read(c.notes, 'note', c.public_key, c.id) : null;
  try {
    return raw ? parseNote(raw) : { text: '', phone: '' };
  } catch {
    return { text: '', phone: '' };
  }
}

export async function writeMyNote(c: Contact, note: Note) {
  if (!c.public_key || !(await isVerified(c))) throw new WrongKeyError();
  const key = mySecretKey();
  await api.putNote(c.id, 'note', seal(JSON.stringify(note), key, c.public_key, 'note', c.id), publicKeyOf(key));
}

/** Makes sure every verified contact with the app has the current name, encrypted for them. */
export async function syncName(me: Me, name: string) {
  if (!name) return;
  const key = mySecretKey();
  for (const c of me.contacts) {
    if (c.status !== 'active' || !c.public_key || !(await isVerified(c))) continue;
    if (read(c.notes, 'name', c.public_key, c.id) === name) continue;
    await api.putNote(c.id, 'name', seal(name, key, c.public_key, 'name', c.id), publicKeyOf(key));
  }
}
