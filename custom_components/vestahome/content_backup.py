"""Coherent content and attribution snapshots for offline verification.

The retained Library worker owns backup. Exported bundles support verification
and attribution retention review.
"""

import hashlib
import json
import os
import sqlite3
import stat
import time
from contextlib import ExitStack, closing
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from uuid import UUID, uuid4

from . import connected_role_backup, shared_settings_backup
from .attribution_store import AttributionStore
from .board_settings_store import _plain
from .connected_role_rows import ROLE_DATABASE
from .domain.board_settings import BoardSettingsError
from .domain.connected_scheduling import validate_participants
from .domain.history import HistoryError
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .history_installation import (
    PUBLICATION_DATABASE,
    PUBLICATION_REGISTRATION,
    HistoryInstallation,
)
from .library_database import LibraryStorageError, _off_loop
from .library_installation import InstallationRepository
from .library_receipts import RECEIPT_WINDOW
from .note_history_store import validate_backup_binding
from .owned_merge_schema import present as merge_present
from .publication_activity import pending_rows
from .schedule_store import ScheduleStore
from .template_store import read_rows as template_rows
from .virtual_board_current import blank_flagship

LIBRARY_DATABASE = "library.sqlite3"
ATTRIBUTION_DATABASE = "action-attribution.sqlite3"
CONTENT_STORES = {
    "library": LIBRARY_DATABASE,
    "publication": PUBLICATION_DATABASE,
    "attribution": ATTRIBUTION_DATABASE,
    "settings": shared_settings_backup.DATABASE,
    "roles": ROLE_DATABASE,
}
BACKUP_DATABASES = tuple(CONTENT_STORES.values())
PARTICIPANT_DIRECTORIES = ((shared_settings_backup.DATABASE, shared_settings_backup.DIRECTORY),)
MARKERS = {
    PUBLICATION_DATABASE: PUBLICATION_REGISTRATION,
    ATTRIBUTION_DATABASE: "action-attribution.registered",
    shared_settings_backup.DATABASE: shared_settings_backup.REGISTRATION,
    ROLE_DATABASE: connected_role_backup.MARKER,
}
COMPLETE = "content-backup.json"
BACKUP_VERSION = 16


class BackupError(LibraryError):
    """Content-free operational failure, independent of Library readiness."""


def is_content_archive(directory):
    """Recognize a sealed export before a live writer can adopt it."""
    marker = directory / COMPLETE
    return marker.exists() or marker.is_symlink()


@dataclass(frozen=True, slots=True, repr=False)
class ContentSnapshot:
    """Private admission evidence; never a printable payload or browser reply."""

    library: object
    current: object
    history: object
    schedules: str
    attribution: object = None
    removals: tuple = ()
    settings: object = None
    roles: str | None = None
    publications: str | None = None
    library_originals: str | None = None
    board_settings: object = None
    rotation_execution: str | None = None
    pending_activity: str | None = None


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _path(value):
    if not isinstance(value, (str, Path)):
        raise BackupError("invalid_content_backup_path")
    path = Path(value)
    if not path.is_absolute() or str(path).startswith("\\\\"):
        raise BackupError("invalid_content_backup_path")
    # Reject link/reparse ancestors rather than resolving them to a different target.
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise BackupError("invalid_content_backup_path")
    return path


def _budget(timeout):
    if type(timeout) is not int or not 1 <= timeout <= 60:
        raise BackupError("invalid_content_backup_timeout")
    deadline = time.monotonic() + timeout

    def check(*_args):
        if time.monotonic() >= deadline:
            raise BackupError("content_backup_timeout")

    return check


