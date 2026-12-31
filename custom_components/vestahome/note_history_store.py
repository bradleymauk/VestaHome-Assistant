"""Coordinate Board Settings, Current, History and Schedule for virtual Note."""

import asyncio
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from .board_settings_store import BoardSettingsStore
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_settings import BoardSettingsError
from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.message import NoteMessage
from .domain.scheduling import ScheduleError
from .history_publication import settle_publication
from .note_playground import NotePlayground
from .note_target_settings import read_target, write_target
from .publication_originals import read_revision, retain_revision
from .schedule_store import due_civil_bound, note_rotation_reservations
from .virtual_board_current import read_frame, write_frame


@dataclass(frozen=True, slots=True, repr=False)
class DueNoteOccurrences:
    before: str
    occurrences: frozenset[tuple[str, str, str]]
    rotation_reservations: frozenset[tuple[str, int, datetime]]
    displaced: tuple[tuple[dict, object | None], ...] = ()
    settled_at: datetime | None = None
    on_missed: Callable[[tuple[str, ...]], None] | None = None

    def demand_reservations(self, entries, observed):
        """Reject stale winners after either side of a collision changed."""
        if not self.occurrences:
            return
        captured = note_rotation_reservations(
            {"entries": [row for row in entries if row["state"] == "active"]}
        )
        if {row for row in captured if row[2] <= observed} != {
            row for row in self.rotation_reservations if row[2] <= observed
        }:
            raise ScheduleError("stale_note_history_state")


def read_note_state(connection, state):
    preferences = read_target(connection)
    current = read_frame(connection, "Note")
    if preferences is None and current is None:
        return None
    if preferences is None or current is None or preferences[0] != state.store_id:
        raise HistoryError("invalid_history_store")
    return preferences[1] | {"frame": current[0].to_data()}


def _empty_note_state():
    return {"revision": 0, "schedule_revision": 0, "frame": NoteMessage.blank().to_data()}


def validate_backup_binding(connection, state, ledger):
    """Validate the Note row and exact target originals under the publication snapshot."""
    data = read_note_state(connection, state)
    if data is not None or "note_entries" in ledger:
        _bound_note_data(data or {}, ledger)
    return BoardSettingsStore.backup_snapshot(connection)


def _bound_note_data(data, ledger, *, schedule_metadata=False):
    if (
        data.get("schedule_ledger") != ledger.get("store_id")
        or "store_id" not in ledger
        or data.get("schedules")
        or "schedule_receipts" in data
    ):
        raise HistoryError("invalid_note_schedule_ledger")
    reviewed = data | {
        "schedules": ledger.get("note_entries", []),
        "schedule_receipts": ledger.get("note_receipts", []),
    }
    NotePlayground.validate_storage(reviewed, schedule_metadata=schedule_metadata)
    return reviewed


async def open_installed_note(
    service,
    *,
    activity=None,
    action_provider=None,
    publication_activity=None,
    publication_status=None,
):
    """Bind the installed virtual board to the registered publication store."""
    history = service._history_owner()
    schedules = service._schedules

    def select():
        if schedules is None or schedules.path != history._store._path:
            raise HistoryError("invalid_note_schedule_ledger")
        history.prepare_capture()
        repository = history.repository
        adapter = NoteHistoryStore(repository, schedules, execute=service._call)
        data = repository._run(read_note_state)
        ledger = schedules.read_snapshot()
        if data is not None:
            _bound_note_data(data, ledger)
        elif "note_entries" in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        if "store_id" not in ledger:
            schedules.initialize()
        return adapter, data is None

    adapter, needs_binding = await service.async_startup_read(select)
    if needs_binding:
        await service._call(adapter.initialize_note_target)
    owner = NotePlayground(
        adapter,
        activity=activity,
        action_provider=action_provider,
        publication_activity=publication_activity,
        publication_status=publication_status,
    )
    await adapter.async_load()
    return owner


class UnavailableNoteStore:
    """Refuse every read when the installed participant could not be verified."""

    async def async_load(self, *args, **kwargs):
        raise HistoryError("invalid_note_schedule_ledger")

    async_load_current = async_load
    async_load_preferences = async_load
    async_load_for_dispatch = async_load
    async_load_schedule_read = async_load
    async_load_schedule_edit = async_load
    async_read_current_original = async_load


