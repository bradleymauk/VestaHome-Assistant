"""Normal-browser administrator controls; computer tokens cannot approve themselves."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .computer_commands import dispatch
from .computer_host import KEY, Computers
from .gateway_ha import async_bind_reviewer

COMMAND = "vestahome/computers"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_computers(hass, connection, message):
    from .library_host import DATA_KEY

    library = hass.data.get(DATA_KEY)
    if (
        getattr(library, "connected_required", False)
        or getattr(library, "connected_library", None) is not None
    ):
        from .connected_computer_control import async_status

        # Capability selection uses the admitted host, never caller role fields.
        await async_status(hass, connection, message, library)
        return
    owner, reviewer = hass.data.get(KEY), None

    def current(candidate):
        return candidate is owner and hass.data.get(KEY) is owner and hass.is_stopping is False

    try:
        if type(owner) is not Computers:
            raise ValueError()
        reviewer = await async_bind_reviewer(hass, connection, owner, current)
        result = await dispatch(owner, reviewer, message)
        reviewer.check_owner(owner)
        connection.send_result(message["id"], result)
    except asyncio.CancelledError:
        raise
    except Exception:
        connection.send_error(
            message["id"],
            "computer_change_unconfirmed",
            "The computer settings were not confirmed. Refresh before making another change.",
        )
    finally:
        if reviewer is not None:
            reviewer.close()
