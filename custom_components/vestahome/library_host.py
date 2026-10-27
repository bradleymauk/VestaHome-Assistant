"""One private Library owner per HA process, independent of board config entries."""

import asyncio
import logging

from .const import DOMAIN
from .domain.history import HistoryError
from .history_installation import HistoryInstallation
from .library_database import LibraryStorageError
from .library_installation import InstallationRepository
from .library_service import LibraryService
from .schedule_store import ScheduleStore
from .template_store import TemplateStore

DATA_KEY = "vestahome_library"
SHUTDOWN_SECONDS = 60
_LOGGER = logging.getLogger(__name__)


class LibraryHost:
    """Retain the service through failures, board removal and shutdown drain."""

    def __init__(
        self,
        repository,
        executor,
        *,
        history=None,
        templates=None,
        schedules=None,
        adoption_receipts=None,
    ):
        self.service = LibraryService(
            repository,
            executor,
            history=history,
            templates=templates,
            schedules=schedules,
            adoption_receipts=adoption_receipts,
        )
        self.scheduler = None
        # Normal setup remains disabled. Explicit admin enablement admits an
        # existing canonical store; disabled receipts remain owned for backup.
        self.adoption_receipts = adoption_receipts
        from .library_adoption_host import AdoptionControl

        self.adoption = AdoptionControl(self)
        self.profiles = None
        self.error = None
        self.history_error = None
        self._stop_task = None
        self._started = False

    async def async_start(self):
        """A Library admission failure must not disable unrelated board features."""
        if self._started:
            self.adoption.disable()
        self._started = True
        try:
            await self.service.async_start()
        except LibraryStorageError as error:
            self.error = error.code
            return
        else:
            self.error = None
        if self.service.history_configured:
            try:
                await self.service.async_start_history()
            except (HistoryError, LibraryStorageError) as error:
                self.history_error = error.code
            else:
                self.history_error = None

    async def async_stop(self, _event):
        """Stop admission and wait within HA's pinned integration-stop budget."""
        if self._stop_task is None:
            self.adoption.disable()
            tasks = self.scheduler.begin_close() if self.scheduler is not None else ()
            self.service.begin_shutdown(tasks)
            self._stop_task = asyncio.create_task(self._drain(tasks), name="vestahome-stop")
        try:
            async with asyncio.timeout(SHUTDOWN_SECONDS):
                await asyncio.shield(self._stop_task)
        except TimeoutError:
            self._shutdown_incomplete()

    def _shutdown_incomplete(self):
        self.error = "library_shutdown_incomplete"
        # Do not remove the owner, cancel SQL or log paths/exception inputs.
        _LOGGER.error("Library shutdown is incomplete; pending ownership retained.")

    async def _drain(self, tasks):
        # One retained drain survives the public deadline/caller cancellation.
        # Scheduler owners must settle claims before Library closes its SQL gate.
        try:
            if self.scheduler is not None:
                await self.scheduler.wait_closed(tasks)
        except Exception:
            # Detached drain failures must never become unobserved exceptions.
            # Admission remains fenced even if scheduler teardown itself fails.
            self._shutdown_incomplete()
        finally:
            try:
                try:
                    await self.adoption.drain()
                finally:
                    await self.service.async_close(timeout=SHUTDOWN_SECONDS)
            except LibraryStorageError:
                self._shutdown_incomplete()


async def async_setup_library(hass):
    """Initialize one domain owner; no board I/O, credentials or automatic repair."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    if DATA_KEY in hass.data:
        return hass.data[DATA_KEY]
    repository = InstallationRepository(hass.config.path(DOMAIN, "library.sqlite3"))
    owner = LibraryHost(
        repository,
        hass.async_add_executor_job,
        history=HistoryInstallation(hass.config.path(DOMAIN, "history.sqlite3")),
        templates=TemplateStore(hass.config.path(DOMAIN, "templates.sqlite3")),
        schedules=ScheduleStore(hass.config.path(DOMAIN, "schedules.sqlite3")),
    )
    hass.data[DATA_KEY] = owner
    from .user_profiles import UserProfiles

    owner.profiles = UserProfiles(hass.config.path(DOMAIN, "user-profiles.json"))
    owner.service.legacy_profiles = owner.profiles
    from .attribution_store import AttributionStore

    owner.service.attribution_store = AttributionStore(
        hass.config.path(DOMAIN, "action-attribution.sqlite3")
    )
    from .native_removals import FILENAME, NativeRemovals

    owner.native_removals = NativeRemovals(hass.config.path(DOMAIN, FILENAME))
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, owner.async_stop)
    await owner.async_start()
    if owner.error is None:
        try:
            await owner.service._call(
                lambda: owner.native_removals.recover(
                    owner.service.attribution_store, owner.service._schedules
                )
            )
        except Exception:
            # Original receipts remain for retry; never print private metadata.
            owner.profile_error = "profile_unavailable"
            _LOGGER.error("Native removal metadata recovery is incomplete.")
    return owner
