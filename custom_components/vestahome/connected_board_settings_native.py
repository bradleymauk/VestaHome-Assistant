"""Trusted HA metadata/context capture; never copies credential values."""

from uuid import uuid4

from .board_settings_host import DATA_KEY
from .connected_board_settings import ConnectedBoardSettings
from .domain.library import LibraryError
from .gateway_management_host import STATE_KEY


async def attach(hass, library):
    from .playground_presentation import assistant_playground_target
    from .websocket import _loaded_board

    library.assistant_playground = lambda: assistant_playground_target(
        hass, lambda native: _loaded_board(hass, native)
    )

    def resolve(native):
        board = _loaded_board(hass, native)
        if board is None:
            return None
        return board[1]

    library.connected_library.publications.resolve = resolve

    def target_presentation():
        from .connected_target_presentation import capture as capture_presentation

        owner = hass.data.get(DATA_KEY)
        if owner is None or owner.management is None or owner.closed:
            raise LibraryError("shared_settings_unavailable")
        native = owner.management.native
        icons = {area.id: area.icon for area in native.area_registry.async_list_areas()}
        appearances = dict(owner.state.profiles)
        return capture_presentation(
            native,
            icons,
            appearance_for=lambda entry: appearances.get(entry) or native.appearance(entry),
        )

    library.target_presentation = target_presentation
    zone = getattr(hass.config, "time_zone", None)
    if type(zone) is not str or not zone:
        return  # Missing trusted configuration cannot initialize shared authority.

    from .shared_settings_store import SharedSettingsStore

    directory = library.connected_library.repository.database._path.parent
    collection = library.service._startup_collection
    stored = await library.connected_library._call(
        lambda: SharedSettingsStore.read_context(directory / "shared-settings", collection)
    )
    # A candidate is persisted only by the existing reviewed metadata first-use
    # transaction. Read-only setup creates no identity files or remote authority.
    native_context = stored[:2] if stored is not None else (uuid4().hex, uuid4().hex)

    def context():
        manager = hass.data.get(STATE_KEY)
        if manager is None:
            return native_context
        if manager.closed:
            raise LibraryError("shared_settings_unavailable")
        identity = manager.host.coordinator.capture_read(manager.owner).identity
        return identity.coordinator, identity.history

    def capture():
        owner = hass.data.get(DATA_KEY)
        if owner is None or owner.management is None or owner.closed:
            raise LibraryError("shared_settings_unavailable")
        native = owner.management.native
        areas = {row["area_id"]: row["name"] for row in native.areas()}
        return [
            dict(
                native=row.entry_id,
                board_id=row.board_id,
                name=row.name,
                location=areas.get(row.area_id, "Not set"),
                device_type=row.product,
                provider="Local",
                endpoint=row.origin,
                appearance=dict(owner.state.profiles).get(
                    row.entry_id, native.appearance(row.entry_id)
                ),
                special_bit=row.special_bit,
            )
            for row in sorted(native.capture(), key=lambda row: row.entry_id)
            if not row.virtual and row.product in ("Flagship", "Note")
        ]

    def native_revision():
        owner = hass.data.get(DATA_KEY)
        if owner is None or owner.closed or not owner.ready:
            raise LibraryError("shared_settings_unavailable")
        return owner.state.revision

    def rooms():
        from homeassistant.helpers import area_registry, floor_registry

        return dict(
            floors=[
                dict(id=row.floor_id, name=row.name, icon=row.icon, level=row.level)
                for row in floor_registry.async_get(hass).async_list_floors()
            ],
            rooms=[
                dict(id=row.id, name=row.name, floor=row.floor_id, icon=row.icon)
                for row in area_registry.async_get(hass).async_list_areas()
            ],
        )

    # Collection reads stay on the existing Library worker; callbacks capture
    # only trusted in-memory HA metadata and the current gateway identity.
    library.connected_board_settings = ConnectedBoardSettings(
        library,
        library.connected_library.repository.database._path.parent,
        capture,
        context,
        {zone},
        native_revision=native_revision,
        rooms=rooms,
        apply=lambda target, admission: library.board_configuration.apply(
            hass, target, admission, metadata_only=True
        ),
    )
    from .native_room_observer import attach as attach_room_observer

    native_owner = hass.data.get(DATA_KEY)
    if native_owner is not None and native_owner.management is not None:
        attach_room_observer(hass, library, native_owner.management.native, rooms)
        from .physical_import import PhysicalBoardImport

        library.physical_board_import = PhysicalBoardImport(library, native_owner.management.native)
        from .native_board_edit import NativeBoardEdit

        library.native_board_edit = NativeBoardEdit(library, native_owner.management.native)
