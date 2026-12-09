"""Real connected authority/worker with synthetic boards and immutable History captures."""

import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import MemoryStore, frame_with
from tests.test_shared_settings import BOARD, BOARDS, ZONES, initial


class ConnectedPublicationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = LibraryHost(
            InstallationRepository(self.repository.database._path), self.worker
        )
        await self.library.async_start()
        await self.library.async_attach_connected_library(self.roles, live)
        self.addAsyncCleanup(self.library.async_stop, None)
        self.collection = (await self.send("alice", "policy"))["collection"]
        value = initial().document()
        value["version"] = 2
        del value["appearances"]
        value["boards"] = [
            dict(
                board=BOARD,
                board_id="synthetic-hardware",
                name="Synthetic board",
                location="Living room",
                device_type="Flagship",
                provider="Local",
                endpoint="http://192.0.2.1",
                appearance="Black",
                special_bit="Heart",
            )
        ]
        value["collection"] = self.collection
        value["quiet_hours"]["enabled"] = False
        value["quiet_hours"]["time_zone"] = "UTC"
        self.value = value
        settings = SharedSettings(json.dumps(value).encode())
        store = SharedSettingsStore(self.directory / "shared-settings", settings.context)
        await self.worker(partial(store.initialize, settings, BOARDS, ZONES))
        self.library.shared_settings = SimpleNamespace(host=SharedSettingsHost(store, self.worker))
        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))

        async def stop():
            pass

        self.library.board_provisioning = SimpleNamespace(
            host=SimpleNamespace(current_bindings=lambda: self.binding, begin_close=live, stop=stop)
        )
        self.sends, self.captures = [], []
        self.before_send = None
        self.after_send = None
        self.uncertain = False
        self.history = PublishHistory(None, "synthetic", lambda: "Synthetic", "physical")

        async def publish(message, *, admission, **options):
            if self.before_send is not None:
                await self.before_send()
            admission()
            self.sends.append((message, options, PUBLICATION_ACTOR.get()))
            self.captures.append(self.history.prepare(message))
            if self.after_send is not None:
                await self.after_send()
            if self.uncertain:
                raise OSError("Synthetic uncertain acknowledgement")

        self.target = SimpleNamespace(closed=False, async_publish=publish)
        self.host = self.library.connected_library.publications
        self.host.resolve = lambda native: self.target if native == "synthetic" else None
        self.tick = 0
        self.host.timer = lambda: self.tick
        self.host.clock = lambda: datetime(2026, 10, 30, 12, tzinfo=UTC)

    async def send(self, caller, op, **values):
        if op.startswith("publish_"):
            values.setdefault("collection", self.collection)
        result = await self.library.connected_library.request(
            self.actors[caller], json.dumps(dict(version=2, op=op, **values)), live
        )
        return json.loads(result)["result"]

    async def test_note_favorite_requires_admin_and_rechecks_at_commit(self):
        test = self

        class RevocationStore(MemoryStore):
            async def async_save_with_history(self, data, captures, *, before_commit):
                def revoke():
                    current = test.roles.read()
                    group = current["computers"]["admin"]["group"]
                    test.roles.set_role(current["revision"], group, "User", before_commit=live)
                    before_commit()

                await test.worker(revoke)
                await self.async_save(data)

        storage = RevocationStore()
        self.library.note_playground = NotePlayground(storage)
        target = dict(collection=self.collection, product="Note", target=TARGET_ID)
        identity = dict(**target, operation=str(uuid4()))
        self.assertFalse((await self.send("alice", "target_current", **target))["favorite"])
        for actor in ("alice", "owner"):
            for op, fields in (
                ("board_settings_update", dict(revision="0", favorite=True)),
                ("board_settings_original", {}),
            ):
                with (
                    self.subTest(actor=actor, op=op),
                    self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
                ):
                    await self.send(actor, op, **identity, **fields)
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            await self.send(
                "admin", "board_settings_update", **identity, revision="0", favorite=True
            )
        self.assertIsNone(storage.data)

    async def test_controller_recovers_its_note_preference_via_the_device_management_rule(self):
        test = self

        class TransactionalStore(MemoryStore):
            async def async_save_with_history(self, data, captures, *, before_commit):
                await test.worker(before_commit)
                await self.async_save(data)

        self.library.note_playground = NotePlayground(TransactionalStore())
        identity = dict(
            collection=self.collection, product="Note", target=TARGET_ID, operation=str(uuid4())
        )
        applied = await self.send(
            "controller", "board_settings_update", **identity, revision="0", favorite=True
        )
        self.assertTrue(applied["favorite"])
        self.assertTrue(applied["receipt"]["committed"])
        self.assertEqual(
            applied, await self.send("controller", "board_settings_original", **identity)
        )
        separate_actor = await self.send("admin", "board_settings_original", **identity)
        self.assertIsNone(separate_actor["receipt"])

        admin_change = identity | {"operation": str(uuid4())}
        saved = await self.send(
            "admin", "board_settings_update", **admin_change, revision="1", favorite=False
        )

        def demote():
            roles = self.roles.read()
            group = roles["computers"]["admin"]["group"]
            self.roles.set_role(roles["revision"], group, "User", before_commit=live)

        await self.worker(demote)
        self.assertEqual(saved, await self.send("admin", "board_settings_original", **admin_change))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "board_settings_original", **identity)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send(
                "admin", "board_settings_update", **admin_change, revision="2", favorite=True
            )

    async def prepare(self, actor="alice", **values):
        return await self.send(
            actor,
            "publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            message=self.message,
            options=values or {},
        )

    async def execute(self, receipt, actor="alice", confirmed=False):
        return await self.send(
            actor,
            "publish_execute",
            operation=receipt["operation"],
            permit=receipt["permit"],
            confirmed=confirmed,
        )

    async def original(self, receipt, actor="alice"):
        return await self.send(
            actor, "publish_original", operation=receipt["operation"], permit=receipt["permit"]
        )

    async def test_author_is_captured_before_source_deletion_independently_of_publisher(self):
        source = await self.worker(partial(self.create_source_for_attribution))
        prepared = await self.send(
            "bob",
            "publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            message=self.message,
            options={},
            source_id=source["id"],
        )
        await self.worker(partial(self.execute_library_delete, source))
        result = await self.execute(prepared, "bob")
        self.assertEqual(result["state"], "published")
        self.assertEqual(self.captures[0].actor_id, computer_actor("bob"))
        self.assertEqual(self.captures[0].saver, (computer_actor("alice"), source["captured_utc"]))
        persisted = await self.worker(partial(self.persisted_history, self.captures[0]))
        self.assertEqual(persisted["author"], "Publisher")
        self.assertEqual(persisted["last_saver"]["name"], "Saver")
        self.assertEqual(persisted["last_saver"]["saved_utc"], source["captured_utc"])

    def execute_library_change(self, command, args):
        prepared, generation = ConnectedLibraryFixture.prepare(self, "alice", command, args)
        return self.request(
            "alice",
            "execute",
            command=command,
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )

    def create_source_for_attribution(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        result = self.execute_library_change(
            "create",
            dict(
                name="Saved source",
                category_id=SAVED_CATEGORY_ID,
                message=self.message,
                private=False,
            ),
        )
        return self.request("alice", "get", identity=result["references"][0][0])

    def execute_library_delete(self, source):
        self.execute_library_change("delete", self.item_arguments(source))

    def persisted_history(self, capture):
        from custom_components.vestahome.attribution_requests import history
        from custom_components.vestahome.attribution_store import AttributionStore
        from custom_components.vestahome.domain.publication import PublishStatus
        from custom_components.vestahome.history_repository import HistoryRepository
        from custom_components.vestahome.library_service import _history_request

        store = HistoryRepository(self.directory / "attributed-history.sqlite3")
        store.create()
        attribution = AttributionStore(self.directory / "history-attribution.sqlite3")
        history(lambda: store.append(capture, PublishStatus.ACKNOWLEDGED, 0), attribution, capture)
        return json.loads(
            _history_request(
                store,
                '{"op":"list"}',
                attribution,
                lambda actor: {
                    "name": "Saver" if actor == computer_actor("alice") else "Publisher",
                    "accent": None,
                },
                include_saver=True,
            )
        )["entries"][0]

    async def test_prepare_has_no_side_effect_and_execute_preserves_original_publisher(self):
        first = await self.prepare(strategy="row", step_size=2)
        self.assertEqual(self.sends, [])
        result = await self.execute(first)
        self.assertEqual(result["state"], "published")
        self.assertEqual(
            self.sends[0][1:], ({"strategy": "row", "step_size": 2}, computer_actor("alice"))
        )
        self.assertEqual(self.captures[0].actor_id, computer_actor("alice"))
        self.assertIsNone(PUBLICATION_ACTOR.get())
        second = await self.prepare("bob")
        await self.execute(second, "bob")
        self.assertEqual(
            [record.actor_id for record in self.captures],
            [computer_actor("alice"), computer_actor("bob")],
        )
        self.assertEqual((await self.original(first))["state"], "published")
        self.assertEqual(len(self.captures), 2)

    async def test_duplicate_concurrent_execution_cannot_dispatch_twice(self):
        receipt = await self.prepare()
        results = await asyncio.gather(self.execute(receipt), self.execute(receipt))
        self.assertTrue(all(row["state"] in {"published", "publishing"} for row in results))
        await self.execute(receipt)
        self.assertEqual(len(self.sends), 1)

    async def test_lost_reply_retains_original_without_replaying(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def after():
            started.set()
            await release.wait()

        self.after_send = after
        receipt = await self.prepare()
        task = asyncio.create_task(self.execute(receipt))
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual((await self.original(receipt))["state"], "publishing")
        release.set()
        await self.host.close()
        # Reopen the publication owner with an empty permit cache.
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        self.assertEqual((await self.original(receipt))["state"], "published")
        self.assertEqual((await self.execute(receipt))["state"], "published")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(receipt, "bob")
        self.assertEqual(len(self.sends), 1)

    async def test_uncertain_delivery_is_retained_and_never_resent(self):
        self.uncertain = True
        receipt = await self.prepare()
        self.assertEqual((await self.execute(receipt))["state"], "uncertain")
        self.assertEqual((await self.execute(receipt))["state"], "uncertain")
        self.assertEqual(len(self.sends), 1)

    async def test_actor_bound_original_and_expiry_and_missing_permit(self):
        receipt = await self.prepare()
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(receipt, "bob")
        self.tick = 31
        self.assertEqual((await self.execute(receipt))["state"], "expired")
        self.assertIsNone(await self.original(dict(receipt, permit=str(uuid4()))))
        self.assertEqual(self.sends, [])

    async def test_virtual_note_requires_the_same_quiet_review_and_recovers_its_atomic_original(
        self,
    ):
        test = self

        class TransactionalStore(MemoryStore):
            async def async_save_with_history(self, data, captures, *, before_commit):
                await test.worker(before_commit)
                await self.async_save(data)

        self.library.note_playground = NotePlayground(TransactionalStore())
        value = json.loads(json.dumps(self.value))
        value["quiet_hours"]["enabled"] = True
        for day in value["quiet_hours"]["days"]:
            day.update(enabled=True, start_minute=480, end_minute=1080)
        policy = SharedSettings(json.dumps(value).encode())
        self.library.shared_settings.host.read = lambda _admission: asyncio.sleep(0, result=policy)
        frame = frame_with("A").to_data()
        operation = str(uuid4())
        prepare = dict(
            operation=operation,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            note_revision="0",
            message=dict(version=1, kind="board", product="Note", frame=frame),
            options={},
        )
        with self.assertRaisesRegex(LibraryError, "quiet_hours_active"):
            await self.send("alice", "publish_prepare", **prepare)
        receipt = await self.send("admin", "publish_prepare", **prepare)
        self.assertTrue(receipt["quiet_blocked"])
        request = dict(
            operation=operation,
            product="Note",
            target=TARGET_ID,
            revision="0",
            frame=frame,
            permit=receipt["permit"],
        )
        with self.assertRaisesRegex(LibraryError, "publication_confirmation_required"):
            await self.send("admin", "publish_execute", **request, confirmed=False)
        with self.assertRaisesRegex(LibraryError, "publication_changed"):
            await self.send("alice", "publish_execute", **request, confirmed=True)
        applied = await self.send("admin", "publish_execute", **request, confirmed=True)
        self.assertTrue(applied["receipt"]["committed"])
        original = await self.send(
            "admin", "publish_original", operation=operation, product="Note", target=TARGET_ID
        )
        self.assertEqual(original, applied)
        with self.assertRaisesRegex(LibraryError, "publication_changed"):
            await self.send("admin", "publish_execute", **request, confirmed=True)

    async def test_policy_and_binding_changes_fence_provider_admission(self):
        for change in ("settings", "binding", "backup", "role"):
            with self.subTest(change=change):
                receipt = await self.prepare()

                async def before(change=change):
                    if change == "settings":
                        self.library.shared_settings.host.execution_epoch += 1
                    elif change == "binding":
                        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))
                    elif change == "backup":
                        self.library.service.backup_paused = True
                    else:
                        self.roles.execution_epoch += 1

                self.before_send = before
                self.assertEqual((await self.execute(receipt))["state"], "blocked")
                self.library.service.backup_paused = False
        self.assertEqual(self.sends, [])

    async def test_quiet_hours_requires_admin_review_and_rechecks_time(self):
        value = json.loads(json.dumps(self.value))
        value["quiet_hours"]["enabled"] = True
        for day in value["quiet_hours"]["days"]:
            day.update(enabled=True, start_minute=480, end_minute=1080)
        policy = SharedSettings(json.dumps(value).encode())
        self.library.shared_settings.host.read = lambda _admission: asyncio.sleep(0, result=policy)
        with self.assertRaisesRegex(LibraryError, "quiet_hours_active"):
            await self.prepare()
        receipt = await self.prepare("admin")
        self.assertTrue(receipt["quiet_blocked"])
        self.assertEqual((await self.execute(receipt, "admin"))["state"], "blocked")
        receipt = await self.prepare("admin")
        self.assertEqual((await self.execute(receipt, "admin", True))["state"], "published")
        self.assertEqual(self.sends[-1][2], computer_actor("admin"))
        receipt = await self.prepare("admin")
        self.host.clock = lambda: datetime(2026, 10, 30, 19, tzinfo=UTC)
        self.assertEqual((await self.execute(receipt, "admin", True))["state"], "blocked")

    async def test_strict_wire_rejects_actor_spoofing_and_mutable_execute_fields(self):
        receipt = await self.prepare()
        for extra in ({"actor": "bob"}, {"message": self.message}, {"target": BOARD}):
            with self.assertRaises(LibraryError):
                await self.send(
                    "alice",
                    "publish_execute",
                    operation=receipt["operation"],
                    permit=receipt["permit"],
                    confirmed=False,
                    **extra,
                )
        with self.assertRaises(LibraryError):
            await self.prepare(strategy="not-a-strategy")
        self.assertEqual(self.sends, [])

    async def test_shutdown_and_unavailable_target_fail_closed(self):
        receipt = await self.prepare()
        self.target.closed = True
        self.assertEqual((await self.execute(receipt))["state"], "blocked")
        self.host.resolve = lambda _native: None
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await self.prepare()
        self.assertEqual(self.sends, [])
