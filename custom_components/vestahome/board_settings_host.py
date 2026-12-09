"""One loop-owned board-settings authority; retained off-loop atomic writes."""

import asyncio
import logging

from .domain.board_settings import BoardSettings, BoardSettingsError

DATA_KEY = "vestahome_board_settings"
_LOGGER = logging.getLogger(__name__)
ERRORS = frozenset(
    {
        "settings_unavailable",
        "settings_busy",
        "settings_closed",
        "invalid_board_settings",
        "stale_board_settings",
        "board_settings_changed",
        "board_settings_limit",
        "unauthorized",
        "board_save_recovery_required",
    }
)


def board_visible(hass, entry_id):
    """Retain the visibility fence while an interrupted Hide awaits recovery."""
    owner = hass.data.get(DATA_KEY)
    return owner is None or (
        owner.state.is_visible(entry_id)
        and (owner.management is None or entry_id not in owner.management.transaction.hiding)
    )


def board_visibility_stamp(hass, entry_id):
    """A Hide retires all older admission proofs even when followed by Show."""
    owner = hass.data.get(DATA_KEY)
    transaction = (
        owner.management.transaction if owner is not None and owner.management is not None else None
    )
    if transaction is None:
        return None
    return transaction, transaction.visibility_generation.get(entry_id, 0)


def listen_board_visibility(hass, entry_id, listener):
    """Subscribe a native presentation to settled visibility for one board."""
    owner = hass.data.get(DATA_KEY)
    if owner is None:
        return lambda: None
    token = object()
    owner.visibility_listeners[token] = (entry_id, listener)

    def remove():
        owner.visibility_listeners.pop(token, None)

    return remove


def settings_snapshot(state, boards, *, note_revision=0):
    """Private UI metadata only, never a synchronization or credential record."""
    profiles = dict(state.profiles)
    return {
        "version": 1,
        "revision": str(state.revision),
        "preferred_entry_id": state.preferred_for(note_revision),
        "boards": [
            {**row, "appearance": profiles.get(row["entry_id"], row.get("appearance"))}
            for row in boards
        ],
    }


class BoardSettingsHost:
    """Caller cancellation does not release admission or abandon an admitted write."""

    def __init__(self, store, execute):
        self.store, self.execute = store, execute
        self.state = BoardSettings()
        self.ready = False
        self.closed = False
        self._pending = None
        self._loop = None
        self._stop_deadline = None
        self.management = None
        self.note_startup_revision = lambda: 0
        self.visibility_listeners = {}

    def _hidden_boards(self):
        hiding = self.management.transaction.hiding if self.management is not None else ()
        return frozenset(self.state.hidden).union(hiding)

    def _notify_visibility(self, before):
        changed = before ^ self._hidden_boards()
        if not self.closed and changed:
            for entry_id, listener in tuple(self.visibility_listeners.values()):
                if entry_id in changed:
                    try:
                        listener()
                    except Exception:
                        _LOGGER.error("Board visibility notification failed.")

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    def _admit(self):
        self._check_loop()
        if self.closed:
            raise BoardSettingsError("settings_closed")
        if self.busy:
            raise BoardSettingsError("settings_busy")

    def _check_loop(self):
        current = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = current
        elif self._loop is not current:
            raise BoardSettingsError()

    async def _run(self, call, admission):
        self._admit()

        async def retained():
            try:
                admission()
                self.state = await self.execute(call)
                self.ready = True
                return None
            except BoardSettingsError as error:
                self.ready = False
                return error.code if error.code in ERRORS else "settings_unavailable"
            except Exception, asyncio.CancelledError:
                self.ready = False
                return "settings_unavailable"

        self._pending = asyncio.create_task(retained(), name="vestahome-board-settings")
        code = await asyncio.shield(self._pending)
        if code:
            raise BoardSettingsError(code)
        return self.state

    async def read(self, admission=lambda: None):
        if self.management is not None:
            return await self.run_management(self.management.legacy_read, admission)
        self._admit()
        admission()
        if not self.ready:
            await self._run(self.store.load, admission)
        return self.state

    async def save(self, request, configured, admission=lambda: None):
        self._admit()
        if self.management is not None:
            return await self.run_management(
                lambda: self.management.legacy_save(request, configured, admission), admission
            )
        if not self.ready:
            raise BoardSettingsError()
        proposed = self.state.edit(request, configured)
        expected = self.state
        return await self._run(lambda: self.store.save(expected, proposed), admission)

    async def run_management(self, operation, admission=lambda: None):
        """One shared admission/drain owner for metadata and combined operations."""
        self._admit()
        self.ready = False

        async def retained():
            before = self._hidden_boards()
            try:
                admission()
                return await operation(), None
            except BoardSettingsError as error:
                return None, error.code if error.code in ERRORS else "settings_unavailable"
            except Exception, asyncio.CancelledError:
                return None, "settings_unavailable"
            finally:
                self._notify_visibility(before)

        self._pending = asyncio.create_task(retained(), name="vestahome-board-management")
        result, code = await asyncio.shield(self._pending)
        if code:
            raise BoardSettingsError(code)
        return result

    async def async_stop(self, _event=None):
        self._check_loop()
        self.closed = True
        if self.management is not None:
            # Close both gates before draining the one retained outer request;
            # internal callers must not rely on a WebSocket lease for shutdown.
            self.management.transaction.closed = True
        if self._stop_deadline is None:
            self._stop_deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._stop_deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                # The same retained owner remains closed/busy until its write settles.
                self.ready = False


