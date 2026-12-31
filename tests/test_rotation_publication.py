"""Strict actual connected rotation requests using disposable authority/storage and fake I/O."""

import asyncio
import unittest
from uuid import uuid4

from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.history_installation import HistoryInstallation
from tests import test_connected_rotation_host as fixture
from tests.rotation_evidence import recent_runs
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class RotationPublicationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    async def test_color_field_prepare_and_direct_host_start_refuse_without_dispatch(self):
        from dataclasses import replace
        from uuid import UUID

        from custom_components.vestahome.domain.connected_access import COLOR_FIELD
        from custom_components.vestahome.domain.rotations import BoardRotation

        definition, access, _ = await self.rotation()
        invalid = BoardRotation(
            tuple(replace(entry, board_id=UUID(COLOR_FIELD)) for entry in definition.entries)
        )
        with self.assertRaisesRegex(LibraryError, "invalid_publication"):
            await self.api(
                "alice",
                "rotation_publish_prepare",
                operation=str(uuid4()),
                target=BOARD,
                name="Forbidden",
                definition=to_data(invalid),
            )
        with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
            await self.library.connected_rotations.start(
                access, BOARD, invalid, "Forbidden", str(uuid4()), live
            )
        self.assertEqual(self.sends, [])

    loop_factory = PollingWorkerLoop
    worker = fixture.ConnectedRotationTests.worker
    send = fixture.ConnectedRotationTests.send
    rotation = fixture.ConnectedRotationTests.rotation

    async def asyncSetUp(self):
        await fixture.ConnectedRotationTests.asyncSetUp(self)
        self.library.service._history = self.store.history
        from functools import partial
        from types import SimpleNamespace

        from custom_components.vestahome.shared_settings_host import SharedSettingsHost
        from custom_components.vestahome.shared_settings_store import SharedSettingsStore
        from tests.test_shared_settings import BOARDS, ZONES, profile_state

        previous = self.library.shared_settings.host
        value = await previous.read(live)
        await previous.stop()
        settings = profile_state(value)
        store = SharedSettingsStore(self.directory / "rotation-shared-settings", settings.context)
        await self.worker(partial(store.initialize, settings, BOARDS, ZONES))
        self.library.shared_settings = SimpleNamespace(
            host=SharedSettingsHost(store, self.worker), zones=ZONES
        )
        self.library.connected_schedules.settings = self.library.shared_settings

    async def api(self, actor, op, **values):
        values["collection"] = (await self.send(actor, "policy"))["collection"]
        return await self.send(actor, op, **values)

    async def test_saved_source_recheck_admits_metadata_before_opening_either_definition(self):
        from functools import partial
        from unittest.mock import patch

        from custom_components.vestahome import rotation_records
        from custom_components.vestahome.domain.saved_rotation import ROOT_ID

        flagship, owner, _ = await self.rotation()
        _, note = fixture.ConnectedRotationTests.note_rotation(self)
        host = self.library.connected_rotations
        peer = await host.call(host.connected.authority.capture, self.actors["bob"])
        for definition in (flagship, note):
            with self.subTest(product=definition.product):
                identity = str(uuid4())
                name = f"Private {definition.product} publication source"
                policy = await self.send("alice", "policy")
                recipe = dict(
                    generation=policy["generation"],
                    command="rotation_save",
                    arguments=dict(
                        identity=identity,
                        revision="0",
                        name=name,
                        category_id=ROOT_ID,
                        definition=to_data(definition),
                        private=True,
                    ),
                )
                if definition.product == "Note":
                    recipe["product"] = "Note"
                permit = await self.api("alice", "prepare", **recipe)
                result = await self.api(
                    "alice", "execute", token=permit["token"], confirmed=True, **recipe
                )
                revision = int(result["references"][0][1])
                check = partial(host.check_saved_source, definition=definition, name=name)
                with patch.object(
                    rotation_records, "read", side_effect=AssertionError("Definition opened")
                ):
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        await host.call(check, peer, source=(identity, revision))
                    with self.assertRaisesRegex(LibraryError, "stale_revision"):
                        await host.call(check, owner, source=(identity, revision + 1))
                await host.call(check, owner, source=(identity, revision))
        self.assertEqual(self.sends, [])

    async def test_flagship_schedule_does_not_replay_after_ack_and_before_settlement(self):
        from tests.test_scheduling import board

        await self.check_interrupted_physical_schedule(board())

    async def test_note_schedule_does_not_replay_after_ack_and_before_settlement(self):
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        await self.physical_note()
        await self.check_interrupted_physical_schedule(encode(NoteMessage.blank()))

    async def test_flagship_schedule_recovers_the_atomic_acknowledged_occurrence(self):
        from tests.test_scheduling import board

        await self.check_physical_schedule_commit("Flagship", board(), "_after_commit")

    async def test_note_schedule_failed_commit_leaves_the_exact_occurrence_uncertain(self):
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        await self.physical_note()
        await self.check_physical_schedule_commit(
            "Note", encode(NoteMessage.blank()), "_before_commit"
        )

    async def check_physical_schedule_commit(self, product, frame, fault):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock, patch

        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.history_repository import HistoryRepository
        from custom_components.vestahome.schedule_store import ScheduleStore
        from tests.test_publish_action_adapters import coordinator_type
        from tests.test_scheduling import definition, request

        history = HistoryInstallation(self.library.service._schedules.path)
        self.library.service._history = history
        await self.worker(history.validate_startup)
        send, bus = AsyncMock(), Mock()
        target = coordinator_type(send)(
            SimpleNamespace(data={}, bus=bus),
            SimpleNamespace(entry_id="synthetic", title="Synthetic", data={"product": product}),
            object(),
            history_owner=self.library,
        )
        target._schedule_refresh = lambda: None
        target._async_readback = AsyncMock()
        target._library_owner = None
        self.target = target
        self.addAsyncCleanup(target._history.async_close)

        identity = str(uuid4())
        snapshot = await self.worker(self.library.service._schedules.snapshot)
        created = await self.api(
            "alice",
            "schedule_change",
            private=False,
            confirmed=False,
            change=request(
                snapshot, id=identity, definition=definition(target=BOARD) | {"message": frame}
            ),
        )
        publish = request(
            created,
            "publish_now",
            id=identity,
            revision=created["entries"][0]["revision"],
            override_quiet=False,
            confirm=True,
        )
        with patch.object(HistoryRepository, fault, side_effect=OSError):
            await self.api(
                "alice", "schedule_change", change=publish, private=False, confirmed=False
            )
        committed = fault == "_after_commit"
        reopened = ScheduleStore(self.library.service._schedules.path)
        self.library.service._schedules = reopened
        original = await self.api(
            "alice",
            "schedule_original",
            store_id=publish["store_id"],
            operation=publish["request_id"],
        )
        self.assertEqual(original["outcome"], "published" if committed else "delivery_uncertain")
        self.assertEqual(
            len((await self.library.service.async_history_metadata())[1]), int(committed)
        )
        self.assertEqual(
            [row["state"] for row in (await self.worker(reopened.snapshot))["entries"]],
            [] if committed else ["uncertain"],
        )
        await self.library.scheduler.tick()
        self.assertEqual(send.await_count, 1)
        self.assertFalse(
            any(call.args[0] == "vestahome_published" for call in bus.async_fire.call_args_list)
        )

    async def check_interrupted_physical_schedule(self, frame):
        from datetime import timedelta
        from unittest.mock import patch

        from custom_components.vestahome.schedule_runtime import ScheduleRuntime
        from custom_components.vestahome.schedule_store import ScheduleStore
        from tests.test_scheduling import definition, request

        store = self.library.service._schedules
        snapshot = await self.worker(store.snapshot)
        change = request(
            snapshot, id=str(uuid4()), definition=definition(target=BOARD) | {"message": frame}
        )
        await self.api("alice", "schedule_change", change=change, private=False, confirmed=False)
        runtime = self.library.scheduler
        await runtime.tick()
        self.now += timedelta(minutes=1)
        call = runtime.call

        async def interrupt_finish(method, *args, **kwargs):
            if method == store.finish:
                raise OSError("Synthetic settlement interruption")
            return await call(method, *args, **kwargs)

        with (
            patch.object(runtime, "call", interrupt_finish),
            self.assertRaisesRegex(OSError, "settlement interruption"),
        ):
            await runtime.tick()
        self.assertEqual(len(self.sends), 1)
        claimed = await self.worker(store.snapshot)
        self.assertEqual(claimed["entries"][0]["state"], "claimed")
        await runtime.close()

        reopened = self.library.service._schedules = ScheduleStore(store.path)
        new_runtime = self.library.scheduler = ScheduleRuntime(
            self.library.service, runtime.resolve, runtime.timezone, clock=lambda: self.now
        )
        await new_runtime.tick()
        await new_runtime.tick()
        settled = await self.worker(reopened.snapshot)
        self.assertEqual(settled["entries"][0]["state"], "uncertain")
        self.assertEqual(len(self.sends), 1)

    async def prepare_rotation(self, actor="alice", *, identity=None):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation(actor)
        return await self.api(
            actor,
            "rotation_publish_prepare",
            operation=str(identity or uuid4()),
            target=BOARD,
            name="Synthetic rotation",
            definition=to_data(definition),
        )

    async def execute_rotation(self, prepared, actor="alice", confirmed=False):
        return await self.api(
            actor,
            "rotation_publish_execute",
            operation=prepared["operation"],
            permit=prepared["permit"],
            confirmed=confirmed,
        )

    async def test_private_rotation_shares_displayed_frame_without_private_library_links(self):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, source = await self.rotation("alice", private=True)
        baseline = await self.api("bob", "rotation_deliveries", after=None, epoch=None, token=None)
        prepared = await self.api(
            "alice",
            "rotation_publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            name="Private title",
            definition=to_data(definition),
        )
        receipt = await self.execute_rotation(prepared)
        self.assertTrue(receipt["first_acknowledged"])
        self.assertEqual(receipt["rotation_name"], "Private title")
        await self.check_publication_readback("alice", receipt, rotation=True)
        row = (await self.api("bob", "history_list"))["entries"][0]
        self.assertEqual(row["kind"], "rotation")
        detail = await self.api(
            "bob",
            "rotation_history_get",
            identity=row["id"],
            revision=row["rotation_revision"],
            cursor=0,
        )
        feed = await self.api(
            "bob",
            "rotation_deliveries",
            after=baseline["position"],
            epoch=baseline["epoch"],
            token=baseline["token"],
        )
        self.assertEqual(len(feed["deliveries"]), 1)
        self.assertNotIn("Private title", str((row, detail, feed)))
        self.assertNotIn(source["id"], str((row, detail, feed)))
        self.assertEqual(
            detail["definition"]["entries"][0]["message"],
            to_data(definition)["entries"][0]["message"],
        )

    async def test_rotation_history_retains_occurrence_saver_after_source_deletion(self):
        from functools import partial
        from uuid import UUID

        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, access, source = await self.rotation()
        run = await host.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        await self.worker(partial(self.execute, "alice", "delete", self.item_arguments(source)))
        current = await host.call(host.store.original, UUID(str(run.id)))
        history = await self.api(
            "alice",
            "rotation_history_get",
            identity=str(run.id),
            revision=str(current.revision),
            cursor=0,
        )
        self.assertEqual(history["record"]["last_savers"], [source["last_saver"]])

    async def test_confirmed_rotation_delivery_feed_is_idempotent_and_separate_from_history(self):
        from contextlib import closing
        from sqlite3 import connect

        # The first poll on a fresh installation must work while another
        # connection reserves the writer. The poll changes no database bytes.
        path = self.store.path
        before = path.read_bytes()
        with closing(connect(path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            baseline = await self.api(
                "alice", "rotation_deliveries", after=None, epoch=None, token=None
            )
            writer.rollback()
        self.assertEqual(baseline["position"], 0)
        self.assertEqual(baseline["epoch"], baseline["token"])
        self.assertEqual(path.read_bytes(), before)
        prepared = await self.prepare_rotation()
        await self.execute_rotation(prepared)
        await self.execute_rotation(prepared)
        query = dict(after=baseline["position"], epoch=baseline["epoch"], token=baseline["token"])
        page = await self.api("alice", "rotation_deliveries", **query)
        self.assertFalse(page["gap"])
        self.assertFalse(page["more"])
        self.assertEqual(page["position"], baseline["position"] + 1)
        self.assertEqual(len(page["deliveries"]), 1)
        self.assertEqual(page["deliveries"][0]["run"], prepared["operation"])
        self.assertTrue(page["deliveries"][0]["first"])
        self.assertEqual(await self.api("alice", "rotation_deliveries", **query), page)
        reset = await self.api("alice", "rotation_deliveries", **(query | {"epoch": str(uuid4())}))
        self.assertTrue(reset["gap"])
        self.assertEqual(reset["deliveries"], [])

    async def test_passive_rotation_reads_keep_fresh_history_absent_and_cursor_valid(self):
        from custom_components.vestahome.schedule_store import ScheduleStore

        path = self.directory / "fresh-publication.sqlite3"
        service = self.library.service
        service._history = HistoryInstallation(path)
        service._schedules = ScheduleStore(path, history=service._history)
        operation = str(uuid4())
        baseline = await self.api(
            "alice", "rotation_deliveries", after=None, epoch=None, token=None
        )
        self.assertEqual(baseline["position"], 0)
        self.assertEqual(baseline["deliveries"], [])
        self.assertIsNone(await self.api("alice", "rotation_publish_original", operation=operation))
        self.assertIsNone(await self.api("alice", "rotation_publish_pending", target=BOARD))
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            await self.api("alice", "rotation_history")
        self.assertEqual((await self.api("controller", "rotation_history_mixed"))["entries"], [])
        with self.assertRaisesRegex(LibraryError, "history_unavailable"):
            await self.api("alice", "history_list")
        self.assertFalse(path.exists())
        self.assertFalse(path.with_name(path.name + ".registered").exists())
        self.assertEqual(self.sends, [])

        prepared = await self.prepare_rotation(identity=operation)
        await self.execute_rotation(prepared)
        page = await self.api(
            "alice",
            "rotation_deliveries",
            after=baseline["position"],
            epoch=baseline["epoch"],
            token=baseline["token"],
        )
        self.assertFalse(page["gap"])
        self.assertEqual([item["run"] for item in page["deliveries"]], [operation])
        self.assertEqual(len(self.sends), 1)

    async def test_prepare_does_not_send_and_execute_is_one_use_on_the_actual_host(self):
        self.assertEqual((await self.send("alice", "policy"))["rotation_execution"], 1)
        capability = await self.api("alice", "rotation_execution")
        self.assertEqual(capability["format"], 1)
        self.assertTrue(capability["publication"])
        self.assertTrue(capability["scheduling"])
        prepared = await self.prepare_rotation()
        self.assertEqual(self.sends, [])
        first, second = await asyncio.gather(
            self.execute_rotation(prepared), self.execute_rotation(prepared)
        )
        self.assertIn(first["state"], {"publishing", "running"})
        self.assertIn(second["state"], {"publishing", "running"})
        self.assertEqual(len(self.sends), 1)
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(original["state"], "active")

    async def test_archived_connected_original_crosses_worker_with_authority(self):
        await self.check_archived_replaced_original(self.prepare_rotation)

    async def test_physical_note_replacement_acknowledges_each_run_and_recovers_the_original(self):
        definition = await self.physical_note()

        async def prepare():
            return await self.api(
                "alice",
                "rotation_publish_prepare",
                operation=str(uuid4()),
                target=BOARD,
                product="Note",
                name="Note Rotation",
                definition=to_data(definition),
            )

        await self.check_archived_replaced_original(prepare)

    async def check_archived_replaced_original(self, prepare):
        from unittest.mock import patch

        with patch(
            "custom_components.vestahome.rotation_run_records.RETAINED_TERMINAL_PAYLOADS", 1
        ):
            prepared = await prepare()
            self.assertTrue((await self.execute_rotation(prepared))["first_acknowledged"])
            for _ in range(2):
                self.assertTrue(
                    (await self.execute_rotation(await prepare()))["first_acknowledged"]
                )
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["state"], "replaced")
        self.assertTrue(original["archived"])
        self.assertIsNone(original["acknowledged_slots"])
        self.assertEqual(original["operation"], prepared["operation"])
        self.assertEqual(len(self.sends), 3)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.api("bob", "rotation_publish_original", operation=prepared["operation"])
        self.assertEqual(len(self.sends), 3)

    async def physical_note(self):
        import json
        from functools import partial
        from types import SimpleNamespace

        from custom_components.vestahome.domain.shared_settings import SharedSettings
        from custom_components.vestahome.shared_settings_host import SharedSettingsHost
        from custom_components.vestahome.shared_settings_store import SharedSettingsStore
        from tests.test_shared_settings import BOARDS, ZONES

        previous = self.library.shared_settings.host
        value = (await previous.read(live)).document()
        value["boards"][0]["device_type"] = "Note"
        value["preferred"] = None
        await previous.stop()
        settings = SharedSettings(json.dumps(value).encode())
        store = SharedSettingsStore(self.directory / "note-shared-settings", settings.context)
        await self.worker(partial(store.initialize, settings, BOARDS, ZONES))
        self.library.shared_settings = SimpleNamespace(
            host=SharedSettingsHost(store, self.worker), zones=ZONES
        )
        self.library.connected_schedules.settings = self.library.shared_settings
        self.target.product = "Note"
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        return fixture.ConnectedRotationTests.note_rotation(self)[1]

    async def test_native_saved_note_actions_recover_lost_replies_from_real_connected_owner(self):
        await self.run_native_saved_note_actions()

    async def test_virtual_note_device_actions_recover_without_touching_flagship(self):
        await self.run_native_saved_note_actions(virtual=True)

    async def test_native_saved_note_rotation_deleted_after_lookup_never_dispatches(self):
        await self.run_native_saved_note_actions(delete_after="rotation_get")

    async def test_native_saved_note_rotation_deleted_after_prepare_never_dispatches(self):
        await self.run_native_saved_note_actions(delete_after="rotation_publish_prepare")

    async def test_native_saved_flagship_rotation_deleted_after_lookup_never_dispatches(self):
        import json
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import patch

        from custom_components.vestahome import native_actions
        from custom_components.vestahome.connected_publication import ConnectedPublication
        from custom_components.vestahome.domain.saved_rotation import ROOT_ID

        definition, _, _ = await self.rotation()
        policy = await self.send("alice", "policy")
        identity = str(uuid4())
        recipe = dict(
            collection=policy["collection"],
            generation=policy["generation"],
            command="rotation_save",
            arguments=dict(
                identity=identity,
                revision="0",
                name="Automation fixture",
                category_id=ROOT_ID,
                definition=to_data(definition),
            ),
        )
        prepared = await self.send("alice", "prepare", **recipe)
        saved = await self.send(
            "alice", "execute", **recipe, token=prepared["token"], confirmed=True
        )
        connected = self.library.connected_library
        resolve = self.library.connected_rotations.publications.context.resolve
        connected.publications = ConnectedPublication(connected, resolve, clock=lambda: self.now)
        send = connected.request

        async def delete_after_lookup(actor, payload, admission):
            reply = await send(actor, payload, admission)
            if json.loads(payload)["op"] == "rotation_get":
                current = await self.send("alice", "policy")
                deletion = recipe | dict(
                    generation=current["generation"],
                    command="rotation_delete",
                    arguments=dict(identity=identity, revision=saved["references"][0][1]),
                )
                permit = await self.send("alice", "prepare", **deletion)
                await self.send(
                    "alice", "execute", **deletion, token=permit["token"], confirmed=True
                )
            return reply

        async def administrator(_):
            return NS(is_active=True, is_admin=True)

        entry = NS(entry_id="synthetic")
        hass = NS(data={"vestahome_library": self.library}, auth=NS(async_get_user=administrator))
        call = NS(
            service="start_rotation",
            context=NS(user_id="offline-admin"),
            data=dict(config_entry_id=entry.entry_id, rotation_id=identity),
        )
        with (
            patch.object(connected, "request", delete_after_lookup),
            patch.dict(
                sys.modules,
                {
                    "custom_components.vestahome.websocket": NS(
                        _loaded_board=lambda *_: (entry, self.target)
                    )
                },
            ),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await native_actions.execute(hass, call)
        self.assertEqual(self.sends, [])

    async def run_native_saved_note_actions(self, *, delete_after=None, virtual=False):
        import json
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import patch

        from custom_components.vestahome import native_actions
        from custom_components.vestahome.connected_publication import ConnectedPublication
        from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.saved_rotation import ROOT_ID
        from custom_components.vestahome.native_catalogue import choices
        from custom_components.vestahome.note_history_store import NoteHistoryStore

        if virtual:
            owner, _ = fixture.ConnectedRotationTests.note_rotation(self)
            repository = await self.worker(lambda: self.store.history.repository)
            owner._store = NoteHistoryStore(repository, self.store, execute=self.worker)
            await self.worker(owner._store.initialize_note_target)
        else:
            await self.physical_note()
        connected = self.library.connected_library
        self.library.target_presentation = lambda: {
            "synthetic": ("physical", ""),
            NOTE_HISTORY_TARGET: ("playground", ""),
        }
        resolve = self.library.connected_rotations.publications.context.resolve
        connected.publications = ConnectedPublication(connected, resolve, clock=lambda: self.now)
        policy = await self.send("alice", "policy")
        frame = NoteMessage.blank()
        recipe = dict(
            product="Note",
            collection=policy["collection"],
            generation=policy["generation"],
            command="create",
            arguments=dict(
                category_id=SAVED_CATEGORY_ID, name="Automation fixture", message=frame.to_data()
            ),
        )
        prepared = await self.send("alice", "prepare", **recipe)
        saved = await self.send(
            "alice", "execute", **recipe, token=prepared["token"], confirmed=True
        )
        source = saved["references"][0][0]
        policy = await self.send("alice", "policy")
        rotation = str(uuid4())
        recipe.update(
            generation=policy["generation"],
            command="rotation_save",
            arguments=dict(
                identity=rotation,
                revision="0",
                name="Automation rotation",
                category_id=ROOT_ID,
                definition=dict(
                    version=2,
                    product="Note",
                    frequency_minutes=5,
                    duration_minutes=20,
                    entries=[
                        dict(
                            id=str(uuid4()), board=source, message=frame.to_data(), transition=None
                        )
                        for _ in range(2)
                    ],
                ),
            ),
        )
        prepared = await self.send("alice", "prepare", **recipe)
        saved_rotation = await self.send(
            "alice", "execute", **recipe, token=prepared["token"], confirmed=True
        )
        operations = []
        send = connected.request

        async def lose_reply(actor, payload, admission):
            op = json.loads(payload)["op"]
            operations.append(op)
            reply = await send(actor, payload, admission)
            if op == delete_after:
                current = await self.send("alice", "policy")
                deletion = dict(
                    product="Note",
                    collection=current["collection"],
                    generation=current["generation"],
                    command="rotation_delete",
                    arguments=dict(identity=rotation, revision=saved_rotation["references"][0][1]),
                )
                prepared_delete = await self.send("alice", "prepare", **deletion)
                await self.send(
                    "alice", "execute", **deletion, token=prepared_delete["token"], confirmed=True
                )
                return reply
            if op in {"publish_execute", "rotation_publish_execute"}:
                raise OSError("Synthetic lost automation reply")
            return reply

        async def administrator(_):
            return NS(is_active=True, is_admin=True)

        entry = NS(entry_id="synthetic")
        hass = NS(data={"vestahome_library": self.library}, auth=NS(async_get_user=administrator))
        boards, rotations = await choices(hass)
        selector = dict(config_entry_id=entry.entry_id)
        device = NS(identifiers={("vestahome", NOTE_HISTORY_TARGET)}, config_entries={"synthetic"})
        registry = NS(
            async_get=lambda _: NS(async_get=lambda key: device if key == "sibling" else None)
        )
        if virtual:
            entry.domain = "vestahome"
            entry.data = {CONF_PLAYGROUND: True}
            entry.unique_id = PLAYGROUND_UNIQUE_ID
            self.target.virtual = True
            hass.config_entries = NS(async_get_entry=lambda _: entry)
            selector = dict(device_id="sibling")
        self.assertIn({"value": source, "label": "Automation fixture (Note)"}, boards)
        self.assertIn({"value": rotation, "label": "Automation rotation (Note)"}, rotations)
        call = NS(
            service="publish_saved_board",
            context=NS(user_id="offline-admin"),
            data=dict(**selector, saved_board_id=saved["references"][0][0]),
        )
        with (
            patch.object(connected, "request", lose_reply),
            patch.dict(
                sys.modules,
                {
                    "homeassistant.helpers": NS(device_registry=registry),
                    "custom_components.vestahome.websocket": NS(
                        _loaded_board=lambda *_: (entry, self.target)
                    ),
                },
            ),
        ):
            result = await native_actions.execute(hass, call)
            self.assertEqual(result["outcome"], "published")
            self.assertEqual(operations[-2:], ["publish_execute", "publish_original"])
            call.service = "start_rotation"
            call.data = dict(**selector, rotation_id=rotation)
            if delete_after == "rotation_get":
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    await native_actions.execute(hass, call)
                self.assertNotIn("rotation_publish_execute", operations)
                self.assertEqual(self.sends, [frame])
                return
            result = await native_actions.execute(hass, call)
            if delete_after:
                self.assertNotEqual(result["outcome"], "started")
                self.assertEqual(operations.count("rotation_publish_execute"), 1)
                self.assertEqual(self.sends, [frame])
                return
            self.assertEqual(result["outcome"], "started")
            if virtual:
                self.assertEqual(operations.count("publish_execute"), 1)
                self.assertEqual(operations.count("rotation_publish_execute"), 1)
                self.assertEqual(operations[-1], "rotation_publish_original")
                call.data = selector
                call.service = "refresh_board"
                self.assertEqual((await native_actions.execute(hass, call))["outcome"], "refreshed")
                call.service = "stop_rotation"
                self.assertEqual((await native_actions.execute(hass, call))["outcome"], "stopped")
                self.assertEqual((await native_actions.execute(hass, call))["outcome"], "idle")
                self.assertEqual((await owner.snapshot())["revision"], 2)
                self.assertFalse(self.sends)
                device.config_entries.clear()
                with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                    await native_actions.execute(hass, call)
                return
        self.assertEqual(operations[-2:], ["rotation_publish_execute", "rotation_publish_original"])
        self.assertEqual(self.sends, [frame, frame])

    async def test_physical_note_publication_original_survives_replacement_without_a_resend(self):
        from custom_components.vestahome.connected_publication import ConnectedPublication
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        await self.physical_note()
        history_path = self.store.path
        connected = self.library.connected_library
        resolve = self.library.connected_rotations.publications.context.resolve
        connected.publications = ConnectedPublication(connected, resolve, clock=lambda: self.now)
        operation = str(uuid4())
        fields = dict(
            operation=operation,
            target=BOARD,
            message=encode(NoteMessage.blank()),
            options={"strategy": "column", "step_size": 2, "step_interval_ms": 25},
        )
        prepared = await self.api("alice", "publish_prepare", **fields)
        confirmation = dict(operation=operation, permit=prepared["permit"], confirmed=False)
        self.assertEqual(self.sends, [])
        self.uncertain = True
        attempted = await self.api("alice", "publish_execute", **confirmation)
        self.assertEqual(attempted["state"], "uncertain")
        await connected.publications.close()
        self.library.service._history = HistoryInstallation(history_path)
        connected.publications = ConnectedPublication(connected, resolve, clock=lambda: self.now)
        self.assertEqual(
            await self.api(
                "alice", "publish_original", operation=operation, permit=prepared["permit"]
            ),
            attempted,
        )
        self.assertEqual(await self.api("alice", "publish_prepare", **fields), attempted)
        self.assertEqual(await self.api("alice", "publish_execute", **confirmation), attempted)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.api(
                "bob", "publish_original", operation=operation, permit=prepared["permit"]
            )
        self.assertEqual(self.sends, [NoteMessage.blank()])
        self.assertEqual(self.send_options, [fields["options"]])

    async def test_physical_note_rotation_uses_native_target_and_retains_original_and_history(self):
        from dataclasses import replace
        from unittest.mock import patch

        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.rotations import RotationTransition
        from tests.test_connected_rotation_host import TICKS_PER_MINUTE

        definition = await self.physical_note()
        history = self.library.service._history
        await self.worker(history.prepare_capture)
        records = await self.worker(lambda: history.repository)
        strategies = ("column", "reverse-column")
        definition = replace(
            definition,
            entries=tuple(
                replace(entry, transition=RotationTransition(strategy, 25, 2))
                for entry, strategy in zip(definition.entries, strategies, strict=True)
            ),
        )
        host = self.library.connected_rotations
        ticks = [0]
        host.runtime.clock = lambda: ticks[0]
        prepared = await self.api(
            "alice",
            "rotation_publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            product="Note",
            name="Physical Note rotation",
            definition=to_data(definition),
        )
        self.assertEqual(self.sends, [])
        with patch.object(records, "_after_commit", side_effect=OSError("lost worker reply")):
            receipt = await self.execute_rotation(prepared)
            self.assertTrue(receipt["first_acknowledged"])
        await self.check_publication_readback("alice", receipt, rotation=True)
        self.assertEqual(self.sends, [NoteMessage.blank()])
        ticks[0] = 5 * TICKS_PER_MINUTE
        self.uncertain = True
        from custom_components.vestahome.domain.rotation_execution import RunError

        with self.assertRaises(RunError):
            await host.tick()
        self.assertEqual(self.sends, [NoteMessage.blank()] * 2)
        self.assertEqual(
            self.send_options,
            [dict(strategy=strategy, step_interval_ms=25, step_size=2) for strategy in strategies],
        )
        # Drop the in-memory permit to exercise the durable original lookup.
        host.publications.plans.clear()
        host.publications.context.permits.clear()
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(
            (original["target"], original["state"], original["acknowledged_slots"]),
            (BOARD, "uncertain", 1),
        )
        await host.tick()
        self.assertEqual(len(self.sends), 2)
        history = await self.api("controller", "rotation_history_mixed", product="Note")
        (row,) = history["entries"]
        self.assertEqual(row["target_id"], BOARD)
        verified = await self.api(
            "controller",
            "rotation_history_get",
            product="Note",
            identity=row["identity"],
            revision=row["revision"],
            cursor=0,
        )
        self.assertEqual(verified["definition"]["product"], "Note")
        self.assertEqual([slot["slot"] for slot in verified["slots"]], [0])

    async def test_scheduled_physical_note_board_recovers_original_without_replay(self):
        from datetime import timedelta

        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.scheduling import ScheduleError
        from tests.test_scheduling import definition, request

        await self.physical_note()
        snapshot = await self.worker(self.store.snapshot)
        wrong = request(
            snapshot,
            id=str(uuid4()),
            definition=definition(target=BOARD) | {"message": encode(LogicalMessage.blank())},
        )
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await self.send(
                "alice", "schedule_change", change=wrong, private=False, confirmed=False
            )

        frame = NoteMessage.blank()
        options = {"strategy": "reverse-column", "step_size": 2, "step_interval_ms": 25}
        fields = definition(target=BOARD) | {"message": encode(frame), "options": options}
        change = request(snapshot, id=str(uuid4()), definition=fields)
        result = await self.send(
            "alice", "schedule_change", change=change, private=False, confirmed=False
        )
        self.assertEqual(result["entries"][0]["id"], change["id"])
        original = await self.send(
            "alice",
            "schedule_original",
            store_id=change["store_id"],
            operation=change["request_id"],
        )
        self.assertEqual(original["outcome"], "committed")
        current = await self.send("alice", "schedules")
        point = await self.send(
            "alice", "schedule_get", id=change["id"], generation=current["generation"]
        )
        self.assertEqual(point["entry"]["message"], encode(frame))
        self.assertEqual(point["entry"]["options"], options)
        self.assertEqual(self.sends, [])

        self.uncertain = True
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [frame])
        self.assertEqual(self.send_options, [options])
        latest = await self.worker(self.store.snapshot)
        self.assertEqual(latest["entries"][0]["reason"], "delivery_uncertain")

    async def test_retired_first_claim_never_publishes_the_parent_with_two_survivors(self):
        await self.check_retired_first_claim(note=False)

    async def test_retired_note_claim_retains_manual_original_after_lost_reply_and_restart(self):
        await self.physical_note()
        await self.check_retired_first_claim(note=True)

    async def check_retired_first_claim(self, *, note):
        from datetime import timedelta
        from unittest.mock import patch
        from uuid import UUID

        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_execution import (
            FirstSlotOutcome,
            RunStatus,
            SlotOutcome,
        )
        from custom_components.vestahome.domain.rotations import (
            TICKS_PER_MINUTE,
            BoardRotation,
            RotationEntry,
        )
        from custom_components.vestahome.schedule_store import ScheduleStore
        from tests.test_scheduling import definition, request

        host = self.library.connected_rotations
        host.clock = lambda: self.now
        ticks = [0]
        host.runtime.clock = lambda: ticks[0]
        frame = NoteMessage.blank() if note else LogicalMessage.blank()

        def mutate(command, **arguments):
            intent = dict(command=command, arguments=arguments, generation=self.generation())
            if note:
                intent["product"] = "Note"
            token = self.request("alice", "prepare", **intent)["token"]
            return self.request("alice", "execute", token=token, **intent, confirmed=True)[
                "references"
            ][0]

        def create():
            return mutate(
                "create", category_id=SAVED_CATEGORY_ID, name=str(uuid4()), message=frame.to_data()
            )

        sources = [await self.worker(create) for _ in range(3)]
        entries = tuple(RotationEntry(uuid4(), UUID(key), frame) for key, _ in sources)
        change = request(
            await self.worker(self.store.snapshot),
            id=str(uuid4()),
            definition=definition(target=BOARD) | {"message": encode(BoardRotation(entries))},
        )
        created = await self.send(
            "alice", "schedule_rotation_change", change=change, private=True, confirmed=False
        )
        await self.library.scheduler.tick()
        claim = host.store.claim

        def retire_first(identity, elapsed):
            claimed = claim(identity, elapsed)
            mutate("delete", identity=sources[0][0], revision=sources[0][1])
            return claimed

        def check_joint(connection):
            self.assertEqual(
                connection.execute("SELECT outcome FROM rotation_run_slots").fetchall(),
                [("skipped",)],
            )
            self.assertEqual(
                connection.execute("SELECT occurrence_state FROM schedule_occurrences").fetchall(),
                [("missed",)],
            )
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM publication_activity").fetchone(), (0,)
            )

        history = await self.worker(lambda: self.store.history.repository)
        publish = request(
            created,
            "publish_now",
            id=change["id"],
            revision=created["entries"][0]["revision"],
            override_quiet=False,
            confirm=True,
        )
        with (
            patch.object(host.store, "claim", new=retire_first),
            patch.object(history, "_before_commit", side_effect=check_joint) as commit,
            patch.object(history, "_after_commit", side_effect=OSError("lost reply")),
            patch.object(self.store, "finish", side_effect=AssertionError("second settlement")),
        ):
            if note:
                await self.send(
                    "alice", "schedule_change", change=publish, private=False, confirmed=False
                )
            else:
                self.now += timedelta(minutes=1)
                await self.library.scheduler.tick()
        commit.assert_called_once()
        (run,) = await host.call(recent_runs, host.store, 10)
        self.assertEqual((run.status, run.last.outcome), (RunStatus.ACTIVE, SlotOutcome.SKIPPED))
        self.assertEqual(self.sends, [])
        reopened = ScheduleStore(self.store.path)
        (occurrence,) = (await self.worker(reopened.snapshot))["entries"]
        self.assertEqual((occurrence["state"], occurrence["reason"]), ("missed", "rotation_source"))
        ticks[0] = 5 * TICKS_PER_MINUTE
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        retained = await host.call(host.store.original, run.id)
        self.assertIs(retained.first_outcome, FirstSlotOutcome.SKIPPED)
        self.assertEqual(retained.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(retained.last.entry, entries[1].id)
        if note:
            self.library.service._schedules = reopened
            original = await self.send(
                "alice",
                "schedule_original",
                store_id=publish["store_id"],
                operation=publish["request_id"],
            )
            self.assertEqual(original["outcome"], "rotation_source")
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [frame])

    async def test_scheduled_physical_note_rotation_keeps_uncertain_delivery(self):
        from datetime import timedelta

        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from tests.test_scheduling import definition as schedule_definition
        from tests.test_scheduling import request

        definition = await self.physical_note()
        snapshot = await self.worker(self.store.snapshot)
        fields = schedule_definition(target=BOARD) | {"message": encode(definition)}
        change = request(snapshot, id=str(uuid4()), definition=fields)
        result = await self.send(
            "alice", "schedule_rotation_change", change=change, private=True, confirmed=False
        )
        self.assertEqual(result["entries"][0]["id"], change["id"])
        self.assertEqual(self.sends, [])
        self.uncertain = True
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        stored = await self.worker(self.store.snapshot)
        self.assertEqual(
            self.sends,
            [NoteMessage.blank()],
            [(row["state"], row["reason"]) for row in stored["entries"]],
        )
        run = await self.api("alice", "rotation_publish_pending", target=BOARD)
        self.assertEqual(
            (run["target"], run["state"], run["acknowledged_slots"]), (BOARD, "uncertain", 0)
        )
        snapshot = await self.worker(self.store.snapshot)
        row = next(entry for entry in snapshot["entries"] if entry["id"] == change["id"])
        self.assertEqual(row["reason"], "delivery_uncertain")

    async def test_pending_rotation_absence_cannot_cross_retired_admission(self):
        from unittest.mock import patch

        _, access, _ = await self.rotation()
        owner = self.library.connected_rotations
        collection = (await self.send("alice", "policy"))["collection"]
        entered, release = asyncio.Event(), asyncio.Event()
        call = owner.call

        async def hold_active(operation, *args, **kwargs):
            result = await call(operation, *args, **kwargs)
            if operation == owner.store.active:
                entered.set()
                await release.wait()
            return result

        allowed = True

        def admission():
            if not allowed:
                raise LibraryError("retired_discovery")

        request = {"op": "rotation_publish_pending", "collection": collection, "target": BOARD}
        with patch.object(owner, "call", side_effect=hold_active):
            pending = asyncio.create_task(
                owner.publications.request(access, request, admission, None)
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                allowed = False
            finally:
                release.set()
            with self.assertRaisesRegex(LibraryError, "retired_discovery"):
                await pending
        self.assertEqual(self.sends, [])

    async def test_expired_permit_reports_known_no_dispatch_and_never_starts(self):
        ticks = [0]
        self.library.connected_rotations.publications.context.timer = lambda: ticks[0]
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation("alice")
        request = dict(
            operation=str(uuid4()),
            target=BOARD,
            name="Synthetic rotation",
            definition=to_data(definition),
        )
        prepared = await self.api("alice", "rotation_publish_prepare", **request)
        ticks[0] = 30
        duplicate = await self.api("alice", "rotation_publish_prepare", **request)
        self.assertEqual(duplicate, prepared | {"state": "expired"})
        result = await self.execute_rotation(prepared)
        self.assertEqual(result, duplicate)
        self.assertEqual(self.sends, [])

    async def test_legacy_single_board_execute_cannot_consume_rotation_permit(self):
        prepared = await self.prepare_rotation()
        result = await self.api(
            "alice",
            "publish_execute",
            operation=prepared["operation"],
            permit=prepared["permit"],
            confirmed=True,
        )
        self.assertIsNone(result)
        self.assertEqual(self.sends, [])
        result = await self.execute_rotation(prepared)
        self.assertEqual(result["state"], "running")

    async def test_foreign_run_requires_confirmation_and_stale_review_cannot_override_successor(
        self,
    ):
        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        self.assertEqual(peer["active_run"], first["operation"])
        with self.assertRaises(LibraryError):
            await self.execute_rotation(peer, "bob", False)
        self.assertEqual(len(self.sends), 1)
        successor = await self.prepare_rotation()
        await self.execute_rotation(successor)
        refused = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(refused["state"], "blocked")
        self.assertEqual(len(self.sends), 2)
        current = await self.api(
            "alice", "rotation_publish_original", operation=successor["operation"]
        )
        self.assertEqual(current["state"], "active")

    async def test_review_cannot_override_a_single_publish_that_replaced_the_run(self):
        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.publication_scope import (
            PUBLICATION_SCOPE,
            PublicationScope,
        )

        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        _, access, _ = await self.rotation()
        token = PUBLICATION_SCOPE.set(PublicationScope(access))
        try:
            await self.library.connected_rotations.publish_single(
                self.target,
                lambda: self.target.async_publish(LogicalMessage.blank(), admission=live),
                admission=live,
            )
        finally:
            PUBLICATION_SCOPE.reset(token)
        result = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(len(self.sends), 2)

    async def test_no_original_cannot_hide_a_retained_pre_admission_publisher(self):
        owner = self.library.connected_rotations
        prepared = await self.prepare_rotation()
        original_start = owner.start
        entered, release = asyncio.Event(), asyncio.Event()

        async def waiting(*args, **options):
            entered.set()
            await release.wait()
            return await original_start(*args, **options)

        owner.start = waiting
        task = asyncio.create_task(self.execute_rotation(prepared))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            with self.assertRaisesRegex(LibraryError, "publication_in_progress"):
                await self.api(
                    "alice", "rotation_publish_original", operation=prepared["operation"]
                )
        finally:
            release.set()
            await task
        self.assertEqual(len(self.sends), 1)

    async def test_shutdown_cancels_and_drains_a_retained_publisher_before_run_admission(self):
        owner = self.library.connected_rotations
        prepared = await self.prepare_rotation()
        entered = asyncio.Event()

        async def waiting(*_args, **_options):
            entered.set()
            await asyncio.Event().wait()

        owner.start = waiting
        task = asyncio.create_task(self.execute_rotation(prepared))
        async with asyncio.timeout(2):
            await entered.wait()
        await self.library.async_stop(None)
        with self.assertRaises(LibraryError):
            await task
        self.assertEqual(self.sends, [])
        self.assertEqual(self.library.service.state, "closed")
        self.assertIsNone(self.library.error)

    async def test_confirmed_other_group_override_replaces_only_the_reviewed_run(self):
        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        result = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(result["state"], "running")
        self.assertEqual(len(self.sends), 2)
        original = await self.api(
            "alice", "rotation_publish_original", operation=first["operation"]
        )
        self.assertEqual(original["state"], "replaced")

    async def test_uncertain_original_acknowledgement_is_owned_revision_bound_and_sends_nothing(
        self,
    ):
        prepared = await self.prepare_rotation()
        self.uncertain = True
        result = await self.execute_rotation(prepared)
        self.assertEqual(result["state"], "uncertain")
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["state"], "uncertain")
        from unittest.mock import patch

        # Discovery must return the admitted uncertain snapshot. A second read
        # by operation could instead observe a concurrently acknowledged run.
        store = self.library.connected_rotations.store
        with patch.object(store, "original_evidence", side_effect=AssertionError("second read")):
            discovered = await self.api("alice", "rotation_publish_pending", target=BOARD)
        self.assertEqual(discovered, original)
        self.assertNotIn("definition", discovered)
        self.assertNotIn("permit", discovered)
        self.assertIsNone(await self.api("bob", "rotation_publish_pending", target=BOARD))
        with self.assertRaises(LibraryError):
            await self.api("admin", "rotation_publish_original", operation=prepared["operation"])
        with self.assertRaises(LibraryError):
            await self.api(
                "alice",
                "rotation_publish_acknowledge",
                operation=prepared["operation"],
                revision=str(int(original["revision"]) + 1),
                confirmed=True,
            )
        acknowledged = await self.api(
            "alice",
            "rotation_publish_acknowledge",
            operation=prepared["operation"],
            revision=original["revision"],
            confirmed=True,
        )
        self.assertEqual(acknowledged["state"], "acknowledged")
        self.assertIsNone(await self.api("alice", "rotation_publish_pending", target=BOARD))
        self.assertEqual(len(self.sends), 1)

    async def test_reopened_host_reads_durable_original_without_replaying(self):
        prepared = await self.prepare_rotation()
        await self.execute_rotation(prepared)
        previous = self.library.connected_rotations
        await previous.close()
        reopened = ConnectedRotationHost(
            self.library.connected_library, self.library.scheduler.resolve, clock=lambda: self.now
        )
        self.library.connected_rotations = reopened
        self.library.scheduler.start_rotation = reopened.start_scheduled
        self.library.scheduler.rotation_tick = reopened.tick
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["state"], "interrupted")
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(len(self.sends), 1)
        self.assertIsNone(await self.execute_rotation(prepared))
        self.assertEqual(len(self.sends), 1)

    async def test_peer_private_source_and_malformed_ack_are_refused_without_poisoning_storage(
        self,
    ):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation("alice", private=True)
        with self.assertRaises(LibraryError):
            await self.api(
                "admin",
                "rotation_publish_prepare",
                operation=str(uuid4()),
                target=BOARD,
                name="Forbidden",
                definition=to_data(definition),
            )
        with self.assertRaises(LibraryError):
            await self.api(
                "alice",
                "rotation_publish_acknowledge",
                operation=str(uuid4()),
                revision="9" * 200,
                confirmed=True,
            )
        self.assertEqual(self.library.service.state, "ready")
        self.assertEqual(self.sends, [])


