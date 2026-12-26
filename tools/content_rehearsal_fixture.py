"""Synthetic fixture inside a copied product snapshot; never discover real data."""

import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("No sockets in content rehearsal.")


def main():
    package, data = Path(sys.argv[1]), Path(sys.argv[2])
    root = package.parent
    if (
        not root.name.startswith("vestahome-content-rehearsal-")
        or not package.is_absolute()
        or data.parent != root
        or data.name not in ("original", "bundle")
    ):
        raise ValueError("Invalid isolated content fixture.")
    sys.addaudithook(deny_network)
    sys.path.insert(0, str(package))
    from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
    from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
    from custom_components.vestahome.domain.message import LogicalMessage
    from custom_components.vestahome.history_installation import (
        PUBLICATION_DATABASE,
        HistoryInstallation,
    )
    from custom_components.vestahome.history_publication import publish_playground
    from custom_components.vestahome.library_installation import InstallationRepository
    from custom_components.vestahome.native_playground_authority import access
    from custom_components.vestahome.schedule_store import ScheduleStore
    from custom_components.vestahome.template_store import TemplateStore

    library_path = data / "library.sqlite3"
    library = InstallationRepository(library_path)
    metadata = library.validate_startup()
    publication_path = data / PUBLICATION_DATABASE
    history = HistoryInstallation(publication_path)
    templates = TemplateStore(library.repository, access(library.repository), lambda: None)
    schedules = ScheduleStore(publication_path, history=history)

    def save(name, board):
        repository = library.repository
        actor = access(repository)
        arguments = dict(name=name, category_id=SAVED_CATEGORY_ID, message=board, private=False)
        token, warning = repository.prepare(
            actor.authority,
            actor.actor,
            "create",
            arguments,
            metadata.generation,
            metadata.collection_id,
            before_commit=actor.check,
        )
        if warning:
            raise ValueError("Unexpected synthetic board warning.")
        result = repository.execute(
            actor.authority,
            actor.actor,
            token,
            "create",
            arguments,
            metadata.generation,
            metadata.collection_id,
            before_commit=actor.check,
        )
        if repository.reconcile(actor, token) != result:
            raise ValueError("Synthetic original was not retained.")

    if sys.argv[3] == "create":
        history.initialize()
        templates.initialize()
        state = schedules.initialize()
        board = LogicalMessage([["A"] * 22 for _ in range(6)])
        record = HistoryRecord(
            HistorySummary(
                str(uuid4()), "synthetic", "Synthetic only", "playground", "2026-10-19T12:00:00Z"
            ),
            board,
        )
        publish_playground(
            history.repository, library.repository, record, 0, 0, access=access(library.repository)
        )
        save("Synthetic rehearsal item", board)
        schedules.mutate(
            {
                "op": "create",
                "request_id": str(uuid4()),
                "store_id": state["store_id"],
                "generation": "0",
                "id": str(uuid4()),
                "definition": {
                    "target_id": "synthetic",
                    "local": "2026-10-19T12:05",
                    "repeat": "daily",
                    "message": json.loads(board.to_json()),
                    "options": {},
                },
            },
            datetime(2026, 10, 19, 12, tzinfo=UTC),
            "UTC",
        )
    else:
        history.validate_startup()
    advanced = sys.argv[3] in ("mutate", "verify-original")
    if sys.argv[3] == "mutate":
        board = LogicalMessage([["B"] * 22 for _ in range(6)])
        record = HistoryRecord(
            HistorySummary(
                str(uuid4()), "synthetic", "Synthetic only", "playground", "2026-10-19T12:01:00Z"
            ),
            board,
        )
        publish_playground(
            history.repository, library.repository, record, 1, 1, access=access(library.repository)
        )
        save("Synthetic later item", board)
        template = templates.snapshot()
        templates.mutate(
            "hide",
            str(uuid4()),
            template["store_id"],
            int(template["generation"]),
            ["warm-welcome"],
        )
        schedule = schedules.snapshot()
        quiet = {**schedule["quiet"], "enabled": True}
        schedules.mutate(
            {
                "op": "quiet",
                "request_id": str(uuid4()),
                "store_id": schedule["store_id"],
                "generation": str(schedule["generation"]),
                "quiet": quiet,
            },
            datetime(2026, 10, 19, 12, 1, tzinfo=UTC),
            "UTC",
        )
    state, entries = history.list_metadata()
    template = templates.snapshot()
    schedule = schedules.snapshot()
    # Inspect only the disposable fixture's row counts.
    with closing(sqlite3.connect(library_path.as_uri() + "?mode=ro", uri=True)) as database:
        items = database.execute("SELECT count(*) FROM items").fetchone()[0]
        originals = database.execute("SELECT count(*) FROM connected_operations").fetchone()[0]
    # Board text stays inside the fixture. The report contains only assertions.
    if (
        history.get_playground().revision != (2 if advanced else 1)
        or len(entries) != (2 if advanced else 1)
        or state.revision != (2 if advanced else 1)
        or template["state"] != "ready"
        or schedule["state"] != "ready"
        or len(schedule["entries"]) != 1
        or items != (2 if advanced else 1)
        or originals != items
        or sum(entry["hidden"] for entry in template["entries"]) != int(advanced)
        or schedule["quiet"]["enabled"] is not advanced
    ):
        raise ValueError("Synthetic content rehearsal mismatch.")
    print(json.dumps({"ok": True, "content_verified": True}))


if __name__ == "__main__":
    main()
