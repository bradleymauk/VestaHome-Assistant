"""Standard HA backup hooks fence computers across restored backup snapshots."""

from .computer_host import KEY
from .gateway_approvals import ApprovalError
from .gateway_runtime import RUNTIME_KEY


async def async_pre_backup(hass):
    """Backups retain an armed marker; restored copies never auto-approve clients."""
    owner = hass.data.get(KEY)
    if owner is None:
        return
    if owner.snapshot is None:
        await owner.load()
    if owner.backup_snapshot is not None:
        raise ApprovalError()
    owner.backup_snapshot = owner.snapshot
    await owner.change(owner.snapshot["revision"], lambda value: value.update(restore_pending=True))
    runtime = hass.data.get(RUNTIME_KEY)
    owner.backup_configuration = runtime.configuration if runtime is not None else None
    if runtime is not None and not await runtime.configure({"gateway": {"enabled": False}}):
        raise ApprovalError()
    await owner.library.service.async_pause_for_backup()


async def async_post_backup(hass):
    """Disarm only the live installation after the backup has finished."""
    owner = hass.data.get(KEY)
    if owner is None or owner.backup_snapshot is None or owner.snapshot is None:
        return
    previous, owner.backup_snapshot = owner.backup_snapshot, None
    owner.library.service.backup_paused = False
    await owner.change(
        owner.snapshot["revision"],
        lambda value: value.update(restore_pending=previous["restore_pending"]),
    )
    runtime, configuration = (
        hass.data.get(RUNTIME_KEY),
        getattr(owner, "backup_configuration", None),
    )
    if runtime is not None and configuration is not None:
        gateway = dict(enabled=True, origin=configuration.origin)
        if configuration.managed:
            gateway["managed"] = True
        else:
            gateway["checkpoint_directory"] = str(configuration.checkpoint_directory)
        await runtime.configure({"gateway": gateway})
