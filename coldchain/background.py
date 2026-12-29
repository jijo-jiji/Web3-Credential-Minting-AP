"""Running slow jobs after the request has answered (REQ_NF02).

TODO(TBD-8): the SRS hasn't chosen the job runner yet (Celery Beat with Redis, or cron). Until
then each job runs in a thread of the web server. To switch, change run_in_background() only.

A thread stops when the server restarts, so a job must cope with that. An import that stops
moving is marked Failed (record_import.mark_if_stalled), and importing the file again is safe
because the readings already saved are skipped (REQ_F203).
"""

import threading
from collections.abc import Callable

from django.conf import settings
from django.db import connections


def run_in_background(task: Callable[..., None], *args, name: str) -> None:
    """Runs task(*args) in a background thread called `name`.

    With RUN_JOBS_IN_BACKGROUND off, as in the tests, it runs straight away instead.
    """
    if not settings.RUN_JOBS_IN_BACKGROUND:
        task(*args)
        return
    threading.Thread(target=_run, args=(task, *args), name=name, daemon=True).start()


def _run(task: Callable[..., None], *args) -> None:
    try:
        task(*args)
    finally:
        # Each thread opens its own database connection. Close it, or it stays open.
        connections.close_all()
