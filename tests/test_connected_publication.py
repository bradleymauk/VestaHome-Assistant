"""Real connected authority/worker with synthetic boards and immutable History captures."""

import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from custom_components.vestahome.attribution_store import (
    PUBLICATION_ACTOR,
    AttributionStore,
)
from custom_components.vestahome.domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
)
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR, computer_actor
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.attribution_fixture import leave_one_attribution_slot
from tests.catalog_fixture import catalog_installation
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import MemoryStore, frame_with
from tests.test_shared_settings import BOARD, BOARDS, ZONES, initial


async def concurrent_review(case, actor, request):
    """Release two equivalent reviews first, then a conflicting one already in flight."""
    rendezvous = asyncio.Barrier(3)
    release = asyncio.Event()
    capture = case.host.capture_source_saver
    before = len(case.host.permits)

    async def hold(*args):
        saver = await capture(*args)
        await rendezvous.wait()
        if asyncio.current_task() is changed:
            await release.wait()
        return saver

    async def prepare(**changes):
        return await case.send(actor, "publish_prepare", **(request | changes))

    with patch.object(case.host, "capture_source_saver", hold):
        async with asyncio.timeout(5):
            changed = asyncio.create_task(prepare(options={"strategy": "column"}))
            try:
                first, second = await asyncio.gather(prepare(), prepare())
            finally:
                release.set()
            with case.assertRaisesRegex(LibraryError, "invalid_publication"):
                await changed
    case.assertEqual(first, second)
    case.assertEqual(first["state"], "prepared")
    case.assertEqual(len(case.host.permits), before + 1)
    case.assertEqual(await case.original(second, actor), first)
    return first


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
            catalog_installation(self.repository.database._path),
            self.worker,
            history=HistoryInstallation(self.directory / "publication.sqlite3"),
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

    async def test_current_and_observation_bind_typed_frames_and_only_refresh_on_request(self):
        self.forbid_collection_policy()
        self.target.data = LogicalMessage.blank()
        self.target.last_update_success = True
        self.target.async_request_refresh = AsyncMock()
        self.library.note_playground = NotePlayground(MemoryStore())
        for operation in ("target_current", "target_observed"):
            for identity in (BOARD, VIRTUAL_NOTE_PLAYBACK_TARGET_ID):
                with self.subTest(operation=operation, identity=identity):
                    request = dict(collection=self.collection, target=identity)
                    current = await self.send("alice", operation, **request)
                    expected = (
                        NoteMessage
                        if identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                        else LogicalMessage
                    )
                    self.assertEqual(current["message"], expected.blank().to_data())
                    self.assertEqual(current["target"], identity)
        self.target.async_request_refresh.assert_awaited_once()
        self.target.data = NoteMessage.blank()
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await self.send("alice", "target_observed", collection=self.collection, target=BOARD)
        self.assertEqual(self.sends, [])

    async def test_collection_replaced_during_current_retires_frame_permit_and_original(self):
        self.forbid_collection_policy()
        repository = self.library.connected_library.repository
        other = await self.worker(
            partial(self.create_repository, self.directory / "other.sqlite3", self.text)
        )
        self.target.data = LogicalMessage.blank()
        self.target.last_update_success = True
        receipt = await self.prepare()
        original = repository.database

        async def refresh():
            repository.database = other.database

        self.target.async_request_refresh = refresh
        try:
            with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                await self.send("alice", "target_current", collection=self.collection, target=BOARD)
            self.assertEqual((await self.execute(receipt))["state"], "blocked")
            with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                await self.original(receipt)
            with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                await self.execute(receipt)
        finally:
            repository.database = original
        self.assertEqual((await self.original(receipt))["state"], "blocked")
        self.assertEqual(self.sends, [])

    async def test_current_checks_selected_binding_without_rebuilding_catalog(self):
        self.target.data = LogicalMessage.blank()
        self.target.last_update_success = True
        sibling = str(uuid4())

        async def refresh():
            self.binding = BoardBindings(
                {BOARD: "synthetic", sibling: "other"}, frozenset({BOARD, sibling})
            )

        self.target.async_request_refresh = refresh
        with patch(
            "custom_components.vestahome.connected_targets.read",
            side_effect=AssertionError("Current must not require catalog presentation"),
        ):
            request = dict(collection=self.collection, target=BOARD)
            result = await self.send("alice", "target_current", **request)
            self.assertEqual(result["message"], self.target.data.to_data())
        self.assertEqual(self.sends, [])

    async def test_current_rejects_retired_authority_or_target_before_handoff(self):
        self.target.data = LogicalMessage.blank()
        self.target.last_update_success = True
        for change in ("binding", "closed", "role", "hidden"):
            with self.subTest(change=change):
                self.target.closed = False
                self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))
                scheduler = SimpleNamespace(
                    target_visible=lambda _native: True,
                    target_visibility_stamp=lambda _native: 1,
                )

                async def refresh(change=change, scheduler=scheduler):
                    if change == "binding":
                        self.binding = BoardBindings({BOARD: "other"}, frozenset({BOARD}))
                    elif change == "closed":
                        self.target.closed = True
                    elif change == "role":
                        self.roles.execution_epoch += 1
                    else:
                        scheduler.target_visible = lambda _native: False

                self.target.async_request_refresh = refresh
                with (
                    patch.object(self.library, "scheduler", scheduler),
                    self.assertRaises(LibraryError),
                ):
                    await self.send(
                        "alice", "target_current", collection=self.collection, target=BOARD
                    )
        self.assertEqual(self.sends, [])

    async def test_note_current_exposes_startup_without_a_second_preference_writer(self):
        storage = MemoryStore()
        self.library.note_playground = NotePlayground(storage)
        target = dict(collection=self.collection, product="Note", target=TARGET_ID)
        identity = dict(**target, operation=str(uuid4()))
        for operation in ("target_current", "target_observed"):
            current = await self.send(
                "alice",
                operation,
                collection=self.collection,
                target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            )
            self.assertEqual(set(current), {"format", "collection", "target", "message", "note"})
            self.assertEqual(current["target"], VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
            self.assertNotIn("favorite", current["note"])
        for actor in ("alice", "owner", "admin", "controller"):
            for op, fields in (
                ("board_settings_update", dict(revision="0", favorite=True)),
                ("board_settings_original", {}),
            ):
                with self.subTest(actor=actor, op=op), self.assertRaises(LibraryError):
                    await self.send(actor, op, **identity, **fields)
        self.assertIsNone(storage.data)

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
            actor,
            "publish_original",
            operation=receipt["operation"],
            permit=receipt["permit"],
        )

    def save_publication_source(self, product, note_frame=None):
        if product == "Flagship":
            return self.create_source_for_attribution()
        from custom_components.vestahome.domain._library_names import (
            SAVED_CATEGORY_ID,
        )

        context = self.request("alice", "policy")
        draft = dict(
            product=product,
            collection=context["collection"],
            generation=context["generation"],
            command="create",
            arguments=dict(
                name="Saved Note source",
                category_id=SAVED_CATEGORY_ID,
                message=note_frame or NoteMessage.blank().to_data(),
                private=False,
            ),
        )
        review = self.request("alice", "prepare", **draft)
        saved = self.request(
            "alice",
            "execute",
            **draft,
            token=review["token"],
            confirmed=review["confirmation_required"],
        )
        return self.request("alice", "get", product=product, identity=saved["references"][0][0])

    async def configure_physical_pair(self, send):
        from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
        from custom_components.vestahome.publication_activity import PublicationActivityDelivery
        from tests.test_publish_action_adapters import coordinator_type

        note = "55555555-5555-4555-8555-555555555555"
        profiles = self.value["boards"]
        profiles.append(
            dict(
                profiles[0],
                board=note,
                board_id="synthetic-note",
                name="Synthetic Note",
                device_type="Note",
                endpoint="http://192.0.2.2",
            )
        )
        await self.library.shared_settings.host.stop()
        settings = SharedSettings(json.dumps(self.value).encode())
        store = SharedSettingsStore(self.directory / "physical-pair", settings.context)
        self.binding = BoardBindings({BOARD: "flagship", note: "note"}, frozenset({BOARD, note}))
        await self.worker(partial(store.initialize, settings, self.binding.available, ZONES))
        self.library.shared_settings = SimpleNamespace(host=SharedSettingsHost(store, self.worker))

        service = self.library.service
        await self.worker(service._history.initialize)
        service.attribution_store = AttributionStore(self.directory / "attribution.sqlite3")
        await self.worker(service.attribution_store.initialize)
        entries, coordinators = {}, {}
        hass = SimpleNamespace(
            data={}, bus=Mock(), config_entries=SimpleNamespace(async_get_entry=entries.get)
        )
        service.publication_activity = PublicationActivityDelivery(
            hass, lambda: service._history.repository, self.worker
        )
        coordinator = coordinator_type(send)
        for profile in profiles:
            native = self.binding.native[profile["board"]]
            entries[native] = SimpleNamespace(
                entry_id=native,
                title=profile["name"],
                domain="vestahome",
                options={},
                data={"product": profile["device_type"]},
            )
            target = coordinator(hass, entries[native], native, history_owner=self.library)
            target._schedule_refresh = lambda: None
            target._async_readback = AsyncMock()
            self.addAsyncCleanup(target._history.async_close)
            coordinators[native] = target
        self.host.resolve = coordinators.get
        self.library.connected_rotations = ConnectedRotationHost(
            self.library.connected_library, coordinators.get
        )
        return coordinators

    async def reopen_physical_publications(self):
        await self.host.close()
        self.host = self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        service = self.library.service
        service.attribution_store = AttributionStore(self.directory / "attribution.sqlite3")
        service._history = HistoryInstallation(
            self.directory / "publication.sqlite3", attribution=service.attribution_store
        )
        await self.worker(service._history.validate_startup)
        return await self.worker(service._history.list_metadata)

    def physical_request(self, target, source=None):
        return dict(
            operation=str(uuid4()),
            target=target,
            message=self.message if target == BOARD else encode(NoteMessage.blank()),
            options={},
            **({"source_id": source["id"]} if source else {}),
        )

    async def physical_permit(self, target, actor, source=None):
        return await self.send(actor, "publish_prepare", **self.physical_request(target, source))

    async def test_simultaneous_physical_acknowledgements_both_survive_reopen(self):
        from custom_components.vestahome.board_settings_host import DATA_KEY as SETTINGS_KEY

        rendezvous = asyncio.Barrier(2)

        async def acknowledge(_hass, native, _message, **_options):
            self.sends.append(native)
            await rendezvous.wait()

        targets = await self.configure_physical_pair(acknowledge)
        aliases = {"flagship": "Gallery", "note": "Desk"}

        def lookup(identifier, entry_id):
            self.assertEqual(identifier, ("vestahome", entry_id))
            return SimpleNamespace(name_by_user=aliases[entry_id])

        devices = SimpleNamespace(async_get_device_by_identifier=lookup)
        targets["flagship"].hass.data[SETTINGS_KEY] = SimpleNamespace(
            management=SimpleNamespace(native=SimpleNamespace(devices=devices))
        )
        actors = {"flagship": "bob", "note": "admin"}
        sources, permits = {}, {}
        for board, native in self.binding.native.items():
            sources[native] = await self.worker(
                partial(self.save_publication_source, targets[native].product)
            )
            permits[native] = await concurrent_review(
                self, actors[native], self.physical_request(board, sources[native])
            )

        service = self.library.service
        with patch.object(
            service, "async_history_metadata", wraps=service.async_history_metadata
        ) as read:
            async with asyncio.timeout(5):
                receipts = await asyncio.gather(
                    *(self.execute(permit, actors[key]) for key, permit in permits.items())
                )
            self.assertEqual([row["state"] for row in receipts], ["published", "published"])
            read.assert_not_called()
        self.assertEqual([target.history_status for target in targets.values()], ["saved", "saved"])
        state, rows = await self.reopen_physical_publications()
        self.assertEqual(state.revision, 2)
        self.assertCountEqual([row.target_id for row in rows], targets)
        for row in rows:
            native = row.target_id
            self.assertEqual((row.source, row.product), ("physical", targets[native].product))
            self.assertEqual(row.target_name, aliases[native])
            record = await service.async_history_get(row.identity, state.revision)
            self.assertEqual(
                record.message, NoteMessage.blank() if native == "note" else LogicalMessage.blank()
            )
            resolve = partial(service.attribution_store.resolve, state.store_id)
            publisher = await self.worker(partial(resolve, "publish", row.identity))
            subject = row.identity + ":" + sources[native]["captured_utc"]
            author = await self.worker(partial(resolve, "history_saver", subject))
            self.assertEqual(publisher, computer_actor(actors[native]))
            self.assertEqual(author, computer_actor("alice"))
        for (native, permit), receipt in zip(permits.items(), receipts, strict=True):
            self.assertEqual(await self.original(permit, actors[native]), receipt)
            self.assertEqual(await self.execute(permit, actors[native]), receipt)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.original(permit, "alice")
        events = await self.worker(partial(service.publication_activity._read, 0))
        self.assertCountEqual([event.entry_id for _, event in events], targets)
        self.assertEqual(len({event.identity for _, event in events}), 2)
        self.assertEqual(await service.async_history_metadata(), (state, rows))
        self.assertCountEqual(self.sends, targets)

    async def test_last_attribution_slot_cannot_partially_settle_either_physical_product(self):
        send = AsyncMock()
        targets = await self.configure_physical_pair(send)
        service = self.library.service
        permits = {}
        for board, native in self.binding.native.items():
            source = await self.worker(
                partial(self.save_publication_source, targets[native].product)
            )
            permits[native] = await self.physical_permit(board, "bob", source)
        await self.worker(partial(leave_one_attribution_slot, service.attribution_store))
        before = await self.worker(service.attribution_store.snapshot)
        for native, permit in permits.items():
            with self.subTest(native=native):
                # The publisher fits, but the independent saver cannot. Only
                # the pre-send claim may survive the failed settlement.
                receipt = await self.execute(permit, "bob")
                self.assertEqual(receipt["state"], "uncertain")
                self.assertEqual(targets[native].history_status, "failed")
        self.assertEqual(service.state, "ready")
        diagnostics = await service.async_storage_diagnostics()
        self.assertEqual(diagnostics["attribution"], {"used": 19_999, "limit": 20_000})
        self.assertIsInstance(diagnostics["versions"]["attribution"], int)
        self.assertGreater(diagnostics["stores"]["attribution"], 0)
        state, rows = await self.reopen_physical_publications()
        self.assertEqual((state.revision, len(rows)), (0, 0))
        self.assertEqual(await self.worker(service.attribution_store.snapshot), before)
        self.assertFalse(await self.worker(partial(service.publication_activity._read, 0)))
        for permit in permits.values():
            self.assertEqual(await self.original(permit, "bob"), dict(permit, state="uncertain"))
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.original(permit, "alice")
        self.assertEqual(send.await_count, len(permits))

    async def test_failed_physical_settlement_preserves_claim_without_resending(self):
        from custom_components.vestahome import (
            history_publication,
            history_repository,
            publication_activity,
        )

        send = AsyncMock()
        targets = await self.configure_physical_pair(send)
        service = self.library.service
        source = await self.worker(partial(self.save_publication_source, "Flagship"))
        for attempt, (owner, method, action) in enumerate(
            (
                (history_repository, "insert_history_entry", None),
                (history_repository.HistoryRepository, "_advance", None),
                (publication_activity, "append", None),
                (history_publication, "settle_permit", None),
                (AttributionStore, "write", "publish"),
                (AttributionStore, "write", "history_saver"),
                (history_repository.HistoryRepository, "_before_commit", None),
                (history_repository.HistoryRepository, "_after_commit", None),
            ),
            start=1,
        ):
            with self.subTest(step=method, action=action):
                permit = await self.physical_permit(BOARD, "bob", source)
                original = getattr(owner, method)
                injected = []

                def fail_after(*args, original=original, action=action, injected=injected):
                    result = original(*args)
                    if action is None or args[2] == action:
                        injected.append(True)
                        raise OSError("synthetic settlement fault")
                    return result

                with patch.object(owner, method, autospec=True, side_effect=fail_after):
                    self.assertEqual((await self.execute(permit, "bob"))["state"], "uncertain")
                self.assertEqual(injected, [True])
                self.assertEqual(targets["flagship"].history_status, "failed")
                committed = method == "_after_commit"
                state, rows = await self.reopen_physical_publications()
                count = int(committed)
                self.assertEqual((state.revision, len(rows)), (count, count))
                stamps = await self.worker(service.attribution_store.snapshot)
                self.assertEqual(len(stamps), count * 2)
                events = await self.worker(partial(service.publication_activity._read, 0))
                self.assertEqual([event.entry_id for _, event in events], ["flagship"] * count)
                expected = dict(permit, state="published" if committed else "uncertain")
                self.assertEqual(await self.original(permit, "bob"), expected)
                self.assertEqual(await self.execute(permit, "bob"), expected)
                self.assertEqual(send.await_count, attempt)

    async def test_physical_flagship_settles_history_attribution_and_original_together(
        self,
    ):
        await self.verify_physical_settlement("Flagship")

    async def test_physical_note_settles_history_attribution_and_original_together(
        self,
    ):
        await self.verify_physical_settlement("Note")

    async def verify_physical_settlement(self, product):
        send = AsyncMock()
        targets = await self.configure_physical_pair(send)
        native = product.lower()
        board = next(key for key, value in self.binding.native.items() if value == native)
        bus = targets[native].hass.bus
        history = await self.worker(lambda: self.host.history.repository)
        attribution = self.library.service.attribution_store
        source = await self.worker(partial(self.save_publication_source, product))
        stable = await self.physical_permit(board, "bob", source)
        history_type = type(self.host.history)
        retain = history_type.retain_publication_original
        retained = []

        def count_retention(history, actor, receipt, *, first, before_commit=None):
            retained.append(first)
            return retain(history, actor, receipt, first=first, before_commit=before_commit)

        with patch.object(history_type, "retain_publication_original", count_retention):
            settled = await self.execute(stable, "bob")
            self.assertEqual(settled["state"], "published")
        self.assertEqual(retained, [True])
        await self.check_publication_readback("bob", settled)

        def publishes():
            return [
                call
                for call in bus.async_fire.call_args_list
                if call.args[0] == "vestahome_published"
            ]

        self.assertEqual(len(publishes()), 1)
        unknown = await self.physical_permit(board, "bob")
        with patch.object(history, "_before_commit", side_effect=OSError("rollback")):
            self.assertEqual((await self.execute(unknown, "bob"))["state"], "uncertain")
        metadata, rows = await self.worker(history.list_metadata)
        self.assertEqual(len(rows), 1)
        self.assertEqual((await self.original(unknown, "bob"))["state"], "uncertain")
        self.assertEqual(len(publishes()), 1)
        self.assertEqual(
            await self.worker(
                partial(attribution.resolve, metadata.store_id, "publish", rows[0].identity)
            ),
            computer_actor("bob"),
        )
        self.assertEqual(
            await self.worker(
                partial(
                    attribution.resolve,
                    metadata.store_id,
                    "history_saver",
                    rows[0].identity + ":" + source["captured_utc"],
                )
            ),
            computer_actor("alice"),
        )
        lost = await self.physical_permit(board, "bob", source)
        with patch.object(history, "_after_commit", side_effect=OSError("lost worker reply")):
            self.assertEqual((await self.execute(lost, "bob"))["state"], "uncertain")
        _, settled_rows = await self.reopen_physical_publications()
        attribution = self.library.service.attribution_store
        original = await self.original(lost, "bob")
        self.assertEqual(original["state"], "published")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(lost, "alice")
        self.assertEqual(await self.execute(lost, "bob"), original)
        fields = dict(
            operation=lost["operation"],
            target=board,
            message=self.message if product == "Flagship" else encode(NoteMessage.blank()),
            options={},
            source_id=source["id"],
        )
        self.assertEqual(await self.send("bob", "publish_prepare", **fields), original)
        for change in [dict(options={"strategy": "column"}), dict(source_id=str(uuid4()))]:
            with self.assertRaisesRegex(LibraryError, "invalid_publication"):
                await self.send("bob", "publish_prepare", **(fields | change))
        self.assertEqual((await self.original(unknown, "bob"))["state"], "uncertain")
        self.assertEqual(len(settled_rows), 2)
        lost_identity = next(row.identity for row in settled_rows if row != rows[0])
        self.assertEqual(
            await self.worker(
                partial(attribution.resolve, metadata.store_id, "publish", lost_identity)
            ),
            computer_actor("bob"),
        )
        self.assertEqual(
            await self.worker(
                partial(
                    attribution.resolve,
                    metadata.store_id,
                    "history_saver",
                    lost_identity + ":" + source["captured_utc"],
                )
            ),
            computer_actor("alice"),
        )
        self.assertEqual(send.await_count, 3)

    async def test_author_is_captured_before_source_deletion_independently_of_publisher(
        self,
    ):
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
        from custom_components.vestahome.history_wire import dispatch

        store = HistoryRepository(self.directory / "attributed-publication.sqlite3")
        store.create()
        attribution = AttributionStore(self.directory / "history-attribution.sqlite3")
        history(
            lambda: store.append(capture, PublishStatus.ACKNOWLEDGED, 0),
            attribution,
            capture,
        )
        return json.loads(
            dispatch(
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

    async def test_prepare_has_no_side_effect_and_execute_preserves_original_publisher(
        self,
    ):
        first = await self.prepare(strategy="row", step_size=2)
        self.assertEqual(self.sends, [])
        result = await self.execute(first)
        self.assertEqual(result["state"], "published")
        self.assertEqual(
            self.sends[0][1:],
            ({"strategy": "row", "step_size": 2}, computer_actor("alice")),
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

    async def test_source_race_cannot_exceed_capacity_or_reissue_an_evicted_original(self):
        source = await self.worker(self.create_source_for_attribution)
        capture = self.host.capture_source_saver
        self.uncertain = True
        unknown = await self.prepare()
        self.assertEqual((await self.execute(unknown))["state"], "uncertain")
        self.uncertain = False
        for _ in range(126):
            await self.prepare()
        self.assertEqual(len(self.host.permits), 127)
        rendezvous = asyncio.Barrier(2)

        async def race(*args):
            saver = await capture(*args)
            await rendezvous.wait()
            return saver

        with patch.object(self.host, "capture_source_saver", race):
            async with asyncio.timeout(5):
                results = await asyncio.gather(
                    *(self.physical_permit(BOARD, "alice", source) for _ in range(2)),
                    return_exceptions=True,
                )
        self.assertCountEqual(
            [row.code if isinstance(row, LibraryError) else row["state"] for row in results],
            ["prepared", "publication_capacity"],
        )
        self.assertEqual(len(self.host.permits), 128)
        permit = next(row for row in results if isinstance(row, dict))
        captured, release = asyncio.Event(), asyncio.Event()

        async def hold(*args):
            saver = await capture(*args)
            captured.set()
            await release.wait()
            return saver

        # The winner commits and is evicted while its retry awaits attribution.
        request = self.physical_request(BOARD, source) | {"operation": permit["operation"]}
        with patch.object(self.host, "capture_source_saver", hold):
            delayed = asyncio.create_task(self.send("alice", "publish_prepare", **request))
            await asyncio.wait_for(captured.wait(), 5)
        try:
            published = await self.execute(permit)
            self.assertEqual(published["state"], "published")
            await self.prepare()
            self.assertNotIn(permit["permit"], self.host.permits)
        finally:
            release.set()
        self.assertEqual(await delayed, published)
        self.assertEqual(await self.original(permit), published)
        self.assertEqual(await self.execute(permit), published)
        self.assertIn(unknown["permit"], self.host.permits)
        self.assertEqual((await self.execute(unknown))["state"], "uncertain")
        self.assertEqual(len(self.sends), 2)

    async def test_cancelled_invalid_or_revoked_review_never_reserves_a_permit(self):
        source = await self.worker(self.create_source_for_attribution)
        request = self.physical_request(BOARD, source)
        capture = self.host.capture_source_saver
        captured = asyncio.Event()

        async def hold(*args):
            await capture(*args)
            captured.set()
            await asyncio.Event().wait()

        with patch.object(self.host, "capture_source_saver", hold):
            task = asyncio.create_task(self.send("alice", "publish_prepare", **request))
            await asyncio.wait_for(captured.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        with self.assertRaisesRegex(LibraryError, "item_missing|item_gone"):
            await self.send(
                "controller", "publish_prepare", **(request | {"source_id": str(uuid4())})
            )

        async def retire(*args):
            saver = await capture(*args)
            self.roles.execution_epoch += 1
            return saver

        with patch.object(self.host, "capture_source_saver", retire):
            with self.assertRaisesRegex(LibraryError, "publication_changed"):
                await self.send("alice", "publish_prepare", **request)
        self.assertEqual(self.host.permits, {})
        self.assertEqual(self.sends, [])

    async def test_lost_reply_retains_original_without_replaying(self):
        self.forbid_collection_policy()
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

        async def verify_claim_before_delivery():
            self.assertEqual(self.sends, [])
            reopened = HistoryInstallation(self.directory / "publication.sqlite3")
            original = await self.worker(
                partial(reopened.read_publication_original, receipt["operation"])
            )
            self.assertEqual(original["receipt"]["permit"], receipt["permit"])
            self.assertEqual(original["receipt"]["state"], "uncertain")

        self.before_send = verify_claim_before_delivery
        self.assertEqual((await self.execute(receipt))["state"], "uncertain")
        self.assertEqual((await self.execute(receipt))["state"], "uncertain")
        self.assertEqual(len(self.sends), 1)

    async def test_actor_bound_original_and_expiry_and_missing_permit(self):
        request = self.physical_request(BOARD)
        receipt = await self.send("alice", "publish_prepare", **request)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(receipt, "bob")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("bob", "publish_prepare", **request)
        self.tick = 30
        expired = receipt | {"state": "expired"}
        self.assertEqual(await self.send("alice", "publish_prepare", **request), expired)
        self.assertEqual(await self.original(receipt), expired)
        self.assertEqual((await self.execute(receipt))["state"], "expired")
        self.assertIsNone(await self.original(dict(receipt, permit=str(uuid4()))))
        self.assertEqual(self.sends, [])

    async def test_controller_history_uses_assistant_without_sharing_original_authority(self):
        self.library.note_playground = NotePlayground(MemoryStore())
        for actor, expected in (
            ("controller", ASSISTANT_ACTOR),
            ("alice", computer_actor("alice")),
        ):
            flagship = await self.prepare(actor)
            note = await self.send(
                actor,
                "publish_prepare",
                operation=str(uuid4()),
                target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                note_revision="0",
                message=dict(
                    version=1, kind="board", product="Note", frame=frame_with("A").to_data()
                ),
                options={},
            )
            for receipt in (flagship, note):
                permit = self.host.permits[receipt["permit"]]
                self.assertEqual(permit["publisher"], expected)
                self.assertEqual(permit["actor"], self.actors[actor].digest)

    async def test_virtual_note_requires_the_same_quiet_review_and_recovers_its_atomic_original(
        self,
    ):
        from custom_components.vestahome.activity import CONTEXT, SOURCE

        committed = asyncio.Event()
        release = asyncio.Event()
        writes = []
        activity = []

        history = HistoryInstallation(self.directory / "publication.sqlite3")
        await self.worker(history.initialize)
        schedules = ScheduleStore(self.directory / "publication.sqlite3", history=history)
        await self.worker(schedules.initialize)
        storage = NoteHistoryStore(
            await self.worker(lambda: history.repository), schedules, execute=self.worker
        )
        await self.worker(storage.initialize_note_target)
        save = storage.async_save_with_history

        async def hold_reply(data, captures, **options):
            await save(data, captures, **options)
            writes.append(captures)
            committed.set()
            await release.wait()

        storage.async_save_with_history = hold_reply
        self.library.note_playground = NotePlayground(
            storage, activity=lambda kind, **details: activity.append((kind, details))
        )
        value = json.loads(json.dumps(self.value))
        value["quiet_hours"]["enabled"] = True
        for day in value["quiet_hours"]["days"]:
            day.update(enabled=True, start_minute=480, end_minute=1080)
        policy = SharedSettings(json.dumps(value).encode())
        self.library.shared_settings.host.read = lambda _admission: asyncio.sleep(0, result=policy)
        frame = frame_with("A").to_data()
        source = await self.worker(partial(self.save_publication_source, "Note", frame))
        transition = {
            "strategy": "reverse-column",
            "step_interval_ms": 45,
            "step_size": 4,
        }
        operation = str(uuid4())
        prepare = dict(
            operation=operation,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            note_revision="0",
            message=dict(version=1, kind="board", product="Note", frame=frame),
            source_id=source["id"],
            options=transition,
        )
        with self.assertRaisesRegex(LibraryError, "quiet_hours_active"):
            await self.send("alice", "publish_prepare", **prepare)
        receipt = await concurrent_review(self, "admin", prepare)
        self.assertTrue(receipt["quiet_blocked"])
        blocked = await self.send(
            "admin", "publish_prepare", **(prepare | {"operation": str(uuid4())})
        )
        self.assertEqual((await self.execute(blocked, "admin"))["state"], "blocked")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.execute(receipt, "alice", confirmed=True)
        context = object()
        context_token, source_token = CONTEXT.set(context), SOURCE.set("script")
        try:
            execution = asyncio.create_task(self.execute(receipt, "admin", confirmed=True))
        finally:
            SOURCE.reset(source_token)
            CONTEXT.reset(context_token)
        try:
            await asyncio.wait_for(committed.wait(), 5)
            execution.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await execution
            retained = self.host.permits[receipt["permit"]]["task"]
            self.assertFalse(retained.done())
        finally:
            release.set()
        await retained
        await self.check_publication_readback("admin", dict(receipt, state="published"))
        await self.host.close()
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        observed = await self.send(
            "admin",
            "target_observed",
            collection=self.collection,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        self.assertEqual(observed["message"], frame)
        self.assertEqual(observed["note"]["revision"], 1)
        self.assertEqual(observed["note"]["rotation_transition"], transition)
        original = await self.original(receipt, "admin")
        self.assertEqual(original, receipt | {"state": "published"})
        self.assertEqual(await self.execute(receipt, "admin", confirmed=True), original)
        for change in [dict(options={}), dict(note_revision="1")]:
            with self.assertRaisesRegex(LibraryError, "invalid_publication"):
                await self.send("admin", "publish_prepare", **(prepare | change))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(receipt | {"permit": str(uuid4())}, "admin")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(receipt, "alice")
        self.assertEqual(len(writes), 1)
        self.assertEqual(len(writes[0]), 1)
        self.assertEqual(writes[0][0].actor_id, computer_actor("admin"))
        self.assertEqual(activity, [("published", {"source": "script", "context": context})])

        await self.library.note_playground.set_preferences(1, visible=False)
        current = {"collection": self.collection, "target": VIRTUAL_NOTE_PLAYBACK_TARGET_ID}
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await self.send("admin", "target_current", **current)
        recovery = current | {"operation": operation, "permit": receipt["permit"]}
        hidden = await self.send("admin", "target_current", **recovery)
        self.assertEqual(hidden["message"], NoteMessage.blank().to_data())
        self.assertEqual(hidden["note"], {"revision": 2, "visible": False})
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", "target_current", **recovery)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "target_current", **(recovery | {"permit": str(uuid4())}))
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            await self.send("admin", "target_current", **(recovery | {"collection": str(uuid4())}))
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await self.send("admin", "target_current", **(recovery | {"operation": str(uuid4())}))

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

    async def test_reopened_native_board_does_not_reuse_reviewed_visibility(self):
        visibility_epoch = 0
        scheduler = SimpleNamespace(
            target_visible=lambda _native: True,
            target_visibility_stamp=lambda _native: visibility_epoch,
        )
        with patch.object(self.library, "scheduler", scheduler):
            receipt = await self.prepare()

            async def hide_and_show():
                nonlocal visibility_epoch
                visibility_epoch += 2

            self.before_send = hide_and_show
            self.assertEqual((await self.execute(receipt))["state"], "blocked")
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
