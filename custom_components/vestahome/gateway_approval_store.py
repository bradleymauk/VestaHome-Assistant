"""Explicit-path, off-loop private transactional approval metadata store.

No production path, credentials, automatic initialization, migration or repair.
SQLite's writer transaction serializes compare-and-save across store instances.
"""

import asyncio
import hashlib
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from .gateway_approvals import MAX_BYTES, ApprovalError, ApprovalState

APPLICATION_ID = 0x56484750
MAX_DATABASE_BYTES = 16 * 1024 * 1024


def _off_loop():
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise ApprovalError()


def _plain(path, *, directory=False):
    metadata = path.lstat()
    if getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not (
        stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    ):
        raise ApprovalError()
    return metadata


class ApprovalStore:
    """Only successful complete reads admit writes; failures require revalidation.

    First use reserves a new directory/file exclusively. A partial directory or
    missing formerly observed store fails closed, never becoming an empty grant
    registry. Files contain IDs/permissions, not token values, and remain private.
    """

    state_type = ApprovalState
    application_id = APPLICATION_ID
    schema_version = 1
    filename = "approvals.sqlite3"
    table_names = ("approvals",)

    def __init__(self, directory, origin, coordinator):
        self.directory = Path(directory)
        if not self.directory.is_absolute():
            raise ApprovalError()
        self.path = self.directory / self.filename
        self._initial = ApprovalState(origin, coordinator)
        self._observed = False
        self._loaded = None
        self._known = None

    def _exists(self):
        for parent in self.directory.parents:
            _plain(parent, directory=True)
        try:
            _plain(self.directory, directory=True)
        except FileNotFoundError:
            if self._observed:
                raise ApprovalError() from None
            return False
        self._observed = True
        if _plain(self.path).st_size > MAX_DATABASE_BYTES:
            raise ApprovalError()
        self._header()
        for suffix in ("-journal", "-wal", "-shm"):
            auxiliary = self.path.with_name(self.path.name + suffix)
            try:
                metadata = _plain(auxiliary)
                if suffix != "-journal" or metadata.st_size > MAX_DATABASE_BYTES:
                    raise ApprovalError()
            except FileNotFoundError:
                pass
        return True

    def _header(self):
        # Reject foreign/partial stores before a read-write SQLite open could
        # perform journal recovery. SQLite file-format header offsets, not SQL.
        descriptor = os.open(self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_DATABASE_BYTES:
                raise ApprovalError()
            header = stream.read(100)
        if (
            len(header) != 100
            or header[:16] != b"SQLite format 3\0"
            or int.from_bytes(header[60:64], "big") != self.schema_version
            or int.from_bytes(header[68:72], "big") != self.application_id
        ):
            raise ApprovalError()

    def _connect(self):
        connection = sqlite3.connect(
            self.path.as_uri() + "?mode=rw", uri=True, autocommit=True, timeout=0.25
        )
        try:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BYTES + 4096)
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=EXTRA")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ApprovalError()
            return connection
        except BaseException:
            connection.close()
            raise

    def _read(self, connection):
        if (
            connection.execute("PRAGMA application_id").fetchone() != (self.application_id,)
            or connection.execute("PRAGMA user_version").fetchone() != (self.schema_version,)
            or connection.execute("SELECT type, name FROM sqlite_master ORDER BY name").fetchall()
            != [("table", name) for name in self.table_names]
            or connection.execute("PRAGMA table_info(approvals)").fetchall()
            != [
                (0, "singleton", "INTEGER", 0, None, 1),
                (1, "document", "TEXT", 1, None, 0),
                (2, "digest", "TEXT", 1, None, 0),
            ]
            or connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]
        ):
            raise ApprovalError()
        records = connection.execute(
            "SELECT singleton, document, digest FROM approvals LIMIT 2"
        ).fetchall()
        if len(records) != 1 or records[0][0] != 1:
            raise ApprovalError()
        payload, digest = records[0][1:]
        if (
            type(payload) is not str
            or hashlib.sha256(payload.encode("utf-8")).hexdigest() != digest
        ):
            raise ApprovalError()
        state = self.state_type.decode(payload)
        self._validate_context(state)
        return state

    def _validate_context(self, state):
        if state.origin != self._initial.origin or state.coordinator != self._initial.coordinator:
            raise ApprovalError()

    def load(self):
        _off_loop()
        previous, self._loaded = self._known, None
        try:
            if not self._exists():
                state = self._initial
            else:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN")
                    state = self._read(connection)
                    connection.execute("COMMIT")
            if previous is not None and (
                state.revision < previous.revision
                or (state.revision == previous.revision and state != previous)
            ):
                raise ApprovalError()
            self._loaded = state
            self._known = state
            return state
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def save(self, expected, proposed, *, before_commit=None):
        _off_loop()
        if type(expected) is not self.state_type or type(proposed) is not self.state_type:
            raise ApprovalError()
        if (
            self._loaded != expected
            or proposed.origin != expected.origin
            or proposed.coordinator != expected.coordinator
            or proposed.revision != expected.revision + 1
        ):
            raise ApprovalError()
        payload = proposed.encode()
        self._loaded = None
        try:
            fresh = not self._exists()
            if fresh:
                self.directory.mkdir(mode=0o700)
                self._observed = True
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                if fresh:
                    self._initialize(connection)
                if self._read(connection) != expected:
                    raise ApprovalError()
                self._write_transaction(connection, payload, expected, proposed)
                if before_commit is not None:
                    before_commit()
                self._commit(connection)
            self._loaded = proposed
            self._known = proposed
            return proposed
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def _write_transaction(self, connection, payload, _expected, _proposed):
        self._write(connection, payload)

    def _write(self, connection, payload):
        connection.execute(
            "UPDATE approvals SET document=?, digest=? WHERE singleton=1",
            (payload, hashlib.sha256(payload.encode("utf-8")).hexdigest()),
        )

    def _initialize(self, connection):
        connection.execute(f"PRAGMA application_id={self.application_id}")
        connection.execute(f"PRAGMA user_version={self.schema_version}")
        connection.execute(
            "CREATE TABLE approvals(singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
            "document TEXT NOT NULL,digest TEXT NOT NULL)"
        )
        payload = self._initial.encode()
        connection.execute(
            "INSERT INTO approvals VALUES(1,?,?)",
            (payload, hashlib.sha256(payload.encode("utf-8")).hexdigest()),
        )

    def _commit(self, connection):
        # Kept as a narrow fault/crash seam. Failure after COMMIT is unconfirmed;
        # callers must reload rather than assuming rollback or replaying approval.
        connection.execute("COMMIT")
