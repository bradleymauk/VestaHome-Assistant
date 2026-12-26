"""Dedicated historical import; no publication callback, provider or send permit."""

import json
from dataclasses import replace

from .domain.history import HistoryError
from .domain.library import LibraryError
from .domain.publication_content import encode
from .owned_merge import apply, original, resolve_original
from .owned_merge_wire import board_frame
from .publication_author import computer_actor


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


def capture_key(text):
    head, _, fraction = text.removesuffix("Z").partition(".")
    return head + "." + fraction.ljust(7, "0")


def captured_target_name(label):
    # WPF captures this label at publication time. It identifies the display
    # name in historical data without supplying an HA device ID.
    prefix = "Published to "
    name = label.removeprefix(prefix).strip()
    if (
        not label.startswith(prefix)
        or not name
        or len(name.encode("utf-16-le")) // 2 > 80
        or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in name)
    ):
        return "Unknown board"
    return name


def restore_captured_target_names(connection, summaries):
    """Recover names from the exact import origin for previously imported rows."""
    missing = {
        summary.identity
        for summary in summaries
        if summary.source == "unknown" and summary.target_name == "Unknown board"
    }
    if not missing:
        return summaries
    placeholders = ",".join("?" for _ in missing)
    names = dict(
        connection.execute(
            "SELECT canonical,name FROM owned_merge_origins "
            f"WHERE kind='history' AND canonical IN ({placeholders})",
            tuple(missing),
        )
    )
    return tuple(
        replace(summary, target_name=captured_target_name(names[summary.identity]))
        if summary.identity in missing and summary.identity in names
        else summary
        for summary in summaries
    )


def authors(repository):
    def read(connection, _state):
        from .history_repository import note_history_authors

        recorded = dict(
            connection.execute(
                "SELECT canonical,author FROM owned_merge_origins WHERE kind='history'"
            )
        )
        recorded.update(note_history_authors(connection))
        return recorded

    return repository._run(read)


def _read_origin(connection, access, request):
    result = original(connection, access, request)
    if result is not None and request["op"] == "merge_origin":
        result["retained"] = (
            connection.execute(
                "SELECT 1 FROM entries WHERE id=?", (result["canonical"],)
            ).fetchone()
            is not None
        )
    return result


def _read(connection, access, request):
    if request["op"] != "merge_origins":
        return _read_origin(connection, access, request)
    common = {"op": "merge_origin", "source": request["source"], "kind": "history"}
    return {
        "entries": [
            entry
            | {
                "association": _read_origin(
                    connection, access, common | {"identity": entry["identity"]}
                )
            }
            for entry in request["entries"]
        ]
    }


def execute(host, access, request, before_commit):
    from .history_repository import insert_history_entry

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
            return _read(connection, access, request)

        if request["op"] == "merge_resolve":
            result = resolve_original(connection, access, request)
            repository._advance(connection, state, state.revision + 1)
            return result

        def create():
            from uuid import uuid4

            entry = request["entry"]
            canonical = str(uuid4())
            revision = state.revision + 1
            insert_history_entry(
                connection,
                (
                    revision,
                    canonical,
                    None,
                    captured_target_name(entry["name"]),
                    "unknown",
                    entry["captured_utc"],
                    json.dumps(encode(board_frame(entry)), separators=(",", ":")),
                ),
            )
            repository._prune_entries(connection, state.store_id)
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
