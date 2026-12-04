"""Isolated Windows/HA fixture for the two Flagship target kinds."""

import json
from datetime import timedelta
from inspect import isawaitable
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_journal import BoardSaveJournal
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import (
    DATA_KEY,
    BoardSettingsHost,
    board_visibility_stamp,
    board_visible,
)
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_native_board_edit import NativeBoardEditTests
from tests.test_scheduling import NOW, definition, request


class FlagshipFixture(NativeBoardEditTests):
    async def close(self):
        while self._cleanups:
            cleanup, args, kwargs = self._cleanups.pop()
            result = cleanup(*args, **kwargs)
            if isawaitable(result):
                await result

    async def start(self, execute):
        await execute(self.setUp)
        await self.asyncSetUp()
        await self.setup_edit()
        self.physical = self.page["snapshot"]["boards"][0]["board"]
        self.virtual = assistant_playground_identity(self.page["snapshot"]["coordinator"])
        self.hardware.hass.config_entries.rows["virtual-a"] = SimpleNamespace(
            entry_id="virtual-a",
            title="Playground",
            domain="vestahome",
            data={"playground": True},
            options={},
            pref_disable_polling=False,
        )
        virtual = AssistantPlaygroundTarget(self.virtual, "virtual-a", "Heart")
        self.library.assistant_playground = lambda: virtual
        self.sends = []
        for native, physical in (("board-a", True), ("virtual-a", False)):

            async def publish(_frame, *, admission, target=native, **_options):
                admission()
                self.sends.append(target)

            self.coordinators[native] = SimpleNamespace(
                closed=False, virtual=not physical, async_publish=publish
            )
        self.now = NOW
        self.schedule_path = self.directory / "visibility-schedules.sqlite3"
        self.library.service._schedules = ScheduleStore(self.schedule_path)
        await self.worker(self.library.service._schedules.initialize)
        await self.reopen()
        await self.library.async_attach_connected_schedules(lambda: None)
        snapshot = await self.worker(self.library.service._schedules.snapshot)
        await self.send(
            "controller",
            "schedule_initialize",
            collection=self.collection,
            confirmed=True,
            store_id=snapshot["store_id"],
            generation=str(snapshot["generation"]),
        )
        self.scheduled = {}
        for target in (self.physical, self.virtual):
            change = request(
                await self.worker(self.library.service._schedules.snapshot),
                id=str(uuid4()),
                definition=definition(target=target, repeat="daily"),
            )
            await self.send(
                "admin",
                "schedule_change",
                collection=self.collection,
                change=change,
                private=False,
                confirmed=False,
            )
            self.scheduled[target] = change["id"]
        return {"collection": self.collection, "physical": self.physical, "virtual": self.virtual}

    async def reopen(self):
        self.library.service._schedules = ScheduleStore(self.schedule_path)
        if self.library.scheduler is not None:
            await self.library.scheduler.close()
        runtime = self.library.scheduler = ScheduleRuntime(
            self.library.service,
            self.coordinators.get,
            lambda: "UTC",
            clock=lambda: self.now,
            target_visible=lambda target: board_visible(self.hardware.hass, target),
            target_visibility_stamp=lambda target: board_visibility_stamp(
                self.hardware.hass, target
            ),
        )
        runtime.startup = False
        store = BoardSettingsStore(self.directory / "visibility-settings")
        journal = BoardSaveJournal(self.directory / "visibility-journal")
        owner = BoardSettingsHost(store, self.worker)
        owner.management = BoardManagement(
            owner,
            CombinedBoardSave(
                store,
                journal,
                self.worker,
                self.hardware,
                pause_schedules=lambda targets, _admission: runtime.pause_for_visibility(targets),
            ),
            self.hardware,
        )
        self.native_owner = self.hardware.hass.data[DATA_KEY] = owner
        await owner.read()

    async def show(self, target):
        native = "board-a" if target == self.physical else "virtual-a"
        state = self.native_owner.state
        manager = self.native_owner.management
        snapshot = await manager.snapshot(lambda: None)
        rows = self.hardware.capture()
        await self.native_owner.run_management(
            lambda: manager.dispatch(
                "save",
                {
                    "revision": str(state.revision),
                    "preferred_entry_id": state.preferred,
                    "appearances": [
                        {
                            "entry_id": row.entry_id,
                            "appearance": dict(state.profiles).get(row.entry_id, "Black"),
                        }
                        for row in rows
                    ],
                    "baseline": snapshot["baseline"],
                    "hidden_entry_ids": [key for key in state.hidden if key != native],
                    "native_before": [row.document() for row in rows],
                    "native_after": [row.document() for row in rows],
                },
                lambda: None,
            )
        )

    async def state(self, minutes):
        self.now = NOW + timedelta(minutes=minutes)
        await self.library.scheduler.tick()
        schedules = await self.worker(self.library.service._schedules.snapshot)
        return {
            "store_id": schedules["store_id"],
            "generation": str(schedules["generation"]),
            "schedules": {
                row["target_id"]: {
                    "id": row["id"],
                    "revision": row["revision"],
                    "state": row["state"],
                    "local": row["local"],
                }
                for row in schedules["entries"]
            },
            "sends": self.sends,
        }

    async def request(self, payload):
        command = json.loads(payload)
        command.pop("version")
        operation = command.pop("op")
        return await self.send("admin", operation, **command)
