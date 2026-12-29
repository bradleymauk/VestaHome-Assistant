"""Native device picker for the existing verified VestaHome event boundaries."""

import probatio
from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .native_board_events import EVENT, KINDS, device_scope, event_scope, supports_trigger

TYPES = {
    "published": ("vestahome_published", None),
    "publish_blocked": ("vestahome_publish_blocked", None),
    "publish_failed": ("vestahome_publish_failed", None),
    **{kind: (EVENT, kind) for kind in KINDS},
}
TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend({probatio.Required("type"): probatio.In(TYPES)})


def entry_for(hass, device_id, kind=None):
    device = dr.async_get(hass).async_get(device_id)
    identity = device_scope(hass, device)
    if kind is not None and (
        identity is None or kind not in TYPES or not supports_trigger(hass, identity, kind)
    ):
        raise probatio.Invalid("This trigger is unavailable for the VestaHome device.")
    return identity


async def async_get_triggers(hass, device_id):
    if (identity := entry_for(hass, device_id)) is None:
        return []
    return [
        dict(platform="device", domain=DOMAIN, device_id=device_id, type=kind)
        for kind in TYPES
        if supports_trigger(hass, identity, kind)
    ]


async def async_validate_trigger_config(hass, config):
    config = TRIGGER_SCHEMA(config)
    entry_for(hass, config["device_id"], config["type"])
    return config


async def async_attach_trigger(hass, config, action, trigger_info):
    identity = entry_for(hass, config["device_id"], config["type"])
    event_type, kind = TYPES[config["type"]]
    if identity[0] != identity[1]:
        # The v1 publication bus addresses the primary config-entry board only.
        event_type, kind = EVENT, config["type"]
    data = event_scope(*identity)
    if kind:
        data["kind"] = kind
    event_config = event.TRIGGER_SCHEMA(
        dict(platform="event", event_type=event_type, event_data=data)
    )
    return await event.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
