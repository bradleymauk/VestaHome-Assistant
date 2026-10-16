"""HA-native listener-driven reads with an explicit in-flight shutdown barrier."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .connection import async_verify_connection
from .const import POLL_INTERVAL_SECONDS
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage
from .errors import CannotConnect, InvalidAuth, LocalApiError

_LOGGER = logging.getLogger(__name__)


class BoardCoordinator(DataUpdateCoordinator[LogicalMessage]):
    """One read at a time; stale state is retained but not reported as available."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, draft: ConnectionDraft):
        self._closing = False
        self._draft = draft
        self._read_lock = asyncio.Lock()
        self._read_task: asyncio.Task[LogicalMessage] | None = None
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="VestaHome board",
            update_interval=timedelta(seconds=POLL_INTERVAL_SECONDS),
            always_update=False,
        )

    @callback
    def async_update_listeners(self):
        """A cancelled or late read cannot notify detached presentation consumers."""
        if not self._closing:
            super().async_update_listeners()

    @property
    def closed(self):
        """Whether read admission and presentation updates have been stopped."""
        return self._closing

    @callback
    def _schedule_refresh(self):
        # HA's refresh finally may reschedule after a cancelled read. Once closing,
        # neither that path nor a late listener may install another timer.
        if not self._closing:
            super()._schedule_refresh()

    async def _async_update_data(self) -> LogicalMessage:
        async with self._read_lock:
            if self._closing:
                raise asyncio.CancelledError()
            self._read_task = asyncio.create_task(
                async_verify_connection(self.hass, self._draft),
                name="vestahome-read",
            )
            try:
                result = await self._read_task
                if self._closing or asyncio.current_task().cancelling():
                    raise asyncio.CancelledError()
                return result
            except InvalidAuth:
                raise ConfigEntryAuthFailed("Local API authentication failed.") from None
            except CannotConnect:
                raise UpdateFailed("Local API connection unavailable.") from None
            except LocalApiError:
                raise ConfigEntryError("Local API response is invalid.") from None
            finally:
                self._read_task = None

    async def async_shutdown(self):
        """Stop admission/timers first, cancel the active read and await release."""
        self._closing = True
        await super().async_shutdown()
        if task := self._read_task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
