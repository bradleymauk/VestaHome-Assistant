"""Real virtual coordinator and owned publication over isolated SQL, without HA."""

import ast
import asyncio
import json
import unittest
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.connected_target_current import read as read_current
from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import LocalApiError
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.publication_activity import PublicationActivityDelivery
from custom_components.vestahome.publication_author import computer_actor
from tests import test_connected_publication as publication_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


def presentation_type():
    presentation_path = (
        Path(__file__).parents[1] / "custom_components/vestahome/presentation_source.py"
    )
    presentation = ast.parse(presentation_path.read_text(encoding="utf-8"))
    presentation.body = [
        node
        for node in presentation.body
        if not isinstance(node, ast.ImportFrom) or node.module != "homeassistant.core"
    ]
    presentation_namespace = dict(
        __name__="custom_components.vestahome.presentation_offline",
        __package__="custom_components.vestahome",
        callback=lambda function: function,
    )
    exec(compile(presentation, str(presentation_path), "exec"), presentation_namespace)
    return presentation_namespace["PresentationSource"]


def playground_type():
    path = Path(__file__).parents[1] / "custom_components/vestahome/playground.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    # The only substituted boundary is HA's native setup exception. Execute the
    # complete product coordinator and all storage/authority owners unchanged.
    tree.body = [
        node
        for node in tree.body
        if not isinstance(node, ast.ImportFrom)
        or node.module not in {"homeassistant.exceptions", "presentation_source"}
    ]
    namespace = dict(
        __name__="custom_components.vestahome.playground_offline",
        __package__="custom_components.vestahome",
        ConfigEntryError=RuntimeError,
        PresentationSource=presentation_type(),
    )
    exec(compile(tree, str(path), "exec"), namespace)
    return namespace["PlaygroundCoordinator"]


