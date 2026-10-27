"""Exact administrator-only first-use requests; no paths, keys or asserted actor."""

import asyncio

from .gateway_provisioning_store import _uuid
from .gateway_runtime import RUNTIME_KEY, GatewayRuntime

COMMAND = "vestahome/gateway/provision"


async def async_provision(hass, connection, message, *, bind):
    request = message.get("id")
    if type(request) is not int or not 1 <= request <= 2147483647:
        return

    def error(code):
        connection.send_error(
            request,
            code,
            "First-use provisioning was not confirmed. Inspect the original operation before trying again.",
        )

    action = message.get("action")
    fields = {
        "status": set(),
        "review": {"new_installation", "independent_checkpoint"},
        "confirm": {"operation", "confirmation", "confirmed"},
        "reconcile": {"operation", "confirmed"},
    }
    if type(action) is not str or action not in fields or message.get("type") != COMMAND:
        error("invalid_format")
        return
    expected = {"id", "type", "action"} | fields[action]
    if action == "status" and "operation" in message:
        expected.add("operation")
    try:
        if set(message) != expected:
            raise ValueError()
        if action == "review" and (
            message["new_installation"] is not True or message["independent_checkpoint"] is not True
        ):
            raise ValueError()
        if action in {"confirm", "reconcile"} and message["confirmed"] is not True:
            raise ValueError()
        if "operation" in message:
            _uuid(message["operation"])
        if action == "confirm":
            _uuid(message["confirmation"])
    except Exception:
        error("invalid_format")
        return
    runtime = hass.data.get(RUNTIME_KEY)
    if type(runtime) is not GatewayRuntime:
        error("unavailable")
        return

    def current(owner):
        return (
            owner is runtime
            and hass.data.get(RUNTIME_KEY) is runtime
            and not runtime._closed
            and hass.is_stopping is False
        )

    principal = None
    try:
        principal = await bind(hass, connection, runtime, current)
        result = await runtime.provisioning.run(
            principal,
            action,
            operation=message.get("operation"),
            confirmation=message.get("confirmation"),
        )
        principal.check_owner(runtime)
        connection.send_result(request, result)
    except asyncio.CancelledError:
        raise
    except Exception:
        error("unavailable")
    finally:
        if principal is not None:
            principal.close()
