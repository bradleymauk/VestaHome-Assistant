"""HA-native listener-driven reads with an explicit in-flight shutdown barrier."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.dt import utcnow

from ._protocol import encode_message
from .connection import async_publish_message, async_verify_connection
from .const import POLL_INTERVAL_SECONDS, READBACK_DELAY_SECONDS
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage
from .domain.publication import PublishStatus, ReadbackStatus
from .errors import CannotConnect, DeliveryUncertain, InvalidAuth, LocalApiError, OperationBusy

_LOGGER = logging.getLogger(__name__)


class BoardCoordinator(DataUpdateCoordinator[LogicalMessage]):
    """One network operation at a time; only reads establish observed current state."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, draft: ConnectionDraft):
        self._closing = False
        self._draft = draft
        self._read_lock = asyncio.Lock()
        self._read_task: asyncio.Task[LogicalMessage] | None = None
        self._generation = 0
        self._refresh_generation = None
        self._publishing = False
        self._send_task = None
        self._verification_task = None
        self._verification_tasks = set()
        self._publish_status = PublishStatus.IDLE
        self._readback_status = ReadbackStatus.IDLE
        self.last_observed_at = None
        self._presentation_listeners = {}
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
        if not self._closing and (
            self._refresh_generation is None or self._refresh_generation == self._generation
        ):
            super().async_update_listeners()

    @property
    def closed(self):
        """Whether read admission and presentation updates have been stopped."""
        return self._closing

    @property
    def publish_status(self):
        return self._publish_status

    @property
    def readback_status(self):
        return self._readback_status

    @callback
    def async_add_presentation_listener(self, update, close):
        """Own a presentation subscription and its polling/unload cleanup."""
        if self._closing or len(self._presentation_listeners) >= 64:
            raise OperationBusy()
        # Keep HA's normal polling ownership without emitting its intermediate
        # read callbacks before health/timestamp restoration has completed.
        remove_polling = self.async_add_listener(lambda: None, context="websocket")
        token = object()
        self._presentation_listeners[token] = (update, close)

        @callback
        def remove():
            if self._presentation_listeners.pop(token, None) is not None:
                remove_polling()

        return remove

    @callback
    def _notify_presentation(self):
        if self._closing:
            return
        for update, close in list(self._presentation_listeners.values()):
            try:
                update()
            except Exception:
                _LOGGER.error("Board presentation update failed.")
                self._close_presentation(close)

    @staticmethod
    @callback
    def _close_presentation(close):
        try:
            close()
        except Exception:
            # A disconnected consumer must never interrupt network/task drain.
            _LOGGER.error("Board presentation close failed.")

    @callback
    def _schedule_refresh(self):
        # HA's refresh finally may reschedule after a cancelled read. Once closing,
        # neither that path nor a late listener may install another timer.
        if not self._closing and not self._publishing and self._listeners:
            super()._schedule_refresh()

    async def _async_update_data(self) -> LogicalMessage:
        generation = self._generation
        async with self._read_lock:
            if self._closing or generation != self._generation:
                raise asyncio.CancelledError()
            self._read_task = asyncio.create_task(
                async_verify_connection(self.hass, self._draft),
                name="vestahome-read",
            )
            try:
                result = await self._read_task
                self._require_current_read(generation)
                self.last_observed_at = utcnow()
                return result
            except LocalApiError as error:
                # Stale failures must not change availability or launch reauth.
                self._require_current_read(generation)
                if isinstance(error, InvalidAuth):
                    raise ConfigEntryAuthFailed("Local API authentication failed.") from None
                if isinstance(error, CannotConnect):
                    raise UpdateFailed("Local API connection unavailable.") from None
                raise ConfigEntryError("Local API response is invalid.") from None
            finally:
                self._read_task = None

    async def _async_refresh(self, **kwargs):
        # HA 2026.10.1 treats CancelledError as a failed observation before its
        # listener hook. Supersession is not a new observation: fence notifications
        # above, then restore the prior health even when HA propagates cancellation.
        generation = self._generation
        health, failure = self.last_update_success, self.last_exception
        self._refresh_generation = generation
        try:
            await super()._async_refresh(**kwargs)
        finally:
            if (
                self._closing
                or generation != self._generation
                or asyncio.current_task().cancelling()
            ):
                self.last_update_success, self.last_exception = health, failure
            else:
                self._notify_presentation()
            self._refresh_generation = None

    def _require_current_read(self, generation):
        if self._closing or generation != self._generation or asyncio.current_task().cancelling():
            raise asyncio.CancelledError() from None

    def _invalidate_readback(self):
        if (task := self._verification_task) is not None and not task.done():
            self._generation += 1
            self._readback_status = ReadbackStatus.SUPERSEDED
            self._verification_task = None
            task.cancel()
            self._notify_presentation()

    async def async_request_refresh(self):
        """Explicit user refresh supersedes pending verification, not a POST."""
        self._invalidate_readback()
        await super().async_request_refresh()

    async def async_refresh(self):
        self._invalidate_readback()
        await super().async_refresh()

    async def async_publish(self, message: LogicalMessage, **options):
        """Admit one explicit send, cancel obsolete reads and queue one readback."""
        # Preflight cannot disturb good in-flight work or last-known outcomes.
        encode_message(message, **options)
        if self._closing:
            raise asyncio.CancelledError()
        if self._publishing:
            raise OperationBusy()
        self._invalidate_readback()
        self._generation += 1
        generation = self._generation
        self._publishing = True
        self._publish_status = PublishStatus.SENDING
        self._readback_status = ReadbackStatus.IDLE
        self._notify_presentation()
        if self._read_task is not None:
            self._read_task.cancel()
        dispatched = False
        try:
            async with self._read_lock:
                if self._closing or generation != self._generation:
                    raise asyncio.CancelledError()
                dispatched = True
                self._send_task = asyncio.create_task(
                    async_publish_message(self.hass, self._draft, message, **options),
                    name="vestahome-send",
                )
                await self._send_task
                if self._closing or asyncio.current_task().cancelling():
                    raise asyncio.CancelledError()
                self._publish_status = PublishStatus.ACKNOWLEDGED
                self._readback_status = ReadbackStatus.PENDING
                task = asyncio.create_task(
                    self._async_readback(generation, message), name="vestahome-readback"
                )
                self._verification_task = task
                self._verification_tasks.add(task)
                task.add_done_callback(self._verification_tasks.discard)
        except asyncio.CancelledError:
            self._publish_status = (
                PublishStatus.UNCERTAIN if dispatched else PublishStatus.CANCELLED
            )
            raise
        except LocalApiError as error:
            if self._closing or asyncio.current_task().cancelling():
                self._publish_status = (
                    PublishStatus.UNCERTAIN if dispatched else PublishStatus.CANCELLED
                )
                raise asyncio.CancelledError() from None
            self._publish_status = (
                PublishStatus.UNCERTAIN
                if isinstance(error, DeliveryUncertain)
                else PublishStatus.FAILED
            )
            raise
        except Exception:
            self._publish_status = PublishStatus.FAILED
            raise
        finally:
            self._send_task = None
            self._publishing = False
            self._schedule_refresh()
            self._notify_presentation()

    async def _wait_for_readback(self):
        await asyncio.sleep(READBACK_DELAY_SECONDS)

    async def _async_readback(self, generation, target):
        try:
            await self._wait_for_readback()
            if self._closing or generation != self._generation:
                return
            # Bypass the explicit-refresh override: verification must not cancel
            # itself. HA still owns error mapping, availability and notifications.
            await super().async_refresh()
            if self._closing or generation != self._generation:
                return
            if not self.last_update_success:
                self._readback_status = ReadbackStatus.FAILED
            else:
                self._readback_status = (
                    ReadbackStatus.MATCHED if self.data == target else ReadbackStatus.DIFFERENT
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            # No background exception may embed a target, origin or credentials.
            if not self._closing and generation == self._generation:
                self._readback_status = ReadbackStatus.FAILED
                _LOGGER.error("Board verification failed unexpectedly.")
        finally:
            if self._verification_task is asyncio.current_task():
                self._verification_task = None
            if generation == self._generation:
                self._notify_presentation()

    async def async_shutdown(self):
        """Close admission, fence late results and drain reads, sends and readback."""
        self._closing = True
        for _, close in list(self._presentation_listeners.values()):
            self._close_presentation(close)
        self._generation += 1
        self._invalidate_readback()
        await super().async_shutdown()
        tasks = set(self._verification_tasks)
        tasks.update(task for task in (self._read_task, self._send_task) if task is not None)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
