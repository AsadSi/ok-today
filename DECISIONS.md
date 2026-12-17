# Decisions

Choices made where the spec left room. Newest last.

## Phase 0 (16 Dec 2026)
- **Docker on the Mac is Colima** (none was installed). Free, no Docker Desktop account.
- **`docker-compose.yml` is dev only** (Postgres 17 + backend, `DEBUG=1`). The production compose file comes in phase 4.
- **No Django admin, auth or sessions apps.** Accounts are device keys and the spec has no admin screen.
- **`/api/v1/health` runs `SELECT 1`**, so it fails when Postgres is down.
- **`test:crypto` is added in phase 3** with the crypto code; there is nothing to test before that.

## Phase 1 (16 Dec 2026)
- **Auth is the Us app's, unchanged:** register with the public key, get a random bearer token, the server stores only its SHA-256. It fits, so no challenge/HMAC.
- **The 12-hour rule skips to the following due time** (due 10:00, tap at 23:00 on Monday → next deadline Wednesday 10:00). The deadline always stays on the user's chosen time.
- **A due time that doesn't exist** on the spring DST night lands just after the jump; one that happens twice uses the first.
- **Grace push comes at least 10 min before contacts are told**, also when the server was down over the deadline. Normally this changes nothing (alert at deadline + 30).
- **Pausing closes an open alert** (and sends "back OK"). **Editing settings does not**, and can't move a deadline that has already passed.
- **Everything that changes a deadline or alert locks the checker's Schedule row first.** The job uses `skip_locked` on it.
- **Delivery is at-least-once.** A message is claimed, sent, then marked sent. If the process dies between the SMTP/Expo call and the mark, that one message is sent again. The alternative could lose an alert.
- **Messages about an alert that haven't gone out yet are deleted when it resolves.**
- **`run_alerts` exits with an error and skips the heartbeat** if an account failed or a message used up all its retries. It refuses to run in production without `EMAIL_HOST`.
- **Email links show a button (GET) and act on POST**, because mail scanners open links on their own.
- **Email-only contacts have no language or time zone**, so their emails use the checker's.
- **Additions to the spec's models:** `Alert.notified`, `Alert.created_at`, `Alert.reminder_sent_at`, `Outbox.alert`, `Outbox.next_attempt_at`, `Outbox.created_at`, `Contact.created_at`, `Account.token_hash`, and a constraint of one open alert per checker.
- **`POST /contacts/invites` takes `{display_name, email?}`**; with an email it sends the confirm link directly. `PUT /me/schedule` also takes optional `language` and `timezone`.
- **Rate limits:** 30 check-ins/hour (never applied while an alert is open), 10 invites/day, 5 recovery emails/hour.
- **Sent Outbox rows are deleted after 7 days.**
- **`invite_url` points to `/invite/<token>`**, a page that is built in phase 3.

## Phase 2 (16 Dec 2026)
- **The API address in development is derived** from the machine serving the app (port 8000), so Expo Go on the iPhone needs no `.env`. `EXPO_PUBLIC_API_URL` overrides it.
- **Time is picked with +/− steppers** (minutes in steps of 5) and "pause until a date" steps in days. Same code on iOS, Android and web, big targets, no date-picker dependency.
- **Onboarding is one component, not routes.** It is shown until the notifications step is finished or skipped.
- **The reminder's "I'm OK" action opens the app and checks in.** A background check-in isn't reliable in Expo when the app is closed.
- **Home shows success only after the server confirms the check-in.** There is no offline queue.
- **Changing language also updates the account on the server**, since emails and pushes are written there.
- **Dev CORS allows PUT** (the Us middleware didn't need it).

## Phase 3 (17 Dec 2026)
- **Note crypto:** X25519 between the two device keys → HKDF-SHA256 → XChaCha20-Poly1305, with the kind and contact id bound in. One ciphertext per contact and kind. The note is JSON `{text, phone}`.
- **Public keys are trusted as the server reports them.** This protects against someone reading the database, but not against a malicious server handing out its own key. Fixing that needs a key fingerprint in the invite QR/link (as in the Us app); not in the spec.
- **The checker's name lives on their phone** and is re-encrypted for any active app contact that doesn't have the current version.
- **`/invite/<token>` is a small Django page**: open in the app, or say yes with an email address. Opening it changes nothing.
- **`GET /me` includes each contact's notes**, so the checker can edit what they wrote.
- **You can be a contact without checking in yourself**: "Someone invited me" on the last welcome slide, or just open an invite link. Today then offers to set up your own check-in.
- **Remote push code is in but untested.** It needs a real phone and an EAS project id (phase 4).

## Phase 4 (17 Dec 2026)
- **Invite links verify keys** (closes the weakness noted in phase 3). After the `#`, a link carries a fingerprint of the checker's key and a one-time secret. The contact checks the checker's key against the fingerprint and returns an HMAC of both keys; the checker checks that before encrypting anything for them. An unverified contact still gets alerts, just no name or note.
- **Heat mode** looks at the forecast between 06:00 and 15:00 local, once per day, after the alerts have been handled in each job run. The 18:00 deadline is only added for people with a push token (otherwise they wouldn't know and it would be a false alarm). A check-in from noon counts as the extra one.
- **The city's name stays on the phone**; the server only gets coordinates rounded to 2 decimals.
- **Recovery links** work once (they are tied to the old token hash) and for one hour. `POST /recovery/start` always answers 204. After recovery, contacts keep getting alerts, but notes are deleted and need a new invite link.
- **No auto-deploy on push to `main`** (unlike the Us app). A bad deploy here means missed alerts, so deploys are by hand.