class NoteHistoryStore:
    """Persist typed Note state on the shared History and Schedule transaction."""

    def __init__(self, repository, schedule_ledger, *, execute=asyncio.to_thread):
        if schedule_ledger is None or schedule_ledger.path != repository._path:
            raise HistoryError("invalid_note_schedule_ledger")
        self._repository = repository
        self._schedule_ledger = schedule_ledger
        self._execute = execute
        self._observed = None

    async def async_load(self):
        def load(connection, state):
            return self._read(connection, state)

        payload, _, data = await self._execute(
            partial(self._repository._run, load, prepare=self._prepare)
        )
        self._remember(payload, data)
        return data

    def _require_binding(self, connection, data):
        try:
            identity = self._schedule_ledger.read_identity_in_transaction(connection)
        except OSError, ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None
        if data.get("schedule_ledger") != identity:
            raise HistoryError("invalid_note_schedule_ledger")

    def _read_current(self, connection, state):
        data = read_note_state(connection, state) or {}
        self._require_binding(connection, data)
        return data

    async def async_load_current(self):
        return await self._execute(
            partial(self._repository._run, self._read_current, prepare=self._prepare)
        )

    def _preferences(self, connection, state):
        row = read_target(connection)
        if row is None or row[0] != state.store_id:
            raise HistoryError("invalid_history_store")
        self._require_binding(connection, row[1])
        return row[1]

    async def async_load_preferences(self):
        return await self._execute(
            partial(self._repository._run, self._preferences, prepare=self._prepare)
        )

    async def async_load_for_dispatch(self, now, *, review_active=False):
        before = due_civil_bound(now)

        def load(connection, state):
            self._schedule_ledger.read_identity_in_transaction(connection)
            candidates = self._schedule_ledger.read_target_due_in_transaction(connection, before)
            if not candidates and not review_active:
                return None, None, None
            payload, ledger, data = self._read(
                connection, state, rotations=bool(candidates), include_originals=False
            )
            due = DueNoteOccurrences(before, candidates, note_rotation_reservations(ledger))
            return payload, data, due

        payload, data, due = await self._execute(
            partial(self._repository._run, load, prepare=self._prepare)
        )
        self._remember(payload, data)
        return data, due

    async def async_read_original(self, owner):
        """Read one exact owner key without loading any Schedule or Current data."""
        return await self._read_original_snapshot(owner, include_current=False)

    async def async_read_current_original(self, owner):
        """Read Current and its exact original from one admitted SQLite snapshot."""
        return await self._read_original_snapshot(owner, include_current=True)

    async def _read_original_snapshot(self, owner, *, include_current):
        prepare = self._prepare if include_current else None

        def read(connection, state):
            if include_current:
                current = self._read_current(connection, state)
                return current, self._read_original(connection, owner)
            return self._read_original(connection, owner)

        return await self._execute(partial(self._repository._run, read, prepare=prepare))

    def _read_original(self, connection, owner):
        try:
            settings = BoardSettingsStore.read_target_original(connection, owner)
        except BoardSettingsError:
            raise HistoryError("invalid_history_store") from None
        publication = read_revision(connection, owner)
        if settings is not None and publication is not None:
            raise HistoryError("invalid_history_store")
        return settings if settings is not None else publication

    async def async_load_schedule_read(self, *, entry=None, original=None, metadata=False):
        """Read Schedule data without replacing the snapshot held by a writer."""

        def load(connection, state):
            payload = read_note_state(connection, state)
            try:
                ledger = self._schedule_ledger.read_target_in_transaction(
                    connection,
                    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    entry=entry,
                    original=original,
                    metadata=metadata,
                )
            except ScheduleError:
                raise HistoryError("invalid_note_schedule_ledger") from None
            return _bound_note_data(payload or {}, ledger, schedule_metadata=metadata)

        return await self._execute(partial(self._repository._run, load, prepare=self._prepare))

    async def async_load_schedule_edit(self, entry, operation):
        """Keep the exact read scope so the commit can recheck its witnesses."""
        edit = (entry, operation)

        def load(connection, state):
            return self._read(connection, state, edit=edit)

        payload, _, data = await self._execute(
            partial(self._repository._run, load, prepare=self._prepare)
        )
        self._remember(payload, data, edit)
        return data

    def _remember(self, payload, data, edit=None):
        self._observed = (deepcopy(payload), data["schedules"] if data is not None else [], edit)

    async def async_save_with_history(
        self,
        data,
        captures,
        *,
        before_commit=None,
        reservation=None,
        dispatch_due=None,
        startup_clear=None,
        rotation=None,
        activity=(),
        original=None,
        permit_original=None,
        replacement=None,
        publication_base=None,
    ):
        if "receipts" in data:
            raise HistoryError("invalid_history_store")
        expected = (publication_base, [], None) if publication_base is not None else self._observed
        previous, previous_rows, edit = expected or (None, [], None)
        NotePlayground.validate_storage(data, original=original, schedule_metadata=edit is not None)
        previous_data = previous or {}
        previous_schedule_revision = (
            NotePlayground.schedule_revision(previous_data) if previous is not None else 0
        )
        scopes = ("note_history",) if captures else ()
        if (
            data["visible"] != previous_data.get("visible", True)
            or data["schedules"] != previous_rows
            or NotePlayground.schedule_revision(data) != previous_schedule_revision
        ):
            scopes += ("note_schedules",)
        if data["visible"] != previous_data.get("visible", True) or data.get(
            "profile"
        ) != previous_data.get("profile"):
            scopes += ("boards",)
        if (
            data["revision"] != (previous_data.get("revision") or 0)
            or data["visible"] != previous_data.get("visible", True)
            or data.get("profile") != previous_data.get("profile")
        ):
            scopes += ("note_current",)
        hiding = previous_data.get("visible", True) and not data["visible"]
        if startup_clear is not None and (
            not hiding or startup_clear[0].path != self._repository._path
        ):
            raise HistoryError("stale_note_history_state")

        if any(record.summary.target_id != NOTE_HISTORY_TARGET for record in captures):
            raise HistoryError("invalid_history_record")

        if publication_base is not None and (
            "note_schedules" in scopes
            or "boards" in scopes
            or data.get("schedule_receipts")
            or reservation is not None
            or dispatch_due is not None
            or startup_clear is not None
        ):
            raise HistoryError("stale_note_history_state")

        misses = ()

        def settle_schedule(connection, state):
            nonlocal scopes, misses
            check_reservations = dispatch_due is not None and bool(dispatch_due.occurrences)
            previous, ledger, _ = self._read(
                connection,
                state,
                rotations=hiding or reservation is not None or check_reservations,
                include_originals=dispatch_due is None,
                edit=edit,
            )
            if expected is None or previous != expected[0]:
                raise HistoryError("stale_note_history_state")
            if edit is not None and ledger["note_entries"] != previous_rows:
                raise HistoryError("stale_note_history_state")
            try:
                changed, misses = self._schedule_ledger.apply_virtual_note_change(
                    connection,
                    ledger,
                    data["schedules"],
                    data.get("schedule_receipts", []) if dispatch_due is None else None,
                    hiding=hiding,
                    reservation=reservation,
                    due=dispatch_due,
                    editing=edit is not None,
                )
            except ScheduleError as error:
                if error.code == "stale_note_history_state":
                    raise HistoryError("stale_note_history_state") from None
                raise
            if changed:
                scopes += ("schedules",)
            if startup_clear is not None:
                store, previous_intent, intent = startup_clear
                store.settle_hidden_note_startup(connection, previous_intent, intent)
            return ledger

        def write_current(connection, state):
            if publication_base is None:
                ledger = settle_schedule(connection, state)
            else:
                # The binding and all target revisions, including Schedule,
                # are fenced without decoding unrelated occurrences or receipts.
                if self._read_current(connection, state) != publication_base:
                    raise HistoryError("stale_note_history_state")
                ledger = {"store_id": publication_base["schedule_ledger"]}
            if original is not None:
                if self._read_original(connection, original["owner"]) is not None:
                    raise HistoryError("stale_note_history_state")
                if "kind" in original:
                    try:
                        BoardSettingsStore.retain_target_original(connection, original)
                    except BoardSettingsError:
                        raise HistoryError("history_unavailable") from None
                else:
                    retain_revision(connection, original)
            # Both paths above compared the full reviewed snapshot under this write lock.
            return self._write_state(
                connection,
                state,
                self._playground_state(data, ledger),
                previous=NoteMessage.from_data(previous_data["frame"]),
            )

        def refresh():
            if misses and dispatch_due.on_missed is not None:
                dispatch_due.on_missed(misses)
            return scopes

        save = partial(
            settle_publication,
            self._repository,
            write_current,
            captures=captures,
            prepare=self._prepare,
            before_commit=before_commit,
            refresh_scope=refresh,
            rotation=rotation,
            replacement=replacement,
            activity=activity,
            original=permit_original,
        )
        await self._execute(save)

    def initialize_note_target(self):
        """Bind blank Note Current to the shared Schedule store."""

        def initialize(connection, state):
            ledger = self._read_ledger(connection)
            payload = read_note_state(connection, state)
            if payload is not None:
                _bound_note_data(payload, ledger)
                return
            if ledger["note_entries"] or ledger["note_receipts"]:
                raise HistoryError("invalid_note_schedule_ledger")
            self._write_state(
                connection, state, self._playground_state(_empty_note_state(), ledger)
            )
            self._repository._advance(connection, state, state.revision)

        self._repository._run(initialize, write=True, prepare=self._prepare)

    def _read(self, connection, state, *, rotations=False, include_originals=True, edit=None):
        payload = read_note_state(connection, state)
        data = payload or {}
        if edit is not None:
            try:
                ledger = self._schedule_ledger.read_note_editor(connection, *edit)
            except ScheduleError:
                raise HistoryError("invalid_note_schedule_ledger") from None
            return payload, ledger, _bound_note_data(data, ledger, schedule_metadata=True)
        ledger = self._read_ledger(
            connection, rotations=rotations, include_originals=include_originals
        )
        data = _bound_note_data(data, ledger)
        return payload, ledger, data

    def _prepare(self, connection):
        try:
            self._schedule_ledger.demand_history_connection(connection, self._repository._path)
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    def _read_ledger(self, connection, *, rotations=False, include_originals=True):
        try:
            return self._schedule_ledger.read_target_in_transaction(
                connection,
                VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                include_originals=include_originals,
                reservations_for=VIRTUAL_NOTE_PLAYBACK_TARGET_ID if rotations else None,
            )
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    @staticmethod
    def _playground_state(data, ledger):
        result = data | {"schedule_ledger": ledger["store_id"]}
        result.pop("schedules", None)
        result.pop("schedule_receipts", None)
        return result

    @staticmethod
    def _write_state(connection, state, data, *, previous=None):
        frame, *_ = NotePlayground.validate_storage(data)
        changed = write_frame(connection, frame, previous=previous)
        write_target(connection, state.store_id, data)
        return changed
