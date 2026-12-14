"""Exercise dispatch interruption at each virtual product's persistence boundary."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.gateway_interop_virtual_rotation import VirtualRotationFixture


class VirtualScheduleFixture(VirtualRotationFixture):
    async def start(self, execute, note):
        setup = await super().start(execute, note)
        self.due = (datetime.now(UTC) + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        self.now = self.due - timedelta(minutes=1)
        if not note:
            self.library.scheduler.resolve = self.library.connected_rotations.resolve
        return {
            "collection": self.collection,
            "target": setup["target"],
            "due": self.due.strftime("%Y-%m-%dT%H:%M"),
        }

    async def interrupt_and_reopen(self, identity):
        if self.note:
            return await self.interrupt_note()
        return await self.interrupt_flagship(identity)

    async def interrupt_note(self):
        owner = self.library.note_playground
        store = owner._store
        write = store.async_save_with_history
        attempts = 0

        async def interrupt_after_commit(*args, **kwargs):
            nonlocal attempts
            await write(*args, **kwargs)
            attempts += 1
            raise OSError("Synthetic acknowledgment loss after atomic settlement")

        review = self.library.connected_library.schedule_requests.review_virtual_note_execution
        before = await owner.snapshot()
        with (
            patch.object(store, "async_save_with_history", interrupt_after_commit),
            self.assertRaisesRegex(OSError, "after atomic settlement"),
        ):
            await owner.dispatch_schedules(self.due, review_owned=review)
        history = self.library.service._history
        schedules = ScheduleStore(self.library.service._schedules.path)
        reopened = self.library.note_playground = NotePlayground(
            NoteHistoryStore(history, schedules, execute=self.worker)
        )
        await reopened.dispatch_schedules(self.due, review_owned=review)
        await reopened.dispatch_schedules(self.due, review_owned=review)
        after = await reopened.snapshot()
        _, rows = await self.worker(history.list_metadata)
        assert after["revision"] == before["revision"] + 1
        assert attempts == len(rows) == 1
        return {"attempts": attempts, "history": len(rows), "state": "completed"}

    async def interrupt_flagship(self, identity):
        runtime = self.library.scheduler
        await runtime.tick()
        self.now = self.due
        store, call = runtime.store, runtime.call

        async def interrupt_before_finish(method, *args, **kwargs):
            if method == store.finish:
                raise OSError("Synthetic interruption before occurrence settlement")
            return await call(method, *args, **kwargs)

        with (
            patch.object(runtime, "call", interrupt_before_finish),
            self.assertRaisesRegex(OSError, "before occurrence settlement"),
        ):
            await runtime.tick()
        frozen = await self.worker(store.snapshot)
        assert next(row for row in frozen["entries"] if row["id"] == identity)["state"] == "claimed"
        await runtime.close()
        self.library.service._schedules = ScheduleStore(store.path)
        reopened = self.library.scheduler = ScheduleRuntime(
            self.library.service, runtime.resolve, runtime.timezone, clock=lambda: self.now
        )
        await reopened.tick()
        await reopened.tick()
        settled = await self.worker(reopened.store.snapshot)
        row = next(row for row in settled["entries"] if row["id"] == identity)
        assert self.attempts == len(self.sends) == 1
        return {"attempts": self.attempts, "state": row["state"]}
