"""HA native board settings and authenticated verification of changed addresses."""

from contextlib import contextmanager

from .const import CONF_PLAYGROUND, CONF_PRODUCT, DOMAIN, POLL_INTERVAL_OPTION, board_poll_interval
from .domain.board_save import NativeBoardSettings, board_name, native_boards
from .domain.board_settings import MAX_BOARDS, BoardSettingsError, identity
from .domain.hardware_identity import identity_key


def setup_appearance(entry):
    """Immutable setup seed; an explicit journaled appearance always wins."""
    value = getattr(entry, "options", {}).get("setup_appearance")
    return value if value in ("Black", "White") else None


def apply_initial_settings(hass, entry):
    """Idempotent first-setup projection of the atomically saved entry draft."""
    from homeassistant.exceptions import ConfigEntryError
    from homeassistant.helpers import area_registry, device_registry

    options = dict(entry.options)
    if "initial_polling" not in options:
        return
    if type(options["initial_polling"]) is not bool or setup_appearance(entry) is None:
        raise ConfigEntryError("Initial board preferences are invalid.")
    area = options.get("initial_area_id")
    if area is not None and area_registry.async_get(hass).async_get_area(area) is None:
        raise ConfigEntryError("The selected Home Assistant Area no longer exists.")
    devices = device_registry.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Vestaboard",
        model=entry.data.get(CONF_PRODUCT, "Flagship"),
    )
    devices.async_update_device(device.id, area_id=area)
    polling = options.pop("initial_polling")
    options.pop("initial_area_id", None)
    hass.config_entries.async_update_entry(entry, options=options, pref_disable_polling=not polling)


def register_playground_device(hass, entry):
    """Provision both Area-capable virtual service devices on the same entry."""
    from homeassistant.helpers import device_registry

    from .playground_presentation import playground_devices

    devices = device_registry.async_get(hass)
    for target_id, name, model in playground_devices(entry):
        devices.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, target_id)},
            name=name,
            manufacturer="VestaHome",
            model=model,
            entry_type=device_registry.DeviceEntryType.SERVICE,
        )


