"""Native publication admission for authenticated browser and trusted HA actions."""

from functools import partial

from .domain.library import LibraryError
from .domain.publication import PublicationOutcome
from .frontend_targets import publication_execution_owner, shared_execution_required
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


def capture_native_publication_context(hass, *, standalone_only=False):
    """Fence a loaded native publication against shutdown and ownership handoff."""
    from .library_host import DATA_KEY

    owner = hass.data.get(DATA_KEY)

    def execution_owner():
        if standalone_only:
            if shared_execution_required(owner):
                raise LibraryError("connected_policy_required")
            return None
        return publication_execution_owner(owner)

    execution = execution_owner()

    def check():
        if (
            hass.data.get(DATA_KEY) is not owner
            or getattr(owner, "_stop_task", None) is not None
            or getattr(getattr(owner, "service", None), "backup_paused", False)
            or execution_owner() is not execution
        ):
            raise LibraryError("connected_policy_required")

    check()
    return owner, execution, check


async def native_virtual_note_publication(
    owner, user_id, operation, admission, *, revision=None, frame=None, transition=None
):
    """Project an HA-admin virtual delivery or original onto the shared Note store."""
    import hashlib

    from .activity import CONTEXT

    async def check():
        admission()

    actor = hashlib.sha256(f"ha-browser-note:{user_id}".encode()).hexdigest()
    return await owner.publication(
        {
            "op": "publish_original" if frame is None else "publish_execute",
            "operation": operation,
            "collection": "287cd023-7560-481b-944d-a3288a4ade46",
            "revision": revision,
            "frame": frame,
        },
        actor,
        check,
        publisher=user_id,
        admission=admission,
        activity_context=CONTEXT.get(),
        rotation_options=transition,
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

    owner, execution, current = capture_native_publication_context(hass)
    virtual = getattr(coordinator, "virtual", False)
    if direct_note_only and (execution is not None or virtual):
        raise LibraryError("connected_policy_required")

    def check_target():
        authorize()
        current()
        if not is_current_target(lookup, entry, coordinator, product) or not board_visible(
            hass, entry_id
        ):
            raise LibraryError("target_unavailable")

    check_target()
    policy = None
    scheduler = getattr(owner, "scheduler", None)
    if scheduler is not None:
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
