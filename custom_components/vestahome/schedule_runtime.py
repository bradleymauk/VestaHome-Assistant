"""One standalone executor; reserve before sending and never replay an uncertain run."""

import asyncio
import logging
from datetime import UTC, datetime
from functools import partial

from .domain.connected_scheduling import approved, quiet_from_shared
from .domain.library import LibraryError
from .domain.publication_content import decode, product
from .domain.rotations import BoardRotation
from .domain.scheduling import (
    ScheduleError,
    allocate_due_slot,
    dispatch_miss,
    due_slots,
    instant,
    is_quiet,
)
from .errors import DeliveryUncertain, LocalApiError, OperationBusy
from .library_database import LibraryStorageError
from .rotation_run_records import RotationConflict
from .schedule_wire import NATIVE_SCHEDULE_MAX_BYTES, encode, parse, public

_LOGGER = logging.getLogger(__name__)
_LIBRARY_FAILURE_CODES = frozenset(
    {
        "blocking_library_call",
        "connected_unauthorized",
        "invalid_library_store",
        "library_busy",
        "library_closed",
        "library_not_ready",
        "library_unavailable",
        "unsupported_library_schema",
    }
)


class ScheduleRuntime:
    """Injected clock/target seams let tests run without HA, sockets or real time."""

    def __init__(
        self,
        service,
        resolve,
        timezone,
        *,
        clock=lambda: datetime.now(UTC),
        shared_settings=None,
        prepare_shared_settings=None,
        start_rotation=None,
        target_visible=lambda _identity: True,
        target_visibility_stamp=lambda _identity: None,
        dispatch_additional_target=None,
        direct_note_allowed=lambda: True,
    ):
        self.service, self.resolve, self.timezone, self.clock = service, resolve, timezone, clock
        self.epoch = 0
        self.closed = False
        self.running = False
        self.task = None
        self.startup = True
        self.started_at = clock()
        self.reported_local_storage_failure = False
        self.wake = asyncio.Event()
        self.manual_task = None
        self.shared_settings = shared_settings
        self.prepare_shared_settings = prepare_shared_settings
        self.composing = False
        self.activation_pending = False
        self.idle = asyncio.Event()
        self.idle.set()
        self.start_rotation = start_rotation
        self.target_visible = target_visible
        self.target_visibility_stamp = target_visibility_stamp
        self.dispatch_additional_target = dispatch_additional_target
        self.direct_note_allowed = direct_note_allowed
        self.rotation_tick = None
        self.native_rotations = None
        self._tick_stage = "admission"

    async def call(self, method, *args, **kwargs):
        return await self.service._call(partial(method, *args, **kwargs))

    @property
    def store(self):
        return self.service._schedules

    @property
    def connected(self):
        return getattr(self.service, "connected_schedules", None)

    async def pause_for_visibility(self, identities):
        """Pause native and paired occurrences under the ledger's existing write fence."""
        connected = self.connected
        targets = set(identities)
        proofs = {}
        if connected is not None:
            await connected.policy(lambda: None)
            binding = connected.bindings()
            virtual = connected._virtual
            targets.update(key for key, native in binding.native.items() if native in identities)
            if virtual is not None and virtual.native in identities:
                targets.add(virtual.identity)
            state = await self.call(self.store.snapshot)
            for row in state["entries"]:
                if row["target_id"] in targets and row["state"] == "active":
                    context = await connected.execution(row)
                    if context is None:
                        raise ScheduleError("target_unavailable")
                    proofs[row["id"]] = (row["revision"], context)

        def check():
            if (
                self.closed
                or self.connected is not connected
                or (
                    connected is not None
                    and (connected.bindings() is not binding or connected._virtual is not virtual)
                )
            ):
                raise ScheduleError("target_unavailable")

        def authorize(state, row):
            proof = proofs.get(row["id"])
            if proof is None or proof[0] != row["revision"]:
                raise ScheduleError("stale_schedules")
            proof[1].authorize(state, row)

        await self.call(
            self.store.pause_targets,
            frozenset(targets),
            authorize=authorize if connected is not None else None,
            before_commit=check,
        )

    def invalidate(self):
        self.epoch += 1

    def start(self, create_task=asyncio.create_task):
        if self.task is None and not self.closed:
            self.task = create_task(self._loop(), name="vestahome-scheduler")

    async def publication_guard(self, identity, *, override=False):
        """Manual Publish uses the same policy and one-request override as schedules."""
        if not self.target_visible(identity):
            raise ScheduleError("target_unavailable")
        visibility = self.target_visibility_stamp(identity)
        target, epoch, timezone = self.resolve(identity), self.epoch, self.timezone()

        def settings_owner():
            if self.shared_settings is not None:
                return self.shared_settings()
            return self.connected.settings if self.connected is not None else None

        if settings_owner() is None and self.prepare_shared_settings is not None:
            await self.prepare_shared_settings()
        shared = settings_owner()
        policy_epoch = shared.host.execution_epoch if shared is not None else None
        if shared is not None:
            value = (await shared.host.read(lambda: None)).document()["quiet_hours"]
            policy, timezone = quiet_from_shared(value), value["time_zone"]
        else:
            value = await self.call(self.store.snapshot)
            policy = value.get("quiet")
        connected, virtual_binding = self.connected, None
        if connected is not None and shared is not None:
            connected.refresh_virtual(shared.host.store.context[0])
            candidate = connected._virtual
            if candidate is not None and candidate.native == identity:
                virtual_binding = candidate

        def admit():
            if (
                not self.target_visible(identity)
                or self.target_visibility_stamp(identity) != visibility
            ):
                raise ScheduleError("target_unavailable")
            if virtual_binding is not None:
                if self.connected is not connected:
                    raise ScheduleError("target_unavailable")
                connected.check_virtual(virtual_binding)
            if self.closed or self.resolve(identity) is not target or epoch != self.epoch:
                raise ScheduleError("target_unavailable")
            if (
                settings_owner() is not shared
                or shared is not None
                and (
                    shared.host.closed
                    or shared.host.paused
                    or shared.host.execution_epoch != policy_epoch
                    or self.service.backup_paused
                )
            ):
                raise ScheduleError("target_unavailable")
            if (
                policy is not None
                and not override
                and (virtual_binding is not None or not getattr(target, "virtual", False))
                and is_quiet(policy, self.clock(), timezone)
            ):
                raise ScheduleError("quiet_hours")

        admit()
        return admit

    async def _loop(self):
        last_failure = None
        while not self.closed:
            # Consume the previous wake before ticking. A signal arriving during
            # the tick remains pending; an activation-fenced tick must still
            # suspend here rather than spin on an already-set Event.
            self.wake.clear()
            try:
                completed = await self.tick()
            except Exception as error:
                code = error.code if isinstance(error, ScheduleError) else "unexpected"
                if isinstance(error, (LibraryError, LibraryStorageError)):
                    code = (
                        error.code
                        if type(error.code) is str and error.code in _LIBRARY_FAILURE_CODES
                        else "library_failure"
                    )
                failure = (self._tick_stage, type(error).__name__, code)
                if failure != last_failure:
                    _LOGGER.warning("Schedule tick failed: stage=%s type=%s code=%s", *failure)
                last_failure = failure
            else:
                if completed and last_failure is not None:
                    _LOGGER.info("Schedule tick recovered: previous_stage=%s", last_failure[0])
                    last_failure = None
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=15)
            except TimeoutError:
                pass

    async def _dispatch_local_target(self):
        # A local storage failure must not stop unrelated device schedules.
        try:
            await self.dispatch_additional_target(self.clock(), started=self.started_at)
            self.reported_local_storage_failure = False
        except OSError, ValueError:
            if not self.reported_local_storage_failure:
                _LOGGER.warning("Virtual schedule storage is unavailable.")
                self.reported_local_storage_failure = True

    async def tick(self):
        self._tick_stage = "admission"
        if self.closed or self.running or self.composing or self.activation_pending:
            return
        self.running = True
        self.idle.clear()
        self.manual_task = asyncio.current_task()
        try:
            if self.dispatch_additional_target is not None:
                self._tick_stage = "additional_target"
                await self._dispatch_local_target()
            if self.rotation_tick is not None:
                self._tick_stage = "rotation_tick"
                await self.rotation_tick()
            elif self.native_rotations is not None:
                self._tick_stage = "rotation_tick"
                await self.native_rotations.tick()
            if self.connected is not None:
                self._tick_stage = "rotation_sources"
                await self.connected.reconcile_rotation_sources()
            self._tick_stage = "schedule_snapshot"
            value = await self.call(self.store.snapshot)
            if value["state"] != "ready":
                self.startup = False
                return
            if ("connected" in value) != (self.connected is not None):
                # No legacy executor may adopt an HA-owned ledger, including after restore.
                self.startup = False
                return
            startup = self.startup
            self._tick_stage = "schedule_execution"
            for entry in value["entries"]:
                if self.closed:
                    return
                if entry["state"] == "claimed":
                    await self.call(self.store.finish, entry, "interrupted", self.clock())
            due_groups = due_slots(value["entries"], self.clock(), lambda entry: entry["target_id"])
            for (_, due), group in due_groups.items():
                if self.closed:
                    return
                ordered, admits_winner = allocate_due_slot(
                    group, due, self.clock(), startup=startup
                )
                if len(group) > 1 and admits_winner:
                    winner, *losers = ordered
                    # Persist the losing occurrences before the winner can publish.
                    for loser in losers:
                        if not await self.execute(loser, collision=True):
                            break
                    else:
                        await self.execute(winner)
                else:
                    for entry in group:
                        await self.execute(entry, startup=startup)
            self.startup = False
            return True
        finally:
            await self._finish_pass()

    async def execute(
        self,
        entry,
        *,
        startup=False,
        request=None,
        authority=None,
        manual_access=None,
        manual_publisher=None,
        collision=False,
    ):
        epoch = self.epoch
        execution = (
            await self.connected.execution(entry, access=manual_access)
            if self.connected is not None
            else None
        )
        if self.connected is not None and execution is None:
            return
        native = execution.native if execution is not None else entry.get("target_id")
        note_target = getattr(execution, "note_target", None)
        if (
            request is None
            and native is not None
            and note_target is None
            and not self.target_visible(native)
        ):
            return
        captured, quiet = await self.call(
            self.store.claim,
            entry["id"],
            entry["revision"],
            manual=request is not None,
            request=request,
            **(
                {"authorize": execution.authorize, "before_commit": execution.worker_check}
                if execution is not None
                else {}
            ),
        )
        if captured is None:
            return
        native = execution.native if execution is not None else captured["target_id"]
        target = note_target.owner if note_target is not None else self.resolve(native)
        if execution is not None:
            quiet = execution.quiet
        manual = request is not None
        computer_token, computer_actor = None, None

        def computer_authority():
            if computer_token is not None:
                owner = getattr(self.service, "computers", None)
                if owner is None or not owner.allows(computer_token, computer_actor, "scheduling"):
                    raise ScheduleError("target_unavailable")

        def admission():
            if note_target is None and not self.target_visible(native):
                raise ScheduleError("target_unavailable")
            if (
                execution is None
                and getattr(target, "product", "Flagship") == "Note"
                and not self.direct_note_allowed()
            ):
                raise ScheduleError("target_unavailable")
            if execution is not None:
                execution.check_target()
            if not manual:
                computer_authority()
            if authority is not None:
                authority()
            if (
                self.closed
                or epoch != self.epoch
                or (note_target is None and self.resolve(native) is not target)
            ):
                raise ScheduleError("target_unavailable")
            due, now = instant(captured["local"], captured["zone"]), self.clock()
            if not manual and (reason := dispatch_miss(due, now, startup=startup)) is not None:
                raise ScheduleError(reason)
            if (
                (execution is not None or not getattr(target, "virtual", False))
                and (
                    is_quiet(quiet, now, captured["zone"])
                    or not manual
                    and is_quiet(quiet, due, captured["zone"])
                )
                and not (manual and request["override_quiet"])
                and not (execution is not None and approved(captured))
            ):
                raise ScheduleError("quiet_hours")

        if collision:
            outcome = "schedule_conflict"
            try:
                if target is None or getattr(target, "closed", False):
                    raise ScheduleError("target_unavailable")
                admission()
            except ScheduleError as error:
                outcome = error.code
            await self.call(self.store.finish, captured, outcome, self.clock())
            return True

        from .publication_events import begin, end

        event_attempt, event_token = begin(target)
        from .activity import SOURCE, emit_target

        activity_token = SOURCE.set("manual" if manual else "schedule")
        outcome = "delivery_uncertain"
        try:
            if target is None or getattr(target, "closed", False):
                raise ScheduleError("target_unavailable")
            admission()
            audit = getattr(self.service, "attribution_store", None)
            actor = (
                await self.call(
                    audit.resolve, self.store.store_id, "schedule_creator", captured["id"]
                )
                if audit is not None
                else None
            )
            if actor is None and getattr(self.service, "legacy_profiles", None) is not None:
                actor = await self.call(self.service.legacy_profiles.schedule_actor, captured["id"])
            if audit is not None and execution is None:
                computer_token = await self.call(
                    audit.resolve, self.store.store_id, "schedule_computer", captured["id"]
                )
                computer_actor = actor
            if execution is not None and actor is None:
                from .publication_author import schedule_creator_actor

                actor = schedule_creator_actor(captured)
            publisher = manual_publisher if manual else None
            from .publication_scope import PublicationScope, publication_scope

            scope = (
                PublicationScope(
                    execution.access,
                    scheduled=not manual,
                    preflight=admission,
                    saver=tuple(captured["board_saver"]) if "board_saver" in captured else None,
                )
                if execution is not None
                else None
            )
            with publication_scope(actor if publisher is None else publisher, scope):
                content = decode(captured["message"])
                if type(content) is BoardRotation:
                    if not content.sources_eligible:
                        raise ScheduleError("rotation_source")
                    if not content.has_required_occurrences:
                        raise ScheduleError("rotation_minimum")
                    if execution is None and self.native_rotations is not None:
                        await self.native_rotations.start_scheduled(
                            captured,
                            content,
                            admission=admission,
                            scheduled=not manual,
                            authority=computer_authority,
                        )
                    elif self.start_rotation is None:
                        raise ScheduleError("target_unavailable")
                    else:
                        await self.start_rotation(
                            captured,
                            content,
                            admission=admission,
                            scheduled=not manual,
                            execution=execution,
                        )
                else:
                    if product(content) != getattr(target, "product", "Flagship"):
                        raise ScheduleError("target_unavailable")
                    await target.async_publish(content, admission=admission, **captured["options"])
            outcome = "published"
        except RotationConflict:
            outcome = "blocked" if manual else "rotation_conflict"
        except ScheduleError as error:
            outcome = (
                error.code
                if error.code
                in (
                    "target_unavailable",
                    "invalid_local_time",
                    "startup_overdue",
                    "late",
                    "quiet_hours",
                    "blocked",
                    "rotation_empty",
                    "rotation_minimum",
                    "rotation_source",
                )
                else "failed"
            )
            if manual and error.code == "quiet_hours":
                outcome = "blocked"
        except OperationBusy:
            outcome = "busy" if not manual else "blocked"
        except DeliveryUncertain:
            outcome = "delivery_uncertain"
        except LocalApiError:
            outcome = "failed"
        except asyncio.CancelledError:
            # A persisted claim survives until shutdown drain/restart marks it uncertain.
            raise
        except Exception:
            outcome = "delivery_uncertain"
        finally:
            if outcome in {
                "blocked",
                "quiet_hours",
                "busy",
                "rotation_conflict",
                "rotation_empty",
                "rotation_minimum",
                "rotation_source",
                "target_unavailable",
            }:
                event_attempt.settle("publish_blocked")
            end(event_token)
            SOURCE.reset(activity_token)
        await self.call(self.store.finish, captured, outcome, self.clock())
        if not manual and outcome in {
            "quiet_hours",
            "late",
            "startup_overdue",
            "invalid_local_time",
            "target_unavailable",
            "busy",
            "blocked",
            "rotation_conflict",
            "rotation_empty",
            "rotation_minimum",
            "rotation_source",
        }:
            emit_target(target, "schedule_skipped", source="schedule", reason=outcome)

    async def manual(self, payload, *, admission=None, connected_access=None, publisher=None):
        if self.connected is not None and connected_access is None:
            raise ScheduleError("connected_policy_required")
        request = parse(payload, maximum_bytes=NATIVE_SCHEDULE_MAX_BYTES)
        if connected_access is not None:
            from .publication_author import ASSISTANT_ACTOR

            if self.connected is None:
                raise ScheduleError("connected_policy_required")
            actor = connected_access.actor
            request["actor"] = actor.digest.hex()
            publisher = ASSISTANT_ACTOR if actor.controller else actor.client
        if (
            request["op"] != "publish_now"
            or self.closed
            or self.running
            or self.composing
            or self.activation_pending
        ):
            raise ScheduleError("schedule_running")
        self.running = True
        self.idle.clear()
        self.manual_task = asyncio.current_task()
        try:
            entry = {"id": request["id"], "revision": request["revision"]}
            if connected_access is not None:
                snapshot = await self.call(self.store.snapshot)
                entry = next(
                    (row for row in snapshot["entries"] if row["id"] == request["id"]), None
                )
                if entry is None or entry["revision"] != request["revision"]:
                    raise ScheduleError("stale_schedules")
            await self.execute(
                entry,
                request=request,
                authority=admission,
                manual_access=connected_access,
                manual_publisher=publisher,
            )
            state = await self.call(self.store.snapshot)
            receipt = next(
                receipt for receipt in state["receipts"] if receipt["id"] == request["request_id"]
            )
            return encode(
                {
                    **public(state),
                    "operation_id": request["request_id"],
                    "publication_outcome": receipt["outcome"],
                }
            )
        finally:
            await self._finish_pass()

    async def _finish_pass(self):
        # Keep the initiating task retained through asynchronous metadata loading.
        # Closing can drain it; another clock/manual pass cannot overwrite it.
        self.running = False
        self.composing = True
        try:
            if (
                not self.closed
                and self.connected is None
                and not self.activation_pending
                and self.prepare_shared_settings is not None
            ):
                await self.prepare_shared_settings()
        finally:
            self.composing = False
            self.manual_task = None
            self.idle.set()

    def begin_close(self):
        """Fence dispatch synchronously and capture only already-admitted owners."""
        self.closed = True
        self.invalidate()
        self.wake.set()
        return frozenset(task for task in (self.task, self.manual_task) if task is not None)

    async def wait_closed(self, tasks):
        """Drain captured owners without cancelling claims or final receipt writes."""
        if tasks:
            await asyncio.shield(asyncio.gather(*tasks, return_exceptions=True))

    async def close(self):
        tasks = self.begin_close()
        async with asyncio.timeout(60):
            await self.wait_closed(tasks)
