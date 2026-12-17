/**
 * A pretend second phone for testing against the local backend. Uses the app's real crypto.
 *
 *   npm run test-contact -- contact <invite link>   looks after you, and says "I'm on it" when you miss a check-in
 *   npm run test-contact -- checker                 asks to be looked after, then misses a check-in once you accept
 *
 * `checker` moves its own deadline into the past through docker-compose, so it only works in development.
 */
import { execFileSync } from 'node:child_process';

import { fingerprint, generateKeyPair, newSecret, open, pairProof, seal, type Kind } from '../lib/crypto.ts';

const BASE = process.env.API_URL ?? 'http://localhost:8000';
const keys = generateKeyPair();
let token = '';

async function api(method: string, path: string, body?: unknown): Promise<any> {
  const r = await fetch(`${BASE}/api/v1${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${method} ${path} → ${r.status} ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}

const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const say = (line: string) => console.log(`${new Date().toTimeString().slice(0, 8)}  ${line}`);

async function register() {
  token = (await api('POST', '/accounts', { public_key: keys.publicKey, timezone: 'Europe/Copenhagen' })).token;
}

async function contact(link: string) {
  const [, invite, f, s] = /invite\/([A-Za-z0-9_-]+)#f=([A-Za-z0-9_-]+)&s=([A-Za-z0-9_-]+)/.exec(link) ?? [];
  if (!invite) throw new Error('Give the whole invite link from the app, in quotes');
  await register();
  const { public_key } = await api('GET', `/contacts/invites/${invite}`);
  if (fingerprint(public_key) !== f) throw new Error('The key does not match the link');
  await api('POST', `/contacts/invites/${invite}/accept`, { proof: pairProof(s, public_key, keys.publicKey) });
  say('accepted the invite');
  let last = '';
  for (;;) {
    const { people } = await api('GET', '/looking-after');
    const p = people[0];
    if (!p) return say('no longer a contact');
    const read = (kind: Kind) => {
      const n = p.notes.find((x: { kind: Kind }) => x.kind === kind);
      if (!n) return '(none)';
      try {
        return open(n, keys.secretKey, p.public_key, kind, p.contact_id);
      } catch {
        return '(could not decrypt)';
      }
    };
    const now = `status: ${p.status}   name: ${read('name')}   note: ${read('note')}`;
    if (now !== last) say((last = now));
    if (p.status === 'missed' && p.alert_id) {
      await api('POST', `/alerts/${p.alert_id}/on-it`, {});
      say('tapped "I\'m on it"');
    }
    await sleep(3000);
  }
}

function dev(python: string) {
  const code = `import os, django\nos.environ["DJANGO_SETTINGS_MODULE"]="config.settings"; django.setup()\nfrom datetime import timedelta\nfrom django.utils import timezone\nfrom django.core.management import call_command\nfrom core.models import Schedule, Alert\n${python}\ncall_command("run_alerts")`;
  execFileSync('docker-compose', ['exec', '-T', 'backend', 'python', '-c', code], { cwd: new URL('../..', import.meta.url), stdio: ['ignore', 'ignore', 'inherit'] });
}

async function checker() {
  await register();
  const { id } = await api('GET', '/me');
  await api('PUT', '/me/schedule', { rhythm: 'daily', due_time: '10:00' });
  const { invite_url } = await api('POST', '/contacts/invites', { display_name: 'You' });
  const secret = newSecret();
  say(`paste this in the app, under Looking after:\n\n    ${invite_url}#f=${fingerprint(keys.publicKey)}&s=${secret}\n`);
  let friend: any;
  while (!friend) {
    await sleep(2000);
    friend = (await api('GET', '/me')).contacts.find((c: any) => c.status === 'active' && c.public_key);
  }
  if (pairProof(secret, keys.publicKey, friend.public_key) !== friend.key_proof) throw new Error('Could not verify the contact');
  const put = (kind: Kind, text: string) =>
    api('PUT', `/contacts/${friend.id}/notes`, { kind, ...seal(text, keys.secretKey, friend.public_key, kind, friend.id), sender_pubkey: keys.publicKey });
  await put('name', 'Sara');
  await put('note', JSON.stringify({ text: 'Spare key is with Bent in 2.th. My cat Misse needs feeding.', phone: '+45 12 34 56 78' }));
  say('accepted. Sent my encrypted name and private note');
  await sleep(6000);
  dev(`Schedule.objects.filter(account_id="${id}").update(next_deadline=timezone.now()-timedelta(minutes=45))`);
  dev(`Alert.objects.filter(checker_id="${id}").update(created_at=timezone.now()-timedelta(minutes=15))`);
  say('missed my check-in. The app should now show an alert for Sara');
  let last = '';
  for (;;) {
    const state = (await api('GET', '/me')).open_alert?.state ?? 'none';
    if (state !== last) {
      last = state;
      if (state === 'handled') {
        say('someone tapped "I\'m on it" → checking in as OK');
        await api('POST', '/me/checkin', {});
        dev('pass');
        return say('checked in. The app should show Sara as OK again');
      }
      say(`my alert: ${state}`);
    }
    await sleep(2000);
  }
}

const [mode, arg] = process.argv.slice(2);
if (mode === 'contact' && arg) await contact(arg);
else if (mode === 'checker') await checker();
else console.log('usage: npm run test-contact -- contact <invite link>\n       npm run test-contact -- checker');
