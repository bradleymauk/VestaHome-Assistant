"""Explicit retained native application; no automatic selection, enablement or replay."""

import asyncio
from dataclasses import replace

from .const import CONF_ORIGIN, CONF_PLAYGROUND, DOMAIN
from .domain.hardware_identity import identity_key
from .domain.shared_board_configuration import project
from .domain.shared_settings import SharedSettingsError

PENDING = "shared_configuration_pending"
KEEP_ROOM = object()


class SharedBoardApplication:
    def __init__(self, library):
        self.library = library
        self.closed = False
        self.pending = None
        self.backup_held = False

    @property
    def busy(self):
        return self.pending is not None and not self.pending.done()

    async def apply(self, hass, native, admission, *, metadata_only=False):
        if self.closed or self.busy or self.backup_held or self.library.service.backup_paused:
            raise SharedSettingsError("shared_board_application_unavailable")
        admission()
        self.pending = asyncio.create_task(self._retained(hass, native, admission, metadata_only))
        try:
            result, error = await asyncio.shield(self.pending)
        except BaseException:
            self.closed = True
            raise
        if error:
            raise SharedSettingsError(error)
        return result

    async def run_owned(self, operation):
        """Share the existing native configuration backup/shutdown admission owner."""
        if self.closed or self.busy or self.backup_held or self.library.service.backup_paused:
            raise SharedSettingsError("shared_board_application_unavailable")
        self.pending = asyncio.create_task(operation(), name="vestahome-physical-import")

        def finished(task):
            if not task.cancelled():
                task.exception()
            if self.pending is task:
                self.pending = None

        self.pending.add_done_callback(finished)
        return await asyncio.shield(self.pending)

    async def _retained(self, hass, target, admission, metadata_only):
        try:
            return await self._apply(hass, target, admission, metadata_only), None
        except Exception, asyncio.CancelledError:
            return None, "shared_board_application_not_confirmed"

    async def _apply(self, hass, target, admission, metadata_only):
        from .board_settings_host import DATA_KEY

        library = self.library
        settings, private = library.shared_settings, library.board_provisioning
        owner = hass.data.get(DATA_KEY)
        if settings is None or private is None or owner is None or owner.management is None:
            raise SharedSettingsError("shared_board_application_unavailable")

        def check():
            admission()
            if (
                self.closed
                or library._stop_task is not None
                or library.shared_settings is not settings
                or library.board_provisioning is not private
                or hass.data.get(DATA_KEY) is not owner
                or owner.closed
            ):
                raise SharedSettingsError("shared_board_application_retired")

        try:
            await settings.host.pause_for_backup()
            await private.host.pause_for_backup()
            check()
            shared = await library._executor(settings.host.store.read)
            provisioned = await library._executor(private.host.store.read)
            check()
            proposed = project(shared, provisioned, target)
            return await owner.run_management(
                lambda: apply_entry(
                    hass, owner.management, target, proposed, check, metadata_only=metadata_only
                ),
                check,
            )
        finally:
            # Backup refuses to start while this owner is busy. Never reopen a
            # participant retired/replaced during application or shutdown.
            if not settings.host.closed and library.shared_settings is settings:
                settings.host.resume_after_backup()
            if not private.host.closed and library.board_provisioning is private:
                private.host.resume_after_backup()

    def begin_close(self):
        self.closed = True

    def begin_backup(self):
        """Reserve synchronously before backup performs any awaited I/O."""
        if self.busy or self.backup_held:
            raise SharedSettingsError("shared_board_application_busy")
        self.backup_held = True

    def end_backup(self):
        self.backup_held = False

    async def stop(self):
        self.begin_close()
        if self.pending is not None:
            await asyncio.shield(self.pending)


