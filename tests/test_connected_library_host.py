"""Normal retained worker and existing gateway carrier over owned Library data."""

import asyncio
import json
import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from custom_components.vestahome import backup
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.connected_library_authority import ConnectedAuthority
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.connected_settings_policy import ConnectedSettingsGateway
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettings, SharedSettingsError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests import role_fixture
from tests.catalog_fixture import catalog_installation
from tests.schedule_due_fixture import native_target
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARDS, ZONES, initial, next_state


class ConnectedLibraryHostTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_mixed_recovery_uses_the_browser_lease_through_sqlite_commit(self):
        from custom_components.vestahome.connected_mixed_recovery import templates_request
        from custom_components.vestahome.library_host import DATA_KEY
        from custom_components.vestahome.template_store import TemplateStore

        created = await self.send(
            "controller",
            "prepare",
            command="create",
            generation=(await self.send("controller", "policy"))["generation"],
            arguments={
                "name": "Recovery fixture",
                "category_id": SAVED_CATEGORY_ID,
                "message": self.message,
            },
        )
        board = await self.send(
            "controller",
            "execute",
            command="create",
            generation=(await self.send("controller", "policy"))["generation"],
            token=created["token"],
            arguments={
                "name": "Recovery fixture",
                "category_id": SAVED_CATEGORY_ID,
                "message": self.message,
            },
            confirmed=False,
        )
        identity, revision = board["references"][0]
        values = {
            "command": "delete",
            "generation": board["generation"],
            "arguments": {"identity": identity, "revision": revision},
        }
        deleted = await self.send("controller", "prepare", **values)
        await self.send("controller", "execute", **values, token=deleted["token"], confirmed=True)

        def hide():
            connected = self.library.connected_library
            reviewer = connected.authority.capture(self.actors["controller"])
            templates = TemplateStore(connected.repository, reviewer, live)
            state = templates.initialize()
            return templates.mutate("hide", str(uuid4()), state["store_id"], 0, ["warm-welcome"])

        template = await self.worker(hide)
        arguments = {
            "command": "restore",
            "product": "Flagship",
            "board_ids": [identity],
            "generation": (await self.send("controller", "policy"))["generation"],
            "store_id": template["store_id"],
            "template_generation": template["generation"],
            "template_ids": ["warm-welcome"],
            "confirm": False,
        }
        hass = SimpleNamespace(data={DATA_KEY: self.library}, is_stopping=False)
        lease = SimpleNamespace(active=True)
        reviewer = SimpleNamespace(
            user_id="ha_admin",
            token_id="ha_browser",
            check_owner=lambda _: None,
            close=lambda: None,
        )

        async def request(op, **fields):
            return json.loads(
                await templates_request(
                    hass,
                    object(),
                    self.library,
                    lease,
                    json.dumps(dict(op=op, arguments=arguments, **fields)),
                    bind=AsyncMock(return_value=reviewer),
                )
            )

        token = await request("mixed_prepare")
        sql = self.library.connected_library.repository
        with patch.object(
            sql, "_before_commit", side_effect=lambda _: setattr(lease, "active", False)
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await request("mixed_execute", token=token)
        lease.active = True
        self.assertEqual(await request("mixed_reconcile", token=token), {"status": "pending"})
        self.assertEqual((await request("mixed_execute", token=token))["affected"], "2")

    async def test_read_timing_uses_normal_worker_and_omits_private_values(self):
        with self.assertLogs("custom_components.vestahome.library_read_timing", "DEBUG") as logs:
            result = await self.send("alice", "policy")
        self.assertIn("collection", result)
        text = " ".join(logs.output)
        for phase in ("queue", "worker", "query", "encoding"):
            self.assertIn(phase, text)
        self.assertNotIn(result["collection"], text)
        self.assertNotIn(result["group"], text)
        self.assertNotIn("alice", text)

    async def test_combined_metadata_read_logs_all_phases_on_the_normal_worker(self):
        policy = await self.send("alice", "policy")
        with self.assertLogs("custom_components.vestahome.library_read_timing", "DEBUG") as logs:
            await self.send(
                "alice",
                "library_metadata",
                collection=policy["collection"],
                generation=policy["generation"],
            )
        for phase in ("queue", "query", "encoding"):
            self.assertTrue(
                any(f"Library read library_metadata: {phase}" in row for row in logs.output)
            )

    async def test_note_reply_is_retired_when_its_owner_or_presentation_changes(self):
        policy = await self.send("alice", "policy")
        for change in ("owner", "presentation"):
            with self.subTest(change=change):
                started = asyncio.Event()
                release = asyncio.Event()

                async def held_reply(started=started, release=release):
                    started.set()
                    await release.wait()
                    return {"visible": True}

                owner = SimpleNamespace(snapshot=held_reply, target_presentation_epoch=0)
                self.library.note_playground = owner
                read = asyncio.create_task(
                    self.send(
                        "alice",
                        "target_current",
                        collection=policy["collection"],
                        target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    )
                )
                try:
                    await asyncio.wait_for(started.wait(), timeout=5)
                    if change == "owner":
                        self.library.note_playground = object()
                    else:
                        owner.target_presentation_epoch += 1
                finally:
                    release.set()
                with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                    await read

    async def test_virtual_note_only_authorized_current_advances_observation(self):
        from custom_components.vestahome.note_playground import NotePlayground
        from tests.test_note_playground import MemoryStore, frame_with, publish_frame

        events = []
        store = MemoryStore()
        self.library.note_playground = NotePlayground(store, activity=events.append)
        target = dict(
            collection=(await self.send("alice", "policy"))["collection"],
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        await self.send("alice", "target_current", **target)
        await publish_frame(NotePlayground(store), 0, frame_with("A"))
        await self.send("alice", "target_observed", **target)
        self.assertEqual(events, [])
        await self.send("alice", "target_current", **target)
        await self.send("alice", "target_current", **target)
        self.assertEqual(events, ["observed"])

    async def test_paired_note_schedule_uses_owned_route_and_recovers_original(self):
        from datetime import UTC, datetime, timedelta

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            VIRTUAL_NOTE_SCHEDULE_STORE_ID,
        )
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.note_playground import NotePlayground
        from custom_components.vestahome.schedule_store import ScheduleStore

        history_path = self.directory / "paired-note-publication.sqlite3"
        installation = HistoryInstallation(history_path)
        schedules = ScheduleStore(history_path, history=installation)
        await self.worker(schedules.initialize)
        history = await self.worker(lambda: installation.repository)
        store = NoteHistoryStore(history, schedules, execute=self.worker)
        await self.worker(store.initialize_note_target)
        self.library.note_playground = NotePlayground(store)
        persist = store.async_save_with_history

        async def lose_reply(*args, **kwargs):
            await persist(*args, **kwargs)
            raise OSError("synthetic lost schedule reply")

        collection = (await self.send("admin", "policy"))["collection"]
        frame = NoteMessage.blank().to_data()
        date = (datetime.now(UTC) + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M")

        async def request(command, action, actor="admin", *, confirmed=False, **fields):
            if command == "schedule_change":
                source = fields.pop("source_id", None)
                change = dict(op=action, store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID, **fields)
                private = change.pop("private", False)
                fields = dict(change=change, private=private, confirmed=confirmed)
                if source is not None:
                    fields["source_id"] = source
            elif command == "schedule_original":
                fields = dict(
                    store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID, operation=fields["request_id"]
                )
            elif command == "schedule_get":
                fields = dict(id=fields["id"], generation=str(fields["revision"]))
            return await self.send(actor, command, collection=collection, product="Note", **fields)

        with patch.object(
            self.library,
            "scheduler",
            SimpleNamespace(closed=False, timezone=lambda: "UTC", clock=lambda: datetime.now(UTC)),
        ):
            with self.assertRaisesRegex(LibraryError, "quiet_hours_unavailable"):
                await request("schedules", "list")
            await self.seed_settings(time_zone="UTC")
            initial = await request("schedules", "list")
            self.assertEqual(initial["generation"], "0")
            self.assertEqual(initial["time_zone"], "UTC")
            self.assertNotIn("snapshot_tag", initial)
            tagged = await request("schedules", "list", snapshot_tag=None)
            tag = tagged.pop("snapshot_tag")
            self.assertEqual(tagged, initial)
            self.assertEqual(
                await request("schedules", "list", snapshot_tag=tag),
                dict(collection=collection, snapshot_tag=tag, unchanged=True),
            )
            for actor in ("alice", "owner", "controller"):
                listing = await request("schedules", "list", actor)
                self.assertEqual(listing["entries"], [])
            operation = str(uuid4())
            proposal = dict(
                generation="0",
                request_id=operation,
                id=str(uuid4()),
                definition=dict(
                    target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    local=date,
                    repeat="once",
                    message=frame,
                    options={},
                ),
            )
            with (
                patch.object(store, "async_save_with_history", side_effect=lose_reply),
                patch(
                    "custom_components.vestahome.connected_board_savers.capture_from_library",
                    return_value=("alice", "2026-12-01T12:00:00Z"),
                ) as capture_saver,
                self.assertRaisesRegex(OSError, "lost schedule reply"),
            ):
                source_id = str(uuid4())
                await request("schedule_change", "create", source_id=source_id, **proposal)
            self.assertEqual(capture_saver.call_count, 2)
            self.assertEqual(capture_saver.call_args.args[2:], (source_id, NoteMessage.blank()))
            self.library.note_playground = NotePlayground(
                NoteHistoryStore(history, schedules, execute=self.worker)
            )

            original = await request("schedule_original", "original", request_id=operation)
            self.assertEqual(original["operation_id"], operation)
            self.assertEqual(original["outcome"], "committed")
            self.assertEqual(original["committed_generation"], "1")
            self.assertEqual(
                set(original),
                {
                    "collection",
                    "store_id",
                    "operation_id",
                    "outcome",
                    "committed_generation",
                    "generation",
                    "policy_revision",
                },
            )
            changed = await request("schedules", "list", snapshot_tag=tag)
            row = changed["entries"][0]
            self.assertEqual(row["id"], proposal["id"])
            self.assertEqual(row["creator_computer"], "admin")
            self.assertEqual(row["last_saver"]["saved_utc"], "2026-12-01T12:00:00Z")
            self.assertFalse({"ownership", "board_saver"}.intersection(row))
            self.assertNotEqual(changed["snapshot_tag"], tag)
            self.assertEqual([entry["id"] for entry in changed["entries"]], [row["id"]])
            for actor in ("alice", "owner", "controller"):
                listing = await request("schedules", "list", actor)
                self.assertEqual([entry["id"] for entry in listing["entries"]], [row["id"]])
                foreign = await request(
                    "schedule_original", "original", actor, request_id=operation
                )
                self.assertIsNone(foreign)
            preview = await request("schedule_get", "get", revision=1, id=row["id"])
            self.assertEqual(preview["entry"]["message"]["frame"], frame)
            for key in ("author", "author_accent", "creator_computer", "last_saver"):
                self.assertEqual(preview["entry"][key], row[key])

            def update_profiles(value):
                for client, name, accent in (
                    ("admin", "New Author", "#AB1234"),
                    ("alice", "Saver", "#010203"),
                ):
                    group = value["computers"][client]["group"]
                    value.setdefault("customizations", {})[group] = dict(
                        name=name, accent=accent, preview="Simple"
                    )

            await self.worker(
                lambda: self.roles.change_presentation(
                    self.roles.read()["revision"], update_profiles, live
                )
            )
            updated = await request("schedules", "list", snapshot_tag=changed["snapshot_tag"])
            self.assertEqual(updated["generation"], "1")
            self.assertNotEqual(updated["snapshot_tag"], changed["snapshot_tag"])
            detail = await request("schedule_get", "get", revision=1, id=row["id"])
            for projected in (updated["entries"][0], detail["entry"]):
                self.assertEqual(projected["author"], "New Author")
                self.assertEqual(projected["author_accent"], "#AB1234")
                self.assertEqual(projected["creator_computer"], "admin")
                self.assertEqual(projected["last_saver"]["name"], "Saver")

            edit = dict(generation="1", id=row["id"], request_id=str(uuid4()))
            fields = proposal["definition"]
            with self.assertRaisesRegex(LibraryError, "invalid_schedule"):
                await request(
                    "schedule_change",
                    "edit",
                    **edit,
                    definition=fields | {"target_id": str(uuid4())},
                )
            changed_frame = NoteMessage.blank().to_data()
            changed_frame["bits"][0][0] = "Heart"
            with self.assertRaisesRegex(LibraryError, "invalid_schedule_edit"):
                await request(
                    "schedule_change",
                    "edit",
                    **edit,
                    definition=fields | {"message": changed_frame},
                )
            self.assertIsNone(
                await request("schedule_original", "original", request_id=edit["request_id"])
            )
            self.assertEqual((await request("schedules", "list"))["generation"], "1")
            with self.assertRaisesRegex(LibraryError, "stale_schedules"):
                await request("schedule_get", "get", revision=0, id=row["id"])
            browser_original = await native_target(
                self.library.note_playground,
                dict(
                    product="Note",
                    op="original",
                    store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                    operation=operation,
                ),
                "UTC",
                live,
                actor_id="user_admin",
                scheduler=self.library.scheduler,
            )
            self.assertIsNone(browser_original["receipt"])
            with self.assertRaisesRegex(LibraryError, "schedule_action_pending"):
                await request("schedule_change", "create", **proposal)
            second = await request(
                "schedule_change",
                "create",
                **(
                    proposal
                    | {
                        "generation": "1",
                        "id": str(uuid4()),
                        "request_id": str(uuid4()),
                        "definition": proposal["definition"]
                        | {
                            "local": (datetime.now(UTC) + timedelta(days=6)).strftime(
                                "%Y-%m-%dT%H:%M"
                            ),
                        },
                    }
                ),
            )
            ids = [entry["id"] for entry in second["entries"]]
            delete_request = dict(
                request_id=str(uuid4()),
                generation="2",
                entries=[dict(id=value, revision=2) for value in ids],
                confirm=True,
            )
            with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
                await request("schedule_change", "delete_selected", **delete_request)
            self.assertIsNone(
                await request(
                    "schedule_original", "original", request_id=delete_request["request_id"]
                )
            )
            missing = str(uuid4())
            with self.assertRaisesRegex(LibraryError, "invalid_note_schedule"):
                await request(
                    "schedule_change",
                    "delete_selected",
                    request_id=str(uuid4()),
                    generation="2",
                    entries=[dict(id=value, revision=2) for value in [ids[0], missing]],
                    confirm=True,
                    confirmed=True,
                )
            self.assertEqual((await request("schedules", "list"))["entries"], second["entries"])
            removed = await request(
                "schedule_change", "delete_selected", confirmed=True, **delete_request
            )
            self.assertEqual(removed["entries"], [])
            recovered = await request(
                "schedule_original", "original", request_id=delete_request["request_id"]
            )
            self.assertEqual(recovered["operation_id"], removed["operation_id"])
            self.assertEqual(recovered["committed_generation"], removed["committed_generation"])
            self.assertEqual(recovered["outcome"], "committed")

            async def schedule_as(actor, generation, *, private):
                return await request(
                    "schedule_change",
                    "create",
                    actor,
                    **(
                        proposal
                        | dict(
                            generation=generation,
                            id=str(uuid4()),
                            request_id=str(uuid4()),
                            private=private,
                        )
                    ),
                )

            secret = await schedule_as("admin", removed["generation"], private=True)
            peer = await request("schedules", "list", "alice")
            hidden = peer["entries"][0]
            self.assertTrue(hidden["redacted"])
            for key in ("creator_computer", "author", "author_accent"):
                self.assertIsNone(hidden[key])
            self.assertFalse(
                {"last_saver", "frame_fingerprint", "board_saver", "ownership"}.intersection(hidden)
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await request(
                    "schedule_get", "get", "alice", revision=peer["generation"], id=hidden["id"]
                )
            deleted = await request(
                "schedule_change",
                "delete",
                confirmed=True,
                generation=secret["generation"],
                request_id=str(uuid4()),
                id=hidden["id"],
                confirm=True,
            )
            system = await schedule_as("controller", deleted["generation"], private=False)
            self.assertEqual(system["entries"][0]["author"], "VestaHome Assistant")
            self.assertIsNone(system["entries"][0]["creator_computer"])

    async def test_category_prepare_timing_retains_authorized_write_and_recovery(self):
        policy = await self.send("alice", "policy")
        name = "Private fixture category"
        request = dict(
            command="add_category",
            arguments={"name": name},
            generation=policy["generation"],
            collection=policy["collection"],
        )
        repository = self.library.connected_library.repository
        logger = "custom_components.vestahome.library_read_timing"
        with (
            self.assertLogs(logger, "DEBUG") as logs,
            patch.object(
                repository,
                "_run_authorized_transaction",
                wraps=repository._run_authorized_transaction,
            ) as transaction,
            patch.object(
                self.roles, "read_authority", wraps=self.roles.read_authority
            ) as policy_read,
        ):
            prepared = await self.send("alice", "prepare", **request)
        self.assertEqual(transaction.call_count, 1)
        self.assertTrue(transaction.call_args.kwargs["write"])
        self.assertEqual(policy_read.call_count, 3)  # Entry, before commit, and before delivery.
        self.assertFalse(prepared["confirmation_required"])
        self.assertEqual(len(logs.output), 3)
        self.assertRegex(logs.output[0], r"category preparation: reservation \d+\.\d ms$")
        self.assertRegex(
            logs.output[2], r"category preparation: queue \d+\.\d ms; worker \d+\.\d ms$"
        )
        self.assertRegex(logs.output[1], r"Library write prepare: encoding \d+\.\d ms$")
        self.assertNotIn(name, " ".join(logs.output))
        self.assertNotIn(request["collection"], " ".join(logs.output))
        token = prepared["token"]
        self.assertIsNone(await self.send("alice", "reconcile", token=token))
        receipt = await self.send("alice", "execute", **request, token=token, confirmed=False)
        self.assertEqual(await self.send("alice", "reconcile", token=token), receipt)

    async def test_category_prepare_rolls_back_if_approval_changes_before_commit(self):
        policy = await self.send("alice", "policy")
        request = dict(
            command="add_category",
            arguments={"name": "Fixture category"},
            generation=policy["generation"],
            collection=policy["collection"],
        )
        first = await self.send("alice", "prepare", **request)

        def revoke(_connection):
            role_fixture.set_approval(
                self.roles, self.roles.read()["revision"], "alice", False, before_commit=live
            )

        repository = self.library.connected_library.repository
        with (
            patch.object(repository, "_before_commit", side_effect=revoke),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send("alice", "prepare", **request)
        await self.worker(
            lambda: role_fixture.set_approval(
                self.roles, self.roles.read()["revision"], "alice", True, before_commit=live
            )
        )
        following = await self.send("alice", "prepare", **request)
        self.assertEqual(int(following["token"]["sequence"]), int(first["token"]["sequence"]) + 1)
        self.assertIsNone(await self.send("alice", "reconcile", token=following["token"]))

    async def test_rejected_category_commit_logs_safe_reason_and_leaves_original_unconfirmed(self):
        logger = "custom_components.vestahome.library_read_timing"
        policy = await self.send("alice", "policy")
        name = "Private fixture category"
        request = dict(
            command="add_category",
            arguments={"name": name},
            generation=policy["generation"],
            collection=policy["collection"],
        )
        first = await self.send("alice", "prepare", **request)
        stale = await self.send("alice", "prepare", **request)
        receipt = await self.send(
            "alice", "execute", **request, token=first["token"], confirmed=False
        )
        current = request | {"generation": receipt["generation"]}
        duplicate = await self.send("alice", "prepare", **current)
        for reason, original, change in (
            ("stale_generation", stale, request),
            ("duplicate_category", duplicate, current),
        ):
            with self.subTest(reason=reason), self.assertLogs(logger, "DEBUG") as logs:
                with self.assertRaisesRegex(LibraryError, reason):
                    await self.send(
                        "alice", "execute", **change, token=original["token"], confirmed=False
                    )
                self.assertEqual(
                    logs.output, [f"DEBUG:{logger}:Library category commit failed: reason={reason}"]
                )
                self.assertIsNone(await self.send("alice", "reconcile", token=original["token"]))

        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            await self.send(
                "alice", "execute", **request, token=stale["token"], confirmed=False, rejections=1
            )
        self.assertEqual(
            await self.send(
                "alice", "execute", **request, token=stale["token"], confirmed=False, rejections=2
            ),
            dict(rejection="stale_generation", token=stale["token"]),
        )
        self.assertEqual(
            await self.send("alice", "prepare", **request, rejections=2),
            dict(rejection="stale_generation"),
        )
        rejected = await self.send(
            "alice", "execute", **current, token=duplicate["token"], confirmed=False, rejections=1
        )
        self.assertEqual(rejected, dict(rejection="duplicate_category", token=duplicate["token"]))
        self.assertIsNone(await self.send("alice", "reconcile", token=duplicate["token"]))
        self.assertEqual((await self.send("alice", "policy"))["generation"], current["generation"])

        repository = self.library.connected_library.repository
        with (
            patch.object(repository, "execute", side_effect=LibraryError(name)),
            self.assertLogs(logger, "DEBUG") as logs,
            self.assertRaises(LibraryError),
        ):
            await self.send(
                "alice", "execute", **current, token=duplicate["token"], confirmed=False
            )
        self.assertEqual(
            logs.output, [f"DEBUG:{logger}:Library category commit failed: reason=library_error"]
        )
        self.assertEqual(await self.send("alice", "reconcile", token=first["token"]), receipt)

    async def test_catalog_merge_origin_uses_one_authorized_read_transaction(self):
        collection = (await self.send("alice", "policy"))["collection"]
        repository = self.library.connected_library.repository
        for op, kind in (("merge_origin", "board"), ("merge_metadata_origin", "rotation")):
            with (
                self.subTest(op=op),
                patch.object(
                    repository, "_transaction", wraps=repository._transaction
                ) as transaction,
            ):
                request = dict(
                    collection=collection, source=str(uuid4()), kind=kind, identity=str(uuid4())
                )
                self.assertIsNone(await self.send("alice", op, **request))
                self.assertEqual(transaction.call_count, 1)
                self.assertFalse(transaction.call_args.kwargs["write"])
                with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                    await self.send("alice", op, **(request | {"collection": str(uuid4())}))

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = LibraryHost(
            self.open_installation(self.repository.database._path), self.worker
        )
        await self.library.async_start()
        self.assertIsNone(self.library.error)
        await self.library.async_attach_connected_library(self.roles, live)
        self.addAsyncCleanup(self.library.async_stop, None)

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def send(self, actor, op, **values):
        if op in {"prepare", "execute", "quiet_hours_update"} and "collection" not in values:
            values["collection"] = (await self.send(actor, "policy"))["collection"]
        result = await self.library.connected_library.request(
            self.actors[actor], json.dumps(dict(version=2, op=op, **values)), live
        )
        return json.loads(result)["result"]

    async def restart_with_category_candidate(self, candidate):
        await self.library.async_stop(None)
        path = self.directory / "category-permissions.candidate.json"
        path.write_text(json.dumps(candidate), encoding="utf-8")
        self.library = LibraryHost(
            catalog_installation(self.repository.database._path), self.worker
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        await self.library.async_attach_existing_connected(live)

    async def test_category_revision_survives_invalid_candidate_and_retires_prepared_write(self):
        policy = await self.send("alice", "policy")
        generation = policy["generation"]
        args = {"name": "Reviewed category"}
        prepared = await self.send(
            "alice", "prepare", command="add_category", arguments=args, generation=generation
        )
        result = await self.send(
            "alice",
            "execute",
            command="add_category",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        identity, revision = result["references"][0]
        generation = result["generation"]
        rename = dict(identity=identity, revision=revision, name="Owner managed")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send(
                "owner",
                "prepare",
                command="rename_category",
                arguments=rename,
                generation=generation,
            )
        old = await self.send(
            "admin",
            "prepare",
            command="rename_category",
            arguments=rename,
            generation=generation,
        )
        projection = dict(
            schema_version=1,
            policy_revision=1,
            manage_category=dict(user="deny", owner="allow", admin="allow", ha_controller="allow"),
        )
        await self.restart_with_category_candidate(projection)
        current = await self.send("alice", "policy")
        self.assertNotEqual(current["policy_revision"], policy["policy_revision"])
        self.assertNotIn("manage_categories", current)
        owner = await self.send("owner", "policy", category_permissions=1)
        user = await self.send("alice", "policy", category_permissions=1)
        self.assertTrue(owner["manage_categories"])
        self.assertFalse(user["manage_categories"])
        self.assertEqual(owner["policy_revision"], current["policy_revision"])
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            await self.send(
                "admin",
                "execute",
                command="rename_category",
                arguments=rename,
                generation=generation,
                token=old["token"],
                confirmed=False,
            )

        for invalid in (
            projection | {"policy_revision": 2, "manage_category": {"owner": "allow"}},
            projection | {"manage_category": projection["manage_category"] | {"owner": "deny"}},
        ):
            with self.assertLogs(
                "custom_components.vestahome.connected_category_permissions", "WARNING"
            ):
                await self.restart_with_category_candidate(invalid)
            self.assertEqual(
                (await self.send("alice", "policy"))["policy_revision"], current["policy_revision"]
            )

        prepared = await self.send(
            "owner", "prepare", command="rename_category", arguments=rename, generation=generation
        )
        await self.send(
            "owner",
            "execute",
            command="rename_category",
            arguments=rename,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        self.assertEqual(
            (await self.send("alice", "get_category", identity=identity))["name"], rename["name"]
        )

    async def merge_interruption(self, *, committed):
        """Lose one transport waiter around the actual SQLite commit boundary."""
        policy = await self.send("alice", "policy")
        payload = dict(
            version=2,
            op="merge_apply",
            collection=policy["collection"],
            source=str(uuid4()),
            identity=str(uuid4()),
            operation=str(uuid4()),
            kind="board",
            entry=dict(
                name="Interrupted import",
                category="Saved",
                category_origin=None,
                captured_utc="2026-11-06T12:00:00.0000000Z",
                deleted=False,
                deleted_utc=None,
                creator="self",
                message=self.message,
            ),
        )
        started, release = Event(), Event()

        def boundary(*_args):
            started.set()
            if not release.wait(5):
                raise OSError("synthetic deadline")

        repository = self.library.connected_library.repository
        hook = "_after_commit" if committed else "_before_commit"
        with patch.object(repository, hook, boundary):
            pending = asyncio.create_task(
                self.library.connected_library.request(
                    self.actors["alice"], json.dumps(payload), live
                )
            )
            try:
                async with asyncio.timeout(5):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                pending.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
                self.assertIsNotNone(self.library.service._worker)
            finally:
                release.set()
            await self.library.async_stop(None)

        # Reconstruct the host and policy owner from the same disposable files,
        # as on HA startup. Recovery is a read on a fresh admitted actor only.
        self.library = LibraryHost(
            catalog_installation(self.repository.database._path), self.worker
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        await self.library.async_attach_connected_library(self.roles, live)
        from dataclasses import replace

        self.actors["alice"] = replace(self.actors["alice"])
        original = {
            key: payload[key] for key in ("collection", "source", "kind", "identity", "operation")
        }
        with patch("custom_components.vestahome.owned_merge.apply", side_effect=AssertionError):
            result = await self.send("alice", "merge_original", **original)
        items = await self.send("alice", "items", presentation=True, users_only=True)
        self.assertEqual(len(items["entries"]), int(committed))
        if committed:
            self.assertEqual(result["operation"], payload["operation"])
            self.assertEqual(result["state"], "committed")
            self.assertEqual(result["canonical"], items["entries"][0]["id"])
            self.assertEqual(result, await self.send("alice", "merge_original", **original))
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send("bob", "merge_original", **original)
        else:
            self.assertIsNone(result)
        self.assertEqual(self.library.service.state, "ready")

    async def test_restart_after_lost_merge_reply_reads_original_without_replaying_write(self):
        self.forbid_collection_policy()
        await self.merge_interruption(committed=True)

    async def test_disconnect_before_merge_commit_rolls_back_and_restart_does_not_invent_receipt(
        self,
    ):
        await self.merge_interruption(committed=False)

    async def test_attach_and_requests_share_normal_service_and_decline_legacy_payloads(self):
        value = await self.send("alice", "policy")
        self.assertEqual(value["role"], "User")
        self.assertIsNotNone(value["group"])
        self.assertIsNone((await self.send("controller", "policy"))["group"])
        self.assertFalse(hasattr(self.library.service, "async_request"))
        with self.assertRaises(LibraryError):
            await self.library.connected_library.request(
                self.actors["alice"], '{"op":"categories"}', live
            )
        self.assertEqual(self.library.service.state, "ready")
        self.assertEqual((await self.send("alice", "policy"))["role"], "User")

    async def test_four_simultaneous_client_reads_keep_private_content_actor_bound(self):
        private = await self.worker(partial(self.create, "alice", "Private snapshot", True))
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.addCleanup(self.pool.shutdown, wait=True)
        authority = self.library.connected_library.authority
        capture, barrier, guard, seen = authority.capture, Barrier(4), Lock(), set()

        def simultaneous(actor, **options):
            with guard:
                first = actor.client not in seen
                seen.add(actor.client)
            if first:
                barrier.wait(timeout=3)
            return capture(actor, **options)

        with patch.object(authority, "capture", simultaneous):
            values = await asyncio.gather(
                *(
                    self.send(actor, "get", identity=private["id"], presentation=True)
                    for actor in ("alice", "bob", "admin", "controller")
                ),
                return_exceptions=True,
            )
        self.assertEqual(values[0]["id"], private["id"])
        self.assertEqual(values[3]["id"], private["id"])
        for rejected in values[1:3]:
            self.assertIsInstance(rejected, LibraryError)
            self.assertEqual(rejected.code, "connected_unauthorized")
        self.assertEqual(self.library.service.state, "ready")

    async def test_normal_startup_reopens_existing_roles_without_creating_or_changing_policy(self):
        host = LibraryHost(
            catalog_installation(self.roles.path.with_name("library.sqlite3")),
            self.worker,
        )
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        before = self.roles.path.read_bytes()
        await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNotNone(host.connected_library)
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_normal_startup_missing_roles_never_initializes_or_falls_back(self):
        host = LibraryHost(catalog_installation(self.repository.database._path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        saved = self.roles.path.with_name("saved-roles.sqlite3")
        await self.worker(lambda: self.roles.path.rename(saved))
        with self.assertRaisesRegex(LibraryError, "connected_role_store_unavailable"):
            await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertEqual(host.service.state, "ready")
        self.assertFalse(self.roles.path.exists())
        self.assertTrue(saved.is_file())

    async def test_normal_startup_uses_role_bound_library_before_pairing(self):
        path = self.directory / "standalone" / "library.sqlite3"
        host = LibraryHost(InstallationRepository(path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        roles = path.with_name("roles.sqlite3")
        before = roles.read_bytes()
        await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNotNone(host.connected_library)
        self.assertTrue(host.native_execution_unprovisioned)
        policy = await self.worker(host.connected_library.authority.store.read)
        self.assertEqual(policy["computers"], {})
        self.assertEqual(roles.read_bytes(), before)

    async def test_native_execution_survives_backups_and_restart_until_enrollment(self):
        from custom_components.vestahome.frontend_targets import shared_execution_required

        path = self.directory / "standalone" / "library.sqlite3"

        async def start():
            host = LibraryHost(InstallationRepository(path), self.worker)
            self.addAsyncCleanup(host.async_stop, None)
            await host.async_start()
            await host.async_attach_existing_connected(live)
            return host

        host = await start()
        hass = SimpleNamespace(data={"vestahome_library": host})
        self.assertFalse(shared_execution_required(host))
        for _ in range(2):
            await backup.async_pre_backup(hass)
            self.assertTrue(shared_execution_required(host))
            await backup.async_post_backup(hass)
            self.assertFalse(shared_execution_required(host))
        await host.async_stop(None)

        reopened = await start()
        roles = reopened.connected_library.authority.store
        self.assertEqual(roles.snapshot["revision"], 5)
        self.assertFalse(shared_execution_required(reopened))
        await self.worker(
            lambda: role_fixture.enroll(roles, 5, "desktop", "user", "binding", before_commit=live)
        )
        self.assertTrue(shared_execution_required(reopened))

    async def test_normal_startup_corrupt_policy_is_preserved_and_never_selects_legacy_access(self):
        host = LibraryHost(catalog_installation(self.repository.database._path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        await self.worker(lambda: self.roles.path.write_text('{"version":1}', encoding="utf-8"))
        before = self.roles.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "connected_role_store_unavailable"):
            await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertEqual(host.service.state, "ready")
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_existing_client_carrier_uses_server_principal_not_request_role(self):
        from custom_components.vestahome import connected_library_wire

        actor = self.actors["alice"]
        checked = []
        grant = SimpleNamespace(check=lambda: checked.append("grant"))

        def admit(principal, client, scope):
            self.assertEqual(
                (principal.user_id, client, scope), (actor.user, actor.client, "content")
            )
            return grant

        client = SimpleNamespace(
            principal=SimpleNamespace(user_id=actor.user, token_id=actor.token),
            _resumed_client=actor.client,
            sessions=SimpleNamespace(admit=admit),
            check=lambda: checked.append("client"),
        )
        with patch.object(
            connected_library_wire.wire, "parse", wraps=connected_library_wire.wire.parse
        ) as decode:
            result = await _dispatch(
                None, client, b'{"version":2,"op":"policy"}', self.library, live
            )
        decode.assert_called_once_with('{"version":2,"op":"policy"}')
        self.assertEqual(json.loads(result)["result"]["role"], "User")
        self.assertIn("grant", checked)
        client.read_library_page = AsyncMock()
        legacy = json.dumps(
            dict(
                version=1,
                kind="library-read",
                request=str(uuid4()),
                page="categories",
                after=None,
                stamp=None,
            )
        ).encode()
        with self.assertRaises(ApprovalError):
            await _dispatch(None, client, legacy, self.library, live)
        client.read_library_page.assert_not_called()
        for op, fields in (
            (
                "customization_initialize",
                dict(
                    operation=str(uuid4()),
                    profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
                ),
            ),
            ("customization_update", dict(operation=str(uuid4()), field="name", value="Sam")),
        ):
            await _dispatch(
                None,
                client,
                json.dumps(dict(version=2, op=op, **fields)).encode(),
                self.library,
                live,
            )
        rendered = await _dispatch(
            None, client, b'{"version":2,"op":"customization_get"}', self.library, live
        )
        self.assertEqual(json.loads(rendered)["result"]["profile"]["name"], "Sam")
        with self.assertRaises(LibraryError):
            await _dispatch(
                None, client, b'{"version":2,"op":"policy","role":"Admin"}', self.library, live
            )
        client.principal.token_id = "other_token"
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await _dispatch(None, client, b'{"version":2,"op":"policy"}', self.library, live)

    async def test_cancellation_retires_commit_and_retains_worker_until_actual_rollback(self):
        started, release = Event(), Event()
        attached = self.library.connected_library.repository

        def blocked(_connection):
            started.set()
            if not release.wait(5):
                raise OSError("synthetic deadline")

        with patch.object(attached, "_before_commit", blocked):
            task = asyncio.create_task(
                self.send(
                    "alice",
                    "prepare",
                    command="rename_category",
                    arguments={"identity": SAVED_CATEGORY_ID, "revision": "1", "name": "Blocked"},
                    generation="0",
                )
            )
            # User cannot rename categories; this also checks preflight denial
            # does not reach the synthetic commit boundary at all.
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await task
            self.assertFalse(started.is_set())
            task = asyncio.create_task(
                self.send(
                    "alice",
                    "prepare",
                    command="add_category",
                    arguments={"name": "Blocked"},
                    generation="0",
                )
            )
            try:
                async with asyncio.timeout(5):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertIsNotNone(self.library.service._worker)
                original = next(iter(self.library.service._work.active.values())).result
                read = asyncio.create_task(self.send("alice", "policy"))
                await asyncio.sleep(0)
                self.assertFalse(read.done())
                read.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await read
                self.assertIsNotNone(self.library.service._worker)
            finally:
                release.set()
            with self.assertRaises(LibraryError):
                await self.library.service._wait(original)
        self.assertEqual(self.library.service.state, "ready")
        value = await self.worker(partial(self.roles.read))
        self.assertFalse(value["restore_pending"])

    async def seed_settings(self, *, time_zone=None):
        policy = await self.send("alice", "policy")
        value = initial().document()
        value["collection"] = policy["collection"]
        if time_zone is not None:
            value["quiet_hours"]["time_zone"] = time_zone
        snapshot = SharedSettings(json.dumps(value).encode())
        store = SharedSettingsStore(self.directory / "shared-settings", snapshot.context)
        await self.worker(partial(store.initialize, snapshot, BOARDS, ZONES))
        host = SharedSettingsHost(store, self.worker)
        self.library.shared_settings = SimpleNamespace(host=host, zones=ZONES)
        return snapshot, host

    async def test_every_role_views_quiet_hours_but_only_admin_updates_with_commit_guard(self):
        before, host = await self.seed_settings()
        for actor in ("alice", "bob", "owner", "admin", "controller"):
            snapshot = await self.send(actor, "quiet_hours")
            self.assertEqual(snapshot["revision"], str(before.revision))
            self.assertEqual(snapshot["collection"], before.context[2])
            self.assertEqual(snapshot["quiet_hours"], before.document()["quiet_hours"])
        gate = ConnectedSettingsGateway(None, self.library.connected_library)
        after = next_state(before)
        for actor in ("alice", "owner"):
            access = await self.worker(partial(self.authority.capture, self.actors[actor]))
            fence = CommitFence(live)
            try:
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    gate.protect(access, before, after, fence)
            finally:
                fence.retire()
        access = await self.worker(partial(self.authority.capture, self.actors["admin"]))
        fence = CommitFence(live)
        guarded = gate.protect(access, before, after, fence)
        try:
            result = await host.update(
                str(uuid4()), "admin", before, after, BOARDS, ZONES, guarded, live
            )
        finally:
            gate.release(fence)
            fence.retire()
        self.assertEqual(result, after)
        self.assertEqual(
            (await self.send("owner", "quiet_hours"))["quiet_hours"],
            after.document()["quiet_hours"],
        )

    async def test_quiet_hours_guard_rechecks_role_after_prepare_and_rolls_back_update(self):
        before, host = await self.seed_settings()
        access = await self.worker(partial(self.authority.capture, self.actors["admin"]))
        gate = ConnectedSettingsGateway(None, self.library.connected_library)
        fence = CommitFence(live)
        after = next_state(before)
        guarded = gate.protect(access, before, after, fence)
        value = await self.worker(self.roles.read)
        await self.worker(
            partial(
                role_fixture.set_role,
                self.roles,
                value["revision"],
                value["computers"]["admin"]["group"],
                "User",
                before_commit=live,
            )
        )
        try:
            with self.assertRaisesRegex(SharedSettingsError, "shared_settings_context_changed"):
                await host.update(
                    str(uuid4()), "admin", before, after, BOARDS, ZONES, guarded, live
                )
        finally:
            gate.release(fence)
            fence.retire()
        self.assertEqual(await host.read(live), before)

    async def test_standard_backup_arms_role_copy_and_disarms_only_live_store(self):
        _before, settings = await self.seed_settings()
        hass = SimpleNamespace(data={"vestahome_library": self.library})
        await backup.async_pre_backup(hass)
        self.assertTrue(settings.paused)
        value = await self.worker(self.roles.read)
        self.assertTrue(value["restore_pending"])
        copied = self.directory / "restored" / "roles.sqlite3"

        def copy_policy():
            copied.parent.mkdir()
            shutil.copyfile(self.roles.path, copied)
            shutil.copyfile(self.roles.marker, copied.with_suffix(".registered"))

        await self.worker(copy_policy)
        await backup.async_post_backup(hass)
        self.assertFalse(settings.paused)
        self.assertFalse((await self.worker(self.roles.read))["restore_pending"])
        restored = ConnectedAuthority(ConnectedRoleStore(copied))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.worker(partial(restored.capture, self.actors["alice"]))
        self.assertEqual((await self.send("alice", "policy"))["role"], "User")

    async def test_creation_attribution_uses_trusted_computer_and_commits_with_ownership(self):
        store = AttributionStore(self.directory / "action-attribution.sqlite3")
        await self.worker(store.initialize)
        self.library.service.attribution_store = store
        arguments = dict(
            name="Attributed", category_id=SAVED_CATEGORY_ID, message=self.message, private=True
        )
        generation = (await self.send("alice", "policy"))["generation"]
        prepared = await self.send(
            "alice", "prepare", command="create", arguments=arguments, generation=generation
        )
        result = await self.send(
            "alice",
            "execute",
            command="create",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        identity = result["references"][0][0]
        rows = await self.worker(store.snapshot)
        self.assertTrue(
            any(row[1:] == ("create", "record:" + identity + ":1", "alice") for row in rows)
        )
        item = await self.send("alice", "get", identity=identity)
        self.assertEqual(item["ownership"]["creator_computer"], "alice")

    async def test_quiet_hours_v2_updates_are_admin_or_controller_only_with_original_lookup(self):
        self.forbid_collection_policy()
        before, host = await self.seed_settings()
        proposed = before.document()["quiet_hours"]
        proposed["enabled"] = True
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send(
                    actor,
                    "quiet_hours_update",
                    operation=str(uuid4()),
                    revision=str(before.revision),
                    quiet_hours=proposed,
                )
        operation = str(uuid4())
        result = await self.send(
            "admin",
            "quiet_hours_update",
            operation=operation,
            revision=str(before.revision),
            quiet_hours=proposed,
        )
        self.assertEqual(result["quiet_hours"], proposed)
        again = await self.send(
            "admin",
            "quiet_hours_update",
            operation=operation,
            revision=str(before.revision),
            quiet_hours=proposed,
        )
        self.assertEqual(again, result)
        self.assertEqual(
            await self.send("admin", "quiet_hours_original", operation=operation), result
        )
        current = await host.read(live)
        proposed["enabled"] = False
        controller = await self.send(
            "controller",
            "quiet_hours_update",
            operation=str(uuid4()),
            revision=str(current.revision),
            quiet_hours=proposed,
        )
        self.assertFalse(controller["quiet_hours"]["enabled"])
        self.assertFalse((await self.send("alice", "quiet_hours"))["quiet_hours"]["enabled"])
