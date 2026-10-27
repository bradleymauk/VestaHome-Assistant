"""Explicit bounded adoption receipts, committed with the Library super-journal.

This participant is opt-in. It must share the Library's directory and coherent
backup/restore boundary. It never ages pending or committed original evidence.
"""

import os
import sqlite3
import stat
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import uuid4

from .domain.library import LibraryError
from .library_database import LOCK_TIMEOUT_SECONDS, LibraryStorageError, _off_loop
from .library_receipts import OperationToken

APPLICATION_ID = 0x56484144
FILENAME = "adoption-receipts.sqlite3"
MAX_OPERATIONS = 256
MAX_RECEIPT_BYTES = 8192
SCHEMA = (
    "CREATE TABLE state(singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
    "collection TEXT NOT NULL,sequence INTEGER NOT NULL CHECK(sequence>=0),"
    "generation INTEGER NOT NULL CHECK(generation>=0)) STRICT",
    "CREATE TABLE originals(sequence INTEGER PRIMARY KEY,nonce TEXT NOT NULL,"
    "fingerprint BLOB NOT NULL CHECK(length(fingerprint)=32),result BLOB "
    "CHECK(result IS NULL OR length(result)<=8192)) STRICT",
)
_CURRENT = ContextVar("vestahome_adoption_receipts", default=None)


def _fail():
    raise LibraryStorageError("adoption_receipts_unavailable")


class AdoptionReceiptStore:
    """Explicit initialization only; missing or malformed existing stores fail closed."""

    def __init__(self, path):
        self.path = Path(path)
        self.marker = self.path.with_suffix(".registered")
        if not self.path.is_absolute() or self.path.name != FILENAME:
            _fail()

    def _plain(self, path):
        for entry in (path, *path.parents):
            if entry.is_symlink() or (
                entry.exists()
                and getattr(entry.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                _fail()

    def initialize(self, collection, *, new_only=False):
        """Reserve a new participant or validate an existing one, never reset it."""
        from .domain.library import _identity

        _off_loop()
        if type(new_only) is not bool:
            _fail()
        _identity(collection)
        self._plain(self.path)
        self._plain(self.marker)
        try:
            if new_only and any(
                (self.path.with_name(self.path.name + suffix)).exists()
                or (self.path.with_name(self.path.name + suffix)).is_symlink()
                for suffix in ("-journal", "-wal", "-shm")
            ):
                _fail()
            if self.path.exists():
                if new_only:
                    _fail()
                if (
                    self.marker.stat().st_size != 21
                    or self.marker.read_bytes() != b"adoption-receipts-v1\n"
                ):
                    _fail()
                with closing(self._connect()) as connection:
                    self._validate(connection, "main")
                    if connection.execute("SELECT collection FROM state").fetchone() != (
                        collection,
                    ):
                        _fail()
                return
            if self.marker.exists():
                _fail()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("xb"):
                pass
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                connection.execute("PRAGMA journal_mode=DELETE")
                connection.execute("PRAGMA synchronous=EXTRA")
                connection.execute("BEGIN IMMEDIATE")
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.execute("INSERT INTO state VALUES(1,?,0,0)", (collection,))
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                connection.execute("COMMIT")
            with self.marker.open("xb") as marker:
                marker.write(b"adoption-receipts-v1\n")
                marker.flush()
                os.fsync(marker.fileno())
        except OSError, sqlite3.Error:
            _fail()

    def _connect(self):
        return sqlite3.connect(
            self.path.as_uri() + "?mode=rw",
            uri=True,
            autocommit=True,
            timeout=LOCK_TIMEOUT_SECONDS,
        )

    @staticmethod
    def _validate(connection, schema):
        if (
            connection.execute(f"PRAGMA {schema}.application_id").fetchone()[0] != APPLICATION_ID
            or connection.execute(f"PRAGMA {schema}.user_version").fetchone()[0] != 1
            or {
                row[0]
                for row in connection.execute(
                    f"SELECT CASE WHEN length(sql)<=65536 THEN sql END FROM {schema}.sqlite_schema LIMIT 3"
                )
            }
            != set(SCHEMA)
        ):
            _fail()

    @contextmanager
    def participating(self):
        """Bind just this synchronous worker's transaction, never a global default."""
        if _CURRENT.get() is not None:
            _fail()
        token = _CURRENT.set(self)
        try:
            yield
        finally:
            _CURRENT.reset(token)

    def attach(self, connection, *, write):
        _off_loop()
        self._plain(self.path)
        self._plain(self.marker)
        if (
            self.marker.stat().st_size != 21
            or self.marker.read_bytes() != b"adoption-receipts-v1\n"
        ):
            _fail()
        mode = "rw" if write else "ro"
        connection.execute(
            "ATTACH DATABASE ? AS adoption_metadata", (self.path.as_uri() + "?mode=" + mode,)
        )
        for _, schema, filename in connection.execute("PRAGMA database_list"):
            if not filename or Path(filename).resolve().parent != self.path.parent.resolve():
                _fail()
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0] != "delete":
                _fail()
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
        self._validate(connection, "adoption_metadata")


def prepare(connection, *, write):
    store = _CURRENT.get()
    if store is not None:
        store.attach(connection, write=write)


def check_scope(connection, collection, generation):
    row = connection.execute("SELECT collection,generation FROM adoption_metadata.state").fetchone()
    if row is None or row[0] != collection or row[1] > generation:
        _fail()


def reserve(connection, collection, fingerprint):
    sequence = connection.execute("SELECT sequence FROM adoption_metadata.state").fetchone()[0]
    count = connection.execute("SELECT count(*) FROM adoption_metadata.originals").fetchone()[0]
    if count != sequence or sequence >= MAX_OPERATIONS:
        raise LibraryError("adoption_receipts_full")
    sequence += 1
    nonce = str(uuid4())
    connection.execute("UPDATE adoption_metadata.state SET sequence=?", (sequence,))
    connection.execute(
        "INSERT INTO adoption_metadata.originals VALUES(?,?,?,NULL)",
        (sequence, nonce, fingerprint),
    )
    return OperationToken(collection, sequence, nonce)


def lookup(connection, token, fingerprint):
    row = connection.execute(
        "SELECT nonce,fingerprint,result FROM adoption_metadata.originals WHERE sequence=?",
        (token.sequence,),
    ).fetchone()
    if row is None or row[:2] != (token.nonce, fingerprint):
        raise LibraryError("operation_mismatch")
    return row[2]


def commit(connection, token, result, generation):
    if not 1 <= len(result) <= MAX_RECEIPT_BYTES:
        _fail()
    connection.execute(
        "UPDATE adoption_metadata.originals SET result=? WHERE sequence=? AND nonce=? AND result IS NULL",
        (result, token.sequence, token.nonce),
    )
    connection.execute("UPDATE adoption_metadata.state SET generation=?", (generation,))
