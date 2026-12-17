#!/bin/sh
# Nothing in the server needs root (no uploads, no volumes to own): drop to `app`.
set -e

if [ "$(id -u)" = "0" ]; then
    exec setpriv --reuid=app --regid=app --init-groups "$@"
fi

exec "$@"
