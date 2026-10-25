"""One explicit read-only command; no persistent identity or grant activation."""

from .gateway_authorization import GatewayAuthorizationError
from .gateway_connection import COMMAND, STATE_KEY, descriptor


def begin_setup(hass):
    """Replacing this setup generation fences old in-flight checks."""
    state = {"ready": False}
    hass.data[STATE_KEY] = state
    return state


def finish_setup(hass, state):
    """Only successful current integration setup enables the constant descriptor."""
    if hass.data.get(STATE_KEY) is state and hass.is_stopping is False:
        state["ready"] = True


async def async_check(hass, connection, message, *, bind):
    """Fresh dedicated administrator identity, checked again immediately before reply."""
    request_id = message.get("id")
    if type(request_id) is not int or not 1 <= request_id <= 2147483647:
        return
    if (
        set(message) != {"id", "type", "version"}
        or message.get("type") != COMMAND
        or type(message.get("version")) is not int
    ):
        connection.send_error(request_id, "invalid_format", "Invalid connection check.")
        return
    state = hass.data.get(STATE_KEY)

    def current(owner):
        return (
            type(owner) is dict
            and hass.data.get(STATE_KEY) is owner
            and owner.get("ready") is True
            and hass.is_stopping is False
        )

    if not current(state):
        connection.send_error(request_id, "unavailable", "Connection check unavailable.")
        return
    principal = None
    try:
        principal = await bind(hass, connection, state, current)
        principal.check_owner(state)
        if message["version"] != 1:
            connection.send_error(request_id, "incompatible", "Connection protocol unavailable.")
        else:
            connection.send_result(request_id, descriptor())
    except GatewayAuthorizationError:
        if current(state):
            connection.send_error(request_id, "unauthorized", "Connection check denied.")
    finally:
        if principal is not None:
            principal.close()
