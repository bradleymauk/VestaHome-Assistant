"""Owned import over real shared SQL and native metadata, fake HA creation/network."""

import ast
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import DATA_KEY, BoardSettingsHost
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.connected_library_wire import parse as parse_connected
from custom_components.vestahome.domain.configuration import ConnectionDraft
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.native_board_configuration import configuration_admission
from custom_components.vestahome.physical_import import (
    OPTION,
    PhysicalBoardImport,
    reserve_flow,
    take_flow,
)
from custom_components.vestahome.physical_import_wire import parse
from custom_components.vestahome.shared_board_application import PENDING
from tests import test_connected_board_settings as settings_tests
from tests.test_board_management import native_fixture
from tests.test_board_setup import flow_fixture
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class PhysicalImportFixture(ConnectedLibraryFixture):
    loop_factory = PollingWorkerLoop
    asyncSetUp = settings_tests.ConnectedBoardSettingsTests.asyncSetUp
    worker = settings_tests.ConnectedBoardSettingsTests.worker
    send = settings_tests.ConnectedBoardSettingsTests.send
    call = settings_tests.ConnectedBoardSettingsTests.call
    initialize = settings_tests.ConnectedBoardSettingsTests.initialize
    setup_settings = settings_tests.ConnectedBoardSettingsTests.setup_settings

    async def setup_import(self, *, playground_only=False):
        self.setup_settings()
        self.library.service._history = HistoryInstallation(self.directory / "publication.sqlite3")
        self.hardware, self.entries, self.devices = native_fixture()
        self.entries.entry.data = dict(
            board_id="hardware-board", origin="http://192.0.2.1", api_key="existing-private-key"
        )
        self.entries.entry.options = dict(setup_appearance="Black")
        self.entries.entry.title = "Shared board"
        self.devices.device.area_id = "area-a"
        self.device_rows = {"board-a": self.devices.device}
        self.devices.async_get_device_by_identifier = lambda _identifier, key: self.device_rows.get(
            key
        )
        self.library.connected_board_settings.capture = self.capture
        self.library.connected_board_settings.rooms = lambda: dict(
            floors=[],
            rooms=[
                dict(id="area-a", name="Living room", floor=None, icon=None),
                dict(id="area-b", name="Office", floor=None, icon=None),
            ],
        )
        self.coordinators = {"board-a": SimpleNamespace(closed=False, virtual=False)}
        self.library.connected_library.publications.resolve = self.coordinators.get
        self.importer = self.library.physical_board_import = PhysicalBoardImport(
            self.library, self.hardware
        )
        self.native_store = BoardSettingsStore(self.directory)
        native_owner = BoardSettingsHost(self.native_store)
        transaction = CombinedBoardSave(self.native_store, self.worker, self.hardware)
        native_owner.management = BoardManagement(native_owner, transaction, self.hardware)
        self.hardware.hass.data = {DATA_KEY: native_owner}
        if playground_only:
            from custom_components.vestahome.playground_presentation import playground_note_device

            self.entries.entry.title = "Playground"
            self.entries.entry.data = {"playground": True}
            self.entries.entry.options = {}
            self.coordinators["board-a"].virtual = True
            note = playground_note_device()[0]
            self.device_rows[note] = SimpleNamespace(id="native-note", area_id="area-b")

            def device(identifier, key):
                if identifier == ("vestahome", note) and key == self.entries.entry.entry_id:
                    return self.device_rows[note]
                return self.device_rows.get(key) if identifier == ("vestahome", key) else None

            self.devices.async_get_device_by_identifier = device
        await native_owner.read()
        await self.initialize()
        self.collection = (await self.send("alice", "policy"))["collection"]
        self.source = dict(
            board_id="second-hardware",
            name="Second board",
            location="Office",
            endpoint="http://192.0.2.2",
            appearance="White",
            special_bit="Degree",
            room=None,
            room_selection="unresolved",
        )
        self.creations = []

        async def flow(_domain, *, context, data):
            self.assertIsNone(data)
            self.assertNotIn("synthetic-source-key", json.dumps(context))
            supplied = take_flow(self.hardware.hass, context["vestahome_import_permit"])
            await supplied.verify(supplied.admission)
            data = supplied.payload
            self.creations.append(data)
            profile = data["profile"]
            entry = SimpleNamespace(
                entry_id="created-board",
                title=profile["name"],
                domain="vestahome",
                data=dict(
                    board_id=profile["board_id"],
                    origin=profile["endpoint"],
                    product=profile.get("device_type", "Flagship"),
                    api_key=data["credential"]["local_api_key"],
                ),
                options={
                    OPTION: [data["receipt"]],
                    PENDING: True,
                    "setup_appearance": profile["appearance"],
                    "special_bit": profile["special_bit"],
                },
                pref_disable_polling=False,
                modified_at=0,
            )
            self.entries.rows[entry.entry_id] = entry
            self.device_rows[entry.entry_id] = SimpleNamespace(
                id="created-device",
                area_id=None if profile["room"] is None else profile["room"]["id"],
            )
            return dict(type="create_entry", result=entry)

        async def reload(key):
            self.coordinators[key] = SimpleNamespace(
                closed=False,
                virtual=False,
                product=self.entries.rows[key].data.get("product", "Flagship"),
            )
            self.entries.reloads.append(key)
            return True

        self.entries.flow = SimpleNamespace(async_init=flow)
        self.entries.async_reload = reload

    def capture(self):
        names = {row["area_id"]: row["name"] for row in self.hardware.areas()}
        return [
            dict(
                native=row.entry_id,
                board_id=row.board_id,
                name=row.name,
                location=names.get(row.area_id, "Not set"),
                endpoint=row.origin,
                appearance=self.hardware.appearance(row.entry_id),
                special_bit=row.special_bit,
                provider="Local",
                device_type=row.product,
            )
            for row in self.hardware.capture()
            if not row.virtual
        ]

    async def review(self, actor="alice", operation=None, profile=None):
        return await self.send(
            actor,
            "physical_board_import_review",
            collection=self.collection,
            operation=operation or str(uuid4()),
            profile=profile or self.source,
        )

    async def commit(self, reviewed, actor="alice", credential="synthetic-source-key"):
        with patch("custom_components.vestahome.board_native.apply_initial_settings"):
            return await self.send(
                actor,
                "physical_board_import_commit",
                collection=self.collection,
                operation=reviewed["operation"],
                review=reviewed["review"],
                profile=reviewed["profile"],
                credential=None
                if credential is None
                else dict(local_api_key=credential, enablement_token=None),
            )

    async def reject_replaced_collection(self, owner, method, request, *, at=None):
        """Replace only the Library while the actual native operation is suspended."""
        repository = self.library.connected_library.repository
        other = await self.worker(
            lambda: self.create_repository(self.directory / f"{uuid4()}.sqlite3", self.text)
        )
        entered, release = asyncio.Event(), asyncio.Event()
        original = getattr(owner, method)

        async def held(*args, **kwargs):
            if at is None or at(*args):
                entered.set()
                await release.wait()
            return await original(*args, **kwargs)

        with patch.object(owner, method, held):
            pending = asyncio.create_task(request())
            pending.add_done_callback(lambda _: entered.set())
            try:
                await asyncio.wait_for(entered.wait(), 5)
                if pending.done():
                    await pending
                    self.fail("The native request never reached the suspended operation.")
                with patch.object(repository, "database", other.database):
                    release.set()
                    with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                        await pending
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)


