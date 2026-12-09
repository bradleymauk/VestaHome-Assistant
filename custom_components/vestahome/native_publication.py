"""Native publication admission for authenticated browser and trusted HA actions."""

from functools import partial

from .domain.library import LibraryError
from .domain.publication import PublicationOutcome
from .frontend_targets import publication_execution_owner
from .publication_author import ASSISTANT_ACTOR
from .publication_scope import PublicationScope, publication_scope


def is_current_target(lookup, entry, coordinator, product):
    loaded = lookup()
    return (
        loaded is not None
        and loaded[0] is entry
        and loaded[1] is coordinator
        and getattr(coordinator, "product", "Flagship") == product
    )


async def publish_native_frame(
    hass,
    entry_id,
    entry,
    coordinator,
    message,
    *,
    product,
    lookup,
    authorize,
    actor,
    options=None,
    quiet_override=False,
    direct_note_only=False,
):
    from .board_settings_host import board_visible
    from .connected_library_authority import ServerActor
    from .library_host import DATA_KEY

    owner = hass.data.get(DATA_KEY)
    execution = publication_execution_owner(owner)
    virtual = getattr(coordinator, "virtual", False)
    if direct_note_only and (execution is not None or virtual):
        raise LibraryError("connected_policy_required")

    def check_target():
        authorize()
        if (
            hass.data.get(DATA_KEY) is not owner
            or publication_execution_owner(owner) is not execution
        ):
            raise LibraryError("connected_policy_required")
        if not is_current_target(lookup, entry, coordinator, product) or not board_visible(
            hass, entry_id
        ):
            raise LibraryError("target_unavailable")

    check_target()
    policy = None
    scheduler = getattr(owner, "scheduler", None)
    if scheduler is not None and not virtual:
        policy = await scheduler.publication_guard(entry_id, override=quiet_override)

    def admission():
        check_target()
        if policy is not None:
            policy()

    access = None
    if execution is not None:
        access = await owner.connected_library._call(
            partial(
                owner.connected_library.authority.capture, ServerActor(None, actor, actor, True)
            )
        )

    admission()
    with publication_scope(
        ASSISTANT_ACTOR, PublicationScope(access) if access is not None else None
    ):
        await coordinator.async_publish(message, admission=admission, **(options or {}))
        return PublicationOutcome.PUBLISHED
