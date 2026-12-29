"""Schedule rows owned by the registered History database."""

import hashlib
import json
from copy import deepcopy
from datetime import UTC, timedelta
from functools import partial
from pathlib import Path
from uuid import uuid4

from . import attribution_store, schedule_rows
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_settings import BoardSettingsError
from .domain.connected_scheduling import authorization_lapsed, pause_revoked
from .domain.history import HistoryError, identity
from .domain.scheduling import (
    LIMIT,
    ScheduleError,
    default_quiet,
    definition,
    demand_reservation,
    elapsed_reason,
    instant,
    pause_active,
    quiet_policy,
    recurrence_settlement,
    require_dispatchable,
    reservation_transition,
    reserves_instant,
    retain_missed,
    validate_timing,
    zone,
)
from .history_installation import HistoryInstallation
from .history_repository import _off_loop
from .schedule_schema import STATE_PAYLOAD_LIMIT

HISTORY_SCHEMA = "main"


def due_civil_bound(now):
    """Overselect civil times so the domain clock can resolve gaps and folds."""
    try:
        return (now.astimezone(UTC) + timedelta(days=1)).isoformat(timespec="minutes")[:16]
    except OverflowError:
        return "9999-12-31T23:59"


def note_rotation_reservations(ledger):
    if ledger is None:
        return frozenset()
    return frozenset(
        (row["id"], row["revision"], when)
        for row in ledger["entries"]
        if row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        and row["state"] in ("active", "claimed")
        and (when := instant(row["local"], row["zone"])) is not None
    )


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


def _schedule_history_error(error):
    if error.code in (
        "invalid_history_store",
        "unsupported_history_schema",
    ):
        return "invalid_schedule_store"
    if error.code in ("history_store_changed", "invalid_history_registration"):
        return "schedule_store_changed"
    return "schedules_unavailable"


