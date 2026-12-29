"""Retain an interrupted run and a missed occurrence across explicit Resume."""

import traceback
from datetime import UTC, datetime, timedelta
from uuid import UUID

from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.rotation_json import to_data
from tests.gateway_interop_virtual_schedule import VirtualScheduleFixture


class RecurringRotationFixture(VirtualScheduleFixture):
    async def exchange(self, request):
        # The stdio peer serializes requests. Never carry evidence to the next one.
        self.worker_denial = None
        return await super().exchange(request)

    async def worker(self, call):
        try:
            return await super().worker(call)
        except LibraryError as error:
            # The service intentionally replaces worker exceptions with codes.
            # Keep only source locations in this disposable peer, never the exception.
            sites = []
            cause = error
            while cause is not None and len(sites) < 3:
                if cause.__traceback__ is None:
                    break
                site = traceback.extract_tb(cause.__traceback__)[-1]
                sites.append(f"{site.name}:{site.lineno}")
                cause = cause.__context__
            self.worker_denial = (error.code, sites)
            raise

    async def start(self, execute, note):
        setup = await super().start(execute, note)
        self.target_id = setup["target"]
        return setup | {"definition": to_data(self.definition)}

    async def interrupt_first_run(self, identity):
        runtime = self.library.scheduler
        state = await self.worker(runtime.store.snapshot)
        assert next(row for row in state["entries"] if row["id"] == identity)["state"] == "active"
        await runtime.tick()
        self.now = self.due
        await runtime.tick()
        running = self.library.connected_rotations
        first = await running.call(running.store.active, UUID(self.target_id))
        assert first is not None and len(first.slots) == self.attempts == 1
        assert str(first.last.outcome) == "published"
        await running.close()
        restored = self.library.connected_rotations = ConnectedRotationHost(
            self.library.connected_library, running.resolve, clock=lambda: self.now
        )
        runtime.start_rotation = restored.start_scheduled
        runtime.rotation_tick = restored.tick
        interrupted = await restored.call(restored.store.original, first.id)
        assert str(interrupted.status) == "interrupted" and len(interrupted.slots) == 1
        self.interrupted = interrupted.id
        self.now = self.due + timedelta(days=1, minutes=10)
        await runtime.tick()
        state = await self.worker(runtime.store.snapshot)
        assert any(row["state"] == "missed" and row["reason"] == "late" for row in state["entries"])
        assert self.attempts == 1
        await runtime.pause_for_visibility({self.target_id})
        state = await self.worker(runtime.store.snapshot)
        assert next(row for row in state["entries"] if row["id"] == identity)["state"] == "paused"
        return {"attempts": self.attempts, "interrupted": str(interrupted.id)}

    async def run_after_resume(self, identity):
        runtime = self.library.scheduler
        state = await self.worker(runtime.store.snapshot)
        row = next(row for row in state["entries"] if row["id"] == identity)
        assert row["state"] == "active"
        next_due = datetime.fromisoformat(row["local"]).replace(tzinfo=UTC)
        assert next_due > self.now
        self.now = next_due
        await runtime.tick()
        await runtime.tick()
        host = self.library.connected_rotations
        run = await host.call(host.store.active, UUID(self.target_id))
        prior = await host.call(host.store.original, self.interrupted)
        assert run.id != prior.id and len(run.slots) == len(prior.slots) == 1
        assert str(prior.status) == "interrupted" and str(run.last.outcome) == "published"
        return {"attempts": self.attempts, "run": str(run.id)}
