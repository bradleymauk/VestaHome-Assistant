"""Coherent content/attribution snapshots and offline, non-overwriting restore.

The retained Library worker owns backup. Restore/activation require a stopped
host and a new directory; no API exposes filesystem paths to a browser.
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
from .connected_library_repository import is_connected_repository
from .domain.history import HistoryError
from .domain.library import LibraryError
from .domain.scheduling import ScheduleError
from .history_installation import HistoryInstallation
from .library_adoption_receipts import FILENAME as ADOPTION_DATABASE
from .library_adoption_receipts import AdoptionReceiptStore
from .library_adoption_snapshot import snapshot as adoption_snapshot
from .library_database import _off_loop
from .library_installation import InstallationRepository
from .native_removals import FILENAME as REMOVALS
from .native_removals import MAX_BYTES as REMOVAL_BYTES
from .native_removals import NativeRemovals
from .note_history_store import validate_backup_binding
from .publication_originals import DATABASE as PUBLICATION_DATABASE
from .publication_originals import REGISTRATION as PUBLICATION_REGISTRATION
from .publication_originals import PublicationOriginals
from .schedule_store import RESTORE_HOLD, ScheduleStore
from .template_store import TemplateStore
from .user_profiles import UserProfiles

DATABASES = (
    "library.sqlite3",
    "history.sqlite3",
    "templates.sqlite3",
    "schedules.sqlite3",
)
ATTRIBUTION_DATABASE = "action-attribution.sqlite3"
ATTRIBUTED_DATABASES = (*DATABASES, ATTRIBUTION_DATABASE)
ALL_DATABASES = (*ATTRIBUTED_DATABASES, ADOPTION_DATABASE, shared_settings_backup.DATABASE)
BACKUP_DATABASES = (*ALL_DATABASES, PUBLICATION_DATABASE)
PROFILES = "user-profiles.json"
MARKERS = {
    "history.sqlite3": "history.sqlite3.registered",
    "schedules.sqlite3": "schedules.registered",
    "action-attribution.sqlite3": "action-attribution.registered",
    ADOPTION_DATABASE: "adoption-receipts.registered",
    PUBLICATION_DATABASE: PUBLICATION_REGISTRATION,
    shared_settings_backup.DATABASE: shared_settings_backup.REGISTRATION,
}
COMPLETE = "content-backup.json"
PENDING = ".content-restore-pending"
ACTIVATED = ".content-restore-activated"


class BackupError(LibraryError):
    """Content-free operational failure, independent of Library readiness."""


@dataclass(frozen=True, slots=True, repr=False)
class ContentSnapshot:
    """Private admission evidence; never a printable payload or browser reply."""

    library: object
    current: object
    history: object
    templates: str
    schedules: str
    attribution: object = None
    profiles: str | None = None
    removals: str | None = None
    adoption: object = None
    settings: object = None
    roles: str | None = None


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


def _presence(directory, *, legacy_publication=False):
    shared_settings_backup.presence(directory, _plain, _regular)
    # The earlier private candidate accepted this fixture name; never omit an
    # unreviewed participant or silently rename it into the canonical bundle.
    if any(
        (directory / name).exists() or (directory / name).is_symlink()
        for name in ("adoption.sqlite3", "adoption.registered")
    ):
        raise BackupError("content_store_missing")
    files = []
    files.extend(connected_role_backup.presence(directory, _regular))
    for name in BACKUP_DATABASES:
        path = directory / name
        exists = path.exists() or path.is_symlink()
        marker = None if legacy_publication and name == PUBLICATION_DATABASE else MARKERS.get(name)
        registered = marker and ((directory / marker).exists() or (directory / marker).is_symlink())
        if (name == DATABASES[0] and not exists) or (marker and bool(registered) != exists):
            raise BackupError("content_store_missing")
        if exists:
            _regular(path)
            files.append(name)
            if marker:
                _regular(directory / marker)
                if (directory / marker).stat().st_size > 128:
                    raise BackupError("invalid_content_backup")
                files.append(marker)
    profile = directory / PROFILES
    if profile.exists() or profile.is_symlink():
        _small(profile, 2_000_000)
        files.append(PROFILES)
    removals = directory / REMOVALS
    if removals.exists() or removals.is_symlink():
        _small(removals, REMOVAL_BYTES)
        files.append(REMOVALS)
    hold = directory / RESTORE_HOLD
    if hold.exists() or hold.is_symlink():
        _regular(hold)
        if hold.stat().st_size > 128:
            raise BackupError("invalid_content_backup")
        if DATABASES[3] not in files:
            raise BackupError("invalid_content_backup")
        files.append(RESTORE_HOLD)
    return tuple(sorted(files))


def _admit(directory, files, check=None, *, legacy_publication=False):
    # Existence is checked first: InstallationRepository must never infer first use.
    if _presence(directory, legacy_publication=legacy_publication) != files:
        raise BackupError("content_store_changed")
    library = InstallationRepository(directory / DATABASES[0])
    metadata = library.validate_startup()
    connected = is_connected_repository(library.repository)
    roles = connected_role_backup.FILENAME in files
    if PUBLICATION_DATABASE in files:
        if not connected:
            raise BackupError("connected_policy_backup_required")
        PublicationOriginals(directory).validate(
            check or (lambda: None), registered=not legacy_publication
        )
    if connected != roles:
        raise BackupError("connected_policy_backup_required")
    if connected:
        from .library_catalog_repository import CatalogRepository
        from .library_playground import read

        current = CatalogRepository._transaction(library.repository, read, startup=True)
    else:
        current = library.get_playground()
    history = None
    owner = None
    if DATABASES[1] in files:
        owner = HistoryInstallation(directory / DATABASES[1])
        history = owner.validate_startup()
    templates = TemplateStore(directory / DATABASES[2]).snapshot()
    schedules = ScheduleStore(directory / DATABASES[3]).snapshot()
    try:
        validate_backup_binding(owner.repository if owner is not None else None, history, schedules)
    except HistoryError, ValueError:
        raise BackupError("invalid_note_schedule_ledger") from None
    settings = (
        shared_settings_backup.snapshot(directory, metadata.collection_id)
        if shared_settings_backup.DATABASE in files
        else None
    )
    authority = connected_role_backup.snapshot(directory) if connected else None
    if "connected" in schedules:
        from .domain.connected_scheduling import validate_participants

        validate_participants(schedules, metadata.collection_id, settings, authority)
    return ContentSnapshot(
        metadata,
        current,
        history,
        _encode(templates).decode(),
        _encode(schedules).decode(),
        AttributionStore(directory / ATTRIBUTION_DATABASE).snapshot(),
        _encode(UserProfiles(directory / PROFILES)._read()).decode() if PROFILES in files else None,
        _encode(NativeRemovals(directory / REMOVALS).snapshot()).decode()
        if REMOVALS in files
        else None,
        adoption_snapshot(library, AdoptionReceiptStore(directory / ADOPTION_DATABASE), check=check)
        if ADOPTION_DATABASE in files
        else None,
        settings,
        authority,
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
    attributed = ATTRIBUTION_DATABASE in files or PROFILES in files or REMOVALS in files
    adopted = ADOPTION_DATABASE in files
    settings = shared_settings_backup.DATABASE in files
    roles = connected_role_backup.FILENAME in files
    publication = PUBLICATION_DATABASE in files
    return _encode(
        {
            "version": 7
            if PUBLICATION_REGISTRATION in files
            else 6
            if publication
            else 5
            if roles
            else 4
            if settings
            else 3
            if adopted
            else 2
            if attributed
            else 1,
            "id": identity,
            "stores": {
                name: "ready" if name in files else "uninitialized"
                for name in (
                    BACKUP_DATABASES
                    if publication
                    else ALL_DATABASES
                    if settings or roles
                    else (*ATTRIBUTED_DATABASES, ADOPTION_DATABASE)
                    if adopted
                    else ATTRIBUTED_DATABASES
                    if attributed
                    else DATABASES
                )
            },
            "files": {name: _digest(directory / name, check) for name in files},
        }
    )


def _completion(directory):
    content = _small(directory / COMPLETE, 4096)
    try:
        value = json.loads(content)
        identity = value["id"]
        if str(UUID(identity)) != identity or not UUID(identity).int:
            raise ValueError
    except ValueError, KeyError, TypeError, UnicodeError, RecursionError:
        raise BackupError("invalid_content_backup") from None
    return content, identity


def _validate(directory, check, *, restored=False):
    if not stat.S_ISDIR(directory.lstat().st_mode):
        raise BackupError("invalid_content_backup")
    content, identity = _completion(directory)
    legacy_publication = json.loads(content).get("version") == 6
    files = _presence(directory, legacy_publication=legacy_publication)
    extra = {PENDING if (directory / PENDING).exists() else ACTIVATED} if restored else set()
    roots = {name.split("/", 1)[0] for name in files}
    if {p.name for p in islice(directory.iterdir(), 20)} != {*roots, COMPLETE, *extra}:
        raise BackupError("content_backup_incomplete")
    if content != _seal(directory, files, identity, check):
        raise BackupError("content_backup_incomplete")
    if restored:
        marker = directory / next(iter(extra))
        if _small(marker, 37) != (identity + "\n").encode():
            raise BackupError("invalid_content_restore")
    result = _admit(directory, files, check, legacy_publication=legacy_publication)
    if content != _seal(directory, files, identity, check):
        raise BackupError("content_backup_incomplete")
    return result, files, identity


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
    return _safe(lambda: _validate(directory, check)[0])


def _phase(_directory, _name):
    """Private abrupt-process-exit seam, never a production callback."""


def backup(directory, destination, *, timeout=30, require_adoption=False):
    """Hold all existing DELETE read snapshots until every native copy is sealed.

    Call only on the retained worker. Missing optional stores remain missing;
    mismatched registration or interrupted first use fails the entire bundle.
    """
    _off_loop()
    check, directory, destination = _budget(timeout), _path(directory), _path(destination)
    if type(require_adoption) is not bool:
        raise BackupError("invalid_content_backup_owners")
    return _safe(lambda: _backup(directory, destination, check, require_adoption))


def _backup(directory, destination, check, require_adoption=False):
    if (directory / PENDING).exists() or (directory / PENDING).is_symlink():
        raise BackupError("content_restore_pending")
    files = _presence(directory)
    if require_adoption and ADOPTION_DATABASE not in files:
        raise BackupError("content_store_missing")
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
            name: _small(
                directory / name,
                2_000_000 if name in (PROFILES, REMOVALS, connected_role_backup.FILENAME) else 128,
            )
            for name in files
            if name not in BACKUP_DATABASES
        }
        check()
        try:
            destination.mkdir(mode=0o700)
        except FileExistsError:
            raise BackupError("content_backup_exists") from None
        _sync(destination.parent)
        if shared_settings_backup.DATABASE in files:
            (destination / shared_settings_backup.DIRECTORY).mkdir(mode=0o700)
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
        if shared_settings_backup.DATABASE in files:
            _sync(destination / shared_settings_backup.DIRECTORY)
        if _presence(directory) != files or any(
            _small(
                directory / name,
                2_000_000 if name in (PROFILES, REMOVALS, connected_role_backup.FILENAME) else 128,
            )
            != value
            for name, value in markers.items()
        ):
            raise BackupError("content_store_changed")
        if any(_stamp(directory / name) != value for name, value in stamps.items()):
            raise BackupError("content_store_changed")
        if _admit(destination, files, check) != expected:
            raise BackupError("content_backup_incomplete")
        _write(destination / COMPLETE, _seal(destination, files, str(uuid4()), check))
        _sync(destination)
        _phase(destination, "complete")
        if _validate(destination, check)[0] != expected:
            raise BackupError("content_backup_incomplete")
        return expected


def restore_backup(source, destination, *, timeout=30):
    """Offline restore to a NEW directory; partial targets remain visibly blocked.

    Never overwrites the original installation. Activation and schedule resumption
    are separate explicit reviews. This function does not discover HA paths.
    """
    _off_loop()
    check, source, destination = _budget(timeout), _path(source), _path(destination)
    return _safe(lambda: _restore(source, destination, check))


def _restore(source, destination, check):
    expected, files, identity = _validate(source, check)
    seal = _small(source / COMPLETE, 4096)
    try:
        destination.mkdir(mode=0o700)
    except FileExistsError:
        raise BackupError("content_restore_exists") from None
    _write(destination / PENDING, (identity + "\n").encode())
    _sync(destination)
    _sync(destination.parent)
    if shared_settings_backup.DATABASE in files:
        (destination / shared_settings_backup.DIRECTORY).mkdir(mode=0o700)
    for name in files:
        descriptor = os.open(destination / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output, (source / name).open("rb") as original:
            while chunk := original.read(1024 * 1024):
                check()
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        _phase(destination, name)
    if shared_settings_backup.DATABASE in files:
        _sync(destination / shared_settings_backup.DIRECTORY)
    # Verify against the ORIGINAL seal before adding any restore-specific policy.
    if (
        seal != _seal(destination, files, identity, check)
        or _admit(
            destination,
            files,
            check,
            legacy_publication=PUBLICATION_DATABASE in files
            and PUBLICATION_REGISTRATION not in files,
        )
        != expected
    ):
        raise BackupError("content_backup_incomplete")
    if _small(source / COMPLETE, 4096) != seal or _validate(source, check)[0] != expected:
        raise BackupError("content_store_changed")
    if PUBLICATION_DATABASE in files and PUBLICATION_REGISTRATION not in files:
        PublicationOriginals(destination).admit(check)
        files = tuple(sorted((*files, PUBLICATION_REGISTRATION)))
    if DATABASES[3] in files and RESTORE_HOLD not in files:
        _write(destination / RESTORE_HOLD, b"Review restored schedules before resuming.\n")
        files = tuple(sorted((*files, RESTORE_HOLD)))
    if connected_role_backup.FILENAME in files:
        connected_role_backup.hold_restored(destination)
    _write(destination / COMPLETE, _seal(destination, files, identity, check))
    _sync(destination)
    _phase(destination, "complete")
    return identity


def activate_restore(directory, identity, *, confirm=False, timeout=30):
    """Offline exact-bundle approval; caller must stop HA and close old clients.

    The former data directory remains the rollback generation. Schedules remain
    held even after activation; this never sends, retries or enables a board.
    """
    _off_loop()
    check, directory = _budget(timeout), _path(directory)
    if confirm is not True:
        raise BackupError("content_restore_confirmation_required")

    def activate():
        _, _, actual = _validate(directory, check, restored=True)
        if type(identity) is not str or identity != actual:
            raise BackupError("content_restore_changed")
        if (directory / PENDING).exists():
            os.replace(directory / PENDING, directory / ACTIVATED)
            _sync(directory)
        _phase(directory, "activated")
        return actual

    return _safe(activate)


def resume_restored_schedules(directory, store_id, generation, *, confirm=False):
    """Explicit offline review of the CURRENT schedule ledger, never a resend.

    Stop the host first. Resolve orphan claims through normal runtime admission
    before review. A changed generation or retained claim refuses resumption.
    A failure after commit leaves the hold in place and requires fresh review.
    """
    _off_loop()
    directory = _path(directory)
    if confirm is not True:
        raise BackupError("content_restore_confirmation_required")

    def resume():
        if (directory / PENDING).exists():
            raise BackupError("content_restore_pending")
        _regular(directory / ACTIVATED)
        _regular(directory / RESTORE_HOLD)
        store = ScheduleStore(directory / DATABASES[3])

        def approve(value):
            if (
                type(store_id) is not str
                or type(generation) is not int
                or value["store_id"] != store_id
                or value["generation"] != generation
                or generation >= 2**63 - 1
                or any(entry["state"] == "claimed" for entry in value["entries"])
            ):
                raise ScheduleError("content_restore_changed")
            value["generation"] += 1

        try:
            store._run(approve, write=True)
        except ScheduleError as error:
            if error.code == "content_restore_changed":
                raise BackupError(error.code) from None
            raise
        _phase(directory, "schedule_review_committed")
        (directory / RESTORE_HOLD).unlink()
        _sync(directory)
        return store.snapshot()

    return _safe(resume)
