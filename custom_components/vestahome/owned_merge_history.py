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


def captured_details(merge, summaries, actors):
    """Reuse verified origins. An explicitly unknown importer outranks inferred attribution."""
    _, origins, _ = merge
    retained = {row.identity for row in summaries}
    names = {}
    for _, kind, _, canonical, name, author in origins:
        if kind == "history" and canonical in retained:
            names[canonical] = name
            actors.setdefault(canonical, author)
    return tuple(
        replace(row, target_name=captured_target_name(names[row.identity]))
        if row.source == "unknown" and row.target_name == "Unknown board" and row.identity in names
        else row
        for row in summaries
    )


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

    try:
        owner = host.library.service._history_owner()
        repository = getattr(owner, "repository", owner)
        return repository._run(operation, write=write, before_commit=commit if write else None)
    except HistoryError:
        if request["op"] == "merge_original":
            return None
        raise LibraryError("history_unavailable") from None