class NativeBoards:
    """Loop-owned adapter for config-entry names/polling and device Areas."""

    def __init__(self, hass):
        from homeassistant.helpers import area_registry, device_registry

        self.hass = hass
        self._fence = None
        self.devices, self.area_registry = (
            device_registry.async_get(hass),
            area_registry.async_get(hass),
        )

    def entries(self):
        entries = self.hass.config_entries.async_entries(DOMAIN)
        if len(entries) > MAX_BOARDS:
            raise BoardSettingsError("board_settings_limit")
        return entries

    def generation(self):
        return sorted(
            (
                entry.entry_id,
                str(getattr(entry, "created_at", "")),
                str(getattr(entry, "modified_at", "")),
            )
            for entry in self.entries()
        )

    @contextmanager
    def fence(self):
        self._fence = {
            entry.entry_id: (entry, getattr(entry, "modified_at", None)) for entry in self.entries()
        }
        try:
            yield
        finally:
            self._fence = None

    def check_fence(self):
        if self._fence is not None and (
            set(self._fence) != {entry.entry_id for entry in self.entries()}
            or any(
                self.hass.config_entries.async_get_entry(key) is not entry
                or getattr(entry, "modified_at", None) != version
                for key, (entry, version) in self._fence.items()
            )
        ):
            raise BoardSettingsError("board_settings_changed")

    def capture(self):
        from .domain.history import NOTE_HISTORY_TARGET
        from .playground_presentation import (
            device_name_override,
            entry_board_name,
            playground_note_device,
        )

        rows = []
        for entry in self.entries():
            device = self.devices.async_get_device_by_identifier(
                (DOMAIN, entry.entry_id), entry.entry_id
            )
            note = (
                self.devices.async_get_device_by_identifier(
                    (DOMAIN, NOTE_HISTORY_TARGET), entry.entry_id
                )
                if entry.data.get(CONF_PLAYGROUND) is True
                else None
            )
            rows.append(
                NativeBoardSettings(
                    identity(entry.entry_id),
                    device_name_override(device) or entry_board_name(entry),
                    entry.data.get(CONF_PLAYGROUND) is True,
                    device.id if device else None,
                    device.area_id if device else None,
                    not entry.pref_disable_polling,
                    getattr(entry, "options", {}).get("special_bit", "Heart"),
                    entry.data.get("board_id", ""),
                    entry.data.get("origin", ""),
                    getattr(entry, "options", {}).get("subscribe_to_updates", True),
                    board_poll_interval(getattr(entry, "options", {})),
                    entry.data.get(CONF_PRODUCT, "Flagship"),
                    getattr(note, "id", None),
                    getattr(note, "area_id", None),
                    (device_name_override(note) or playground_note_device()[1]) if note else None,
                ).document(registry=True)
            )
        return native_boards(rows)

    def areas(self):
        rows = [
            {"area_id": area.id, "name": area.name}
            for area in self.area_registry.async_list_areas()
        ]
        if len(rows) > 1024 or any(
            type(row["name"]) is not str or len(row["name"]) > 256 for row in rows
        ):
            raise BoardSettingsError("board_settings_limit")
        for row in rows:
            identity(row["area_id"])
        return sorted(rows, key=lambda row: (row["name"].casefold(), row["area_id"]))

    def available(self, entry_id):
        from homeassistant.config_entries import ConfigEntryState

        entry = self.hass.config_entries.async_get_entry(entry_id)
        return bool(entry and entry.domain == DOMAIN and entry.state is ConfigEntryState.LOADED)

    def appearance(self, entry_id):
        entry = self.hass.config_entries.async_get_entry(entry_id)
        return setup_appearance(entry) if entry is not None else None

    def validate(self, rows):
        proposed = {row.entry_id: row for row in self.capture()}
        for row in rows:
            if row.entry_id in proposed and row.product != proposed[row.entry_id].product:
                raise BoardSettingsError("board_settings_changed")
            if row.entry_id in proposed and row.name != proposed[row.entry_id].name:
                board_name(row.name)
        proposed.update({row.entry_id: row for row in rows})
        physical = [row for row in proposed.values() if not row.virtual]
        names = [row.name.strip().casefold() for row in physical]
        board_ids = [identity_key(row.board_id) for row in physical if row.board_id]
        origins = [row.origin for row in physical if row.origin]
        if (
            len(set(names)) != len(names)
            or len(set(board_ids)) != len(board_ids)
            or len(set(origins)) != len(origins)
        ):
            raise BoardSettingsError("invalid_board_settings")
        if any(
            not row.virtual and row.name.strip().casefold() == "playground"
            for row in proposed.values()
        ):
            raise BoardSettingsError("invalid_board_settings")
        for row in rows:
            for area in (row.area_id, row.note_area_id):
                if area is not None and self.area_registry.async_get_area(area) is None:
                    raise BoardSettingsError("board_settings_changed")

    def apply(self, old, new):
        self.check_fence()
        self.validate((new,))
        current = {row.entry_id: row for row in self.capture()}.get(old.entry_id)
        if current is None or not old.accepts_intermediate(current, new):
            raise BoardSettingsError("board_settings_changed")
        entry = self.hass.config_entries.async_get_entry(new.entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise BoardSettingsError("board_settings_changed")
        if (
            current.name != new.name
            or current.polling != new.polling
            or current.special_bit != new.special_bit
            or current.origin != new.origin
            or current.subscribe_to_updates != new.subscribe_to_updates
            or current.poll_interval_minutes != new.poll_interval_minutes
        ):
            self.hass.config_entries.async_update_entry(
                entry,
                **({"title": new.name} if current.name != new.name else {}),
                pref_disable_polling=not new.polling,
                **(
                    {"data": {**entry.data, "origin": new.origin}}
                    if current.origin != new.origin
                    else {}
                ),
                **(
                    {
                        "options": {
                            **getattr(entry, "options", {}),
                            "special_bit": new.special_bit,
                            "subscribe_to_updates": new.subscribe_to_updates,
                            **(
                                {POLL_INTERVAL_OPTION: new.poll_interval_minutes}
                                if current.poll_interval_minutes != new.poll_interval_minutes
                                else {}
                            ),
                        }
                    }
                    if current.special_bit != new.special_bit
                    or current.subscribe_to_updates != new.subscribe_to_updates
                    or current.poll_interval_minutes != new.poll_interval_minutes
                    else {}
                ),
            )
            if self._fence is not None:
                self._fence[entry.entry_id] = (entry, getattr(entry, "modified_at", None))
        # Native mutations are synchronous on this loop. Recheck before the
        # second owner too; callbacks must not replace the device or another edit.
        current = {row.entry_id: row for row in self.capture()}.get(old.entry_id)
        if current is None or not old.accepts_intermediate(current, new):
            raise BoardSettingsError("board_settings_changed")
        # An existing HA alias takes precedence over the entry title. Only an
        # explicit rename may replace it. The sibling has no entry of its own.
        for device_id, area, previous_area, name, previous_name in (
            (new.device_id, new.area_id, current.area_id, new.name, current.name),
            (
                new.note_device_id,
                new.note_area_id,
                current.note_area_id,
                new.note_name,
                current.note_name,
            ),
        ):
            changes = {}
            if previous_area != area:
                changes["area_id"] = area
            if previous_name != name:
                changes["name_by_user"] = board_name(name)
            if changes:
                self.check_fence()
                observed = next(
                    (row for row in self.capture() if row.entry_id == old.entry_id), None
                )
                if (
                    device_id is None
                    or observed is None
                    or not old.accepts_intermediate(observed, new)
                ):
                    raise BoardSettingsError("board_settings_changed")
                self.devices.async_update_device(device_id, **changes)

    async def verify_changes(self, before, after, admission):
        for old, new in zip(before, after, strict=True):
            if old.origin == new.origin:
                continue
            from .connection import async_verify_connection
            from .domain.configuration import ConnectionDraft
            from .provisioning import async_check_origin

            self.check_fence()
            entry = self.hass.config_entries.async_get_entry(new.entry_id)
            image = dict(entry.data)

            def require_current(entry=entry, image=image):
                admission()
                self.check_fence()
                if (
                    self.hass.config_entries.async_get_entry(entry.entry_id) is not entry
                    or entry.data != image
                ):
                    raise BoardSettingsError("board_settings_changed")

            await async_check_origin(new.origin)
            require_current()
            await async_verify_connection(
                self.hass,
                ConnectionDraft(new.origin, image["api_key"]),
                product=old.product,
            )
            require_current()

    async def reload(self, entry_id):
        self.check_fence()
        if self.available(entry_id) and not await self.hass.config_entries.async_reload(entry_id):
            raise BoardSettingsError("board_save_recovery_required")
