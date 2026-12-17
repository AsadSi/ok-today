// Glue between the crypto and the API: reading and writing the encrypted name and note.
import { api, mySecretKey, type Me, type Person, type StoredNote } from '@/lib/api';
import { open, parseNote, publicKeyOf, seal, type Kind, type Note } from '@/lib/crypto';

function read(notes: StoredNote[], kind: Kind, theirPublic: string, contactId: string): string | null | undefined {
  const n = notes.find((x) => x.kind === kind);
  if (!n) return undefined;
  try {
    return open(n, mySecretKey(), theirPublic, kind, contactId);
  } catch {
    return null; // exists, but can't be opened
  }
}

/** What a contact can see about a person they look after. `note` is null if it can't be decrypted. */
export function readPerson(p: Person): { name: string | null; note: Note | null | undefined } {
  const name = read(p.notes, 'name', p.public_key, p.contact_id) || null;
  const raw = read(p.notes, 'note', p.public_key, p.contact_id);
  try {
    return { name, note: typeof raw === 'string' ? parseNote(raw) : raw };
  } catch {
    return { name, note: null };
  }
}

type Contact = Me['contacts'][number];

export function readMyNote(c: Contact): Note {
  const raw = c.public_key ? read(c.notes, 'note', c.public_key, c.id) : null;
  try {
    return raw ? parseNote(raw) : { text: '', phone: '' };
  } catch {
    return { text: '', phone: '' };
  }
}

export async function writeMyNote(c: Contact, note: Note) {
  if (!c.public_key) return;
  const key = mySecretKey();
  await api.putNote(c.id, 'note', seal(JSON.stringify(note), key, c.public_key, 'note', c.id), publicKeyOf(key));
}

/** Makes sure every contact with the app has the current name, encrypted for them. */
export async function syncName(me: Me, name: string) {
  if (!name) return;
  const key = mySecretKey();
  for (const c of me.contacts) {
    if (c.status !== 'active' || !c.public_key) continue;
    if (read(c.notes, 'name', c.public_key, c.id) === name) continue;
    await api.putNote(c.id, 'name', seal(name, key, c.public_key, 'name', c.id), publicKeyOf(key));
  }
}
