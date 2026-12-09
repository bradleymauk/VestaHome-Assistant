"""Explicit standalone schedule ledger. One worker, private paths, no device I/O."""

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from . import attribution_store
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.history import NOTE_HISTORY_TARGET, identity
from .domain.scheduling import (
    LIMIT,
    ScheduleError,
    default_quiet,
    definition,
    future_instant,
    instant,
    pause_active,
    quiet_policy,
    recurrence_settlement,
    resume_local,
    retain_missed,
    zone,
)
from .history_repository import _off_loop

APPLICATION_ID = 0x56485343
NOTE_LEDGER_SCHEMA = "note_ledger"
NOTE_ORIGINALS_SCHEMA_VERSION = 3
MIXED_ROWS_SCHEMA_VERSION = 4
SCHEDULE_VERSIONS = (1, 2, NOTE_ORIGINALS_SCHEMA_VERSION, MIXED_ROWS_SCHEMA_VERSION)
NOTE_ORIGINALS_SCHEMA = "CREATE TABLE note_schedule_originals (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=65536), digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT"
RESTORE_HOLD = ".schedules-restore-hold"
SCHEMA = "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<=2097152), digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT"
MIXED_PAYLOAD_LIMIT = 2_228_224
MIXED_SCHEMA = SCHEMA.replace("2097152", str(MIXED_PAYLOAD_LIMIT))


def _reserves_instant(row, when):
    return row["state"] in ("active", "claimed") and instant(row["local"], row["zone"]) == when


def note_rotation_reservations(ledger):
    if ledger is None:
        return frozenset()
    return frozenset(
        instant(row["local"], row["zone"])
        for row in ledger["entries"]
        if row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        and row["state"] in ("active", "claimed")
    ) - {None}


