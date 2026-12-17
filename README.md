# OK Today

Tap "I'm OK" once a day. If you don't, the people you chose are told so they can check on you.

**OK Today does not contact emergency services. In an emergency call 112 / your local emergency number.**

```
backend/   Django 5 + Django Ninja + PostgreSQL
mobile/    Expo (React Native) app, SDK 58, Expo Router
deploy/    server files (phase 4)
```

## Run it locally

Backend and Postgres, in Docker (on this Mac: `colima start` first):

```bash
docker-compose up -d --build
```

```bash
curl http://localhost:8000/api/v1/health
```

App in the browser:

```bash
cd mobile && npm install && npx expo start --web
```

The alert job (cron runs it every minute in production; locally, run it by hand):

```bash
docker-compose exec backend python manage.py run_alerts
```

A full story in the console (miss a check-in, contacts alerted, back OK):

```bash
docker-compose run --rm --build -v ./scripts:/scripts backend python /scripts/simulate.py
```

Testing on your own: a fake second phone, with the app's real encryption.

```bash
cd mobile && npm run test-contact -- checker
```

It prints an invite link to paste in the app under Looking after, then misses a check-in so you get the alert. For the other direction, invite someone in the app and run `npm run test-contact -- contact "<invite link>"`.

## Checks

```bash
docker-compose run --rm --build backend python manage.py test core
```

```bash
cd mobile && npm run test:crypto && npx tsc --noEmit && npx eslint .
```
