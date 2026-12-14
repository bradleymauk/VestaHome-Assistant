"""Private post-commit invalidation signals; no content, identities or HA bus."""

import asyncio
import logging
import threading

SCOPES = frozenset(
    {
        "library",
        "schedules",
        "history",
        "boards",
        "computers",
        "display",
        "note_library",
        "note_history",
        "note_schedules",
        "note_current",
        "publication_activity",
    }
)
PAIRED_SCOPES = SCOPES - {"computers", "publication_activity"}
_LOGGER = logging.getLogger(__name__)


def changed(owner, *scopes):
    """A notification failure never changes a committed operation's outcome."""
    callback = getattr(owner, "_refresh_notify", None)
    if callback is not None:
        try:
            callback(scopes)
        except Exception:
            _LOGGER.error("Refresh notification was not confirmed")


class RefreshChanges:
    """One bounded cross-thread dirty set, delivered only to admitted listeners."""

    def __init__(self, library):
        self.library = library
        self.loop = None
        self.listeners = set()
        self.lock = threading.Lock()
        self.dirty = set()
        self.scheduled = False
        self.closed = False
        self.enabled = False
        self.removers = []

    def bind_sources(self):
        service = self.library.service
        repository = service._repository
        selected = getattr(repository, "_repository", None)
        history = getattr(service._history, "_store", service._history)
        connected = self.library.connected_library
        shared = getattr(self.library.shared_settings, "host", None)
        sources = [
            repository,
            selected,
            history,
            service._schedules,
            getattr(shared, "store", None),
        ]
        if connected is not None:
            sources.extend((connected.repository, connected.authority.store))
        computers = getattr(service, "computers", None)
        sources.append(getattr(computers, "store", None))
        for source in sources:
            if source is not None:
                source._refresh_notify = self.notify

    def add(self, listener):
        if self.closed or len(self.listeners) >= 32:
            raise ValueError("observation_unavailable")
        self.loop = asyncio.get_running_loop()
        self.bind_sources()
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)

    def notify(self, scopes):
        with self.lock:
            if self.closed or self.loop is None or not self.listeners:
                return
            self.dirty.update(SCOPES.intersection(scopes))
            if self.scheduled or not self.dirty:
                return
            self.scheduled = True
            try:
                self.loop.call_soon_threadsafe(self._deliver)
            except RuntimeError:
                # Native dispatcher error wrappers can include their argument
                # repr. Never let loop retirement expose a ConfigEntry there.
                self.scheduled = False
                _LOGGER.error("Refresh delivery loop is unavailable")

    def _deliver(self):
        with self.lock:
            scopes, self.dirty = frozenset(self.dirty), set()
            self.scheduled = False
        if not self.closed:
            for listener in tuple(self.listeners):
                try:
                    listener(scopes)
                except Exception:
                    _LOGGER.error("Refresh listener delivery was not confirmed")

    def close(self):
        self.closed = True
        for listener in tuple(self.listeners):
            try:
                listener(None)
            except Exception:
                _LOGGER.error("Refresh listener retirement was not confirmed")
        self.listeners.clear()
        removers, self.removers = self.removers, []
        for remove in removers:
            try:
                remove()
            except Exception:
                _LOGGER.error("Refresh listener cleanup was not confirmed")
