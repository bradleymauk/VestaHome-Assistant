"""Dedicated historical import; no publication callback, provider or send permit."""

import json
from dataclasses import replace

from .domain.history import HistoryError
from .domain.library import LibraryError
from .owned_merge import apply, original, resolve_original
from .owned_merge_schema import STATEMENTS, initialize
from .publication_author import computer_actor


def schema(base):
    entries = (
        base[1]
        .replace(
            "target_id TEXT NOT NULL CHECK(length(target_id)<=64)",
            "target_id TEXT CHECK(target_id IS NULL OR length(target_id)<=64)",
        )
        .replace(
            "'physical','playground','observed'", "'physical','playground','observed','unknown'"
        )
    )
    return (base[0], entries, base[2], *STATEMENTS)


def metadata(connection):
    return [
        list(connection.execute("SELECT * FROM owned_merge_sources ORDER BY source")),
        list(connection.execute("SELECT * FROM owned_merge_origins ORDER BY source,kind,identity")),
        list(
            connection.execute(
                "SELECT operation,hex(actor),source,kind,identity,fingerprint,result FROM owned_merge_operations ORDER BY operation"
            )
        ),
    ]


def promote(connection, state):
    """Add historical import metadata without discarding prior entries."""
    from .history_repository import SCHEMA

    if state.schema_version >= 4:
        return state
    if state.schema_version != 3:
        raise LibraryError("unsupported_history_schema")
    connection.execute("ALTER TABLE entries RENAME TO old_entries")
    connection.execute(schema(SCHEMA)[1])
    connection.execute("INSERT INTO entries SELECT * FROM old_entries")
    connection.execute("DROP TABLE old_entries")
    initialize(connection)
    connection.execute("PRAGMA user_version=4")
    return replace(state, schema_version=4)


def capture_key(text):
    head, _, fraction = text.removesuffix("Z").partition(".")
    return head + "." + fraction.ljust(7, "0")


def authors(repository):
    def read(connection, state):
        if state.schema_version < 4:
            return {}
        recorded = dict(
            connection.execute(
                "SELECT canonical,author FROM owned_merge_origins WHERE kind='history'"
            )
        )
        if state.schema_version >= 5:
            from .history_repository import note_history_authors

            recorded.update(note_history_authors(connection, state.schema_version))
        return recorded

    return repository._run(read)


def _read_origin(connection, state, access, request):
    result = None if state.schema_version < 4 else original(connection, access, request)
    if result is not None and request["op"] == "merge_origin":
        result["retained"] = (
            connection.execute(
                "SELECT 1 FROM entries WHERE id=?", (result["canonical"],)
            ).fetchone()
            is not None
        )
    return result


def _read(connection, state, access, request):
    if request["op"] != "merge_origins":
        return _read_origin(connection, state, access, request)
    common = {"op": "merge_origin", "source": request["source"], "kind": "history"}
    return {
        "entries": [
            entry
            | {
                "association": _read_origin(
                    connection, state, access, common | {"identity": entry["identity"]}
                )
            }
            for entry in request["entries"]
        ]
    }


def execute(host, access, request, before_commit, *, legacy=False):
    write = request["op"] in {"merge_apply", "merge_resolve"}

    try:
        owner = host.library.service._history_owner()
        repository = getattr(owner, "repository", owner)
        repository.list_metadata()
    except HistoryError:
        if request["op"] == "merge_original":
            return None
        raise LibraryError("history_unavailable") from None

    def operation(connection, state):
        if not write:
            return _read(connection, state, access, request)
        state = promote(connection, state)

        if request["op"] == "merge_resolve":
            result = resolve_original(connection, access, request, legacy=legacy)
            repository._advance(connection, state, state.revision + 1)
            return result

        def create():
            from uuid import uuid4

            entry = request["entry"]
            canonical = str(uuid4())
            revision = state.revision + 1
            from .history_repository import insert_history_entry

            insert_history_entry(
                connection,
                state,
                (
                    revision,
                    canonical,
                    None,
                    "Unknown board",
                    "unknown",
                    entry["captured_utc"],
                    json.dumps(entry["message"], separators=(",", ":")),
                ),
            )
            rows = connection.execute("SELECT id,published_utc FROM entries").fetchall()
            kept = {
                row[0]
                for row in sorted(
                    rows, key=lambda row: (capture_key(row[1]), row[0]), reverse=True
                )[:30]
            }
            repository._remove_entries(
                connection, state.store_id, tuple(row[0] for row in rows if row[0] not in kept)
            )
            return (
                canonical,
                entry["name"],
                computer_actor(access.actor.client) if entry["creator"] == "self" else None,
            )

        result = apply(connection, access, request, create)
        if "retained" not in result:
            result["retained"] = (
                connection.execute(
                    "SELECT 1 FROM entries WHERE id=?", (result["canonical"],)
                ).fetchone()
                is not None
            )
            connection.execute(
                "UPDATE owned_merge_operations SET result=? WHERE operation=?",
                (json.dumps(result, separators=(",", ":")), request["operation"]),
            )
        repository._advance(connection, state, state.revision + 1)
        return result

    def commit():
        access.check()
        before_commit()

    return repository._run(
        operation,
        write=write,
        before_commit=commit if write else None,
    )
