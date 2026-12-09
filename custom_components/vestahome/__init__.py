"""VestaHome Assistant package; HA entry hooks are loaded only by the platform."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .setup_diagnostics import diagnose_setup

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .native_entry import VestaHomeConfigEntry


@diagnose_setup("integration")
async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register commands once; no entry content or credentials are captured."""
    from homeassistant.components import websocket_api

    from .activity_websocket import websocket_activity_settings
    from .board_management_websocket import websocket_board_management
    from .board_settings_host import async_setup_board_settings
    from .board_settings_websocket import websocket_board_settings
    from .computer_host import KEY as COMPUTER_KEY
    from .computer_host import Computers
    from .computer_websocket import websocket_computers
    from .const import CONF_PLAYGROUND, DOMAIN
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
    from .note_playground_websocket import setup_note_playground
    from .platform_setup import BOARD_PLATFORMS, PLAYGROUND_PLATFORMS, prepare
    from .playground_room_setup_websocket import websocket_playground_room_setup
    from .profile_websocket import websocket_profile
    from .publish_actions_host import setup_publish_actions
    from .publish_actions_websocket import websocket_publish_actions
    from .refresh_websocket import setup_observation, websocket_observe, websocket_observe_ack
    from .schedule_websocket import setup_schedules, websocket_schedules
    from .setup_diagnostics import report_setup_issue, setup_stage
    from .source_preview_websocket import websocket_source_preview
    from .template_websocket import websocket_templates
    from .websocket import (
        websocket_capabilities,
        websocket_get,
        websocket_refresh,
        websocket_send,
        websocket_subscribe,
    )

    entries = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    if entries:
        setup_stage("platform_preparation")
        platforms = (
            PLAYGROUND_PLATFORMS
            if all(entry.data.get(CONF_PLAYGROUND) is True for entry in entries)
            else BOARD_PLATFORMS
        )
        await prepare(hass, DOMAIN, platforms)

    setup_stage("commands")
    setup_publish_actions(hass)
    websocket_api.async_register_command(hass, websocket_activity_settings)
    websocket_api.async_register_command(hass, websocket_publish_actions)
    websocket_api.async_register_command(hass, websocket_observe)
    websocket_api.async_register_command(hass, websocket_observe_ack)
    connection_state = begin_setup(hass)
    setup_adoption_control(hass)
    setup_gateway_management(hass)
    async_schedule_discovery(hass)
    await async_set_discovery_ready(hass, False)
    websocket_api.async_register_command(hass, websocket_send)
    websocket_api.async_register_command(hass, websocket_board_settings)
    websocket_api.async_register_command(hass, websocket_board_management)
    websocket_api.async_register_command(hass, websocket_playground_room_setup)
    websocket_api.async_register_command(hass, websocket_get)
    websocket_api.async_register_command(hass, websocket_subscribe)
    websocket_api.async_register_command(hass, websocket_capabilities)
    websocket_api.async_register_command(hass, websocket_refresh)
    websocket_api.async_register_command(hass, websocket_source_preview)
    websocket_api.async_register_command(hass, websocket_connection_check)
    websocket_api.async_register_command(hass, websocket_gateway_provision)
    websocket_api.async_register_command(hass, websocket_library)
    websocket_api.async_register_command(hass, websocket_profile)
    websocket_api.async_register_command(hass, websocket_computers)
    websocket_api.async_register_command(hass, websocket_history)
    websocket_api.async_register_command(hass, websocket_templates)
    websocket_api.async_register_command(hass, websocket_schedules)
    async_schedule_frontend(hass)
    setup_stage("library")
    library = await async_setup_library(hass)
    library.note_playground = await setup_note_playground(hass, library.service)
    setup_schedules(hass, library)
    computers = hass.data[COMPUTER_KEY] = Computers(hass, library)
    library.service.computers = computers
    setup_stage("computers")
    try:
        await computers.load(startup=True)
    except Exception as error:
        report_setup_issue(error)  # Unreadable policy stays unavailable.
    setup_stage("board_settings")
    await async_setup_board_settings(hass)
    setup_observation(hass, library)
    setup_stage("gateway")
    await async_setup_gateway(hass, config.get(DOMAIN, {}))
    if library.connected_library is not None:
        from .connected_board_settings_native import attach

        setup_stage("shared_settings")
        try:
            await attach(hass, library)
        except Exception as error:
            report_setup_issue(error)
            library.error = "shared_settings_unavailable"
    # The first scheduler pass needs the connected Quiet Hours loader when
    # reopening an existing shared installation.
    # LibraryShutdown owns this loop and drains its final receipts. HA cancels
    # background tasks before delivering the stop event to that owner.
    library.scheduler.start()
    await async_set_discovery_ready(hass, True)
    finish_setup(hass, connection_state)
    from .native_actions import setup as setup_native_actions
    from .native_catalogue import setup as setup_native_catalogue

    setup_native_actions(hass)
    setup_native_catalogue(hass)
    return True


