"""Isolated Windows/HA fixture for the two Flagship target kinds."""

import json
from datetime import timedelta
from functools import partial
from inspect import isawaitable
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome import content_backup
from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR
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
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_native_board_edit import NativeBoardEditTests
from tests.test_scheduling import NOW, board, definition, request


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
        self.saved_deliveries = []
        source, self.source_saver = await self.save_source()
        for native, physical in (("board-a", True), ("virtual-a", False)):

            async def publish(_frame, *, admission, target=native, **_options):
                admission()
                self.sends.append(target)
                scope = PUBLICATION_SCOPE.get()
                if scope is not None and not scope.scheduled and scope.saver is not None:
                    self.saved_deliveries.append((target, PUBLICATION_ACTOR.get(), scope.saver))

            self.coordinators[native] = SimpleNamespace(
                closed=False, virtual=not physical, async_publish=publish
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

    def publication_attribution(self, target):
        native = "board-a" if target == self.physical else "virtual-a"
        return {
            "matches": self.saved_deliveries
            == [(native, computer_actor("admin"), self.source_saver)],
            "sends": len(self.sends),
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

    async def restore_content(self):
        archive, restored = (
            self.directory / "flagship-archive",
            self.directory / "flagship-restored",
        )
        original = self.library
        binding = original.board_provisioning.host.current_bindings()
        virtual = original.assistant_playground
        zones = original.shared_settings.zones
        await original.async_stop(None)
        await self.worker(partial(content_backup.backup, self.directory, archive))
        identity = await self.worker(partial(content_backup.restore_backup, archive, restored))
        await self.worker(
            partial(content_backup.activate_restore, restored, identity, confirm=True)
        )
        self.restored = restored
        self.schedule_path = restored / "schedules.sqlite3"
        self.library = LibraryHost(
            InstallationRepository(restored / "library.sqlite3"),
            self.worker,
            schedules=ScheduleStore(self.schedule_path),
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        self.roles = ConnectedRoleStore(restored / "roles.json")
        await self.library.async_attach_connected_library(self.roles, lambda: None)
        await self.review_restored_computer()
        settings_dir = restored / "shared-settings"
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
                current_bindings=lambda: binding, begin_close=lambda: None, stop=stop
            )
        )
        self.library.assistant_playground = virtual
        self.library.connected_library.publications.resolve = self.coordinators.get
        await self.reopen()
        await self.library.async_attach_connected_schedules(lambda: None)

    async def review_restored_computer(self):
        saved = await self.worker(self.roles.read)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "policy")
        await self.send(
            "controller", "computer_restore_review", revision=str(saved["revision"]), confirmed=True
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "policy")
        review = await self.send(
            "controller", "computer_review", kind="approve", source="admin", target="admin"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )

    async def resume_restored_content(self):
        store = self.library.service._schedules
        current = await self.worker(store.snapshot)
        with self.assertRaisesRegex(content_backup.BackupError, "content_restore_changed"):
            await self.worker(
                partial(
                    content_backup.resume_restored_schedules,
                    self.restored,
                    current["store_id"],
                    current["generation"] - 1,
                    confirm=True,
                )
            )
        self.assertEqual(await self.worker(store.snapshot), current)
        await self.worker(
            partial(
                content_backup.resume_restored_schedules,
                self.restored,
                current["store_id"],
                current["generation"],
                confirm=True,
            )
        )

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
