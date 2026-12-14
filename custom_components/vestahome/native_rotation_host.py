"""Direct HA publication and scheduling through the durable Rotation runtime."""

from dataclasses import replace
from functools import partial
from hashlib import sha256
from uuid import NAMESPACE_URL, UUID, uuid5

from .activity import emit_target
from .attribution_store import PUBLICATION_ACTOR
from .connected_library_repository import is_connected_repository
from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage
from .domain.rotation_execution import RunError, RunRecord, RunStatus, SlotOutcome
from .domain.rotation_sources import CAPTURED_BOARD_SOURCE_ID, is_blank_source
from .domain.scheduling import ScheduleError
from .errors import DeliveryUncertain
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .library_installation import InstallationRepository
from .publication_author import assistant_group
from .rotation_run_records import RotationConflict, RotationRuns
from .rotation_runtime import RotationRuntime, finish_rotation_work
from .rotation_slot_publication import coordinator_send, publish_slot


def native_rotation_actor(user_id):
    if type(user_id) is not str or not user_id:
        raise ScheduleError("blocked")
    return "ha_rotation_" + sha256(user_id.encode()).hexdigest()


def validate_native_rotation(definition):
    if any(
        entry.board_id != CAPTURED_BOARD_SOURCE_ID and not is_blank_source(entry.board_id)
        for entry in definition.entries
    ):
        raise ScheduleError("rotation_source")


