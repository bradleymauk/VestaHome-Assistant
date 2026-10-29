"""Standard HA backup hooks fence computers across restored backup snapshots."""

from .computer_host import KEY
from .domain.shared_settings import SharedSettingsError
from .gateway_approvals import ApprovalError
from .gateway_runtime import RUNTIME_KEY
from .library_host import DATA_KEY


async def async_pre_backup(hass):
    """Backups retain an armed marker; restored copies never auto-approve clients."""
    owner = hass.data.get(KEY)
    library = owner.library if owner is not None else hass.data.get(DATA_KEY)
    connected = getattr(library, "connected_library", None)
    if connected is not None:
        await connected.begin_backup()
    if owner is None:
        if connected is not None:
            await connected.pause_without_computers()
        return
    application = getattr(owner.library, "board_configuration", None)
    if application is not None:
        try:
            application.begin_backup()
        except SharedSettingsError:
            raise ApprovalError() from None
    owner.backup_application = application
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
    owner.backup_settings = getattr(owner.library, "shared_settings", None)
    if owner.backup_settings is not None:
        await owner.backup_settings.host.pause_for_backup()
    owner.backup_provisioning = getattr(owner.library, "board_provisioning", None)
    if owner.backup_provisioning is not None:
        await owner.backup_provisioning.host.pause_for_backup()


async def async_post_backup(hass):
    """Disarm only the live installation after the backup has finished."""
    owner = hass.data.get(KEY)
    library = owner.library if owner is not None else hass.data.get(DATA_KEY)
    connected = getattr(library, "connected_library", None)
    if owner is None:
        if connected is not None:
            await connected.resume_without_computers()
        return
    if owner is None or owner.backup_snapshot is None or owner.snapshot is None:
        return
    application = getattr(owner, "backup_application", None)
    if (
        application is not None
        and getattr(owner.library, "board_configuration", None) is not application
    ):
        raise ApprovalError()
    previous, owner.backup_snapshot = owner.backup_snapshot, None
    provisioning = getattr(owner, "backup_provisioning", None)
    if provisioning is not None:
        if getattr(owner.library, "board_provisioning", None) is not provisioning:
            raise ApprovalError()
        provisioning.host.resume_after_backup()
    settings = getattr(owner, "backup_settings", None)
    if settings is not None:
        if getattr(owner.library, "shared_settings", None) is not settings:
            raise ApprovalError()
        settings.host.resume_after_backup()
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
    application = getattr(owner, "backup_application", None)
    if application is not None:
        if getattr(owner.library, "board_configuration", None) is not application:
            raise ApprovalError()
        application.end_backup()
    if connected is not None:
        await connected.end_backup()
