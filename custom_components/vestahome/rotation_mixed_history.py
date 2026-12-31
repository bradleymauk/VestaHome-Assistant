"""One bounded History projection; visibility never destroys execution originals.

Normal captures and run evidence are stored in History. Shared visibility
tombstones and deletion originals commit in that database. A
refresh performs idempotent retention maintenance, without provider operations.
"""

import hashlib
import json
from itertools import batched

from .domain.history import HISTORY_LIMIT, NOTE_HISTORY_TARGET, HistoryError
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .history_wire import project


def _normal(owner, resolve_actor):
    service = owner.connected.library.service
    try:
        return project(
            service._history_owner(),
            service.attribution_store,
            resolve_actor,
        )
    except HistoryError as error:
        if error.code not in {"history_not_configured", "history_not_admitted"}:
            raise LibraryError("history_unavailable") from None
        return None


def hidden_keys(connection, keys):
    """Use the indexed, kind-specific selection key in bounded batches."""
    hidden = set()
    for batch in batched(keys, 128, strict=False):
        placeholders = ",".join("?" for _ in batch)
        hidden.update(
            row[0]
            for row in connection.execute(
                f"SELECT id FROM rotation_history_hidden WHERE id IN ({placeholders})",  # noqa: S608 -- bounded placeholders only
                batch,
            )
        )
    return hidden


def _visible_runs(records):
    """Filter tombstones before SQLite extracts retained run metadata.

    Keep only 128 identities per scan chunk, inside the caller's transaction.
    Neither the tombstones nor any authority survives this projection.
    """
    if records.rotation_schema is None:
        return
    if (
        records.connection.execute("SELECT 1 FROM rotation_history_hidden LIMIT 1").fetchone()
        is None
    ):
        for row in records.connection.execute(_RUN_METADATA):
            yield (history_key("rotation", row[0]), *row)
        return
    cursor = records.connection.execute("SELECT id FROM rotation_runs ORDER BY id")
    while batch := cursor.fetchmany(128):
        keys = {identity: history_key("rotation", identity) for (identity,) in batch}
        hidden = hidden_keys(records.connection, keys.values())
        visible = [identity for identity, key in keys.items() if key not in hidden]
        if not visible:
            continue
        placeholders = ",".join("?" for _ in visible)
        for row in records.connection.execute(
            _RUN_METADATA + f" WHERE r.id IN ({placeholders})",  # noqa: S608 -- bounded placeholders only
            visible,
        ):
            yield (keys[row[0]], *row)


_RUN_METADATA = """
    SELECT r.id,r.target,r.revision,r.name,r.publisher,r.product,r.source,
        (SELECT s.at_utc FROM rotation_run_slots s
         WHERE s.run_id=r.id AND s.outcome='published' ORDER BY s.slot LIMIT 1)
    FROM rotation_runs r
"""


def visible_boards(connection, boards):
    """Apply board tombstones on the transaction responsible for visibility."""
    keyed = [(history_key("board", identity), row) for identity, row in boards]
    hidden = hidden_keys(connection, (key for key, _ in keyed))
    return [(key, row) for key, row in keyed if key not in hidden]


def _rows(resolve_actor, records, normal, *, maintain_retention=True):
    boards = ((row["id"], row) for row in (normal["entries"] if normal else ()))
    rows = [
        dict(row, id=key, identity=row["id"], kind="board")
        for key, row in visible_boards(records.connection, boards)
    ]
    # SQLite projects only metadata into Python. Never deserialize hundreds of
    # retained logical definitions to render a bounded History list.
    for item in _visible_runs(records):
        key, identity, target, revision, name, publisher, product, source, published = item
        if published is None:
            continue
        author = resolve_actor(publisher) if publisher else None
        rows.append(
            dict(
                id=key,
                identity=identity,
                kind="rotation",
                _product=product,
                revision=str(revision),
                target_id=target,
                target_name=name,
                source=source,
                published_utc=published.replace("+00:00", "Z"),
                author=author["name"] if author else None,
                author_accent=author["accent"] if author else None,
            )
        )
    # UTC timestamps may have optional fractional seconds; parse before sorting.
    from datetime import datetime

    rows.sort(key=lambda row: row["id"])
    rows.sort(key=lambda row: datetime.fromisoformat(row["published_utc"]), reverse=True)
    if maintain_retention:
        for row in rows[HISTORY_LIMIT:]:
            records.connection.execute(
                "INSERT OR IGNORE INTO rotation_history_hidden VALUES(?)", (row["id"],)
            )
    return rows[:HISTORY_LIMIT]


