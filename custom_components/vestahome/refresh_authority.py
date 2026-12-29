"""Observation uses existing normal-browser or already-resumed computer owners."""

import asyncio
from functools import partial

from .connected_library_authority import ServerActor
from .domain.library import LibraryError
from .gateway_client_host import _CLIENT_KEY, _Client
from .gateway_management import GatewayManagement
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .refresh_changes import PAIRED_SCOPES


async def bind(hass, connection, library, active):
    """No new session, claimed actor, promotion or content delivery is introduced."""
    from .gateway_ha import async_bind_reviewer

    connected = library.connected_library
    holder = connection.subscriptions.get(_CLIENT_KEY)
    principal, close = None, lambda: None

    def current():
        if (
            not active()
            or hass.data.get(DATA_KEY) is not library
            or hass.is_stopping is not False
            or library._stop_task is not None
        ):
            raise LibraryError("connected_unauthorized")

    def _current():
        current()
        return True

    if holder is None:
        principal = await async_bind_reviewer(
            hass, connection, library, lambda owner: owner is library and _current()
        )
        close = principal.close
        actor = ServerActor(None, principal.user_id, principal.token_id, True)
        scopes = None
    else:
        manager = GatewayManagement.active(hass)
        if (
            type(holder) is not _Client
            or manager is None
            or holder.manager is not manager
            or not holder.active
            or holder.client is None
            or connected is None
        ):
            raise LibraryError("connected_unauthorized")
        client = holder.client
        client.check()
        grant = client.sessions.admit(client.principal, client._resumed_client, "content")
        principal = client.principal
        actor = ServerActor(client._resumed_client, principal.user_id, principal.token_id)
        # Computer management is a normal-browser controller operation. Other
        # scopes are metadata-only notifications for existing role-filtered reads.
        scopes = PAIRED_SCOPES

    def check_binding():
        current()
        principal.check()
        if holder is not None:
            if (
                connection.subscriptions.get(_CLIENT_KEY) is not holder
                or not holder.active
                or holder.client is not client
                or GatewayManagement.active(hass) is not manager
            ):
                raise LibraryError("connected_unauthorized")
            client.check()
            grant.check()
        if library.connected_library is not connected:
            raise LibraryError("connected_unauthorized")

    async def authorize():
        check_binding()
        if connected is not None:
            while True:
                try:
                    await connected._call(
                        partial(
                            connected.authority.capture,
                            actor,
                            # Only an actual normal-browser reviewer creates
                            # this controller. Signals keep restore management
                            # reachable; ordinary content reads retain the hold.
                            restore_review=actor.controller,
                        ),
                        read=True,
                        ready=current,
                    )
                    break
                except LibraryStorageError as error:
                    if error.code != "library_busy":
                        raise
                    current()
                    worker = library.service._worker
                    if worker is None or worker.done():
                        raise
                    # Preserve the one dirty stream through actual bounded
                    # Library backpressure; never add a polling/retry timer.
                    await asyncio.shield(worker)
            check_binding()

    try:
        await authorize()
    except BaseException:
        close()
        raise
    return authorize, close, scopes
