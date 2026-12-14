"""Coordinate Board Settings, Current, History and Schedule for virtual Note."""

import asyncio
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from .board_settings_store import ATTACHED_SCHEMA, BoardSettingsStore
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_settings import BoardSettingsError
from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.message import NoteMessage
from .domain.scheduling import ScheduleError
from .history_publication import settle_publication
from .note_playground import NotePlayground
from .note_target_settings import read_target, write_target
from .publication_originals import PublicationOriginals
from .schedule_store import due_civil_bound, note_rotation_reservations
from .virtual_board_current import read_frame, write_frame


@dataclass(frozen=True, slots=True)
class DueNoteOccurrences:
    before: str
    occurrences: frozenset[tuple[str, str, str]]
    rotation_reservations: frozenset[datetime]


def read_note_state(connection, state):
    preferences = (
        read_target(connection, ATTACHED_SCHEMA)
        if any(row[1] == ATTACHED_SCHEMA for row in connection.execute("PRAGMA database_list"))
        else None
    )
    current = read_frame(connection, "Note")
    if preferences is None and current is None:
        return None
    if preferences is None or current is None or preferences[0] != state.store_id:
        raise HistoryError("invalid_history_store")
    return preferences[1] | {"frame": current[0].to_data()}


def _empty_note_state():
    return {"revision": 0, "frame": NoteMessage.blank().to_data(), "schedules": []}


def validate_backup_binding(repository, state, ledger, settings):
    """Validate the stopped or copied participants without changing any store."""
    if state is None:
        snapshot = settings.backup_snapshot()
        if "note_entries" in ledger or snapshot is not None and snapshot[1] is not None:
            raise HistoryError("invalid_note_schedule_ledger")
        return
    data = repository._run(
        read_note_state,
        prepare=lambda connection: settings.attach_note_target(connection, repository._path),
    )
    if data is None and "note_entries" not in ledger:
        return
    _bound_note_data(data or {}, ledger)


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
    """Bind the installed virtual board to fresh or restored shared stores."""
    history = service._history_owner()
    schedules = service._schedules

    def select():
        ledger = schedules.read_snapshot()
        try:
            repository = history.repository
        except HistoryError:
            if "note_entries" in ledger:
                history.validate_startup()
            else:
                history.prepare_capture()
            repository = history.repository
        repository.validate_startup()
        adapter = NoteHistoryStore(repository, schedules, execute=service._call)
        data = repository._run(read_note_state, prepare=adapter._prepare_settings)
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


