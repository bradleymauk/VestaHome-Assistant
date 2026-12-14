"""Isolated Windows/HA fixture for the two Flagship target kinds."""

import json
from datetime import timedelta
from functools import partial
from inspect import isawaitable
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR, AttributionStore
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
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import (
    InstallationRepository,
    packaged_catalog,
)
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.gateway_interop_publication_attribution import saved_publications
from tests.test_native_board_edit import NativeBoardEditTests
from tests.test_scheduling import NOW, board, definition, request


class FlagshipFixture(NativeBoardEditTests):
    @staticmethod
    def catalog_text():
        return packaged_catalog(release=True)

    open_installation = InstallationRepository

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
        self.saved_deliveries = []
        await self.open_history(self.directory, initialize=True)
        source, self.source_saver = await self.save_source()
        for native, physical in (("board-a", True), ("virtual-a", False)):

            async def publish(frame, *, admission, target=native, **_options):
                admission()
                self.sends.append(target)
                scope = PUBLICATION_SCOPE.get()
                service = self.library.service
                physical = target == "board-a"
                history = PublishHistory(
                    service,
                    self.physical if physical else self.virtual,
                    lambda: "Flagship fixture",
                    "physical" if physical else "playground",
                )
                if not physical and scope is not None and scope.original is not None:
                    current = await service.async_get_playground()
                    result = await history.async_virtual(
                        history.prepare(frame), current.revision, admission=admission
                    )
                    self.coordinators[target].current_revision = result.revision
                else:
                    self.coordinators[target].current_revision += 1
                    if scope is not None and not scope.scheduled and scope.saver is not None:
                        state, _ = await service.async_history_metadata()
                        await service.async_record_history(
                            history.prepare(frame), PublishStatus.ACKNOWLEDGED, state.revision
                        )
                if scope is not None and not scope.scheduled and scope.saver is not None:
                    self.saved_deliveries.append((target, PUBLICATION_ACTOR.get(), scope.saver))

            self.coordinators[native] = SimpleNamespace(
                closed=False, virtual=not physical, current_revision=0, async_publish=publish
            )
        self.now = NOW
        self.schedule_path = self.directory / "schedules.sqlite3"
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
        return {
            "collection": self.collection,
            "physical": self.physical,
            "virtual": self.virtual,
            "source": source,
        }

    async def save_source(self):
        policy = await self.send("bob", "policy")
        change = dict(
            collection=self.collection,
            generation=policy["generation"],
            command="create",
            arguments=dict(
                name="Saved Flagship source", category_id=SAVED_CATEGORY_ID, message=board()
            ),
        )
        prepared = await self.send("bob", "prepare", **change)
        created = await self.send(
            "bob", "execute", **change, token=prepared["token"], confirmed=False
        )
        identity = created["references"][0][0]
        saved = await self.send("bob", "get", identity=identity)
        return identity, (computer_actor("bob"), saved["captured_utc"])

    async def open_history(self, directory, *, initialize=False):
        service = self.library.service
        attribution = AttributionStore(directory / "action-attribution.sqlite3")
        history = HistoryInstallation(directory / "history.sqlite3", attribution=attribution)
        await self.worker(history.initialize if initialize else history.validate_startup)
        service.attribution_store = attribution
        service._history = history

    async def publication_attribution(self, target):
        native = "board-a" if target == self.physical else "virtual-a"
        proof = await self.worker(
            partial(
                saved_publications,
                self.library.service._history,
                self.library.service.attribution_store,
                computer_actor("admin"),
                self.source_saver,
            )
        )
        return {
            "matches": self.saved_deliveries
            == [(native, computer_actor("admin"), self.source_saver)],
            "sends": len(self.sends),
            "proof": proof,
        }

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
        journal = BoardSaveJournal(store.directory)
        owner = BoardSettingsHost(store)
        owner.management = BoardManagement(
            owner,
            CombinedBoardSave(
                store,
                journal,
                self.worker,
                self.hardware,
                settle_visibility=lambda targets, intent, admission: runtime.pause_for_visibility(
                    targets, board_settings=(store, intent), admit=admission
                ),
            ),
            self.hardware,
        )
        self.native_owner = self.hardware.hass.data[DATA_KEY] = owner
        await owner.read()

    async def reopen_publication(self):
        original = self.library
        bindings = original.board_provisioning.host.current_bindings()
        virtual = original.assistant_playground
        zones = original.shared_settings.zones
        await original.async_stop(None)
        self.library = LibraryHost(
            InstallationRepository(self.directory / "library.sqlite3"),
            self.worker,
            schedules=ScheduleStore(self.schedule_path),
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        await self.open_history(self.directory)
        self.roles = ConnectedRoleStore(self.directory / "roles.sqlite3")
        await self.library.async_attach_connected_library(self.roles, lambda: None)
        settings_dir = self.directory / "shared-settings"
        context = await self.worker(
            partial(SharedSettingsStore.read_context, settings_dir, self.collection)
        )
        self.library.shared_settings = SimpleNamespace(
            host=SharedSettingsHost(SharedSettingsStore(settings_dir, context), self.worker),
            zones=zones,
        )

        async def stop():
            pass

        self.library.board_provisioning = SimpleNamespace(
            host=SimpleNamespace(
                current_bindings=lambda: bindings, begin_close=lambda: None, stop=stop
            )
        )
        self.library.assistant_playground = virtual
        self.library.connected_library.publications.resolve = self.coordinators.get
        await self.reopen()
        await self.library.async_attach_connected_schedules(lambda: None)

    async def show(self, target):
        native = "board-a" if target == self.physical else "virtual-a"
        manager = self.native_owner.management

        async def update():
            snapshot = await manager.snapshot(lambda: None)
            state = self.native_owner.state
            rows = self.hardware.capture()
            return await manager.dispatch(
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

        await self.native_owner.run_management(update)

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
