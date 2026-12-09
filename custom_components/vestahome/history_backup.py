"""Explicit verified Library/registered-History bundles, never an automatic restore."""

import hashlib
import json
import os
import sqlite3
import stat
import time
from contextlib import closing
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from . import library_playground
from .domain.history import HistoryError
from .history_installation import REGISTRATION_PREFIX, HistoryInstallation
from .history_repository import HistoryState, _off_loop
from .library_catalog_repository import CatalogRepository
from .library_database import LibraryMetadata
from .library_installation import InstallationRepository
from .library_playground import PlaygroundSnapshot
from .library_repository import SqliteLibrary
from .library_validation import validate

FILES = ("library.sqlite3", "history.sqlite3", "history.sqlite3.registered")
COMPLETE = "complete.json"


@dataclass(frozen=True, slots=True, repr=False)
class BackupSnapshot:
    """Private immutable copy receipt, without paths or a printable message."""

    library: LibraryMetadata
    history: HistoryState
    current: PlaygroundSnapshot


def _directory(value):
    if not isinstance(value, (str, Path)):
        raise HistoryError("invalid_history_backup_path")
    path = Path(value)
    if not path.is_absolute() or str(path).startswith("\\\\"):
        raise HistoryError("invalid_history_backup_path")
    return path


def _write(path, content):
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def _seal(directory):
    digests = {}
    for name in FILES:
        path = directory / name
        if not stat.S_ISREG(path.lstat().st_mode):
            raise HistoryError("invalid_history_backup")
        with path.open("rb") as source:
            digests[name] = hashlib.file_digest(source, "sha256").hexdigest()
    return json.dumps(
        {"version": 1, "files": digests}, sort_keys=True, separators=(",", ":")
    ).encode("ascii")


def _admit_copies(directory):
    library = InstallationRepository(directory / FILES[0])
    metadata = library.validate_startup()
    history = HistoryInstallation(directory / FILES[1])
    state = history.validate_startup()
    return BackupSnapshot(metadata, state, library.get_playground())


def validate_backup(directory):
    """Read/fully admit a complete private bundle; never installs or replaces it."""
    _off_loop()
    directory = _directory(directory)
    try:
        if not stat.S_ISDIR(directory.lstat().st_mode):
            raise HistoryError("invalid_history_backup")
        if {path.name for path in islice(directory.iterdir(), 5)} != {*FILES, COMPLETE}:
            raise HistoryError("history_backup_incomplete")
        complete = directory / COMPLETE
        if not stat.S_ISREG(complete.lstat().st_mode):
            raise HistoryError("invalid_history_backup")
        with complete.open("rb") as source:
            supplied = source.read(513)
        if supplied != _seal(directory):
            raise HistoryError("history_backup_incomplete")
        result = _admit_copies(directory)
        if supplied != _seal(directory):
            raise HistoryError("history_backup_incomplete")
        return result
    except sqlite3.Error, OSError:
        raise HistoryError("history_backup_unavailable") from None


def _copied(_directory, _name):
    """Private interruption/concurrency seam after one completed native copy."""


def backup(history, library, destination, *, timeout=30):
    """Hold both DELETE-mode snapshots through two native copies and validation.

    The shared worker owns this call. Read locks exclude a virtual commit between
    copies, including external writers. Busy/conflicting writers fail boundedly.
    Partial outputs are preserved, never cleaned up or reported as complete.
    """
    _off_loop()
    if (
        type(history) is not HistoryInstallation
        or type(library) not in (SqliteLibrary, CatalogRepository)
        or type(timeout) is not int
        or not 1 <= timeout <= 60
    ):
        raise HistoryError("invalid_history_backup")
    destination = _directory(destination)
    deadline = time.monotonic() + timeout

    def budget(*_args):
        if time.monotonic() >= deadline:
            raise HistoryError("history_backup_incomplete")

    def library_snapshot(records):
        if type(library) is CatalogRepository:
            records = records.records
        connection = records.connection
        if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise HistoryError("unsafe_history_backup_journal")
        metadata = (
            validate(records, catalog_text=library.text)
            if type(library) is CatalogRepository
            else validate(records)
        )
        current = library_playground.read(records)

        def history_snapshot(source, state):
            if source.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise HistoryError("unsafe_history_backup_journal")
            store = history.repository
            for summary in store._summaries(source, state):
                store._record(source, state, summary.identity)
            expected = BackupSnapshot(metadata, state, current)
            budget()
            try:
                destination.mkdir(mode=0o700)
            except FileExistsError:
                raise HistoryError("history_backup_exists") from None
            for name, original in ((FILES[0], connection), (FILES[1], source)):
                target = destination / name
                _write(target, b"")
                with closing(
                    sqlite3.connect(
                        target.as_uri() + "?mode=rw", uri=True, autocommit=True, timeout=0.25
                    )
                ) as copied:
                    copied.execute("PRAGMA synchronous=EXTRA")
                    copied.execute("PRAGMA trusted_schema=OFF")
                    original.backup(copied, pages=64, progress=budget, sleep=0.01)
                _copied(destination, name)
                budget()
            _write(
                destination / FILES[2], REGISTRATION_PREFIX + state.store_id.encode("ascii") + b"\n"
            )
            if _admit_copies(destination) != expected:
                raise HistoryError("history_backup_incomplete")
            budget()
            _write(destination / COMPLETE, _seal(destination))
            if validate_backup(destination) != expected:
                raise HistoryError("history_backup_incomplete")
            return expected

        return history.repository._run(history_snapshot)

    try:
        history.validate_startup()
        library.validate_startup()
        # These nested read transactions retain both source snapshots until the
        # bundle is verified. Reject WAL: independent WAL snapshots are not the
        # cross-file publication boundary implemented by this product.
        if type(library) is CatalogRepository:
            return library._transaction(library_snapshot)
        return library._transaction(library_snapshot, write=False)
    except FileExistsError:
        raise HistoryError("history_backup_exists") from None
    except sqlite3.Error, OSError:
        raise HistoryError("history_backup_unavailable") from None
