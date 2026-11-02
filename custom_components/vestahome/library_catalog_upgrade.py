"""Explicit offline catalog-five/six maintenance, never startup migration.

Only the date table and collection generation change. A verified native backup
binds retries and the inverse transaction; rollback cannot erase later writes.
"""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass

from . import content_backup
from .domain.library import LibraryError
from .library_catalog_schema import CATALOG_SCHEMA_VERSION, catalog_statements
from .library_database import LibraryDatabase, LibraryStorageError, _identity, _off_loop
from .library_installation import packaged_catalog
from .library_records import LibraryRecords
from .library_validation import validate

LEGACY_VERSION = 5
TABLE_KEYS = (
    ("collection", "singleton"),
    ("receipts", "sequence"),
    ("playground", "singleton"),
    ("categories", "id"),
    ("items", "id"),
    ("markers", "id"),
    ("library_metadata_schema", "singleton"),
    ("item_tags", "id"),
    ("item_tag_keys", "id,tag_key"),
    ("rotation_categories", "id"),
    ("rotations", "id"),
    ("rotation_sources", "rotation_id,entry_id"),
    ("rotation_tag_keys", "rotation_id,tag_key"),
    ("catalog_state", "singleton"),
    ("catalog_assets", "id"),
    ("catalog_overlays", "id"),
)


@dataclass(frozen=True, slots=True, repr=False)
class _Snapshot:
    version: int
    collection_id: str
    generation: int
    fingerprint: bytes


def _fingerprint(connection, check, generation):
    # Stream validated, bounded rows rather than retaining a second Library.
    # Normalize only generation so the inverse can prove all old data unchanged.
    digest = hashlib.sha256()
    for table, key in TABLE_KEYS:
        digest.update(table.encode("ascii") + b"\0")
        for row in connection.execute(f"SELECT * FROM {table} ORDER BY {key}"):
            check()
            values = list(row)
            if table == "collection":
                values[2] = generation
            encoded = json.dumps(
                values,
                ensure_ascii=True,
                separators=(",", ":"),
                default=lambda value: {"blob": value.hex()},
            ).encode("ascii")
            digest.update(len(encoded).to_bytes(8, "big"))
            digest.update(encoded)
    if connection.execute("SELECT 1 FROM sqlite_schema WHERE name='catalog_deletions'").fetchone():
        for row in connection.execute("SELECT id,deleted_utc FROM catalog_deletions ORDER BY id"):
            check()
            digest.update(b"catalog_deletions\0" + json.dumps(row).encode("ascii"))
    return digest.digest()


def _read(connection, text, check, *, normalized_generation=None):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version not in (LEGACY_VERSION, CATALOG_SCHEMA_VERSION):
        raise LibraryStorageError("unsupported_library_schema")
    metadata = LibraryDatabase._metadata(connection, integrity=False, expected_version=version)
    validate(
        LibraryRecords(connection, metadata.generation),
        catalog_text=text,
        catalog_version=version,
    )
    check()
    return _Snapshot(
        version,
        metadata.collection_id,
        metadata.generation,
        _fingerprint(
            connection,
            check,
            metadata.generation if normalized_generation is None else normalized_generation,
        ),
    )


def _paths(database, backup=None):
    source = content_backup._path(database)
    content_backup._regular(source)
    if backup is None:
        return source
    target = content_backup._path(backup)
    if source == target or not target.parent.is_dir():
        raise LibraryError("invalid_catalog_upgrade_path")
    if target.exists():
        content_backup._regular(target)
        if source.samefile(target):
            raise LibraryError("invalid_catalog_upgrade_path")
    return source, target


