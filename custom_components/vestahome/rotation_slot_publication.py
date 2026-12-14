"""Admit and deliver one claimed Rotation slot through the selected target adapter."""

from .domain.library import LibraryError
from .domain.rotation_execution import RunStatus, membership_status
from .publication_scope import rotation_delivery_scope, rotation_slot_options
from .rotation_runtime import RotationSlotBlocked, RotationSourceUnavailable
from .rotation_settlement import capture


def coordinator_send(coordinator):
    """Use the captured send without reentering the single-publish target gate."""
    return getattr(coordinator, "_async_publish_captured", None) or coordinator.async_publish


async def publish_slot(
    service,
    run,
    slot,
    native,
    send,
    *,
    check,
    first_admission,
    later_admission=None,
    read_available=None,
    scope=None,
    virtual=False,
    virtual_note=False,
):
    """Keep dispatch admission and the exact settlement claim on one slot."""
    entry = run.definition.entries[slot.entry_index]
    guard = first_admission if slot.slot == 0 else None
    if slot.slot == 0 and guard is None:
        raise RotationSlotBlocked()
    try:
        check()
        if read_available is not None:
            available = await read_available()
            if (
                entry.board_id not in available
                or membership_status(run.definition, available) != RunStatus.ACTIVE
            ):
                raise RotationSourceUnavailable()
        if slot.slot != 0 and later_admission is not None:
            guard = await later_admission()
    except RotationSourceUnavailable:
        raise
    except LibraryError:
        raise RotationSlotBlocked() from None

    def admit():
        try:
            check()
            if guard is not None:
                guard()
        except LibraryError:
            raise RotationSlotBlocked() from None

    admit()
    settlement = capture(service, run, native, virtual=virtual, note=virtual_note)
    with rotation_delivery_scope(run, slot, scope, settlement=settlement) as delivery:
        await send(entry.message, admission=admit, **rotation_slot_options(entry))
    return delivery
