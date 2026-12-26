"""Shared metadata-only native status; no extra physical-board refresh loop."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal, TypedDict

from .platform_setup import measure

if TYPE_CHECKING:
    from homeassistant.core import Event, HomeAssistant

    from .native_entry import VestaHomeConfigEntry

with measure("native_status_import"):
    from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
    from homeassistant.core import callback
    from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
    from homeassistant.helpers.entity import EntityCategory
    from homeassistant.helpers.update_coordinator import (
        CoordinatorEntity,
        DataUpdateCoordinator,
        UpdateFailed,
    )
    from homeassistant.util.dt import as_local

    from .board_settings_host import board_visibility_stamp
    from .const import CONF_PLAYGROUND, CONF_PRODUCT, DOMAIN
    from .native_read import NativeRead, NativeScopeChanged

KEY = "vestahome_native_status"

type StatusKey = Literal[
    "connection_status",
    "last_observation",
    "last_publication",
    "rotation",
    "next_publication",
    "next_publication_summary",
]


class StatusProjection(TypedDict, total=False):
    """Metadata from one admitted native read."""

    next_publication: datetime | None
    all_paused: bool
    current_start: datetime | None
    rotation: str | None
    visibility_stamp: tuple[object, int] | None
    visible: bool
    observed: datetime | None


class NativeStatus(DataUpdateCoordinator[StatusProjection]):
    def __init__(self, hass: HomeAssistant, entry: VestaHomeConfigEntry, *, note=False) -> None:
        import logging

        from homeassistant.helpers.start import async_at_started

        board = getattr(entry, "runtime_data", None)
        if board is None:
            raise RuntimeError("VestaHome board runtime is unavailable.")
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name="VestaHome status",
            config_entry=entry,
            update_interval=timedelta(seconds=60),
        )
        self.entry = entry
        self.board = board
        self.note = note
        self.published: datetime | None = None
        self.data = {}
        self.last_update_success = False
        # Optional projections must not delay entity registration or race the
        # remaining entries' binding setup. HA owns and retires this callback.
        entry.async_on_unload(async_at_started(hass, self._async_first_refresh))

    async def _async_first_refresh(self, _hass: HomeAssistant) -> None:
        if self.current():
            await self.async_refresh()

    def current(self) -> bool:
        return getattr(self.entry, "runtime_data", None) is self.board and not self.board.closed

    @callback
    def push(self) -> None:
        if self.current():
            # An observation does not prove schedule-read recovery and must
            # not postpone the independent metadata refresh timer.
            self.async_update_listeners()

    @callback
    def publication(self, event: Event[dict[str, object]]) -> None:
        if self.current() and event.data.get("entry_id") == self.entry.entry_id:
            self.published = event.time_fired
            self.push()

    @callback
    def note_publication(self) -> None:
        if self.note and self.current():
            from .note_playground import STORAGE_KEY

            note = self.hass.data.get(STORAGE_KEY)
            if note is not None:
                self.published = note.last_observed_at
                self.push()

    async def _async_update_data(self) -> StatusProjection:
        try:
            return await self.read()
        except Exception as error:
            from logging import getLogger

            trace, site = error.__traceback__, None
            while trace is not None:
                module = trace.tb_frame.f_globals.get("__name__", "")
                if module.startswith("custom_components.vestahome."):
                    site = f"{module}.{trace.tb_frame.f_code.co_name}:{trace.tb_lineno}"
                trace = trace.tb_next
            getLogger(__name__).debug("Native metadata read failed at %s.", site or "unknown")
            raise UpdateFailed(
                "VestaHome status is unavailable.",
                translation_domain=DOMAIN,
                translation_key="native_status_unavailable",
            ) from None

    async def read(self) -> StatusProjection:
        if not self.current():
            return {}
        for attempt in range(2):
            try:
                read = NativeRead(self.hass)
                if self.note:
                    from .domain.history import NOTE_HISTORY_TARGET

                    (
                        visible,
                        stamp,
                        next_due,
                        all_paused,
                        current_start,
                    ) = await read.note_schedule_status()
                    rotation = await read.rotation_status(NOTE_HISTORY_TARGET) if visible else None
                    note, epoch = stamp
                    return (
                        {
                            "next_publication": next_due,
                            "all_paused": all_paused,
                            "current_start": current_start,
                            "visibility_stamp": stamp,
                            "visible": visible,
                            "observed": note.last_observed_at if visible else None,
                            "rotation": rotation,
                        }
                        if self.current() and note.visibility_epoch == epoch
                        else {}
                    )
                if read.connected is not None and self.entry.entry_id not in read.targets.values():
                    return {}
                stamp = board_visibility_stamp(self.hass, self.entry.entry_id)
                next_due, all_paused, current_start = await read.schedule_status(
                    self.entry.entry_id
                )
                rotation = await read.rotation_status(self.entry.entry_id)
                if not self.current():
                    return {}
                return {
                    "next_publication": next_due,
                    "all_paused": all_paused,
                    "current_start": current_start,
                    "rotation": rotation,
                    "visibility_stamp": stamp,
                }
            except NativeScopeChanged:
                # Concurrent entry setup can replace bindings during this read.
                # Discard both values and capture fresh owners once, after the
                # retained work drained; never retry authority/storage failures.
                if attempt or not self.current():
                    raise
        return {}


def owner(hass: HomeAssistant, entry: VestaHomeConfigEntry, *, note=False) -> NativeStatus:
    key = (entry.entry_id, "Note") if note else entry.entry_id
    owners: dict[str | tuple[str, str], NativeStatus] = hass.data.setdefault(KEY, {})
    if (status := owners.get(key)) is not None and status.current():
        return status
    status = owners[key] = NativeStatus(hass, entry, note=note)
    if not note:
        entry.async_on_unload(hass.bus.async_listen("vestahome_published", status.publication))
        entry.async_on_unload(status.board.async_add_metadata_listener(status.push, status.push))

    @callback
    def retire() -> None:
        # HA interprets a non-None unload result as an awaitable. Removing this
        # exact owner is synchronous and must not return the removed instance.
        if owners.get(key) is status:
            owners.pop(key)

    entry.async_on_unload(retire)
    return status


def device_info(entry: VestaHomeConfigEntry) -> DeviceInfo:
    if entry.data.get(CONF_PLAYGROUND) is True:
        from .playground_presentation import playground_device

        return _playground_device_info(playground_device(entry))
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Vestaboard",
        model=entry.data.get(CONF_PRODUCT, "Flagship"),
    )


def note_device_info() -> DeviceInfo:
    from .playground_presentation import playground_note_device

    return _playground_device_info(playground_note_device())


def _playground_device_info(descriptor: tuple[str, str, str]) -> DeviceInfo:
    identity, name, model = descriptor
    return DeviceInfo(
        identifiers={(DOMAIN, identity)},
        name=name,
        manufacturer="VestaHome",
        model=model,
        entry_type=DeviceEntryType.SERVICE,
    )


class BoardStatusSensor(CoordinatorEntity[NativeStatus], SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, status: NativeStatus, key: StatusKey) -> None:
        super().__init__(status, context=key)
        self.key = key
        if key in {"connection_status", "last_observation", "last_publication", "next_publication"}:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key == "next_publication":
            # Preserve the timestamp and its unique ID for automations. A blank
            # timestamp must remain None, even when the primary text says why.
            self._attr_entity_registry_visible_default = False
        qualifier = "note_" if status.note else ""
        self._attr_unique_id = f"{status.entry.entry_id}_{qualifier}{key}"
        self._attr_translation_key = key
        self._attr_device_info = note_device_info() if status.note else device_info(status.entry)
        if key in {"last_observation", "last_publication", "next_publication"}:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "rotation":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["idle", "running", "uncertain"]
        elif key == "connection_status":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["ready", "unavailable"]

    @property
    def available(self) -> bool:
        return self.coordinator.current() and (
            self.key in {"connection_status", "last_observation", "last_publication"}
            or self.coordinator.last_update_success
        )

    @property
    def native_value(self) -> str | datetime | None:
        status = self.coordinator
        if status.note:
            data = status.data or {}
            stamp = data.get("visibility_stamp")
            visible = (
                status.last_update_success
                and data.get("visible")
                and stamp is not None
                and stamp[0].visibility_epoch == stamp[1]
            )
            if self.key == "connection_status":
                return "ready" if visible else "unavailable"
            if not visible:
                return None
            if self.key == "last_observation":
                return data.get("observed")
            if self.key == "last_publication":
                return status.published or data.get("observed")
        if self.key == "connection_status":
            return "ready" if status.board.last_update_success else "unavailable"
        if self.key == "last_observation":
            return status.board.last_observed_at
        if self.key == "last_publication":
            if getattr(status.board, "virtual", False):
                return status.board.last_observed_at
            return status.published
        if self.key == "rotation":
            return (status.data or {}).get("rotation")
        data = status.data or {}
        due = data.get("next_publication")
        if self.key == "next_publication_summary":
            if not self.available or "next_publication" not in data:
                return None
            return "None scheduled" if due is None else as_local(due).strftime("%Y-%m-%d %H:%M %Z")
        return due


def sensors(
    hass: HomeAssistant, entry: VestaHomeConfigEntry, *, note=False
) -> list[BoardStatusSensor]:
    status = owner(hass, entry, note=note)
    keys: tuple[StatusKey, ...] = (
        "connection_status",
        "last_observation",
        "last_publication",
        "rotation",
        "next_publication",
        "next_publication_summary",
    )
    return [BoardStatusSensor(status, key) for key in keys]
