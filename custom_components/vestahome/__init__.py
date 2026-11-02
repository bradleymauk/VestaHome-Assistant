"""VestaHome Assistant package; HA entry hooks are loaded only by the platform."""


async def async_setup(hass, config):
    """Register commands once; no entry content or credentials are captured."""
    from homeassistant.components import websocket_api

    from .board_management_websocket import websocket_board_management
    from .board_settings_host import async_setup_board_settings
    from .board_settings_websocket import websocket_board_settings
    from .computer_host import KEY as COMPUTER_KEY
    from .computer_host import Computers
    from .computer_websocket import websocket_computers
    from .const import DOMAIN
    from .discovery_http import async_schedule_discovery, async_set_discovery_ready
    from .frontend_setup import async_schedule_frontend
    from .gateway_connection_host import begin_setup, finish_setup
    from .gateway_connection_websocket import websocket_connection_check
    from .gateway_management_websocket import setup_gateway_management
    from .gateway_provisioning_websocket import websocket_gateway_provision
    from .gateway_runtime import async_setup_gateway
    from .history_websocket import websocket_history
    from .library_adoption_websocket import setup_adoption_control
    from .library_host import async_setup_library
    from .library_websocket import websocket_library
    from .profile_websocket import websocket_profile
    from .publish_actions_host import setup_publish_actions
    from .publish_actions_websocket import websocket_publish_actions
    from .schedule_websocket import setup_schedules, websocket_schedules
    from .template_websocket import websocket_templates
    from .websocket import (
        websocket_capabilities,
        websocket_get,
        websocket_refresh,
        websocket_send,
        websocket_subscribe,
    )

    setup_publish_actions(hass)
    websocket_api.async_register_command(hass, websocket_publish_actions)
    connection_state = begin_setup(hass)
    setup_adoption_control(hass)
    setup_gateway_management(hass)
    async_schedule_discovery(hass)
    async_set_discovery_ready(hass, False)
    websocket_api.async_register_command(hass, websocket_send)
    websocket_api.async_register_command(hass, websocket_board_settings)
    websocket_api.async_register_command(hass, websocket_board_management)
    websocket_api.async_register_command(hass, websocket_get)
    websocket_api.async_register_command(hass, websocket_subscribe)
    websocket_api.async_register_command(hass, websocket_capabilities)
    websocket_api.async_register_command(hass, websocket_refresh)
    websocket_api.async_register_command(hass, websocket_connection_check)
    websocket_api.async_register_command(hass, websocket_gateway_provision)
    websocket_api.async_register_command(hass, websocket_library)
    websocket_api.async_register_command(hass, websocket_profile)
    websocket_api.async_register_command(hass, websocket_computers)
    websocket_api.async_register_command(hass, websocket_history)
    websocket_api.async_register_command(hass, websocket_templates)
    websocket_api.async_register_command(hass, websocket_schedules)
    async_schedule_frontend(hass)
    library = await async_setup_library(hass)
    setup_schedules(hass, library)
    computers = hass.data[COMPUTER_KEY] = Computers(hass, library)
    library.service.computers = computers
    try:
        await computers.load()
    except Exception:
        pass  # Unreadable policy stays unavailable; never substitute permissive defaults.
    await async_setup_board_settings(hass)
    await async_setup_gateway(hass, config.get(DOMAIN, {}))
    if library.connected_library is not None:
        from .connected_board_settings_native import attach

        try:
            await attach(hass, library)
        except Exception:
            library.error = "shared_settings_unavailable"
    async_set_discovery_ready(hass, True)
    finish_setup(hass, connection_state)
    return True


async def async_setup_entry(hass, entry):
    """Admit a coordinator only after a successful first read."""
    from homeassistant.const import CONF_API_KEY
    from homeassistant.exceptions import (
        ConfigEntryError,
    )

    from .const import CONF_ORIGIN, CONF_PLAYGROUND
    from .coordinator import BoardCoordinator
    from .domain.configuration import ConnectionDraft, InvalidCredential, InvalidOrigin
    from .entity import PLATFORMS
    from .native_attribution import project

    if getattr(entry, "options", {}).get("shared_configuration_pending") is not None:
        raise ConfigEntryError("Shared board configuration requires explicit recovery.")

    await project(hass, entry)

    if entry.data.get(CONF_PLAYGROUND) is True:
        from homeassistant.const import EVENT_HOMEASSISTANT_STOP

        from .board_native import register_playground_device
        from .library_host import async_setup_library
        from .playground import PlaygroundCoordinator

        if set(entry.data) != {CONF_PLAYGROUND}:
            raise ConfigEntryError("Playground configuration is invalid.")
        register_playground_device(hass, entry)
        coordinator = PlaygroundCoordinator(
            await async_setup_library(hass), target_id=entry.entry_id, name=lambda: entry.title
        )
        await coordinator.async_start()
        entry.runtime_data = coordinator
        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, coordinator.async_shutdown)
        )
        return True

    try:
        draft = ConnectionDraft(entry.data[CONF_ORIGIN], entry.data[CONF_API_KEY])
    except InvalidOrigin, InvalidCredential, KeyError:
        raise ConfigEntryError("Local API configuration or response is invalid.") from None
    from .library_host import async_setup_library

    coordinator = BoardCoordinator(
        hass, entry, draft, history_owner=await async_setup_library(hass)
    )
    try:
        await coordinator.async_config_entry_first_refresh()
        from .board_native import apply_initial_settings

        apply_initial_settings(hass, entry)
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        # Includes cancelled platform forwarding: no admitted entities/timers may
        # outlive a failed setup. First-read failures never expose runtime state.
        try:
            await coordinator.async_shutdown()
        finally:
            if getattr(entry, "runtime_data", None) is coordinator:
                try:
                    await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
                finally:
                    entry.runtime_data = None
        raise
    return True


async def async_unload_entry(hass, entry):
    """Drain the active read and timers before dropping current-state ownership."""
    from .const import CONF_PLAYGROUND
    from .entity import PLATFORMS

    if entry.data.get(CONF_PLAYGROUND) is True:
        await entry.runtime_data.async_shutdown()
        entry.runtime_data = None
        return True
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shutdown()
    entry.runtime_data = None
    return True


async def async_remove_entry(hass, entry):
    """Remove every schedule for this entry through the retained private worker."""
    from functools import partial

    from .library_host import DATA_KEY, async_setup_library
    from .native_attribution import project, receipt, request_actor

    actor = request_actor()
    owner = hass.data.get(DATA_KEY) or await async_setup_library(hass)
    stamp = receipt(actor, "delete_board")
    try:
        if stamp is not None:
            stamp = await owner.service._call(
                partial(owner.native_removals.prepare, entry.entry_id, stamp)
            )
            await project(hass, entry, stamp)
    finally:
        # HA already removed its entry before invoking this hook. Attribution
        # failure must never leave future publishes for a removed target.
        await owner.service._call(partial(owner.service._schedules.remove_target, entry.entry_id))
