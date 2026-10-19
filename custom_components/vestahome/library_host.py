"""One private Library owner per HA process, independent of board config entries."""

import logging

from .const import DOMAIN
from .domain.history import HistoryError
from .history_installation import HistoryInstallation
from .library_database import LibraryStorageError
from .library_installation import InstallationRepository
from .library_service import LibraryService

DATA_KEY = "vestahome_library"
SHUTDOWN_SECONDS = 60
_LOGGER = logging.getLogger(__name__)


class LibraryHost:
    """Retain the service through failures, board removal and shutdown drain."""

    def __init__(self, repository, executor, *, history=None):
        self.service = LibraryService(repository, executor, history=history)
        self.error = None
        self.history_error = None

    async def async_start(self):
        """A Library admission failure must not disable unrelated board features."""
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
        try:
            await self.service.async_close(timeout=SHUTDOWN_SECONDS)
        except LibraryStorageError:
            self.error = "library_shutdown_incomplete"
            # Do not remove the owner, cancel SQL or log paths/exception inputs.
            _LOGGER.error("Library shutdown is incomplete; pending ownership retained.")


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
    )
    hass.data[DATA_KEY] = owner
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, owner.async_stop)
    await owner.async_start()
    return owner
