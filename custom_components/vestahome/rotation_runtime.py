"""Target-scoped execution owner; borrowed worker/store/provider boundaries.

Claims precede I/O. Unknown delivery is retained, never retried. There is no
constructor I/O, autonomous restart replay, HA import or default data path.
"""

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from functools import partial

from .domain.rotation_execution import RunError, RunStatus, SlotOutcome
from .publication_scope import SCHEDULE_PUBLICATION_COMMIT, drain_publication_task
from .rotation_run_records import RotationConflict, RotationReplacement
from .rotation_settlement import capture
from .target_gate import TargetGate

_LOGGER = logging.getLogger(__name__)
TARGET_WORKERS = 8


async def run_targets(targets, advance):
    """Drain independently in a bounded pool. Each target has exactly one owner."""
    pending = iter(targets)
    failures = []

    async def worker():
        for target in pending:
            try:
                await advance(target)
            except Exception as error:
                failures.append(error)

    results = await asyncio.gather(
        *(worker() for _ in range(min(TARGET_WORKERS, len(targets)))), return_exceptions=True
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    if failures:
        raise failures[0]


class RotationSourceUnavailable(RunError):
    """Trusted adapter preflight only; never report this after provider admission."""


class RotationSlotBlocked(RunError):
    """The target refused admission before any send."""


async def finish_rotation_work(worker, *, name, retire=None, retain=None):
    """Retain the operation gate until its worker settles after caller cancellation."""
    task = asyncio.create_task(worker, name=name, eager_start=False)
    if retain is not None:
        retain(task)
    return await drain_publication_task(task, retire=retire)


async def claim_delivery_work(worker, retained, on_cancelled, *, retire=None):
    """Keep one admitted owner through claim, caller handoff and any no-send write."""
    loop = asyncio.get_running_loop()
    reply, adopted = loop.create_future(), loop.create_future()

    async def claim():
        try:
            result = await worker
        except BaseException as error:
            if not reply.cancelled():
                reply.set_exception(error)
            return
        if not reply.cancelled():
            reply.set_result(result)
        # A cancelled waiter can lose even a completed reply. The claim owner
        # stays registered with shutdown until that waiter accepts or retires it.
        if not await adopted:
            await on_cancelled(result)

    task = asyncio.create_task(claim(), name="VestaHome delivery claim")
    retained.add(task)
    task.add_done_callback(retained.discard)
    try:
        result = await reply
    except asyncio.CancelledError as error:
        if retire is not None:
            retire()
        adopted.set_result(False)
        return await drain_publication_task(task, cancellation=error)
    adopted.set_result(True)
    return result


class RotationRuntime:
    def __init__(
        self,
        store,
        call,
        publish,
        authorize,
        *,
        monotonic_ticks=lambda: time.monotonic_ns() // 100,
        publication_service=None,
        activity=None,
        recovered=None,
    ):
        self.store, self.call, self.publish, self.authorize = store, call, publish, authorize
        self.clock = monotonic_ticks
        self.publication_service = publication_service
        self.recovered = recovered
        self.activity = activity
        self.activity_runs = {}
        self.targets, self.clocks, self.operations = {}, {}, set()
        self.claims = set()
        self.initialize_lock = asyncio.Lock()
        self.initialized = self.closed = False
        self.shutdown = None

    @asynccontextmanager
    async def operation(self):
        if self.closed:
            raise RunError()
        task = asyncio.current_task()
        self.operations.add(task)
        try:
            yield
        finally:
            self.operations.discard(task)

    async def initialize(self):
        async with self.operation():
            await self._initialize()

    async def _initialize(self):
        async with self.initialize_lock:
            if not self.initialized:
                await self.call(self.store.interrupt)
                self.initialized = True

    def gate(self, target):
        return TargetGate(self.targets, target)

    async def start(
        self,
        candidate,
        expected=None,
        *,
        confirmed=False,
        scheduled=False,
        admission=None,
        savers=None,
        before_admit=None,
    ):
        async with self.operation():
            await self._initialize()
            # An unattended foreign job must not queue behind a long transition.
            await self._scheduled_conflict(candidate.target, candidate.group, scheduled)
            async with self.gate(candidate.target):
                original = await self.call(self.store.original, candidate.id)
                if original is not None:
                    if original.group != candidate.group or original.target != candidate.target:
                        raise RunError()
                    return await self.call(
                        self.store.admit,
                        candidate,
                        expected,
                        confirmed=confirmed,
                        scheduled=scheduled,
                    )
                if not await self.authorize(candidate):
                    raise RunError()
                current = await self.call(self.store.active, candidate.target)
                # Due-time validation belongs only to the initial admission. It
                # must run after waiting for the target, never on later slots.
                if admission is not None:
                    admission()
                if (
                    expected is None
                    and current
                    and current.status == RunStatus.ACTIVE
                    and (scheduled or current.group == candidate.group)
                ):
                    expected = current.id

                def admit():
                    if before_admit is not None:
                        before_admit()
                    return self.store.admit(
                        candidate,
                        expected,
                        confirmed=confirmed,
                        scheduled=scheduled,
                        **({"savers": savers} if savers is not None else {}),
                    )

                admitted = await self.call(admit)
                if admitted.status != RunStatus.ACTIVE:
                    return admitted
                if current and current.status == RunStatus.ACTIVE and current.id != admitted.id:
                    self.notify_activity(current, "replaced")
                self.notify_activity(admitted, "started")
                self.clocks[candidate.target] = (admitted.id, self.clock())
                result = await self._tick(admitted, 0) or admitted
                if result.status != RunStatus.ACTIVE:
                    self.clocks.pop(candidate.target, None)
                return result

    async def _scheduled_conflict(self, target, group, scheduled):
        if scheduled:
            current = await self.call(self.store.active, target)
            if current and current.status == RunStatus.ACTIVE and current.group != group:
                raise RotationConflict(current.id)

    def notify_activity(self, run, status):
        if status == "started":
            self.activity_runs[run.id] = run
        else:
            self.activity_runs.pop(run.id, None)
        if self.activity is not None:
            try:
                self.activity(run, status)
            except Exception:
                pass  # Activity never changes execution or retained evidence.

    async def _tick(self, run, elapsed):
        result = await self._execute_tick(run, elapsed)
        if result is not None and result.status != RunStatus.ACTIVE:
            self.notify_activity(result, str(result.status))
        return result

    @staticmethod
    def _claimed(run):
        return (
            run is not None
            and run.status == RunStatus.ACTIVE
            and run.last is not None
            and run.last.outcome == SlotOutcome.CLAIMED
        )

    async def _cancelled_claim(self, claim):
        if self._claimed(claim):
            # The worker committed but the caller never entered the provider.
            settled = await self._settle_claim(claim, SlotOutcome.BLOCKED)
            self._observe_end(claim.target, settled)

    async def _execute_tick(self, run, elapsed):
        service = self.publication_service
        if service is None:
            return await self._execute_slot(run, elapsed)
        service.begin_publication_history()
        try:
            return await self._execute_slot(run, elapsed)
        finally:
            service.end_publication_history()

    async def _execute_slot(self, run, elapsed):
        if not await self.authorize(run):
            return await self.call(self.store.end, run.id, RunStatus.BLOCKED)
        claimed = await claim_delivery_work(
            self.call(self.store.claim, run.id, elapsed),
            self.claims,
            self._cancelled_claim,
        )
        if not self._claimed(claimed):
            return claimed
        slot = claimed.last
        entered_dispatch = False
        try:
            if not await self.authorize(claimed):
                return await self._settle_claim(claimed, SlotOutcome.BLOCKED)
            entered_dispatch = True
            confirmed = await self.publish(claimed, slot)
        except RotationSourceUnavailable:
            return await self._settle_claim(claimed, SlotOutcome.SKIPPED)
        except RotationSlotBlocked:
            return await self._settle_claim(claimed, SlotOutcome.BLOCKED)
        except BaseException as error:
            if entered_dispatch and (published := await self._confirmed_claim(claimed)) is not None:
                # The attached virtual transaction can commit before its worker
                # acknowledgement is lost. Never turn that exact slot uncertain.
                if isinstance(error, asyncio.CancelledError):
                    raise
                if self.recovered is not None:
                    try:
                        await self.recovered(published)
                    except Exception:
                        _LOGGER.error("Rotation Current refresh failed after original recovery.")
                return published
            outcome = SlotOutcome.UNCERTAIN if entered_dispatch else SlotOutcome.BLOCKED
            settled = await self._settle_claim(claimed, outcome)
            if (
                isinstance(error, Exception)
                and slot.slot == 0
                and SCHEDULE_PUBLICATION_COMMIT.get() is not None
            ):
                return settled
            self.notify_activity(settled, str(settled.status))
            raise
        return await finish_rotation_work(
            self._commit_delivery(claimed, confirmed),
            name="VestaHome Rotation settlement",
            retain=(
                self.publication_service.retain_history_capture
                if self.publication_service is not None
                else None
            ),
        )

    async def _settle_claim(self, claim, outcome):
        schedule = SCHEDULE_PUBLICATION_COMMIT.get()
        if schedule is not None and claim.last.slot == 0:
            participant = capture(
                schedule.rotation_service, claim, None, virtual=False, outcome=outcome
            )
            if participant is None or outcome is SlotOutcome.PUBLISHED:
                raise RunError()
            return await self._confirm_settlement(
                claim, lambda: self.call(participant.finish_physical), outcome
            )
        return await self.call(self.store.settle, claim.id, claim.last.slot, outcome, claim=claim)

    async def _confirmed_claim(self, claim, outcome=SlotOutcome.PUBLISHED):
        read = getattr(self.store, "confirmed_claim", None)
        return await self.call(read, claim, outcome) if read is not None else None

    async def _commit_delivery(self, claim, delivery):
        participant = getattr(delivery, "settlement", None)
        if participant is not None and participant.virtual:
            published = await self._confirmed_claim(claim)
            if published is None:
                raise RunError()
        else:

            def settle():
                if participant is not None:
                    return self.call(participant.finish_physical)
                return self._settle_claim(claim, SlotOutcome.PUBLISHED)

            published = await self._confirm_settlement(claim, settle, SlotOutcome.PUBLISHED)
        confirmed = getattr(delivery, "confirmed", delivery)
        if confirmed is not None:
            try:
                confirmed()
            except Exception:
                _LOGGER.error("Rotation delivery notification failed after settlement.")
        return published

    async def _confirm_settlement(self, claim, settle, outcome):
        try:
            return await settle()
        except Exception:
            # Reconcile the exact durable slot before retrying SQL, never the provider.
            return await self._confirmed_claim(claim, outcome) or await settle()

    async def tick(self, scheduled=None, *, dispatch=None):
        async with self.operation():
            clocks = dict(self.clocks)
            due = scheduled or {}

            async def advance_clock(target):
                try:
                    await self._tick_target(target, clocks[target])
                except Exception as error:
                    raise RunError() from error

            async def advance(target):
                if target in due:
                    await due[target](partial(advance_clock, target) if target in clocks else None)
                else:
                    await advance_clock(target)

            await (dispatch or run_targets)(dict.fromkeys((*clocks, *due)), advance)

    async def _tick_target(self, target, clock):
        gate = self.gate(target)
        if gate.locked():
            return
        async with gate:
            if self.clocks.get(target) != clock:
                return
            run = await self.call(self.store.original, clock[0])
            if run is None or run.status != RunStatus.ACTIVE:
                self.clocks.pop(target, None)
                return
            result = await self._tick(run, max(0, self.clock() - clock[1]))
            if result is not None and result.status != RunStatus.ACTIVE:
                self.clocks.pop(target, None)

    async def publish_single(
        self,
        target,
        group,
        send,
        *,
        expected=None,
        confirmed=False,
        scheduled=False,
        preflight=None,
        virtual=False,
    ):
        async with self.operation():
            await self._initialize()
            await self._scheduled_conflict(target, group, scheduled)
            async with self.gate(target):
                if preflight is not None:
                    await preflight()
                run = await self.call(self.store.active, target)
                if preflight is not None:
                    await preflight()
                predecessor = self.publication_predecessor(
                    run, group, expected=expected, confirmed=confirmed, scheduled=scheduled
                )
                if virtual:
                    # A virtual replacement must commit with Current, never before it.
                    replacement = RotationReplacement(target, predecessor)
                    try:
                        return await send(replacement=replacement)
                    finally:
                        if replacement.committed is not None:
                            self._observe_end(target, replacement.committed)
                if predecessor is not None:
                    stopped = await self.call(self.store.end, predecessor.id, RunStatus.REPLACED)
                    self._observe_end(target, stopped)
                    if stopped.status == RunStatus.UNCERTAIN:
                        raise RunError()
                return await send()

    @staticmethod
    def publication_predecessor(run, group, *, expected=None, confirmed=False, scheduled=False):
        if run is not None and (
            run.status == RunStatus.UNCERTAIN
            or run.status == RunStatus.ACTIVE
            and run.last is not None
            and run.last.outcome == SlotOutcome.CLAIMED
        ):
            raise RunError()
        if expected is not None and (
            run is None or run.status != RunStatus.ACTIVE or expected != run.id
        ):
            raise RotationConflict(expected)
        if run is None or run.status != RunStatus.ACTIVE:
            return None
        if run.group != group and (scheduled or not confirmed or expected != run.id):
            raise RotationConflict(run.id)
        return run

    @asynccontextmanager
    async def publication_window(self, target):
        """Hold the Rotation target before its virtual frame and occurrence locks."""
        async with self.operation():
            await self._initialize()
            async with self.gate(target):
                yield await self.call(self.store.active, target)

    def _observe_end(self, target, stopped):
        if stopped.status != RunStatus.UNCERTAIN:
            self.clocks.pop(target, None)
        self.notify_activity(stopped, str(stopped.status))

    async def stop_active(self, target, admission, review, end, *, retire):
        """End the reviewed active run under the same gate as a replacement send."""
        async with self.operation():
            await self._initialize()
            async with self.gate(target):
                admission()
                run = await self.call(self.store.active, target)
                admission()
                review(run)
                if run is None or run.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
                    return None
                if run.status == RunStatus.UNCERTAIN:
                    return run

                async def settle():
                    stopped = await end(run)
                    self._observe_end(target, stopped)
                    return stopped

                stopped = await finish_rotation_work(
                    settle(), name="VestaHome Rotation Stop", retire=retire
                )
                admission()
                return stopped

    async def acknowledge(self, reviewed, group, *, admission=None):
        async with self.operation():
            if reviewed.group != group:
                raise RunError()
            async with self.gate(reviewed.target):
                current = await self.call(self.store.active, reviewed.target)
                if (
                    current is None
                    or current.id != reviewed.id
                    or current.revision != reviewed.revision
                ):
                    raise RunError()
                await self.call(
                    self.store.acknowledge,
                    reviewed.id,
                    reviewed.revision,
                    **({"admission": admission} if admission is not None else {}),
                )
                self.clocks.pop(reviewed.target, None)

    def begin_close(self):
        if self.shutdown is None:
            self.closed = True
            operations = tuple(self.operations)
            self.shutdown = asyncio.create_task(
                self._close(operations), name="vestahome-rotation-shutdown"
            )
        return frozenset(self.operations) | self.claims | {self.shutdown}

    async def close(self):
        self.begin_close()
        await asyncio.shield(self.shutdown)

    async def _close(self, operations):
        for task in operations:
            if not task.cancelling():
                task.cancel()
        failures = await asyncio.gather(*operations, return_exceptions=True)
        try:
            if self.initialized:
                await self.call(self.store.interrupt)
                for run in tuple(self.activity_runs.values()):
                    self.notify_activity(run, "interrupted")
        finally:
            self.activity_runs.clear()
            self.clocks.clear()
            self.targets.clear()
        if any(isinstance(error, Exception) for error in failures):
            raise RunError()
