"""Explicit standalone schedule ledger. One worker, private paths, no device I/O."""

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing
from copy import deepcopy
from datetime import UTC, timedelta
from functools import partial
from pathlib import Path
from uuid import uuid4

from . import attribution_store, schedule_rows
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_settings import BoardSettingsError
from .domain.history import identity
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
    validate_timing,
    zone,
)
from .history_repository import _off_loop
from .schedule_schema import SCHEMA_OBJECTS

APPLICATION_ID = 0x56485343
NOTE_LEDGER_SCHEMA = "note_ledger"
ROW_SCHEMA_VERSION = 11
STATE_PAYLOAD_LIMIT = 2_228_224
SCHEMA = f"CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB))<={STATE_PAYLOAD_LIMIT}), digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT"


def due_civil_bound(now):
    """Overselect civil times so the domain clock can resolve gaps and folds."""
    try:
        return (now.astimezone(UTC) + timedelta(days=1)).isoformat(timespec="minutes")[:16]
    except OverflowError:
        return "9999-12-31T23:59"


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
        return selected
    if authorize is not None:
        for row in value["entries"]:
            if row["id"] in selected:
                authorize(value, row)
    value["entries"] = pause_active(value["entries"], lambda row: row["id"] in selected)
    for row in value["entries"]:
        if row["id"] in selected:
            row["revision"] += 1
    return selected