class RotationDeliveryRetentionTests(unittest.TestCase):
    def test_current_delivery_cursor_skips_anchor_and_page_reads(self):
        from contextlib import closing
        from sqlite3 import connect
        from types import SimpleNamespace

        from custom_components.vestahome import rotation_delivery_feed as feed

        with closing(connect(":memory:")) as database:
            database.execute(feed.STATEMENT)
            feed.seed(database)
            feed.append(database, SimpleNamespace(id=uuid4(), name="Synthetic rotation", slots=()))
            baseline = feed.read(database, {"after": None})
            query = dict(
                after=baseline["position"], epoch=baseline["epoch"], token=baseline["token"]
            )
            statements = []
            database.set_trace_callback(statements.append)
            self.assertEqual(feed.read(database, query), baseline)
            self.assertEqual(len(statements), 2)
            self.assertTrue(all(sql.startswith("SELECT") for sql in statements))
            for override in (
                {"token": str(uuid4())},
                {"epoch": str(uuid4())},
                {"after": baseline["position"] + 1},
            ):
                self.assertEqual(feed.read(database, query | override), baseline | {"gap": True})

    def test_retention_gap_keeps_all_available_pages_and_store_forks_reset(self):
        from contextlib import closing
        from sqlite3 import connect
        from types import SimpleNamespace

        from custom_components.vestahome import rotation_delivery_feed as feed

        with closing(connect(":memory:")) as database:
            database.execute(feed.STATEMENT)
            feed.seed(database)
            baseline = feed.read(database, {"after": None})
            run = SimpleNamespace(id=uuid4(), name="Synthetic rotation", slots=())
            for _ in range(feed.WINDOW + 2):
                feed.append(database, run)
            feed.validate(database)
            query = dict(after=0, epoch=baseline["epoch"], token=baseline["token"])
            page = feed.read(database, query)
            self.assertTrue(page["gap"])
            self.assertTrue(page["more"])
            self.assertEqual(page["deliveries"][0]["position"], 3)
            self.assertEqual(len(page["deliveries"]), feed.PAGE)
            query.update(after=page["position"], token=page["token"])
            following = feed.read(database, query)
            self.assertFalse(following["gap"])
            self.assertEqual(following["deliveries"][0]["position"], page["position"] + 1)
            fork = feed.read(database, query | {"token": str(uuid4())})
            self.assertTrue(fork["gap"])
            self.assertEqual(fork["deliveries"], [])
