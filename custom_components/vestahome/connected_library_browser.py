"""Normal-browser controller entry, never a computer claiming an Admin role."""

from .connected_library_authority import ServerActor
from .domain.library import LibraryError
from .gateway_authorization import GatewayAuthorizationError
from .library_host import DATA_KEY


async def request(hass, connection, library, payload, lease, *, bind=None):
    return await with_reviewer(
        hass, connection, library, lease, lambda exchange: exchange(payload), bind=bind
    )


async def with_reviewer(hass, connection, library, lease, operation, *, bind=None):
    """Run a browser operation on one retained reviewer and connected owner."""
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

        owner = library.connected_library

        def current():
            reviewer.check_owner(library)
            if not is_current(library) or owner is None or library.connected_library is not owner:
                raise LibraryError("connected_unauthorized")

        current()
        actor = ServerActor(None, reviewer.user_id, reviewer.token_id, True)

        async def exchange(payload):
            current()
            result = await owner.request(actor, payload, current)
            current()
            return result

        result = await operation(exchange)
        current()
        return result
    except GatewayAuthorizationError:
        raise LibraryError("unauthorized") from None
    finally:
        if reviewer is not None:
            reviewer.close()