async def async_setup_board_settings(hass):
    """No credentials, discovery, board I/O, repair or implicit save."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from .board_settings_store import BoardSettingsStore

    if DATA_KEY in hass.data:
        return hass.data[DATA_KEY]
    owner = BoardSettingsHost(
        BoardSettingsStore(hass.config.path("vestahome-board-settings")),
        hass.async_add_executor_job,
    )
    hass.data[DATA_KEY] = owner
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, owner.async_stop)
    try:
        await owner.read()
    except BoardSettingsError:
        # Board observations still work; Settings remains explicitly unavailable.
        pass
    from .board_management import BoardManagement
    from .board_native import NativeBoards
    from .board_save_journal import BoardSaveJournal
    from .board_save_transaction import CombinedBoardSave
    from .domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID
    from .domain.library import LibraryError
    from .library_host import DATA_KEY as LIBRARY_KEY
    from .native_attribution import record_save
    from .note_playground import STORAGE_KEY as NOTE_KEY

    def note_startup_revision():
        return getattr(hass.data.get(NOTE_KEY), "startup_visibility_revision", None)

    owner.note_startup_revision = note_startup_revision

    async def pause_schedules(identities, admission):
        library = hass.data.get(LIBRARY_KEY)
        runtime = getattr(library, "scheduler", None)
        if runtime is None or runtime.closed:
            raise BoardSettingsError("board_save_recovery_required")
        admission()
        try:
            await runtime.pause_for_visibility(identities)
        except LibraryError as error:
            raise BoardSettingsError("board_save_recovery_required") from error
        admission()

    async def verify_note_startup(admission):
        target = hass.data.get(NOTE_KEY)
        if target is None:
            raise BoardSettingsError("board_settings_changed")
        epoch = target.visibility_epoch
        snapshot = await target.snapshot()
        revision = target.startup_visibility_revision

        def current():
            admission()
            if (
                hass.data.get(NOTE_KEY) is not target
                or target.visibility_epoch != epoch
                or target.startup_visibility_revision != revision
            ):
                raise BoardSettingsError("board_settings_changed")

        current()
        if not snapshot["visible"] or revision is None:
            raise BoardSettingsError("board_settings_changed")
        return revision, current

    native = NativeBoards(hass)
    owner.management = BoardManagement(
        owner,
        CombinedBoardSave(
            owner.store,
            BoardSaveJournal(hass.config.path("vestahome-board-transactions")),
            hass.async_add_executor_job,
            native,
            lambda intent: record_save(hass, intent),
            pause_schedules=pause_schedules,
        ),
        native,
        verify_note_startup=verify_note_startup,
    )
    owner.ready = False
    try:
        await owner.read()
    except BoardSettingsError:
        # Detect incomplete native persistence without replaying on startup.
        pass
    if owner.ready and owner.state.preferred == VIRTUAL_NOTE_STARTUP_ENTRY_ID:
        target = hass.data.get(NOTE_KEY)
        if target is not None:
            try:
                await target.snapshot()
            except OSError, ValueError:
                # A missing or corrupt Note cannot validate a startup preference.
                pass
    return owner