async def apply_entry(
    hass, management, target, proposed, check, *, metadata_only=False, room=KEEP_ROOM, reviewed=None
):
    """Use native config-entry persistence and the existing secret-free metadata journal."""
    from homeassistant.const import CONF_API_KEY

    entry = hass.config_entries.async_get_entry(target)
    if entry is None or entry.domain != DOMAIN or entry.data.get(CONF_PLAYGROUND) is True:
        raise SharedSettingsError("shared_board_target_unavailable")
    original_data, original_options = dict(entry.data), dict(getattr(entry, "options", {}))
    if identity_key(original_data.get("board_id", "")) != identity_key(proposed.board_id):
        raise SharedSettingsError("shared_board_configuration_conflict")
    for other in hass.config_entries.async_entries(DOMAIN):
        if other is not entry and (
            other.data.get(CONF_ORIGIN) == proposed.endpoint
            or other.title.strip().casefold() == proposed.name.strip().casefold()
        ):
            raise SharedSettingsError("shared_board_configuration_conflict")
    original_modified = getattr(entry, "modified_at", None)
    data_image = original_data

    def current():
        check()
        if hass.config_entries.async_get_entry(target) is not entry:
            raise SharedSettingsError("shared_board_target_changed")
        if entry.data != data_image:
            raise SharedSettingsError("shared_board_target_changed")

    state = await management.snapshot(current)
    if state["recovery"] is not None:
        raise SharedSettingsError("shared_board_recovery_required")
    native_before = management.native.capture()
    if reviewed is not None and tuple(native_before) != reviewed:
        raise SharedSettingsError("shared_board_target_changed")
    management.native.validate(
        tuple(
            replace(
                row,
                name=proposed.name,
                special_bit=proposed.special_bit,
                **({"area_id": room} if room is not KEEP_ROOM else {}),
            )
            if row.entry_id == target
            else row
            for row in native_before
        )
    )
    current()
    if (
        entry.data != original_data
        or dict(getattr(entry, "options", {})) != original_options
        or getattr(entry, "modified_at", None) != original_modified
    ):
        raise SharedSettingsError("shared_board_target_changed")
    if not await hass.config_entries.async_unload(target):
        raise SharedSettingsError("shared_board_unload_not_confirmed")
    current()
    if (
        dict(getattr(entry, "options", {})) != original_options
        or getattr(entry, "modified_at", None) != original_modified
    ):
        raise SharedSettingsError("shared_board_target_changed")
    # Native persistence is debounced by HA. Keep an explicit restart hold until
    # the journal and complete connection image have both been saved. No repair
    # happens on entry startup. A lost result requires explicit fresh application.
    hass.config_entries.async_update_entry(entry, options={**original_options, PENDING: True})
    current()
    state = await management.snapshot(current)
    before = management.native.capture()
    # A device alias or room may change while HA unloads the entry. Never
    # silently turn that new value into the before-image of the old review.
    if tuple(before) != tuple(native_before):
        raise SharedSettingsError("shared_board_target_changed")
    after = tuple(
        replace(
            row,
            name=proposed.name,
            special_bit=proposed.special_bit,
            **({"area_id": room} if room is not KEEP_ROOM else {}),
        )
        if row.entry_id == target
        else row
        for row in before
    )
    profiles = {row["entry_id"]: row["appearance"] or "Black" for row in state["boards"]}
    profiles[target] = proposed.appearance
    request = dict(
        revision=state["revision"],
        preferred_entry_id=state["preferred_entry_id"],
        baseline=state["baseline"],
        appearances=[
            dict(entry_id=key, appearance=value) for key, value in sorted(profiles.items())
        ],
        native_before=[row.document() for row in before],
        native_after=[row.document() for row in after],
    )
    await management.dispatch("save", request, current)
    current()
    options = {**dict(entry.options), "special_bit": proposed.special_bit}
    options[PENDING] = True
    data = {**original_data, CONF_ORIGIN: proposed.endpoint}
    if not metadata_only:
        data[CONF_API_KEY] = proposed.api_key or ""
        if proposed.enablement_token is None:
            data.pop("enablement_token", None)
        else:
            data["enablement_token"] = proposed.enablement_token
    data_image = data
    # The reviewed native journal already applied the display name. Writing
    # it again would turn an unchanged device alias into a new entry title.
    hass.config_entries.async_update_entry(entry, data=data, options=options)
    current()
    if entry.data != data or entry.options != options:
        raise SharedSettingsError("shared_board_save_not_confirmed")
    # Endpoint metadata now participates in the native journal. Seal the exact
    # final public image after the separately held private connection change.
    _state, receipt = await management.transaction.inspect(current)
    final_rows = management.native.capture()
    if receipt is not None and receipt.native_after != final_rows:
        finalized = replace(receipt, native_after=final_rows)
        await management.transaction.execute(
            lambda: management.transaction.store.replace_intent(receipt, finalized)
        )
        current()
    options = dict(options)
    options.pop(PENDING, None)
    hass.config_entries.async_update_entry(entry, options=options)
    current()
    # Removal deliberately leaves an unconfigured, unloaded board. It never
    # falls back to its prior key or asks a provider to authenticate with it.
    if (not metadata_only and proposed.api_key is None) or (
        metadata_only and not original_data.get(CONF_API_KEY)
    ):
        return "saved_requires_credentials"
    if not await hass.config_entries.async_reload(target):
        raise SharedSettingsError("shared_board_reload_not_confirmed")
    current()
    return "applied"
