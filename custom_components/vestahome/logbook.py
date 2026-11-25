"""Describe VestaHome's content-free, device-linked Activity events."""

from homeassistant.core import callback

from .activity import EVENT, ICONS, KINDS, REASONS, label, script_identity


@callback
def async_describe_events(hass, async_describe_event):
    @callback
    def describe(event):
        data = event.data
        kind = data.get("kind")
        message = KINDS.get(kind, (None, "Board activity"))[1]
        if data.get("reason") in REASONS:
            message += ": " + REASONS[data["reason"]]
        from homeassistant.helpers import device_registry

        device = device_registry.async_get(hass).async_get(data.get("device_id"))
        board_name = (device.name_by_user or device.name) if device is not None else "Vestaboard"
        script = data.get("script_entity_id")
        if kind in {
            "script_requested",
            "script_failed",
            "script_uncertain",
            "script_capacity",
        } and script_identity(script):
            name = label(data.get("script_name")) or script
            wording = {
                "script_requested": "Script started after Publish",
                "script_failed": "Script could not start after Publish",
                "script_uncertain": "Script start could not be confirmed after Publish",
                "script_capacity": "Script skipped after Publish: busy",
            }[kind]
            message = f'{wording}: "{name}".'
        if kind not in {"published", "script_requested"} and data.get("source") in {
            "schedule",
            "rotation",
            "script",
            "manual",
        }:
            message += (
                " · "
                + {
                    "schedule": "Scheduled",
                    "rotation": "Rotation",
                    "script": "Script",
                    "manual": "Manual",
                }[data["source"]]
            )
        described = {
            "name": board_name,
            "message": message,
            "icon": ICONS.get(KINDS.get(kind, (None,))[0], "mdi:information-outline"),
        }
        if kind in {
            "script_requested",
            "script_failed",
            "script_uncertain",
            "script_capacity",
        } and script_identity(script):
            described["entity_id"] = script
        elif type(data.get("entity_id")) is str and data["entity_id"].startswith("sensor."):
            described["entity_id"] = data["entity_id"]
        # Native trace/cause lookup needs the actual recorded event context.
        if context_id := getattr(event, "context_id", None):
            described["context_id"] = context_id
        return described

    async_describe_event("vestahome", EVENT, describe)
