"""Native device picker for the existing verified VestaHome event boundaries."""

import probatio
from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .native_board_events import EVENT

TYPES = {
    "published": ("vestahome_published", None),
    "publish_blocked": ("vestahome_publish_blocked", None),
    "publish_failed": ("vestahome_publish_failed", None),
    "observed": (EVENT, "observed"),
    "schedule_skipped": (EVENT, "schedule_skipped"),
    "rotation_started": (EVENT, "rotation_started"),
    "rotation_completed": (EVENT, "rotation_completed"),
    "rotation_interrupted": (EVENT, "rotation_interrupted"),
    "connection_lost": (EVENT, "connection_lost"),
    "connection_restored": (EVENT, "connection_restored"),
}
TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend({probatio.Required("type"): probatio.In(TYPES)})


def entry_for(hass, device_id):
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    entries = [
        identity
        for domain, identity in device.identifiers
        if domain == DOMAIN
        and (
            getattr(device, "config_entry_id", None) == identity
            or identity in getattr(device, "config_entries", ())
        )
        and (entry := hass.config_entries.async_get_entry(identity)) is not None
        and entry.domain == DOMAIN
    ]
    return entries[0] if len(entries) == 1 else None


async def async_get_triggers(hass, device_id):
    if entry_for(hass, device_id) is None:
        return []
    return [
        dict(platform="device", domain=DOMAIN, device_id=device_id, type=kind) for kind in TYPES
    ]


async def async_validate_trigger_config(hass, config):
    config = TRIGGER_SCHEMA(config)
    if entry_for(hass, config["device_id"]) is None:
        raise probatio.Invalid("The VestaHome device is unavailable.")
    return config


async def async_attach_trigger(hass, config, action, trigger_info):
    identity = entry_for(hass, config["device_id"])
    if identity is None:
        raise probatio.Invalid("The VestaHome device is unavailable.")
    event_type, kind = TYPES[config["type"]]
    data = {"entry_id": identity}
    if kind:
        data["kind"] = kind
    event_config = event.TRIGGER_SCHEMA(
        dict(platform="event", event_type=event_type, event_data=data)
    )
    return await event.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