def _write(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def _sync(directory):
    # POSIX directory fsync makes completion/activation renames durable. Windows
    # has no equivalent through os.open; file flushes still apply there.
    if os.name != "nt":
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _regular(path):
    info = path.lstat()
    # Non-name-surrogate Windows reparse points can still look like regular
    # files. Apply the same fail-closed rule used for path ancestors.
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise BackupError("invalid_content_backup")


def _small(path, limit):
    _regular(path)
    with path.open("rb") as stream:
        value = stream.read(limit + 1)
    if len(value) > limit:
        raise BackupError("invalid_content_backup")
    return value


def _presence(directory):
    shared_settings_backup.presence(directory, _plain, _regular)
    # A fresh-install backup must not silently omit a retired content store.
    if any(
        (directory / name).exists() or (directory / name).is_symlink()
        for name in (
            "adoption.sqlite3",
            "adoption.registered",
            "adoption-receipts.sqlite3",
            "adoption-receipts.registered",
            "user-profiles.json",
            "native-removals.json",
            "publication-originals.sqlite3",
            "publication-originals.registered",
            "schedules.sqlite3",
            "schedules.registered",
        )
    ):
        raise BackupError("content_store_missing")
    files = []
    for name in BACKUP_DATABASES:
        path = directory / name
        exists = path.exists() or path.is_symlink()
        marker = MARKERS.get(name)
        registered = marker and ((directory / marker).exists() or (directory / marker).is_symlink())
        if (name == LIBRARY_DATABASE and not exists) or (marker and bool(registered) != exists):
            raise BackupError("content_store_missing")
        if exists:
            _regular(path)
            files.append(name)
            if marker:
                _regular(directory / marker)
                if (directory / marker).stat().st_size > 128:
                    raise BackupError("invalid_content_backup")
                files.append(marker)
    return tuple(sorted(files))


def _library_originals(repository, metadata, check):
    """Fingerprint retained Library originals, including receipt-only commits."""
    database = repository.database
    digest = hashlib.sha256()
    with closing(database._connect(readonly=True)) as connection:
        connection.execute("BEGIN")
        if (
            database._metadata(
                connection, integrity=False, expected_version=repository.schema_version
            )
            != metadata
        ):
            raise BackupError("content_store_changed")
        rows = connection.execute(
            "SELECT r.sequence,r.nonce,hex(r.fingerprint),r.result,"
            "hex(o.actor),o.policy_revision,o.generation,o.warning,o.product "
            "FROM receipts r JOIN connected_operations o ON o.sequence=r.sequence "
            "ORDER BY r.sequence LIMIT ?",
            (RECEIPT_WINDOW + 1,),
        )
        for index, row in enumerate(rows, 1):
            check()
            if index > RECEIPT_WINDOW:
                raise BackupError("content_store_changed")
            digest.update(_encode(row))
        digest.update(b"template_lifecycle_and_originals\0")
        digest.update(_encode(template_rows(connection)))
        if merge_present(connection):
            digest.update(b"owned_merge_operations\0")
            _hash_merge_originals(connection, metadata.collection_id, check, digest)
        digest.update(b"rotation_source_retirements\0")
        for row in connection.execute(
            "SELECT sequence,board,generation FROM rotation_source_retirements ORDER BY generation,sequence"
        ):
            check()
            digest.update(_encode(row))
        binding = connection.execute(
            "SELECT singleton,store_id FROM rotation_history_registration LIMIT 2"
        ).fetchall()
        if binding and (len(binding) != 1 or binding[0][0] != 1):
            raise BackupError("content_store_changed")
        digest.update(b"rotation_history_registration\0")
        digest.update(_encode(binding))
    return digest.hexdigest(), binding[0][1] if binding else None


def _activity_fingerprint(connection, check):
    digest = hashlib.sha256()
    try:
        for sequence, event in pending_rows(connection, check):
            digest.update(
                _encode(
                    (
                        sequence,
                        event.identity,
                        event.entry_id,
                        event.note,
                        event.source,
                        event.occurred_utc,
                    )
                )
            )
    except HistoryError:
        raise BackupError("invalid_publication_activity") from None
    return digest.hexdigest()


def _rotation_execution_fingerprint(connection, collection, generation, bound, check):
    """Compare exact private execution evidence, including original-only changes."""
    registration = connection.execute(
        "SELECT singleton,collection_id FROM rotation_execution_registration LIMIT 2"
    ).fetchall()
    if registration != ([(1, collection)] if bound else []):
        raise BackupError("content_store_changed")
    if connection.execute(
        "SELECT 1 FROM rotation_runs WHERE admitted_generation>? LIMIT 1", (generation,)
    ).fetchone():
        raise BackupError("content_store_changed")
    digest = hashlib.sha256()
    digest.update(_encode(registration))
    queries = (
        "SELECT rowid,id,target,hex(request_key),group_id,publisher,name,product,started_utc,"
        "revision,status,admitted_generation,source FROM rotation_runs ORDER BY rowid",
        "SELECT run_id,payload FROM rotation_run_definitions ORDER BY run_id",
        "SELECT run_id,slot,entry_id,entry_index,outcome,at_utc FROM rotation_run_slots ORDER BY run_id,slot",
        "SELECT id,target,group_id,publisher,revision,outcome,hex(request_key) "
        "FROM rotation_run_originals ORDER BY id",
        "SELECT target,run FROM rotation_execution_targets ORDER BY target",
        "SELECT run,board FROM rotation_run_removed ORDER BY run,board",
        "SELECT run,occurrence,actor,saved_utc FROM rotation_history_savers ORDER BY run,occurrence",
        "SELECT sequence,token,run,name,first FROM rotation_delivery_feed ORDER BY sequence",
        "SELECT id FROM rotation_history_hidden ORDER BY id",
        "SELECT operation,fingerprint FROM rotation_history_deletions ORDER BY operation",
    )
    for statement in queries:
        digest.update(statement.encode("ascii"))
        for row in connection.execute(statement):
            check()
            digest.update(_encode(row))
    return digest.hexdigest()


def _hash_merge_originals(connection, collection, check, digest):
    rows = connection.execute(
        "SELECT o.operation,hex(o.actor),o.source,o.kind,o.identity,o.fingerprint,"
        "CASE WHEN length(CAST(o.result AS BLOB))<=4096 THEN o.result END,s.source "
        "FROM owned_merge_operations o LEFT JOIN owned_merge_sources s ON s.source=o.source "
        "ORDER BY o.operation"
    )
    for operation, actor, source, kind, identity, fingerprint, payload, bound_source in rows:
        check()
        try:
            for key in (operation, source, identity):
                _identity(key)
            if (
                bound_source != source
                or kind
                not in {
                    "board",
                    "catalog",
                    "category",
                    "rotation",
                    "rotation_category",
                    "rotation_retired",
                }
                or len(fingerprint) != 64
                or any(bit not in "0123456789abcdef" for bit in fingerprint)
            ):
                raise ValueError()
            outcome = json.loads(payload)
            fields = dict(
                collection=collection,
                source=source,
                kind=kind,
                identity=identity,
                operation=operation,
            )
            if (
                set(outcome) != set(fields) | {"canonical", "name", "state", "reason"}
                or any(outcome[key] != value for key, value in fields.items())
                or json.dumps(outcome, separators=(",", ":")) != payload
            ):
                raise ValueError()
            normalize_name(outcome["name"])
            if outcome["state"] == "committed" and outcome["reason"] is None:
                _identity(outcome["canonical"])
            elif (
                outcome["state"] != "held"
                or outcome["canonical"] is not None
                or not isinstance(outcome["reason"], str)
                or not outcome["reason"]
            ):
                raise ValueError()
        except LibraryError, ValueError, TypeError, RecursionError:
            raise BackupError("invalid_merge_original") from None
        digest.update(_encode((operation, actor, source, kind, identity, fingerprint, payload)))


def _admit(directory, files, check=None):
    # Check participants again after the caller's inventory, before admission.
    if _presence(directory) != files:
        raise BackupError("content_store_changed")
    check = check or (lambda: None)
    library = InstallationRepository(directory / LIBRARY_DATABASE)
    try:
        metadata = library.validate_existing()
    except LibraryStorageError as error:
        if error.code == "unsupported_library_schema":
            raise BackupError(error.code) from None
        raise
    if ROLE_DATABASE not in files:
        raise BackupError("connected_policy_backup_required")
    library_originals, rotation_history_id = _library_originals(library.repository, metadata, check)
    publications = None
    rotation_execution = None
    pending_activity = None
    history = None
    owner = None
    if PUBLICATION_DATABASE in files:
        owner = HistoryInstallation(directory / PUBLICATION_DATABASE)
        history = owner.validate_startup()
        if rotation_history_id is not None and rotation_history_id != history.store_id:
            raise BackupError("content_store_changed")
        current = owner.get_playground()
        publications = owner.publication_original_fingerprint(check)
        pending_activity = owner.repository._run(
            lambda connection, _: _activity_fingerprint(connection, check), original_only=True
        )
        rotation_execution = owner.repository._run(
            lambda connection, _: _rotation_execution_fingerprint(
                connection,
                metadata.collection_id,
                metadata.generation,
                rotation_history_id is not None,
                check,
            ),
            original_only=True,
        )
    else:
        if rotation_history_id is not None:
            raise BackupError("content_store_changed")
        current = blank_flagship()
    schedules = (
        ScheduleStore(directory / PUBLICATION_DATABASE, history=owner).snapshot()
        if owner is not None
        else {"state": "uninitialized"}
    )
    board_settings = None
    if owner is not None:
        try:
            board_settings = owner.repository._run(
                lambda connection, state: validate_backup_binding(connection, state, schedules),
                original_only=True,
            )
        except BoardSettingsError, HistoryError, ValueError:
            raise BackupError("invalid_note_schedule_ledger") from None
    settings = (
        shared_settings_backup.snapshot(directory, metadata.collection_id)
        if shared_settings_backup.DATABASE in files
        else None
    )
    authority = connected_role_backup.snapshot(directory)
    validate_participants(schedules, metadata.collection_id, settings, authority)
    attribution, removals = AttributionStore(directory / ATTRIBUTION_DATABASE).backup_snapshot()
    return ContentSnapshot(
        metadata,
        current,
        history,
        _encode(schedules).decode(),
        attribution,
        removals,
        settings,
        authority,
        publications,
        library_originals,
        board_settings,
        rotation_execution,
        pending_activity,
    )


def _digest(path, check):
    _regular(path)
    size, digest = 0, hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            check()
            size += len(chunk)
            digest.update(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def _stamp(path):
    value = path.stat()
    return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns


def _seal(directory, files, identity, check):
    return _encode(
        {
            "version": BACKUP_VERSION,
            "id": identity,
            "stores": {
                name: "ready" if name in files else "uninitialized" for name in BACKUP_DATABASES
            },
            "files": {name: _digest(directory / name, check) for name in files},
        }
    )


def _completion(directory):
    content = _small(directory / COMPLETE, 4096)
    try:
        value = json.loads(content)
        if type(value["version"]) is not int or value["version"] != BACKUP_VERSION:
            raise ValueError
        identity = value["id"]
        if str(UUID(identity)) != identity or not UUID(identity).int:
            raise ValueError
    except ValueError, KeyError, TypeError, UnicodeError, RecursionError:
        raise BackupError("invalid_content_backup") from None
    return content, identity


def _validate(directory, check):
    if not stat.S_ISDIR(directory.lstat().st_mode):
        raise BackupError("invalid_content_backup")
    content, identity = _completion(directory)
    files = _presence(directory)
    roots = {name.split("/", 1)[0] for name in files}
    if {p.name for p in islice(directory.iterdir(), 20)} != {*roots, COMPLETE}:
        raise BackupError("content_backup_incomplete")
    if content != _seal(directory, files, identity, check):
        raise BackupError("content_backup_incomplete")
    result = _admit(directory, files, check)
    if content != _seal(directory, files, identity, check):
        raise BackupError("content_backup_incomplete")
    return result


def _safe(call):
    try:
        return call()
    except BackupError:
        raise
    except Exception:
        # SQLite/owner/OS failures must not print private names, paths or payloads.
        raise BackupError("content_backup_unavailable") from None


def validate_backup(directory, *, timeout=30):
    """Admit a sealed complete bundle without installing it or creating stores."""
    _off_loop()
    check, directory = _budget(timeout), _path(directory)
    return _safe(lambda: _validate(directory, check))


def _phase(_directory, _name):
    """Private abrupt-process-exit seam, never a production callback."""


def backup(directory, destination, *, timeout=30):
    """Hold all existing DELETE read snapshots until every native copy is sealed.

    Call only on the retained worker. Missing optional stores remain missing;
    mismatched registration or interrupted first use fails the entire bundle.
    """
    _off_loop()
    check, directory, destination = _budget(timeout), _path(directory), _path(destination)
    return _safe(lambda: _backup(directory, destination, check))


def _backup(directory, destination, check):
    if is_content_archive(directory):
        raise BackupError("content_archive_read_only")
    files = _presence(directory)
    _admit(directory, files, check)  # Existing guarded SQLite rollback, before read locks.
    stamps = {name: _stamp(directory / name) for name in files}
    with ExitStack() as stack:
        sources = {}
        for name in BACKUP_DATABASES:
            if name not in files:
                continue
            connection = stack.enter_context(
                closing(
                    sqlite3.connect(
                        (directory / name).as_uri() + "?mode=ro",
                        uri=True,
                        timeout=0.25,
                        autocommit=True,
                    )
                )
            )
            connection.execute("PRAGMA trusted_schema=OFF")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise BackupError("unsafe_content_backup_journal")
            connection.execute("BEGIN")
            connection.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            sources[name] = connection
            check()
        expected = _admit(directory, files, check)
        markers = {
            name: _small(directory / name, 128) for name in files if name not in BACKUP_DATABASES
        }
        check()
        try:
            destination.mkdir(mode=0o700)
        except FileExistsError:
            raise BackupError("content_backup_exists") from None
        _sync(destination.parent)
        nested = [
            destination / child for member, child in PARTICIPANT_DIRECTORIES if member in files
        ]
        for child in nested:
            child.mkdir(mode=0o700)
        for name, source in sources.items():
            target = destination / name
            _write(target, b"")
            with closing(
                sqlite3.connect(
                    target.as_uri() + "?mode=rw", uri=True, timeout=0.25, autocommit=True
                )
            ) as copied:
                copied.execute("PRAGMA synchronous=EXTRA")
                copied.execute("PRAGMA trusted_schema=OFF")
                source.backup(copied, pages=64, progress=check, sleep=0.01)
            _phase(destination, name)
            check()
        for name, value in markers.items():
            _write(destination / name, value)
        for child in nested:
            _sync(child)
        if _presence(directory) != files or any(
            _small(directory / name, 128) != value for name, value in markers.items()
        ):
            raise BackupError("content_store_changed")
        if any(_stamp(directory / name) != value for name, value in stamps.items()):
            raise BackupError("content_store_changed")
        if _admit(destination, files, check) != expected:
            raise BackupError("content_backup_incomplete")
        _write(destination / COMPLETE, _seal(destination, files, str(uuid4()), check))
        _sync(destination)
        _phase(destination, "complete")
        if _validate(destination, check) != expected:
            raise BackupError("content_backup_incomplete")
        return expected
