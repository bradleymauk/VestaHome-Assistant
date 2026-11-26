"""Shared metadata-only native status; no extra physical-board refresh loop."""

from datetime import timedelta

from .platform_setup import measure

with measure("native_status_import"):
    from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
    from homeassistant.core import callback
    from homeassistant.helpers.device_registry import DeviceInfo
    from homeassistant.helpers.update_coordinator import (
        CoordinatorEntity,
        DataUpdateCoordinator,
        UpdateFailed,
    )

    from .const import CONF_PLAYGROUND, DOMAIN
    from .native_read import NativeRead, NativeScopeChanged

KEY = "vestahome_native_status"


class NativeStatus(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        import logging

        from homeassistant.helpers.start import async_at_started

        super().__init__(
            hass,
            logging.getLogger(__name__),
            name="VestaHome status",
            config_entry=entry,
            update_interval=timedelta(seconds=60),
        )
        self.entry = entry
        self.board = entry.runtime_data
        self.published = None
        self.data = {}
        self.last_update_success = False
        # Optional projections must not delay entity registration or race the
        # remaining entries' binding setup. HA owns and retires this callback.
        entry.async_on_unload(async_at_started(hass, self._async_first_refresh))

    async def _async_first_refresh(self, _hass):
        if self.current():
            await self.async_refresh()

    def current(self):
        return getattr(self.entry, "runtime_data", None) is self.board and not self.board.closed

    @callback
    def push(self):
        if self.current():
            # An observation does not prove schedule-read recovery and must
            # not postpone the independent metadata refresh timer.
            self.async_update_listeners()

    @callback
    def publication(self, event):
        if self.current() and event.data.get("entry_id") == self.entry.entry_id:
            self.published = event.time_fired
            self.push()

    async def _async_update_data(self):
        try:
            return await self.read()
        except Exception:
            raise UpdateFailed("VestaHome status is unavailable.") from None

    async def read(self):
        if not self.current():
            return {}
        for attempt in range(2):
            try:
                read = NativeRead(self.hass)
                next_due = await read.next_publication(self.entry.entry_id)
                rotation = await read.rotation_status(self.entry.entry_id)
                if not self.current():
                    return {}
                return {"next_publication": next_due, "rotation": rotation}
            except NativeScopeChanged:
                # Concurrent entry setup can replace bindings during this read.
                # Discard both values and capture fresh owners once, after the
                # retained work drained; never retry authority/storage failures.
                if attempt or not self.current():
                    raise


def owner(hass, entry):
    owners = hass.data.setdefault(KEY, {})
    if (status := owners.get(entry.entry_id)) is not None and status.current():
        return status
    status = owners[entry.entry_id] = NativeStatus(hass, entry)
    entry.async_on_unload(hass.bus.async_listen("vestahome_published", status.publication))
    entry.async_on_unload(status.board.async_add_metadata_listener(status.push, status.push))

    @callback
    def retire():
        # HA interprets a non-None unload result as an awaitable. Removing this
        # exact owner is synchronous and must not return the removed instance.
        if owners.get(entry.entry_id) is status:
            owners.pop(entry.entry_id)

    entry.async_on_unload(retire)
    return status


def device_info(entry):
    virtual = entry.data.get(CONF_PLAYGROUND) is True
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="VestaHome" if virtual else "Vestaboard",
        model="Playground" if virtual else "Flagship",
    )


class BoardStatusSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, status, key):
        super().__init__(status, context=key)
        self.key = key
        self._attr_unique_id = f"{status.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(status.entry)
        if key in {"last_observation", "last_publication", "next_publication"}:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif key == "rotation":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["idle", "running", "uncertain"]
            self._attr_icon = "mdi:autorenew"
        else:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["ready", "unavailable"]
            self._attr_icon = "mdi:lan-connect"

    @property
    def available(self):
        return self.coordinator.current() and (
            self.key in {"connection_status", "last_observation", "last_publication"}
            or self.coordinator.last_update_success
        )

    @property
    def native_value(self):
        status = self.coordinator
        if self.key == "connection_status":
            return "ready" if status.board.last_update_success else "unavailable"
        if self.key == "last_observation":
            return status.board.last_observed_at
        if self.key == "last_publication":
            return status.published
        return (status.data or {}).get(self.key)


def sensors(hass, entry):
    status = owner(hass, entry)
    return [
        BoardStatusSensor(status, key)
        for key in (
            "connection_status",
            "last_observation",
            "last_publication",
            "rotation",
            "next_publication",
        )
    ]
