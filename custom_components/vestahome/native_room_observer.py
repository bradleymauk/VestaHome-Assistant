"""Observe native device names and areas without copying registry values to the catalog."""

import asyncio
import contextvars
import logging
from functools import partial

from .domain.library import LibraryError
from .gateway_commit_fence import CommitFence
from .library_database import LibraryStorageError
from .room_catalog import room_catalog

_LOGGER = logging.getLogger(__name__)
_UNAVAILABLE = ("unavailable",)


def native_snapshot(native, rooms, collection, entities=()):
    """Capture actual device assignments and override references on the HA loop."""
    boards = tuple(sorted(native.capture(), key=lambda row: row.entry_id))
    if not boards:
        return (), None, ()
    catalog = room_catalog(rooms, collection)
    room_ids = {row["id"] for row in catalog["rooms"]}
    if any(
        area is not None and area not in room_ids
        for row in boards
        for area in (row.area_id, getattr(row, "note_area_id", None))
    ):
        raise LibraryError("shared_board_registry_changed")
    # Entity overrides remain independent HA state. They are never selected as
    # the device's room or written back to the registry/portable profile.
    overrides = []
    for row in entities:
        if (
            len(overrides) >= 4096
            or type(row) is not tuple
            or len(row) != 3
            or type(row[0]) is not str
            or not 1 <= len(row[0]) <= 256
            or any(
                value is not None and (type(value) is not str or len(value) > 256) for value in row
            )
            or row[2] is not None
            and row[2] not in room_ids
        ):
            raise LibraryError("shared_board_registry_changed")
        overrides.append(row)
    return boards, catalog["revision"], tuple(sorted(overrides))


class NativeRoomObserver:
    """One retained, coalesced writer; events are signals, not trusted metadata."""

    def __init__(self, library, capture, listen, event_types, observe=None):
        self.library, self.capture, self.listen = library, capture, listen
        self.connected = library.connected_library
        self.event_types = event_types
        self.removers = []
        self.task = None
        self.fence = None
        self.closed = False
        self.paused = False
        self.dirty = False
        self.capture_failed = False
        self.snapshot = None
        self.observe = observe

    def start(self):
        self.snapshot = self._capture()
        try:
            for event_type in self.event_types:
                self.removers.append(self.listen(event_type, self.signal))
        except Exception:
            self.begin_close()
            raise

    def _capture(self):
        try:
            snapshot = self.capture()
        except Exception:
            if not self.capture_failed:
                _LOGGER.warning("Native room metadata is unavailable")
            self.capture_failed = True
            return _UNAVAILABLE
        self.capture_failed = False
        return snapshot

    def _ready(self):
        library = self.library
        return (
            not self.closed
            and not self.paused
            and getattr(library, "native_room_observer", None) is self
            and library._stop_task is None
            and library.connected_library is self.connected
            and self.connected is not None
            and library.service.state == "ready"
            and not library.service.backup_paused
        )

    def _admit(self):
        if not self._ready():
            raise LibraryError("native_metadata_retired")

    def signal(self, *_event):
        if self.closed:
            return
        self.dirty = True
        if self.task is None and self._ready():
            # Native Save attribution and private caller contexts must not flow
            # into a system-owned metadata invalidation transaction.
            self.task = asyncio.create_task(
                self._run(),
                name="vestahome-native-room-metadata",
                context=contextvars.Context(),
                eager_start=False,
            )

    async def _run(self):
        try:
            while self.dirty and self._ready():
                self.dirty = False
                snapshot = self._capture()
                if (
                    self.observe is not None
                    and snapshot != _UNAVAILABLE
                    and self.snapshot != _UNAVAILABLE
                    and self.snapshot[0] != snapshot[0]
                ):
                    await self.observe(self.snapshot[0], snapshot[0], self._admit)
                    snapshot = self._capture()
                if snapshot == self.snapshot:
                    continue
                fence = self.fence = CommitFence(self._admit)
                try:
                    await self.connected._call(
                        partial(self.connected.repository._invalidate_native_metadata, fence.claim),
                        ready=self._admit,
                    )
                except LibraryStorageError as error:
                    if error.code == "library_busy" and self._ready():
                        self.dirty = True
                        worker = self.library.service._worker
                        if worker is not None and not worker.done():
                            await asyncio.shield(worker)
                            continue
                    raise
                finally:
                    fence.retire()
                    self.fence = None
                self.snapshot = snapshot
        except LibraryStorageError as error:
            self.dirty = True
            if self._ready() or error.code not in ("library_closed", "library_not_ready"):
                _LOGGER.error("Native room metadata invalidation was not confirmed")
        except LibraryError as error:
            self.dirty = True
            if error.code != "native_metadata_retired" or self._ready():
                _LOGGER.error("Native room metadata invalidation was not confirmed")
        except Exception:
            self.dirty = True
            _LOGGER.error("Native room metadata invalidation was not confirmed")
        finally:
            self.task = None

    async def pause_for_backup(self):
        self.paused = True
        self.dirty = True
        if self.fence is not None:
            self.fence.retire()
        await self.drain()

    def resume_after_backup(self):
        self.paused = False
        self.signal()

    def begin_close(self):
        self.closed = True
        if self.fence is not None:
            self.fence.retire()
        removers, self.removers = self.removers, []
        for remove in removers:
            try:
                remove()
            except Exception:
                _LOGGER.error("Native room metadata listener cleanup was not confirmed")

    async def drain(self):
        if self.task is not None:
            await asyncio.shield(self.task)

    async def stop(self):
        self.begin_close()
        await self.drain()


