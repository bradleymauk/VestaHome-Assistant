"""Normal retained worker and existing gateway carrier over owned Library data."""

import asyncio
import json
import shutil
import unittest
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier, Event, Lock
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import backup
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.connected_library_authority import ConnectedAuthority
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.connected_settings_policy import ConnectedSettingsGateway
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettings, SharedSettingsError
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARDS, ZONES, initial, next_state


class ConnectedLibraryHostTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = LibraryHost(
            InstallationRepository(self.repository.database._path), self.worker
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
            InstallationRepository(self.repository.database._path), self.worker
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
            InstallationRepository(self.repository.database._path), self.worker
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
        with self.assertRaises(LibraryError):
            await self.library.service.async_request(json.dumps(dict(op="categories")))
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
            InstallationRepository(self.roles.path.with_name("library.sqlite3")), self.worker
        )
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        before = self.roles.path.read_bytes()
        await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNotNone(host.connected_library)
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_normal_startup_missing_roles_never_initializes_or_falls_back(self):
        host = LibraryHost(InstallationRepository(self.repository.database._path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        saved = self.roles.path.with_name("saved-roles.json")
        await self.worker(lambda: self.roles.path.rename(saved))
        with self.assertRaises(LibraryError):
            await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertFalse(self.roles.path.exists())
        self.assertTrue(saved.is_file())

    async def test_normal_startup_leaves_standalone_library_and_role_paths_unchanged(self):
        path = self.directory / "standalone" / "library.sqlite3"
        host = LibraryHost(InstallationRepository(path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        await host.async_attach_existing_connected(live)
        self.assertFalse(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertFalse(path.with_name("roles.json").exists())

    async def test_normal_startup_corrupt_policy_is_preserved_and_never_selects_legacy_access(self):
        host = LibraryHost(InstallationRepository(self.repository.database._path), self.worker)
        self.addAsyncCleanup(host.async_stop, None)
        await host.async_start()
        await self.worker(lambda: self.roles.path.write_text('{"version":1}', encoding="utf-8"))
        before = self.roles.path.read_bytes()
        with self.assertRaises((LibraryError, LibraryStorageError)):
            await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_existing_client_carrier_uses_server_principal_not_request_role(self):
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
        result = await _dispatch(None, client, b'{"version":2,"op":"policy"}', self.library, live)
        self.assertEqual(json.loads(result)["result"]["role"], "User")
        self.assertIn("grant", checked)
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

    async def seed_settings(self):
        policy = await self.send("alice", "policy")
        value = initial().document()
        value["collection"] = policy["collection"]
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
                self.roles.set_role,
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
        copied = self.directory / "restored" / "roles.json"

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
