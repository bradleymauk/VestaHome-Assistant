"""One bounded History projection; visibility never destroys execution originals.

Normal captures and run evidence retain their existing owners. Shared visibility
tombstones and deletion originals commit together in the Library database. A
refresh performs idempotent retention maintenance, without provider operations.
"""

import hashlib
import json

from .domain.history import HistoryError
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
        (SELECT json_extract(s.value,'$.atUtc')
         FROM json_each(r.record,'$.slots') s
         WHERE json_extract(s.value,'$.outcome')='published'
         ORDER BY json_extract(s.value,'$.slot') LIMIT 1)
    FROM rotation_runs r
"""


def _rows(owner, records, normal):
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
    for key, identity, target, revision, name, publisher, published in _visible_runs(records):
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
    for row in rows[30:]:
        records.connection.execute(
            "INSERT OR IGNORE INTO rotation_history_hidden VALUES(?)", (row["id"],)
        )
    return rows[:30]


def _snapshot(collection, normal, rows):
    return hashlib.sha256(
        json.dumps(
            [
                collection,
                normal["store_id"] if normal else None,
                normal["revision"] if normal else None,
                [(row["id"], row.get("revision")) for row in rows],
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

        def project(records):
            rows = _rows(owner, records, normal)
            snapshot = _snapshot(value["collection"], normal, rows)
            if value["op"] == "rotation_history_hide":
                fingerprint = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
                original = records.connection.execute(
                    "SELECT fingerprint FROM rotation_history_deletions WHERE operation=?",
                    (value["operation"],),
                ).fetchone()
                if original is not None:
                    if original[0] != fingerprint:
                        raise LibraryError("history_operation_reused")
                else:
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
                rows = _rows(owner, records, normal)
                snapshot = _snapshot(value["collection"], normal, rows)
                access.check()
                fence.claim()
            return dict(
                collection=value["collection"],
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

        result = owner.transaction(project, write=True)
        if value["op"] == "rotation_history_hide":
            changes = getattr(owner.connected.library, "refresh_changes", None)
            if changes is not None:
                changes.notify(("history",))
        access.check()
        return result

    result = await owner.call(apply)
    admission()
    return result


def connected_page(owner, normal, portable, fence):
    """Typed read projection for linked clients; no client deletion capability."""

    def project(records):
        entries = []
        for row in _rows(owner, records, normal):
            row = dict(row)
            row["id"] = row.pop("identity")
            target = row.pop("target_id")
            rotation = row["kind"] == "rotation"
            row["target"] = target if rotation else portable.get(target)
            row["rotation_revision"] = row.pop("revision", None)
            row.setdefault("author", None)
            row.setdefault("author_accent", None)
            entries.append(row)
        fence.claim()
        return dict(
            store_id=normal["store_id"],
            revision=normal["revision"],
            schema_version=5,
            capture_schema_version=normal["schema_version"],
            entries=entries,
        )

    return owner.transaction(project, write=True)
