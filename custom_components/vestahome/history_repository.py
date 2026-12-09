"""Explicit-path operational History candidate; no HA registration or Library migration."""

import asyncio
import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .domain.history import (
    HISTORY_LIMIT,
    NOTE_HISTORY_TARGET,
    HistoryError,
    HistoryRecord,
    HistorySummary,
    identity,
)
from .domain.message import decode_board_frame
from .domain.publication import PublishStatus
from .domain.publication_content import decode, encode

APPLICATION_ID = 0x56484853
SCHEMA_VERSION = 3
SCHEMA_V1 = (
    "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0)) STRICT",
    "CREATE TABLE entries (sequence INTEGER PRIMARY KEY CHECK(sequence>0), "
    "id TEXT NOT NULL UNIQUE, target_id TEXT NOT NULL CHECK(length(target_id)<=64), "
    "target_name TEXT NOT NULL CHECK(length(CAST(target_name AS BLOB))<=320), "
    "source TEXT NOT NULL CHECK(source IN ('physical','playground')), "
    "published_utc TEXT NOT NULL CHECK(length(published_utc)<=40), "
    "payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=8192)) STRICT",
)
SCHEMA_V2 = (
    "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0), "
    "content_hash TEXT NOT NULL CHECK(length(content_hash)=64)) STRICT",
    SCHEMA_V1[1],
    "CREATE TABLE deletions (operation_id TEXT PRIMARY KEY NOT NULL, "
    "expected_revision INTEGER NOT NULL CHECK(expected_revision>=0), "
    "result_revision INTEGER NOT NULL UNIQUE CHECK(result_revision=expected_revision+1), "
    "fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64), "
    "deleted_count INTEGER NOT NULL CHECK(deleted_count BETWEEN 1 AND 30)) STRICT",
)
SCHEMA = (
    SCHEMA_V2[0],
    SCHEMA_V1[1].replace("'physical','playground'", "'physical','playground','observed'"),
    SCHEMA_V2[2],
)
NOTE_SCHEMA = (
    "CREATE TABLE note_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "payload TEXT NOT NULL CHECK(length(payload)<=524288), "
    "payload_hash TEXT NOT NULL CHECK(length(payload_hash)=64)) STRICT",
    "CREATE TABLE note_publishers (id TEXT PRIMARY KEY, actor TEXT NOT NULL) STRICT",
)
NOTE_HISTORY_VERSIONS = (5, 6)
HISTORY_VERSIONS = (1, 2, 3, 4, *NOTE_HISTORY_VERSIONS)
ACTOR_COLUMN = (
    ", actor TEXT CHECK(actor IS NULL OR ("
    f"target_id IS '{NOTE_HISTORY_TARGET}' AND length(CAST(actor AS BLOB)) BETWEEN 1 AND 128))"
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
# Only the explicit canonical physical Note envelope marks a typed History row.
PHYSICAL_NOTE_PREFIX = '{"version":1,"kind":"board","product":"Note","frame":'


def _physical_note_ids(connection):
    return tuple(
        row[0]
        for row in connection.execute(
            "SELECT id FROM entries WHERE substr(payload,1,?)=? ORDER BY id",
            (len(PHYSICAL_NOTE_PREFIX), PHYSICAL_NOTE_PREFIX),
        )
    )


def typed_history_entries(legacy):
    return legacy.removesuffix(") STRICT") + ACTOR_COLUMN + ") STRICT"


def note_history_authors(connection, version):
    if version == 6:
        return list(
            connection.execute("SELECT id,actor FROM entries WHERE actor IS NOT NULL ORDER BY id")
        )
    if version == 5:
        return list(connection.execute("SELECT id,actor FROM note_publishers ORDER BY id"))
    return []


def insert_history_entry(connection, state, values, actor=None):
    """Insert a captured History record or an unattributed imported record."""
    if state.schema_version == 6:
        connection.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?)", (*values, actor))
    else:
        connection.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?)", values)


@dataclass(frozen=True, slots=True, repr=False)
class HistoryState:
    store_id: str
    revision: int
    schema_version: int = SCHEMA_VERSION
    content_hash: str | None = None


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    ).hexdigest()


