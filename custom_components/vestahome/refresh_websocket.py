"""Authenticated scoped refresh subscription and bounded acknowledgement adapter."""

import asyncio

import probatio
from homeassistant.components import websocket_api
from homeassistant.core import callback

from .library_host import DATA_KEY
from .refresh_authority import bind
from .refresh_observation import PendingObservation, RefreshObservation, requested_scopes

COMMAND = "vestahome/observe"
ACK_COMMAND = "vestahome/observe_ack"


def setup_observation(hass, library):
    """Registry notifications carry no values; readers rescan native HA owners."""
    from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED
    from homeassistant.helpers import (
        area_registry,
        device_registry,
        entity_registry,
        floor_registry,
    )
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from .board_settings_host import DATA_KEY as SETTINGS_KEY
    from .const import DOMAIN

    changes = library.refresh_changes
    if changes.enabled:
        return
    settings = hass.data.get(SETTINGS_KEY)
    if settings is not None:
        settings._refresh_notify = changes.notify
        if settings.management is not None:
            settings.management.transaction._refresh_notify = changes.notify

    @callback
    def registry_changed(_event):
        changes.notify(("boards",))

    @callback
    def entry_changed(_change, entry):
        if entry.domain == DOMAIN:
            changes.notify(("boards",))

    installed = []
    try:
        installed.append(async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed))
        for event_type in (
            area_registry.EVENT_AREA_REGISTRY_UPDATED,
            device_registry.EVENT_DEVICE_REGISTRY_UPDATED,
            entity_registry.EVENT_ENTITY_REGISTRY_UPDATED,
            floor_registry.EVENT_FLOOR_REGISTRY_UPDATED,
        ):
            installed.append(hass.bus.async_listen(event_type, registry_changed))
    except Exception:
        for remove in installed:
            try:
                remove()
            except Exception:
                pass
        raise
    changes.removers.extend(installed)
    changes.enabled = True


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_observe(hass, connection, message):
    identity = message["id"]
    library = hass.data.get(DATA_KEY)
    observation, cleanup = None, lambda: None
    pending = PendingObservation()
    try:
        if (
            set(message) != {"id", "type", "scopes"}
            or type(identity) is not int
            or not 1 <= identity <= 2147483647
            or library is None
            or not getattr(getattr(library, "refresh_changes", None), "enabled", False)
            or identity in connection.subscriptions
        ):
            raise ValueError()
        scopes = requested_scopes(message["scopes"])
        if any(
            type(value) in (RefreshObservation, PendingObservation)
            for value in connection.subscriptions.values()
        ):
            raise ValueError()
        connection.subscriptions[identity] = pending
        authorize, cleanup, permitted = await bind(
            hass,
            connection,
            library,
            lambda: pending.active and (observation is None or observation.active),
        )
        if permitted is not None:
            scopes = scopes.intersection(permitted)
        if not scopes:
            raise ValueError()
        observation = RefreshObservation(connection, identity, scopes, authorize, cleanup)
        loop = asyncio.get_running_loop()

        @callback
        def revoked():
            # HA traverses token callbacks while revoking. Retire outside that
            # traversal, without waiting behind the ordinary invalidation ACK.
            if not loop.is_closed():
                loop.call_soon(observation.terminal, "authority_changed")

        @callback
        def user_changed(event):
            if event.data.get("user_id") == user_id:
                revoked()

        removers = []

        def release():
            cleanup()
            for remove in removers:
                try:
                    remove()
                except Exception:
                    pass

        observation.cleanup = release
        user_id = connection.user.id
        removers.append(
            hass.auth.async_register_revoke_token_callback(connection.refresh_token_id, revoked)
        )
        for event in ("user_updated", "user_removed"):
            removers.append(hass.bus.async_listen(event, user_changed))
        observation.remove = library.refresh_changes.add(observation.signal)
        connection.subscriptions[identity] = observation
        # Explicitly acknowledge negotiated scopes before the initial event.
        connection.send_result(identity, dict(version=1, scopes=sorted(scopes)))
        observation.signal(scopes)
    except asyncio.CancelledError:
        if observation is not None:
            observation.close()
        else:
            cleanup()
        raise
    except Exception:
        pending()
        if observation is not None:
            observation.close()
        else:
            cleanup()
        connection.send_error(
            identity, "observation_unavailable", "Refresh observation is unavailable."
        )
    finally:
        if connection.subscriptions.get(identity) is pending:
            connection.subscriptions.pop(identity)


@websocket_api.websocket_command({probatio.Required("type"): ACK_COMMAND, str: object})
@websocket_api.require_admin
@callback
def websocket_observe_ack(_hass, connection, message):
    try:
        if (
            set(message) != {"id", "type", "subscription", "sequence"}
            or type(message["subscription"]) is not int
        ):
            raise ValueError()
        observation = connection.subscriptions.get(message["subscription"])
        if type(observation) is not RefreshObservation:
            raise ValueError()
        observation.acknowledge(message["sequence"])
        connection.send_result(message["id"])
    except Exception:
        connection.send_error(
            message["id"], "invalid_observation_ack", "Refresh acknowledgement is unavailable."
        )
