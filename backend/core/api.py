from django.db import connection
from ninja import NinjaAPI

api = NinjaAPI(title="OK Today", version="1", docs_url=None)


@api.get("/health")
def health(request):
    # Touches the database, so an uptime check also notices a dead Postgres.
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return {"ok": True}
