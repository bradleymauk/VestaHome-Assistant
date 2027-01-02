"""Native publication admission for authenticated browser and trusted HA actions."""

from contextlib import nullcontext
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


def capture_native_target(hass, entry_id, entry, coordinator, product, lookup, *, writing=False):
    """Report a retained binding's terminal error, or None while it remains usable."""
    from .board_settings_host import board_visibility_stamp, board_visible

    if entry is None:
        from .note_playground import STORAGE_KEY, TARGET_ID

        # A commit can advance its own revision. A retained read cannot adopt
        # a superseding hide/show, even for a recovered terminal receipt.
        epoch = coordinator.target_presentation_epoch

        def snapshot_error():
            if (
                entry_id != TARGET_ID
                or product != "Note"
                or hass.data.get(STORAGE_KEY) is not coordinator
                or not writing
                and coordinator.target_presentation_epoch != epoch
            ):
                return "board_unavailable"
            return None

        return snapshot_error

    stamp = board_visibility_stamp(hass, entry_id)
    virtual = getattr(coordinator, "virtual", False)

    def error():
        if (
            entry.entry_id != entry_id
            or not is_current_target(lookup, entry, coordinator, product)
            or getattr(coordinator, "virtual", False) != virtual
        ):
            return "board_unavailable"
        if not board_visible(hass, entry_id) or board_visibility_stamp(hass, entry_id) != stamp:
            return "board_visibility_changed"
        return None

    return error


def capture_native_publication_context(hass, *, standalone_only=False, reading=False):
    """Fence a loaded native publication against shutdown and ownership handoff."""
    from .library_host import DATA_KEY

    owner = hass.data.get(DATA_KEY)

    def execution_owner():
        if reading:
            return None
        if standalone_only:
            if (
                shared_execution_required(owner)
                or getattr(owner, "connected_rotations", None) is not None
            ):
                raise LibraryError("connected_policy_required")
            return None
        return publication_execution_owner(owner)

    execution = execution_owner()

    def check():
        if (
            hass.data.get(DATA_KEY) is not owner
            or getattr(owner, "_stop_task", None) is not None
            or not reading
            and getattr(getattr(owner, "service", None), "publications_blocked", False)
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
        publisher=ASSISTANT_ACTOR,
        admission=admission,
        activity_context=CONTEXT.get(),
        rotation_options=transition,
        require_clear_rotation=frame is not None,
    )


async def native_request(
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
    operation,
    options=None,
    quiet_override=False,
    revision=None,
    snapshot=None,
    browser=False,
):
    """Fence Current, original and send once. Only the delivery adapters own journal formats."""
    from .native_publication_original import lookup as original
    from .publication_events import operation as attempt

    writing = message is not None
    owner, execution, current = capture_native_publication_context(
        hass, standalone_only=browser, reading=browser and not writing
    )
    target_error = capture_native_target(
        hass, entry_id, entry, coordinator, product, lookup, writing=writing
    )

    def check_target():
        authorize(execution)
        current()
        if target_error():
            raise LibraryError("target_unavailable")

    check_target()
    if (
        browser
        and entry is not None
        and writing
        and product == "Note"
        and getattr(coordinator, "virtual", False)
    ):
        raise LibraryError("connected_policy_required")
    with attempt(coordinator) if writing else nullcontext():
        if entry is None:
            if operation is None:
                result = await coordinator.snapshot(refresh=check_target)
                result = result | {"name": coordinator.display_name}
            else:
                result = await native_virtual_note_publication(
                    coordinator,
                    actor,
                    operation,
                    check_target,
                    revision=revision,
                    frame=message,
                    transition=options,
                )
        elif not writing:
            result = (
                snapshot(coordinator)
                if operation is None
                else await original(
                    owner.service,
                    operation,
                    actor,
                    entry_id,
                    product,
                    getattr(coordinator, "virtual", False),
                )
            )
        else:
            result = await _deliver(
                owner,
                execution,
                entry_id,
                product,
                coordinator,
                actor,
                operation,
                message,
                options,
                quiet_override,
                check_target,
            )
    check_target()
    return result


async def _deliver(
    owner,
    execution,
    entry_id,
    product,
    coordinator,
    actor,
    operation,
    message,
    options,
    quiet_override,
    check_target,
):
    from .connected_library_authority import ServerActor
    from .native_publication_original import block_unsent, reserve

    virtual = getattr(coordinator, "virtual", False)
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
    service = getattr(owner, "service", None)
    if service is None or not getattr(coordinator, "atomic_schedule_settlement", False):
        raise LibraryError("publication_original_unavailable")
    if virtual and access is None:
        from .library_service import _playground_owner

        access = await service._read(
            lambda: _playground_owner(service._repository, service._history_owner())[1]
        )
    admission()
    original = None
    entered = False

    def dispatch():
        nonlocal entered
        admission()
        entered = True

    # Backup and shutdown must also drain the interval from claim to adapter
    # admission, including settlement of a dispatch that never reached I/O.
    service.begin_publication_history()
    try:
        original = await reserve(
            service,
            operation,
            actor,
            entry_id,
            product,
            virtual,
            message,
            options or {},
            quiet_override,
        )
        admission()
        if original is None:
            return PublicationOutcome.PUBLISHED
        scope = PublicationScope(access, preflight=admission, original=original)
        with publication_scope(ASSISTANT_ACTOR, scope):
            await coordinator.async_publish(message, admission=dispatch, **(options or {}))
        return PublicationOutcome.PUBLISHED
    except BaseException:
        # Once admitted, a provider failure may represent a lost acknowledgement.
        if not entered and not virtual and original is not None:
            await block_unsent(service, original)
        raise
    finally:
        service.end_publication_history()
