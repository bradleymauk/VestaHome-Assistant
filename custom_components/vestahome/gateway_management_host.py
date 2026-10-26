"""Normal-browser management transport; unavailable without an explicit provider."""

import asyncio

from .gateway_approvals import ApprovalError
from .gateway_management import GatewayManagement
from .gateway_pairing_context import inspect_context

COMMAND = "vestahome/gateway/manage"
STATE_KEY = "vestahome_gateway_management"
_BROWSER_KEY = "vestahome_gateway_management_browser"


def retire_management(hass):
    """Replacement/stop closes browser and runtime admission before any await.

    The guarded host still owns actual pending I/O and its path/drain lifetime;
    removing the transport provider must not cancel or abandon that worker.
    """
    manager = hass.data.pop(STATE_KEY, None)
    if type(manager) is GatewayManagement:
        manager.close()


class _Browser:
    def __init__(self, manager, connection):
        self.manager, self.connection = manager, connection
        self.principal = None
        self.active = True
        self.loop = asyncio.get_running_loop()
        manager.browsers.add(self)

    def __call__(self):
        # HA traverses its subscriptions during disconnect. Cleanup must run
        # after that traversal, not remove the principal's neighboring entry now.
        self.active = False
        self.loop.call_soon(self.close)

    def close(self):
        if asyncio.get_running_loop() is not self.loop:
            raise ApprovalError()
        self.active = False
        if self.connection.subscriptions.get(_BROWSER_KEY) is self:
            self.connection.subscriptions.pop(_BROWSER_KEY)
        if self.principal is not None:
            self.principal.close()
        self.manager.browsers.discard(self)


def _strings(value, maximum):
    if (
        type(value) is not list
        or len(value) > maximum
        or any(type(item) is not str or len(item) > 128 for item in value)
        or value != sorted(set(value))
    ):
        raise ApprovalError()
    return frozenset(value)


async def async_manage(hass, connection, message, *, bind):
    request_id = message.get("id")
    if type(request_id) is not int or not 1 <= request_id <= 2147483647:
        return

    def error(code):
        connection.send_error(request_id, code, "Gateway management was not confirmed.")

    action = message.get("action")
    extras = {
        "status": set(),
        "context": set(),
        "review": {"request", "scopes", "boards"},
        "approve": {"request", "confirmation"},
        "reject": {"request"},
        "checkpoint-inspect": set(),
        "checkpoint-review": {"operation"},
        "checkpoint-confirm": {"operation", "confirmation"},
    }
    if (
        type(action) is not str
        or action not in extras
        or set(message) != {"id", "type", "action"} | extras[action]
        or message.get("type") != COMMAND
    ):
        error("invalid_format")
        return
    manager = hass.data.get(STATE_KEY)
    if type(manager) is not GatewayManagement or manager.closed or hass.is_stopping is not False:
        if action == "status":
            connection.send_result(request_id, {"state": "unavailable", "pending": None})
        else:
            error("unavailable")
        return

    def current(owner):
        return (
            owner is manager.owner
            and hass.data.get(STATE_KEY) is manager
            and not manager.closed
            and hass.is_stopping is False
        )

    browser = connection.subscriptions.get(_BROWSER_KEY)
    if browser is not None and (type(browser) is not _Browser or browser.manager is not manager):
        if type(browser) is _Browser:
            browser.close()
        else:
            error("denied")
            return
        browser = None
    try:
        if browser is None:
            if len(manager.browsers) >= 8:
                error("busy")
                return
            browser = _Browser(manager, connection)
            connection.subscriptions[_BROWSER_KEY] = browser
            browser.principal = await bind(hass, connection, manager.owner, current)
        elif browser.principal is None:
            error("busy")
            return

        def check():
            if not browser.active or not current(manager.owner):
                raise ApprovalError()
            manager.check(browser.principal)

        check()
        if action == "context":
            result = {
                "state": "context",
                "context": await inspect_context(manager, browser.principal),
            }
        elif action == "status":
            result = manager.status(browser.principal)
        elif action == "review":
            result = await manager.review(
                browser.principal,
                message["request"],
                scopes=_strings(message["scopes"], 3),
                boards=_strings(message["boards"], 1024),
            )
        elif action == "approve":
            result = await manager.approve(
                browser.principal, message["request"], message["confirmation"]
            )
        elif action == "reject":
            result = manager.reject(browser.principal, message["request"])
        elif action == "checkpoint-inspect":
            result = await manager.checkpoint.inspect(browser.principal)
        elif action == "checkpoint-review":
            result = manager.checkpoint.capture(browser.principal, message["operation"])
        else:
            result = await manager.checkpoint.confirm(
                browser.principal, message["operation"], message["confirmation"]
            )
        check()
        connection.send_result(request_id, result)
    except asyncio.CancelledError:
        raise
    except Exception:
        # Never pass submitted values, parser errors or private commit details to
        # HA's exception logger/humanizer or its disconnected-send fallback.
        if browser is not None and browser.active and current(manager.owner):
            error("unconfirmed")
            if browser.principal is not None:
                try:
                    browser.principal.check_owner(manager.owner)
                except Exception:
                    browser.close()
    finally:
        if browser is not None and (
            browser.principal is None or not browser.active or not current(manager.owner)
        ):
            browser.close()
