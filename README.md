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

## Checks

```bash
docker-compose run --rm --build backend python manage.py test core
```

```bash
cd mobile && npx tsc --noEmit && npx eslint .
```
