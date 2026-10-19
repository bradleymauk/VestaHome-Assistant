"""Explicit-path operational History candidate; no HA registration or Library migration."""

import asyncio
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .domain.history import HISTORY_LIMIT, HistoryError, HistoryRecord, HistorySummary, identity
from .domain.message import LogicalMessage
from .domain.publication import PublishStatus

APPLICATION_ID = 0x56484853
SCHEMA_VERSION = 1
SCHEMA = (
    "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0)) STRICT",
    "CREATE TABLE entries (sequence INTEGER PRIMARY KEY CHECK(sequence>0), "
    "id TEXT NOT NULL UNIQUE, target_id TEXT NOT NULL CHECK(length(target_id)<=64), "
    "target_name TEXT NOT NULL CHECK(length(CAST(target_name AS BLOB))<=320), "
    "source TEXT NOT NULL CHECK(source IN ('physical','playground')), "
    "published_utc TEXT NOT NULL CHECK(length(published_utc)<=40), "
    "payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=8192)) STRICT",
)
METADATA = "sequence," + ",".join(
    f"CASE WHEN length(CAST({column} AS BLOB))<={limit} THEN {column} END"
    for column, limit in (
        ("id", 36),
        ("target_id", 64),
        ("target_name", 320),
        ("source", 10),
        ("published_utc", 40),
    )
)
PAYLOAD = "CASE WHEN length(CAST(payload AS BLOB))<=8192 THEN payload END"


@dataclass(frozen=True, slots=True, repr=False)
class HistoryState:
    store_id: str
    revision: int


def _off_loop():
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise HistoryError("blocking_history_call")


