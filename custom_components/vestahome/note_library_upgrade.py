"""Sealed preparation and exact cutover of a connected Library and its role binding."""

import hashlib
import os
import stat
from contextlib import closing, contextmanager
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import connected_role_backup, content_backup
from .connected_library_product_upgrade import copy_product_candidate
from .connected_library_schema import (
    OPERATION_PRODUCT_VERSION,
    PRODUCT_SCHEMA_VERSION,
    SCHEMA_VERSION,
)
from .library_database import LibraryDatabase, _off_loop
from .library_installation import InstallationRepository, packaged_catalog

DATABASE = "library.sqlite3"
ROLES = (connected_role_backup.FILENAME, connected_role_backup.MARKER)
MEMBERS = (DATABASE, *ROLES)
MANIFEST = "note-library-upgrade.json"
LOCK = ".note-library-maintenance.lock"


def _error(code="note_library_upgrade_changed"):
    return content_backup.BackupError(code)


def _directory(value):
    path = content_backup._path(value)
    if not path.is_dir() or ".." in path.parts:
        raise _error("invalid_note_library_upgrade_path")
    return path


@contextmanager
def _maintenance(directory):
    # Kernel ownership releases when the operator process exits. Keep the empty
    # file in place so two processes cannot take locks against different inodes.
    path = content_backup._path(directory / LOCK)
    if path.exists():
        content_backup._regular(path)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise _error("invalid_note_library_upgrade_path")
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise _error("note_library_maintenance_busy") from None
        yield
    finally:
        os.close(descriptor)


