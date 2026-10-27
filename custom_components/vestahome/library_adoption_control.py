"""Normal-browser admin control, separate from dedicated-client content authority."""

import asyncio

from .library_host import DATA_KEY, LibraryHost

COMMAND = "vestahome/library/adoption"


def retire_adoption(hass):
    """Domain reload retires admission, retaining the process-owned Library/SQL."""
    owner = hass.data.get(DATA_KEY)
    if type(owner) is LibraryHost:
        owner.adoption.disable()


async def async_control(hass, connection, message, *, bind):
    request = message.get("id")
    if type(request) is not int or not 1 <= request <= 2147483647:
        return

    def error(code):
        connection.send_error(request, code, "Adoption configuration was not confirmed.")

    action = message.get("action")
    fields = {"id", "type", "action"}
    if type(action) is str and action in {"enable", "disable"}:
        fields.add("confirmed")
    if (
        type(action) is not str
        or action not in {"status", "enable", "disable"}
        or set(message) != fields
        or message.get("type") != COMMAND
        or action != "status"
        and message.get("confirmed") is not True
    ):
        error("invalid_format")
        return
    owner = hass.data.get(DATA_KEY)
    if type(owner) is not LibraryHost:
        error("unavailable")
        return

    def current(value):
        return (
            value is owner
            and hass.data.get(DATA_KEY) is owner
            and hass.is_stopping is False
            and owner.service.state == "ready"
            and owner._stop_task is None
        )

    principal = None
    try:
        principal = await bind(hass, connection, owner, current)

        def check():
            principal.check_owner(owner)

        check()
        if action == "enable":
            await owner.adoption.enable(check)
        elif action == "disable":
            owner.adoption.disable()
        check()
        connection.send_result(request, owner.adoption.status())
    except asyncio.CancelledError:
        raise
    except Exception:
        error("unavailable")
    finally:
        if principal is not None:
            principal.close()
