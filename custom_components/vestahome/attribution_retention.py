"""Explicit offline retention of retired scopes and proven redundant actor stamps.

This offline command has no age-based eviction or content deletion. Current stores,
native board receipts and schedule creators remain protected at the budget limit.
"""

import hashlib
import json
import re
import sqlite3
from contextlib import ExitStack, closing
from dataclasses import dataclass

from . import content_backup as bundles
from .attribution_store import _BOARD_RECORD_ACTIONS, _PURGE_ACTIONS, _ROTATION_RECORD_ACTIONS
from .domain.history import HistoryError
from .domain.history import identity as history_identity
from .domain.library import LibraryError, _identity
from .library_receipts import decode_result
from .native_attribution import SCOPE

_RECORD_TABLES = {
    "add_category": ("categories",),
    "rotation_add_category": ("rotation_categories",),
    "move": ("items",),
    "rotation_move": ("rotations",),
    "move_original": ("catalog_overlays",),
    "move_to_new_category": ("items", "categories"),
}
_ORDER_ONLY = frozenset({"reorder_categories", "reorder_items"})
_ORGANIZATION_ACTIONS = _RECORD_TABLES.keys() | _ORDER_ONLY
_PURGED_RECORD_ACTIONS = frozenset(_BOARD_RECORD_ACTIONS + _ROTATION_RECORD_ACTIONS)
_EXPIRED_OPERATION_ACTIONS = frozenset(
    {
        "create",
        "delete",
        "delete_category",
        "delete_selected",
        "edit",
        "overwrite",
        "rename",
        "rename_category",
        "restore",
        "restore_selected",
        "rotation_delete",
        "rotation_delete_category",
        "rotation_delete_selected",
        "rotation_restore",
        "rotation_restore_selected",
        "rotation_save",
        "rotation_update_category",
        "set_privacy",
    }
)
_LIBRARY_ACTIONS = (
    _ORGANIZATION_ACTIONS | _PURGE_ACTIONS | _PURGED_RECORD_ACTIONS | _EXPIRED_OPERATION_ACTIONS
)
_UUID_TEXT = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_WITH_PURGE_MARKERS = frozenset(
    {"move", "rotation_move", "move_to_new_category", "rotation_add_category"}
)


@dataclass(frozen=True, slots=True, repr=False)
class RetentionPlan:
    """Exact offline review; private identities must not be printed or logged."""

    token: str
    scopes: tuple[str, ...]
    removable: int
    retained: int
    keys: tuple[tuple[str, str, str], ...]
    expired_history: int
    purged_library: int
    expired_operations: int


def _library_retention_keys(
    directory,
    collection,
    rows,
    *,
    adoption=None,
    history=None,
    schedules="",
    actions=_LIBRARY_ACTIONS,
):
    """Keep receipt references and require evidence for every record revision."""
    stamps = tuple(row for row in rows if row[0] == collection and row[1] in actions)
    if not stamps:
        return ()
    with closing(
        sqlite3.connect(
            (directory / bundles.DATABASES[0]).as_uri() + "?mode=ro",
            uri=True,
            timeout=0.25,
            autocommit=True,
        )
    ) as connection:
        connection.execute("BEGIN")
        if connection.execute("SELECT collection_id FROM collection").fetchone() != (collection,):
            raise bundles.BackupError("attribution_retention_changed")
        receipts = connection.execute("SELECT nonce,result FROM receipts").fetchall()
        nonces = {nonce for nonce, _ in receipts}
        references = {
            reference
            for _, payload in receipts
            if payload is not None
            for reference in decode_result(payload).references
        }
        tables = {
            name
            for (name,) in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")
        }
        revisions = {
            table: dict(connection.execute(f"SELECT id,revision FROM {table}"))
            for table in {name for names in _RECORD_TABLES.values() for name in names}
            if table in tables
        }
        purged = dict(connection.execute("SELECT id,revision FROM markers"))
        # A retained reference to any revision keeps the additional purge class
        # out of this offline pass. The existing placement rule is unchanged.
        protected = {identity for identity, _ in references}
        if "owned_merge_origins" in tables:
            protected.update(_merge_references(connection))
            merge_operations = _merge_operation_identities(connection)
        else:
            merge_operations = set()
    if adoption is not None:
        for _, nonce, _, payload in adoption[1]:
            nonces.add(nonce)
            if payload is not None:
                value = json.loads(payload)
                protected.update(
                    row["id"] for field in ("boards", "categories") for row in value[field]
                )
    operation_references = (
        nonces | protected | merge_operations | purged.keys() | {collection, SCOPE}
    )
    for records in revisions.values():
        operation_references.update(records)
    if actions & _EXPIRED_OPERATION_ACTIONS:
        operation_references.update(_UUID_TEXT.findall(schedules))
        operation_references.update(_history_operation_identities(directory, history))
    return tuple(
        (scope, action, subject)
        for scope, action, subject, _ in stamps
        if (
            action in _ORGANIZATION_ACTIONS
            and _unreferenced(action, subject, revisions, purged, nonces, references)
            or action not in _ORGANIZATION_ACTIONS
            and _expired_purge_stamp(action, subject, revisions, purged, nonces, protected)
            or _expired_operation_stamp(action, subject, operation_references)
        )
    )