def _stamps(directory):
    if (directory / content_backup.PENDING).exists() or (
        directory / content_backup.PENDING
    ).is_symlink():
        raise _error("content_restore_pending")
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = directory / (DATABASE + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise _error("note_library_journal_present")
    stamps = {}
    for name in MEMBERS:
        path = directory / name
        content_backup._regular(path)
        stamps[name] = content_backup._stamp(path)
    return stamps


def _capture(directory, check):
    before = _stamps(directory)
    repository = InstallationRepository(directory / DATABASE)
    version = LibraryDatabase(directory / DATABASE).header_version()
    if version not in (SCHEMA_VERSION, PRODUCT_SCHEMA_VERSION, OPERATION_PRODUCT_VERSION):
        raise _error("unsupported_library_schema")
    state = repository.validate_startup()
    connected_role_backup.snapshot(directory)
    files = {name: content_backup._digest(directory / name, check) for name in MEMBERS}
    if _stamps(directory) != before:
        raise _error()
    return {
        "schema_version": version,
        "collection_id": state.collection_id,
        "generation": state.generation,
        "files": files,
    }, before


def _copy(source, destination, check, *, retain_permissions=None):
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as output, source.open("rb") as original:
        while chunk := original.read(1024 * 1024):
            check()
            output.write(chunk)
        output.flush()
        if retain_permissions is not None and os.name != "nt":
            incoming = os.fstat(descriptor)
            if (incoming.st_uid, incoming.st_gid) != (
                retain_permissions.st_uid,
                retain_permissions.st_gid,
            ):
                os.fchown(descriptor, retain_permissions.st_uid, retain_permissions.st_gid)
            os.fchmod(descriptor, stat.S_IMODE(retain_permissions.st_mode))
        os.fsync(descriptor)


def _check_copy(original, candidate, check, *, operation_product):
    # Both schemas have already passed their exact semantic validators. Compare
    # existing logical rows in key order, independent of SQLite page layout.
    def tables(connection):
        return {
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }

    def rows(connection, name):
        escaped = '"' + name.replace('"', '""') + '"'
        columns = connection.execute(f"PRAGMA table_info({escaped})").fetchall()
        order = sorted((row[5], row[0] + 1) for row in columns if row[5])
        positions = [column for _, column in order] or [row[0] + 1 for row in columns]
        return connection.execute(
            f"SELECT * FROM {escaped} ORDER BY " + ",".join(map(str, positions))
        )

    with (
        closing(LibraryDatabase(original / DATABASE)._connect(readonly=True)) as before,
        closing(LibraryDatabase(candidate / DATABASE)._connect(readonly=True)) as after,
    ):
        before.execute("BEGIN")
        after.execute("BEGIN")
        names = tables(before)
        note_table = "note_library_operations"
        if operation_product:
            names.remove(note_table)
            valid_tables = tables(after) == names
        else:
            valid_tables = (
                tables(after) == names | {note_table}
                and next(rows(after, note_table), None) is None
            )
        if not valid_tables:
            raise _error("invalid_note_library_upgrade_plan")
        for name in sorted(names):
            original_rows = rows(before, name)
            if operation_product and name == "connected_operations":
                original_rows = before.execute(
                    "SELECT o.*, CASE WHEN n.sequence IS NULL THEN 'Flagship' ELSE 'Note' END "
                    "FROM connected_operations o LEFT JOIN note_library_operations n "
                    "ON n.sequence=o.sequence ORDER BY o.sequence"
                )
            for left, right in zip_longest(original_rows, rows(after, name)):
                check()
                if name == "collection" and right is not None:
                    right = (*right[:2], right[2] - 1, *right[3:])
                if left != right:
                    raise _error("invalid_note_library_upgrade_plan")


def _plan(original, candidate):
    if (
        (original["schema_version"], candidate["schema_version"])
        not in (
            (SCHEMA_VERSION, PRODUCT_SCHEMA_VERSION),
            (PRODUCT_SCHEMA_VERSION, OPERATION_PRODUCT_VERSION),
        )
        or original["collection_id"] != candidate["collection_id"]
        or original["generation"] + 1 != candidate["generation"]
        or any(original["files"][name] != candidate["files"][name] for name in ROLES)
    ):
        raise _error("invalid_note_library_upgrade_plan")
    return {"version": 1, "original": original, "candidate": candidate}


def _seal(plan):
    return content_backup._encode(plan)


def sealed_plan_id(workspace):
    """Identify a prepared plan; cutover still verifies both sealed copies."""
    manifest = content_backup._path(workspace / MANIFEST)
    return hashlib.sha256(content_backup._small(manifest, 8192)).hexdigest()


def _result(message, snapshot, seal):
    return {
        "result": message,
        "schema_version": snapshot["schema_version"],
        "collection_id": snapshot["collection_id"],
        "generation": str(snapshot["generation"]),
        "plan_id": hashlib.sha256(seal).hexdigest(),
    }


def _phase(_name):
    """Private interruption seam; no operator code runs inside cutover."""


def stage(source, workspace, *, timeout=30):
    """Seal exact rollback and upgrade copies, each with the same role files."""
    _off_loop()
    check = content_backup._budget(timeout)

    def prepare():
        directory = _directory(source)
        target = content_backup._path(workspace)
        if (
            directory == target
            or directory in target.parents
            or not target.parent.is_dir()
            or ".." in target.parts
        ):
            raise _error("invalid_note_library_upgrade_path")
        with _maintenance(directory):
            original, _ = _capture(directory, check)
            if original["schema_version"] not in (SCHEMA_VERSION, PRODUCT_SCHEMA_VERSION):
                raise _error("unsupported_library_schema")
            if original["generation"] >= 2**63 - 1:
                raise _error("note_library_generation_exhausted")
            target.mkdir(mode=0o700)
            before, after = target / "original", target / "candidate"
            before.mkdir(mode=0o700)
            after.mkdir(mode=0o700)
            for name in MEMBERS:
                _copy(directory / name, before / name, check)
                if name in ROLES:
                    _copy(before / name, after / name, check)
            copied, _ = _capture(before, check)
            if copied != original:
                raise _error()
            operation_product = original["schema_version"] == PRODUCT_SCHEMA_VERSION
            copy_product_candidate(
                before / DATABASE,
                after / DATABASE,
                packaged_catalog(),
                operation_product=operation_product,
            )
            candidate, _ = _capture(after, check)
            plan = _plan(original, candidate)
            _check_copy(before, after, check, operation_product=operation_product)
            if _capture(directory, check)[0] != original:
                raise _error()
            _phase("stage_before_seal")
            for path in (before, after, target, target.parent):
                content_backup._sync(path)
            seal = _seal(plan)
            content_backup._write(target / MANIFEST, seal)
            content_backup._sync(target)
            return _result("note_library_upgrade_staged", candidate, seal)

    return content_backup._safe(prepare)


def cutover(source, workspace, plan_id, *, rollback=False, confirm=False, timeout=30):
    """Atomically replace only the DB while holding the exact role binding."""
    _off_loop()
    if confirm is not True:
        raise _error("note_library_upgrade_confirmation_required")
    check = content_backup._budget(timeout)

    def change():
        directory, target = _directory(source), _directory(workspace)
        if directory == target or directory in target.parents or target in directory.parents:
            raise _error("invalid_note_library_upgrade_path")
        before, after = _directory(target / "original"), _directory(target / "candidate")
        sealed = content_backup._small(target / MANIFEST, 8192)
        if hashlib.sha256(sealed).hexdigest() != plan_id:
            raise _error("invalid_note_library_upgrade_plan")
        with _maintenance(directory):
            original, _ = _capture(before, check)
            candidate, _ = _capture(after, check)
            if _seal(_plan(original, candidate)) != sealed:
                raise _error("invalid_note_library_upgrade_plan")
            expected, replacement = (candidate, original) if rollback else (original, candidate)
            current, stamps = _capture(directory, check)
            if current == replacement:
                return _result("note_library_cutover_already_applied", current, sealed)
            if current != expected:
                raise _error()
            _swap(directory, before if rollback else after, replacement, stamps, check)
            state = "note_library_rolled_back" if rollback else "note_library_upgraded"
            return _result(state, replacement, sealed)

    return content_backup._safe(change)


def _swap(directory, replacement, expected, stamps, check):
    # Verify the same-volume temporary file before replacing the only live path.
    # Its role files are verification inputs only. The live roles never move.
    with TemporaryDirectory(prefix=".note-cutover-", dir=directory) as staging:
        staged = Path(staging)
        for name in MEMBERS:
            _copy(
                replacement / name,
                staged / name,
                check,
                retain_permissions=(directory / name).stat() if name == DATABASE else None,
            )
        if _capture(staged, check)[0] != expected:
            raise _error("invalid_note_library_upgrade_plan")
        _phase("cutover_before_replace")
        check()
        if _stamps(directory) != stamps:
            raise _error()
        os.replace(staged / DATABASE, directory / DATABASE)
        content_backup._sync(directory)
        _phase("cutover_after_replace")
