"""Persist Note Current, receipts and schedules on the shared History transaction."""

import asyncio
import json
from dataclasses import replace
from functools import partial

from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.message import NoteMessage
from .domain.scheduling import ScheduleError
from .history_repository import (
    NOTE_HISTORY_VERSIONS,
    NOTE_SCHEMA,
    SCHEMA,
    _digest,
    typed_history_entries,
)
from .note_playground import NotePlayground
from .owned_merge_history import promote
from .owned_merge_history import schema as imported_schema
from .schedule_store import (
    RESTORE_HOLD,
    ScheduleStore,
    note_rotation_reservations,
)


def read_note_state(connection, state):
    if state.schema_version not in NOTE_HISTORY_VERSIONS:
        raise HistoryError("unsupported_history_schema")
    row = connection.execute(
        "SELECT payload,payload_hash FROM note_state WHERE singleton=1"
    ).fetchone()
    if row is None:
        return None
    payload, digest = row
    if len(payload) > 524288 or _digest(payload) != digest:
        raise HistoryError("invalid_history_store")
    return payload


def _empty_note_state():
    return {"revision": 0, "frame": NoteMessage.blank().to_data(), "schedules": []}


def _encode(data):
    NotePlayground.validate_storage(data)
    return json.dumps(data, separators=(",", ":"), ensure_ascii=True)


def _promote_note_history(connection, state):
    if state.schema_version not in (3, 4):
        raise HistoryError("unsupported_history_schema")
    state = promote(connection, state)
    connection.execute(NOTE_SCHEMA[0])
    return _migrate_publisher_rows(connection, state)


def _migrate_publisher_rows(connection, state):
    """Give each admitted History row ownership of its own publisher."""
    if state.schema_version == 6:
        return state
    legacy = state.schema_version == 5
    if (
        legacy
        and connection.execute(
            "SELECT 1 FROM note_publishers p LEFT JOIN entries e ON e.id=p.id "
            "WHERE e.id IS NULL OR e.target_id IS NOT ? LIMIT 1",
            (NOTE_HISTORY_TARGET,),
        ).fetchone()
        is not None
    ):
        raise HistoryError("invalid_history_store")
    connection.execute("ALTER TABLE entries RENAME TO previous_entries")
    connection.execute(typed_history_entries(imported_schema(SCHEMA)[1]))
    if legacy:
        connection.execute(
            "INSERT INTO entries SELECT e.*, p.actor FROM previous_entries e "
            "LEFT JOIN note_publishers p ON p.id=e.id"
        )
        connection.execute("DROP TABLE note_publishers")
    else:
        connection.execute("INSERT INTO entries SELECT *, NULL FROM previous_entries")
    connection.execute("DROP TABLE previous_entries")
    connection.execute("PRAGMA user_version=6")
    return replace(state, schema_version=6)


def validate_backup_binding(repository, state, ledger):
    """Validate the stopped or copied participants without changing either store."""
    if state is None or state.schema_version not in NOTE_HISTORY_VERSIONS:
        if "note_entries" in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        return
    payload = repository._run(read_note_state)
    _bound_note_data(_decode_note_state(payload), ledger)


def _decode_note_state(payload):
    return json.loads(payload) if payload is not None else {}


def _bound_note_data(data, ledger):
    if (
        "note_entries" not in ledger
        or data.get("schedule_ledger") != ledger["store_id"]
        or data.get("schedules")
    ):
        raise HistoryError("invalid_note_schedule_ledger")
    if "note_receipts" in ledger and "schedule_receipts" in data:
        raise HistoryError("invalid_note_schedule_ledger")
    reviewed = data | {"schedules": ledger["note_entries"]}
    if "note_receipts" in ledger:
        reviewed["schedule_receipts"] = ledger["note_receipts"]
    NotePlayground.validate_storage(reviewed)
    return reviewed