def _library_organization_keys(directory, collection, rows):
    return _library_retention_keys(directory, collection, rows, actions=_ORGANIZATION_ACTIONS)


def _expired_operation_stamp(action, subject, references):
    if action not in _EXPIRED_OPERATION_ACTIONS:
        return False
    try:
        return _identity(subject) not in references
    except LibraryError:
        return False


def _merge_operation_identities(connection):
    identities = {
        part
        for row in connection.execute("SELECT source,identity,canonical FROM owned_merge_origins")
        for part in row
    }
    for operation, source, identity, result in connection.execute(
        "SELECT operation,source,identity,result FROM owned_merge_operations"
    ):
        identities.update((operation, source, identity))
        identities.update(_UUID_TEXT.findall(result))
    return identities


def _history_operation_identities(directory, state):
    if state is None:
        return set()
    with closing(
        sqlite3.connect(
            (directory / bundles.DATABASES[1]).as_uri() + "?mode=ro",
            uri=True,
            timeout=0.25,
            autocommit=True,
        )
    ) as connection:
        connection.execute("BEGIN")
        if connection.execute("SELECT store_id,revision FROM state").fetchone() != (
            state.store_id,
            state.revision,
        ) or connection.execute("PRAGMA user_version").fetchone() != (state.schema_version,):
            raise bundles.BackupError("attribution_retention_changed")
        identities = {state.store_id}
        identities.update(identity for (identity,) in connection.execute("SELECT id FROM entries"))
        if state.schema_version >= 2:
            identities.update(
                identity for (identity,) in connection.execute("SELECT operation_id FROM deletions")
            )
        if state.schema_version >= 4:
            identities.update(_merge_operation_identities(connection))
        return identities


def _expired_purge_stamp(action, subject, revisions, purged, nonces, protected):
    try:
        if action in _PURGE_ACTIONS:
            return _identity(subject) not in nonces
        if action not in _PURGED_RECORD_ACTIONS or not subject.startswith("record:"):
            return False
        identity, _, raw_revision = subject.removeprefix("record:").partition(":")
        _identity(identity)
    except LibraryError:
        return False
    return (
        identity in purged
        and identity not in protected
        and not any(identity in table for table in revisions.values())
        and _valid_revision(raw_revision)
        and int(raw_revision) <= purged[identity]
    )


def _valid_revision(raw):
    return 1 <= len(raw) <= 19 and raw.isascii() and raw.isdecimal() and not raw.startswith("0")


def _merge_references(connection):
    return {
        value for (value,) in connection.execute("SELECT canonical FROM owned_merge_origins")
    } | {
        json.loads(result)["canonical"]
        for (result,) in connection.execute("SELECT result FROM owned_merge_operations")
    }


def _unreferenced(action, subject, revisions, purged, nonces, references):
    try:
        if not subject.startswith("record:"):
            return _identity(subject) not in nonces
        if action not in _RECORD_TABLES:
            return False
        identity, _, raw_revision = subject.removeprefix("record:").partition(":")
        _identity(identity)
    except LibraryError:
        return False
    tables = _RECORD_TABLES[action]
    current = next(
        (revisions[table][identity] for table in tables if identity in revisions.get(table, {})),
        purged.get(identity) if action in _WITH_PURGE_MARKERS else None,
    )
    if current is None or not _valid_revision(raw_revision):
        return False
    revision = int(raw_revision)
    return revision <= current and (identity, revision) not in references


def _expired_history_keys(directory, state, rows):
    """Use actual History membership, retaining any imported original associations."""
    if state is None:
        return ()
    scope = state.store_id
    stamps = [row[2] for row in rows if row[0] == scope and row[1] == "publish"]
    if not stamps:
        return ()
    with closing(
        sqlite3.connect(
            (directory / bundles.DATABASES[1]).as_uri() + "?mode=ro",
            uri=True,
            timeout=0.25,
            autocommit=True,
        )
    ) as connection:
        connection.execute("BEGIN")
        version = connection.execute("PRAGMA user_version").fetchone()
        if connection.execute("SELECT store_id,revision FROM state").fetchone() != (
            scope,
            state.revision,
        ) or version != (state.schema_version,):
            raise bundles.BackupError("attribution_retention_changed")
        protected = {identity for (identity,) in connection.execute("SELECT id FROM entries")}
        if state.schema_version >= 4:
            protected.update(_merge_references(connection))
    eligible = []
    for subject in stamps:
        try:
            history_identity(subject)
        except HistoryError:
            continue
        if subject not in protected:
            eligible.append((scope, "publish", subject))
    return tuple(eligible)


