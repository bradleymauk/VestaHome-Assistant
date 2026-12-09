"""One bounded History projection; visibility never destroys execution originals.

Normal captures and run evidence retain their existing owners. Shared visibility
tombstones and deletion originals commit together in the Library database. A
refresh performs idempotent retention maintenance, without provider operations.
"""

import hashlib
import json

from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .library_service import _history_request


def _normal(owner):
    service = owner.connected.library.service
    try:
        return json.loads(
            _history_request(
                service._history_owner(),
                '{"op":"list"}',
                service.attribution_store,
                owner.connected.history_author,
            )
        )
    except HistoryError as error:
        if error.code not in {"history_not_configured", "history_not_admitted"}:
            raise LibraryError("history_unavailable") from None
        return None


def _visible_runs(records):
    """Filter tombstones before SQLite extracts retained JSON metadata.

    Keep only 128 identities per scan chunk, inside the caller's transaction.
    Neither the tombstones nor any authority survives this projection.
    """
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
        placeholders = ",".join("?" for _ in keys)
        hidden = {
            row[0]
            for row in records.connection.execute(
                f"SELECT id FROM rotation_history_hidden WHERE id IN ({placeholders})",  # noqa: S608 -- bounded placeholders only
                tuple(keys.values()),
            )
        }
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
    SELECT r.id,r.target,json_extract(r.record,'$.revision'),
        json_extract(r.record,'$.name'),json_extract(r.record,'$.publisher'),
        coalesce(json_extract(r.record,'$.definition.product'),'Flagship'),
        (SELECT json_extract(s.value,'$.atUtc')
         FROM json_each(r.record,'$.slots') s
         WHERE json_extract(s.value,'$.outcome')='published'
         ORDER BY json_extract(s.value,'$.slot') LIMIT 1)
    FROM rotation_runs r
"""


def _rows(owner, records, normal, *, maintain_retention=True):
    rows = (
        [
            dict(row, id=history_key("board", row["id"]), identity=row["id"], kind="board")
            for row in normal["entries"]
            if records.connection.execute(
                "SELECT 1 FROM rotation_history_hidden WHERE id=?",
                (history_key("board", row["id"]),),
            ).fetchone()
            is None
        ]
        if normal
        else []
    )
    # SQLite projects only metadata into Python. Never deserialize hundreds of
    # retained logical definitions to render a bounded History list.
    authors = {}
    for key, identity, target, revision, name, publisher, product, published in _visible_runs(
        records
    ):
        if published is None:
            continue
        if publisher not in authors:
            authors[publisher] = owner.connected.history_author(publisher) if publisher else None
        author = authors[publisher]
        rows.append(
            dict(
                id=key,
                identity=identity,
                kind="rotation",
                _product=product,
                revision=str(revision),
                target_id=target,
                target_name=name,
                source="physical",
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
        for row in rows[30:]:
            records.connection.execute(
                "INSERT OR IGNORE INTO rotation_history_hidden VALUES(?)", (row["id"],)
            )
    return rows[:30]


def _product_rows(rows, value, *, expose_product=False):
    product = value.get("product")
    return [
        {key: part for key, part in row.items() if key != "_product"}
        | ({"product": "Note"} if expose_product and row.get("_product") == "Note" else {})
        for row in rows
        if product is None or _row_product(row) == product
    ]


def _row_product(row):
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


async def request(owner, access, value, admission, fence):
    if not access.actor.controller and access.principal.role != "Admin":
        raise LibraryError("connected_unauthorized")
    admission()

    def apply():
        access.check()
        normal = _normal(owner)
        recovering = value.get("original_only") is True

        def project(records):
            product = value.get("product")
            rows = _product_rows(
                _rows(owner, records, normal, maintain_retention=not recovering),
                value,
                expose_product=True,
            )
            snapshot = _snapshot(value["collection"], normal, rows, product)
            if value["op"] == "rotation_history_hide":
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
                    rows = _product_rows(_rows(owner, records, normal), value, expose_product=True)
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

        result = owner.transaction(project, write=not recovering)
        if value["op"] == "rotation_history_hide" and not recovering:
            changes = getattr(owner.connected.library, "refresh_changes", None)
            if changes is not None:
                changes.notify(("history", "note_history"))
        access.check()
        return result

    result = await owner.call(apply)
    admission()
    return result


def connected_rows(owner, normal, product, portable, fence, admission):
    """Project both products from the same mixed retention and commit boundary."""
    boards = {row["id"]: row for row in normal["entries"]} if product == "Note" else {}

    def project(records):
        return [
            boards[row["identity"]]
            if product == "Note" and row["kind"] == "board"
            else _connected_row(row, portable)
            for row in _rows(owner, records, normal)
            if _row_product(row) == product
        ]

    def commit():
        admission()
        fence.claim()
        admission()

    return owner.transaction(project, write=True, before_commit=commit)


def _connected_row(row, portable=None):
    row = {key: value for key, value in row.items() if key != "_product"}
    row["id"] = row.pop("identity")
    target = row.pop("target_id")
    row["target"] = target if row["kind"] == "rotation" else portable.get(target)
    row["rotation_revision"] = row.pop("revision", None)
    row.setdefault("author", None)
    row.setdefault("author_accent", None)
    return row
