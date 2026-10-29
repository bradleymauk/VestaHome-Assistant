"""Normal HA browser status selection over the existing role-bound Library host."""

import asyncio
import json

from .connected_library_browser import request


class _Lease:
    active = True

    def __call__(self):
        self.active = False


async def async_status(hass, connection, message, library, *, bind=None):
    key = "vestahome_connected_computer_status"
    lease = _Lease()
    try:
        if (
            set(message) != {"id", "type", "action"}
            or message["type"] != "vestahome/computers"
            or message["action"] != "status"
            or key in connection.subscriptions
        ):
            raise ValueError()
        connection.subscriptions[key] = lease
        payload = await request(
            hass,
            connection,
            library,
            '{"version":2,"op":"computer_status"}',
            lease,
            bind=bind,
        )
        if lease.active:
            connection.send_result(message["id"], json.loads(payload))
    except asyncio.CancelledError:
        raise
    except Exception:
        if lease.active:
            connection.send_error(
                message["id"], "computer_change_unconfirmed", "Computer access is unavailable."
            )
    finally:
        if connection.subscriptions.get(key) is lease:
            connection.subscriptions.pop(key)
        lease()
