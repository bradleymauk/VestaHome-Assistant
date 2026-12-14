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

    async def run(owner, actor, current):
        async def exchange(payload):
            current()
            result = await owner.request(actor, payload, current)
            current()
            return result

        return await operation(exchange)

    return await with_actor(hass, connection, library, lease, run, bind=bind)


async def with_actor(hass, connection, library, lease, operation, *, bind=None):
    """Retain the same authenticated reviewer through admission and response."""
    if bind is None:
        from .gateway_ha import async_bind_reviewer

        bind = async_bind_reviewer

    owner = getattr(library, "connected_library", None)

    def is_current(candidate):
        return (
            candidate is library
            and hass.data.get(DATA_KEY) is library
            and hass.is_stopping is False
            and lease.active
            and owner is not None
            and library.connected_library is owner
        )

    reviewer = None
    try:
        reviewer = await bind(hass, connection, library, is_current)

        def current():
            reviewer.check_owner(library)
            if not is_current(library) or owner is None or library.connected_library is not owner:
                raise LibraryError("connected_unauthorized")

        current()
        actor = ServerActor(None, reviewer.user_id, reviewer.token_id, True)

        result = await operation(owner, actor, current)
        current()
        return result
    except GatewayAuthorizationError:
        raise LibraryError("unauthorized") from None
    finally:
        if reviewer is not None:
            reviewer.close()
