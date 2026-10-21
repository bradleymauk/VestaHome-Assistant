"""HA virtual Playground: durable local Current, never physical provider I/O."""

import asyncio
from datetime import datetime

from homeassistant.exceptions import ConfigEntryError

from .domain.message import LogicalMessage
from .domain.publication import PublishStatus, ReadbackStatus
from .errors import InvalidPublishMessage, LocalApiError, OperationBusy
from .history_capture import PublishHistory
from .presentation_source import PresentationSource
from .transition_options import validate_transition


class PlaygroundUnavailable(LocalApiError):
    code = "playground_unavailable"


class PlaygroundCoordinator(PresentationSource):
    """One HA-owned virtual target backed by the existing serialized SQL worker."""

    virtual = True
    readback_status = ReadbackStatus.IDLE

    def __init__(self, owner, *, target_id="virtual-playground", name=lambda: "Playground"):
        self._owner = owner
        self._closing = False
        self._presentation_listeners = {}
        self._write_task = None
        self._snapshot = None
        self._visual_transition = None
        self.publish_status = PublishStatus.IDLE
        self.last_update_success = False
        self.last_observed_at = None
        self._history = (
            PublishHistory(owner.service, target_id, name, "playground", self._notify_presentation)
            if owner.service.history_configured
            else None
        )

    @property
    def history_status(self):
        return self._history.status if self._history else "idle"

    @property
    def closed(self):
        return self._closing

    @property
    def data(self):
        return self._snapshot.message if self._snapshot is not None else None

    @property
    def visual_transition(self):
        """Bounded transient hint for the last accepted publication, never stored."""
        return dict(self._visual_transition) if self._visual_transition is not None else None

    def _accept(self, snapshot, options=None):
        self._snapshot = snapshot
        self._visual_transition = dict(options) if options is not None else None
        self.last_observed_at = (
            datetime.fromisoformat(snapshot.published_utc) if snapshot.published_utc else None
        )
        self.last_update_success = True

    async def async_start(self):
        await self._owner.async_start()
        try:
            self._accept(await self._owner.service.async_get_playground())
        except Exception:
            raise ConfigEntryError("Private Playground storage is unavailable.") from None

    async def async_request_refresh(self):
        if self._closing:
            raise asyncio.CancelledError()
        if self._write_task is not None and not self._write_task.done():
            raise OperationBusy()
        try:
            await self._owner.async_start()
            snapshot = await self._owner.service.async_get_playground()
            if self._closing:
                raise asyncio.CancelledError()
            self._accept(snapshot)
            self.publish_status = PublishStatus.IDLE
        except Exception:
            self.last_update_success = False
            raise PlaygroundUnavailable() from None
        finally:
            self._notify_presentation()

    async def _commit(self, message, options, capture, admission=None):
        try:
            if admission is not None:
                admission()
            if self._history:
                snapshot = await self._history.async_virtual(capture, self._snapshot.revision)
            else:
                snapshot = await self._owner.service.async_publish_playground(
                    message, self._snapshot.revision
                )
            self._accept(snapshot, options)
            self.publish_status = PublishStatus.ACKNOWLEDGED
            return True
        except Exception:
            self.publish_status = PublishStatus.FAILED
            return False
        finally:
            self._notify_presentation()

    async def async_publish(self, message, *, admission=None, **options):
        if not isinstance(message, LogicalMessage):
            raise InvalidPublishMessage()
        validate_transition(**options)
        if self._closing:
            raise asyncio.CancelledError()
        if self._write_task is not None and not self._write_task.done():
            raise OperationBusy()
        self.publish_status = PublishStatus.SENDING
        self._notify_presentation()
        # The retained safe-result task owns the complete durable update. Caller
        # cancellation/unload must not cancel a thread or falsely claim rollback.
        self._write_task = asyncio.create_task(
            self._commit(
                message,
                {key: value for key, value in options.items() if value is not None},
                self._history.prepare(message) if self._history else None,
                admission,
            ),
            name="vestahome-playground",
        )
        if not await asyncio.shield(self._write_task):
            raise PlaygroundUnavailable()
        if self._closing:
            raise asyncio.CancelledError()

    async def async_shutdown(self, _event=None):
        self._closing = True
        self._close_presentations()
        if self._write_task is not None:
            try:
                async with asyncio.timeout(60):
                    await asyncio.shield(self._write_task)
            except TimeoutError:
                raise ConfigEntryError("Playground shutdown is incomplete.") from None
        if self._history:
            await self._history.async_close()
