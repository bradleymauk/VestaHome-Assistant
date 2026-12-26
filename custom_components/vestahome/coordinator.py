"""HA-native listener-driven reads with an explicit in-flight shutdown barrier."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.dt import utcnow

from ._protocol import publication_payload
from .connection import async_publish_message, async_verify_connection
from .const import CONF_PRODUCT, READBACK_DELAY_SECONDS, board_poll_interval
from .coordinator_shutdown import CoordinatorShutdown, CoordinatorShutdownError
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage, NoteMessage
from .domain.publication import PublishStatus, ReadbackStatus
from .errors import (
    BoardTypeMismatch,
    CannotConnect,
    DeliveryUncertain,
    InvalidAuth,
    LocalApiError,
    OperationBusy,
)
from .history_capture import PublishHistory
from .playground_presentation import board_display_name
from .presentation_source import Listener, PresentationSource

_LOGGER = logging.getLogger(__name__)


class BoardCoordinator(PresentationSource, DataUpdateCoordinator[LogicalMessage | NoteMessage]):
    """One network operation at a time; only reads establish observed current state."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, draft: ConnectionDraft, *, history_owner=None
    ):
        self._action_target = entry.entry_id
        self.product = entry.data.get(CONF_PRODUCT, "Flagship")
        if self.product not in ("Flagship", "Note"):
            raise ConfigEntryError("Local API board product is invalid.")
        from .publication_events import PublicationEvents

        self.publication_events = PublicationEvents(hass, entry.entry_id)
        from .activity import BoardActivity

        self.activity = BoardActivity(hass, entry.entry_id)
        self._closing = False
        self._library_owner = history_owner
        self._shutdown_owner = None
        self._draft = draft
        self._read_lock = asyncio.Lock()
        self._read_task: asyncio.Task[LogicalMessage | NoteMessage] | None = None
        self._generation = 0
        self._refresh_generation = None
        self._publishing = False
        self._publication_admitted = False
        self._send_task = None
        self._verification_task = None
        self._verification_tasks = set()
        self._publish_status = PublishStatus.IDLE
        self._readback_status = ReadbackStatus.IDLE
        self.last_observed_at = None
        self._initialize_presentation()
        self._history = (
            PublishHistory(
                history_owner.service,
                entry.entry_id,
                lambda: board_display_name(hass, entry),
                "physical",
                self._notify_presentation,
            )
            if history_owner is not None
            else None
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="VestaHome board",
            update_interval=timedelta(minutes=board_poll_interval(getattr(entry, "options", {}))),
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
    def closed(self) -> bool:
        """Whether read admission and presentation updates have been stopped."""
        return self._closing

    @property
    def publish_status(self):
        return self._publish_status

    @property
    def history_status(self):
        return self._history.status if self._history else "idle"

    @property
    def readback_status(self):
        return self._readback_status

    def _attach_presentation(self) -> Listener:
        # Keep HA's normal polling ownership without emitting its intermediate
        # read callbacks before health/timestamp restoration has completed.
        if self._history and not self._presentation_listeners:
            self._history.reset_observation()
        return self.async_add_listener(lambda: None, context="websocket")

    @callback
    def _schedule_refresh(self):
        # HA's refresh finally may reschedule after a cancelled read. Once closing,
        # neither that path nor a late listener may install another timer.
        if not self._closing and not self._publishing and self._listeners:
            super()._schedule_refresh()

    async def _async_update_data(self) -> LogicalMessage | NoteMessage:
        generation = self._generation
        async with self._read_lock:
            if self._closing or generation != self._generation:
                raise asyncio.CancelledError()
            self._read_task = asyncio.create_task(
                async_verify_connection(
                    self.hass,
                    self._draft,
                    **({"product": "Note"} if self.product == "Note" else {}),
                ),
                name="vestahome-read",
            )
            try:
                result = await self._read_task
                self._require_current_read(generation)
                if self._history:
                    await self._history.observed(result, capture=bool(self._presentation_listeners))
                    self._require_current_read(generation)
                self.last_observed_at = utcnow()
                self.activity.connection(True)
                self.activity.observed(
                    result, suppress=self._readback_status == ReadbackStatus.PENDING
                )
                return result
            except LocalApiError as error:
                # Stale failures must not change availability or launch reauth.
                self._require_current_read(generation)
                self.activity.connection(False)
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
                self._notify_current(self._library_owner, (self.last_update_success, self.data))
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

    def _validate_publication(self, message, options):
        if type(message) is not (NoteMessage if self.product == "Note" else LogicalMessage):
            raise BoardTypeMismatch()
        publication_payload(message, **options)

    async def async_publish(
        self, message: LogicalMessage | NoteMessage, *, admission=None, **options
    ):
        """Arbitrate every external publisher before entering the provider."""
        self._validate_publication(message, options)
        from .publication_events import operation

        with operation(self):
            if self._closing:
                raise asyncio.CancelledError()
            if self._publication_admitted or self._publishing:
                raise OperationBusy()
            self._publication_admitted = True
            try:
                return await self._async_publish_arbitrated(message, admission=admission, **options)
            finally:
                self._publication_admitted = False

    async def _async_publish_arbitrated(self, message, *, admission=None, **options):
        from .frontend_targets import publication_execution_owner

        rotations = publication_execution_owner(self._library_owner)
        if rotations is not None:
            return await rotations.publish_single(
                self,
                lambda: self._async_publish_captured(message, admission=admission, **options),
                admission=admission,
            )
        scheduler = getattr(self._library_owner, "scheduler", None)
        native = getattr(scheduler, "native_rotations", None)
        if native is not None and scheduler.direct_note_allowed():
            return await native.publish_single(
                self._action_target,
                self,
                lambda: self._async_publish_captured(message, admission=admission, **options),
                admission=admission,
            )
        return await self._async_publish_captured(message, admission=admission, **options)

    async def _async_publish_captured(
        self, message: LogicalMessage | NoteMessage, *, admission=None, **options
    ):
        from .publication_events import operation

        with operation(self):
            return await self._async_publish_admitted(message, admission=admission, **options)

    @property
    def retains_publication_original(self):
        return self._history is not None

    @property
    def atomic_schedule_settlement(self):
        return self._history is not None

    async def _async_publish_admitted(self, message, *, admission=None, **options):
        """Admit one explicit send, cancel obsolete reads and queue one readback."""
        # Preflight cannot disturb good in-flight work or last-known outcomes.
        self._validate_publication(message, options)
        if self._closing:
            raise asyncio.CancelledError()
        if self._publishing:
            raise OperationBusy()
        from .publication_scope import (
            PUBLICATION_SCOPE,
            ROTATION_DELIVERY,
            ROTATION_SLOT,
            SCHEDULE_PUBLICATION_COMMIT,
        )

        delivery = ROTATION_DELIVERY.get()
        capture_history = self._history is not None and not ROTATION_SLOT.get()
        capture = self._history.prepare(message) if capture_history else None
        scope = PUBLICATION_SCOPE.get()
        original = scope.original if capture_history and scope is not None else None
        schedule = SCHEDULE_PUBLICATION_COMMIT.get()
        from .publish_actions_host import KEY as ACTIONS_KEY

        actions = self.hass.data.get(ACTIONS_KEY)
        try:
            action_capture = (
                actions.capture(
                    self._action_target, capture.summary.identity if capture is not None else None
                )
                if actions is not None
                else None
            )
        except Exception:
            action_capture = None
            _LOGGER.error(
                "Publish action metadata was unavailable; physical publication is unchanged."
            )
        action_acknowledged = False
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
        registered = False
        try:
            if capture_history:
                self._history.service.begin_publication_history()
                registered = True
            async with self._read_lock:
                if self._closing or generation != self._generation:
                    raise asyncio.CancelledError()
                if admission is not None:
                    admission()
                from .publication_events import dispatched as event_dispatched

                event_dispatched(self)
                dispatched = True
                self._send_task = asyncio.create_task(
                    async_publish_message(self.hass, self._draft, message, **options),
                    name="vestahome-send",
                )
                await self._send_task
                from .publication_events import published

                self._publish_status = PublishStatus.ACKNOWLEDGED
                ephemeral_activity = (
                    self._history is None
                    or getattr(self._history.service, "publication_activity", None) is None
                )
                if delivery is not None:

                    def committed():
                        self.activity.acknowledged(message)
                        published(self, activity=ephemeral_activity)
                        self._notify_publish_action(actions, action_capture)

                    delivery.defer(committed)
                if self._history is not None and not capture_history:
                    # Rotation history owns the publication row, but matching
                    # physical readback still belongs to this acknowledged send.
                    self._history.seed_acknowledged_readback(message)
                history_task = (
                    self._history.acknowledged(capture, original=original, schedule=schedule)
                    if capture_history
                    else None
                )
                if self._closing or asyncio.current_task().cancelling():
                    if delivery is not None:
                        # The provider already returned ACK. Let the Rotation
                        # owner commit its exact claim even during shutdown.
                        return
                    raise asyncio.CancelledError()
                self._readback_status = ReadbackStatus.PENDING
                task = asyncio.create_task(
                    self._async_readback(generation, message), name="vestahome-readback"
                )
                self._verification_task = task
                self._verification_tasks.add(task)
                task.add_done_callback(self._verification_tasks.discard)
                if delivery is None:
                    saved = (
                        await asyncio.shield(history_task) if history_task is not None else False
                    )
                    if (original is not None or schedule is not None) and not saved:
                        raise DeliveryUncertain()
                    if saved or not capture_history:
                        self.activity.acknowledged(message)
                        published(self, activity=ephemeral_activity)
                        action_acknowledged = True
        except asyncio.CancelledError:
            if self._publish_status != PublishStatus.ACKNOWLEDGED:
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
            if registered:
                self._history.service.end_publication_history()
            self._send_task = None
            self._publishing = False
            if action_acknowledged:
                self._notify_publish_action(actions, action_capture)
            self._schedule_refresh()
            self._notify_presentation()

    @staticmethod
    def _notify_publish_action(actions, capture):
        if actions is not None:
            try:
                actions.acknowledged(capture)
            except Exception:
                _LOGGER.error("Publish action admission failed; physical publication is unchanged.")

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
        if self._shutdown_owner is None:
            self._shutdown_owner = CoordinatorShutdown(self, super().async_shutdown)
        try:
            await self._shutdown_owner.close()
        except CoordinatorShutdownError:
            raise ConfigEntryError("Board shutdown is incomplete.") from None
