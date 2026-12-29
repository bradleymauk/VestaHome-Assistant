"""Automatic private schedule handoff on the one existing Assistant executor."""

from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from .domain.connected_scheduling import with_authorizer
from .domain.library import LibraryError
from .domain.publication_content import decode, product
from .domain.scheduling import LIMIT, definition, instant, local_time, zone
from .owned_merge_schedule_records import admit, apply, lookup, resolve


async def request(host, captured, admission, fence):
    access, value = captured.access, captured.request
    rotation = value["op"].startswith("merge_metadata_")
    if rotation:
        value = value | {"op": value["op"].replace("merge_metadata_", "merge_")}
        if getattr(host.library, "connected_rotations", None) is None:
            raise LibraryError("merge_schedule_unavailable")
    scheduler = host.library.connected_schedules
    if scheduler is None:
        raise LibraryError("merge_schedule_unavailable")
    policy = await scheduler.policy(admission)
    settings, quiet, timezone = policy.value, policy.quiet, policy.timezone
    if settings.context[2] != value["collection"]:
        raise LibraryError("connected_policy_changed")
    epoch = scheduler.settings.host.execution_epoch
    targets = scheduler.targets(policy) if value["op"] == "merge_apply" else ()

    def current():
        access.check()
        if (
            host.library.connected_schedules is not scheduler
            or scheduler.bindings() is not policy.roster.binding
            or scheduler.settings.host.closed
            or scheduler.settings.host.paused
            or scheduler.settings.host.execution_epoch != epoch
        ):
            raise LibraryError("connected_policy_changed")

    def commit():
        current()
        fence.claim()
        current()

    store = scheduler.store
    if value["op"] == "merge_schedule_prepare":

        def prepare():
            current()
            state = store.snapshot()
            context = dict(collection=value["collection"], executor=str(uuid4()), zone=timezone)
            if state["state"] == "uninitialized":
                state = store.initialize(connected=context, quiet=quiet, before_commit=commit)
            elif state["state"] == "ready" and "connected" not in state:
                if state["entries"] or state["receipts"]:
                    raise LibraryError("merge_schedule_unavailable")

                def attach(row):
                    row["connected"] = context
                    row["quiet"] = quiet
                    row["generation"] += 1
                    return dict(state="ready", **row)

                state = store._run(attach, write=True, before_commit=commit)
            if (
                state.get("connected", {}).get("collection") != value["collection"]
                or state["connected"]["zone"] != timezone
            ):
                raise LibraryError("merge_schedule_unavailable")
            return state

        state = await host._call(prepare)
        await host._call(current)
        admission()
        return dict(
            collection=value["collection"],
            store_id=state["store_id"],
            generation=str(state["generation"]),
            executor=state["connected"]["executor"],
            time_zone=timezone,
            targets=scheduler.targets(policy),
            entries=[],
        )

    def operation(row):
        current()
        if row.get("connected", {}).get("collection") != value["collection"]:
            raise LibraryError("merge_schedule_unavailable")
        if value["op"] == "merge_resolve":
            return resolve(row, access, value)
        if value["op"] != "merge_apply":
            return lookup(admit(row, access, value, create=False), access, value)

        def create():
            entry = value["entry"]
            if (
                entry["zone"] != timezone
                or entry["store"] != row["store_id"]
                or entry["executor"] != row["connected"]["executor"]
                or row["connected"]["zone"] != timezone
            ):
                raise LibraryError("merge_schedule_context")
            selected = next((row for row in targets if row["id"] == entry["target"]), None)
            if selected is None or selected.get("product", "Flagship") != product(
                decode(entry["message"])
            ):
                raise LibraryError("merge_schedule_target")
            content, source_generation, rotation_savers = entry["message"], None, None
            if rotation:
                from .owned_merge_schedule_rotation import capture

                content, source_generation, rotation_savers = capture(host, access, value)
            draft = definition(
                dict(
                    target_id=entry["target"],
                    local=entry["local"],
                    repeat=entry["repeat"],
                    message=content,
                    options=entry.get("options", {}),
                )
            )
            when = local_time(entry["local"])
            target_zone = zone(timezone)
            due = instant(entry["local"], timezone)
            if (
                due is None
                or when.replace(tzinfo=target_zone, fold=0).utcoffset()
                != when.replace(tzinfo=target_zone, fold=1).utcoffset()
            ):
                raise LibraryError("merge_schedule_time")
            missed = entry["missed"] or due <= datetime.now(UTC)
            state = "missed" if missed else "active"
            if (
                sum((job["state"] in {"missed", "uncertain"}) == missed for job in row["entries"])
                >= LIMIT
            ):
                raise LibraryError("merge_schedule_capacity")
            canonical = str(uuid4())
            if any(job["id"] == canonical for job in row["entries"]):
                raise LibraryError("merge_schedule_identity")
            row["entries"].append(
                dict(
                    id=canonical,
                    revision=1,
                    # Do not expose a local series identity through the shared calendar.
                    series_id=str(uuid4()) if entry.get("missed_snapshot") else canonical,
                    **draft,
                    zone=timezone,
                    state=state,
                    reason="startup_overdue" if missed else "",
                    claim=None,
                    ownership=with_authorizer(
                        dict(
                            group=access.principal.group,
                            creator=access.actor.client,
                            private=True,
                            approval=None,
                        ),
                        access,
                    ),
                )
            )
            if source_generation is not None:
                row["entries"][-1]["source_generation"] = source_generation
                row["entries"][-1]["rotation_savers"] = rotation_savers
            return canonical

        return apply(row, access, value, create)

    write = value["op"] in {"merge_apply", "merge_resolve"}
    result = await host._call(
        partial(store._run, operation, write=write, before_commit=commit if write else None)
    )
    await host._call(current)
    admission()
    return result
