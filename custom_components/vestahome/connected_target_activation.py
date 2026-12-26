"""Explicit post-pairing activation, retaining the one HA ledger and executor."""

from functools import partial
from uuid import uuid4

from .connected_library_authority import ServerActor
from .domain.library import LibraryError
from .domain.scheduling import ScheduleError
from .gateway_commit_fence import CommitFence
from .publication_author import ASSISTANT_ACTOR, assistant_group


def shared_quiet(state, timezone):
    """Retain native quiet hours; shared day zero is Sunday."""
    value = state.get("quiet")
    if value is None:
        return None
    return dict(
        enabled=value["enabled"],
        time_zone=timezone,
        days=[
            dict(
                day=day,
                enabled=(period := value["periods"][(day + 6) % 7])["enabled"],
                start_minute=int(period["start"][:2]) * 60 + int(period["start"][3:]),
                end_minute=int(period["end"][:2]) * 60 + int(period["end"][3:]),
            )
            for day in range(7)
        ],
    )


def reconcile(store, collection, timezone, mapping, quiet, commit):
    """Only identities/ownership change. Times, payloads, claims and receipts survive."""
    state = store.snapshot()
    if state["state"] == "uninitialized":
        return store.initialize(
            connected=dict(collection=collection, executor=str(uuid4()), zone=timezone),
            quiet=quiet,
            before_commit=commit,
        )
    if state["state"] != "ready":
        raise ScheduleError("schedules_unavailable")
    if "connected" in state:
        if state["connected"]["collection"] != collection or state["connected"]["zone"] != timezone:
            raise ScheduleError("connected_library_changed")
        return state
    # Retained native receipts have no client actor. Bind them to HA's existing
    # scheduler identity; never attribute them to the newly paired computer.
    actor = ServerActor(None, "ha_scheduler", "ha_scheduler", True).digest.hex()

    def change(row):
        row["connected"] = dict(collection=collection, executor=str(uuid4()), zone=timezone)
        row["quiet"] = quiet
        for entry in row["entries"]:
            entry["target_id"] = mapping.get(entry["target_id"], entry["target_id"])
            entry["ownership"] = dict(
                group=str(assistant_group(collection)),
                creator=ASSISTANT_ACTOR,
                authorized_by=None,
                private=False,
                approval=None,
            )
        for receipt in row["receipts"]:
            receipt["actor"] = actor
        row["generation"] += 1
        return dict(state="ready", **row)

    return store._run(change, write=True, before_commit=commit)


async def activate(host, access, request, admission, fence, register):
    library = host.library
    loader, scheduler = getattr(library, "connected_board_settings", None), library.scheduler
    if loader is None or scheduler is None or scheduler.closed:
        raise LibraryError("publication_target_unavailable")
    async with loader.activation_gate:
        scheduler.activation_pending = True
        scheduler.invalidate()
        try:
            await scheduler.idle.wait()
            admission()
            await host._call(access.check)
            policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
            if policy["collection"] != request["collection"]:
                raise LibraryError("connected_library_changed")
            context = (*loader.context(), policy["collection"])
            async with loader.gate:
                loader.current(admission, context)
                state = await host._call(scheduler.store.snapshot)
                new_handoff = "connected" not in state
                settings = await loader.open(context, admission)
                if settings is None:
                    if state["state"] not in {"ready", "uninitialized"}:
                        raise ScheduleError("schedules_unavailable")
                    initial_fence = CommitFence(lambda: loader.current(admission, context))
                    library.service._gateway_fences.add(initial_fence)
                    try:
                        settings = await loader.initialize(
                            access,
                            context,
                            admission,
                            initial_fence,
                            loader.review(context),
                            register,
                            automatic=True,
                            quiet=shared_quiet(state, scheduler.timezone()),
                        )
                    finally:
                        initial_fence.retire()
                        library.service._gateway_fences.discard(initial_fence)
                value, quiet, timezone = await library.connected_schedules.policy(admission)
                binding = library.board_provisioning.host.current_bindings()
                mapping = {native: portable for portable, native in binding.native.items()}
                virtual = library.connected_schedules._virtual
                if virtual is not None:
                    mapping[virtual.native] = virtual.identity
                    register(lambda: library.connected_schedules.check_virtual(virtual))
                epoch = settings.host.execution_epoch

                def check():
                    # The enclosing request's current() first checks live session
                    # admission, then invokes registered participant checks here.
                    # Calling admission again would recursively invoke this check.
                    loader.check_context(context)
                    if (
                        library.shared_settings is not settings
                        or settings.host.execution_epoch != epoch
                        or library.board_provisioning.host.current_bindings() is not binding
                        or scheduler.closed
                    ):
                        raise LibraryError("publication_target_unavailable")

                register(check)

                def commit():
                    access.check()
                    fence.claim()
                    access.check()

                await host._call(
                    partial(
                        reconcile,
                        scheduler.store,
                        value.context[2],
                        timezone,
                        mapping,
                        quiet,
                        commit,
                    )
                )
                # Activation does not run due jobs; the existing next timer pass
                # treats pre-pairing due times as startup-overdue, never catch-up.
                if new_handoff:
                    scheduler.advance_due_cutoff()
                check()
        finally:
            scheduler.activation_pending = False
            scheduler.wake.set()