class NoteHistoryStore:
    """Persist typed Note state on the shared History and Schedule transaction."""

    def __init__(self, repository, schedule_ledger=None, *, execute=asyncio.to_thread):
        self._repository = repository
        self._settings = BoardSettingsStore.for_content(repository._path.parent)
        self._publications = PublicationOriginals(repository._path.parent)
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

    async def async_load_current(self):
        def load(connection, state):
            if self._schedule_ledger is None or self._schedule_ledger.store_id is None:
                return self._read(connection, state)[2]
            try:
                identity = self._schedule_ledger.read_attached_identity(connection)
            except OSError, ScheduleError:
                raise HistoryError("invalid_note_schedule_ledger") from None
            data = read_note_state(connection, state) or {}
            if (
                data.get("schedule_ledger") != identity
                or "schedules" in data
                or "schedule_receipts" in data
            ):
                raise HistoryError("invalid_note_schedule_ledger")
            return data

        return await self._execute(partial(self._repository._run, load, prepare=self._prepare))

    async def async_load_for_dispatch(self, now, *, review_active=False):
        if self._schedule_ledger is None:
            return None, None
        before = due_civil_bound(now)

        def load(connection, state):
            self._schedule_ledger.read_attached_identity(connection)
            candidates = self._schedule_ledger.attached_virtual_note_due(connection, before)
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
        joined = False

        def prepare(connection):
            nonlocal joined
            self._prepare_settings(connection)
            joined = self._publications.attach_if_present(connection)

        def read(connection, _state):
            return self._read_original(connection, owner, joined)

        return await self._execute(partial(self._repository._run, read, prepare=prepare))

    def _read_original(self, connection, owner, publication_joined):
        try:
            settings = (
                self._settings.read_target_original(connection, ATTACHED_SCHEMA, owner)
                if any(
                    row[1] == ATTACHED_SCHEMA for row in connection.execute("PRAGMA database_list")
                )
                else None
            )
        except BoardSettingsError:
            raise HistoryError("invalid_history_store") from None
        publication = (
            self._publications.read_revision_attached(connection, owner)
            if publication_joined
            else None
        )
        if settings is not None and publication is not None:
            raise HistoryError("invalid_history_store")
        return settings if settings is not None else publication

    async def async_load_schedule_metadata(self):
        if self._schedule_ledger is None:
            return None
        return await self.async_load_schedule_read(metadata=True)

    async def async_load_schedule_read(self, *, entry=None, original=None, metadata=False):
        """Read Schedule data without replacing the snapshot held by a writer."""
        if self._schedule_ledger is None:
            return await self.async_load()

        def load(connection, state):
            payload = read_note_state(connection, state)
            try:
                ledger = self._schedule_ledger.read_attached_target(
                    connection,
                    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    content_kind="board",
                    entry=entry,
                    original=original,
                    metadata=metadata,
                )
            except ScheduleError:
                raise HistoryError("invalid_note_schedule_ledger") from None
            return _bound_note_data(payload or {}, ledger, schedule_metadata=metadata)

        return await self._execute(partial(self._repository._run, load, prepare=self._prepare))

    def _remember(self, payload, data):
        self._observed = (deepcopy(payload), data["schedules"] if data is not None else [])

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
    ):
        if "receipts" in data:
            raise HistoryError("invalid_history_store")
        proof = {} if original is None else {"receipts": [original]}
        NotePlayground.validate_storage(data | proof)
        expected = self._observed
        previous, previous_rows = expected or (None, [])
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
            or data["favorite"] != previous_data.get("favorite", False)
            or data.get("profile") != previous_data.get("profile")
        ):
            scopes += ("note_current",)
        hiding = previous_data.get("visible", True) and not data["visible"]
        if startup_clear is not None and (
            not hiding
            or self._schedule_ledger is None
            or startup_clear[0].path != self._settings.path
        ):
            raise HistoryError("stale_note_history_state")

        if any(record.summary.target_id != NOTE_HISTORY_TARGET for record in captures):
            raise HistoryError("invalid_history_record")

        publication_joined = False

        def prepare(connection):
            nonlocal publication_joined
            self._prepare(connection, create=expected is not None and expected[0] is None)
            if original is not None:
                if "kind" not in original:
                    self._publications.ensure()
                publication_joined = self._publications.attach_if_present(connection)

        def write_current(connection, state):
            nonlocal scopes
            check_reservations = dispatch_due is not None and bool(dispatch_due.occurrences)
            previous, ledger, _ = self._read(
                connection,
                state,
                rotations=hiding or reservation is not None or check_reservations,
                include_originals=dispatch_due is None,
            )
            if expected is None or previous != expected[0]:
                raise HistoryError("stale_note_history_state")
            if ledger is not None:
                try:
                    paused = self._schedule_ledger.apply_virtual_note_change(
                        connection,
                        ledger,
                        data["schedules"],
                        data.get("schedule_receipts", []) if dispatch_due is None else None,
                        hiding=hiding,
                        reservation=reservation,
                        due=dispatch_due,
                    )
                except ScheduleError as error:
                    if error.code == "stale_note_history_state":
                        raise HistoryError("stale_note_history_state") from None
                    raise
                if paused:
                    scopes += ("schedules",)
            elif dispatch_due is not None or data["schedules"] or data.get("schedule_receipts"):
                raise HistoryError("stale_note_history_state")
            if startup_clear is not None:
                store, previous_intent, intent = startup_clear
                store.settle_hidden_note_startup(connection, previous_intent, intent)
            if original is not None:
                if (
                    self._read_original(connection, original["owner"], publication_joined)
                    is not None
                ):
                    raise HistoryError("stale_note_history_state")
                if "kind" in original:
                    try:
                        self._settings.retain_target_original(connection, ATTACHED_SCHEMA, original)
                    except BoardSettingsError:
                        raise HistoryError("history_unavailable") from None
                else:
                    self._publications.retain_revision_attached(connection, original)
            self._write_state(
                connection,
                state,
                data if ledger is None else self._playground_state(data, ledger),
            )

        save = partial(
            settle_publication,
            self._repository,
            write_current,
            captures=captures,
            prepare=prepare,
            before_commit=before_commit,
            refresh_scope=lambda: scopes,
            rotation=rotation,
            activity=activity,
            original=permit_original,
        )
        await self._execute(save)

    def initialize_note_target(self):
        """Bind blank Note Current to the shared Schedule store."""
        if self._schedule_ledger is None:
            raise HistoryError("invalid_note_schedule_ledger")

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

        self._repository._run(initialize, write=True, prepare=partial(self._prepare, create=True))

    def _read(self, connection, state, *, rotations=False, include_originals=True):
        payload = read_note_state(connection, state)
        data = payload or {}
        if self._schedule_ledger is None:
            if "schedule_ledger" in data:
                raise HistoryError("invalid_note_schedule_ledger")
            return (
                payload,
                None,
                data | {"schedules": []} if payload is not None else None,
            )
        ledger = self._read_ledger(
            connection, rotations=rotations, include_originals=include_originals
        )
        data = _bound_note_data(data, ledger)
        return payload, ledger, data

    def _prepare(self, connection, *, create=False):
        self._prepare_settings(connection, create=create)
        if self._schedule_ledger is None:
            return
        try:
            self._schedule_ledger.attach_to_history_transaction(connection, self._repository._path)
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    def _prepare_settings(self, connection, *, create=False):
        try:
            if create:
                self._settings.ensure()
            self._settings.attach_note_target(connection, self._repository._path)
        except BoardSettingsError:
            raise HistoryError("invalid_history_store") from None

    def _read_ledger(self, connection, *, rotations=False, include_originals=True):
        try:
            return self._schedule_ledger.read_attached_target(
                connection,
                VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                content_kind="board",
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
    def _write_state(connection, state, data):
        frame, *_ = NotePlayground.validate_storage(data)
        write_frame(connection, frame)
        write_target(connection, ATTACHED_SCHEMA, state.store_id, data)
