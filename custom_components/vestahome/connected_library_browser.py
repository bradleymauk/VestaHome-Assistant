"""Normal-browser controller entry, never a computer claiming an Admin role."""

from .connected_library_authority import ServerActor
from .domain.library import LibraryError
from .gateway_authorization import GatewayAuthorizationError
from .library_host import DATA_KEY


async def request(hass, connection, library, payload, lease, *, bind=None):
    if bind is None:
        from .gateway_ha import async_bind_reviewer

        bind = async_bind_reviewer

    def is_current(candidate):
        return (
            candidate is library
            and hass.data.get(DATA_KEY) is library
            and hass.is_stopping is False
            and lease.active
        )

    reviewer = None
    try:
        reviewer = await bind(hass, connection, library, is_current)

        def current():
            reviewer.check_owner(library)
            if not is_current(library) or library.connected_library is None:
                raise LibraryError("connected_unauthorized")

        current()
        actor = ServerActor(None, reviewer.user_id, reviewer.token_id, True)
        result = await library.connected_library.request(actor, payload, current)
        current()
        return result
    except GatewayAuthorizationError:
        raise LibraryError("unauthorized") from None
    finally:
        if reviewer is not None:
            reviewer.close()
