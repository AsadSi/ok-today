// Run with: npm run test:crypto   (node --test, native TypeScript stripping)
// Node modules come in through dynamic imports so Node globals never leak into the app's types.
type TestFn = (name: string, fn: () => void) => void;
type Assert = {
  equal(actual: unknown, expected: unknown): void;
  notEqual(actual: unknown, expected: unknown): void;
  throws(fn: () => unknown): void;
};
const load = (specifier: string): Promise<unknown> => import(specifier);
const { test } = (await load('node:test')) as { test: TestFn };
const assert = ((await load('node:assert/strict')) as { default: Assert }).default;
const C = (await load('./crypto.ts')) as typeof import('./crypto');

const sara = C.generateKeyPair();
const jonas = C.generateKeyPair();
const eve = C.generateKeyPair();
const id = 'c0ffee';
const seal = (text = 'Spare key is under the mat') => C.seal(text, sara.secretKey, jonas.publicKey, 'note', id);

test('the contact can read it', () => {
  assert.equal(C.open(seal(), jonas.secretKey, sara.publicKey, 'note', id), 'Spare key is under the mat');
});
test('the checker can read it back', () => {
  assert.equal(C.open(seal(), sara.secretKey, jonas.publicKey, 'note', id), 'Spare key is under the mat');
});
test('Danish letters and emoji survive', () => {
  assert.equal(C.open(seal('Nøglen ligger hos Åse 🐈'), jonas.secretKey, sara.publicKey, 'note', id), 'Nøglen ligger hos Åse 🐈');
});
test('empty text', () => {
  assert.equal(C.open(seal(''), jonas.secretKey, sara.publicKey, 'note', id), '');
});
test('someone else cannot read it', () => {
  assert.throws(() => C.open(seal(), eve.secretKey, sara.publicKey, 'note', id));
});
test('a different claimed sender is rejected', () => {
  assert.throws(() => C.open(seal(), jonas.secretKey, eve.publicKey, 'note', id));
});
test('a note cannot be passed off as a name', () => {
  assert.throws(() => C.open(seal(), jonas.secretKey, sara.publicKey, 'name', id));
});
test('a note cannot be moved to another contact', () => {
  assert.throws(() => C.open(seal(), jonas.secretKey, sara.publicKey, 'note', 'other'));
});
test('changed ciphertext is rejected', () => {
  const s = seal();
  const bytes = C.fromB64u(s.ciphertext);
  bytes[0] ^= 1;
  assert.throws(() => C.open({ ...s, ciphertext: C.toB64u(bytes) }, jonas.secretKey, sara.publicKey, 'note', id));
});
test('changed nonce is rejected', () => {
  const s = seal();
  const bytes = C.fromB64u(s.nonce);
  bytes[0] ^= 1;
  assert.throws(() => C.open({ ...s, nonce: C.toB64u(bytes) }, jonas.secretKey, sara.publicKey, 'note', id));
});
test('every message gets a new nonce', () => {
  assert.notEqual(seal().nonce, seal().nonce);
});
test('plaintext is not visible in the ciphertext', () => {
  assert.equal(new TextDecoder().decode(C.fromB64u(seal().ciphertext)).includes('Spare'), false);
});
test('base64url rejects junk', () => {
  assert.throws(() => C.fromB64u('not base64!'));
});
test('note parsing fills in missing fields', () => {
  assert.equal(C.parseNote('{"text":"hi"}').phone, '');
});

const secret = C.newSecret();
const proof = C.pairProof(secret, sara.publicKey, jonas.publicKey);

test('fingerprint tells keys apart', () => {
  assert.equal(C.fingerprint(sara.publicKey), C.fingerprint(sara.publicKey));
  assert.notEqual(C.fingerprint(sara.publicKey), C.fingerprint(eve.publicKey));
});
test('proof matches for the right keys and secret', () => {
  assert.equal(C.pairProof(secret, sara.publicKey, jonas.publicKey), proof);
});
test('proof fails if the server swaps in its own contact key', () => {
  assert.notEqual(C.pairProof(secret, sara.publicKey, eve.publicKey), proof);
});
test('proof fails if the server swaps in its own checker key', () => {
  assert.notEqual(C.pairProof(secret, eve.publicKey, jonas.publicKey), proof);
});
test('proof fails without the secret from the link', () => {
  assert.notEqual(C.pairProof(C.newSecret(), sara.publicKey, jonas.publicKey), proof);
});
