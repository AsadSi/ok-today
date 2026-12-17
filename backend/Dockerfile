FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --home-dir /app --no-create-home --shell /usr/sbin/nologin app

# The code stays root-owned: `app` only reads it.
COPY . .
# The real SECRET_KEY only exists at runtime, so a throwaway one is enough here.
RUN SECRET_KEY=build python manage.py collectstatic --noinput \
    && install -m 0755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint
ENTRYPOINT ["docker-entrypoint"]
# Migrations run on every start, before gunicorn takes requests.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi -b 0.0.0.0:8000 --workers 3 --timeout 60 --no-control-socket"]