def _product_rows(rows, value, *, expose_product=False):
    product = value.get("product")
    return [
        {key: part for key, part in row.items() if key != "_product"}
        | ({"product": "Note"} if expose_product and row.get("_product") == "Note" else {})
        for row in rows
        if product is None or history_product(row) == product
    ]


def history_product(row):
    return row.get(
        "_product",
        row.get("product", "Note" if row["target_id"] == NOTE_HISTORY_TARGET else "Flagship"),
    )


def _snapshot(collection, normal, rows, product=None):
    return hashlib.sha256(
        json.dumps(
            [
                collection,
                normal["store_id"] if normal else None,
                normal["revision"] if normal else None,
                [(row["id"], row.get("revision")) for row in rows],
                *([product] if product is not None else []),
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def request(owner, access, value, admission, fence):
    if not access.actor.controller and access.principal.role != "Admin":
        raise LibraryError("connected_unauthorized")
    admission()

    def apply():
        resolve_actor = owner.connected.history_authors(access.verified_roles())
        normal = _normal(owner, resolve_actor)
        recovering = value.get("original_only") is True
        write = not recovering and (normal is not None or value["op"] == "rotation_history_hide")

        def project(records):
            product = value.get("product")
            rows = _product_rows(
                _rows(resolve_actor, records, normal, maintain_retention=write),
                value,
                expose_product=True,
            )
            snapshot = _snapshot(value["collection"], normal, rows, product)
            if value["op"] == "rotation_history_hide":
                if records.rotation_schema is None:
                    raise LibraryError("stale_history")
                operation = {key: part for key, part in value.items() if key != "original_only"}
                fingerprint = hashlib.sha256(
                    json.dumps(operation, sort_keys=True).encode()
                ).hexdigest()
                original = records.connection.execute(
                    "SELECT fingerprint FROM rotation_history_deletions WHERE operation=?",
                    (value["operation"],),
                ).fetchone()
                if original is not None:
                    if original[0] != fingerprint:
                        raise LibraryError("history_operation_reused")
                else:
                    if value.get("original_only"):
                        raise LibraryError("stale_history")
                    if (
                        not value["confirmed"]
                        or value["snapshot"] != snapshot
                        or not set(value["identities"]) <= {row["id"] for row in rows}
                    ):
                        raise LibraryError("stale_history")
                    for identity in value["identities"]:
                        records.connection.execute(
                            "INSERT OR IGNORE INTO rotation_history_hidden VALUES(?)", (identity,)
                        )
                    records.connection.execute(
                        "INSERT INTO rotation_history_deletions VALUES(?,?)",
                        (value["operation"], fingerprint),
                    )
                if not recovering:
                    rows = _product_rows(
                        _rows(resolve_actor, records, normal), value, expose_product=True
                    )
                    snapshot = _snapshot(value["collection"], normal, rows, product)
                    access.check()
                    fence.claim()
            return dict(
                collection=value["collection"],
                policy_revision=str(access.revision),
                schema_version=5,
                store_id=normal["store_id"] if normal else value["collection"],
                revision=normal["revision"] if normal else "0",
                snapshot=snapshot,
                initialized=normal is not None,
                entries=rows
                if access.actor.controller
                else [
                    {key: item for key, item in row.items() if key != "target_id"} for row in rows
                ],
                **(
                    {
                        "deletion": dict(
                            operation_id=value["operation"], deleted_count=len(value["identities"])
                        )
                    }
                    if value["op"] == "rotation_history_hide"
                    else {}
                ),
            )

        result = owner.transaction(project, write=write)
        if value["op"] == "rotation_history_hide" and not recovering:
            changes = getattr(owner.connected.library, "refresh_changes", None)
            if changes is not None:
                changes.notify(("history", "note_history"))
        access.check()
        return result

    result = apply()
    admission()
    return result


def retained_rows(owner, normal, fence, admission, resolve_actor):
    """Read both products under the same retention and commit boundary."""

    def commit():
        admission()
        fence.claim()
        admission()

    return owner.transaction(
        lambda records: _rows(resolve_actor, records, normal), write=True, before_commit=commit
    )
