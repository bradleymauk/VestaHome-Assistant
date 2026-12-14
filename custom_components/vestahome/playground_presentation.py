"""HA virtual-target presentation without changing native configuration/state."""

from dataclasses import dataclass

from .const import CONF_PLAYGROUND, DOMAIN
from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NAME,
    assistant_playground_identity,
)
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


def board_display_name(hass, entry):
    """Apply the fixed virtual labels; physical names retain their existing value."""
    if entry.data.get(CONF_PLAYGROUND) is True:
        return ASSISTANT_PLAYGROUND_NAME
    return (
        entry.title if type(entry.title) is str and len(entry.title) <= 256 else "Configured board"
    )


def playground_devices(entry):
    """Return the two service devices owned by one HA Playground entry."""
    return (playground_device(entry), playground_note_device())


def playground_device(entry):
    return entry.entry_id, entry.title, "Playground"


def playground_note_device():
    from .domain.history import NOTE_HISTORY_TARGET

    return NOTE_HISTORY_TARGET, "Playground Assistant Note", "Playground Note"


@dataclass(frozen=True, slots=True, repr=False)
class AssistantPlaygroundTarget:
    """Trusted local descriptor, not a physical board profile or wire capability."""

    identity: str
    native: str
    special_bit: str

    @property
    def name(self):
        return ASSISTANT_PLAYGROUND_NAME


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
        assistant_playground_identity(current.identity.coordinator), entry.entry_id, bit
    )
