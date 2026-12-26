"""HA virtual-target presentation without changing native configuration/state."""

from dataclasses import dataclass, field

from .const import CONF_PLAYGROUND, DOMAIN
from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NAME,
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    assistant_playground_identity,
)
from .domain.board_save import board_name
from .domain.board_settings import BoardSettingsError
from .domain.history import NOTE_HISTORY_TARGET
from .gateway_approvals import ApprovalError
from .gateway_management_host import STATE_KEY


def paired(hass):
    """Use persisted approved membership, not a pending request or open socket.

    Restore/permission holds still need their paired name. This presentation
    fact grants no publishing or scheduling authority; execution keeps its own
    live access checks and capability negotiation.
    """
    manager = hass.data.get(STATE_KEY)
    if manager is None or manager.closed:
        return False
    computers = getattr(manager, "computers", None)
    state = computers.snapshot if computers is not None else None
    return state is not None and any(row["approved"] for row in state["computers"].values())


def _bounded_name(value):
    try:
        return board_name(value.strip()) if type(value) is str else None
    except BoardSettingsError:
        return None


def device_name_override(device):
    """Apply the shared wire limit without truncating a registry alias."""
    return _bounded_name(getattr(device, "name_by_user", None))


def entry_board_name(entry):
    """Default for the primary device. A virtual Note owns a separate name."""
    name = _bounded_name(entry.title)
    if entry.data.get(CONF_PLAYGROUND) is True and name in (None, "Playground"):
        return ASSISTANT_PLAYGROUND_NAME
    return name or "Configured board"


def board_display_name(hass, entry, *, note=False):
    """Resolve one target's effective HA name on the event loop."""
    from .board_settings_host import DATA_KEY

    fallback = ASSISTANT_PLAYGROUND_NOTE_NAME if note else entry_board_name(entry)
    owner = getattr(hass, "data", {}).get(DATA_KEY)
    if owner is None or owner.management is None:
        return fallback
    target = NOTE_HISTORY_TARGET if note else entry.entry_id
    device = owner.management.native.devices.async_get_device_by_identifier(
        (DOMAIN, target), entry.entry_id
    )
    return device_name_override(device) or fallback


async def sync_entry_device_name(hass, entry):
    """Change the integration-provided default only, preserving the device alias."""
    from homeassistant.helpers import device_registry

    if hass.config_entries.async_get_entry(entry.entry_id) is not entry:
        return
    devices = device_registry.async_get(hass)
    device = devices.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    name = entry_board_name(entry)
    if device is not None and device.name != name:
        devices.async_update_device(device.id, name=name)


def playground_devices(entry):
    """Return the two service devices owned by one HA Playground entry."""
    return (playground_device(entry), playground_note_device())


def playground_device(entry):
    return entry.entry_id, entry_board_name(entry), "Playground"


def playground_note_device():
    return NOTE_HISTORY_TARGET, ASSISTANT_PLAYGROUND_NOTE_NAME, "Playground Note"


@dataclass(frozen=True, slots=True, repr=False)
class AssistantPlaygroundTarget:
    """Trusted local descriptor, not a physical board profile or wire capability."""

    identity: str
    native: str
    special_bit: str

    name: str = field(default=ASSISTANT_PLAYGROUND_NAME, compare=False)


def assistant_playground_target(hass, resolve):
    """Resolve one loaded HA virtual entry using the current installation identity.

    Missing, closed or ambiguous native targets remain unavailable. This local
    descriptor grants no execution permission. The common execution owners
    separately check its installation identity, authority and current binding.
    """
    if not paired(hass):
        return None
    manager = hass.data[STATE_KEY]
    if manager.computers.snapshot["restore_pending"]:
        return None
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.data.get(CONF_PLAYGROUND) is True
    ]
    if len(entries) != 1:
        return None
    entry = entries[0]
    loaded = resolve(entry.entry_id)
    coordinator = loaded[1] if loaded is not None and loaded[0] is entry else None
    if (
        coordinator is None
        or coordinator.closed
        or getattr(coordinator, "virtual", False) is not True
    ):
        return None
    try:
        current = manager.host.coordinator.capture_read(manager.owner)
        current.check()
    except ApprovalError:
        return None
    bit = getattr(entry, "options", {}).get("special_bit", "Heart")
    if bit not in {"Heart", "Degree"}:
        return None
    return AssistantPlaygroundTarget(
        assistant_playground_identity(current.identity.coordinator),
        entry.entry_id,
        bit,
        board_display_name(hass, entry),
    )
