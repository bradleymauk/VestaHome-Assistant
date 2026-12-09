"""Bounded loop-owned subscriptions shared by real and virtual board targets."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, NamedTuple

from homeassistant.core import callback

from .errors import OperationBusy

if TYPE_CHECKING:
    from .domain.message import LogicalMessage, NoteMessage
    from .library_host import LibraryHost

_LOGGER = logging.getLogger(__name__)
MAX_PRESENTATION_LISTENERS = 64

type Listener = Callable[[], None]


class _Subscription(NamedTuple):
    update: Listener
    close: Listener
    detach: Listener | None


class PresentationSource:
    """Own presentation and metadata listeners for physical and virtual boards."""

    def _initialize_presentation(self) -> None:
        self._presentation_listeners: dict[object, _Subscription] = {}
        self._metadata_listeners: dict[object, _Subscription] = {}
        self._last_signaled_current: tuple[bool, LogicalMessage | NoteMessage | None] | None = None

    @property
    def closed(self) -> bool:
        raise NotImplementedError

    def _attach_presentation(self) -> Listener | None:
        return None

    @callback
    def _notify_current(
        self, owner: LibraryHost | None, observed: tuple[bool, LogicalMessage | NoteMessage | None]
    ) -> None:
        changes = getattr(owner, "refresh_changes", None)
        if changes is None or self.closed:
            return
        if observed != self._last_signaled_current:
            self._last_signaled_current = observed
            changes.notify(("display",))

    @callback
    def async_add_presentation_listener(self, update: Listener, close: Listener) -> Listener:
        return self._add_listener(self._presentation_listeners, update, close, content=True)

    @callback
    def async_add_metadata_listener(self, update: Listener, close: Listener) -> Listener:
        """Observe settled state without content-view, History or polling admission."""
        return self._add_listener(self._metadata_listeners, update, close, content=False)

    def _add_listener(
        self,
        listeners: dict[object, _Subscription],
        update: Listener,
        close: Listener,
        *,
        content: bool,
    ) -> Listener:
        if self.closed or len(listeners) >= MAX_PRESENTATION_LISTENERS:
            raise OperationBusy()
        detach = self._attach_presentation() if content else None
        token = object()
        listeners[token] = _Subscription(update, close, detach)

        @callback
        def remove() -> None:
            subscription = listeners.pop(token, None)
            if subscription is not None and subscription.detach is not None:
                subscription.detach()

        return remove

    @callback
    def _notify_presentation(self) -> None:
        registries = (self._presentation_listeners, self._metadata_listeners)
        snapshots = [(registry, tuple(registry.items())) for registry in registries]
        for listeners, snapshot in snapshots:
            for token, subscription in snapshot:
                if self.closed:
                    return
                # An earlier callback may have removed this listener.
                if token not in listeners:
                    continue
                try:
                    subscription.update()
                except Exception:
                    _LOGGER.error("Board presentation update failed.")
                    if listeners.pop(token, None) is not None:
                        self._close_subscription(subscription)

    @staticmethod
    def _close_subscription(subscription: _Subscription) -> None:
        for cleanup in (subscription.detach, subscription.close):
            if cleanup is not None:
                try:
                    cleanup()
                except Exception:
                    _LOGGER.error("Board presentation close failed.")

    @callback
    def _close_presentations(self) -> None:
        for listeners in (self._presentation_listeners, self._metadata_listeners):
            for token in tuple(listeners):
                if (subscription := listeners.pop(token, None)) is not None:
                    self._close_subscription(subscription)