class ConnectedPlaygroundPublicationTests(
    ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase
):
    loop_factory = PollingWorkerLoop
    asyncSetUp = publication_tests.ConnectedPublicationTests.asyncSetUp
    worker = publication_tests.ConnectedPublicationTests.worker
    send = publication_tests.ConnectedPublicationTests.send
    execute = publication_tests.ConnectedPublicationTests.execute
    original = publication_tests.ConnectedPublicationTests.original

    async def virtual(self, *, initialized=True, action_provider=None, history=None):
        installed = history or HistoryInstallation(self.directory / "publication.sqlite3")
        self.library.service._history = installed
        if initialized:
            await self.worker(
                installed.initialize if history is None else installed.validate_startup
            )
            self.records = await self.worker(lambda: installed.repository)
            self.audit = AttributionStore(self.directory / "action-attribution.sqlite3")
            await self.worker(self.audit.initialize)
            self.library.service.attribution_store = self.audit
        target = playground_type()(
            self.library,
            target_id="native_virtual",
            name=lambda: "Playground Assistant",
            action_provider=action_provider,
        )
        await target.async_start()
        self.addAsyncCleanup(target.async_shutdown)
        descriptor = AssistantPlaygroundTarget(
            assistant_playground_identity(self.library.shared_settings.host.store.context[0]),
            "native_virtual",
            "Heart",
        )

        def provider():
            asyncio.get_running_loop()
            return descriptor

        self.library.assistant_playground = provider
        self.host.resolve = lambda native: target if native == "native_virtual" else None
        self.virtual_target, self.descriptor = target, descriptor
        self.binding = BoardBindings({}, frozenset())
        # No hardware profile is added: only trusted virtual metadata resolves it.
        return target

    async def prepare_virtual(self, caller="alice"):
        return await self.send(
            caller,
            "publish_prepare",
            operation=str(uuid4()),
            target=self.descriptor.identity,
            message=json.loads(LogicalMessage(tuple(("A",) * 22 for _ in range(6))).to_json()),
            options={},
        )

    async def test_passive_metadata_observer_does_not_acquire_content_view_or_polling(self):
        target = await self.virtual(initialized=False)
        updates, closes = [], []
        with patch.object(
            target, "_attach_presentation", side_effect=AssertionError("No content-view admission")
        ):
            remove = target.async_add_metadata_listener(
                lambda: updates.append(True), lambda: closes.append(True)
            )
            self.assertFalse(target._presentation_listeners)
            self.assertEqual(len(target._metadata_listeners), 1)
            target._notify_presentation()
            self.assertEqual(updates, [True])
            self.assertIsNone(remove())
            self.assertIsNone(remove())
            self.assertFalse(target._metadata_listeners)
            target._notify_presentation()
            self.assertEqual(updates, [True])
            self.assertEqual(closes, [])

    async def test_callback_removal_fences_delivery_and_new_listeners_wait_for_next_update(self):
        target = await self.virtual(initialized=False)
        events = []

        def update():
            remove_retired()
            target.async_add_metadata_listener(lambda: events.append("new"), lambda: None)

        remove_first = target.async_add_presentation_listener(update, lambda: None)
        remove_retired = target.async_add_metadata_listener(
            lambda: events.append("retired"), lambda: None
        )
        target._notify_presentation()
        self.assertEqual(events, [])
        remove_first()
        target._notify_presentation()
        self.assertEqual(events, ["new"])

    async def test_failed_content_listener_releases_polling_and_leaves_metadata_active(self):
        target = await self.virtual(initialized=False)
        events = []

        def failed_update():
            raise RuntimeError("private failure details")

        with patch.object(
            target, "_attach_presentation", return_value=lambda: events.append("detach")
        ):
            remove = target.async_add_presentation_listener(
                failed_update, lambda: events.append("close")
            )
        target.async_add_metadata_listener(
            lambda: events.append("metadata"), lambda: events.append("metadata close")
        )
        with self.assertLogs(level="ERROR") as captured:
            target._notify_presentation()
        self.assertNotIn("private failure details", "\n".join(captured.output))
        target._notify_presentation()
        remove()
        await target.async_shutdown()
        self.assertEqual(events, ["detach", "close", "metadata", "metadata", "metadata close"])
        self.assertFalse(target._presentation_listeners)
        self.assertFalse(target._metadata_listeners)

    async def test_playground_ack_runs_selected_action_once_and_current_reads_do_not_repeat_it(
        self,
    ):
        from custom_components.vestahome.publish_action_settings import baseline
        from tests.test_publish_actions import fixture

        actions, hass, _, _ = fixture()
        hass.config_entries.rows[1].entry_id = "native_virtual"
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        actions.save("native_virtual", baseline(None), selected, lambda: None)
        self.addAsyncCleanup(actions.stop)
        target = await self.virtual(action_provider=lambda: actions)
        result = await self.execute(await self.prepare_virtual())
        self.assertEqual(result["state"], "published")
        await asyncio.gather(*tuple(actions.dispatcher.tasks))
        self.assertEqual(len(hass.services.calls), 1)
        domain, service, data, _ = hass.services.calls[0]
        self.assertEqual((domain, service), ("script", "turn_on"))
        self.assertEqual(data["entity_id"], "script.visible_name")
        self.assertEqual(data["variables"]["vestahome"]["entry_id"], "native_virtual")
        await self.send(
            "alice", "target_current", collection=self.collection, target=self.descriptor.identity
        )
        self.assertEqual(len(hass.services.calls), 1)
        self.assertEqual(target.data.bits[0][0], "A")
        self.assertEqual(self.sends, [])

    async def test_playground_action_failure_keeps_the_successful_virtual_publication(self):
        from custom_components.vestahome.publish_action_settings import baseline
        from tests.test_publish_actions import fixture

        actions, hass, _, _ = fixture()
        hass.config_entries.rows[1].entry_id = "native_virtual"
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        actions.save("native_virtual", baseline(None), selected, lambda: None)
        hass.services.failure = RuntimeError("synthetic action failure")
        self.addAsyncCleanup(actions.stop)
        target = await self.virtual(action_provider=lambda: actions)
        result = await self.execute(await self.prepare_virtual())
        await asyncio.gather(*tuple(actions.dispatcher.tasks))
        self.assertEqual(result["state"], "published")
        self.assertEqual(target.data.bits[0][0], "A")
        self.assertEqual(actions.snapshot()["boards"][1]["outcome"], "failed")

    async def test_playground_failed_or_blocked_commit_never_starts_script(self):
        from custom_components.vestahome.publish_action_settings import baseline
        from tests.test_publish_actions import fixture

        actions, hass, _, _ = fixture()
        hass.config_entries.rows[1].entry_id = "native_virtual"
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        actions.save("native_virtual", baseline(None), selected, lambda: None)
        self.addAsyncCleanup(actions.stop)
        target = await self.virtual(initialized=False, action_provider=lambda: actions)

        for reason in ("quiet_hours", "policy_denied"):

            def blocked(reason=reason):
                raise PermissionError(reason)

            with self.assertRaises(LocalApiError):
                await target._async_publish_captured(LogicalMessage.blank(), admission=blocked)
            self.assertFalse(actions.dispatcher.tasks)
            self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
            self.assertEqual(hass.services.calls, [])

        async def failed(*_args, **_kwargs):
            raise OSError("synthetic commit failure")

        with patch.object(self.library.service, "async_publish_with_history", failed):
            with self.assertRaises(LocalApiError):
                await target._async_publish_captured(LogicalMessage.blank())
        self.assertFalse(actions.dispatcher.tasks)
        self.assertEqual(hass.services.calls, [])

    async def test_playground_publish_does_not_wait_for_script_start(self):
        from custom_components.vestahome.publish_action_settings import baseline
        from tests.test_publish_actions import fixture

        actions, hass, _, _ = fixture()
        hass.config_entries.rows[1].entry_id = "native_virtual"
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        actions.save("native_virtual", baseline(None), selected, lambda: None)
        self.addAsyncCleanup(actions.stop)
        target = await self.virtual(action_provider=lambda: actions)
        entered, release = asyncio.Event(), asyncio.Event()

        async def starting():
            entered.set()
            await release.wait()

        hass.services.callback = starting
        try:
            result = await asyncio.wait_for(self.execute(await self.prepare_virtual()), 2)
            await asyncio.wait_for(entered.wait(), 1)
            self.assertEqual(result["state"], "published")
            self.assertEqual(target.data.bits[0][0], "A")
            self.assertFalse(release.is_set())
        finally:
            release.set()
            await asyncio.gather(*tuple(actions.dispatcher.tasks))

    async def test_current_uses_normal_owned_target_and_never_publishes(self):
        target = await self.virtual()
        before = await self.library.service.async_get_playground()
        result = await self.send(
            "alice", "target_current", collection=self.collection, target=self.descriptor.identity
        )
        self.assertEqual(
            result,
            dict(
                format=1,
                collection=self.collection,
                target=self.descriptor.identity,
                message=json.loads(target.data.to_json()),
            ),
        )
        self.assertEqual(await self.library.service.async_get_playground(), before)
        self.assertEqual(self.sends, [])
        self.assertEqual(self.host.permits, {})

    async def test_both_virtual_currents_retire_during_final_policy_read(self):
        from tests.test_note_playground import frame_with, publish_frame

        target = await self.virtual()
        events = []
        store = publication_tests.MemoryStore()
        note = self.library.note_playground = NotePlayground(store, activity=events.append)
        await note.snapshot(refresh=live)
        await publish_frame(NotePlayground(store), 0, frame_with("A"))
        host = self.library.connected_library
        call = host._call
        for identity in (
            self.descriptor.identity,
            publication_tests.VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        ):
            for op in ("target_observed", "target_current"):
                for change in ("revision", "backup", "role"):
                    with self.subTest(identity=identity, op=op, change=change):
                        checks = 0

                        async def held(work, change=change, identity=identity, **kwargs):
                            nonlocal checks
                            result = await call(work, **kwargs)
                            if (
                                isinstance(work, partial)
                                and work.func == host.repository.require_collection
                            ):
                                checks += 1
                                if checks == 2:
                                    if change == "backup":
                                        self.library.service.backup_paused = True
                                    elif change == "role":
                                        self.roles.execution_epoch += 1
                                    elif identity == self.descriptor.identity:
                                        target._snapshot = replace(
                                            target._snapshot, revision=target.current_revision + 1
                                        )
                                    else:
                                        note.current_revision += 1
                            return result

                        try:
                            with patch.object(host, "_call", held), self.assertRaises(LibraryError):
                                await self.send(
                                    "alice", op, collection=self.collection, target=identity
                                )
                        finally:
                            self.library.service.backup_paused = False
                        self.assertEqual(checks, 2)
                        self.assertEqual(events, [])
        self.assertEqual(self.sends, [])
        self.assertEqual(self.host.permits, {})

    async def test_direct_virtual_current_rechecks_visibility_and_owner_without_registry(self):
        await self.virtual()
        host = self.library.connected_library
        note = self.library.note_playground = NotePlayground(publication_tests.MemoryStore())
        provider = self.library.assistant_playground
        scheduler = SimpleNamespace(
            target_visible=lambda _: True, target_visibility_stamp=lambda _: 1
        )
        note_target = publication_tests.VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        for identity in (self.descriptor.identity, note_target):
            for retire in ("visibility", "replacement"):
                with self.subTest(identity=identity, retire=retire):
                    self.library.note_playground = note
                    self.library.assistant_playground = provider
                    scheduler.target_visible = lambda _: True
                    checks = 0

                    async def policy(work, *, read, identity=identity, retire=retire):
                        nonlocal checks
                        self.assertTrue(read)
                        checks += 1
                        if checks == 2:
                            if retire == "visibility":
                                scheduler.target_visible = lambda _: False
                                note.target_presentation_epoch += 1
                            elif identity == note_target:
                                self.library.note_playground = None
                            else:
                                self.library.assistant_playground = lambda: None
                        return {"collection": self.collection}

                    request = dict(
                        op="target_observed", collection=self.collection, target=identity
                    )
                    with (
                        patch.object(host, "_call", policy),
                        patch.object(self.library, "scheduler", scheduler),
                        self.assertRaisesRegex(LibraryError, "publication_target_unavailable"),
                    ):
                        await read_current(host, None, request, live, lambda _: None)
                    self.assertEqual(checks, 2)
        self.assertEqual(self.sends, [])

    async def test_current_retires_when_target_is_removed_while_refreshing(self):
        target = await self.virtual()
        refresh = target.async_request_refresh

        async def retire():
            await refresh()
            self.library.assistant_playground = lambda: None

        target.async_request_refresh = retire
        with self.assertRaises(LibraryError):
            await self.send(
                "alice",
                "target_current",
                collection=self.collection,
                target=self.descriptor.identity,
            )
        self.assertEqual(self.sends, [])

    async def test_observed_current_never_requests_another_refresh(self):
        target = await self.virtual()
        with patch.object(target, "async_request_refresh") as refresh:
            request = dict(collection=self.collection, target=self.descriptor.identity)
            result = await self.send("alice", "target_observed", **request)
            self.assertEqual(result["message"], json.loads(target.data.to_json()))
            target.last_update_success = False
            with self.assertRaises(LibraryError):
                await self.send("alice", "target_observed", **request)
            refresh.assert_not_called()
        self.assertEqual(self.sends, [])

    async def test_normal_owned_publish_commits_virtual_current_and_history_once(self):
        target = await self.virtual()
        entry = SimpleNamespace(entry_id="native_virtual", domain="vestahome", options={})
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=lambda _: entry))
        activity = self.library.service.publication_activity = PublicationActivityDelivery(
            hass, lambda: self.records, self.worker
        )
        self.message = json.loads(LogicalMessage(tuple(("A",) * 22 for _ in range(6))).to_json())
        source = await self.worker(partial(self.create_product_board, "alice", "Saved", "Flagship"))
        request = dict(
            operation=str(uuid4()),
            target=self.descriptor.identity,
            message=self.message,
            options={},
            source_id=source["id"],
        )
        prepared = await publication_tests.concurrent_review(self, "alice", request)
        self.assertEqual(target.data, LogicalMessage.blank())
        result = await self.execute(prepared)
        self.assertEqual(await self.execute(prepared), result)
        self.assertEqual(result["state"], "published")
        self.assertEqual(target.data.bits[0][0], "A")
        current = await self.library.service.async_get_playground()
        metadata, rows = await self.library.service.async_history_metadata()
        self.assertEqual(current.revision, 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].target_name, "Playground Assistant")
        self.assertEqual(rows[0].source, "playground")
        actor = await self.worker(
            partial(self.audit.resolve, metadata.store_id, "publish", rows[0].identity)
        )
        self.assertEqual(actor, computer_actor("alice"))
        self.assertEqual(await self.original(prepared), result)
        await self.host.close()
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        self.assertEqual(await self.original(prepared), result)
        self.assertEqual(await self.send("alice", "publish_prepare", **request), result)
        self.assertEqual(await self.execute(prepared), result)
        events = await self.worker(partial(activity._read, 0))
        self.assertEqual([event.entry_id for _, event in events], [entry.entry_id])
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual((await self.library.service.async_history_metadata())[0], metadata)

    async def test_first_publication_initializes_history_and_settles_the_original(self):
        target = await self.virtual(initialized=False)
        prepared = await self.prepare_virtual()
        self.assertFalse((self.directory / "publication.sqlite3").exists())
        result = await self.execute(prepared)
        self.assertEqual(result["state"], "published")
        self.assertEqual(await self.original(prepared), result)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        _, rows = await self.library.service.async_history_metadata()
        self.assertEqual(len(rows), 1)
        self.assertEqual(target.data.bits[0][0], "A")

    async def test_deleting_history_does_not_retire_or_replay_the_publication_original(self):
        await self.virtual()
        prepared = await self.prepare_virtual()
        result = await self.execute(prepared)
        self.assertEqual(result["state"], "published")
        metadata, rows = await self.library.service.async_history_metadata()
        await self.worker(
            partial(
                self.records.delete,
                metadata.store_id,
                metadata.revision,
                str(uuid4()),
                (rows[0].identity,),
            )
        )
        await self.host.close()
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        self.assertEqual(await self.original(prepared), result)
        self.assertEqual(await self.execute(prepared), result)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual((await self.library.service.async_history_metadata())[1], ())

    async def test_virtual_flagship_permit_expires_when_current_changes(self):
        await self.virtual()
        earlier = await self.prepare_virtual()
        newer = await self.prepare_virtual()
        self.assertEqual((await self.execute(newer))["state"], "published")
        self.assertEqual((await self.execute(earlier))["state"], "blocked")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)

    async def test_virtual_original_survives_loss_after_sql_commit(self):
        target = await self.virtual()
        prepared = await self.prepare_virtual()
        with patch.object(HistoryRepository, "_after_commit", side_effect=OSError):
            result = await self.execute(prepared)
        self.assertEqual(result["state"], "uncertain")
        self.assertEqual((await self.original(prepared))["state"], "published")
        await self.host.close()
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        self.library.service._history = HistoryInstallation(self.records._path)
        await self.library.service.async_start_history()
        self.assertEqual((await self.original(prepared))["state"], "published")
        self.assertEqual((await self.execute(prepared))["state"], "published")
        with self.assertRaisesRegex(LibraryError, "invalid_publication"):
            await self.send(
                "alice",
                "publish_prepare",
                target=self.descriptor.identity,
                operation=prepared["operation"],
                message=target.data.to_data(),
                options={"strategy": "column"},
            )
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 1)
        self.assertEqual(self.sends, [])

    async def test_retired_virtual_descriptor_blocks_the_existing_permit(self):
        await self.virtual()
        prepared = await self.prepare_virtual()
        self.library.assistant_playground = lambda: None
        self.assertEqual((await self.execute(prepared))["state"], "blocked")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        self.assertEqual((await self.library.service.async_history_metadata())[1], ())

    async def test_loss_of_authority_immediately_before_commit_rolls_back_both_stores(self):
        await self.virtual()
        prepared = await self.prepare_virtual()
        original = self.records._before_commit

        def revoke(connection):
            state = self.roles.read()
            self.roles.change(
                state["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                live,
            )
            original(connection)

        self.records._before_commit = revoke
        result = await self.execute(prepared)
        self.assertEqual(result["state"], "uncertain")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        self.assertEqual((await self.library.service.async_history_metadata())[1], ())

    async def test_virtual_commit_keeps_event_loop_responsive(self):
        await self.virtual()
        prepared = await self.prepare_virtual()
        beats = 0

        async def pulse():
            nonlocal beats
            for _ in range(10):
                beats += 1
                await asyncio.sleep(0)

        result, _ = await asyncio.gather(self.execute(prepared), pulse())
        self.assertEqual(result["state"], "published")
        self.assertEqual(beats, 10)

    async def test_standalone_native_virtual_publish_keeps_its_existing_path(self):
        from types import SimpleNamespace

        from custom_components.vestahome.library_host import DATA_KEY
        from custom_components.vestahome.native_publication import publish_native_frame
        from custom_components.vestahome.native_publication_original import lookup

        target = await self.virtual()
        self.library.assistant_playground = lambda: None
        service = self.library.service
        hass = SimpleNamespace(data={DATA_KEY: SimpleNamespace(service=service)})
        entry = SimpleNamespace(entry_id="native_virtual")
        args = (hass, entry.entry_id, entry, target, LogicalMessage.blank())
        operation = str(uuid4())
        fields = dict(
            product="Flagship",
            actor="admin",
            lookup=lambda: (entry, target),
            authorize=live,
            operation=operation,
        )
        await publish_native_frame(*args, **fields)
        service._history = HistoryInstallation(self.records._path)
        await service.async_start_history()
        self.assertEqual(
            await lookup(service, operation, "admin", entry.entry_id, "Flagship", True),
            "published",
        )
        await publish_native_frame(*args, **fields)
        for change in (dict(options={"strategy": "column"}), dict(quiet_override=True)):
            with self.assertRaisesRegex(LibraryError, "publication_not_confirmed"):
                await publish_native_frame(*args, **fields, **change)
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 1)

    async def test_connected_history_keeps_portable_identity_when_native_target_is_unavailable(
        self,
    ):
        await self.virtual()
        prepared = await self.prepare_virtual()
        await self.execute(prepared)
        self.library.assistant_playground = lambda: None
        page = await self.send("alice", "history_list", collection=self.collection)
        self.assertEqual(page["entries"][0]["target"], self.descriptor.identity)
        self.assertNotIn("target_id", page["entries"][0])

    async def test_first_commit_rechecks_virtual_proof_on_loop_before_sql_commit(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        await self.virtual(initialized=False)
        prepared = await self.prepare_virtual()
        original = CommitFence._check_on_loop

        def retire(fence):
            self.library.assistant_playground = lambda: None
            original(fence)

        with patch.object(CommitFence, "_check_on_loop", retire):
            result = await self.execute(prepared)
        self.assertEqual(result["state"], "uncertain")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
