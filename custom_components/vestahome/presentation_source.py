"""Bounded loop-owned subscriptions shared by real and virtual board targets."""

import logging

from homeassistant.core import callback

from .errors import OperationBusy

_LOGGER = logging.getLogger(__name__)
MAX_PRESENTATION_LISTENERS = 64


class PresentationSource:
    """Host supplies closed state, listener registry and optional polling hook."""

    def _attach_presentation(self):
        return lambda: None

    @callback
    def _notify_current(self, owner):
        changes = getattr(owner, "refresh_changes", None)
        if changes is None or self.closed:
            return
        observed = (self.last_update_success, self.data)
        if observed != getattr(self, "_last_signaled_current", None):
            self._last_signaled_current = observed
            changes.notify(("display",))

    @callback
    def async_add_presentation_listener(self, update, close):
        if self.closed or len(self._presentation_listeners) >= MAX_PRESENTATION_LISTENERS:
            raise OperationBusy()
        remove_host = self._attach_presentation()
        token = object()
        self._presentation_listeners[token] = (update, close)

        @callback
        def remove():
            if self._presentation_listeners.pop(token, None) is not None:
                remove_host()

        return remove

    @callback
    def async_add_metadata_listener(self, update, close):
        """Observe settled state without content-view, History or polling admission."""
        if self.closed or len(self._metadata_listeners) >= MAX_PRESENTATION_LISTENERS:
            raise OperationBusy()
        token = object()
        self._metadata_listeners[token] = (update, close)

        @callback
        def remove():
            self._metadata_listeners.pop(token, None)

        return remove

    @callback
    def _notify_presentation(self):
        if self.closed:
            return
        for update, close in [
            *self._presentation_listeners.values(),
            *self._metadata_listeners.values(),
        ]:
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
            _LOGGER.error("Board presentation close failed.")

    @callback
    def _close_presentations(self):
        for _, close in [
            *self._presentation_listeners.values(),
            *self._metadata_listeners.values(),
        ]:
            self._close_presentation(close)
