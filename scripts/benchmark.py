"""Endpoint benchmark: query counts + response times for the hot page/API routes.

Usage (against the Docker database, where real data lives):
    docker compose exec web python scripts/benchmark.py

Optionally accepts URL paths:  python scripts/benchmark.py / /library/
Each endpoint is warmed up once, then measured with CaptureQueriesContext.
"""
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import connection  # noqa: E402
from django.test import Client  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402


def main():
    paths = sys.argv[1:] or None
    User = get_user_model()
    username = getattr(settings, "PERSONAL_USERNAME", "personal")
    user = User.objects.filter(username=username).first()
    if user is None:
        print(f"No user '{username}' found; visit the app once first.")
        return 1

    from apps.assistant.models import Conversation
    from apps.library.models import Document

    if not paths:
        paths = ["/", "/library/", "/library/collections/", "/api/v1/documents/", "/api/v1/conversations/", "/api/v1/collections/"]
        conv = Conversation.objects.filter(owner=user).first()
        if conv:
            paths.append(f"/c/{conv.id}/")
        doc = Document.objects.filter(owner=user, status=Document.Status.READY).first()
        if doc:
            paths.append(f"/library/documents/{doc.id}/preview/")

    client = Client(SERVER_NAME="localhost")
    client.force_login(user)

    print(f"{'endpoint':<55} {'status':>6} {'queries':>8} {'median ms':>10} {'min ms':>8} {'max ms':>8}")
    for path in paths:
        client.get(path)  # warm-up (template compile, any lazy caches)
        times, counts, status_code = [], None, None
        for _ in range(5):
            with CaptureQueriesContext(connection) as captured:
                started = time.perf_counter()
                response = client.get(path)
                times.append((time.perf_counter() - started) * 1000)
            counts = len(captured)
            status_code = response.status_code
        print(
            f"{path:<55} {status_code:>6} {counts:>8} "
            f"{statistics.median(times):>10.1f} {min(times):>8.1f} {max(times):>8.1f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
