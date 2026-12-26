"""HA virtual Playground: durable local Current, never physical provider I/O."""

import asyncio
import logging
from dataclasses import replace
from datetime import datetime

from homeassistant.exceptions import ConfigEntryError

from .domain.message import LogicalMessage
from .domain.publication import PublishStatus, ReadbackStatus
from .errors import InvalidPublishMessage, LocalApiError, OperationBusy
from .history_capture import PublishHistory
from .presentation_source import PresentationSource
from .transition_options import validate_transition

_LOGGER = logging.getLogger(__name__)


class PlaygroundUnavailable(LocalApiError):
    code = "playground_unavailable"


class PlaygroundCoordinator(PresentationSource):
    """One HA-owned virtual target backed by the existing serialized SQL worker."""

    virtual = True
    readback_status = ReadbackStatus.IDLE

    def __init__(
        self,
        owner,
        *,
        target_id="virtual-playground",
        name=lambda: "Playground",
        action_provider=None,
        hass=None,
    ):
        from .publication_events import PublicationEvents

        self.publication_events = PublicationEvents(hass, target_id, virtual=True)
        from .activity import BoardActivity

        self.activity = BoardActivity(hass, target_id)
        self._owner = owner
        self._target_id = target_id
        self._action_provider = action_provider
        self._closing = False
        self._initialize_presentation()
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
    def atomic_schedule_settlement(self):
        return self._history is not None

    @property
    def closed(self) -> bool:
        return self._closing

    @property
    def data(self):
        return self._snapshot.message if self._snapshot is not None else None

    @property
    def current_revision(self):
        return self._snapshot.revision if self._snapshot is not None else None

    @property
    def visual_transition(self):
        """Bounded transient hint for the last accepted publication, never stored."""
        return dict(self._visual_transition) if self._visual_transition is not None else None

    def _accept(self, snapshot, options=None):
        if options is not None:
            self.activity.acknowledged(snapshot.message)
        else:
            self.activity.observed(snapshot.message)
        self._snapshot = snapshot
        self._visual_transition = dict(options) if options is not None else None
        self.last_observed_at = (
            datetime.fromisoformat(snapshot.published_utc) if snapshot.published_utc else None
        )
        self.last_update_success = True
        self._notify_current(self._owner, (self.last_update_success, self.data))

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
            self._notify_current(self._owner, (self.last_update_success, self.data))
            raise PlaygroundUnavailable() from None
        finally:
            self._notify_presentation()

    async def _commit(
        self, message, options, capture, admission, actions, action_capture, replacement
    ):
        try:
            if admission is not None:
                admission()
            from .publication_events import dispatched, published

            dispatched(self)
            from .publication_scope import PUBLICATION_SCOPE, ROTATION_DELIVERY

            if self._history and capture is not None:
                snapshot = await self._history.async_virtual(
                    capture, self._snapshot.revision, admission=admission, replacement=replacement
                )
            elif PUBLICATION_SCOPE.get() is not None:
                from .guarded_playground import publish

                snapshot = await publish(
                    self._owner.service, message, self._snapshot.revision, admission
                )
            else:
                snapshot = await self._owner.service.async_publish_playground(
                    message, self._snapshot.revision
                )

            def committed():
                published(
                    self,
                    activity=getattr(self._owner.service, "publication_activity", None) is None,
                )
                if actions is not None:
                    try:
                        actions.acknowledged(action_capture)
                    except Exception:
                        _LOGGER.error(
                            "Publish action admission failed; Playground publication is unchanged."
                        )

            try:
                self._accept(snapshot, options)
            finally:
                delivery = ROTATION_DELIVERY.get()
                if delivery is None:
                    committed()
                else:
                    delivery.defer(committed)
            self.publish_status = PublishStatus.ACKNOWLEDGED
            return True
        except Exception as error:
            from .publication_events import current

            if (attempt := current(self)) is not None:
                attempt.failure(error)
            self.publish_status = PublishStatus.FAILED
            return False
        finally:
            self._notify_presentation()

    async def async_publish(self, message, *, admission=None, **options):
        """Use the common target arbiter when this Playground is linked."""
        if not isinstance(message, LogicalMessage):
            raise InvalidPublishMessage()
        validate_transition(**options)
        from .publication_events import operation

        with operation(self):
            return await self._async_publish_arbitrated(message, admission=admission, **options)

    async def _async_publish_arbitrated(self, message, *, admission=None, **options):
        rotations = getattr(self._owner, "connected_rotations", None)
        provider = getattr(self._owner, "assistant_playground", None)
        linked = provider() if provider is not None else None
        if (
            rotations is not None
            and linked is not None
            and rotations.resolve(linked.native) is self
        ):
            return await rotations.publish_single(
                self,
                lambda *, replacement: self._async_publish_captured(
                    message, admission=admission, replacement=replacement, **options
                ),
                admission=admission,
            )
        return await self._async_publish_captured(message, admission=admission, **options)

    async def _async_publish_captured(
        self, message, *, admission=None, replacement=None, **options
    ):
        if not isinstance(message, LogicalMessage):
            raise InvalidPublishMessage()
        validate_transition(**options)
        from .publication_events import operation

        with operation(self):
            return await self._async_publish_admitted(
                message, admission=admission, replacement=replacement, **options
            )

    async def _async_publish_admitted(self, message, *, admission, replacement, **options):
        if self._closing:
            raise asyncio.CancelledError()
        if self._write_task is not None and not self._write_task.done():
            raise OperationBusy()
        from .publication_scope import ROTATION_SLOT, drain_publication_task

        capture = (
            self._history.prepare(message) if self._history and not ROTATION_SLOT.get() else None
        )
        if replacement is not None and capture is None:
            raise PlaygroundUnavailable()
        self.publish_status = PublishStatus.SENDING
        self._notify_presentation()
        provider = getattr(self._owner, "assistant_playground", None)
        linked = provider() if provider is not None else None
        if capture is not None and linked is not None and linked.native == self._history.target_id:
            capture = replace(capture, summary=replace(capture.summary, target_id=linked.identity))
        actions = self._action_provider() if self._action_provider is not None else None
        try:
            action_capture = (
                actions.capture(
                    self._target_id, capture.summary.identity if capture is not None else None
                )
                if actions is not None
                else None
            )
        except Exception:
            action_capture = None
        from .publication_events import current

        if (attempt := current(self)) is not None:
            attempt.retained = True
        # The retained safe-result task owns the complete durable update. Caller
        # cancellation/unload must not cancel a thread or falsely claim rollback.
        self._write_task = asyncio.create_task(
            self._commit(
                message,
                {key: value for key, value in options.items() if value is not None},
                capture,
                admission,
                actions,
                action_capture,
                replacement,
            ),
            name="vestahome-playground",
        )
        committed = (
            await drain_publication_task(self._write_task)
            if replacement is not None
            else await asyncio.shield(self._write_task)
        )
        if not committed:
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
