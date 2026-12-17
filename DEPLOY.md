# Deploying OK Today to apps-prod

Nothing here has been run on the server yet. apps-prod also runs live client apps, so do the steps in order and stop if something looks different.

You need three things first:
1. **A domain** (or subdomain) with an A record pointing at apps-prod.
2. **SMTP details** from an email provider, with the from-address verified there.
3. **A healthchecks.io check** (free): period 1 minute, grace 10 minutes. Copy its ping URL.

## 0. Look first (read-only)

```bash
ssh apps-prod
```
```bash
df -h / && docker ps --format '{{.Names}}\t{{.Status}}'
```
```bash
docker network inspect edge --format '{{(index .IPAM.Config 0).Subnet}}'
```
Expect `172.30.0.0/24`. If not, change the `allow` lines in `deploy/apps-prod/ok-today.caddy`.

## 1. Get the code

The repo is private, so the server needs read access: add a read-only deploy key on GitHub (repo → Settings → Deploy keys), the same way the other private checkouts do it. Merge the work to `main` first.

```bash
git clone git@github.com:AsadSi/ok-today.git /home/deploy/ok-today
```

## 2. Secrets

```bash
cd /home/deploy/ok-today && cp env.prod.example .env && chmod 600 .env
```
Fill in every value in `.env`. Generate the two secrets with `openssl rand -hex 32`.

## 3. Edge files

```bash
cp deploy/apps-prod/ok-today.caddy deploy/apps-prod/ok-today.override.yml /home/deploy/edge/
```
```bash
diff /home/deploy/edge/ok-today.caddy /home/deploy/edge/us-app.caddy
```
Only names and comments should differ from a config that already works.
```bash
docker compose config --services
```
Expect `db`, `backend`, `backup`, `caddy` and no errors.

## 4. Route the domain in HAProxy

```bash
cd /home/deploy/edge && cp haproxy.cfg haproxy.cfg.bak-$(date +%F)-ok-today
```
Add the three parts from `deploy/apps-prod/haproxy-snippet.cfg`, with your domain. `haproxy.cfg` is a single-file bind mount: edit it in place (not with a tool that replaces the file).
```bash
docker exec edge-haproxy-1 haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg && docker kill -s HUP edge-haproxy-1
```
Then check that the other sites still load before going on.

## 5. Start it

```bash
cd /home/deploy/ok-today && docker compose up -d --build
```
```bash
curl https://YOUR_DOMAIN/api/v1/health
```
Expect `{"ok": true}`. The first request can take a minute while Caddy gets the certificate.

## 6. Run the alert job once by hand

```bash
docker compose exec -T backend python manage.py run_alerts && echo ok
```
Expect `ok`, and a ping showing on healthchecks.io. **Don't go on until both are true.**

## 7. Turn on cron

Add the line from `deploy/apps-prod/crontab.txt` with `crontab -e`. After 3 minutes, healthchecks.io should show a ping every minute.

## 8. Backups

The `backup` container dumps the database daily and keeps 14 days.
```bash
docker compose logs backup | tail -3
```
Expect `backup ok`. Then add the `ok-today_backups` volume to `/home/deploy/offsite/offsite-backup.sh`, copying how the entry for another app's backup volume is written, run that script once and check the copy arrived.

## 9. Test with real messages before inviting anyone

1. Point a build of the app at the server (below) and set it up.
2. Invite your own second email address and confirm it.
3. Set your check-in time so you miss it, and don't tap.
4. You should get the push at the deadline and the alert email about 30 minutes later.
5. Tap **I'm OK** and check the "They're OK" email arrives, and not in spam.

## The app (EAS → TestFlight)

In `mobile/`, replace `https://CHANGE-ME.example.com` in `eas.json` with `https://YOUR_DOMAIN`. Then:

```bash
npx eas-cli login
```
```bash
npx eas-cli init
```
`init` writes the project id into `app.json`, which push notifications need.
```bash
npx expo install expo-dev-client
```
```bash
npx eas-cli build --profile development --platform ios
```
For TestFlight:
```bash
npx eas-cli build --profile production --platform ios
```
```bash
npx eas-cli submit --platform ios
```
EAS has a free tier with a limited number of builds per month.

## Updating later

```bash
cd /home/deploy/ok-today && git pull && docker compose up -d --build
```
```bash
docker compose exec -T backend python manage.py run_alerts && echo ok
```

## Rolling back

```bash
cd /home/deploy/ok-today && git reset --hard <good commit> && docker compose up -d --build
```
To take it offline completely: remove the cron line, then `docker compose down`, and restore the `haproxy.cfg` backup from step 4. **While it is offline nobody is alerted**, so tell the people using it first.
