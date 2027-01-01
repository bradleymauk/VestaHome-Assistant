"""One standalone executor; reserve before sending and never replay an uncertain run."""

import asyncio
import logging
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import partial

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_scheduling import QuietHoursConsent, quiet_from_shared
from .domain.library import LibraryError
from .domain.publication_content import decode, product
from .domain.rotations import BoardRotation
from .domain.scheduling import ScheduleError, dispatch_is_quiet
from .errors import DeliveryUncertain, LocalApiError, OperationBusy
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .library_database import LibraryStorageError
from .rotation_run_records import RotationConflict
from .rotation_runtime import TARGET_WORKERS, claim_delivery_work, run_targets
from .rotation_settlement import SettledOccurrence
from .schedule_due import coordinate_due
from .schedule_wire import encode, native_request, public

_LOGGER = logging.getLogger(__name__)
_TICK_STAGE = ContextVar("vestahome_schedule_stage", default="admission")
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


class SchedulePublicationCommit:
    """Bind publication settlement to the already-admitted occurrence."""

    def __init__(
        self,
        store,
        captured,
        clock,
        *,
        deferred=None,
        admission=None,
        rotation_service=None,
        manual=False,
        on_missed=None,
    ):
        self.store, self.captured, self.clock = store, captured, clock
        self.rotation_service = rotation_service
        self.rotation_claim = None
        self.manual = manual
        self.on_missed = on_missed
        self.deferred = deferred
        self._fence = CommitFence(admission) if admission is not None else None

    def admit(self, connection, history_path):
        self.store.demand_history_connection(connection, history_path)

    def settle(self, connection, *, rotation=None):
        outcome = "published"
        if rotation is not None:
            if (
                self.rotation_service is None
                or str(rotation.id) != self.captured["claim"]
                or rotation.last is None
                or rotation.last.slot != 0
            ):
                raise ScheduleError("stale_schedules")
            outcome = rotation.first_outcome.schedule_reason(manual=self.manual)
        return self.store.settle_publication_in_transaction(
            connection, self.captured, self.clock(), deferred=self.deferred, outcome=outcome
        )

    def authorize_commit(self):
        if self._fence is not None:
            try:
                self._fence.claim()
            except ApprovalError:
                raise ScheduleError("blocked") from None

    def retire(self):
        if self._fence is not None:
            self._fence.retire()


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
        owner=None,
    ):
        self.service, self.resolve, self.timezone, self.clock = service, resolve, timezone, clock
        self.epoch = 0
        self.closed = False
        self.running = False
        self.task = None
        self.started_at = clock()
        self.reported_local_storage_failure = False
        self.wake = asyncio.Event()
        self._passes = set()
        self._clock_ticks = set()
        self._reserved = set()
        self._slots = asyncio.Semaphore(TARGET_WORKERS)
        self._scanner = None
        self._scan_busy = set()
        self.shared_settings = shared_settings
        self.prepare_shared_settings = prepare_shared_settings
        self.composing = False
        self.activation_pending = False
        self.idle = asyncio.Event()
        self.idle.set()
        self.start_rotation = start_rotation
        self.target_visible = target_visible
        self.target_visibility_stamp = target_visibility_stamp
        self.owner = owner
        self.rotation_tick = None
        self.pending_claims = set()
        self.native_rotations = None

    async def call(self, method, *args, **kwargs):
        return await self.service._call(partial(method, *args, **kwargs))

    @property
    def store(self):
        return self.service._schedules

    @property
    def connected(self):
        return getattr(self.service, "connected_schedules", None)

    @property
    def direct_execution_allowed(self):
        """A missing shared executor is not permission to deliver locally."""
        from .frontend_targets import shared_execution_required

        return self.connected is None and not shared_execution_required(self.owner)

    async def pause_for_visibility(self, identities, *, board_settings=None, admit=None):
        """Pause native and paired occurrences under the ledger's existing write fence."""
        connected = self.connected
        targets = set(identities)
        proofs = {}
        if connected is not None:
            policy = await connected.policy(lambda: None)
            mapping = policy.roster.retained
            targets.update(mapping[native] for native in identities if native in mapping)
            state = await self.call(self.store.read_active_targets, frozenset(targets))
            for row in state.get("entries", ()):
                authorize_pause = await connected.pause_authorization(row, policy)
                proofs[row["id"]] = (row["revision"], authorize_pause)

        fence = CommitFence(admit) if admit is not None else None

        def check():
            if (
                self.closed
                or self.connected is not connected
                or (connected is not None and connected.bindings() is not policy.roster.binding)
            ):
                raise ScheduleError("target_unavailable")
            if fence is not None:
                try:
                    fence.claim()
                except ApprovalError:
                    raise ScheduleError("unauthorized") from None

        def authorize(state, row):
            proof = proofs.get(row["id"])
            if proof is None or proof[0] != row["revision"]:
                raise ScheduleError("stale_schedules")
            proof[1](state, row)

        try:
            await self.call(
                self.store.pause_targets,
                frozenset(targets),
                authorize=authorize if connected is not None else None,
                before_commit=check,
                board_settings=board_settings,
            )
        finally:
            if fence is not None:
                fence.retire()

    def invalidate(self):
        self.epoch += 1

    def advance_due_cutoff(self):
        """Fence pre-handoff due work without changing the cutoff during retries."""
        self.started_at = max(self.started_at, self.clock())

    def check_execution_epoch(self, epoch):
        if self.closed or self.activation_pending or self.epoch != epoch:
            raise ScheduleError("target_unavailable")

    def start(self, create_task=asyncio.create_task):
        if self.task is None and not self.closed:
            self.task = create_task(self._loop(), name="vestahome-scheduler")

    async def publication_guard(self, identity, *, override=False):
        """Manual Publish uses the same policy and one-request override as schedules."""
        consent = QuietHoursConsent.manual(override)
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
            value = await self.call(self.store.read_snapshot)
            policy = value.get("quiet")
        connected, virtual_binding = self.connected, None
        if connected is not None and shared is not None:
            roster = connected.capture_roster(shared.host.store.context[0])
            candidate = roster.virtual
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
                connected.check_roster(roster)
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
                not consent.permits(scheduled=False)
                and (virtual_binding is not None or not getattr(target, "virtual", False))
                and dispatch_is_quiet(policy, self.clock(), timezone)
            ):
                raise ScheduleError("quiet_hours")

        admit()
        return admit

    async def _loop(self):
        last_failure = None

        async def observe():
            nonlocal last_failure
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
                failure = (_TICK_STAGE.get(), type(error).__name__, code)
                if failure != last_failure:
                    _LOGGER.warning("Schedule tick failed: stage=%s type=%s code=%s", *failure)
                last_failure = failure
            else:
                if completed and last_failure is not None:
                    _LOGGER.info("Schedule tick recovered: previous_stage=%s", last_failure[0])
                    last_failure = None

        while not self.closed:
            # A tick retains its reservations through settlement. The timer must
            # still observe future minutes while an earlier provider is pending.
            self.wake.clear()
            if len(self._clock_ticks) < TARGET_WORKERS:
                task = asyncio.create_task(
                    observe(), name="vestahome-schedule-observation", eager_start=False
                )
                self._clock_ticks.add(task)
                task.add_done_callback(self._clock_ticks.discard)
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=15)
            except TimeoutError:
                pass

    async def _coordinate_due(self, entries, observed, started, admit_pass, host):
        from .frontend_targets import shared_execution_required

        for row in entries:
            if row["state"] == "claimed":
                admit_pass()
                await self.call(self.store.finish, row, "interrupted", self.clock())

        note = getattr(host, "note_playground", None)
        library = getattr(host, "connected_library", None)
        owned = note is not None and shared_execution_required(host)
        rotations = getattr(host, "connected_rotations", None) if owned else None

        def admission():
            admit_pass()
            if note is not None and (
                self.owner is not host
                or host.note_playground is not note
                or host.connected_library is not library
                or shared_execution_required(host) != owned
                or owned
                and getattr(host, "connected_rotations", None) is not rotations
            ):
                raise ScheduleError("target_unavailable")

        async def review(rows):
            if library is None:
                raise ScheduleError("connected_policy_required")
            return await library.schedule_requests.review_virtual_note_execution(rows)

        try:
            slots = await coordinate_due(
                entries,
                observed,
                started=started,
                clock=self.clock,
                admission=admission,
                frame=note,
                review_owned=review if owned else None,
                connected=self.connected,
                frame_rotation=rotations,
            )
            if note is not None:
                self.reported_local_storage_failure = False
            return slots
        except (OSError, ValueError) as error:
            if note is None:
                raise
            admit_pass()
            if not self.reported_local_storage_failure and not (
                isinstance(error, ScheduleError)
                and error.code in ("target_unavailable", "blocked", "late", "busy", "quiet_hours")
            ):
                _LOGGER.warning("Virtual schedule storage is unavailable.")
                self.reported_local_storage_failure = True
            # No local failure may replay a possibly committed frame or release
            # a competing Rotation. Independent devices can still make progress.
            return await coordinate_due(
                [row for row in entries if row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID],
                observed,
                started=started,
                clock=self.clock,
                admission=admit_pass,
            )

    def _blocked(self):
        return (
            self.closed
            or self.composing
            or self.activation_pending
            or self._slots.locked()
            or getattr(self.service, "publications_blocked", False)
        )

    def _begin_pass(self):
        self._passes.add(asyncio.current_task())
        self.running = True
        self.idle.clear()

    async def _dispatch_targets(self, targets, advance):
        # The scanner sees a claimed row as interrupted only if that target
        # had no owner at any point during the read. Release each target as
        # soon as it settles, irrespective of the other targets in its pass.
        ready = [key for key in targets if key not in self._scan_busy]
        pending = set(ready)
        self._reserved.update(pending)
        self._scanner = None
        self._scan_busy.clear()

        async def dispatch(key):
            try:
                async with self._slots:
                    await advance(key)
            finally:
                pending.remove(key)
                self._reserved.remove(key)

        try:
            await run_targets(ready, dispatch)
        finally:
            self._reserved.difference_update(pending)

    async def tick(self):
        if self._blocked() or self._scanner is not None:
            return
        _TICK_STAGE.set("admission")
        epoch, started, connected = self.epoch, self.started_at, self.connected

        def current():
            return (
                not self.closed
                and not self.activation_pending
                and not getattr(self.service, "backup_paused", False)
                and not getattr(self.service, "publications_blocked", False)
                and self.epoch == epoch
                and self.started_at == started
                and self.connected is connected
            )

        def admit_pass():
            if not current():
                raise ScheduleError("target_unavailable")

        if not current():
            return
        self._begin_pass()
        self._scanner = asyncio.current_task()
        self._scan_busy = set(self._reserved)
        try:
            observed = self.clock()
            if connected is not None:
                _TICK_STAGE.set("pending_schedules")
                await connected.reconcile_pending()
            if not current():
                return
            _TICK_STAGE.set("schedule_snapshot")
            value = await self.call(self.store.read_due, observed)
            if not current():
                return
            ready = value["state"] == "ready"
            if ready and ("connected" in value) != (connected is not None):
                # No legacy executor may adopt an HA-owned ledger, including after restore.
                return
            _TICK_STAGE.set("schedule_execution")
            # A virtual frame review may wait for that target's publication gate.
            # Keep its collision set together without holding up other devices.
            by_target = {}
            host = self.owner
            note = getattr(host, "note_playground", None)
            if note is not None:
                by_target[VIRTUAL_NOTE_PLAYBACK_TARGET_ID] = []
            if ready:
                for row in value["entries"]:
                    by_target.setdefault(row["target_id"], []).append(row)

            async def execute_target(key, entries, advance_clock=None):
                if not current():
                    return
                frame_host = host if key == VIRTUAL_NOTE_PLAYBACK_TARGET_ID else None
                if frame_host is not None and (
                    self.owner is not host or getattr(host, "note_playground", None) is not note
                ):
                    return
                groups = await self._coordinate_due(
                    entries, observed, started, admit_pass, frame_host
                )
                if not current():
                    return
                if advance_clock is not None:
                    await advance_clock()
                for group in groups:
                    for entry, decision in group:
                        if not current():
                            return
                        settled = await self.execute(
                            entry, decision=decision, admit_pass=admit_pass
                        )
                        if decision.refusal == "schedule_conflict" and not settled:
                            break

            due = {key: partial(execute_target, key, rows) for key, rows in by_target.items()}
            if self.rotation_tick is not None:
                _TICK_STAGE.set("rotation_tick")
                await self.rotation_tick(due, dispatch=self._dispatch_targets)
            elif self.native_rotations is not None:
                _TICK_STAGE.set("rotation_tick")
                await self.native_rotations.tick(due, dispatch=self._dispatch_targets)
            else:
                await self._dispatch_targets(due, lambda key: due[key]())
            if not current() or not ready:
                return
            return True
        except LibraryError as error:
            # A retired pass may have reached the SQLite worker before invalidation.
            if error.code != "target_unavailable" or current():
                raise
        finally:
            if self._scanner is asyncio.current_task():
                self._scanner = None
                self._scan_busy.clear()
            await self._finish_pass()

    async def execute(
        self,
        entry,
        *,
        request=None,
        authority=None,
        review=None,
        manual_publisher=None,
        decision=None,
        admit_pass=None,
    ):
        epoch, connected = self.epoch, self.connected
        manual = request is not None
        execution = None
        if review is not None:
            if not manual or connected is not review.execution.host:
                raise ScheduleError("connected_policy_required")
            review.check(request)
            execution = review.execution
        elif connected is not None:
            if manual:
                raise ScheduleError("connected_policy_required")
            execution = await connected.execution(entry)
        if connected is not None and execution is None:
            return

        def check_pass():
            self.check_execution_epoch(epoch)
            if self.connected is not connected:
                raise ScheduleError("target_unavailable")
            if admit_pass is not None:
                admit_pass()

        check_pass()
        destination = execution.destination if execution is not None else None
        native = destination.native if destination is not None else entry.get("target_id")
        note_target = destination.note if destination is not None else None
        if (
            request is None
            and native is not None
            and note_target is None
            and not self.target_visible(native)
        ):
            return
        from .activity import SOURCE, emit_target, schedule_misses

        candidate = destination.coordinator if destination is not None else self.resolve(native)
        on_missed = None if manual else schedule_misses(partial(emit_target, candidate))
        deferred = (
            getattr(candidate, "virtual", False)
            and getattr(candidate, "atomic_schedule_settlement", False)
            and entry["message"].get("kind") is None
        )
        authorize = execution.authorize if execution is not None else None
        if review is not None:
            authorize = review.authorize
        claim_fence = CommitFence(check_pass) if admit_pass is not None and not deferred else None

        def claim_admission():
            if execution is not None:
                execution.worker_check()
            if claim_fence is None:
                check_pass()
            else:
                try:
                    claim_fence.claim()
                except ApprovalError:
                    raise ScheduleError("target_unavailable") from None

        async def cancelled_claim(result):
            captured, _ = result
            if captured is not None:
                await self.call(
                    self.store.finish,
                    captured,
                    "blocked" if manual else "target_unavailable",
                    self.clock(),
                    if_claimed=True,
                    on_missed=on_missed,
                )

        try:
            claim = self.call(
                self.store.claim,
                entry["id"],
                entry["revision"],
                manual=request is not None,
                request=request,
                authorize=authorize,
                before_commit=claim_admission,
                review_only=deferred,
            )
            if not deferred:
                captured, quiet = await claim_delivery_work(
                    claim,
                    self.pending_claims,
                    cancelled_claim,
                    retire=claim_fence.retire if claim_fence is not None else None,
                )
            else:
                captured, quiet = await claim
        finally:
            if claim_fence is not None:
                claim_fence.retire()
        if captured is None:
            return
        native = destination.native if destination is not None else captured["target_id"]
        target = candidate
        if execution is not None:
            quiet = execution.policy.quiet
        if manual:
            consent = (
                review.consent if review else QuietHoursConsent.manual(request["override_quiet"])
            )
        else:
            consent = QuietHoursConsent.automatic(captured)
        computer_token, computer_actor = None, None

        async def finish(outcome, *, if_claimed=False):
            if deferred:
                await self.call(
                    self.store.finish_uncommitted_virtual,
                    captured,
                    outcome,
                    self.clock(),
                    request=request,
                    authorize=authorize,
                    before_commit=check_pass if admit_pass is not None else None,
                    on_missed=on_missed,
                )
            else:
                await self.call(
                    self.store.finish,
                    captured,
                    outcome,
                    self.clock(),
                    if_claimed=if_claimed,
                    on_missed=on_missed,
                )

        def computer_authority():
            if computer_token is not None:
                owner = getattr(self.service, "computers", None)
                if owner is None or not owner.allows(computer_token, computer_actor, "scheduling"):
                    raise ScheduleError("target_unavailable")

        def admission():
            if note_target is None and not self.target_visible(native):
                raise ScheduleError("target_unavailable")
            if execution is None and not self.direct_execution_allowed:
                raise ScheduleError("target_unavailable")
            if review is not None:
                review.check(request)
            elif execution is not None:
                execution.check_target()
            if not manual:
                computer_authority()
            if authority is not None:
                try:
                    authority()
                except LibraryError:
                    raise ScheduleError("blocked") from None
            check_pass()
            if execution is None and self.resolve(native) is not target:
                raise ScheduleError("target_unavailable")
            now = self.clock()
            if not manual:
                rechecked = decision.check(
                    captured,
                    quiet,
                    now,
                    check_quiet=execution is not None or not getattr(target, "virtual", False),
                )
                if rechecked is not None:
                    raise ScheduleError(rechecked)
            elif (
                (execution is not None or not getattr(target, "virtual", False))
                and not consent.permits(scheduled=False)
                and dispatch_is_quiet(quiet, now, captured["zone"])
            ):
                raise ScheduleError("quiet_hours")

        if decision is not None and decision.refusal == "schedule_conflict":
            outcome = "schedule_conflict"
            try:
                if target is None or getattr(target, "closed", False):
                    raise ScheduleError("target_unavailable")
                admission()
            except ScheduleError as error:
                outcome = error.code
            await finish(outcome)
            return outcome not in ("blocked", "busy")

        from .publication_events import begin, end

        event_attempt, event_token = begin(target)

        activity_token = SOURCE.set("manual" if manual else "schedule")
        outcome = "delivery_uncertain"
        settlement = None
        rotation_result = None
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

            content = decode(captured["message"])
            rotation = type(content) is BoardRotation
            from .history_installation import HistoryInstallation

            if (
                isinstance(self.service._configured_rotation_history(), HistoryInstallation)
                if rotation
                else getattr(target, "atomic_schedule_settlement", False)
            ):
                settlement = SchedulePublicationCommit(
                    self.store,
                    captured,
                    self.clock,
                    deferred=(request, authorize) if deferred else None,
                    admission=admission if deferred else None,
                    rotation_service=self.service if rotation else None,
                    manual=manual,
                    on_missed=on_missed,
                )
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
            with publication_scope(
                actor if publisher is None else publisher, scope, schedule=settlement
            ):
                if rotation:
                    if not content.sources_eligible:
                        raise ScheduleError("rotation_source")
                    if not content.has_required_occurrences:
                        raise ScheduleError("rotation_minimum")
                    if execution is None and self.native_rotations is not None:
                        rotation_result = await self.native_rotations.start_scheduled(
                            captured,
                            content,
                            admission=admission,
                            scheduled=not manual,
                            authority=computer_authority,
                        )
                    elif self.start_rotation is None:
                        raise ScheduleError("target_unavailable")
                    else:
                        rotation_result = await self.start_rotation(
                            captured,
                            content,
                            admission=admission,
                            scheduled=not manual,
                            execution=execution,
                            consent=consent,
                        )
                    outcome = rotation_result.schedule_reason(manual=manual)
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
                    "busy",
                    "quiet_hours",
                    "blocked",
                    "rotation_empty",
                    "rotation_minimum",
                    "rotation_source",
                )
                else "failed"
            )
            if manual and (
                error.code == "quiet_hours"
                or review is not None
                and error.code == "target_unavailable"
            ):
                outcome = "blocked"
        except OperationBusy:
            outcome = "busy" if not manual else "blocked"
        except DeliveryUncertain:
            outcome = "delivery_uncertain"
        except LocalApiError:
            outcome = "failed"
        except asyncio.CancelledError:
            # Only a provider claim can survive without a joint publication.
            raise
        except Exception:
            outcome = "delivery_uncertain"
        finally:
            if settlement is not None:
                settlement.retire()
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
        if settlement is None:
            await finish(outcome)
        elif (
            outcome != "published"
            and not isinstance(rotation_result, SettledOccurrence)
            and settlement.rotation_claim is None
        ):
            # Never split a joint write after a rollback or lost reply. Only
            # failures before that handoff can finish the occurrence alone.
            await finish(outcome, if_claimed=True)

    @asynccontextmanager
    async def _manual_target(self, key):
        """Exclude the due scanner and concurrent clients for this target alone."""
        # The scanner and manual actions must reserve the same normalized key.
        if self.rotation_tick is not None:
            from uuid import UUID

            key = UUID(key)
        elif self.native_rotations is not None:
            key = self.native_rotations.target_key(key)
        if self._blocked() or key in self._reserved:
            raise ScheduleError("schedule_running")
        self._reserved.add(key)
        if self._scanner is not None:
            self._scan_busy.add(key)
        try:
            async with self._slots:
                yield
        finally:
            self._reserved.remove(key)

    async def manual(self, payload, *, admission=None, publisher=None, target_commit=None):
        result = await self.publish_now(
            native_request(payload, target=target_commit is not None),
            admission=admission,
            publisher=publisher,
            target_commit=target_commit,
        )
        if target_commit is not None:
            return encode(result)
        state, receipt = result
        return encode(
            {
                **public(state),
                "operation_id": receipt["id"],
                "publication_outcome": receipt["outcome"],
            }
        )

    async def publish_now(
        self, request, *, admission=None, review=None, publisher=None, target_commit=None
    ):
        """Return the verified snapshot and exact original from one worker read."""
        if target_commit is not None and (review is not None or not self.direct_execution_allowed):
            raise ScheduleError("connected_policy_required")
        if self.connected is not None and review is None:
            raise ScheduleError("connected_policy_required")
        if review is not None:
            from .publication_author import ASSISTANT_ACTOR

            if self.connected is not review.execution.host:
                raise ScheduleError("connected_policy_required")
            actor = review.execution.access.actor
            request = dict(request, actor=actor.digest.hex())
            publisher = ASSISTANT_ACTOR if actor.controller else actor.client
        if request["op"] != "publish_now" or self._blocked():
            raise ScheduleError("schedule_running")
        self._begin_pass()
        try:
            if target_commit is not None:
                # The target adapter consumes the exact occurrence, Current,
                # History and actor receipt under one SQLite revision fence.
                async with self._manual_target(request["store_id"]):
                    admission()
                    if not self.direct_execution_allowed:
                        raise ScheduleError("connected_policy_required")
                    return await target_commit()
            if review is not None:
                entry = review.entry
            else:
                snapshot = await self.call(self.store.read_snapshot, entry=request["id"])
                entry = next(
                    (row for row in snapshot["entries"] if row["id"] == request["id"]), None
                )
            if entry is None or entry["revision"] != request["revision"]:
                if review is not None:
                    raise ScheduleError("stale_schedules")
                # A native retry of a completed operation can only read the
                # matching original even when the occurrence no longer exists.
                await self.call(
                    self.store.claim,
                    request["id"],
                    request["revision"],
                    manual=True,
                    request=request,
                    review_only=True,
                )
            else:
                async with self._manual_target(entry["target_id"]):
                    await self.execute(
                        entry,
                        request=request,
                        authority=admission,
                        review=review,
                        manual_publisher=publisher,
                    )
            state = await self.call(
                self.store.read_snapshot, entries=True, original=request["request_id"]
            )
            receipt = next(
                (
                    receipt
                    for receipt in state["receipts"]
                    if receipt["id"] == request["request_id"]
                ),
                None,
            )
            if receipt is None:
                raise ScheduleError("stale_schedules")
            return state, receipt
        finally:
            await self._finish_pass()

    async def _finish_pass(self):
        # Handoff may change the executor for every target. Compose only when
        # the final pass exits, and keep its owner through metadata loading.
        owner = asyncio.current_task()
        if self._passes - {owner}:
            self._passes.discard(owner)
            return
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
            self._passes.discard(owner)
            self.idle.set()

    def begin_close(self):
        """Fence dispatch synchronously and capture only already-admitted owners."""
        self.closed = True
        self.invalidate()
        self.wake.set()
        return (
            frozenset(self._passes)
            | self._clock_ticks
            | ({self.task} if self.task is not None else set())
            | self.pending_claims
        )

    async def wait_closed(self, tasks):
        """Drain captured owners without cancelling claims or final receipt writes."""
        if tasks:
            await asyncio.shield(asyncio.gather(*tasks, return_exceptions=True))

    async def close(self):
        tasks = self.begin_close()
        async with asyncio.timeout(60):
            await self.wait_closed(tasks)
