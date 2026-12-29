"""SQLite connection/backup boundary; no implicit runtime registration or path.

Every operation owns and closes its connection on the calling worker thread.
The async Library owner must serialize admission and drain workers;
this synchronous boundary deliberately refuses to run on an active event loop.
"""

import asyncio
import math
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from .domain._library_names import SAVED_CATEGORY_ID

APPLICATION_ID = 0x56484C42
LOCK_TIMEOUT_SECONDS = 0.25
BACKUP_TIMEOUT_SECONDS = 30


class LibraryStorageError(ValueError):
    """Safe failure code, without a path, SQL, name or private payload."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True, repr=False)
class LibraryMetadata:
    """Local collection identity and committed generation, not a sync revision."""

    collection_id: str
    generation: int
    operation_sequence: int = 0


def _off_loop():
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise LibraryStorageError("blocking_library_call")


def _identity(value):
    try:
        valid = type(value) is str and str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        valid = False
    if not valid:
        raise LibraryStorageError("invalid_library_store")
    return value


def _reserve(path):
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)


class LibraryDatabase:
    """Own SQLite connections, exclusive creation and verified copies.

    Callers supply the exact schema and semantic validator. Admission never
    resets, migrates or silently replaces a missing or foreign database.
    """

    def __init__(self, path):
        self._path = Path(path)
        if not self._path.is_absolute():
            raise LibraryStorageError("invalid_library_path")

    def _connect(self, *, readonly):
        # URI mode prevents an accidentally missing existing store being created.
        connection = sqlite3.connect(
            self._path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),
            uri=True,
            autocommit=True,
            timeout=LOCK_TIMEOUT_SECONDS,
        )
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            if not readonly:
                connection.execute("PRAGMA synchronous=EXTRA")
            return connection
        except BaseException:
            connection.close()
            raise

    @staticmethod
    def _integrity(connection):
        from .setup_work import validation_section

        with validation_section("integrity"):
            if (
                connection.execute("PRAGMA quick_check(1)").fetchone() != ("ok",)
                or connection.execute("PRAGMA foreign_key_check").fetchone() is not None
            ):
                raise LibraryStorageError("invalid_library_store")

    @staticmethod
    def _metadata(connection, *, integrity=True, expected_version):
        if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise LibraryStorageError("invalid_library_store")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != expected_version:
            raise LibraryStorageError("unsupported_library_schema")
        if integrity:
            LibraryDatabase._integrity(connection)
        rows = connection.execute(
            "SELECT c.collection_id,c.generation,c.category_count,c.operation_sequence,"
            "s.name,s.revision,s.position FROM collection c LEFT JOIN categories s "
            "ON s.id=? AND s.active=1 LIMIT 2",
            (SAVED_CATEGORY_ID,),
        ).fetchall()
        if len(rows) != 1 or type(rows[0][1]) is not int or rows[0][1] < 0:
            raise LibraryStorageError("invalid_library_store")
        saved = rows[0][4:]
        if type(rows[0][2]) is not int or rows[0][2] < 1 or saved != ("Saved", 1, rows[0][2] - 1):
            raise LibraryStorageError("invalid_library_store")
        if (
            integrity
            and connection.execute("SELECT count(*) FROM categories WHERE active=1").fetchone()[0]
            != rows[0][2]
        ):
            raise LibraryStorageError("invalid_library_store")
        return LibraryMetadata(_identity(rows[0][0]), rows[0][1], rows[0][3])

    def _admit_journal_recovery(self, *, expected_version):
        """Internal format guard shared by explicitly selected private owners."""
        if self.header_version() != expected_version:
            raise LibraryStorageError("unsupported_library_schema")

    def header_version(self):
        """Read a bounded existing header for selection, never semantic admission."""
        _off_loop()
        try:
            with self._path.open("rb") as source:
                header = source.read(100)
        except OSError:
            raise LibraryStorageError("library_unavailable") from None
        if (
            len(header) != 100
            or header[:16] != b"SQLite format 3\x00"
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID
        ):
            raise LibraryStorageError("invalid_library_store")
        return int.from_bytes(header[60:64], "big")

    def _create(self, initialize, validator, *, new_id=uuid4):
        """Exclusive creation shared by explicit owners; no upgrade or fallback."""
        _off_loop()
        identity = _identity(str(new_id()))
        try:
            _reserve(self._path)
        except FileExistsError:
            raise LibraryStorageError("library_already_exists") from None
        except OSError:
            raise LibraryStorageError("library_unavailable") from None
        try:
            with closing(self._connect(readonly=False)) as connection:
                if connection.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                    raise LibraryStorageError("library_unavailable")
                connection.execute("BEGIN IMMEDIATE")
                try:
                    initialize(connection, identity)
                    metadata = validator(connection)
                    connection.execute("COMMIT")
                    return metadata
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None

    def _backup(self, destination, *, timeout, expected_version, validator=None):
        """Internal native-copy boundary; optional semantic admission owns a snapshot."""
        _off_loop()
        if type(timeout) not in (float, int) or not 0 < timeout <= 60 or not math.isfinite(timeout):
            raise LibraryStorageError("invalid_backup_timeout")
        target = LibraryDatabase(destination)
        try:
            with closing(self._connect(readonly=True)) as source:
                if validator is not None:
                    source.execute("BEGIN")
                    metadata = validator(source)
                else:
                    metadata = self._metadata(source, expected_version=expected_version)
                try:
                    _reserve(target._path)
                except FileExistsError:
                    raise LibraryStorageError("backup_already_exists") from None
                with closing(target._connect(readonly=False)) as copied:
                    deadline = time.monotonic() + timeout

                    def progress(_status, _remaining, _total):
                        if time.monotonic() >= deadline:
                            raise LibraryStorageError("backup_incomplete")

                    source.backup(copied, pages=64, progress=progress, sleep=0.01)
                    if validator is not None:
                        copied.execute("PRAGMA query_only=ON")
                        copied.execute("BEGIN")
                        verified = validator(copied)
                        if verified != metadata:
                            raise LibraryStorageError("backup_incomplete")
                        return verified
                    return self._metadata(copied, expected_version=expected_version)
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None
