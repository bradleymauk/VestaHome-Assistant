"""Isolated SQLite ownership/backup candidate; not wired into Home Assistant.

Every operation owns and closes its connection on the calling worker thread.
The eventual async Library owner must serialize admission and drain workers;
this synchronous boundary deliberately refuses to run on an active event loop.
"""

import asyncio
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from .domain._library_names import SAVED_CATEGORY_ID

APPLICATION_ID = 0x56484C42
SCHEMA_VERSION = 1
LOCK_TIMEOUT_SECONDS = 0.25
BACKUP_TIMEOUT_SECONDS = 2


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
    """Explicit temporary-store candidate, with no default production path.

    Missing/empty/foreign/corrupt stores never become a successful empty Library.
    Schema one currently contains collection/category ownership only; saved-item
    transactions, receipts, paging, migration and HA ownership are later gates.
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
    def _metadata(connection):
        if connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise LibraryStorageError("invalid_library_store")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise LibraryStorageError("unsupported_library_schema")
        if connection.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
            raise LibraryStorageError("invalid_library_store")
        rows = connection.execute(
            "SELECT collection_id, generation FROM collection LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or type(rows[0][1]) is not int or rows[0][1] < 0:
            raise LibraryStorageError("invalid_library_store")
        saved = connection.execute(
            "SELECT name, revision, position FROM categories WHERE id=?", (SAVED_CATEGORY_ID,)
        ).fetchone()
        if saved != ("Saved", 1, 0):
            raise LibraryStorageError("invalid_library_store")
        return LibraryMetadata(_identity(rows[0][0]), rows[0][1])

    def inspect(self):
        """Validate an existing store read-only; never initialize or repair it."""
        _off_loop()
        try:
            with closing(self._connect(readonly=True)) as connection:
                connection.execute("BEGIN")
                return self._metadata(connection)
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None

    def create(self, *, new_id=uuid4):
        """Create only at an explicitly missing path; never replace existing bytes.

        Parent-directory creation is the future integration owner's responsibility.
        Failed initialization leaves its newly reserved file for explicit recovery;
        no automatic deletion/reset or fallback can conceal a partial first use.
        """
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
                    connection.execute(
                        "CREATE TABLE collection (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
                        "collection_id TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=0)) STRICT"
                    )
                    connection.execute(
                        "CREATE TABLE categories (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                        "revision INTEGER NOT NULL CHECK(revision>0), "
                        "position INTEGER NOT NULL UNIQUE CHECK(position>=0)) STRICT"
                    )
                    connection.execute("INSERT INTO collection VALUES (1, ?, 0)", (identity,))
                    connection.execute(
                        "INSERT INTO categories VALUES (?, 'Saved', 1, 0)", (SAVED_CATEGORY_ID,)
                    )
                    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                    metadata = self._metadata(connection)
                    connection.execute("COMMIT")
                    return metadata
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None

    def backup(self, destination):
        """Create/verify a coherent private backup without overwriting a target.

        A failed destination is preserved but never reported as verified. This is
        not HA backup inclusion, a schema migration or a restore/reset operation.
        """
        _off_loop()
        target = LibraryDatabase(destination)
        try:
            with closing(self._connect(readonly=True)) as source:
                self._metadata(source)
                try:
                    _reserve(target._path)
                except FileExistsError:
                    raise LibraryStorageError("backup_already_exists") from None
                with closing(target._connect(readonly=False)) as copied:
                    deadline = time.monotonic() + BACKUP_TIMEOUT_SECONDS

                    def progress(_status, _remaining, _total):
                        if time.monotonic() >= deadline:
                            raise LibraryStorageError("backup_incomplete")

                    source.backup(copied, pages=64, progress=progress, sleep=0.01)
                    return self._metadata(copied)
        except sqlite3.Error, OSError:
            raise LibraryStorageError("library_unavailable") from None