@diagnose_setup("entry")
async def async_setup_entry(hass: HomeAssistant, entry: VestaHomeConfigEntry) -> bool:
    """Admit a coordinator only after a successful first read."""
    from homeassistant.const import CONF_API_KEY
    from homeassistant.exceptions import (
        ConfigEntryError,
    )

    from .const import CONF_ORIGIN, CONF_PLAYGROUND, DOMAIN
    from .coordinator import BoardCoordinator
    from .domain.configuration import ConnectionDraft, InvalidCredential, InvalidOrigin
    from .entity import PLATFORMS
    from .native_attribution import project
    from .setup_diagnostics import setup_stage

    setup_stage("configuration")
    if getattr(entry, "options", {}).get("shared_configuration_pending") is not None:
        raise ConfigEntryError(
            "Shared board configuration requires explicit recovery.",
            translation_domain=DOMAIN,
            translation_key="shared_configuration_recovery",
        )

    setup_stage("attribution")
    await project(hass, entry)

    if entry.data.get(CONF_PLAYGROUND) is True:
        from homeassistant.const import EVENT_HOMEASSISTANT_STOP

        from .board_native import register_playground_device
        from .library_host import async_setup_library
        from .playground import PlaygroundCoordinator
        from .playground_presentation import board_display_name
        from .publish_actions_host import KEY as ACTIONS_KEY

        if set(entry.data) != {CONF_PLAYGROUND}:
            raise ConfigEntryError(
                "Playground configuration is invalid.",
                translation_domain=DOMAIN,
                translation_key="invalid_playground_configuration",
            )
        setup_stage("device")
        register_playground_device(hass, entry)
        setup_stage("library")
        coordinator = PlaygroundCoordinator(
            await async_setup_library(hass),
            target_id=entry.entry_id,
            name=lambda: board_display_name(hass, entry),
            action_provider=lambda: hass.data.get(ACTIONS_KEY),
            hass=hass,
        )
        setup_stage("playground_first_read")
        from homeassistant.const import Platform

        from .platform_setup import forward

        try:
            await coordinator.async_start()
            entry.runtime_data = coordinator
            setup_stage("platforms")
            await forward(hass, entry, (Platform.SENSOR, Platform.CALENDAR))
        except BaseException:
            try:
                await coordinator.async_shutdown()
            finally:
                if getattr(entry, "runtime_data", None) is coordinator:
                    try:
                        await hass.config_entries.async_unload_platforms(
                            entry, (Platform.SENSOR, Platform.CALENDAR)
                        )
                    finally:
                        entry.runtime_data = None
            raise
        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, coordinator.async_shutdown)
        )
        return True

    try:
        draft = ConnectionDraft(entry.data[CONF_ORIGIN], entry.data[CONF_API_KEY])
    except InvalidOrigin, InvalidCredential, KeyError:
        raise ConfigEntryError(
            "Local API configuration or response is invalid.",
            translation_domain=DOMAIN,
            translation_key="invalid_local_api_configuration",
        ) from None
    from .library_host import async_setup_library

    setup_stage("library")
    coordinator = BoardCoordinator(
        hass, entry, draft, history_owner=await async_setup_library(hass)
    )
    try:
        setup_stage("board_first_read")
        await coordinator.async_config_entry_first_refresh()
        from .board_native import apply_initial_settings

        setup_stage("board_initial_settings")
        apply_initial_settings(hass, entry)
        entry.runtime_data = coordinator
        setup_stage("platforms")
        from .platform_setup import forward

        await forward(hass, entry, PLATFORMS)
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


async def async_unload_entry(hass: HomeAssistant, entry: VestaHomeConfigEntry) -> bool:
    """Drain the active read and timers before dropping current-state ownership."""
    from .const import CONF_PLAYGROUND
    from .entity import PLATFORMS

    if entry.data.get(CONF_PLAYGROUND) is True:
        from homeassistant.const import Platform

        if not await hass.config_entries.async_unload_platforms(
            entry, (Platform.SENSOR, Platform.CALENDAR)
        ):
            return False
        if entry.runtime_data is not None:
            await entry.runtime_data.async_shutdown()
        entry.runtime_data = None
        return True
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    if entry.runtime_data is not None:
        await entry.runtime_data.async_shutdown()
    entry.runtime_data = None
    return True


async def async_remove_entry(hass: HomeAssistant, entry: VestaHomeConfigEntry) -> None:
    """Remove every schedule for this entry through the retained private worker."""
    from functools import partial

    from .library_host import DATA_KEY, async_setup_library
    from .native_attribution import receipt, request_actor

    actor = request_actor()
    owner = hass.data.get(DATA_KEY) or await async_setup_library(hass)
    stamp = receipt(actor, "delete_board")
    # HA has removed the native entry already. Retain the receipt, attribution
    # attempt and unconditional schedule cleanup under one admitted worker so a
    # metadata failure cannot close its gate between those effects.
    await owner.service._call(
        partial(
            owner.native_removals.remove,
            entry.entry_id,
            stamp,
            owner.service.attribution_store,
            owner.service._schedules,
        )
    )
