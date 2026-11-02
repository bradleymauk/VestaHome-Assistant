"""Trusted native configuration receipts; never credential or browser fields."""

from functools import partial
from uuid import UUID, uuid4

from .attribution_store import valid_actor
from .domain.board_settings import BoardSettingsError

OPTION = "native_attribution"
SCOPE = "native_boards"


def request_actor():
    """HA's authenticated HTTP context, not a config-flow context submitted by UI."""
    from homeassistant.helpers.http import current_request

    request = current_request.get()
    user = request.get("hass_user") if request is not None else None
    actor = getattr(user, "id", None)
    return actor if getattr(user, "is_admin", False) and valid_actor(actor) else None


def receipt(actor, action):
    if actor is None:
        return None
    if not valid_actor(actor) or action not in ("create_board", "edit_board", "delete_board"):
        raise BoardSettingsError()
    return {"version": 1, "actor": actor, "action": action, "operation": str(uuid4())}


def validate(value):
    if value is None:
        return None
    if type(value) is not dict or set(value) != {"version", "actor", "action", "operation"}:
        raise BoardSettingsError()
    if (
        type(value["version"]) is not int
        or value["version"] != 1
        or not valid_actor(value["actor"])
        or value["action"] not in ("create_board", "edit_board", "delete_board")
    ):
        raise BoardSettingsError()
    operation = value["operation"]
    try:
        if (
            type(operation) is not str
            or str(UUID(operation)) != operation
            or not UUID(operation).int
        ):
            raise ValueError
    except ValueError:
        raise BoardSettingsError() from None
    return dict(value)


def options(options, actor, action):
    """Retain the server receipt with HA's native entry, including across reload."""
    value = dict(options)
    value.pop(OPTION, None)
    stamp = receipt(actor, action)
    if stamp is not None:
        value[OPTION] = stamp
    return value


async def _ready_owner(hass):
    """Explicit setup/save/recovery can revalidate a failed retained worker."""
    from .library_host import async_setup_library

    owner = await async_setup_library(hass)
    if owner.service.state == "failed":
        await owner.async_start()
    return owner


async def project(hass, entry, stamp=None):
    """Idempotent setup/reload projection; a missing legacy actor stays unknown."""
    stamp = validate(entry.options.get(OPTION) if stamp is None else stamp)
    if stamp is None:
        return
    owner = await _ready_owner(hass)
    rows = ((stamp["action"], entry.entry_id + ":" + stamp["operation"], stamp["actor"]),)
    await owner.service._call(partial(owner.service.attribution_store.record, SCOPE, rows))


async def record_save(hass, intent):
    """Project only changed boards; a pending journal retains actor on failure."""
    if intent.actor_id is None:
        return
    before_profiles, after_profiles = dict(intent.before.profiles), dict(intent.after.profiles)
    changed = [
        new.entry_id
        for old, new in zip(intent.native_before, intent.native_after, strict=True)
        if old != new or before_profiles.get(new.entry_id) != after_profiles.get(new.entry_id)
    ]
    if intent.before.preferred != intent.after.preferred:
        changed.append("preferred")
    if not changed:
        return
    owner = await _ready_owner(hass)
    rows = tuple(
        ("edit_board", identity + ":" + intent.operation_id, intent.actor_id)
        for identity in sorted(set(changed))
    )
    await owner.service._call(partial(owner.service.attribution_store.record, SCOPE, rows))