async def open_installed_note(service, legacy_store=None, *, legacy_absent=None, activity=None):
    """Select a registered typed restore through the Library's startup worker."""
    history = service._history_owner()
    schedules = service._schedules

    def select():
        ledger = schedules.snapshot()
        try:
            repository = history.repository
        except HistoryError:
            if "note_entries" in ledger:
                raise
            return None, False
        version = repository.validate_startup().schema_version
        if version in NOTE_HISTORY_VERSIONS:
            if "note_entries" in ledger:
                payload = repository._run(read_note_state)
                if (
                    version == 5
                    or "note_receipts" not in ledger
                    or "schedules" in _decode_note_state(payload)
                    or schedules.needs_mixed_row_upgrade()
                ):
                    NoteHistoryStore(repository, schedules).migrate_shared_schedules()
            return repository, False
        if "note_entries" in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        if legacy_store is not None and version in (3, 4) and "store_id" in ledger:
            return repository, True
        return None, False

    repository, needs_legacy = await service.async_startup_read(select)
    if repository is None:
        return None
    adapter = NoteHistoryStore(repository, schedules, execute=service._call)
    if needs_legacy:
        legacy = await legacy_store.async_load()
        if legacy is None:
            if legacy_absent is None:
                return None
            if not await service.async_startup_read(legacy_absent):
                raise HistoryError("invalid_note_schedule_ledger")
            legacy = _empty_note_state()
        await service._call(partial(adapter.migrate_shared_schedules, legacy_note=legacy))
    owner = NotePlayground(adapter, dispatch_allowed=adapter.dispatch_allowed, activity=activity)
    await adapter.async_load()
    return owner