def attach(hass, library, native, rooms):
    """Observe existing connected owners only; startup captures without SQL writes."""
    if library.connected_library is None or library.service.state != "ready":
        return
    if getattr(library, "native_room_observer", None) is not None:
        return
    from homeassistant.core import callback
    from homeassistant.helpers import (
        area_registry,
        device_registry,
        entity_registry,
        floor_registry,
    )

    def capture():
        from .board_settings_host import DATA_KEY

        owner = hass.data.get(DATA_KEY)
        if (
            owner is None
            or owner.closed
            or owner.management is None
            or owner.management.native is not native
        ):
            raise LibraryError("shared_board_registry_changed")
        configured = {entry.entry_id for entry in native.entries()}
        overrides = (
            (row.entity_id, row.device_id, row.area_id)
            for row in entity_registry.async_get(hass).entities.values()
            if row.config_entry_id in configured
        )
        return native_snapshot(native, rooms(), library.service._startup_collection, overrides)

    def listen(event_type, signal):
        @callback
        def changed(_event):
            signal()

        return hass.bus.async_listen(event_type, changed)

    async def observe(before, after, admission):
        from .board_settings_host import DATA_KEY
        from .refresh_changes import changed

        owner = hass.data[DATA_KEY]
        while getattr(owner, "busy", False):
            await asyncio.shield(owner._pending)
            admission()
        # Tests and early composition may expose only the native read adapter.
        method = getattr(owner.management, "observe_external_rooms", None)
        if method is not None:
            current = tuple(native.capture())
            retired = await method(before, current, admission)

            def note_metadata(rows):
                return tuple(
                    (row.note_device_id, row.note_name, row.note_area_id)
                    for row in rows
                    if row.virtual
                )

            # The raw registry event can precede completed-receipt retirement.
            # Notify readers again only after the new baseline is available.
            if note_metadata(before) != note_metadata(current):
                changed(owner, "boards", "note_current")
            elif retired:
                changed(owner, "boards")

    library.native_room_observer = observer = NativeRoomObserver(
        library,
        capture,
        listen,
        (
            device_registry.EVENT_DEVICE_REGISTRY_UPDATED,
            entity_registry.EVENT_ENTITY_REGISTRY_UPDATED,
            area_registry.EVENT_AREA_REGISTRY_UPDATED,
            floor_registry.EVENT_FLOOR_REGISTRY_UPDATED,
        ),
        observe,
    )
    observer.start()