def demand_available_note_reservation(ledger, row, *, single):
    """Verify a new Note reservation against the other partition in this transaction."""
    if (
        row["state"] != "active"
        or not single
        and row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
    ):
        return
    when = instant(row["local"], row["zone"])
    others = (
        (
            rotation
            for rotation in ledger["entries"]
            if rotation["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        )
        if single
        else ledger.get("note_entries", ())
    )
    if when is not None and any(_reserves_instant(other, when) for other in others):
        raise ScheduleError("note_schedule_conflict" if single else "schedule_conflict")


def pause_target_rows(value, targets, authorize=None):
    """Pause the exact active rows in the caller's ledger transaction."""
    selected = set()
    for row in value["entries"]:
        if row["target_id"] not in targets:
            continue
        if row["state"] == "claimed":
            raise ScheduleError("schedule_running")
        if row["state"] == "active":
            selected.add(row["id"])
    if not selected:
        return 0
    if authorize is not None:
        for row in value["entries"]:
            if row["id"] in selected:
                authorize(value, row)
    value["entries"] = pause_active(value["entries"], lambda row: row["id"] in selected)
    for row in value["entries"]:
        if row["id"] in selected:
            row["revision"] += 1
    return len(selected)


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ScheduleError("invalid_schedule_request")
        result[key] = value
    return result


class ScheduleStore:
    """Missing data stays uninitialized; corrupt data never becomes an empty list."""

    def __init__(self, path):
        self.path = Path(path)
        self.marker = self.path.with_suffix(".registered")
        self.store_id = None
        if not self.path.is_absolute() or str(self.path).startswith("\\\\"):
            raise ScheduleError("invalid_schedule_path")

    def _connect(self, *, readonly=False, fresh=False):
        if not stat.S_ISREG(self.path.lstat().st_mode):
            raise ScheduleError("schedules_unavailable")
        if not fresh and not readonly:
            with self.path.open("rb") as source:
                header = source.read(100)
            if (
                len(header) != 100
                or header[:16] != b"SQLite format 3\0"
                or int.from_bytes(header[68:72], "big") != APPLICATION_ID
                or int.from_bytes(header[60:64], "big") not in SCHEDULE_VERSIONS
            ):
                raise ScheduleError("invalid_schedule_store")
        connection = sqlite3.connect(
            self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),
            uri=True,
            autocommit=True,
            timeout=0.25,
        )
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ScheduleError("unsafe_schedule_journal")
            connection.execute("PRAGMA synchronous=EXTRA")
            return connection
        except BaseException:
            connection.close()
            raise

    def attach_to_history_transaction(self, connection, history_path):
        """Attach only the sibling ledger under SQLite's atomic commit settings."""
        if (
            self.path.parent != history_path.parent
            or self.path == history_path
            or not stat.S_ISREG(self.path.lstat().st_mode)
        ):
            raise ScheduleError("invalid_schedule_store")
        connection.execute(
            f"ATTACH DATABASE ? AS {NOTE_LEDGER_SCHEMA}", (self.path.as_uri() + "?mode=rw",)
        )
        for schema in ("main", NOTE_LEDGER_SCHEMA):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise ScheduleError("unsafe_schedule_journal")
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise ScheduleError("unsafe_schedule_journal")

    def read_attached(self, connection):
        """Read the admitted Schedule ledger in the caller's transaction."""
        return self._read(connection, schema=NOTE_LEDGER_SCHEMA)

    def needs_mixed_row_upgrade(self):
        """Inspect the version after startup admitted the registered store."""
        _off_loop()
        with closing(self._connect(readonly=True)) as connection:
            return connection.execute("PRAGMA user_version").fetchone() == (
                NOTE_ORIGINALS_SCHEMA_VERSION,
            )

    def migrate_attached_rows(self, connection, ledger):
        """Rewrite an admitted attached store without advancing its logical generation."""
        if connection.execute("PRAGMA note_ledger.user_version").fetchone() == (
            NOTE_ORIGINALS_SCHEMA_VERSION,
        ):
            self._upgrade_attached_payload(connection, ledger)

    def replace_note_partition(self, connection, ledger, rows, receipts, *, upgrade=False):
        """Persist typed occurrences and actor-bound originals in the caller's transaction."""
        ledger.update(
            note_entries=rows, note_receipts=receipts, generation=ledger["generation"] + 1
        )
        version = connection.execute("PRAGMA note_ledger.user_version").fetchone()[0]
        if upgrade or version == NOTE_ORIGINALS_SCHEMA_VERSION:
            self._validate(ledger)
            self._upgrade_attached_payload(connection, ledger)
        else:
            self._persist_change(connection, ledger, schema=NOTE_LEDGER_SCHEMA)

    @staticmethod
    def note_partition(ledger):
        """Read the rows and originals covered by a virtual Schedule revision."""
        return (ledger["note_entries"], ledger["note_receipts"]) if ledger is not None else None

    def apply_virtual_note_change(
        self, connection, ledger, expected, rows, receipts, *, hiding, reservation, reservations
    ):
        """Verify and stage schedules in the transaction that owns Current and History."""
        if self.note_partition(ledger) != expected or (
            reservations is not None and note_rotation_reservations(ledger) != reservations
        ):
            raise ScheduleError("stale_note_history_state")
        if reservation is not None:
            demand_available_note_reservation(ledger, reservation, single=True)
        paused = hiding and pause_target_rows(ledger, {VIRTUAL_NOTE_PLAYBACK_TARGET_ID})
        if paused or (rows, receipts) != expected:
            self.replace_note_partition(connection, ledger, rows, receipts)
        return paused

    def _upgrade_attached_payload(self, connection, ledger):
        version = connection.execute("PRAGMA note_ledger.user_version").fetchone()[0]
        connection.execute("ALTER TABLE note_ledger.state RENAME TO previous_state")
        connection.execute("CREATE TABLE note_ledger." + MIXED_SCHEMA.removeprefix("CREATE TABLE "))
        connection.execute(f"PRAGMA note_ledger.user_version={MIXED_ROWS_SCHEMA_VERSION}")
        self._save(connection, ledger, insert=True, schema=NOTE_LEDGER_SCHEMA)
        connection.execute("DROP TABLE note_ledger.previous_state")
        if version == NOTE_ORIGINALS_SCHEMA_VERSION:
            connection.execute("DROP TABLE note_ledger.note_schedule_originals")

    @staticmethod
    def _originals_digest(store_id, payload):
        return hashlib.sha256((store_id + "\n" + payload).encode()).hexdigest()

    def _read_note_originals(self, connection, schema, store_id):
        rows = connection.execute(
            f"SELECT singleton,CASE WHEN length(CAST(payload AS BLOB))<=65536 THEN payload END,digest FROM {schema}.note_schedule_originals LIMIT 2"  # noqa: S608 -- admitted schema names
        ).fetchall()
        if (
            len(rows) != 1
            or rows[0][0] != 1
            or type(rows[0][1]) is not str
            or self._originals_digest(store_id, rows[0][1]) != rows[0][2]
        ):
            raise ScheduleError("invalid_schedule_store")
        return json.loads(rows[0][1], object_pairs_hook=pairs)

    def initialize(self, *, connected=None, quiet=None, before_commit=None):
        _off_loop()
        if self.store_id is not None and not self.path.exists():
            raise ScheduleError("schedule_store_changed")
        if self.path.exists():
            return self.snapshot()
        try:
            store_id = str(uuid4())
            # Reserve the binding before the database. Any partial first use is
            # retained for recovery rather than mistaken for a fresh empty store.
            with self.marker.open("xb") as marker:
                marker.write((store_id + "\n").encode("ascii"))
                marker.flush()
                os.fsync(marker.fileno())
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            value = {
                "store_id": store_id,
                "generation": 0,
                "entries": [],
                "quiet": default_quiet(),
                "receipts": [],
            }
            if connected is not None:
                value["connected"] = connected
                value["quiet"] = quiet_policy(quiet)
            self._validate(value)
            with closing(self._connect(fresh=True)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(SCHEMA)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                self._save(connection, value, insert=True)
                if before_commit is not None:
                    before_commit()
                connection.execute("COMMIT")
            result = self.snapshot()
            from .refresh_changes import changed

            changed(self, "schedules")
            return result
        except sqlite3.Error, OSError:
            raise ScheduleError("schedules_unavailable") from None

    def read_attached_identity(self, connection):
        """Verify the bound mixed ledger without expanding its entries or originals."""
        version, payload = self._read_checked_payload(connection, NOTE_LEDGER_SCHEMA)
        if version != MIXED_ROWS_SCHEMA_VERSION:
            return None
        (store_id,) = connection.execute(
            "SELECT json_extract(?, '$.store_id')", (payload,)
        ).fetchone()
        identity(store_id)
        self._check_store_id(store_id)
        return store_id

    def _read_checked_payload(self, connection, schema):
        if schema not in ("main", NOTE_LEDGER_SCHEMA):
            raise ScheduleError("invalid_schedule_store")
        version = connection.execute(f"PRAGMA {schema}.user_version").fetchone()[0]
        if (
            connection.execute(f"PRAGMA {schema}.application_id").fetchone() != (APPLICATION_ID,)
            or version not in SCHEDULE_VERSIONS
        ):
            raise ScheduleError("invalid_schedule_store")
        mixed = version == MIXED_ROWS_SCHEMA_VERSION
        expected_schema = {"state": MIXED_SCHEMA if mixed else SCHEMA}
        if version == NOTE_ORIGINALS_SCHEMA_VERSION:
            expected_schema["note_schedule_originals"] = NOTE_ORIGINALS_SCHEMA
        actual_schema = connection.execute(
            f"SELECT name,sql FROM {schema}.sqlite_master WHERE sql IS NOT NULL"  # noqa: S608 -- admitted schema names
        ).fetchall()
        if len(actual_schema) != len(expected_schema) or dict(actual_schema) != expected_schema:
            raise ScheduleError("invalid_schedule_store")
        if connection.execute(f"PRAGMA {schema}.quick_check(1)").fetchall() != [("ok",)]:
            raise ScheduleError("invalid_schedule_store")
        rows = connection.execute(
            f"SELECT singleton,CASE WHEN length(CAST(payload AS BLOB))<=? THEN payload END,digest FROM {schema}.state LIMIT 2",  # noqa: S608 -- admitted schema names
            (MIXED_PAYLOAD_LIMIT if mixed else 2_097_152,),
        ).fetchall()
        if (
            len(rows) != 1
            or type(rows[0][0]) is not int
            or rows[0][0] != 1
            or type(rows[0][1]) is not str
            or hashlib.sha256(rows[0][1].encode()).hexdigest() != rows[0][2]
        ):
            raise ScheduleError("invalid_schedule_store")
        return version, rows[0][1]

    def _read(self, connection, *, schema="main"):
        version, payload = self._read_checked_payload(connection, schema)
        mixed = version == MIXED_ROWS_SCHEMA_VERSION
        value = json.loads(payload, object_pairs_hook=pairs)
        if mixed:
            value = self._split_mixed_payload(value)
        self._validate(value)
        if (version >= 2) != ("note_entries" in value) or (not mixed and "note_receipts" in value):
            raise ScheduleError("invalid_schedule_store")
        if version == NOTE_ORIGINALS_SCHEMA_VERSION:
            value["note_receipts"] = self._read_note_originals(
                connection, schema, value["store_id"]
            )
            self._validate_note_originals(value["note_receipts"])
        self._check_store_id(value["store_id"])
        return value

    def _check_store_id(self, store_id):
        if (
            not stat.S_ISREG(self.marker.lstat().st_mode)
            or self.marker.stat().st_size != 37
            or self._registration() != (store_id + "\n").encode("ascii")
        ):
            raise ScheduleError("schedule_store_changed")
        if self.store_id is not None and self.store_id != store_id:
            raise ScheduleError("schedule_store_changed")
        self.store_id = store_id

    @staticmethod
    def _split_mixed_payload(value):
        if (
            type(value) is not dict
            or "note_entries" in value
            or "note_receipts" in value
            or type(value.get("entries")) is not list
            or type(value.get("receipts")) is not list
        ):
            raise ScheduleError("invalid_schedule_store")
        entries, notes = [], []
        for row in value["entries"]:
            if type(row) is not dict:
                raise ScheduleError("invalid_schedule_store")
            (notes if row.get("product") == "Note" else entries).append(row)
        receipts, note_receipts = [], []
        for row in value["receipts"]:
            if type(row) is not dict:
                raise ScheduleError("invalid_schedule_store")
            if row.get("product") == "Note":
                note_receipts.append({key: item for key, item in row.items() if key != "product"})
            else:
                receipts.append(row)
        return value | {
            "entries": entries,
            "note_entries": notes,
            "receipts": receipts,
            "note_receipts": note_receipts,
        }

    def _registration(self):
        with self.marker.open("rb") as source:
            return source.read(38)

    @staticmethod
    def _validate(value):
        if type(value) is not dict or set(value) - {
            "connected",
            "merges",
            "note_entries",
            "note_receipts",
        } != {
            "store_id",
            "generation",
            "entries",
            "quiet",
            "receipts",
        }:
            raise ScheduleError("invalid_schedule_store")
        if "merges" in value:
            from .owned_merge_schedule_records import validate

            if "connected" not in value:
                raise ScheduleError("invalid_schedule_store")
            validate(value["merges"])
        identity(value["store_id"])
        if "connected" in value:
            from .domain.connected_scheduling import validate_context

            validate_context(value["connected"])
        if type(value["generation"]) is not int or not 0 <= value["generation"] < 2**63:
            raise ScheduleError("invalid_schedule_store")
        quiet_policy(value["quiet"])
        entries = value["entries"]
        if (
            type(entries) is not list
            or len(entries) > LIMIT * 2
            or len({entry["id"] for entry in entries}) != len(entries)
        ):
            raise ScheduleError("invalid_schedule_store")
        if "note_entries" in value:
            from .domain.note_scheduling import validate_rows

            notes = validate_rows(value["note_entries"], NOTE_HISTORY_TARGET, visible=True)
            if {entry["id"] for entry in entries}.intersection(row["id"] for row in notes):
                raise ScheduleError("invalid_schedule_store")
        if "note_receipts" in value:
            if "note_entries" not in value:
                raise ScheduleError("invalid_schedule_store")
            ScheduleStore._validate_note_originals(value["note_receipts"])
        for entry in entries:
            if type(entry) is not dict or set(entry) - {"source_generation"} - (
                {"ownership", "board_saver", "rotation_savers"} if "connected" in value else set()
            ) != {
                "id",
                "revision",
                "series_id",
                "target_id",
                "local",
                "repeat",
                "message",
                "options",
                "zone",
                "state",
                "reason",
                "claim",
            }:
                raise ScheduleError("invalid_schedule_store")
            if "connected" in value:
                from .domain.connected_scheduling import validate_ownership

                validate_ownership(entry.get("ownership"))
                from .connected_board_savers import validate_schedule_savers

                validate_schedule_savers(entry)
            identity(entry["id"])
            identity(entry["series_id"])
            definition(
                {key: entry[key] for key in ("target_id", "local", "repeat", "message", "options")},
                allow_empty=entry["state"] == "missed" and entry["reason"] == "rotation_empty",
                allow_pruned=True,
            )
            if "source_generation" in entry and (
                type(entry["source_generation"]) is not int
                or not 0 <= entry["source_generation"] < 2**63
            ):
                raise ScheduleError("invalid_schedule_store")
            zone(entry["zone"])
            if (
                type(entry["revision"]) is not int
                or not 1 <= entry["revision"] < 2**63
                or entry["state"] not in ("active", "paused", "claimed", "missed", "uncertain")
                or entry["reason"]
                not in (
                    "",
                    "startup_overdue",
                    "late",
                    "quiet_hours",
                    "invalid_local_time",
                    "target_unavailable",
                    "failed",
                    "interrupted",
                    "delivery_uncertain",
                    "rotation_conflict",
                    "schedule_conflict",
                    "rotation_empty",
                    "rotation_minimum",
                    "rotation_source",
                )
            ):
                raise ScheduleError("invalid_schedule_store")
            if entry["state"] == "claimed":
                identity(entry["claim"])
            elif entry["claim"] is not None:
                raise ScheduleError("invalid_schedule_store")
        if sum(entry["state"] in ("active", "paused", "claimed") for entry in entries) > LIMIT:
            raise ScheduleError("invalid_schedule_store")
        if sum(entry["state"] in ("missed", "uncertain") for entry in entries) > LIMIT:
            raise ScheduleError("invalid_schedule_store")
        receipts = value["receipts"]
        if type(receipts) is not list or len(receipts) > 256:
            raise ScheduleError("invalid_schedule_store")
        if len({receipt["id"] for receipt in receipts}) != len(receipts):
            raise ScheduleError("invalid_schedule_store")
        for receipt in receipts:
            if type(receipt) is not dict or set(receipt) != {"id", "fingerprint", "outcome"} | (
                {"actor"} if "connected" in value else set()
            ):
                raise ScheduleError("invalid_schedule_store")
            if "connected" in value and (
                type(receipt["actor"]) is not str
                or len(receipt["actor"]) != 64
                or any(c not in "0123456789abcdef" for c in receipt["actor"])
            ):
                raise ScheduleError("invalid_schedule_store")
            if receipt["outcome"] not in (
                "committed",
                "pending",
                "published",
                "blocked",
                "busy",
                "startup_overdue",
                "late",
                "quiet_hours",
                "invalid_local_time",
                "target_unavailable",
                "failed",
                "interrupted",
                "delivery_uncertain",
                "rotation_conflict",
                "schedule_conflict",
                "rotation_empty",
                "rotation_minimum",
                "rotation_source",
            ):
                raise ScheduleError("invalid_schedule_store")
            identity(receipt["id"])
            if type(receipt["fingerprint"]) is not str or len(receipt["fingerprint"]) != 64:
                raise ScheduleError("invalid_schedule_store")

    @staticmethod
    def _validate_note_originals(receipts):
        from .domain.note_scheduling import validate_receipts

        try:
            validate_receipts(receipts, 2**63 - 1)
            if len(encode(receipts).encode("ascii")) > 65536:
                raise ValueError("Schedule originals exceed their storage bound.")
        except ValueError:
            raise ScheduleError("invalid_schedule_store") from None

    def _run(self, operation, *, write=False, recovery=False, before_commit=None):
        _off_loop()
        try:
            with closing(self._connect(readonly=not write and not recovery)) as connection:
                if write:
                    attribution_store.prepare(connection)
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                value = self._read(connection)
                original_generation = value["generation"]
                result = operation(value)
                if write:
                    self._persist_change(connection, value)
                    if value["generation"] != original_generation:
                        attribution_store.commit(connection, value["store_id"])
                    self._before_commit(connection)
                    if before_commit is not None:
                        before_commit()
                connection.execute("COMMIT")
                if write:
                    from .refresh_changes import changed

                    changed(self, "schedules")
                    self._after_commit()
                return result
        except ScheduleError:
            raise
        except sqlite3.Error as error:
            if (
                not write
                and not recovery
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self._run(operation, recovery=True)
            raise ScheduleError("schedules_unavailable") from None
        except OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError:
            raise ScheduleError("schedules_unavailable") from None

    def _persist_change(self, connection, value, *, schema="main"):
        self._validate(value)
        self._save(connection, value, schema=schema)

    @staticmethod
    def _save(connection, value, *, insert=False, schema="main"):
        if schema not in ("main", NOTE_LEDGER_SCHEMA):
            raise ScheduleError("invalid_schedule_store")
        stored = {key: item for key, item in value.items() if key != "note_receipts"}
        if connection.execute(f"PRAGMA {schema}.user_version").fetchone() == (
            MIXED_ROWS_SCHEMA_VERSION,
        ):
            stored["entries"] = [*stored["entries"], *stored.pop("note_entries")]
            stored["receipts"] = [
                *stored["receipts"],
                *(row | {"product": "Note"} for row in value["note_receipts"]),
            ]
        payload = encode(stored)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        if insert:
            cursor = connection.execute(
                f"INSERT INTO {schema}.state VALUES(1,?,?)", (payload, digest)
            )  # noqa: S608 -- admitted schema names
        else:
            cursor = connection.execute(
                f"UPDATE {schema}.state SET payload=?,digest=? WHERE singleton=1",
                (payload, digest),  # noqa: S608 -- admitted schema names
            )
        # A claim cannot authorize provider I/O unless its one ledger row was
        # actually written. Preserve/roll back malformed stores, never repair.
        if cursor.rowcount != 1:
            raise ScheduleError("invalid_schedule_store")

    def snapshot(self):
        _off_loop()
        if not self.path.exists():
            if self.store_id is not None or self.marker.exists() or self.path.is_symlink():
                raise ScheduleError("schedule_store_changed")
            return {"state": "uninitialized"}
        return self._run(lambda value: {"state": "ready", **value})

    def _before_commit(self, _connection):
        """Synthetic abrupt-exit seam; never used to interrupt real stores."""

    def remove_target(self, target_id):
        """Delete all schedule states for a removed board, preserving other targets."""
        _off_loop()
        if self.snapshot()["state"] == "uninitialized":
            return

        def change(value):
            remaining = [row for row in value["entries"] if row["target_id"] != target_id]
            if len(remaining) != len(value["entries"]):
                value["entries"] = remaining
                value["generation"] += 1

        self._run(change, write=True)

    def _after_commit(self):
        """Synthetic lost-reply seam after the complete ledger commit."""

    def mutate(
        self,
        request,
        now,
        timezone,
        *,
        authorize=None,
        decorate=None,
        before_commit=None,
        is_visible=None,
    ):
        """Generation fence and original operation ID cover every browser mutation."""
        identity(request["request_id"])
        fingerprint = hashlib.sha256(encode(request).encode()).hexdigest()

        def change(value):
            if "connected" in value and authorize is None:
                raise ScheduleError("connected_policy_required")
            if authorize is not None:
                authorize(value)
            for receipt in value["receipts"]:
                if receipt["id"] == request["request_id"]:
                    if receipt["fingerprint"] != fingerprint:
                        raise ScheduleError("schedule_operation_reused")
                    return {"state": "ready", **value}
            if request["store_id"] != value["store_id"] or request["generation"] != str(
                value["generation"]
            ):
                raise ScheduleError("stale_schedules")
            if request["op"] == "quiet":
                if any(entry["state"] == "claimed" for entry in value["entries"]):
                    raise ScheduleError("schedule_running")
                value["quiet"] = quiet_policy(request["quiet"])
            elif request["op"] == "delete_selected":
                if authorize is None or "connected" not in value:
                    raise ScheduleError("connected_policy_required")
                selected = {entry["id"]: entry["revision"] for entry in request["entries"]}
                rows = [entry for entry in value["entries"] if entry["id"] in selected]
                if len(rows) != len(selected) or any(
                    row["revision"] != selected[row["id"]] for row in rows
                ):
                    raise ScheduleError("stale_schedules")
                if any(row["state"] == "claimed" for row in rows):
                    raise ScheduleError("schedule_running")
                value["entries"] = [row for row in value["entries"] if row["id"] not in selected]
            else:
                entry = next(
                    (entry for entry in value["entries"] if entry["id"] == request["id"]), None
                )
                if entry is not None and entry["state"] == "claimed":
                    raise ScheduleError("schedule_running")
                if request["op"] in ("edit", "delete", "resume") and entry is None:
                    raise ScheduleError("schedule_missing")
                if request["op"] == "retime" and (
                    "connected" not in value
                    or authorize is None
                    or entry is None
                    or entry["revision"] != request["revision"]
                ):
                    raise ScheduleError("stale_schedules")
                if request["op"] == "create" and entry is not None:
                    raise ScheduleError("schedule_identity_reused")
                if request["op"] == "delete":
                    value["entries"].remove(entry)
                elif request["op"] == "resume":
                    self._resume_row(
                        value, entry, request["revision"], now, is_visible, request.get("local")
                    )
                    if decorate is not None:
                        decorate(entry)
                else:
                    fields = definition(
                        request["timing"] | {key: entry[key] for key in ("message", "options")}
                        if request["op"] == "retime"
                        else request["definition"]
                    )
                    if entry is not None and (
                        fields["message"] != entry["message"]
                        or fields["options"] != entry["options"]
                    ):
                        raise ScheduleError("invalid_schedule_edit")
                    when = future_instant(fields["local"], timezone, now)
                    if when is None:
                        raise ScheduleError("schedule_future_required")
                    state = (
                        "paused" if entry is not None and entry["state"] == "paused" else "active"
                    )
                    if state == "active" and any(
                        other["id"] != request["id"]
                        and other["state"] in ("active", "claimed")
                        and other["target_id"] == fields["target_id"]
                        and instant(other["local"], other["zone"]) == when
                        for other in value["entries"]
                    ):
                        raise ScheduleError("schedule_conflict")
                    if entry is None or entry["state"] not in ("active", "paused"):
                        if (
                            sum(
                                other["state"] in ("active", "paused", "claimed")
                                for other in value["entries"]
                            )
                            >= LIMIT
                        ):
                            raise ScheduleError("schedule_limit")
                    if entry is None:
                        identity(request["id"])
                        entry = {"id": request["id"], "series_id": request["id"], "revision": 0}
                        value["entries"].append(entry)
                    entry.update(
                        fields,
                        zone=timezone,
                        state=state,
                        reason="",
                        claim=None,
                        revision=entry["revision"] + 1,
                    )
                    demand_available_note_reservation(value, entry, single=False)
                    if decorate is not None:
                        decorate(entry)
            value["generation"] += 1
            value["receipts"] = [
                *value["receipts"],
                {
                    "id": request["request_id"],
                    "fingerprint": fingerprint,
                    "outcome": "committed",
                    **({"actor": request["actor"]} if "connected" in value else {}),
                },
            ][-256:]
            return {"state": "ready", **value}

        return self._run(change, write=True, before_commit=before_commit)

    def pause_target(self, target, *, authorize=None, before_commit=None):
        """Pause active occurrences under the existing ledger write fence."""
        return self.pause_targets({target}, authorize=authorize, before_commit=before_commit)

    def pause_targets(self, targets, *, authorize=None, before_commit=None):
        """Pause all selected targets in a single committed ledger generation."""

        def change(value):
            if "connected" in value and authorize is None:
                raise ScheduleError("connected_policy_required")
            changed_rows = pause_target_rows(value, targets, authorize)
            if changed_rows:
                value["generation"] += 1
            return changed_rows

        return self._run(change, write=True, before_commit=before_commit)

    def resume_paused(
        self,
        entry_id,
        expected_revision,
        now,
        *,
        is_visible,
        replacement=None,
        authorize=None,
        before_commit=None,
    ):
        """Resume the exact reviewed row using the same local clock rule as Note."""

        def change(value):
            if "connected" in value and authorize is None:
                raise ScheduleError("connected_policy_required")
            row = next((row for row in value["entries"] if row["id"] == entry_id), None)
            if row is None:
                raise ScheduleError("stale_schedules")
            if authorize is not None:
                authorize(value, row)
            self._resume_row(value, row, expected_revision, now, is_visible, replacement)
            value["generation"] += 1
            return row["revision"]

        return self._run(change, write=True, before_commit=before_commit)

    @staticmethod
    def _resume_row(value, row, expected_revision, now, is_visible, replacement):
        if row["revision"] != expected_revision or row["state"] != "paused":
            raise ScheduleError("stale_schedules")
        if is_visible is None or not is_visible(row["target_id"]):
            raise ScheduleError("target_unavailable")
        local = resume_local(row, replacement, now)
        if local is None:
            raise ScheduleError("schedule_future_required")
        due = instant(local, row["zone"])
        if due is not None and any(
            other["id"] != row["id"]
            and other["state"] in ("active", "claimed")
            and other["target_id"] == row["target_id"]
            and instant(other["local"], other["zone"]) == due
            for other in value["entries"]
        ):
            raise ScheduleError("schedule_conflict")
        row.update(local=local, state="active", revision=row["revision"] + 1)
        demand_available_note_reservation(value, row, single=False)

    def claim(
        self,
        identity_value,
        revision,
        *,
        manual=False,
        request=None,
        authorize=None,
        before_commit=None,
    ):
        _off_loop()
        hold = self.path.parent / RESTORE_HOLD
        if hold.exists() or hold.is_symlink():
            raise ScheduleError("schedules_restore_review_required")

        def change(value):
            if "connected" in value and authorize is None:
                raise ScheduleError("connected_policy_required")
            if request is not None:
                fingerprint = hashlib.sha256(encode(request).encode()).hexdigest()
                receipt = next(
                    (r for r in value["receipts"] if r["id"] == request["request_id"]), None
                )
                if receipt is not None:
                    if receipt["fingerprint"] != fingerprint:
                        raise ScheduleError("schedule_operation_reused")
                    return None, value["quiet"]
                if request["store_id"] != value["store_id"] or request["generation"] != str(
                    value["generation"]
                ):
                    raise ScheduleError("stale_schedules")
            entry = next(
                (entry for entry in value["entries"] if entry["id"] == identity_value), None
            )
            if entry is None or entry["revision"] != revision or entry["state"] == "claimed":
                raise ScheduleError("stale_schedules")
            if authorize is not None:
                authorize(value, entry)
            if entry["state"] == "paused" or not manual and entry["state"] != "active":
                raise ScheduleError("stale_schedules")
            if entry["reason"] in {"rotation_empty", "rotation_minimum", "rotation_source"}:
                raise ScheduleError(entry["reason"])
            if entry["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                when = instant(entry["local"], entry["zone"])
                if when is not None and any(
                    _reserves_instant(row, when) for row in value.get("note_entries", ())
                ):
                    # The virtual pulse must settle its losing occurrence before
                    # the Rotation owner can take an observable claim.
                    if request is not None:
                        raise ScheduleError("schedule_conflict")
                    return None, value["quiet"]
            previous_state, previous_reason = entry["state"], entry["reason"]
            entry.update(
                state="claimed",
                claim=request["request_id"] if request is not None else str(uuid4()),
                revision=revision + 1,
            )
            if request is not None:
                value["receipts"] = [
                    *value["receipts"],
                    {
                        "id": request["request_id"],
                        "fingerprint": fingerprint,
                        "outcome": "pending",
                        **({"actor": request["actor"]} if "connected" in value else {}),
                    },
                ][-256:]
            value["generation"] += 1
            return {
                **json.loads(encode(entry)),
                "previous_state": previous_state,
                "previous_reason": previous_reason,
            }, value["quiet"]

        return self._run(change, write=True, before_commit=before_commit)

    def finish(self, captured, outcome, now):
        def change(value):
            entry = next(
                (entry for entry in value["entries"] if entry["id"] == captured["id"]), None
            )
            if (
                entry is None
                or entry["claim"] != captured["claim"]
                or entry["revision"] != captured["revision"]
            ):
                raise ScheduleError("stale_schedules")
            receipt = next(
                (receipt for receipt in value["receipts"] if receipt["id"] == entry["claim"]), None
            )
            if receipt is not None:
                receipt["outcome"] = outcome
            if outcome == "blocked":
                entry.update(
                    state=captured.get("previous_state", "active"),
                    reason=captured.get("previous_reason", ""),
                    claim=None,
                )
            elif outcome == "busy":
                entry.update(state="active", claim=None)
            else:
                future, elapsed = recurrence_settlement(
                    entry, now, delivered=outcome == "published"
                )
                for local in elapsed:
                    if future is None and local == entry["local"]:
                        continue
                    reason = (
                        outcome
                        if local == entry["local"]
                        else "late"
                        if outcome == "published"
                        else "startup_overdue"
                    )
                    value["entries"].append(
                        {
                            **entry,
                            "id": str(uuid4()),
                            "local": local,
                            "state": "uncertain"
                            if reason in ("delivery_uncertain", "interrupted")
                            else "missed",
                            "reason": reason,
                            "repeat": "once",
                            "claim": None,
                            "revision": 1,
                        }
                    )
                if future is not None:
                    entry.update(
                        local=future,
                        state="active",
                        reason="",
                        claim=None,
                        revision=entry["revision"] + 1,
                    )
                elif outcome == "published":
                    value["entries"].remove(entry)
                else:
                    entry.update(
                        state="uncertain"
                        if outcome in ("delivery_uncertain", "interrupted")
                        else "missed",
                        reason=outcome,
                        repeat="once",
                        claim=None,
                    )
                retain_missed(value["entries"])
            value["generation"] += 1

        return self._run(change, write=True)
