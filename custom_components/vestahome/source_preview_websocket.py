"""Administrator-only, read-only Advanced source preview and JSON formatting."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .source_preview import SourcePreviewError, preview_source

_LEASE = "vestahome_source_preview"


class _PreviewLease:
    active = True

    def __call__(self):
        self.active = False


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "vestahome/source_preview",
        probatio.Required("mode"): str,
        probatio.Required("source"): str,
        probatio.Required("action"): str,
        probatio.Optional("text_options"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_source_preview(hass, connection, msg):
    """Compile in memory only; no board, storage, scheduler or publisher owner."""
    if not getattr(getattr(connection, "user", None), "is_admin", False):
        connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
        return
    if set(msg) not in (
        {"id", "type", "mode", "source", "action"},
        {"id", "type", "mode", "source", "action", "text_options"},
    ):
        connection.send_error(msg["id"], "invalid_source_request", "Source request is invalid.")
        return
    if _LEASE in connection.subscriptions:
        connection.send_error(msg["id"], "source_busy", "Source validation is already running.")
        return
    principal = connection.user
    lease = _PreviewLease()
    connection.subscriptions[_LEASE] = lease

    def current():
        return lease.active and connection.user is principal and principal.is_admin

    worker = None

    def drained(completion):
        # Executor cancellation cannot stop an already-running thread. Observe
        # its eventual fault and retain admission until actual worker completion.
        if not completion.cancelled():
            completion.exception()
        if connection.subscriptions.get(_LEASE) is lease:
            connection.subscriptions.pop(_LEASE)

    try:
        worker = asyncio.ensure_future(
            hass.async_add_executor_job(
                preview_source,
                {
                    key: msg[key]
                    for key in ("mode", "source", "action", "text_options")
                    if key in msg
                },
            )
        )
        worker.add_done_callback(drained)
        # wait does not propagate handler cancellation into the worker. Unlike
        # shield on the pinned runtime, it adds no raw late-fault logger.
        await asyncio.wait((worker,))
        result = worker.result()
    except SourcePreviewError as error:
        if current():
            connection.send_error(msg["id"], str(error), "Source could not be validated.")
    except Exception:
        # Explicit websocket boundary: never echo a compiler/worker payload.
        if current():
            connection.send_error(msg["id"], "source_unavailable", "Source preview is unavailable.")
    else:
        if current():
            connection.send_result(msg["id"], result)
    finally:
        lease.active = False
        if (worker is None or worker.done()) and connection.subscriptions.get(_LEASE) is lease:
            connection.subscriptions.pop(_LEASE)
