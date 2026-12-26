"""Paired History acceptance on one disposable HA owner and real ledgers."""

import json
from inspect import isawaitable
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.connected_library_browser import request as browser_request
from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_note_playground import ACTOR
from tests.test_rotation_publication import RotationPublicationTests
from tests.test_shared_settings import BOARD


class HistoryFixture(RotationPublicationTests):
    async def start(self, execute, note):
        await execute(self.setUp)
        await self.asyncSetUp()
        self.note = note
        self.product = {"product": "Note"} if note else {}
        self.definition = await self.physical_note() if note else (await self.rotation())[0]
        history = await self.open_history()
        if note:
            adapter = NoteHistoryStore(
                await self.worker(lambda: history.repository),
                self.library.service._schedules,
                execute=self.worker,
            )
            await self.worker(adapter.initialize_note_target)
            self.library.note_playground = NotePlayground(adapter)
        self.collection = (await self.send("admin", "policy"))["collection"]
        self.writes = 0
        self.lookups = 0
        return {"collection": self.collection}

    async def open_history(self):
        service = self.library.service
        history_path = service._schedules.path
        history = HistoryInstallation(history_path)
        await self.worker(history.validate_startup)
        service._history = history
        service._schedules = ScheduleStore(history_path, history=history)
        return history

    async def close(self):
        while self._cleanups:
            cleanup, args, kwargs = self._cleanups.pop()
            result = cleanup(*args, **kwargs)
            if isawaitable(result):
                await result

    async def seed(self):
        if self.note:
            owner = self.library.note_playground
            snapshot = await owner.snapshot()

            async def admitted():
                pass

            await owner.publication(
                dict(
                    op="publish_execute",
                    collection=self.collection,
                    operation=str(uuid4()),
                    revision=snapshot["revision"],
                    frame=self.preview_frame(NoteMessage, 3, 15, "Heart"),
                ),
                ACTOR,
                admitted,
            )
        else:
            await self.worker(self.seed_flagship_board)
        run = await self.api(
            "admin",
            "rotation_publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            name="Interop History Rotation",
            definition=to_data(self.definition),
            **self.product,
        )
        assert (await self.execute_rotation(run, "admin"))["first_acknowledged"]
        return {"seeded": True}

    def seed_flagship_board(self):
        history = self.library.service._history
        state, _ = history.list_metadata()
        record = HistoryRecord(
            HistorySummary(
                str(uuid4()),
                "synthetic",
                "Interop History Board",
                "physical",
                self.now.isoformat().replace("+00:00", "Z"),
            ),
            self.preview_frame(LogicalMessage, 6, 22, "Red"),
        )
        history.append(record, PublishStatus.ACKNOWLEDGED, state.revision)

    @staticmethod
    def preview_frame(frame_type, rows, columns, special):
        bits = [["Blank"] * columns for _ in range(rows)]
        bits[0][0], bits[-1][-1] = "A", special
        return frame_type(tuple(tuple(row) for row in bits))

    async def exchange(self, request):
        operation = request.pop("op")
        request.pop("version")
        if operation == "rotation_history_hide":
            if request.get("original_only"):
                self.lookups += 1
            else:
                self.writes += 1
        return await self.send("admin", operation, **request)

    async def as_browser(self, command, **fields):
        hass = SimpleNamespace(data={DATA_KEY: self.library}, is_stopping=False)
        lease = SimpleNamespace(active=True)

        async def bind(_hass, _connection, owner, current):
            def check(candidate):
                assert candidate is owner and current(candidate)

            return SimpleNamespace(
                user_id="synthetic-admin",
                token_id="synthetic-browser-session",
                check_owner=check,
                close=lambda: None,
            )

        payload = json.dumps(
            dict(version=2, op=command, collection=self.collection, **self.product, **fields)
        )
        reply = await browser_request(hass, None, self.library, payload, lease, bind=bind)
        return json.loads(reply)["result"]

    async def browser_delete(self):
        reviewed = await self.as_browser("rotation_history_mixed")
        assert {row["kind"] for row in reviewed["entries"]} == {"board", "rotation"}
        selection = dict(
            operation=str(uuid4()),
            snapshot=reviewed["snapshot"],
            confirmed=True,
            identities=[row["id"] for row in reviewed["entries"]],
        )
        # Discard the first reply. Use the same reviewed selection only for recovery.
        await self.as_browser("rotation_history_hide", **selection)
        recovered = await self.as_browser("rotation_history_hide", original_only=True, **selection)
        assert recovered["deletion"]["operation_id"] == selection["operation"]
        return {"deleted": recovered["deletion"]["deleted_count"], "entries": recovered["entries"]}