def _replace_editable_entry(value, entry):
    edited = deepcopy(entry)
    entries = value["entries"]
    entries[entries.index(entry)] = edited
    return edited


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
                or int.from_bytes(header[60:64], "big") != ROW_SCHEMA_VERSION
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

    def read_attached_target(
        self,
        connection,
        target,
        *,
        content_kind=None,
        entry=None,
        original=None,
        metadata=False,
        include_originals=False,
        reservations_for=None,
    ):
        """Select exact rows from the common ledger for the reviewed target."""
        virtual_note = target == VIRTUAL_NOTE_PLAYBACK_TARGET_ID and content_kind == "board"
        entry_group = "note_entries" if virtual_note else "entries"
        original_group = "note_receipts" if virtual_note else "receipts"
        candidates = (
            partial(schedule_rows.note_reservation_ids, target=reservations_for)
            if reservations_for is not None
            else None
        )
        receipt = ":".join(original) if virtual_note and original is not None else original
        return self._read(
            connection,
            schema=NOTE_LEDGER_SCHEMA,
            selected=(
                entry_group,
                entry is None and original is None,
                entry,
                original_group,
                receipt,
            ),
            candidates=candidates,
            all_receipts=include_originals,
            metadata_group=entry_group if metadata else None,
            exact_target=target,
        )

    def stage_attached_changes(self, connection, ledger, before, updates):
        """Apply a reviewed change through the same row writer used by Schedule."""
        if before == updates:
            return
        ledger.update(updates, generation=ledger["generation"] + 1)
        ledger.pop("has_existing_data", None)
        self._validate(ledger)
        stored = schedule_rows.write_ordered_change(
            connection, NOTE_LEDGER_SCHEMA, ledger, encode, before
        )
        self._write_state(connection, stored, schema=NOTE_LEDGER_SCHEMA)

    def apply_virtual_note_change(
        self, connection, ledger, rows, receipts, *, hiding, reservation, due
    ):
        """Verify and stage schedules in the transaction that owns Current and History."""
        if due is not None and (
            self.attached_virtual_note_due(connection, due.before) != due.occurrences
            or note_rotation_reservations(ledger) != due.rotation_reservations
        ):
            raise ScheduleError("stale_note_history_state")
        if reservation is not None:
            demand_available_note_reservation(ledger, reservation, single=True)
        rotation_rows = deepcopy(ledger["entries"]) if hiding else []
        paused = pause_target_rows(ledger, {VIRTUAL_NOTE_PLAYBACK_TARGET_ID}) if hiding else set()
        before = {"note_entries": ledger.get("note_entries", [])}
        updates = {"note_entries": rows}
        if receipts is not None:
            before["note_receipts"] = ledger.get("note_receipts", [])
            updates["note_receipts"] = receipts
        if paused:
            before["entries"] = rotation_rows
            updates["entries"] = ledger["entries"]
        self.stage_attached_changes(connection, ledger, before, updates)
        return bool(paused)

    @staticmethod
    def attached_virtual_note_due(connection, before):
        """Bind the due row identities and digests to the eventual frame settlement."""
        return frozenset(
            schedule_rows.due_occurrences(
                connection, NOTE_LEDGER_SCHEMA, before=before, virtual_note=True
            )
        )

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
                for statement in SCHEMA_OBJECTS.values():
                    connection.execute(statement)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={ROW_SCHEMA_VERSION}")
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
        """Verify the bound ledger identity without expanding occurrences or originals."""
        metadata = json.loads(
            self._read_checked_payload(connection, NOTE_LEDGER_SCHEMA), object_pairs_hook=pairs
        )
        store_id = identity(metadata["store_id"])
        self._check_store_id(store_id)
        return store_id

    def _read_checked_payload(self, connection, schema):
        if schema not in ("main", NOTE_LEDGER_SCHEMA):
            raise ScheduleError("invalid_schedule_store")
        if connection.execute(f"PRAGMA {schema}.application_id").fetchone() != (
            APPLICATION_ID,
        ) or connection.execute(f"PRAGMA {schema}.user_version").fetchone() != (
            ROW_SCHEMA_VERSION,
        ):
            raise ScheduleError("invalid_schedule_store")
        expected_schema = {"state": SCHEMA} | SCHEMA_OBJECTS
        actual_schema = connection.execute(
            f"SELECT name,sql FROM {schema}.sqlite_master WHERE sql IS NOT NULL"  # noqa: S608 -- admitted schema names
        ).fetchall()
        if len(actual_schema) != len(expected_schema) or dict(actual_schema) != expected_schema:
            raise ScheduleError("invalid_schedule_store")
        if connection.execute(f"PRAGMA {schema}.quick_check(1)").fetchall() != [("ok",)]:
            raise ScheduleError("invalid_schedule_store")
        rows = connection.execute(
            f"SELECT singleton,CASE WHEN length(CAST(payload AS BLOB))<=? THEN payload END,digest FROM {schema}.state LIMIT 2",  # noqa: S608 -- admitted schema names
            (STATE_PAYLOAD_LIMIT,),
        ).fetchall()
        if (
            len(rows) != 1
            or type(rows[0][0]) is not int
            or rows[0][0] != 1
            or type(rows[0][1]) is not str
            or hashlib.sha256(rows[0][1].encode()).hexdigest() != rows[0][2]
        ):
            raise ScheduleError("invalid_schedule_store")
        return rows[0][1]

    def _read(
        self,
        connection,
        *,
        schema="main",
        selected=None,
        candidates=None,
        all_receipts=False,
        metadata_group=None,
        exact_target=None,
    ):
        payload = self._read_checked_payload(connection, schema)
        value, has_existing_data = schedule_rows.read_rows(
            connection,
            schema,
            json.loads(payload, object_pairs_hook=pairs),
            encode=encode,
            decode=lambda text: json.loads(text, object_pairs_hook=pairs),
            selected=selected,
            candidates=candidates,
            all_receipts=all_receipts,
            metadata_group=metadata_group,
            exact_target=exact_target,
        )
        self._validate(value, metadata_group=metadata_group)
        self._check_store_id(value["store_id"])
        if selected is not None:
            value["has_existing_data"] = has_existing_data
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

    def _registration(self):
        with self.marker.open("rb") as source:
            return source.read(38)

    @staticmethod
    def _validate(value, *, metadata_group=None):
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
        if ("note_entries" in value) != ("note_receipts" in value):
            raise ScheduleError("invalid_schedule_store")
        if "note_entries" in value:
            from .domain.note_scheduling import validate_rows

            notes = validate_rows(
                value["note_entries"],
                visible=True,
                metadata=metadata_group == "note_entries",
            )
            if {entry["id"] for entry in entries}.intersection(row["id"] for row in notes):
                raise ScheduleError("invalid_schedule_store")
            ScheduleStore._validate_note_originals(value["note_receipts"])
        metadata_entries = metadata_group == "entries"
        content_fields = (
            {"content_kind", "definition_id"} if metadata_entries else {"message", "options"}
        )
        optional = {"source_generation"}
        if metadata_entries:
            optional.add("approval_fingerprint")
        if "connected" in value:
            optional.update(("ownership", "board_saver", "rotation_savers"))
        for entry in entries:
            if type(entry) is not dict or set(entry) - optional != content_fields | {
                "id",
                "revision",
                "series_id",
                "target_id",
                "local",
                "repeat",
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
            if metadata_entries:
                from .domain.connected_scheduling import validate_approval_fingerprint

                validate_timing(entry)
                validate_approval_fingerprint(
                    entry.get("ownership", {}), entry.get("approval_fingerprint")
                )
            else:
                definition(
                    {
                        key: entry[key]
                        for key in ("target_id", "local", "repeat", "message", "options")
                    },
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

    def _run(
        self,
        operation,
        *,
        write=False,
        recovery=False,
        before_commit=None,
        selected=None,
        candidates=None,
        occurrence=None,
        trim_missed=False,
        definition_change=False,
        board_settings=None,
        metadata_group=None,
    ):
        _off_loop()
        try:
            with closing(self._connect(readonly=not write and not recovery)) as connection:
                if write:
                    attribution_store.prepare(connection)
                if board_settings is not None:
                    store, intent = board_settings
                    store.attach_for_visibility(connection, self.path)
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                if occurrence is not None:
                    entry, original = occurrence
                    selected = ("entries", False, entry, "receipts", original)
                value = self._read(
                    connection,
                    selected=selected,
                    candidates=candidates,
                    metadata_group=metadata_group,
                )
                if occurrence is not None:
                    value.pop("has_existing_data")
                reviewed = (
                    {kind: {row["id"] for row in value[kind]} for kind in ("entries", "receipts")}
                    if occurrence is not None
                    else None
                )
                # Definition operations replace the rows they edit. Keep the original
                # order and content for the shared writer without copying every frame.
                before = (
                    {kind: list(value[kind]) for kind in ("entries", "receipts")}
                    if definition_change
                    else None
                )
                original_generation = value["generation"]
                result = operation(value)
                if write:
                    if board_settings is not None:
                        store.settle_visibility(connection, intent)
                    if before is not None:
                        if value["generation"] != original_generation:
                            self._validate(value)
                            stored = schedule_rows.write_ordered_change(
                                connection, "main", value, encode, before
                            )
                            self._write_state(connection, stored)
                    elif reviewed is None:
                        self._persist_change(connection, value)
                    elif value["generation"] != original_generation:
                        self._validate(value)
                        self._write_state(
                            connection,
                            schedule_rows.write_settlement(
                                connection,
                                "main",
                                value,
                                encode,
                                reviewed,
                                retain_missed=trim_missed,
                            ),
                        )
                    if value["generation"] != original_generation:
                        attribution_store.commit(connection, value["store_id"])
                    self._before_commit(connection)
                    if before_commit is not None:
                        before_commit()
                connection.execute("COMMIT")
                if write and (before is None or value["generation"] != original_generation):
                    from .refresh_changes import changed

                    changed(self, "schedules")
                if write:
                    self._after_commit()
                return result
        except BoardSettingsError as error:
            raise ScheduleError(error.code) from None
        except ScheduleError:
            raise
        except sqlite3.Error as error:
            if (
                not write
                and not recovery
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self._run(
                    operation,
                    recovery=True,
                    selected=selected,
                    candidates=candidates,
                    occurrence=occurrence,
                    metadata_group=metadata_group,
                )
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
        stored = schedule_rows.write_rows(connection, schema, value, encode)
        ScheduleStore._write_state(connection, stored, insert=insert, schema=schema)

    @staticmethod
    def _write_state(connection, stored, *, insert=False, schema="main"):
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
        return self._snapshot(None)

    def read_snapshot(self, *, entries=False, entry=None, original=None):
        """Read committed metadata and only the requested occurrence or receipt payloads."""
        return self._snapshot(("entries", entries, entry, "receipts", original))

    def read_entries_metadata(self):
        """Read Schedule list metadata without opening publication definitions."""
        return self._snapshot((None, False, None, None, None), metadata_group="entries")

    def read_due(self, now):
        """Read claimed and potentially due occurrences in their ledger order."""
        return self._snapshot(
            (None, False, None, None, None),
            candidates=partial(schedule_rows.due_ids, before=due_civil_bound(now)),
        )

    def read_rotation_sources(self):
        """Read only occurrences eligible for source retirement."""
        return self._snapshot(
            (None, False, None, None, None), candidates=schedule_rows.rotation_source_ids
        )

    def read_active_targets(self, targets):
        """Read only active occurrences for the requested durable target identities."""
        return self._snapshot(
            (None, False, None, None, None),
            candidates=partial(schedule_rows.active_target_occurrence_ids, targets=targets),
        )

    def read_active_virtual_note(self):
        """Read virtual Note Boards and Rotations in one verified Schedule transaction."""
        return self.read_active_targets((VIRTUAL_NOTE_PLAYBACK_TARGET_ID,))

    def _has_store_file(self):
        if self.path.exists():
            return True
        if self.store_id is not None or self.marker.exists() or self.path.is_symlink():
            raise ScheduleError("schedule_store_changed")
        return False

    def _snapshot(self, selected, *, candidates=None, metadata_group=None):
        _off_loop()
        if not self._has_store_file():
            return {"state": "uninitialized"}
        return self._run(
            lambda value: {"state": "ready", **value},
            selected=selected,
            candidates=candidates,
            metadata_group=metadata_group,
        )

    def _before_commit(self, _connection):
        """Synthetic abrupt-exit seam; never used to interrupt real stores."""

    def remove_target(self, target_id):
        """Delete all schedule states for a removed board, preserving other targets."""
        _off_loop()
        if not self._has_store_file():
            return

        def change(value):
            remaining = [row for row in value["entries"] if row["target_id"] != target_id]
            if len(remaining) != len(value["entries"]):
                value["entries"] = remaining
                value["generation"] += 1

        self._run(change, write=True, definition_change=True)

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
        _off_loop()
        identity(request["request_id"])
        if not self._has_store_file():
            raise ScheduleError("schedules_unavailable")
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
                if entry is not None and request["op"] != "delete":
                    entry = _replace_editable_entry(value, entry)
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

        return self._run(change, write=True, before_commit=before_commit, definition_change=True)

    def pause_target(self, target, *, authorize=None, before_commit=None):
        """Pause active occurrences under the existing ledger write fence."""
        return self.pause_targets({target}, authorize=authorize, before_commit=before_commit)

    def pause_targets(self, targets, *, authorize=None, before_commit=None, board_settings=None):
        """Pause all selected targets in a single committed ledger generation."""

        def change(value):
            if "connected" in value and authorize is None:
                raise ScheduleError("connected_policy_required")
            changed_rows = pause_target_rows(value, targets, authorize)
            if changed_rows:
                value["generation"] += 1
            return len(changed_rows)

        return self._run(
            change,
            write=True,
            before_commit=before_commit,
            definition_change=True,
            board_settings=board_settings,
        )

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
            row = _replace_editable_entry(value, row)
            if authorize is not None:
                authorize(value, row)
            self._resume_row(value, row, expected_revision, now, is_visible, replacement)
            value["generation"] += 1
            return row["revision"]

        return self._run(change, write=True, before_commit=before_commit, definition_change=True)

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

    @staticmethod
    def _claim_occurrence(
        identity_value,
        revision,
        *,
        manual=False,
        request=None,
        authorize=None,
        claim_id=None,
    ):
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
                claim=request["request_id"] if request is not None else claim_id or str(uuid4()),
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

        return change

    def claim(
        self,
        identity_value,
        revision,
        *,
        manual=False,
        request=None,
        authorize=None,
        before_commit=None,
        review_only=False,
    ):
        """Claim provider work or review the same state without reserving virtual work."""
        _off_loop()
        return self._run(
            self._claim_occurrence(
                identity_value, revision, manual=manual, request=request, authorize=authorize
            ),
            write=not review_only,
            before_commit=before_commit,
            occurrence=(identity_value, request["request_id"] if request is not None else None),
            candidates=partial(
                schedule_rows.note_board_ids_for_rotation_claim, occurrence=identity_value
            ),
        )

    @staticmethod
    def _finish_occurrence(captured, outcome, now, *, if_claimed=False):
        def change(value):
            entry = next(
                (entry for entry in value["entries"] if entry["id"] == captured["id"]), None
            )
            if (
                entry is None
                or entry["claim"] != captured["claim"]
                or entry["revision"] != captured["revision"]
            ):
                if if_claimed:
                    return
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

        return change

    def finish(self, captured, outcome, now, *, if_claimed=False):
        return self._run(
            self._finish_occurrence(captured, outcome, now, if_claimed=if_claimed),
            write=True,
            occurrence=(captured["id"], captured["claim"]),
            trim_missed=outcome not in ("blocked", "busy"),
        )

    def _finish_virtual_occurrence(
        self, captured, outcome, now, *, request, authorize, if_current=False
    ):
        def change(value):
            claim = self._claim_occurrence(
                captured["id"],
                captured["revision"] - 1,
                manual=request is not None,
                request=request,
                authorize=authorize,
                claim_id=captured["claim"],
            )
            try:
                current, _ = claim(value)
            except ScheduleError as error:
                if if_current and error.code == "stale_schedules":
                    return
                raise
            if current is None and if_current:
                return
            if current != captured:
                raise ScheduleError("stale_schedules")
            self._finish_occurrence(current, outcome, now)(value)

        return change

    def finish_uncommitted_virtual(self, captured, outcome, now, *, request, authorize):
        """Record a virtual failure only if its reviewed occurrence has not settled."""
        return self._run(
            self._finish_virtual_occurrence(
                captured, outcome, now, request=request, authorize=authorize, if_current=True
            ),
            write=True,
            occurrence=(captured["id"], captured["claim"]),
            trim_missed=outcome not in ("blocked", "busy"),
        )

    def settle_attached_publication(self, connection, captured, now, *, deferred=None):
        """Finish one exact occurrence, claiming virtual work only in this transaction."""
        schema = NOTE_LEDGER_SCHEMA
        value = self._read(
            connection,
            schema=schema,
            selected=("entries", False, captured["id"], "receipts", captured["claim"]),
        )
        value.pop("has_existing_data")
        reviewed = {kind: {row["id"] for row in value[kind]} for kind in ("entries", "receipts")}
        finish = (
            self._finish_occurrence(captured, "published", now)
            if deferred is None
            else self._finish_virtual_occurrence(
                captured, "published", now, request=deferred[0], authorize=deferred[1]
            )
        )
        finish(value)
        self._validate(value)
        self._write_state(
            connection,
            schedule_rows.write_settlement(
                connection, schema, value, encode, reviewed, retain_missed=True
            ),
            schema=schema,
        )
        self._before_commit(connection)