class HistoryRepository:
    """One synchronous worker-owned store with bounded, generation-fenced reads.

    The host must explicitly create/admit this candidate before use and serialize
    worker admission. No runtime path, installation, publish hook or online backup
    is added here. Each call closes its own same-thread connection.
    """

    def __init__(self, path):
        self._path = Path(path)
        self._admitted = False
        self._store_id = None
        if not self._path.is_absolute() or str(self._path).startswith("\\\\"):
            raise HistoryError("invalid_history_path")

    def _connect(self, *, readonly):
        connection = sqlite3.connect(
            self._path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),
            uri=True,
            autocommit=True,
            timeout=0.25,
        )
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            if not readonly:
                connection.execute("PRAGMA synchronous=EXTRA")
            return connection
        except BaseException:
            connection.close()
            raise

    def create(self):
        """Reserve a new private file only; never reset or extend an existing file."""
        _off_loop()
        try:
            descriptor = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            with closing(self._connect(readonly=False)) as connection:
                connection.execute("PRAGMA journal_mode=DELETE")
                connection.execute("BEGIN IMMEDIATE")
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.execute("INSERT INTO state VALUES(1,?,0)", (str(uuid4()),))
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                connection.execute("COMMIT")
            return self.validate_startup()
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    @staticmethod
    def _state(connection):
        if connection.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,):
            raise HistoryError("invalid_history_store")
        if connection.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,):
            raise HistoryError("unsupported_history_schema")
        actual = dict(
            connection.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL")
        )
        if actual != {"state": SCHEMA[0], "entries": SCHEMA[1]}:
            raise HistoryError("invalid_history_store")
        rows = connection.execute(
            "SELECT CASE WHEN length(store_id)=36 THEN store_id END,revision FROM state LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or type(rows[0][1]) is not int or not 0 <= rows[0][1] < 2**63:
            raise HistoryError("invalid_history_store")
        try:
            return HistoryState(identity(rows[0][0]), rows[0][1])
        except HistoryError:
            raise HistoryError("invalid_history_store") from None

    @staticmethod
    def _summaries(connection, state):
        rows = connection.execute(
            f"SELECT {METADATA} FROM entries ORDER BY sequence DESC LIMIT {HISTORY_LIMIT + 1}"
        ).fetchall()
        expected = list(range(state.revision, max(0, state.revision - HISTORY_LIMIT), -1))
        if [row[0] for row in rows] != expected:
            raise HistoryError("invalid_history_store")
        try:
            return tuple(HistorySummary(*row[1:]) for row in rows)
        except HistoryError, TypeError:
            raise HistoryError("invalid_history_store") from None

    @staticmethod
    def _record(connection, record_id):
        row = connection.execute(
            f"SELECT {METADATA},{PAYLOAD} FROM entries WHERE id=? LIMIT 1",
            (record_id,),
        ).fetchone()
        if row is None:
            raise HistoryError("history_missing")
        try:
            return HistoryRecord(HistorySummary(*row[1:-1]), LogicalMessage.from_json(row[-1]))
        except ValueError, TypeError, RecursionError:
            raise HistoryError("invalid_history_store") from None

    def _startup(self, *, recover=False):
        with closing(self._connect(readonly=not recover)) as connection:
            connection.execute("BEGIN")
            state = self._state(connection)
            if recover:
                # The first read has let SQLite perform native rollback. All
                # subsequent semantic admission remains strictly read-only.
                connection.execute("PRAGMA query_only=ON")
            if connection.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                raise HistoryError("invalid_history_store")
            for summary in self._summaries(connection, state):
                self._record(connection, summary.identity)
            connection.execute("COMMIT")
            return state

    def _admit_recovery(self):
        # Match the Library owner's narrow SQLITE_READONLY_ROLLBACK policy.
        # Header checks authorize native rollback, never semantic admission.
        if not stat.S_ISREG(self._path.lstat().st_mode):
            raise HistoryError("invalid_history_store")
        with self._path.open("rb") as source:
            header = source.read(100)
        if (
            len(header) != 100
            or header[:16] != b"SQLite format 3\x00"
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID
        ):
            raise HistoryError("invalid_history_store")
        if int.from_bytes(header[60:64], "big") != SCHEMA_VERSION:
            raise HistoryError("unsupported_history_schema")

    def validate_startup(self):
        """Admit read-only, except guarded SQLite-owned hot-journal rollback."""
        _off_loop()
        self._admitted = False
        try:
            try:
                state = self._startup()
            except sqlite3.Error as error:
                if getattr(error, "sqlite_errorcode", None) != sqlite3.SQLITE_READONLY_ROLLBACK:
                    raise
                self._admit_recovery()
                state = self._startup(recover=True)
            self._admitted = True
            self._store_id = state.store_id
            return state
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    def _run(self, operation, *, write=False, prepare=None):
        _off_loop()
        if not self._admitted:
            raise HistoryError("history_not_admitted")
        try:
            with closing(self._connect(readonly=not write)) as connection:
                if prepare is not None:
                    prepare(connection)
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                state = self._state(connection)
                if state.store_id != self._store_id:
                    raise HistoryError("history_store_changed")
                self._summaries(connection, state)
                result = operation(connection, state)
                if write:
                    self._before_commit(connection)
                connection.execute("COMMIT")
                if write:
                    self._after_commit()
                return result
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    def list_metadata(self):
        """At most thirty newest-first summaries; list SQL never selects a payload."""
        return self._run(lambda connection, state: (state, self._summaries(connection, state)))

    def get(self, record_id, expected_revision):
        """Read one compatible captured board only in its displayed generation."""
        identity(record_id)

        def read(connection, state):
            if type(expected_revision) is not int or expected_revision != state.revision:
                raise HistoryError("stale_history")
            return self._record(connection, record_id)

        return self._run(read)

    def append(self, record, status, expected_revision):
        """Internal confirmed-publication admission, never a browser write command.

        Retrying a retained capture is idempotent only with the same original
        expected revision and exact record. Evicted/unknown stale captures fail
        closed; never replay a physical send to repair History.
        """
        if (
            type(record) is not HistoryRecord
            or type(status) is not PublishStatus
            or status != PublishStatus.ACKNOWLEDGED
            or type(expected_revision) is not int
            or expected_revision < 0
        ):
            raise HistoryError("unconfirmed_history")

        return self._run(
            lambda connection, state: self._append_record(
                connection, state, record, expected_revision
            ),
            write=True,
        )

    def _append_record(self, connection, state, record, expected_revision):
        """Transaction-local write shared with the atomic virtual publisher."""
        record_id = record.summary.identity
        existing = connection.execute(
            "SELECT sequence FROM entries WHERE id=?", (record_id,)
        ).fetchone()
        if existing is not None:
            if (
                existing[0] != expected_revision + 1
                or self._record(connection, record_id) != record
            ):
                raise HistoryError("history_identity_reused")
            return state
        if expected_revision != state.revision:
            raise HistoryError("stale_history")
        if state.revision == 2**63 - 1:
            raise HistoryError("history_exhausted")
        revision = state.revision + 1
        summary = record.summary
        connection.execute(
            "INSERT INTO entries VALUES(?,?,?,?,?,?,?)",
            (
                revision,
                record_id,
                summary.target_id,
                summary.target_name,
                summary.source,
                summary.published_utc,
                record.message.to_json(),
            ),
        )
        connection.execute("DELETE FROM entries WHERE sequence<=?", (revision - HISTORY_LIMIT,))
        connection.execute("UPDATE state SET revision=? WHERE singleton=1", (revision,))
        return HistoryState(state.store_id, revision)

    def _before_commit(self, _connection):
        """Private test seam; no runtime callback or side effect."""

    def _after_commit(self):
        """Private lost-acknowledgement seam; never repeats a publish."""
