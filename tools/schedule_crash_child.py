"""Explicit synthetic process-exit seam for disposable schedule ledger tests."""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.schedule_store import ScheduleStore  # noqa: E402


def main():
    path, phase, request = sys.argv[1:]
    store = ScheduleStore(Path(path))
    store.snapshot()
    original = store._connect

    def connect(**options):
        connection = original(**options)
        if not options.get("readonly"):
            connection.execute("PRAGMA cache_size=1")
        return connection

    store._connect = connect
    setattr(
        store,
        "_before_commit" if phase.endswith("before") else "_after_commit",
        lambda *_: os._exit(73),
    )
    if phase.startswith("create"):
        store.mutate(json.loads(request), datetime(2026, 10, 19, 12, tzinfo=UTC), "UTC")
    elif phase.startswith("claim"):
        entry = store.snapshot()["entries"][0]
        store.claim(entry["id"], entry["revision"])
    else:
        entry = store.snapshot()["entries"][0]
        store.finish(entry, "published", datetime(2026, 10, 19, 12, 1, tzinfo=UTC))
    raise AssertionError("Synthetic crash phase was not reached.")


if __name__ == "__main__":
    main()
