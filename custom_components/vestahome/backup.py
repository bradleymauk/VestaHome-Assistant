"""Standard HA backup hooks fence computers across restored backup snapshots."""

import asyncio
import logging

from .computer_host import KEY
from .domain.shared_settings import SharedSettingsError
from .gateway_approvals import ApprovalError
from .gateway_runtime import RUNTIME_KEY
from .library_host import DATA_KEY

_LOGGER = logging.getLogger(__name__)


async def _failed_preparation(hass, operation):
    await asyncio.gather(operation, return_exceptions=True)
    try:
        await async_post_backup(hass)
    except Exception:
        # Preserve the initiating failure and existing restore holds. Never log
        # private configuration or claim recovery after an unconfirmed cleanup.
        _LOGGER.error("VestaHome backup preparation cleanup was not confirmed")


async def async_pre_backup(hass):
    """Backups retain an armed marker; restored copies never auto-approve clients."""
    owner = hass.data.get(KEY)
    library = owner.library if owner is not None else hass.data.get(DATA_KEY)
    if library is None:
        return
    connected = getattr(library, "connected_library", None)
    pending = getattr(library, "_backup_preparing", None)
    if (
        pending is not None
        and not pending.done()
        or owner is not None
        and owner.backup_snapshot is not None
        or connected is not None
        and connected.backup_snapshot is not None
    ):
        raise ApprovalError()

    operation = asyncio.create_task(
        _prepare(hass), name="vestahome-backup-prepare", eager_start=False
    )
    library._backup_preparing = operation

    def release(task):
        if getattr(library, "_backup_preparing", None) is task:
            library._backup_preparing = None

    try:
        await asyncio.shield(operation)
    except BaseException:
        cleanup = asyncio.create_task(
            _failed_preparation(hass, operation), name="vestahome-backup-cleanup", eager_start=False
        )
        library._backup_preparing = cleanup
        cleanup.add_done_callback(release)
        await asyncio.shield(cleanup)
        raise
    finally:
        if operation.done():
            release(operation)


async def _prepare(hass):
    owner = hass.data.get(KEY)
    library = owner.library if owner is not None else hass.data.get(DATA_KEY)
    connected = getattr(library, "connected_library", None)
    if owner is not None:
        if owner.snapshot is None:
            await owner.load()
        owner.backup_snapshot = owner.snapshot
        owner.backup_application = None
        owner.backup_settings = None
        owner.backup_provisioning = None
        owner.backup_configuration = None
    observer = getattr(library, "native_room_observer", None)
    if observer is not None:
        await observer.pause_for_backup()
    # A provider may already be awaiting ACK without a SQL job in the queue.
    # Both hook variants must join it before touching role or gateway authority.
    async with library.service.publication_backup_barrier():
        await _arm(hass, library, owner, connected)


async def _arm(hass, library, owner, connected):
    if connected is not None:
        await connected.begin_backup()
    if owner is None:
        if connected is not None:
            await connected.pause_without_computers()
        else:
            await library.service.async_pause_for_backup()
        return
    application = getattr(owner.library, "board_configuration", None)
    if application is not None:
        try:
            application.begin_backup()
        except SharedSettingsError:
            raise ApprovalError() from None
    owner.backup_application = application
    await owner.change(
        owner.snapshot["revision"],
        lambda value: value.update(restore_pending=True),
        maintenance=True,
    )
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
        else:
            library.service.backup_paused = False
        observer = getattr(library, "native_room_observer", None)
        if observer is not None:
            observer.resume_after_backup()
        return
    if owner is None or owner.backup_snapshot is None or owner.snapshot is None:
        return
    application = getattr(owner, "backup_application", None)
    if (
        application is not None
        and getattr(owner.library, "board_configuration", None) is not application
    ):
        raise ApprovalError()
    previous = owner.backup_snapshot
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
    await owner.change(
        owner.snapshot["revision"],
        lambda value: value.update(restore_pending=previous["restore_pending"]),
        maintenance=True,
    )
    owner.library.service.backup_paused = False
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
    owner.backup_snapshot = None
    observer = getattr(library, "native_room_observer", None)
    if observer is not None:
        observer.resume_after_backup()
