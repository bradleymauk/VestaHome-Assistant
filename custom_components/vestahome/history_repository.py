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
TYPED_HISTORY_VERSION = 17
ACTOR_COLUMN = (
    ", actor TEXT CHECK(actor IS NULL OR ("
    f"target_id IS '{NOTE_HISTORY_TARGET}' AND length(CAST(actor AS BLOB)) BETWEEN 1 AND 128))"
)
SCHEMA = (
    "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0), "
    "content_hash TEXT NOT NULL CHECK(length(content_hash)=64)) STRICT",
    "CREATE TABLE entries (sequence INTEGER PRIMARY KEY CHECK(sequence>0), "
    "id TEXT NOT NULL UNIQUE, target_id TEXT CHECK(target_id IS NULL OR length(target_id)<=64), "
    "target_name TEXT NOT NULL CHECK(length(CAST(target_name AS BLOB))<=320), "
    "source TEXT NOT NULL CHECK(source IN ('physical','playground','observed','unknown')), "
    "published_utc TEXT NOT NULL CHECK(length(published_utc)<=40), "
    "payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=8192)" + ACTOR_COLUMN + ") STRICT",
    "CREATE TABLE deletions (operation_id TEXT PRIMARY KEY NOT NULL, "
    "expected_revision INTEGER NOT NULL CHECK(expected_revision>=0), "
    "result_revision INTEGER NOT NULL UNIQUE CHECK(result_revision=expected_revision+1), "
    "fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64), "
    "deleted_count INTEGER NOT NULL CHECK(deleted_count BETWEEN 1 AND 30)) STRICT",
)
VIRTUAL_BOARD_SCHEMA = (
    "CREATE TABLE virtual_board_current (product TEXT PRIMARY KEY NOT NULL "
    "CHECK(product IN ('Flagship','Note')), frame TEXT NOT NULL CHECK(length(CAST(frame AS BLOB))<=8192), "
    "frame_hash TEXT NOT NULL CHECK(length(frame_hash)=64), revision INTEGER, published_utc TEXT, "
    "CHECK((product='Note' AND revision IS NULL AND published_utc IS NULL) OR "
    "(product='Flagship' AND revision IS NOT NULL AND revision>0 AND published_utc IS NOT NULL "
    "AND length(published_utc)<=40))) STRICT",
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
# Imported and physical Note frames share the canonical typed envelope.
NOTE_FRAME_PREFIX = '{"version":1,"kind":"board","product":"Note","frame":'


ENTRY_COLUMNS = f"{METADATA},actor,substr(payload,1,?)=?"
NOTE_MARKER = (len(NOTE_FRAME_PREFIX), NOTE_FRAME_PREFIX)


def _entry_metadata(connection):
    return connection.execute(
        f"SELECT {ENTRY_COLUMNS} FROM entries ORDER BY sequence DESC LIMIT {HISTORY_LIMIT + 1}",
        NOTE_MARKER,
    ).fetchall()


def _summary(row):
    return HistorySummary(*row[1:-2], product="Note" if row[-1] else "Flagship")


def typed_history_schema():
    from . import rotation_delivery_feed, rotation_history_savers, rotation_run_records
    from .board_settings_store import SCHEMA as SETTINGS_OBJECTS
    from .owned_merge_schema import STATEMENTS
    from .publication_activity import SCHEMA as ACTIVITY_SCHEMA
    from .publication_originals import SCHEMA as ORIGINALS_SCHEMA
    from .schedule_schema import SCHEMA_OBJECTS as SCHEDULE_OBJECTS

    return (
        *SCHEMA,
        *STATEMENTS,
        *VIRTUAL_BOARD_SCHEMA,
        ACTIVITY_SCHEMA,
        ORIGINALS_SCHEMA,
        *SCHEDULE_OBJECTS.values(),
        *SETTINGS_OBJECTS.values(),
        *rotation_run_records.schema_statements(),
        rotation_history_savers.STATEMENT,
        rotation_delivery_feed.STATEMENT,
    )


def insert_history_entry(connection, values, actor=None):
    """Insert a captured History record or an unattributed imported record."""
    connection.execute("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?)", (*values, actor))


@dataclass(frozen=True, slots=True, repr=False)
class HistoryState:
    store_id: str
    revision: int
    schema_version: int = TYPED_HISTORY_VERSION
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
            connection.execute("PRAGMA foreign_keys=ON")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise HistoryError("invalid_history_store")
            if not readonly:
                connection.execute("PRAGMA synchronous=EXTRA")
            return connection
        except BaseException:
            connection.close()
            raise

    def create(self):
        """Reserve a new private file only; never reset or extend an existing file."""
        _off_loop()
        from .rotation_delivery_feed import seed

        try:
            descriptor = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            with closing(self._connect(readonly=False)) as connection:
                connection.execute("PRAGMA journal_mode=DELETE")
                connection.execute("BEGIN IMMEDIATE")
                for statement in typed_history_schema():
                    connection.execute(statement)
                seed(connection)
                connection.execute("INSERT INTO preferences VALUES(1,0,NULL,0)")
                store_id = str(uuid4())
                connection.execute("INSERT INTO state VALUES(1,?,0,?)", (store_id, "0" * 64))
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={TYPED_HISTORY_VERSION}")
                self._advance(connection, HistoryState(store_id, 0), 0)
                connection.execute("COMMIT")
            state = self.validate_startup()
            from .refresh_changes import changed

            changed(self, "history")
            return state
        except sqlite3.Error, OSError:
            raise HistoryError("history_unavailable") from None

    @staticmethod
    def _check_schema_version(version):
        if version != TYPED_HISTORY_VERSION:
            raise HistoryError("unsupported_history_schema")

    def _state(self, connection, *, schema="main"):
        from .board_settings_store import SCHEMA as SETTINGS_OBJECTS
        from .rotation_run_records import SCHEMA_NAMES
        from .schedule_schema import SCHEMA_OBJECTS as SCHEDULE_OBJECTS

        if connection.execute(f"PRAGMA {schema}.application_id").fetchone() != (APPLICATION_ID,):
            raise HistoryError("invalid_history_store")
        version = connection.execute(f"PRAGMA {schema}.user_version").fetchone()[0]
        self._check_schema_version(version)
        actual = dict(
            connection.execute(
                f"SELECT name,sql FROM {schema}.sqlite_schema WHERE sql IS NOT NULL"  # noqa: S608 -- internal schema alias
            )
        )
        names = (
            "state",
            "entries",
            "deletions",
            "owned_merge_sources",
            "owned_merge_origins",
            "owned_merge_operations",
            "virtual_board_current",
            "publication_activity",
            "publication_originals",
            *SCHEDULE_OBJECTS,
            *SETTINGS_OBJECTS,
            *SCHEMA_NAMES,
            "rotation_history_savers",
            "rotation_delivery_feed",
        )
        expected_schema = dict(zip(names, typed_history_schema(), strict=True))
        if actual != expected_schema:
            raise HistoryError("invalid_history_store")
        rows = connection.execute(
            f"SELECT CASE WHEN length(store_id)=36 THEN store_id END,revision,"  # noqa: S608 -- internal schema alias
            f"CASE WHEN length(content_hash)=64 THEN content_hash END FROM {schema}.state LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or type(rows[0][1]) is not int or not 0 <= rows[0][1] < 2**63:
            raise HistoryError("invalid_history_store")
        try:
            content_hash = rows[0][2]
            if not _hex(content_hash):
                raise HistoryError("invalid_history_store")
            return HistoryState(identity(rows[0][0]), rows[0][1], version, content_hash)
        except HistoryError:
            raise HistoryError("invalid_history_store") from None

    @staticmethod
    def _summaries(connection, state):
        from .owned_merge_history import capture_key, captured_details, metadata

        rows = _entry_metadata(connection)
        try:
            receipts = HistoryRepository._receipts(connection, state.revision)
            merge = metadata(connection)
            if (
                len(rows) > HISTORY_LIMIT
                or any(type(row[0]) is not int or not 0 < row[0] <= state.revision for row in rows)
                or _digest(
                    HistoryRepository._hash_input(connection, state.revision, rows, receipts, merge)
                )
                != state.content_hash
            ):
                raise HistoryError("invalid_history_store")
            actors = {row[1]: row[-2] for row in rows if row[-2] is not None}
            summaries = captured_details(merge, tuple(map(_summary, rows)), actors)
            return tuple(
                sorted(
                    summaries,
                    key=lambda row: (capture_key(row.published_utc), row.identity),
                    reverse=True,
                )
            ), actors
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
    def _hash_input(connection, revision, rows, receipts, merge):
        # Preserve the on-disk digest order while sharing one bounded read with the list.
        data = [
            revision,
            [row[:-2] for row in rows],
            receipts,
            merge,
            list(
                connection.execute(
                    "SELECT product,frame_hash,revision,published_utc "
                    "FROM virtual_board_current ORDER BY product"
                )
            ),
            sorted((row[1], row[-2]) for row in rows if row[-2] is not None),
        ]
        if typed_notes := sorted(row[1] for row in rows if row[-1]):
            data.append(typed_notes)
        return data

    @staticmethod
    def _advance(connection, state, revision):
        from .owned_merge_history import metadata

        rows = _entry_metadata(connection)
        content_hash = _digest(
            HistoryRepository._hash_input(
                connection,
                revision,
                rows,
                HistoryRepository._receipts(connection, revision),
                metadata(connection),
            )
        )
        connection.execute(
            "UPDATE state SET revision=?,content_hash=? WHERE singleton=1", (revision, content_hash)
        )
        return HistoryState(state.store_id, revision, state.schema_version, content_hash)

    @staticmethod
    def _record(connection, record_id, summary=None):
        row = connection.execute(
            f"SELECT {ENTRY_COLUMNS},{PAYLOAD} FROM entries WHERE id=? LIMIT 1",
            (*NOTE_MARKER, record_id),
        ).fetchone()
        if row is None:
            raise HistoryError("history_missing")
        try:
            actor, typed_note, payload = row[-3:]
            summary = summary or _summary(row[:-1])
            note = summary.target_id == NOTE_HISTORY_TARGET
            return HistoryRecord(
                summary,
                decode(json.loads(payload))
                if typed_note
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
            summaries, _ = self._summaries(connection, state)
            for summary in summaries:
                self._record(connection, summary.identity, summary)
            from .virtual_board_current import read_flagship, read_frame

            read_frame(connection, "Note")
            read_flagship(connection, state)
            self._validate_rotation(connection)
            connection.execute("COMMIT")
            return state

    @staticmethod
    def _validate_rotation(connection):
        from time import monotonic
        from types import SimpleNamespace

        from . import rotation_delivery_feed, rotation_history_savers, rotation_run_records
        from .domain.rotation_json import identity as rotation_identity

        deadline = monotonic() + 30

        def check():
            if monotonic() >= deadline:
                raise HistoryError("invalid_history_store")

        try:
            registration = connection.execute(
                "SELECT collection_id FROM rotation_execution_registration LIMIT 2"
            ).fetchall()
            if registration:
                rotation_identity(registration[0][0])
                if len(registration) != 1:
                    raise HistoryError("invalid_history_store")
            elif connection.execute(
                "SELECT EXISTS(SELECT 1 FROM rotation_runs) "
                "OR EXISTS(SELECT 1 FROM rotation_run_originals) "
                "OR EXISTS(SELECT 1 FROM rotation_history_hidden) "
                "OR EXISTS(SELECT 1 FROM rotation_history_deletions) "
                "OR EXISTS(SELECT 1 FROM rotation_delivery_feed WHERE sequence>0)"
            ).fetchone() != (0,):
                raise HistoryError("invalid_history_store")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise HistoryError("invalid_history_store")
            rotation_run_records.validate(
                SimpleNamespace(connection=connection, rotation_schema="main"), check
            )
            rotation_history_savers.validate(connection, check)
            rotation_delivery_feed.validate(connection)
        except ValueError, TypeError:
            raise HistoryError("invalid_history_store") from None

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
        self._check_schema_version(int.from_bytes(header[60:64], "big"))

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
        self,
        operation,
        *,
        write=False,
        include_entries=False,
        prepare=None,
        before_commit=None,
        refresh_scope="history",
        publication_captures=(),
        publication_attribution=None,
        original_only=False,
        _retried=False,
    ):
        _off_loop()
        if not self._admitted:
            raise HistoryError("history_not_admitted")
        try:
            with closing(self._connect(readonly=not write)) as connection:
                from . import attribution_store

                # A receipt-only transaction admits the same store and exact
                # row while leaving visible History revision and observers alone.
                if prepare is not None:
                    prepare(connection)
                attribution = publication_attribution or self._attribution
                # Virtual Note embeds its publisher in History. Physical boards
                # retain that evidence in attribution for either board product.
                attributed_captures = tuple(
                    record
                    for record in publication_captures
                    if record.actor_id is not None
                    and (
                        record.summary.target_id != NOTE_HISTORY_TARGET or record.saver is not None
                    )
                )
                if write and not original_only:
                    attribution_store.prepare(
                        connection, attribution, ensure=bool(attributed_captures)
                    )
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                state = self._state(connection)
                if state.store_id != self._store_id:
                    raise HistoryError("history_store_changed")
                entries = () if original_only else self._summaries(connection, state)
                result = operation(connection, state, *(entries if include_entries else ()))
                if write and not original_only:
                    if self._state(connection).revision != state.revision:
                        attribution_store.commit(connection, state.store_id)
                        for capture in attributed_captures:
                            from .attribution_requests import history

                            history(
                                lambda: attribution_store.commit(connection, state.store_id),
                                attribution,
                                capture,
                            )
                    self._before_commit(connection)
                if write and before_commit is not None:
                    before_commit()
                connection.execute("COMMIT")
                if write and not original_only:
                    from .refresh_changes import changed

                    scope = refresh_scope() if callable(refresh_scope) else refresh_scope
                    if scope:
                        changed(self, *(scope if isinstance(scope, tuple) else (scope,)))
                    self._after_commit()
                return result
        except sqlite3.Error as error:
            if (
                not write
                and not _retried
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                try:
                    self._admit_recovery()
                    if self._startup(recover=True).store_id != self._store_id:
                        raise HistoryError("history_store_changed")
                except sqlite3.Error, OSError:
                    raise HistoryError("history_unavailable") from None
                return self._run(
                    operation,
                    prepare=prepare,
                    include_entries=include_entries,
                    original_only=original_only,
                    _retried=True,
                )
            raise HistoryError("history_unavailable") from None
        except OSError:
            raise HistoryError("history_unavailable") from None

    def read_projection(self, point=None, *, visible_only=False):
        """Read verified summaries, retained authors and an optional exact frame together."""
        from .rotation_mixed_history import visible_boards

        def read(connection, state, summaries, actors):
            # Mixed History checks these keys in its own registered retention transaction.
            if visible_only:
                boards = ((s.identity, s) for s in summaries)
                summaries = tuple(row for _, row in visible_boards(connection, boards))
            if point is None:
                return state, summaries, actors
            record_id, revision, store_id = point
            identity(record_id)
            if (
                type(revision) is not int
                or revision != state.revision
                or store_id is not None
                and store_id != state.store_id
            ):
                raise HistoryError("stale_history")
            row = next((s for s in summaries if s.identity == record_id), None)
            if row is None:
                raise HistoryError("history_missing")
            return state, self._record(connection, record_id, row), actors

        return self._run(read, include_entries=True)

    def list_metadata(self):
        """At most thirty newest-first summaries; list SQL never selects a payload."""
        state, summaries, _ = self.read_projection()
        return state, summaries

    def get(self, record_id, expected_revision):
        """Read one compatible captured board only in its displayed generation."""
        return self.read_projection((record_id, expected_revision, None))[1]

    def append(
        self,
        record,
        status,
        expected_revision=None,
        *,
        original=None,
        attribution=None,
        schedule=None,
        activity=(),
    ):
        """Internal confirmed-publication admission, never a browser write command.

        A fresh physical ACK has no reviewed History revision. Settlement assigns
        its sequence after taking the writer lock. Reconciliation of a retained
        capture still requires its exact record and original expected revision.
        """
        if (
            type(record) is not HistoryRecord
            or record.summary.source not in {"physical", "playground"}
            or type(status) is not PublishStatus
            or status != PublishStatus.ACKNOWLEDGED
            or (expected_revision is None and record.summary.source != "physical")
            or (
                expected_revision is not None
                and (type(expected_revision) is not int or expected_revision < 0)
            )
        ):
            raise HistoryError("unconfirmed_history")

        from .history_publication import settle_publication

        return settle_publication(
            self,
            captures=(record,),
            expected_history_revision=expected_revision,
            original=original,
            attribution=attribution,
            schedule=schedule,
            activity=activity,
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
        if record.summary.source == "observed":
            previous = connection.execute(
                "SELECT id,source FROM entries WHERE target_id=? ORDER BY sequence DESC LIMIT 1",
                (record.summary.target_id,),
            ).fetchone()
            if (
                previous is not None
                and previous[1] == "physical"
                and self._record(connection, previous[0]).message == record.message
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
        self._prune_entries(connection, state.store_id)
        return self._advance(connection, state, revision)

    def _prune_entries(self, connection, store_id):
        """Keep the newest captures from both live capture and historical import."""
        from .owned_merge_history import capture_key

        rows = connection.execute("SELECT id,published_utc FROM entries").fetchall()
        keep = {
            row[0]
            for row in sorted(rows, key=lambda row: (capture_key(row[1]), row[0]), reverse=True)[
                :HISTORY_LIMIT
            ]
        }
        removed = tuple(row[0] for row in rows if row[0] not in keep)
        self._remove_entries(connection, store_id, removed)

    @staticmethod
    def _remove_entries(connection, store_id, identities):
        from .attribution_store import retire_history_records

        connection.executemany("DELETE FROM entries WHERE id=?", ((value,) for value in identities))
        retire_history_records(connection, store_id, identities)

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

        def change(connection, state, summaries, _actors):
            if store_id != state.store_id:
                raise HistoryError("history_store_changed")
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
            from .rotation_mixed_history import visible_boards

            boards = ((s.identity, s) for s in summaries)
            available = {s.identity for _, s in visible_boards(connection, boards)}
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

        return self._run(
            change, write=not original_only, include_entries=True, before_commit=before_commit
        )

    def _before_commit(self, _connection):
        """Private test seam; no runtime callback or side effect."""

    def _after_commit(self):
        """Private lost-acknowledgement seam; never repeats a publish."""