class NativeRotationHost:
    def __init__(self, scheduler, *, monotonic_ticks=None):
        self.scheduler = scheduler
        self.bindings = {}
        self.initial_admission = {}
        self.starting = {}
        self.stopping = set()
        self.store = RotationRuns(
            self.transaction,
            self.available,
            interrupt_group=self.group,
            maintenance_transaction=self._maintenance_transaction,
        )
        self.runtime = RotationRuntime(
            self.store,
            scheduler.call,
            self.publish,
            self.authorize,
            activity=self.activity,
            recovered=self.refresh_recovered_current,
            **({"monotonic_ticks": monotonic_ticks} if monotonic_ticks is not None else {}),
        )

    def transaction(self, operation, *, write, before_commit=None):
        def admit():
            if self.scheduler.connected is not None or not self.scheduler.direct_note_allowed():
                raise ScheduleError("connected_policy_required")

        return self._rotation_transaction(operation, write, admit, before_commit)

    def _maintenance_transaction(self, operation, *, write):
        # Exact receipt reads and settlement must finish after authority retires.
        # The public commands still fence access before and after worker reads.
        return self._rotation_transaction(operation, write, lambda: None, None)

    def _rotation_transaction(self, operation, write, admission, before_commit):
        repository = self.scheduler.service._repository
        if type(repository) is InstallationRepository:
            repository = repository.repository
        if not is_connected_repository(repository):
            raise ScheduleError("connected_policy_required")

        return repository._native_rotation_transaction(
            lambda catalog: operation(catalog.records),
            write=write,
            admission=admission,
            before_commit=before_commit,
        )

    def activity(self, run, status):
        binding = self.bindings.get(run.id)
        if binding is not None:
            emit_target(binding[1], "rotation_" + status, source="rotation")

    async def refresh_recovered_current(self, run):
        binding = self.bindings.get(run.id)
        if binding is not None and getattr(binding[1], "virtual", False):
            self.check(*binding)
            await binding[1].async_request_refresh()

    @staticmethod
    def available(_records, run):
        # The native administrator supplied detached snapshots, with no claims
        # on connected Library items or peer-private sources.
        return {entry.board_id for entry in run.definition.entries}

    @staticmethod
    def target_key(identity):
        return uuid5(NAMESPACE_URL, "urn:vestahome:native-rotation:" + identity)

    def group(self):
        return assistant_group(f"native-rotation:{self.scheduler.service._startup_collection}")

    def check(self, identity, target, stamp, authority):
        scheduler = self.scheduler
        if (
            scheduler.closed
            or scheduler.connected is not None
            or not scheduler.direct_note_allowed()
            or getattr(scheduler.service, "backup_paused", False)
            or target is None
            or getattr(target, "closed", False)
            or getattr(target, "virtual", False)
            or getattr(target, "product", None) not in ("Flagship", "Note")
            or scheduler.resolve(identity) is not target
            or not scheduler.target_visible(identity)
            or scheduler.target_visibility_stamp(identity) != stamp
        ):
            raise ScheduleError("target_unavailable")
        authority()

    async def start_scheduled(self, captured, definition, *, admission, scheduled, authority):
        result = await self._start(
            captured["target_id"],
            captured["claim"],
            definition,
            PUBLICATION_ACTOR.get(),
            admission=admission,
            scheduled=scheduled,
            authority=authority,
        )
        if result.status == RunStatus.UNCERTAIN:
            raise DeliveryUncertain()
        if result.status == RunStatus.BLOCKED:
            raise RotationConflict(result.id)
        if result.status == RunStatus.INTERRUPTED:
            raise ScheduleError("rotation_minimum")
        return result.last is not None and result.last.outcome == SlotOutcome.PUBLISHED

    async def start_now(
        self, identity, operation, definition, actor, admission, authority, *, confirmed
    ):
        validate_native_rotation(definition)
        if not definition.can_admit:
            raise ScheduleError("rotation_minimum")
        # Serialize the exact operation separately from the runtime's target gate.
        # A second request cannot replace the first operation's admission callbacks.
        operation_gate = self._operation_gate(operation)
        cancelled = False

        def retire():
            nonlocal cancelled
            cancelled = True

        def admitted():
            if cancelled:
                raise ScheduleError("blocked")
            admission()

        async with self.runtime.gate(operation_gate):
            self.starting[operation] = identity, actor
            try:
                original = await self._original(
                    identity, operation, actor, admission, definition=definition
                )
                if original is not None:
                    return original
                return await finish_rotation_work(
                    self._start_now(
                        identity,
                        operation,
                        definition,
                        actor,
                        admitted,
                        authority,
                        confirmed=confirmed,
                    ),
                    name="VestaHome native Rotation start",
                    retire=retire,
                )
            finally:
                self.starting.pop(operation, None)

    async def _start_now(
        self, identity, operation, definition, actor, admission, authority, *, confirmed
    ):
        quiet = await self.scheduler.publication_guard(identity, override=confirmed)

        def first_slot():
            admission()
            quiet()

        first_slot()
        run = await self._start(
            identity,
            operation,
            definition,
            actor,
            admission=first_slot,
            scheduled=False,
            authority=authority,
        )
        return self._outcome(run)

    @staticmethod
    def _operation_gate(operation):
        return uuid5(NAMESPACE_URL, "urn:vestahome:native-rotation-operation:" + operation)

    async def original(self, identity, operation, actor, admission):
        return await self._read_settled_run(identity, operation, actor, admission)

    async def _read_settled_run(self, identity, operation, actor, admission):
        _, check = self._stop_scope(identity, admission)

        def require_settled():
            check()
            if (pending := self.starting.get(operation)) is not None:
                if pending[0] != identity or actor is not None and pending[1] != actor:
                    raise ScheduleError("connected_unauthorized")
                raise ScheduleError("publication_in_progress")
            if (identity, operation) in self.stopping:
                raise ScheduleError("publication_in_progress")

        require_settled()
        async with self.runtime.gate(self._operation_gate(operation)):
            require_settled()
            result = await self._original(identity, operation, actor, admission)
            require_settled()
            return result

    async def _original(self, identity, operation, actor, admission, *, definition=None):
        scheduler = self.scheduler
        target = scheduler.resolve(identity)
        binding = identity, target, scheduler.target_visibility_stamp(identity), admission
        self.check(*binding)
        await self.runtime.initialize()
        original, archived = await scheduler.call(self.store.original_evidence, UUID(operation))
        self.check(*binding)
        if archived is not None:
            key, target_key, group, publisher, _revision, status, _digest = archived
            if (
                target_key != str(self.target_key(identity))
                or group != str(self.group())
                or (actor is not None and publisher != actor)
            ):
                raise ScheduleError("connected_unauthorized")
            if definition is not None:
                raise ScheduleError("publication_original_required")
            return {"operation": key, "state": status}
        if original is None:
            return None
        if (
            original.target != self.target_key(identity)
            or original.group != self.group()
            or actor is not None
            and original.publisher != actor
        ):
            raise ScheduleError("connected_unauthorized")
        if definition is not None and original.definition != definition:
            raise ScheduleError("stale_schedules")
        return self._outcome(original)

    @staticmethod
    def _outcome(run):
        return {"operation": str(run.id), "state": run.status.value}

    async def _start(
        self, identity, operation, definition, actor, *, admission, scheduled, authority
    ):
        validate_native_rotation(definition)
        scheduler = self.scheduler
        target, stamp = scheduler.resolve(identity), scheduler.target_visibility_stamp(identity)
        self.check(identity, target, stamp, authority)
        if definition.product != target.product:
            raise ScheduleError("target_unavailable")
        run = RunRecord(
            UUID(operation),
            self.target_key(identity),
            actor,
            self.group(),
            "rotation",
            definition,
            scheduler.clock(),
        )
        original = await scheduler.call(self.store.original, run.id)
        if original is not None:
            run = replace(run, started_utc=original.started_utc)
        self.bindings[run.id] = (identity, target, stamp, authority)
        self.initial_admission[run.id] = admission
        try:
            result = await self.runtime.start(run, admission=admission, scheduled=scheduled)
        except RotationConflict:
            raise
        except RunError:
            if await scheduler.call(self.store.active_status, run.target) == RunStatus.UNCERTAIN:
                raise RotationConflict(run.id) from None
            raise ScheduleError("target_unavailable") from None
        finally:
            self.initial_admission.pop(run.id, None)
            self.prune()
        return result

    async def authorize(self, run):
        binding = self.bindings.get(run.id)
        if binding is None:
            return False
        try:
            self.check(*binding)
        except LibraryError:
            return False
        return True

    async def publish(self, run, slot):
        binding = self.bindings[run.id]
        native, coordinator = binding[:2]
        return await publish_slot(
            self.scheduler.service,
            run,
            slot,
            native,
            coordinator_send(coordinator),
            check=partial(self.check, *binding),
            first_admission=self.initial_admission.get(run.id),
            later_admission=partial(self.scheduler.publication_guard, native),
            virtual=getattr(coordinator, "virtual", False),
        )

    async def tick(self):
        if self.runtime.clocks:
            try:
                await self.runtime.tick()
            finally:
                self.prune()

    async def active(self, identity, admission):
        target_id, check = self._stop_scope(identity, admission)
        await self.runtime.initialize()
        run = await self.scheduler.call(self.store.active, target_id)
        check()
        if run is None or run.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
            return None
        if run.group != self.group():
            raise ScheduleError("connected_unauthorized")
        return dict(self._outcome(run), revision=run.revision)

    def _stop_scope(self, identity, admission):
        target = self.scheduler.resolve(identity)
        stamp = self.scheduler.target_visibility_stamp(identity)

        def check():
            self.check(identity, target, stamp, admission)

        check()
        return self.target_key(identity), check

    async def read_stop_run_outcome(self, identity, operation, admission):
        return await self._read_settled_run(identity, operation, None, admission)

    async def stop(self, identity, admission, *, operation=None, revision=None):
        target, check = self._stop_scope(identity, admission)
        key = None if operation is None else (identity, operation)
        if key is not None:
            if key in self.stopping:
                raise ScheduleError("publication_in_progress")
            self.stopping.add(key)
        try:
            if operation is None:
                return await self._stop(target, check, operation, revision)
            async with self.runtime.gate(self._operation_gate(operation)):
                return await self._stop(target, check, operation, revision)
        finally:
            if key is not None:
                self.stopping.discard(key)

    async def _stop(self, target, check, operation, revision):
        def review(run):
            if operation is not None and (
                run is None or str(run.id) != operation or run.revision != revision
            ):
                raise ScheduleError("rotation_original_changed")
            if (
                run is not None
                and run.status in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}
                and run.group != self.group()
            ):
                raise ScheduleError("connected_unauthorized")

        fence = CommitFence(check)

        def claim():
            try:
                fence.claim()
            except ApprovalError:
                raise ScheduleError("blocked") from None

        async def end(run):
            store = RotationRuns(partial(self.transaction, before_commit=claim), self.available)
            return await self.scheduler.call(store.end, run.id, RunStatus.INTERRUPTED)

        try:
            stopped = await self.runtime.stop_active(
                target, check, review, end, retire=fence.retire
            )
            return self._outcome(stopped) if stopped is not None else None
        finally:
            fence.retire()
            self.prune()

    async def review(self, identity, authority, *, original=None, revision=None, frame=None):
        scheduler = self.scheduler
        target = scheduler.resolve(identity)
        binding = identity, target, scheduler.target_visibility_stamp(identity), authority
        self.check(*binding)
        await self.runtime.initialize()
        run = await scheduler.call(self.store.active, self.target_key(identity))
        self.check(*binding)
        if (
            original is not None
            and run is not None
            and str(run.id) == original
            and run.revision == revision + 1
            and run.status == RunStatus.ACKNOWLEDGED
        ):
            return None
        if run is None or run.status != RunStatus.UNCERTAIN:
            if original is None:
                return None
            raise ScheduleError("stale_schedules")
        if original is not None and (str(run.id) != original or run.revision != revision):
            raise ScheduleError("stale_schedules")
        if run.definition.product != target.product:
            raise ScheduleError("target_unavailable")
        if original is not None:
            frame_type = NoteMessage if target.product == "Note" else LogicalMessage
            try:
                frame = frame_type.from_data(frame).to_data()
            except TypeError, ValueError:
                raise ScheduleError("invalid_schedule_request") from None
        await target.async_request_refresh()
        observed = target.data

        def check():
            self.check(*binding)
            if not target.last_update_success or target.data != observed:
                raise ScheduleError("target_unavailable")
            if original is not None and observed.to_data() != frame:
                raise ScheduleError("stale_schedules")

        check()
        if original is not None:
            await self.runtime.acknowledge(run, run.group, admission=check)
            return None
        if await scheduler.call(self.store.active, run.target) != run:
            raise ScheduleError("stale_schedules")
        check()
        return {"operation": str(run.id), "revision": run.revision, "frame": observed.to_data()}

    async def publish_single(self, identity, target, send, *, admission=None):
        stamp = self.scheduler.target_visibility_stamp(identity)

        async def preflight():
            self.check(identity, target, stamp, admission or (lambda: None))

        return await self.runtime.publish_single(
            self.target_key(identity),
            self.group(),
            send,
            preflight=preflight,
        )

    def prune(self):
        active = {value[0] for value in self.runtime.clocks.values()}
        for identity in tuple(self.bindings):
            if identity not in active:
                self.bindings.pop(identity, None)