class PhysicalImportTests(PhysicalImportFixture, unittest.IsolatedAsyncioTestCase):
    async def test_creation_rechecks_library_after_native_verification(self):
        await self.setup_import()
        self.forbid_collection_policy()
        reviewed = await self.review()
        await self.reject_replaced_collection(
            self.entries.flow, "async_init", lambda: self.commit(reviewed)
        )
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_note_import_original_requires_same_library_after_health_read(self):
        await self.setup_import()
        self.forbid_collection_policy()
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        writes = list(self.entries.writes)

        async def original():
            return await self.send(
                "alice",
                "physical_board_import_original",
                collection=self.collection,
                operation=reviewed["operation"],
            )

        management = self.hardware.hass.data[DATA_KEY].management
        for request in (original, lambda: self.commit(reviewed)):
            await self.reject_replaced_collection(management, "snapshot", request)
            self.assertEqual(await original(), result)
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(self.entries.reloads, ["created-board"])
        self.assertEqual(len(self.creations), 1)

    async def test_flagship_peer_replacement_retires_held_current_and_original(self):
        from custom_components.vestahome.domain.message import LogicalMessage

        await self.setup_import()
        target = (await self.call())["snapshot"]["boards"][0]["board"]
        await self.check_peer_replacement(target, "board-a", LogicalMessage.blank())

    async def test_note_peer_replacement_retires_held_current_and_original(self):
        from custom_components.vestahome.domain.message import NoteMessage

        await self.setup_import()
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        target = (await self.commit(reviewed))["target"]
        await self.check_peer_replacement(target, "created-board", NoteMessage.blank())

    async def check_peer_replacement(self, target, native, frame):
        from custom_components.vestahome.domain.publication_content import encode

        coordinator = self.coordinators[native]
        coordinator.data, coordinator.last_update_success = frame, True

        async def send(_frame, *, admission, **_options):
            admission()

        coordinator.async_publish = AsyncMock(side_effect=send)
        operations = dict(collection=self.collection, operation=str(uuid4()))
        prepared = await self.send(
            "alice",
            "publish_prepare",
            target=target,
            message=encode(frame),
            options={},
            **operations,
        )
        operations["permit"] = prepared["permit"]
        published = await self.send("alice", "publish_execute", confirmed=False, **operations)
        self.assertEqual(published["state"], "published")

        current_captured, original_captured, release = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        publications = self.library.connected_library.publications
        publications.permits.clear()
        original = publications.read_original

        async def hold_current():
            current_captured.set()
            await release.wait()

        async def hold_original(access, request):
            receipt = await original(access, request)
            self.assertEqual(receipt["state"], "published")
            original_captured.set()
            await release.wait()
            return receipt

        coordinator.async_request_refresh = AsyncMock(side_effect=hold_current)
        with patch.object(publications, "read_original", hold_original):
            tasks = [
                asyncio.create_task(
                    self.send("alice", "target_current", collection=self.collection, target=target)
                ),
                asyncio.create_task(self.send("alice", "publish_original", **operations)),
            ]
            try:
                await asyncio.wait_for(
                    asyncio.gather(current_captured.wait(), original_captured.wait()), timeout=2
                )
                review = await self.send(
                    "controller", "computer_review", kind="replace", source="alice", target="bob"
                )
                await self.send(
                    "controller",
                    "computer_commit",
                    operation=str(uuid4()),
                    review=review,
                    confirmed=True,
                )
            finally:
                release.set()
                results = await asyncio.wait_for(
                    asyncio.gather(*tasks, return_exceptions=True), timeout=2
                )
        for result in results:
            self.assertIsInstance(result, LibraryError)
            self.assertEqual(result.code, "connected_unauthorized")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("bob", "publish_original", **operations)
        coordinator.async_publish.assert_awaited_once()

    async def test_paired_current_never_falls_back_when_the_reviewed_coordinator_retires(self):
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage

        await self.setup_import()
        flagship = (await self.call())["snapshot"]["boards"][0]["board"]
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        note = (await self.commit(reviewed))["target"]
        for target, native, frame in (
            (flagship, "board-a", LogicalMessage.blank()),
            (note, "created-board", NoteMessage.blank()),
        ):
            with self.subTest(native=native):
                await self.check_held_current(target, native, frame)

    async def check_held_current(self, target, native, frame):
        entered, release = asyncio.Event(), asyncio.Event()

        async def hold():
            entered.set()
            await release.wait()

        coordinator = self.coordinators[native]
        coordinator.data, coordinator.last_update_success = frame, True
        coordinator.async_request_refresh = AsyncMock(side_effect=hold)
        replacement = SimpleNamespace(**vars(coordinator))
        replacement.async_request_refresh = AsyncMock()
        pending = asyncio.create_task(
            self.send("alice", "target_current", collection=self.collection, target=target)
        )
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            self.coordinators[native] = replacement
        finally:
            release.set()
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await pending
        coordinator.async_request_refresh.assert_awaited_once()
        replacement.async_request_refresh.assert_not_awaited()

    async def test_note_import_recovers_typed_original_without_flagship_execution(self):
        from custom_components.vestahome.execution_targets import TargetPurpose, capture_target

        await self.setup_import()
        profile = self.source | dict(device_type="Note", special_bit="Heart")
        reviewed = await self.review(profile=profile)
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["profile"]["device_type"], "Note")
        original = await self.send(
            "alice",
            "physical_board_import_original",
            collection=self.collection,
            operation=reviewed["operation"],
        )
        self.assertEqual(original, result)
        snapshot = (await self.call())["snapshot"]
        row = next(row for row in snapshot["boards"] if row["board"] == result["target"])
        self.assertEqual(row["device_type"], "Note")
        catalog = await self.send("alice", "targets", collection=self.collection)
        self.assertNotIn(result["target"], {row["id"] for row in catalog["targets"]})
        with self.assertRaises(LibraryError):
            await capture_target(
                self.library,
                result["target"],
                self.coordinators.get,
                purpose=TargetPurpose.PUBLICATION,
                product="Flagship",
                document=snapshot,
                provisioning=self.library.board_provisioning,
            )

        from custom_components.vestahome.domain.message import NoteMessage

        board = self.coordinators["created-board"]
        board.data = NoteMessage.blank()
        board.last_update_success = True
        board.async_request_refresh = AsyncMock()
        self.library.target_presentation = lambda: {
            key: ("physical", "Office", None) for key in self.coordinators
        }
        for unavailable in (
            SimpleNamespace(closed=True, product="Note"),
            SimpleNamespace(closed=False, virtual=True, product="Note"),
            SimpleNamespace(closed=False, product="Flagship"),
        ):
            self.coordinators["created-board"] = unavailable
            held = await self.send(
                "alice",
                "physical_board_import_original",
                collection=self.collection,
                operation=reviewed["operation"],
            )
            self.assertEqual(held, original | {"status": "held"})
            catalog = await self.send("alice", "targets", collection=self.collection, format=2)
            self.assertNotIn(result["target"], {row["id"] for row in catalog["targets"]})
        self.coordinators["created-board"] = board
        typed_catalog = await self.send("alice", "targets", collection=self.collection, format=2)
        note = next(row for row in typed_catalog["targets"] if row["id"] == result["target"])
        self.assertEqual(note["product"], "Note")
        current = await self.send(
            "alice", "target_current", collection=self.collection, target=result["target"]
        )
        self.assertEqual(current["message"], board.data.to_data())
        board.async_request_refresh.assert_awaited_once()
        self.assertEqual(len(self.creations), 1)

    async def test_existing_association_accepts_independent_operations_without_native_overwrite(
        self,
    ):
        await self.setup_import()
        source = self.source | dict(board_id="hardware-board")
        before = dict(self.entries.entry.data)
        for actor in ("alice", "owner", "admin"):
            reviewed = await self.review(actor=actor, profile=source)
            result = await self.commit(reviewed, actor=actor, credential=None)
            self.assertEqual(result["status"], "ready")
        self.assertEqual(len(self.entries.entry.options[OPTION]), 3)
        self.assertEqual(self.entries.entry.data, before)
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_all_approved_roles_review_without_key_or_writes_and_auto_match_room(self):
        await self.setup_import()
        before = {path: path.read_bytes() for path in self.directory.rglob("*") if path.is_file()}
        for actor in ("alice", "owner", "admin"):
            result = await self.review(actor)
            self.assertEqual(result["mode"], "create")
            self.assertFalse(result["requires_room"])
            self.assertEqual(result["profile"]["room"]["id"], "area-b")
            self.assertNotIn("key", json.dumps(result))
        self.assertEqual(
            before,
            {path: path.read_bytes() for path in self.directory.rglob("*") if path.is_file()},
        )
        self.assertEqual(self.creations, [])

    async def test_user_creates_real_profile_binding_and_private_key_then_ready_original(self):
        await self.setup_import()
        reviewed = await self.review()
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(self.creations), 1)
        self.assertNotIn(PENDING, self.entries.rows["created-board"].options)
        private = await self.library.board_provisioning.host.read(lambda: None)
        self.assertEqual(private.bindings[result["target"]], "created-board")
        self.assertEqual(private.resolve("created-board", "local_api_key"), "synthetic-source-key")
        original = await self.send(
            "alice",
            "physical_board_import_original",
            collection=self.collection,
            operation=reviewed["operation"],
        )
        self.assertEqual(original, result)
        self.assertNotIn("synthetic-source-key", json.dumps(result))
        self.assertEqual(await self.commit(reviewed), result)
        self.assertEqual(len(self.creations), 1)

    async def test_matching_native_associates_without_overwriting_any_credentials_or_metadata(self):
        await self.setup_import()
        source = self.source | dict(board_id="hardware-board")
        reviewed = await self.review(profile=source)
        self.assertEqual(reviewed["mode"], "associate")
        self.assertEqual(reviewed["profile"]["name"], "Shared board")
        before = dict(self.entries.entry.data)
        result = await self.commit(reviewed, credential=None)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(self.entries.entry.data, before)
        self.assertEqual(self.entries.entry.title, "Shared board")
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_room_rename_policy_change_collision_and_controller_are_refused(self):
        await self.setup_import()
        reviewed = await self.review()
        self.library.connected_board_settings.rooms = lambda: dict(floors=[], rooms=[])
        with self.assertRaises(LibraryError):
            await self.commit(reviewed)
        with self.assertRaises(LibraryError):
            await self.review("controller")
        self.assertEqual(self.creations, [])

    async def test_unknown_original_does_not_create_or_retry_and_foreign_actor_cannot_read(self):
        await self.setup_import()
        operation = str(uuid4())
        unknown = await self.send(
            "alice",
            "physical_board_import_original",
            collection=self.collection,
            operation=operation,
        )
        self.assertEqual(unknown["status"], "unknown")
        reviewed = await self.review(operation=operation)
        await self.commit(reviewed)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send(
                "owner",
                "physical_board_import_original",
                collection=self.collection,
                operation=operation,
            )
        self.assertEqual(len(self.creations), 1)

    async def test_failed_native_reload_keeps_held_receipt_without_replaying(self):
        await self.setup_import()

        async def failed(_key):
            return False

        self.entries.async_reload = failed
        reviewed = await self.review()
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "held")
        self.assertTrue(self.entries.rows["created-board"].options[PENDING])
        self.assertEqual(await self.commit(reviewed), result)
        self.assertEqual(len(self.creations), 1)

    async def test_room_reconciliation_and_actor_bound_review_reject_changed_source(self):
        await self.setup_import()
        reviewed = await self.review(profile=self.source | dict(location="Unmatched"))
        self.assertTrue(reviewed["requires_room"])
        with self.assertRaises(LibraryError):
            await self.commit(reviewed)
        selected = reviewed["profile"] | dict(
            room=dict(id="area-b", revision=reviewed["rooms"]["revision"]),
            room_selection="selected",
        )
        reviewed = await self.review(operation=reviewed["operation"], profile=selected)
        self.assertFalse(reviewed["requires_room"])
        with self.assertRaises(LibraryError):
            await self.commit(reviewed, actor="owner")
        changed = reviewed | dict(profile=reviewed["profile"] | dict(name="Changed"))
        with self.assertRaises(LibraryError):
            await self.commit(changed)
        self.assertEqual(self.creations, [])

    async def test_backup_hold_and_revoked_source_block_before_native_creation(self):
        await self.setup_import()
        reviewed = await self.review()
        self.library.board_configuration.backup_held = True
        with self.assertRaises(LibraryError):
            await self.commit(reviewed)
        self.library.board_configuration.backup_held = False
        await self.worker(
            lambda: self.roles.change(
                self.roles.read()["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                lambda: None,
            )
        )
        with self.assertRaises(LibraryError):
            await self.commit(reviewed)
        self.assertEqual(self.creations, [])

    async def test_lost_commit_waiter_retains_native_hold_and_never_replays_creation(self):
        await self.setup_import()
        reviewed = await self.review()
        created, release = asyncio.Event(), asyncio.Event()
        original = self.importer.create_native

        async def held(*args):
            entry = await original(*args)
            created.set()
            await release.wait()
            return entry

        self.importer.create_native = held
        task = asyncio.create_task(self.commit(reviewed))
        await asyncio.wait_for(created.wait(), 3)
        retained = self.library.board_configuration.pending
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(retained.done())
        release.set()
        await asyncio.wait_for(asyncio.shield(retained), 3)
        original = await self.send(
            "alice",
            "physical_board_import_original",
            collection=self.collection,
            operation=reviewed["operation"],
        )
        self.assertEqual(original["status"], "held")
        self.assertEqual(len(self.creations), 1)
        self.assertTrue(self.entries.rows["created-board"].options[PENDING])
        self.assertEqual(len((await self.call())["snapshot"]["boards"]), 1)

    async def test_explicit_no_room_is_distinct_from_unresolved_and_can_create(self):
        await self.setup_import()
        unresolved = await self.review(profile=self.source | dict(location="Unmatched"))
        self.assertTrue(unresolved["requires_room"])
        reviewed = await self.review(profile=self.source | dict(room_selection="none"))
        self.assertFalse(reviewed["requires_room"])
        self.assertIsNone(reviewed["profile"]["room"])
        self.assertEqual(reviewed["profile"]["location"], "Not set")
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertIsNone(self.device_rows["created-board"].area_id)

    async def test_first_physical_import_with_only_native_playground_preserves_virtual_target(self):
        await self.setup_import(playground_only=True)
        self.assertEqual((await self.call())["snapshot"]["boards"], [])
        result = await self.commit(await self.review())
        self.assertEqual(result["status"], "ready")
        snapshot = (await self.call())["snapshot"]
        self.assertEqual(len(snapshot["boards"]), 1)
        self.assertEqual(snapshot["boards"][0]["board_id"], "second-hardware")
        self.assertEqual(self.entries.entry.data, {"playground": True})
        journal = await self.worker(self.native_store.load_intent)
        self.assertTrue(journal.completed)
        self.assertEqual(dict(journal.after.profiles)["board-a"], "Black")
        playground = next(row for row in journal.native_after if row.virtual)
        self.assertEqual((playground.device_id, playground.area_id), ("device-a", "area-a"))
        self.assertEqual(
            (playground.note_device_id, playground.note_area_id), ("native-note", "area-b")
        )

    async def test_ready_original_does_not_attach_to_a_replaced_or_different_product_target(self):
        await self.setup_import()
        reviewed = await self.review()
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        entry = self.entries.rows["created-board"]
        request = dict(collection=self.collection, operation=reviewed["operation"])
        writes = list(self.entries.writes)

        async def replace_during_check(_native, _admission):
            self.coordinators[entry.entry_id] = SimpleNamespace(
                closed=False, virtual=False, product="Flagship"
            )
            return True

        with patch(
            "custom_components.vestahome.native_board_configuration.native_healthy",
            replace_during_check,
        ):
            held = await self.send("alice", "physical_board_import_original", **request)
        self.assertEqual(held["status"], "held")
        self.coordinators[entry.entry_id].product = "Note"
        original = await self.send("alice", "physical_board_import_original", **request)
        self.assertEqual(original["status"], "held")
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(len(self.creations), 1)

    async def test_ready_original_detects_lost_native_area_on_fresh_owner_without_repair(self):
        await self.setup_import()
        reviewed = await self.review()
        result = await self.commit(reviewed)
        self.assertEqual(result["status"], "ready")
        owner = self.hardware.hass.data[DATA_KEY]
        owner.management = BoardManagement(
            owner,
            CombinedBoardSave(owner.store, self.worker, self.hardware),
            self.hardware,
        )
        self.device_rows["created-board"].area_id = None
        writes = list(self.entries.writes)
        original = await self.send(
            "alice",
            "physical_board_import_original",
            collection=self.collection,
            operation=reviewed["operation"],
        )
        self.assertEqual(original["status"], "held")
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(len(self.creations), 1)

    async def test_native_flow_body_requires_unforgeable_owner_and_verifies_key_before_held_entry(
        self,
    ):
        await self.setup_import()
        flow, _progress, _areas, _resolve, activate, _verify = flow_fixture()
        path = Path(__file__).parents[1] / "custom_components/vestahome/config_flow.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        cls = next(
            row
            for row in tree.body
            if isinstance(row, ast.ClassDef) and row.name == "VestaHomeConfigFlow"
        )
        method = next(row for row in cls.body if getattr(row, "name", "") == "async_step_import")
        verify = AsyncMock()
        namespace = dict(
            __package__="custom_components.vestahome",
            ConnectionDraft=ConnectionDraft,
            async_verify_connection=verify,
            CONF_ORIGIN="origin",
            CONF_API_KEY="api_key",
        )
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
        body = namespace["async_step_import"]
        flow.context = dict(vestahome_import_permit="forged")
        self.assertEqual((await body(flow, {}))["type"], "abort")
        verify.assert_not_awaited()
        reviewed = await self.review()
        payload = dict(
            profile=reviewed["profile"],
            credential=dict(local_api_key="synthetic-source-key", enablement_token=None),
            receipt={"public": "receipt"},
        )
        binding = AsyncMock()
        flow.context = dict(
            vestahome_import_permit=reserve_flow(flow.hass, lambda: None, payload, verify=binding)
        )
        registry = SimpleNamespace(async_get_area=lambda key: key if key == "area-b" else None)
        with patch.dict(
            sys.modules,
            {
                "homeassistant.helpers": SimpleNamespace(
                    area_registry=SimpleNamespace(async_get=lambda _hass: registry)
                )
            },
        ):
            result = await body(flow, None)
        self.assertEqual(result["type"], "create_entry")
        binding.assert_awaited_once()
        self.assertTrue(result["options"][PENDING])
        self.assertEqual(result["options"]["initial_area_id"], "area-b")
        self.assertEqual(result["data"]["api_key"], "synthetic-source-key")
        self.assertNotIn("synthetic-source-key", json.dumps(result["options"]))
        verify.assert_awaited_once()
        activate.assert_not_awaited()

    async def test_role_epoch_change_during_native_verification_denies_creation(self):
        await self.setup_import()
        flow, _progress, _areas, _resolve, _activate, _verify = flow_fixture()
        path = Path(__file__).parents[1] / "custom_components/vestahome/config_flow.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        cls = next(
            row
            for row in tree.body
            if isinstance(row, ast.ClassDef) and row.name == "VestaHomeConfigFlow"
        )
        method = next(row for row in cls.body if getattr(row, "name", "") == "async_step_import")
        access = await self.worker(
            lambda: self.library.connected_library.authority.capture(self.actors["alice"])
        )
        admission = configuration_admission(self.library, access, lambda: None, lambda _check: None)

        async def revoke(_hass, _draft, *, product):
            self.assertEqual(product, "Flagship")
            await self.worker(
                lambda: self.roles.change(
                    self.roles.read()["revision"],
                    lambda value: value["computers"]["alice"].update(approved=False),
                    lambda: None,
                )
            )

        namespace = dict(
            __package__="custom_components.vestahome",
            ConnectionDraft=ConnectionDraft,
            async_verify_connection=revoke,
            CONF_ORIGIN="origin",
            CONF_API_KEY="api_key",
        )
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
        reviewed = await self.review()
        payload = dict(
            profile=reviewed["profile"],
            credential=dict(local_api_key="synthetic-source-key", enablement_token=None),
            receipt={"public": "receipt"},
        )
        flow.context = dict(
            vestahome_import_permit=reserve_flow(flow.hass, admission, payload, verify=AsyncMock())
        )
        registry = SimpleNamespace(async_get_area=lambda key: key if key == "area-b" else None)
        with (
            patch.dict(
                sys.modules,
                {
                    "homeassistant.helpers": SimpleNamespace(
                        area_registry=SimpleNamespace(async_get=lambda _hass: registry)
                    )
                },
            ),
            self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
        ):
            await namespace["async_step_import"](flow, None)
        flow.async_create_entry.assert_not_called()
        self.assertIsNone(take_flow(flow.hass, flow.context["vestahome_import_permit"]))

    def test_wire_rejects_playground_keys_in_review_and_asserted_native_authority(self):
        request = dict(
            version=2,
            op="physical_board_import_review",
            collection=str(uuid4()),
            operation=str(uuid4()),
            profile=dict(
                board_id="hardware",
                name="Physical",
                location="Office",
                endpoint="http://192.0.2.1",
                appearance="Black",
                special_bit="Heart",
                room=None,
                room_selection="unresolved",
            ),
        )
        for extra in (dict(native="native"), dict(actor="admin"), dict(credential="private")):
            with self.assertRaises(LibraryError):
                parse(request | extra)
        with self.assertRaises(LibraryError):
            parse(request | dict(profile=request["profile"] | dict(name="Playground")))

    def test_import_raw_utf8_limit_counts_whitespace_before_canonicalization(self):
        request = dict(
            version=2,
            op="physical_board_import_review",
            collection=str(uuid4()),
            operation=str(uuid4()),
            profile=dict(
                board_id="hardware",
                name="Café",
                location="Office",
                endpoint="http://192.0.2.1",
                appearance="Black",
                special_bit="Heart",
                room=None,
                room_selection="unresolved",
            ),
        )
        payload = json.dumps(request, ensure_ascii=False, separators=(",", ":"))
        bounded = payload + " " * (16384 - len(payload.encode("utf-8")))
        self.assertEqual(len(bounded.encode("utf-8")), 16384)
        self.assertEqual(parse_connected(bounded)["op"], "physical_board_import_review")
        self.assertEqual(len(bounded + " "), 16384)
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            parse_connected(bounded + " ")