class NoteHistoryStore:
    """Persist typed Note state on the shared History and Schedule transaction."""

    def __init__(self, repository, schedule_ledger=None, *, execute=asyncio.to_thread):
        self._repository = repository
        self._schedule_ledger = schedule_ledger
        self._execute = execute
        self._observed = None
        self.rotation_reservations = frozenset()

    async def dispatch_allowed(self):
        hold = self._schedule_ledger.path.parent / RESTORE_HOLD
        return await self._execute(lambda: not (hold.exists() or hold.is_symlink()))

    async def async_load(self):
        return await self._load(dispatch=False)

    async def async_load_current(self):
        def load(connection, state):
            if self._schedule_ledger is None or self._schedule_ledger.store_id is None:
                return self._read(connection, state)[2]
            try:
                identity = self._schedule_ledger.read_attached_identity(connection)
            except OSError, ScheduleError:
                raise HistoryError("invalid_note_schedule_ledger") from None
            if identity is None:
                return self._read(connection, state)[2]
            data = _decode_note_state(read_note_state(connection, state))
            if (
                data.get("schedule_ledger") != identity
                or "schedules" in data
                or "schedule_receipts" in data
            ):
                raise HistoryError("invalid_note_schedule_ledger")
            return data

        return await self._execute(partial(self._repository._run, load, prepare=self._prepare))

    async def async_load_for_dispatch(self):
        return await self._load(dispatch=True)

    async def _load(self, *, dispatch):
        def load(connection, state):
            payload, ledger, data = self._read(connection, state)
            reservations = note_rotation_reservations(ledger) if dispatch else frozenset()
            return (payload, ScheduleStore.note_partition(ledger)), data, reservations

        self._observed, data, self.rotation_reservations = await self._execute(
            partial(self._repository._run, load, prepare=self._prepare)
        )
        return data

    async def async_save_with_history(
        self, data, captures, *, before_commit=None, reservation=None, dispatch_reservations=None
    ):
        NotePlayground.validate_storage(data)
        expected = self._observed
        previous, partition = expected or (None, None)
        previous_data = _decode_note_state(previous)
        previous_rows = (
            partition[0] if partition is not None else previous_data.get("schedules", [])
        )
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
        if data["visible"] != previous_data.get("visible", True):
            scopes += ("boards",)
        if (
            captures
            or data["visible"] != previous_data.get("visible", True)
            or data["favorite"] != previous_data.get("favorite", False)
            or data.get("profile") != previous_data.get("profile")
        ):
            scopes += ("note_current",)
        hiding = previous_data.get("visible", True) and not data["visible"]

        def commit(connection, state):
            nonlocal scopes
            previous, ledger, _ = self._read(connection, state)
            if expected is None or previous != expected[0]:
                raise HistoryError("stale_note_history_state")
            if ledger is not None:
                try:
                    paused = self._schedule_ledger.apply_virtual_note_change(
                        connection,
                        ledger,
                        partition,
                        data["schedules"],
                        data.get("schedule_receipts", []),
                        hiding=hiding,
                        reservation=reservation,
                        reservations=dispatch_reservations,
                    )
                except ScheduleError as error:
                    if error.code == "stale_note_history_state":
                        raise HistoryError("stale_note_history_state") from None
                    raise
                if paused:
                    scopes += ("schedules",)
            elif partition is not None or dispatch_reservations:
                raise HistoryError("stale_note_history_state")
            payload = _encode(data if ledger is None else self._playground_state(data, ledger))
            self._write_state(connection, payload)
            if not captures:
                self._repository._advance(connection, state, state.revision)
            for record in captures:
                if record.summary.target_id != NOTE_HISTORY_TARGET:
                    raise HistoryError("invalid_history_record")
                state = self._repository._append_record(connection, state, record, state.revision)

        save = partial(
            self._repository._run,
            commit,
            write=True,
            prepare=self._prepare,
            before_commit=before_commit,
            refresh_scope=lambda: scopes,
        )
        if len(captures) == 1 and captures[0].saver is not None:
            from .attribution_requests import history

            save = partial(history, save, self._repository._attribution, captures[0])
        await self._execute(save)

    def migrate_shared_schedules(self, *, legacy_note=None):
        """Move Note occurrences and originals into an initialized Schedule store."""
        if self._schedule_ledger is None:
            raise HistoryError("invalid_note_schedule_ledger")

        def migrate(connection, state):
            ledger = self._read_ledger(connection)
            if legacy_note is not None:
                if (
                    type(legacy_note) is not dict
                    or "schedule_ledger" in legacy_note
                    or "note_entries" in ledger
                ):
                    raise HistoryError("invalid_note_schedule_ledger")
                state = _promote_note_history(connection, state)
                payload = None
                data = legacy_note
            else:
                payload = read_note_state(connection, state)
                data = _decode_note_state(payload)
            if "note_entries" in ledger:
                data = _bound_note_data(data, ledger)
                if "note_receipts" in ledger:
                    state = _migrate_publisher_rows(connection, state)
                    self._schedule_ledger.migrate_attached_rows(connection, ledger)
                    normalized = _encode(self._playground_state(data, ledger))
                    if payload != normalized:
                        self._write_state(connection, normalized)
                        self._repository._advance(connection, state, state.revision)
                    return
            elif "schedule_ledger" in data:
                raise HistoryError("invalid_note_schedule_ledger")
            elif payload is None and legacy_note is None:
                data = _empty_note_state()
            _encode(data)
            state = _migrate_publisher_rows(connection, state)
            self._schedule_ledger.replace_note_partition(
                connection,
                ledger,
                data.get("schedules", []),
                data.get("schedule_receipts", []),
                upgrade=True,
            )
            self._write_state(connection, _encode(self._playground_state(data, ledger)))
            self._repository._advance(connection, state, state.revision)

        self._repository._run(migrate, write=True, prepare=self._prepare)

    def _read(self, connection, state):
        payload = read_note_state(connection, state)
        data = _decode_note_state(payload)
        if self._schedule_ledger is None:
            if "schedule_ledger" in data:
                raise HistoryError("invalid_note_schedule_ledger")
            return payload, None, data if payload is not None else None
        ledger = self._read_ledger(connection)
        data = _bound_note_data(data, ledger)
        if "note_receipts" not in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        return payload, ledger, data

    def _prepare(self, connection):
        if self._schedule_ledger is None:
            return
        try:
            self._schedule_ledger.attach_to_history_transaction(connection, self._repository._path)
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    def _read_ledger(self, connection):
        try:
            return self._schedule_ledger.read_attached(connection)
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    @staticmethod
    def _playground_state(data, ledger):
        result = data | {"schedule_ledger": ledger["store_id"]}
        result.pop("schedules", None)
        result.pop("schedule_receipts", None)
        return result

    @staticmethod
    def _write_state(connection, payload):
        connection.execute(
            "INSERT INTO note_state VALUES(1,?,?) ON CONFLICT(singleton) DO UPDATE SET "
            "payload=excluded.payload,payload_hash=excluded.payload_hash",
            (payload, _digest(payload)),
        )