def _capture(path, text, check, *, maintenance=False, normalized_generation=None):
    database = LibraryDatabase(path)
    try:
        with closing(database._connect(readonly=True)) as connection:
            connection.execute("BEGIN")
            return _read(connection, text, check, normalized_generation=normalized_generation)
    except sqlite3.OperationalError as error:
        if getattr(error, "sqlite_errorcode", None) != sqlite3.SQLITE_READONLY_ROLLBACK:
            raise
        if not maintenance:
            raise LibraryError("catalog_recovery_required") from None
    # Only explicit stopped-host maintenance permits SQLite's native rollback.
    version = database.header_version()
    if version not in (LEGACY_VERSION, CATALOG_SCHEMA_VERSION):
        raise LibraryStorageError("unsupported_library_schema")
    database._admit_journal_recovery(expected_version=version)
    with closing(database._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("PRAGMA query_only=ON")
        return _read(connection, text, check, normalized_generation=normalized_generation)


def _result(snapshot, state):
    return {
        "result": state,
        "schema_version": snapshot.version,
        "collection_id": snapshot.collection_id,
        "generation": str(snapshot.generation),
    }


def inspect_catalog(database, *, timeout=30):
    """Read-only full admission of the explicitly selected old/current catalog."""
    _off_loop()
    try:
        snapshot = _capture(_paths(database), packaged_catalog(), content_backup._budget(timeout))
        return _result(snapshot, "catalog_inspected")
    except sqlite3.Error, OSError:
        raise LibraryStorageError("catalog_maintenance_unavailable") from None


def _authorize(collection_id, generation, host_stopped, clients_closed, confirm):
    if host_stopped is not True or clients_closed is not True:
        raise LibraryError("content_maintenance_stop_required")
    if confirm is not True:
        raise LibraryError("catalog_maintenance_confirmation_required")
    _identity(collection_id)
    if type(generation) is not int or not 0 <= generation < 2**63:
        raise LibraryError("invalid_catalog_upgrade_request")


def _pin(snapshot, collection_id, generation, version):
    if (snapshot.collection_id, snapshot.generation, snapshot.version) != (
        collection_id,
        generation,
        version,
    ):
        raise LibraryError("catalog_upgrade_changed")


def _backup(path, target, expected, text, check, timeout):
    def verify(connection):
        copied = _read(connection, text, check)
        if copied != expected:
            raise LibraryError("catalog_upgrade_backup_mismatch")
        return copied

    if target.exists():
        if _capture(target, text, check) != expected:
            raise LibraryError("catalog_upgrade_backup_mismatch")
    else:
        LibraryDatabase(path)._backup(
            target, timeout=timeout, expected_version=LEGACY_VERSION, validator=verify
        )
    check()
    content_backup._sync(target.parent)
    _phase("backup_verified")


def _phase(_name):
    """Private abrupt-exit/failure test seam; never an operator callback."""


def _change(path, expected, text, check, guard, *, rollback=False):
    with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            current = _read(connection, text, check, normalized_generation=expected.generation)
            _pin(
                current,
                expected.collection_id,
                expected.generation + (1 if rollback else 0),
                CATALOG_SCHEMA_VERSION if rollback else LEGACY_VERSION,
            )
            if current.fingerprint != expected.fingerprint:
                raise LibraryError("catalog_upgrade_changed")
            if rollback:
                if connection.execute("SELECT 1 FROM catalog_deletions LIMIT 1").fetchone():
                    raise LibraryError("catalog_upgrade_changed")
                connection.execute("DROP TABLE catalog_deletions")
            else:
                connection.execute(catalog_statements()[-1])
            phase = "rollback" if rollback else "upgrade"
            _phase(phase + "_ddl")
            version = LEGACY_VERSION if rollback else CATALOG_SCHEMA_VERSION
            generation = expected.generation if rollback else expected.generation + 1
            connection.execute("UPDATE collection SET generation=?", (generation,))
            connection.execute(f"PRAGMA user_version={version}")
            admitted = _read(connection, text, check, normalized_generation=expected.generation)
            if admitted.fingerprint != expected.fingerprint:
                raise LibraryError("catalog_upgrade_changed")
            _phase(phase + "_before_commit")
            check()
            guard()
            connection.execute("COMMIT")
            _phase(phase + "_after_commit")
            return admitted
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def _guarded_change(path, target, expected, text, check, *, rollback):
    # Keep the verified backup snapshot locked through the source COMMIT. File
    # stamps also fence replacement/removal that SQLite locks cannot prevent.
    stamp = content_backup._stamp(target)
    source_identity = content_backup._stamp(path)[:2]

    def guard():
        _paths(path, target)
        if (
            content_backup._stamp(target) != stamp
            or content_backup._stamp(path)[:2] != source_identity
        ):
            raise LibraryError("catalog_upgrade_backup_mismatch")

    with closing(LibraryDatabase(target)._connect(readonly=True)) as connection:
        connection.execute("BEGIN")
        if _read(connection, text, check) != expected:
            raise LibraryError("catalog_upgrade_backup_mismatch")
        guard()
        return _change(path, expected, text, check, guard, rollback=rollback)


def maintain_catalog(
    database,
    backup,
    collection_id,
    generation,
    *,
    rollback=False,
    host_stopped=False,
    clients_closed=False,
    confirm=False,
    timeout=30,
):
    """Backup/upgrade, or invert only the unchanged exact upgraded generation.

    An existing backup is reused only after full validation and exact logical
    equality. Unsupported, incomplete or mismatched files are never overwritten.
    """
    _off_loop()
    _authorize(collection_id, generation, host_stopped, clients_closed, confirm)
    if type(rollback) is not bool:
        raise LibraryError("invalid_catalog_upgrade_request")
    if rollback and generation == 0:
        raise LibraryError("invalid_catalog_upgrade_request")
    try:
        path, target = _paths(database, backup)
        text, check = packaged_catalog(), content_backup._budget(timeout)
        current = _capture(path, text, check, maintenance=True)
        if rollback or current.version == CATALOG_SCHEMA_VERSION:
            original = _capture(target, text, check)
            original_generation = generation - 1 if rollback else generation
            _pin(original, collection_id, original_generation, LEGACY_VERSION)
            normalized = _capture(path, text, check, normalized_generation=original_generation)
            if normalized.fingerprint != original.fingerprint:
                raise LibraryError("catalog_upgrade_changed")
            if rollback and current.version == LEGACY_VERSION:
                _pin(current, collection_id, original_generation, LEGACY_VERSION)
                return _result(current, "catalog_original_retained")
            _pin(current, collection_id, original_generation + 1, CATALOG_SCHEMA_VERSION)
            if not rollback:
                return _result(current, "catalog_already_upgraded")
        else:
            _pin(current, collection_id, generation, LEGACY_VERSION)
            if generation == 2**63 - 1:
                raise LibraryError("catalog_generation_exhausted")
            original = current
            _backup(path, target, original, text, check, timeout)
        changed = _guarded_change(path, target, original, text, check, rollback=rollback)
        return _result(changed, "catalog_rolled_back" if rollback else "catalog_upgraded")
    except sqlite3.Error, OSError:
        raise LibraryStorageError("catalog_maintenance_unavailable") from None