def _inspect(directory):
    files = bundles._presence(directory)
    snapshot = bundles._admit(directory, files)
    protected = {SCOPE, snapshot.library.collection_id}
    if snapshot.history is not None:
        protected.add(snapshot.history.store_id)
    schedules = json.loads(snapshot.schedules)
    if "store_id" in schedules:
        protected.add(schedules["store_id"])
    rows = snapshot.attribution or ()
    keys = tuple(
        (scope, action, subject)
        for scope, action, subject, _ in rows
        if scope not in protected and action not in ("schedule_creator", "schedule_computer")
    )
    library_keys = _library_retention_keys(
        directory,
        snapshot.library.collection_id,
        rows,
        adoption=snapshot.adoption,
        history=snapshot.history,
        schedules=snapshot.schedules,
    )
    history_keys = _expired_history_keys(directory, snapshot.history, rows)
    keys = tuple(sorted(keys + library_keys + history_keys))
    check = bundles._budget(30)
    fingerprint = bundles._seal(directory, files, "00000000-0000-0000-0000-000000000001", check)
    digest = hashlib.sha256(fingerprint)
    digest.update(b"attribution-retention-exact-keys-v5\0")
    digest.update(bundles._encode(keys))
    return snapshot, RetentionPlan(
        digest.hexdigest(),
        tuple(sorted({scope for scope, _, _ in keys})),
        len(keys),
        len(rows) - len(keys),
        keys,
        len(history_keys),
        sum(
            action not in _ORGANIZATION_ACTIONS
            and subject.startswith("record:")
            or action in _PURGE_ACTIONS
            for _, action, subject in library_keys
        ),
        sum(
            action in _EXPIRED_OPERATION_ACTIONS and not subject.startswith("record:")
            for _, action, subject in library_keys
        ),
    )


def plan_retention(directory):
    """Offline dry run; does not create a store, archive or author."""
    bundles._off_loop()
    directory = bundles._path(directory)
    if (directory / bundles.PENDING).exists():
        raise bundles.BackupError("content_restore_pending")
    return bundles._safe(lambda: _inspect(directory)[1])


def _before_commit():
    """Private fault seam for transactional retention tests."""


def apply_retention(directory, archive, plan, *, confirm=False):
    """Stop HA first. Require an exact fresh plan and verified attribution backup.

    The complete immutable backup is the archive; restoration remains an explicit
    new-directory operation. Names and active historical references are untouched.
    """
    bundles._off_loop()
    if confirm is not True:
        raise bundles.BackupError("attribution_retention_confirmation_required")
    if type(plan) is not RetentionPlan:
        raise bundles.BackupError("invalid_attribution_retention_plan")
    directory, archive = bundles._path(directory), bundles._path(archive)

    def apply():
        if (directory / bundles.PENDING).exists() or (directory / bundles.PENDING).is_symlink():
            raise bundles.BackupError("content_restore_pending")
        current, actual = _inspect(directory)
        if plan != actual or bundles.validate_backup(archive) != current:
            raise bundles.BackupError("attribution_retention_changed")
        if not plan.removable:
            return 0
        with ExitStack() as stack:
            # Keep all content generations stable while the metadata-only write
            # commits. This also refuses concurrent content/actor transactions.
            for name in (*bundles.DATABASES, bundles.ADOPTION_DATABASE):
                if not (directory / name).exists():
                    continue
                lock = stack.enter_context(
                    closing(
                        sqlite3.connect(
                            (directory / name).as_uri() + "?mode=ro",
                            uri=True,
                            timeout=0.25,
                            autocommit=True,
                        )
                    )
                )
                lock.execute("BEGIN")
                lock.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            connection = stack.enter_context(
                closing(
                    sqlite3.connect(
                        (directory / bundles.ATTRIBUTION_DATABASE).as_uri() + "?mode=rw",
                        uri=True,
                        timeout=0.25,
                        autocommit=True,
                    )
                )
            )
            connection.execute("PRAGMA synchronous=EXTRA")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise bundles.BackupError("unsafe_content_backup_journal")
            connection.execute("BEGIN IMMEDIATE")
            if (
                _inspect(directory) != (current, plan)
                or bundles.validate_backup(archive) != current
            ):
                raise bundles.BackupError("attribution_retention_changed")
            removed = connection.executemany(
                "DELETE FROM actions WHERE scope=? AND action=? AND subject=?", plan.keys
            ).rowcount
            if removed != plan.removable:
                raise bundles.BackupError("attribution_retention_changed")
            _before_commit()
            connection.execute("COMMIT")
            return removed

    return bundles._safe(apply)