class ScheduleStore:
    """Missing data stays uninitialized; corrupt data never becomes an empty list."""

    def __init__(self, path, *, history=None):
        self.path = Path(path)
        if not self.path.is_absolute() or str(self.path).startswith("\\\\"):
            raise ScheduleError("invalid_schedule_path")
        self.history = HistoryInstallation(self.path) if history is None else history
        if self.history._store._path != self.path:
            raise ScheduleError("invalid_schedule_store")
        self.marker = self.history._marker
        self.store_id = None

    def _connect(self, *, readonly=False):
        return self.history._store._connect(readonly=readonly)

    def demand_history_connection(self, connection, history_path):
        """Fence participant settlement to its registered History database."""
        path = next(
            (
                path
                for _, name, path in connection.execute("PRAGMA database_list")
                if name == HISTORY_SCHEMA
            ),
            None,
        )
        if self.path != history_path or path is None or Path(path) != self.path:
            raise ScheduleError("invalid_schedule_store")

    def read_target_in_transaction(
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
        receipt = original
        if virtual_note and original is not None:
            actor, identity = original
            receipt = schedule_rows.original_key(original_group, identity, actor)
        return self._read(
            connection,
            schema=HISTORY_SCHEMA,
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

    def read_note_editor(self, connection, entry, operation):
        """Review Note Board order and competing reservations with one exact frame."""
        receipt = None
        if operation is not None:
            actor, request_id = operation
            receipt = schedule_rows.original_key("note_receipts", request_id, actor)
        return self._read(
            connection,
            schema=HISTORY_SCHEMA,
            selected=("note_entries", True, entry, "note_receipts", receipt),
            candidates=partial(
                schedule_rows.note_reservation_ids, target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            ),
            metadata_group=schedule_rows.STATUS_METADATA,
        )

    def stage_schedule_changes(self, connection, ledger, before, updates, *, metadata_group=None):
        """Apply a reviewed change through the same row writer used by Schedule."""
        if before == updates:
            return
        ledger.update(updates, generation=ledger["generation"] + 1)
        ledger.pop("has_existing_data", None)
        self._validate(ledger, metadata_group=metadata_group)
        stored = schedule_rows.write_ordered_change(
            connection, HISTORY_SCHEMA, ledger, encode, before
        )
        self._write_state(connection, stored, schema=HISTORY_SCHEMA)

    def apply_virtual_note_change(
        self, connection, ledger, rows, receipts, *, hiding, reservation, due, editing=False
    ):
        """Verify and stage schedules in the transaction that owns Current and History."""
        if due is not None and (
            self.read_virtual_note_due_in_transaction(connection, due.before) != due.occurrences
            or note_rotation_reservations(ledger) != due.rotation_reservations
        ):
            raise ScheduleError("stale_note_history_state")
        if reservation is not None:
            demand_reservation(
                reservation, ledger.get("note_entries", ()), ledger["entries"], prefix="note_"
            )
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
        self.stage_schedule_changes(
            connection,
            ledger,
            before,
            updates,
            metadata_group=schedule_rows.STATUS_METADATA if editing else None,
        )
        if due is not None and due.displaced:
            for row, execution in due.displaced:
                if (
                    row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                    or row not in ledger["entries"]
                    or due.settled_at is None
                ):
                    raise ScheduleError("stale_note_history_state")
                # These losers cannot send. Adopt the exact occurrence through
                # the same reviewed writer, inside the winning frame transaction.
                self._settle_occurrence(
                    connection,
                    row["id"],
                    None,
                    self._displaced_rotation(row, execution, due.settled_at),
                )
            return True
        return bool(paused)

    @staticmethod
    def read_virtual_note_due_in_transaction(connection, before):
        """Bind the due row identities and digests to the eventual frame settlement."""
        return frozenset(
            schedule_rows.due_occurrences(
                connection, HISTORY_SCHEMA, before=before, virtual_note=True
            )
        )

    def initialize(self, *, connected=None, quiet=None, before_commit=None):
        _off_loop()
        try:
            if self.store_id is not None and not self.history._admit_existing():
                raise ScheduleError("schedule_store_changed")
            self.history.prepare_capture()

            def initialize(connection, _):
                if self._read_checked_state(connection, optional=True) is not None:
                    return False
                if self.store_id is not None:
                    raise ScheduleError("schedule_store_changed")
                value = {
                    "store_id": str(uuid4()),
                    "generation": 0,
                    "entries": [],
                    "quiet": default_quiet(),
                    "receipts": [],
                }
                if connected is not None:
                    value["connected"] = connected
                    value["quiet"] = quiet_policy(quiet)
                self._validate(value)
                connection.execute(
                    "INSERT INTO main.schedule_registration VALUES(1,?)", (value["store_id"],)
                )
                self._save(connection, value, insert=True)
                if before_commit is not None:
                    before_commit()
                return True

            created = self.history.repository._run(initialize, write=True, original_only=True)
            result = self.snapshot()
            if created:
                from .refresh_changes import changed

                changed(self, "schedules")
            return result
        except HistoryError as error:
            raise ScheduleError(_schedule_history_error(error)) from None

    def read_identity_in_transaction(self, connection):
        """Verify the bound ledger identity without expanding occurrences or originals."""
        metadata = self._read_checked_state(connection)
        store_id = identity(metadata["store_id"])
        self._check_store_id(store_id)
        return store_id

    def _read_checked_state(self, connection, *, optional=False):
        history_identity = connection.execute(
            "SELECT store_id FROM main.state WHERE singleton=1"
        ).fetchone()
        try:
            expected = self.history._read_registration()
        except HistoryError, OSError:
            raise ScheduleError("schedule_store_changed") from None
        if history_identity != (expected,):
            raise ScheduleError("schedule_store_changed")
        rows = connection.execute(
            "SELECT singleton,CASE WHEN length(CAST(payload AS BLOB))<=? THEN payload END,"
            "digest FROM main.schedule_state LIMIT 2",
            (STATE_PAYLOAD_LIMIT,),
        ).fetchall()
        registration = connection.execute(
            "SELECT singleton,store_id FROM main.schedule_registration LIMIT 2"
        ).fetchall()
        if optional and not rows and not registration:
            if connection.execute(
                "SELECT EXISTS(SELECT 1 FROM main.schedule_definitions) "
                "OR EXISTS(SELECT 1 FROM main.schedule_occurrences) "
                "OR EXISTS(SELECT 1 FROM main.schedule_originals)"
            ).fetchone() != (0,):
                raise ScheduleError("invalid_schedule_store")
            return None
        if (
            len(rows) != 1
            or type(rows[0][0]) is not int
            or rows[0][0] != 1
            or type(rows[0][1]) is not str
            or hashlib.sha256(rows[0][1].encode()).hexdigest() != rows[0][2]
        ):
            raise ScheduleError("invalid_schedule_store")
        state = json.loads(rows[0][1], object_pairs_hook=pairs)
        if not isinstance(state, dict) or registration != [(1, state.get("store_id"))]:
            raise ScheduleError("schedule_store_changed")
        return state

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
        optional=False,
    ):
        state = self._read_checked_state(connection, optional=optional)
        if state is None:
            if self.store_id is not None:
                raise ScheduleError("schedule_store_changed")
            return None
        value, has_existing_data = schedule_rows.read_rows(
            connection,
            schema,
            state,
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
        if self.store_id is not None and self.store_id != store_id:
            raise ScheduleError("schedule_store_changed")
        self.store_id = store_id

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
                metadata=metadata_group in ("note_entries", schedule_rows.STATUS_METADATA),
            )
            if {entry["id"] for entry in entries}.intersection(row["id"] for row in notes):
                raise ScheduleError("invalid_schedule_store")
            ScheduleStore._validate_note_originals(value["note_receipts"])
        optional = {"source_generation"}
        if "connected" in value:
            optional.update(
                (
                    "ownership",
                    "board_saver",
                    "saved_board_id",
                    "rotation_savers",
                    "saved_rotation_id",
                )
            )
        for entry in entries:
            if type(entry) is not dict:
                raise ScheduleError("invalid_schedule_store")
            metadata_entries = metadata_group == "entries" or (
                metadata_group == schedule_rows.STATUS_METADATA and "definition_id" in entry
            )
            content_fields = (
                {"content_kind", "definition_id"} if metadata_entries else {"message", "options"}
            )
            allowed = optional | {"approval_fingerprint"} if metadata_entries else optional
            if set(entry) - allowed != content_fields | {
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
            if "saved_board_id" in entry:
                identity(entry["saved_board_id"])
                if "board_saver" not in entry or "source_generation" in entry:
                    raise ScheduleError("invalid_schedule_store")
            if "saved_rotation_id" in entry:
                identity(entry["saved_rotation_id"])
                if "source_generation" not in entry:
                    raise ScheduleError("invalid_schedule_store")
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
        before_commit=None,
        selected=None,
        candidates=None,
        occurrence=None,
        trim_missed=False,
        definition_change=False,
        board_settings=None,
        metadata_group=None,
        allow_uninitialized=False,
    ):
        _off_loop()
        if occurrence is not None:
            entry, original = occurrence
            selected = ("entries", False, entry, "receipts", original)

        def prepare(connection):
            if write:
                attribution_store.prepare(connection)

        def apply(connection, _):
            if board_settings is not None:
                store, _ = board_settings
                store.demand_publication(connection, self.path)
            value = self._read(
                connection,
                selected=selected,
                candidates=candidates,
                metadata_group=metadata_group,
                optional=True,
            )
            if value is None:
                if board_settings is not None:
                    # An unregistered ledger has no occurrences to pause. Keep the
                    # settings commit under the same publication transaction and fence.
                    store, intent = board_settings
                    store.settle_visibility(connection, intent)
                    self._before_commit(connection)
                    if before_commit is not None:
                        before_commit()
                    return 0, False
                if allow_uninitialized:
                    return {"state": "uninitialized"}, False
                raise ScheduleError("schedules_unavailable")
            if occurrence is not None or (definition_change and selected is not None):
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
                    store, intent = board_settings
                    store.settle_visibility(connection, intent)
                if before is not None:
                    if value["generation"] != original_generation:
                        self._validate(value, metadata_group=metadata_group)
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
            return result, write and (before is None or value["generation"] != original_generation)

        try:
            if not self.history._admit_existing():
                if board_settings is None and allow_uninitialized and self.store_id is None:
                    return {"state": "uninitialized"}
                else:
                    raise ScheduleError(
                        "schedule_store_changed"
                        if self.store_id is not None
                        else "schedules_unavailable"
                    )
            result, notify = self.history.repository._run(
                apply, write=write, prepare=prepare, original_only=True
            )
            if notify:
                from .refresh_changes import changed

                changed(self, "schedules")
            if write:
                self._after_commit()
            return result
        except BoardSettingsError as error:
            raise ScheduleError(error.code) from None
        except ScheduleError:
            raise
        except HistoryError as error:
            raise ScheduleError(_schedule_history_error(error)) from None
        except OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError:
            raise ScheduleError("schedules_unavailable") from None

    def _persist_change(self, connection, value, *, schema="main"):
        self._validate(value)
        self._save(connection, value, schema=schema)

    @staticmethod
    def _save(connection, value, *, insert=False, schema="main"):
        if schema not in (HISTORY_SCHEMA,):
            raise ScheduleError("invalid_schedule_store")
        stored = schedule_rows.write_rows(connection, schema, value, encode)
        ScheduleStore._write_state(connection, stored, insert=insert, schema=schema)

    @staticmethod
    def _write_state(connection, stored, *, insert=False, schema="main"):
        payload = encode(stored)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        if insert:
            cursor = connection.execute(
                f"INSERT INTO {schema}.schedule_state VALUES(1,?,?)", (payload, digest)
            )  # noqa: S608 -- admitted schema names
        else:
            cursor = connection.execute(
                f"UPDATE {schema}.schedule_state SET payload=?,digest=? WHERE singleton=1",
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

    def read_privacy_candidates(self, groups, kind, source):
        """Validate the selected occurrences of both products against one ledger manifest."""
        return self._snapshot(
            (None, False, None, None, None),
            candidates=partial(
                schedule_rows.privacy_review_ids, groups=groups, kind=kind, source=source
            ),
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
            candidates=partial(schedule_rows.target_occurrence_ids, targets=targets),
        )

    def read_status_targets(self, targets):
        """Read active and suspended Schedule metadata without opening any definitions."""
        return self._snapshot(
            (None, False, None, None, None),
            candidates=partial(schedule_rows.target_occurrence_ids, targets=targets, status=True),
            metadata_group=schedule_rows.STATUS_METADATA,
        )

    def read_active_virtual_note(self):
        """Read virtual Note Boards and Rotations in one verified Schedule transaction."""
        return self.read_active_targets((VIRTUAL_NOTE_PLAYBACK_TARGET_ID,))

    def _snapshot(self, selected, *, candidates=None, metadata_group=None):
        return self._run(
            lambda value: {"state": "ready", **value},
            selected=selected,
            candidates=candidates,
            metadata_group=metadata_group,
            allow_uninitialized=True,
        )

    def _before_commit(self, _connection):
        """Synthetic abrupt-exit seam; never used to interrupt real stores."""

    def remove_target(self, target_id):
        """Delete all schedule states for a removed board, preserving other targets."""
        _off_loop()

        def change(value):
            remaining = [row for row in value["entries"] if row["target_id"] != target_id]
            if len(remaining) != len(value["entries"]):
                value["entries"] = remaining
                value["generation"] += 1

        self._run(change, write=True, definition_change=True, allow_uninitialized=True)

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
                if "connected" in value:
                    if authorize is None:
                        raise ScheduleError("connected_policy_required")
                elif authorize is not None or before_commit is None:
                    # Only the native administrator's final HA lease/role
                    # recheck can admit a batch on an unprovisioned store.
                    raise ScheduleError("blocked")
                if request.get("confirm") is not True:
                    raise ScheduleError("invalid_schedule_request")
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
                if request["op"] in ("edit", "delete", "resume", "reauthorize") and entry is None:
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
                elif request["op"] == "reauthorize":
                    if "connected" not in value or authorize is None or decorate is None:
                        raise ScheduleError("connected_policy_required")
                    decorate(entry)
                    entry["revision"] += 1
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
                    transition = reservation_transition(entry, fields["local"], timezone, now)
                    if entry is None:
                        identity(request["id"])
                        entry = {"id": request["id"], "series_id": request["id"], "revision": 0}
                        value["entries"].append(entry)
                    entry.update(
                        fields | transition,
                        zone=timezone,
                        reason="",
                        claim=None,
                        revision=entry["revision"] + 1,
                    )
                    demand_reservation(entry, value["entries"], value.get("note_entries", ()))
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

        return self._run_editor(change, request.get("id"), request["request_id"], before_commit)

    def _run_editor(self, change, entry, original, before_commit):
        # Selection runs under the existing writer lock. Keep all ordered metadata
        # for capacity and response projection, including sibling target witnesses.
        return self._run(
            change,
            write=True,
            before_commit=before_commit,
            definition_change=True,
            selected=("entries", True, entry, "receipts", original),
            candidates=partial(
                schedule_rows.target_occurrence_ids,
                targets=(VIRTUAL_NOTE_PLAYBACK_TARGET_ID,),
                status=True,
            ),
            metadata_group=schedule_rows.STATUS_METADATA,
        )

    def pause_revoked_schedules(self, roles, before_commit):
        """Open definitions only for active rows whose computer lost its grant."""
        metadata = self.read_entries_metadata().get("entries", [])
        # A claimed recurring occurrence may still produce an active successor.
        # Let settlement finish and review again, never rewrite its claim.
        complete = not any(row["state"] == "claimed" for row in metadata)
        affected = [
            row["id"]
            for row in metadata
            if row["state"] == "active" and authorization_lapsed(row, roles)
        ]
        if not affected:
            return complete

        def change(value):
            rows = value["entries"]
            updated = pause_revoked(rows, roles)
            if rows == updated:
                return
            for row, reviewed in zip(rows, updated, strict=True):
                if row != reviewed:
                    reviewed["revision"] += 1
            value.update(entries=updated, generation=value["generation"] + 1)

        self._run(
            change,
            selected=(None, False, None, None, None),
            candidates=lambda _connection, _schema: affected,
            write=True,
            definition_change=True,
            before_commit=before_commit,
        )
        return complete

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

    @staticmethod
    def _resume_row(value, row, expected_revision, now, is_visible, replacement):
        if row["revision"] != expected_revision:
            raise ScheduleError("stale_schedules")
        if is_visible is None or not is_visible(row["target_id"]):
            raise ScheduleError("target_unavailable")
        transition = reservation_transition(row, replacement, row["zone"], now, resume=True)
        row.update(transition, revision=row["revision"] + 1)
        demand_reservation(row, value["entries"], value.get("note_entries", ()))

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
            require_dispatchable(entry, manual=manual)
            if entry["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                when = instant(entry["local"], entry["zone"])
                if when is not None and any(
                    reserves_instant(row, when) for row in value.get("note_entries", ())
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
                    reason = elapsed_reason(entry, local, outcome)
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

    def finish_uncommitted_virtual(
        self, captured, outcome, now, *, request, authorize, before_commit=None
    ):
        """Record a virtual failure only if its reviewed occurrence has not settled."""
        return self._run(
            self._finish_virtual_occurrence(
                captured, outcome, now, request=request, authorize=authorize, if_current=True
            ),
            write=True,
            before_commit=before_commit,
            occurrence=(captured["id"], captured["claim"]),
            trim_missed=outcome not in ("blocked", "busy"),
        )

    def _displaced_rotation(self, row, execution, now):
        def finish(value):
            captured, _ = self._claim_occurrence(
                row["id"],
                row["revision"],
                authorize=execution.authorize if execution is not None else None,
            )(value)
            self._finish_occurrence(captured, "schedule_conflict", now)(value)

        return finish

    def settle_publication_in_transaction(
        self, connection, captured, now, *, deferred=None, outcome="published"
    ):
        """Finish one exact occurrence, claiming virtual work only in this transaction."""
        finish = (
            self._finish_occurrence(captured, outcome, now)
            if deferred is None
            else self._finish_virtual_occurrence(
                captured, outcome, now, request=deferred[0], authorize=deferred[1]
            )
        )
        self._settle_occurrence(connection, captured["id"], captured["claim"], finish)

    def _settle_occurrence(self, connection, occurrence, claim, finish):
        schema = HISTORY_SCHEMA
        value = self._read(
            connection, schema=schema, selected=("entries", False, occurrence, "receipts", claim)
        )
        value.pop("has_existing_data")
        reviewed = {kind: {row["id"] for row in value[kind]} for kind in ("entries", "receipts")}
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