def _hex(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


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

    def __init__(self, path, *, attribution=None):
        self._path = Path(path)
        self._attribution = attribution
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
                connection.execute(
                    "INSERT INTO state VALUES(1,?,0,?)", (str(uuid4()), _digest([0, [], []]))
                )
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                connection.execute("COMMIT")
            state = self.validate_startup()
            from .refresh_changes import changed

            changed(self, "history")
            return state
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    @staticmethod
    def _state(connection):
        if connection.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,):
            raise HistoryError("invalid_history_store")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version not in HISTORY_VERSIONS:
            raise HistoryError("unsupported_history_schema")
        actual = dict(
            connection.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL")
        )
        from .owned_merge_history import schema as import_schema

        imported = import_schema(SCHEMA)
        schema = {
            1: SCHEMA_V1,
            2: SCHEMA_V2,
            3: SCHEMA,
            4: imported,
            5: (*imported, *NOTE_SCHEMA),
            6: (imported[0], typed_history_entries(imported[1]), *imported[2:], NOTE_SCHEMA[0]),
        }[version]
        names = (
            "state",
            "entries",
            "deletions",
            "owned_merge_sources",
            "owned_merge_origins",
            "owned_merge_operations",
            "note_state",
            "note_publishers",
        )
        expected_schema = dict(zip(names, schema, strict=False))
        if actual != expected_schema:
            raise HistoryError("invalid_history_store")
        rows = connection.execute(
            "SELECT CASE WHEN length(store_id)=36 THEN store_id END,revision"
            + (",CASE WHEN length(content_hash)=64 THEN content_hash END" if version >= 2 else "")
            + " FROM state LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or type(rows[0][1]) is not int or not 0 <= rows[0][1] < 2**63:
            raise HistoryError("invalid_history_store")
        try:
            content_hash = rows[0][2] if version >= 2 else None
            if version >= 2 and not _hex(content_hash):
                raise HistoryError("invalid_history_store")
            return HistoryState(identity(rows[0][0]), rows[0][1], version, content_hash)
        except HistoryError:
            raise HistoryError("invalid_history_store") from None

    @staticmethod
    def _summaries(connection, state):
        rows = connection.execute(
            f"SELECT {METADATA} FROM entries ORDER BY sequence DESC LIMIT {HISTORY_LIMIT + 1}"
        ).fetchall()
        try:
            if state.schema_version == 1:
                expected = list(range(state.revision, max(0, state.revision - HISTORY_LIMIT), -1))
                if [row[0] for row in rows] != expected:
                    raise HistoryError("invalid_history_store")
            else:
                receipts = HistoryRepository._receipts(connection, state.revision)
                if (
                    len(rows) > HISTORY_LIMIT
                    or any(
                        type(row[0]) is not int or not 0 < row[0] <= state.revision for row in rows
                    )
                    or _digest(
                        HistoryRepository._hash_input(
                            connection, state, state.revision, rows, receipts
                        )
                    )
                    != state.content_hash
                ):
                    raise HistoryError("invalid_history_store")
            if state.schema_version < 3 and any(row[4] == "observed" for row in rows):
                raise HistoryError("invalid_history_store")
            notes = set(_physical_note_ids(connection)) if state.schema_version >= 5 else set()
            summaries = tuple(
                HistorySummary(*row[1:], product="Note" if row[1] in notes else "Flagship")
                for row in rows
            )
            if state.schema_version >= 4:
                from .owned_merge_history import capture_key

                summaries = tuple(
                    sorted(
                        summaries,
                        key=lambda row: (capture_key(row.published_utc), row.identity),
                        reverse=True,
                    )
                )
            return summaries
        except HistoryError, TypeError:
            raise HistoryError("invalid_history_store") from None

    @staticmethod
    def _receipts(connection, revision):
        rows = connection.execute(
            "SELECT CASE WHEN length(operation_id)=36 THEN operation_id END,"
            "expected_revision,result_revision,"
            "CASE WHEN length(fingerprint)=64 THEN fingerprint END,deleted_count "
            "FROM deletions ORDER BY result_revision DESC LIMIT 31"
        ).fetchall()
        if len(rows) > HISTORY_LIMIT:
            raise HistoryError("invalid_history_store")
        for operation, expected, result, fingerprint, count in rows:
            identity(operation)
            if (
                type(expected) is not int
                or type(result) is not int
                or not 0 <= expected < result <= revision
                or result != expected + 1
                or not _hex(fingerprint)
                or type(count) is not int
                or not 1 <= count <= HISTORY_LIMIT
            ):
                raise HistoryError("invalid_history_store")
        return rows

    @staticmethod
    def _hash_input(connection, state, revision, rows, receipts):
        data = [revision, rows, receipts]
        if state.schema_version >= 4:
            from .owned_merge_history import metadata

            data.append(metadata(connection))
        if state.schema_version >= 5:
            data.extend(
                (
                    list(connection.execute("SELECT payload_hash FROM note_state")),
                    note_history_authors(connection, state.schema_version),
                )
            )
        if state.schema_version >= 5 and (physical_notes := _physical_note_ids(connection)):
            data.append(physical_notes)
        return data

    @staticmethod
    def _advance(connection, state, revision):
        if state.schema_version == 1:
            connection.execute("UPDATE state SET revision=? WHERE singleton=1", (revision,))
            return HistoryState(state.store_id, revision, 1)
        if state.schema_version == 5:
            connection.execute(
                "DELETE FROM note_publishers WHERE id NOT IN (SELECT id FROM entries)"
            )
        rows = connection.execute(
            f"SELECT {METADATA} FROM entries ORDER BY sequence DESC LIMIT 31"
        ).fetchall()
        content_hash = _digest(
            HistoryRepository._hash_input(
                connection, state, revision, rows, HistoryRepository._receipts(connection, revision)
            )
        )
        connection.execute(
            "UPDATE state SET revision=?,content_hash=? WHERE singleton=1", (revision, content_hash)
        )
        return HistoryState(state.store_id, revision, state.schema_version, content_hash)

    @staticmethod
    def _record(connection, state, record_id):
        has_actor = state.schema_version == 6
        row = connection.execute(
            f"SELECT {METADATA},{PAYLOAD},"
            + ("actor" if has_actor else "NULL")
            + " FROM entries WHERE id=? LIMIT 1",
            (record_id,),
        ).fetchone()
        if row is None:
            raise HistoryError("history_missing")
        try:
            payload = row[-2]
            physical_note = type(payload) is str and payload.startswith(PHYSICAL_NOTE_PREFIX)
            summary = HistorySummary(*row[1:-2], product="Note" if physical_note else "Flagship")
            note = summary.target_id == NOTE_HISTORY_TARGET
            actor = row[-1]
            if note and not has_actor:
                publisher = connection.execute(
                    "SELECT actor FROM note_publishers WHERE id=?", (record_id,)
                ).fetchone()
                actor = publisher[0] if publisher else None
            return HistoryRecord(
                summary,
                decode(json.loads(payload))
                if physical_note
                else decode_board_frame("Note" if note else "Flagship", payload),
                actor,
            )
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
                self._record(connection, state, summary.identity)
            if state.schema_version >= 5:
                from .note_history_store import read_note_state

                read_note_state(connection, state)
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
        if int.from_bytes(header[60:64], "big") not in HISTORY_VERSIONS:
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

    def _run(
        self, operation, *, write=False, prepare=None, before_commit=None, refresh_scope="history"
    ):
        _off_loop()
        if not self._admitted:
            raise HistoryError("history_not_admitted")
        try:
            with closing(self._connect(readonly=not write)) as connection:
                from . import attribution_store

                if prepare is not None:
                    prepare(connection)
                if write:
                    attribution_store.prepare(connection, self._attribution)
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                state = self._state(connection)
                if state.store_id != self._store_id:
                    raise HistoryError("history_store_changed")
                summaries = self._summaries(connection, state)
                # A list returns the exact rows just admitted in this transaction,
                # rather than repeating metadata, receipt and hash verification.
                result = (state, summaries) if operation is None else operation(connection, state)
                if write:
                    if self._state(connection).revision != state.revision:
                        attribution_store.commit(connection, state.store_id)
                    self._before_commit(connection)
                    if before_commit is not None:
                        before_commit()
                connection.execute("COMMIT")
                if write:
                    from .refresh_changes import changed

                    scope = refresh_scope() if callable(refresh_scope) else refresh_scope
                    if scope:
                        changed(self, *(scope if isinstance(scope, tuple) else (scope,)))
                    self._after_commit()
                return result
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    def list_metadata(self):
        """At most thirty newest-first summaries; list SQL never selects a payload."""
        return self._run(None)

    def get(self, record_id, expected_revision):
        """Read one compatible captured board only in its displayed generation."""
        identity(record_id)

        def read(connection, state):
            if type(expected_revision) is not int or expected_revision != state.revision:
                raise HistoryError("stale_history")
            return self._record(connection, state, record_id)

        return self._run(read)

    def append(self, record, status, expected_revision):
        """Internal confirmed-publication admission, never a browser write command.

        Retrying a retained capture is idempotent only with the same original
        expected revision and exact record. Evicted/unknown stale captures fail
        closed; never replay a physical send to repair History.
        """
        if (
            type(record) is not HistoryRecord
            or record.summary.source not in {"physical", "playground"}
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

    def observe(self, record, expected_revision):
        """Internal successful-read capture, separate from acknowledged publication."""
        if type(record) is not HistoryRecord or record.summary.source != "observed":
            raise HistoryError("invalid_history_observation")
        if type(expected_revision) is not int or expected_revision < 0:
            raise HistoryError("invalid_history_observation")
        return self._run(
            lambda connection, state: self._append_record(
                connection, state, record, expected_revision
            ),
            write=True,
        )

    def _append_record(self, connection, state, record, expected_revision):
        """Transaction-local write shared with the atomic virtual publisher."""
        from .attribution_store import retire_history_records

        note = record.summary.target_id == NOTE_HISTORY_TARGET
        if (note or record.summary.product == "Note") and state.schema_version < 5:
            raise HistoryError("history_upgrade_required")
        if record.summary.source == "observed" and state.schema_version < 3:
            raise HistoryError("history_upgrade_required")
        record_id = record.summary.identity
        existing = connection.execute(
            "SELECT sequence FROM entries WHERE id=?", (record_id,)
        ).fetchone()
        if existing is not None:
            if (
                existing[0] != expected_revision + 1
                or self._record(connection, state, record_id) != record
            ):
                raise HistoryError("history_identity_reused")
            return state
        if expected_revision != state.revision:
            raise HistoryError("stale_history")
        if record.summary.source == "observed":
            previous = connection.execute(
                "SELECT id,source FROM entries WHERE target_id=? ORDER BY sequence DESC LIMIT 1",
                (record.summary.target_id,),
            ).fetchone()
            if (
                previous is not None
                and previous[1] == "physical"
                and self._record(connection, state, previous[0]).message == record.message
            ):
                return state
        if state.revision == 2**63 - 1:
            raise HistoryError("history_exhausted")
        revision = state.revision + 1
        summary = record.summary
        # An old store may have an orphaned display stamp for this newly admitted ID.
        retire_history_records(connection, state.store_id, (record_id,))
        insert_history_entry(
            connection,
            state,
            (
                revision,
                record_id,
                summary.target_id,
                summary.target_name,
                summary.source,
                summary.published_utc,
                json.dumps(encode(record.message), separators=(",", ":"))
                if summary.product == "Note"
                else record.message.to_json(),
            ),
            record.actor_id if note else None,
        )
        if state.schema_version == 5 and note and record.actor_id is not None:
            connection.execute(
                "INSERT INTO note_publishers VALUES(?,?)", (record_id, record.actor_id)
            )
        if state.schema_version >= 4:
            from .owned_merge_history import capture_key

            rows = connection.execute("SELECT id,published_utc FROM entries").fetchall()
            keep = {
                row[0]
                for row in sorted(
                    rows, key=lambda row: (capture_key(row[1]), row[0]), reverse=True
                )[:30]
            }
            removed = tuple(row[0] for row in rows if row[0] not in keep)
        else:
            removed = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT id FROM entries ORDER BY sequence DESC LIMIT -1 OFFSET 30"
                )
            )
        self._remove_entries(connection, state.store_id, removed)
        return self._advance(connection, state, revision)

    @staticmethod
    def _remove_entries(connection, store_id, identities):
        from .attribution_store import retire_history_records

        connection.executemany("DELETE FROM entries WHERE id=?", ((value,) for value in identities))
        retire_history_records(connection, store_id, identities)

    def upgrade(self, store_id, expected_revision, *, before_commit=None):
        """Explicit atomic upgrade; preserve identities, content and deletion receipts."""
        identity(store_id)

        def change(connection, state):
            if store_id != state.store_id:
                raise HistoryError("history_store_changed")
            if state.schema_version >= SCHEMA_VERSION:
                return state
            if type(expected_revision) is not int or expected_revision != state.revision:
                raise HistoryError("stale_history")
            if state.revision == 2**63 - 1:
                raise HistoryError("history_exhausted")
            for summary in self._summaries(connection, state):
                self._record(connection, state, summary.identity)
            connection.execute("ALTER TABLE entries RENAME TO old_entries")
            connection.execute(SCHEMA[1])
            connection.execute("INSERT INTO entries SELECT * FROM old_entries")
            connection.execute("DROP TABLE old_entries")
            connection.execute("DROP TABLE state")
            connection.execute(SCHEMA[0])
            if state.schema_version == 1:
                connection.execute(SCHEMA[2])
            connection.execute(
                "INSERT INTO state VALUES(1,?,?,?)", (state.store_id, state.revision, "0" * 64)
            )
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            return self._advance(
                connection, HistoryState(state.store_id, state.revision), state.revision + 1
            )

        return self._run(change, write=True, before_commit=before_commit)

    def delete(
        self,
        store_id,
        expected_revision,
        operation_id,
        identities,
        *,
        original_only=False,
        before_commit=None,
    ):
        """Delete an exact reviewed set, retaining thirty content-free retry receipts.

        A lost reply may reconcile only the same frozen request. A receipt never
        authorizes repeating a new deletion against a later generation.
        """
        try:
            identity(store_id)
            identity(operation_id)
            if (
                type(expected_revision) is not int
                or not 0 <= expected_revision < 2**63
                or type(identities) is not tuple
                or not 1 <= len(identities) <= HISTORY_LIMIT
                or len(set(identities)) != len(identities)
            ):
                raise ValueError()
            for value in identities:
                identity(value)
        except ValueError, TypeError:
            raise HistoryError("invalid_history_request") from None
        fingerprint = _digest([store_id, expected_revision, sorted(identities)])

        def change(connection, state):
            if store_id != state.store_id:
                raise HistoryError("history_store_changed")
            if state.schema_version < 2:
                raise HistoryError("history_upgrade_required")
            previous = connection.execute(
                "SELECT fingerprint,result_revision,deleted_count FROM deletions WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if previous is not None:
                if previous[0] != fingerprint:
                    raise HistoryError("history_operation_reused")
                return state, previous[1], previous[2]
            if original_only:
                raise HistoryError("history_original_missing")
            if expected_revision != state.revision:
                raise HistoryError("stale_history")
            if state.revision == 2**63 - 1:
                raise HistoryError("history_exhausted")
            available = {summary.identity for summary in self._summaries(connection, state)}
            if not set(identities) <= available:
                raise HistoryError("history_missing")
            self._remove_entries(connection, store_id, identities)
            connection.execute(
                "INSERT INTO deletions VALUES(?,?,?,?,?)",
                (operation_id, expected_revision, state.revision + 1, fingerprint, len(identities)),
            )
            connection.execute(
                "DELETE FROM deletions WHERE result_revision NOT IN (SELECT result_revision FROM deletions ORDER BY result_revision DESC LIMIT 30)"
            )
            updated = self._advance(connection, state, state.revision + 1)
            return updated, updated.revision, len(identities)

        return self._run(change, write=not original_only, before_commit=before_commit)

    def _before_commit(self, _connection):
        """Private test seam; no runtime callback or side effect."""

    def _after_commit(self):
        """Private lost-acknowledgement seam; never repeats a publish."""
