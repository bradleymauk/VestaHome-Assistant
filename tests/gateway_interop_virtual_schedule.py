"""Exercise dispatch interruption at each virtual product's persistence boundary."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from tests.gateway_interop_virtual_rotation import VirtualRotationFixture
from tests.schedule_due_fixture import review_due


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
            await review_due(owner, self.due, review_owned=review)
        history = await self.open_history()
        repository = await self.worker(lambda: history.repository)
        reopened = self.library.note_playground = NotePlayground(
            NoteHistoryStore(repository, self.library.service._schedules, execute=self.worker)
        )
        await review_due(reopened, self.due, review_owned=review)
        await review_due(reopened, self.due, review_owned=review)
        after = await reopened.snapshot()
        _, rows = await self.worker(history.list_metadata)
        assert after["revision"] == before["revision"] + 1
        assert attempts == len(rows) == 1
        return {"attempts": attempts, "history": len(rows)}

    async def interrupt_flagship(self, identity):
        runtime = self.library.scheduler
        await runtime.tick()
        self.now = self.due
        service = self.library.service
        before = await service.async_get_playground()
        # Lose the reply from the real joint commit, keeping History and
        # predecessor admission active on the same connection.
        with (
            patch.object(HistoryRepository, "_after_commit", side_effect=OSError) as lost,
            self.assertLogs("custom_components.vestahome.history_capture", "WARNING") as failure,
        ):
            await runtime.tick()
        lost.assert_called_once()
        self.assertEqual(len(failure.records), 1)
        self.assertIn("VH-HISTORY-FAILED stage=virtual_commit ", failure.records[0].getMessage())
        await runtime.close()
        history = await self.open_history()
        reopened = self.library.scheduler = ScheduleRuntime(
            service, runtime.resolve, runtime.timezone, clock=lambda: self.now
        )
        await reopened.tick()
        await reopened.tick()
        settled = await self.worker(reopened.store.snapshot)
        assert all(row["id"] != identity for row in settled["entries"])
        _, rows = await self.worker(history.list_metadata)
        assert (await service.async_get_playground()).revision == before.revision + 1
        assert self.attempts == len(rows) == 1
        return {"attempts": self.attempts, "history": len(rows)}
