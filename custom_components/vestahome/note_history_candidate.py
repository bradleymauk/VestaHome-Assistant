"""Offline Note Current, receipt and schedule state on the shared History transaction."""

import asyncio
import json
import stat
from dataclasses import replace
from functools import partial

from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.message import NoteMessage
from .domain.scheduling import ScheduleError
from .history_repository import NOTE_SCHEMA, _digest
from .note_playground import NotePlayground
from .owned_merge_history import promote
from .schedule_store import NOTE_LEDGER_SCHEMA, RESTORE_HOLD


def read_note_state(connection, state):
    if state.schema_version != 5:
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


def _encode(data):
    NotePlayground.validate_storage(data)
    return json.dumps(data, separators=(",", ":"), ensure_ascii=True)


def prepare_offline_candidate(repository, legacy_note=None):
    """Upgrade only an explicitly selected disposable copy with its original Note snapshot."""
    payload = None if legacy_note is None else _encode(legacy_note)

    def upgrade(connection, state):
        if state.schema_version not in (3, 4):
            raise HistoryError("unsupported_history_schema")
        state = promote(connection, state)
        for statement in NOTE_SCHEMA:
            connection.execute(statement)
        if payload is not None:
            connection.execute("INSERT INTO note_state VALUES(1,?,?)", (payload, _digest(payload)))
        connection.execute("PRAGMA user_version=5")
        return repository._advance(connection, replace(state, schema_version=5), state.revision + 1)

    return repository._run(upgrade, write=True)


def validate_backup_binding(repository, state, ledger):
    """Validate the stopped or copied participants without changing either store."""
    if state is None or state.schema_version != 5:
        if "note_entries" in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        return
    payload = repository._run(read_note_state)
    _bound_note_data(payload, ledger)


def _bound_note_data(payload, ledger):
    data = json.loads(payload) if payload else {}
    if (
        "note_entries" not in ledger
        or data.get("schedule_ledger") != ledger["store_id"]
        or data.get("schedules")
    ):
        raise HistoryError("invalid_note_schedule_ledger")
    reviewed = data | {"schedules": ledger["note_entries"]}
    NotePlayground.validate_storage(reviewed)
    return reviewed


async def open_installed_note(service):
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
            return None
        if repository.validate_startup().schema_version == 5:
            return repository
        if "note_entries" in ledger:
            raise HistoryError("invalid_note_schedule_ledger")
        return None

    repository = await service.async_startup_read(select)
    if repository is None:
        return None
    adapter = NoteHistoryStore(repository, schedules, execute=service._call)
    owner = NotePlayground(adapter, dispatch_allowed=adapter.dispatch_allowed)
    await owner.snapshot()
    return owner


class NoteHistoryStore:
    """Persist typed Note state on the shared History and Schedule transaction."""

    def __init__(self, repository, schedule_ledger=None, *, execute=asyncio.to_thread):
        self._repository = repository
        self._schedule_ledger = schedule_ledger
        self._execute = execute
        self._observed = None

    async def dispatch_allowed(self):
        hold = self._schedule_ledger.path.parent / RESTORE_HOLD
        return await self._execute(lambda: not (hold.exists() or hold.is_symlink()))

    async def async_load(self):
        def load(connection, state):
            payload, ledger = self._read(connection, state)
            return payload, ledger["note_entries"] if ledger else None

        payload, rows = await self._execute(
            partial(self._repository._run, load, prepare=self._prepare)
        )
        self._observed = payload, rows
        if payload is None:
            return None
        data = json.loads(payload)
        if rows is not None:
            data["schedules"] = rows
        return data

    async def async_save_with_history(self, data, captures, *, before_commit=None):
        NotePlayground.validate_storage(data)
        expected = self._observed

        def commit(connection, state):
            previous, ledger = self._read(connection, state)
            if (previous, ledger["note_entries"] if ledger else None) != expected:
                raise HistoryError("stale_note_history_state")
            rows = data["schedules"]
            if ledger is not None and rows != ledger["note_entries"]:
                ledger["note_entries"] = rows
                self._save_ledger(connection, ledger)
            payload = _encode(
                data
                if ledger is None
                else data | {"schedules": [], "schedule_ledger": ledger["store_id"]}
            )
            self._write_state(connection, payload)
            if not captures:
                self._repository._advance(connection, state, state.revision)
            for record in captures:
                if record.summary.target_id != NOTE_HISTORY_TARGET:
                    raise HistoryError("invalid_history_record")
                state = self._repository._append_record(connection, state, record, state.revision)

        await self._execute(
            partial(
                self._repository._run,
                commit,
                write=True,
                prepare=self._prepare,
                before_commit=before_commit,
            )
        )

    def migrate_shared_schedules(self):
        """Move the single Note partition to an explicitly chosen, initialized offline ledger."""
        if self._schedule_ledger is None:
            raise HistoryError("invalid_note_schedule_ledger")

        def migrate(connection, state):
            payload = read_note_state(connection, state)
            data = (
                json.loads(payload)
                if payload
                else {"revision": 0, "frame": NoteMessage.blank().to_data(), "schedules": []}
            )
            ledger = self._read_ledger(connection)
            if "note_entries" in ledger:
                if data.get("schedule_ledger") != ledger["store_id"] or data.get("schedules"):
                    raise HistoryError("invalid_note_schedule_ledger")
                return
            if "schedule_ledger" in data:
                raise HistoryError("invalid_note_schedule_ledger")
            _encode(data)
            ledger["note_entries"] = data.get("schedules", [])
            connection.execute("PRAGMA note_ledger.user_version=2")
            self._save_ledger(connection, ledger)
            self._write_state(
                connection, _encode(data | {"schedules": [], "schedule_ledger": ledger["store_id"]})
            )
            self._repository._advance(connection, state, state.revision)

        self._repository._run(migrate, write=True, prepare=self._prepare)

    def _read(self, connection, state):
        payload = read_note_state(connection, state)
        data = json.loads(payload) if payload else {}
        if self._schedule_ledger is None:
            if "schedule_ledger" in data:
                raise HistoryError("invalid_note_schedule_ledger")
            return payload, None
        ledger = self._read_ledger(connection)
        _bound_note_data(payload, ledger)
        return payload, ledger

    def _prepare(self, connection):
        if self._schedule_ledger is None:
            return
        path = self._schedule_ledger.path
        if (
            path.parent != self._repository._path.parent
            or path == self._repository._path
            or not stat.S_ISREG(path.lstat().st_mode)
        ):
            raise HistoryError("invalid_note_schedule_ledger")
        connection.execute("ATTACH DATABASE ? AS note_ledger", (path.as_uri() + "?mode=rw",))
        for schema in ("main", NOTE_LEDGER_SCHEMA):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise HistoryError("invalid_note_schedule_ledger")
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise HistoryError("invalid_note_schedule_ledger")

    def _read_ledger(self, connection):
        try:
            return self._schedule_ledger._read(connection, schema=NOTE_LEDGER_SCHEMA)
        except ScheduleError:
            raise HistoryError("invalid_note_schedule_ledger") from None

    def _save_ledger(self, connection, ledger):
        ledger["generation"] += 1
        self._schedule_ledger._validate(ledger)
        self._schedule_ledger._save(connection, ledger, schema=NOTE_LEDGER_SCHEMA)

    @staticmethod
    def _write_state(connection, payload):
        connection.execute(
            "INSERT INTO note_state VALUES(1,?,?) ON CONFLICT(singleton) DO UPDATE SET "
            "payload=excluded.payload,payload_hash=excluded.payload_hash",
            (payload, _digest(payload)),
        )
