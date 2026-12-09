"""Same-ledger Schedule permissions across a paired computer replacement."""

from inspect import isawaitable
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from tests.test_rotation_publication import RotationPublicationTests
from tests.test_shared_settings import BOARD


class ScheduleRoleFixture(RotationPublicationTests):
    async def start(self, execute, note):
        await execute(self.setUp)
        await self.asyncSetUp()
        if note:
            await self.physical_note()
        self.actor = "alice"
        self.collection = (await self.send(self.actor, "policy"))["collection"]
        return {"collection": self.collection, "target": BOARD}

    async def close(self):
        while self._cleanups:
            cleanup, args, kwargs = self._cleanups.pop()
            result = cleanup(*args, **kwargs)
            if isawaitable(result):
                await result

    async def exchange(self, request):
        operation = request.pop("op")
        request.pop("version")
        return await self.send(self.actor, operation, **request)

    async def replace(self, identity):
        await self.library.scheduler.pause_for_visibility({BOARD})
        for kind in ("link", "replace"):
            review = await self.send(
                "controller", "computer_review", kind=kind, source="alice", target="bob"
            )
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=True,
            )
        try:
            await self.send("alice", "schedules")
        except LibraryError as error:
            assert error.code == "connected_unauthorized"
        else:
            raise AssertionError("Retired actor could still read Schedules.")
        self.actor = "bob"
        store = self.library.service._schedules
        state = await self.worker(store.snapshot)
        await self.send(
            "bob",
            "schedule_reauthorize",
            id=identity,
            generation=str(state["generation"]),
            operation=str(uuid4()),
            confirmed=True,
        )
        return {"replaced": True}

    async def verify_cancelled(self, identity):
        state = await self.worker(self.library.service._schedules.snapshot)
        assert not any(
            row["id"] == identity and row["state"] != "cancelled" for row in state["entries"]
        )
        return {"sends": len(self.sends)}
