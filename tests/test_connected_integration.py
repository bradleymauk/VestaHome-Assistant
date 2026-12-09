"""Lossless identity management, live policy and coherent synthetic recovery."""

import asyncio
import json
import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4, uuid7

from custom_components.vestahome import content_backup
from custom_components.vestahome.connected_computer_control import async_status
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_connected_library_host as host_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tools.review_computers import ReviewBrowser


class ConnectedIntegrationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = host_tests.ConnectedLibraryHostTests.asyncSetUp
    worker = host_tests.ConnectedLibraryHostTests.worker
    send = host_tests.ConnectedLibraryHostTests.send

    async def test_prepared_note_library_admits_only_with_roles_and_restores_under_hold(self):
        from shutil import copyfile

        from custom_components.vestahome.connected_library_product_upgrade import (
            ProductConnectedLibraryCandidate,
            copy_product_candidate,
        )
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from tests.test_note_playground import frame_with

        source = self.directory / "library.sqlite3"
        staged = self.directory / "staged-product"
        restored = self.directory / "restored-product"
        archive = self.directory / "product-archive"
        legacy = await self.worker(partial(self.create, "alice", "Retained Flagship", False))

        def prepare():
            staged.mkdir()
            copy_product_candidate(source, staged / "library.sqlite3", self.text)

        await self.worker(prepare)

        async def reopen(directory):
            host = LibraryHost(InstallationRepository(directory / "library.sqlite3"), self.worker)
            await host.async_start()
            self.addAsyncCleanup(host.async_stop, None)
            return host

        host = await reopen(staged)
        with self.assertRaises(LibraryError):
            await host.async_attach_existing_connected(live)
        self.assertTrue(host.connected_required)
        self.assertIsNone(host.connected_library)
        self.assertFalse((staged / "roles.json").exists())

        def copy_roles():
            for member in (self.roles.path, self.roles.marker):
                copyfile(member, staged / member.name)

        await self.worker(copy_roles)
        await host.async_stop(None)
        host = await reopen(staged)
        await host.async_attach_existing_connected(live)
        self.assertIs(type(host.connected_library.repository), ProductConnectedLibraryCandidate)
        self.library, self.roles = host, host.connected_library.authority.store
        policy = await self.send("alice", "policy")
        self.assertEqual(
            (await self.send("alice", "get", identity=legacy["id"]))["id"], legacy["id"]
        )
        before = await host.service.async_get_playground()
        self.assertEqual(
            (await host.service.async_publish_playground(before.message, before.revision)).message,
            before.message,
        )

        async def note(op, **fields):
            raw = json.dumps(dict(version=2, op=op, product="Note", **fields))
            reply = await self.library.connected_library.request(self.actors["alice"], raw, live)
            return json.loads(reply)["result"]

        policy = await self.send("alice", "policy")
        args = dict(
            command="create",
            generation=policy["generation"],
            collection=policy["collection"],
            arguments=dict(
                name="Retained Note",
                category_id=SAVED_CATEGORY_ID,
                message=frame_with("Heart").to_data(),
            ),
        )
        prepared = await note("prepare", **args)
        token = prepared["token"]
        committed = await note("execute", **args, token=token, confirmed=True)
        from custom_components.vestahome.native_catalogue import choices

        boards, _ = await choices(SimpleNamespace(data={"vestahome_library": host}))
        self.assertIn(committed["references"][0][0], {row["value"] for row in boards})
        await host.async_stop(None)

        def restore():
            content_backup.backup(staged, archive)
            identity = content_backup.restore_backup(archive, restored)
            content_backup.activate_restore(restored, identity, confirm=True)

        await self.worker(restore)
        self.library = await reopen(restored)
        await self.library.async_attach_existing_connected(live)
        self.roles = self.library.connected_library.authority.store
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await note("reconcile", token=token)
        roles = await self.worker(self.roles.read)
        await self.send(
            "controller", "computer_restore_review", revision=str(roles["revision"]), confirmed=True
        )
        await self.manage("approve", "alice", "alice")
        self.assertEqual(await note("reconcile", token=token), committed)
        self.assertEqual((await note("categories"))["counts"]["active"], "1")
        with self.assertRaises(LibraryError):
            await self.send("alice", "get", identity=committed["references"][0][0])

    async def test_forget_revoked_computer_hides_it_and_preserves_content_and_originals(self):
        await self.send(
            "alice",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Codex", accent="#3B82F6", preview="Realistic"),
        )
        board = await self.worker(partial(self.create, "alice", "Retained private board", True))
        await self.manage("revoke", "alice", "alice")
        before = await self.worker(self.roles.read)
        group = before["computers"]["alice"]["group"]
        proposal, operation, receipt = await self.manage("forget", "alice", "alice")
        after = await self.worker(self.roles.read)
        self.assertTrue(after["forgotten_computers"]["alice"])
        for field in ("computers", "groups", "aliases", "customizations"):
            self.assertEqual(after[field], before[field])
        status = await self.send("controller", "computer_status")
        self.assertNotIn("alice", {row["client"] for row in status["computers"]})
        self.assertNotIn(group, status["group_customizations"])
        retained = await self.send("controller", "get", identity=board["id"])
        for field in ("id", "message", "ownership", "revision"):
            self.assertEqual(retained[field], board[field])
        self.assertEqual((retained["author"], retained["author_accent"]), ("Codex", "#3B82F6"))
        self.assertEqual(
            receipt, await self.send("controller", "computer_original", operation=operation)
        )
        self.assertEqual(
            receipt,
            await self.send(
                "controller",
                "computer_commit",
                operation=operation,
                review=proposal,
                confirmed=True,
            ),
        )
        self.assertEqual(after, await self.worker(self.roles.read))
        reopened = await self.worker(lambda: ConnectedRoleStore(self.roles.path).read())
        self.assertEqual(reopened, after)
        with self.assertRaises(ApprovalError):
            await self.worker(
                partial(
                    self.roles.set_approval, after["revision"], "alice", True, before_commit=live
                )
            )
        with self.assertRaises(LibraryError):
            await self.send(
                "controller", "computer_review", kind="approve", source="alice", target="alice"
            )

    async def test_forget_requires_revocation_controller_confirmation_and_current_revision(self):
        with self.assertRaises(LibraryError):
            await self.send(
                "controller", "computer_review", kind="forget", source="alice", target="alice"
            )
        await self.manage("revoke", "alice", "alice")
        fields = dict(kind="forget", source="alice", target="alice")
        for actor in ("bob", "owner", "admin"):
            with self.assertRaises(LibraryError):
                await self.send(actor, "computer_review", **fields)
        proposal = await self.send("controller", "computer_review", **fields)
        operation = str(uuid4())
        before = await self.worker(self.roles.read)
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=operation,
                review=proposal,
                confirmed=False,
            )
        self.assertEqual(before, await self.worker(self.roles.read))
        await self.manage("approve", "alice", "alice")
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=operation,
                review=proposal,
                confirmed=True,
            )
        self.assertNotIn(
            "alice", (await self.worker(self.roles.read)).get("forgotten_computers", {})
        )

    async def test_forgetting_one_linked_computer_keeps_the_other_member_and_profile_visible(self):
        await self.manage("link", "alice", "bob")
        await self.send(
            "bob",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Linked", accent="#3B82F6", preview="Realistic"),
        )
        await self.manage("revoke", "alice", "alice")
        await self.manage("forget", "alice", "alice")
        status = await self.send("controller", "computer_status")
        bob = next(row for row in status["computers"] if row["client"] == "bob")
        self.assertTrue(bob["approved"])
        self.assertEqual(status["group_customizations"][bob["group"]]["name"], "Linked")
        self.assertEqual((await self.send("bob", "policy"))["group"], bob["group"])

    async def reopen_profile_host(self, directory):
        await self.library.async_stop(None)
        self.roles = ConnectedRoleStore(directory / "roles.json")
        self.library = LibraryHost(
            InstallationRepository(directory / "library.sqlite3"), self.worker
        )
        await self.library.async_start()
        self.addAsyncCleanup(self.library.async_stop, None)
        self.assertIsNone(self.library.error)
        await self.library.async_attach_connected_library(self.roles, live)

    async def drop_profile_reply(self, op, **values):
        await self.send("alice", op, **values)
        raise ConnectionError("synthetic reply lost after commit")

    async def test_lost_profile_save_and_retirement_replies_recover_after_restart(self):
        baseline = await self.send("alice", "customization_get")
        operation = str(uuid7())
        draft = dict(
            operation=operation,
            base_revision=int(baseline["revision"]),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        with self.assertRaises(ConnectionError):
            await self.drop_profile_reply("customization_initialize", **draft)
        await self.reopen_profile_host(self.directory)
        receipt = await self.send("alice", "customization_original", operation=operation)
        self.assertEqual(receipt["revision"], draft["base_revision"] + 1)
        verified = await self.send("alice", "customization_get")
        self.assertEqual(verified["profile"], draft["profile"])
        self.assertEqual(int(verified["revision"]), receipt["revision"])
        ack = dict(
            operation=operation, revision=receipt["revision"], fingerprint=receipt["fingerprint"]
        )
        with self.assertRaises(ConnectionError):
            await self.drop_profile_reply("customization_retire", **ack)
        await self.reopen_profile_host(self.directory)
        after = await self.send("alice", "customization_get")
        self.assertIsNone(await self.send("alice", "customization_original", operation=operation))
        await self.send("alice", "customization_retire", **ack)
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_initialize", **draft)
        self.assertEqual(await self.send("alice", "customization_get"), after)
        self.assertEqual(after["profile"], draft["profile"])

    async def test_backup_restore_keeps_uncertain_profile_original_and_retired_replay_fence(self):
        baseline = await self.send("alice", "customization_get")
        initialized = dict(
            operation=str(uuid7()),
            base_revision=int(baseline["revision"]),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        retired = await self.send("alice", "customization_initialize", **initialized)
        await self.send(
            "alice",
            "customization_retire",
            operation=initialized["operation"],
            revision=retired["revision"],
            fingerprint=retired["fingerprint"],
        )
        current = await self.send("alice", "customization_get")
        uncertain = dict(
            operation=str(uuid7()),
            base_revision=int(current["revision"]),
            field="preview",
            value="Simple",
        )
        with self.assertRaises(ConnectionError):
            await self.drop_profile_reply("customization_update", **uncertain)
        original = (await self.worker(self.roles.read))["customization_operations"][
            uncertain["operation"]
        ]
        target, restored = self.directory / "bundle", self.directory / "restored"
        await self.worker(partial(content_backup.backup, self.directory, target))
        identity = await self.worker(partial(content_backup.restore_backup, target, restored))
        await self.worker(
            partial(content_backup.activate_restore, restored, identity, confirm=True)
        )
        await self.reopen_profile_host(restored)
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_original", operation=uncertain["operation"])
        role_state = await self.worker(self.roles.read)
        await self.send(
            "controller",
            "computer_restore_review",
            revision=str(role_state["revision"]),
            confirmed=True,
        )
        await self.manage("approve", "alice", "alice")
        self.assertEqual(
            await self.send("alice", "customization_original", operation=uncertain["operation"]),
            original,
        )
        self.assertIsNone(
            await self.send("alice", "customization_original", operation=initialized["operation"])
        )
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_initialize", **initialized)
        self.assertEqual(
            (await self.send("alice", "customization_get"))["profile"]["preview"], "Simple"
        )

    async def test_profile_save_and_receipt_retirement_keep_authority_refresh_separate(self):
        signals = []
        delivered = asyncio.Event()

        def observe(scopes):
            signals.append(scopes)
            delivered.set()

        await self.send(
            "alice",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        remove = self.library.refresh_changes.add(observe)
        self.addCleanup(remove)
        baseline = await self.send("alice", "customization_get")
        operation = str(uuid7())
        receipt = await self.send(
            "alice",
            "customization_update",
            operation=operation,
            base_revision=int(baseline["revision"]),
            field="accent",
            value="#A855F7",
        )
        await asyncio.wait_for(delivered.wait(), 1)
        profile_scopes = frozenset({"computers", "history", "library", "schedules"})
        self.assertEqual(signals, [profile_scopes])
        delivered.clear()
        await self.send(
            "alice",
            "customization_retire",
            operation=operation,
            revision=receipt["revision"],
            fingerprint=receipt["fingerprint"],
        )
        self.assertIsNone(await self.send("alice", "customization_original", operation=operation))
        await asyncio.sleep(0)
        self.assertEqual(signals, [profile_scopes])

        authority_scopes = profile_scopes | {
            "boards",
            "note_library",
            "note_history",
            "note_schedules",
            "note_current",
        }
        await self.manage("role", "alice", "alice", role="Owner")
        await asyncio.wait_for(delivered.wait(), 1)
        self.assertEqual(signals, [profile_scopes, authority_scopes])
        self.assertEqual((await self.send("alice", "policy"))["role"], "Owner")
        delivered.clear()
        await self.manage("revoke", "alice", "alice")
        await asyncio.wait_for(delivered.wait(), 1)
        self.assertEqual(signals, [profile_scopes, authority_scopes, authority_scopes])
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_get")

    async def test_verified_profile_receipt_retires_without_allowing_replay(self):
        probe = await self.send(
            "alice", "customization_original", operation="00000000-0000-4000-8000-000000000156"
        )
        self.assertEqual(probe, {"retirement_version": 1})
        baseline = await self.send("alice", "customization_get")
        operation = str(uuid7())
        draft = dict(
            operation=operation,
            base_revision=int(baseline["revision"]),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        receipt = await self.send("alice", "customization_initialize", **draft)
        self.assertEqual(
            receipt, await self.send("alice", "customization_original", operation=operation)
        )
        ack = dict(
            operation=operation, revision=receipt["revision"], fingerprint=receipt["fingerprint"]
        )
        with self.assertRaises(LibraryError):
            await self.send("bob", "customization_retire", **ack)
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_retire", **(ack | {"fingerprint": "0" * 64}))
        self.assertEqual(
            receipt, await self.send("alice", "customization_original", operation=operation)
        )

        def fill_receipts():
            self.roles.change_presentation(
                self.roles.read()["revision"],
                lambda value: value["customization_operations"].update(
                    {str(uuid4()): dict(receipt) for _ in range(255)}
                ),
                live,
            )

        await self.worker(fill_receipts)
        current = await self.send("alice", "customization_get")
        update = dict(operation=str(uuid7()), field="preview", value="Simple")
        with self.assertRaisesRegex(LibraryError, "customization_history_full"):
            await self.send(
                "alice", "customization_update", base_revision=int(current["revision"]), **update
            )
        await self.send("alice", "customization_retire", **ack)
        await self.send("alice", "customization_retire", **ack)
        self.assertIsNone(await self.send("alice", "customization_original", operation=operation))
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_initialize", **draft)
        current = await self.send("alice", "customization_get")
        self.assertEqual(current["profile"], draft["profile"])
        await self.send(
            "alice", "customization_update", base_revision=int(current["revision"]), **update
        )

    async def test_linked_customizations_use_selected_primary_and_independent_accepted_updates(
        self,
    ):
        async def initialize(actor, name, accent, preview):
            return await self.send(
                actor,
                "customization_initialize",
                operation=str(uuid4()),
                profile=dict(name=name, accent=accent, preview=preview),
            )

        await initialize("alice", "Alex", "#F59E0B", "Realistic")
        await initialize("bob", "Jordan", "#3B82F6", "Simple")
        historical = await self.worker(
            partial(self.create, "alice", "Historical private board", True)
        )
        source = (await self.send("alice", "customization_get"))["group"]
        with self.assertRaises(LibraryError):
            await self.send(
                "controller", "computer_review", kind="link", source="alice", target="bob"
            )
        await self.manage("link", "alice", "bob", primary=source)
        current = await self.send("bob", "customization_get")
        self.assertEqual(
            current["profile"], dict(name="Alex", accent="#F59E0B", preview="Realistic")
        )
        operation = str(uuid4())
        receipt = await self.send(
            "bob", "customization_update", operation=operation, field="accent", value="#A855F7"
        )
        self.assertEqual(
            receipt, await self.send("bob", "customization_original", operation=operation)
        )
        self.assertEqual(
            receipt,
            await self.send(
                "bob", "customization_update", operation=operation, field="accent", value="#A855F7"
            ),
        )
        await self.send(
            "alice", "customization_update", operation=str(uuid4()), field="name", value="Sam"
        )
        await self.send(
            "bob", "customization_update", operation=str(uuid4()), field="preview", value="Simple"
        )
        await initialize("alice", "Stale", "#EF4444", "Realistic")
        for actor in ("alice", "bob"):
            self.assertEqual(
                (await self.send(actor, "customization_get"))["profile"],
                dict(name="Sam", accent="#A855F7", preview="Simple"),
            )
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_original", operation=operation)
        rows = (await self.send("controller", "computer_status"))["group_customizations"]
        self.assertEqual(rows[current["group"]], dict(name="Sam", accent="#A855F7"))
        rendered = await self.send("bob", "get", identity=historical["id"], presentation=True)
        self.assertEqual((rendered["author"], rendered["author_accent"]), ("Sam", "#A855F7"))
        for key in ("id", "revision", "captured_utc", "ownership", "message"):
            self.assertEqual(rendered[key], historical[key])
        profiles = (await self.send("bob", "customization_get"))["profiles"]
        self.assertEqual(profiles[source], profiles[current["group"]])
        reopened = await self.worker(lambda: ConnectedRoleStore(self.roles.path).read())
        self.assertEqual(reopened["customizations"][current["group"]]["preview"], "Simple")

    async def test_customization_requests_cannot_supply_authority_or_unvalidated_fields(self):
        for actor, op, values in (
            ("controller", "customization_get", {}),
            ("alice", "customization_get", {"group": str(uuid4())}),
            (
                "alice",
                "customization_initialize",
                {
                    "operation": str(uuid4()),
                    "profile": dict(name="Alex", accent="url(unsafe)", preview="Realistic"),
                },
            ),
            (
                "alice",
                "customization_update",
                {"operation": str(uuid4()), "field": "role", "value": "Admin"},
            ),
        ):
            with self.assertRaises(LibraryError):
                await self.send(actor, op, **values)

    async def test_presentation_commit_cannot_change_any_authority_field(self):
        before = await self.worker(self.roles.read)
        epoch = self.roles.execution_epoch

        def attempt():
            self.roles.change_presentation(
                before["revision"],
                lambda value: value["groups"].update(
                    {value["computers"]["alice"]["group"]: "Admin"}
                ),
                live,
            )

        with self.assertRaises(ApprovalError):
            await self.worker(attempt)
        self.assertEqual(before, await self.worker(self.roles.read))
        self.assertEqual(epoch, self.roles.execution_epoch)

    async def manage(self, kind, source, target, **values):
        review = await self.send(
            "controller", "computer_review", kind=kind, source=source, target=target, **values
        )
        operation = str(uuid4())
        result = await self.send(
            "controller", "computer_commit", operation=operation, review=review, confirmed=True
        )
        return review, operation, result

    async def test_controller_status_lists_roles_and_groups_without_security_or_content_data(self):
        await self.worker(partial(self.create, "alice", "Private name", True))
        await self.manage("link", "alice", "bob")
        value = await self.send("controller", "computer_status")
        self.assertEqual(set(value), {"revision", "auto_approve", "restore_pending", "computers"})
        self.assertFalse(value["auto_approve"])
        rows = {row["client"]: row for row in value["computers"]}
        self.assertEqual(rows["alice"]["group"], rows["bob"]["group"])
        self.assertEqual(rows["bob"]["role"], "User")
        for row in rows.values():
            self.assertEqual(set(row), {"client", "approved", "group", "role", "app_version"})
        for actor in ("alice", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send(actor, "computer_status")

    async def test_version_report_is_bound_to_current_computer_and_survives_reopen(self):
        original_groups = (await self.worker(self.roles.read))["groups"]
        before = (await self.send("alice", "policy"))["policy_revision"]
        reply = await self.send("alice", "client_version", app_version="1.2.3")
        self.assertGreater(int(reply["policy_revision"]), int(before))
        repeated = await self.send("alice", "client_version", app_version="1.2.3")
        self.assertEqual(reply, repeated)
        rows = {
            row["client"]: row
            for row in (await self.send("controller", "computer_status"))["computers"]
        }
        self.assertEqual(rows["alice"]["app_version"], "1.2.3")
        self.assertIsNone(rows["bob"]["app_version"])
        reopened = ConnectedRoleStore(self.roles.path)
        self.assertEqual((await self.worker(reopened.read))["client_versions"], {"alice": "1.2.3"})
        labelled = await self.send(
            "alice", "client_version", app_version="1.2.3", label="Office PC"
        )
        self.assertGreater(int(labelled["policy_revision"]), int(reply["policy_revision"]))
        self.assertEqual(
            labelled,
            await self.send("alice", "client_version", app_version="1.2.3", label="Office PC"),
        )
        current = await self.worker(reopened.read)
        self.assertEqual(current["client_labels"], {"alice": "Office PC"})
        self.assertEqual(current["groups"], original_groups)
        rows = {
            row["client"]: row
            for row in (await self.send("controller", "computer_status"))["computers"]
        }
        self.assertEqual(rows["alice"]["label"], "Office PC")
        self.assertNotIn("label", rows["bob"])
        before_rejection = self.roles.path.read_bytes()
        for actor, fields in (
            ("controller", {}),
            ("alice", {"client": "bob"}),
            ("alice", {"app_version": "<unsafe>"}),
            ("alice", {"platform": "linux"}),
            ("alice", {"platform": None}),
            ("alice", {"label": " Office PC"}),
            ("alice", {"label": "\ud800"}),
        ):
            with self.assertRaises(LibraryError):
                await self.send(actor, "client_version", **({"app_version": "1.2.3"} | fields))
        self.assertEqual(self.roles.path.read_bytes(), before_rejection)

    async def test_platform_report_reopens_separately_and_legacy_report_preserves_it(self):
        from custom_components.vestahome.connected_client_platform import ClientPlatformStore

        async def computers():
            status = await self.send("controller", "computer_status")
            return {row["client"]: row for row in status["computers"]}

        await self.send("alice", "client_version", app_version="1.2.3")
        before = await self.worker(self.roles.read)
        for platform in ("Windows", "macOS"):
            reported = await self.send(
                "alice", "client_version", app_version="1.2.3", platform=platform
            )
            self.assertEqual(set(reported), {"app_version", "policy_revision"})
            self.assertEqual(
                reported,
                await self.send("alice", "client_version", app_version="1.2.3", platform=platform),
            )
            rows = await computers()
            self.assertEqual(rows["alice"]["platform"], platform)
            self.assertNotIn("platform", rows["bob"])

        await self.send("alice", "client_version", app_version="2.0.0")
        self.assertEqual((await computers())["alice"]["platform"], "macOS")
        after = await self.worker(self.roles.read)
        self.assertEqual(set(before), set(after))
        self.assertEqual(after["computers"], before["computers"])
        reopened = ClientPlatformStore(ConnectedRoleStore(self.roles.path))
        self.assertEqual(await self.worker(lambda: reopened.display(after)), {"alice": "macOS"})
        changed_binding = {**after, "computers": {**after["computers"]}}
        changed_binding["computers"]["alice"] = {**after["computers"]["alice"], "token": "new"}
        self.assertEqual(await self.worker(lambda: reopened.display(changed_binding)), {})

        await self.manage("revoke", "alice", "alice")
        with self.assertRaises(LibraryError):
            await self.send("alice", "client_version", app_version="3.0.0", platform="Windows")
        self.assertEqual((await computers())["alice"]["platform"], "macOS")

    async def test_platform_report_recovers_after_either_file_replace_is_interrupted(self):
        from os import replace

        from custom_components.vestahome.connected_client_platform import ClientPlatformStore

        sidecar = ClientPlatformStore(self.roles)
        for destination, platform in ((sidecar.path, "Windows"), (self.roles.path, "macOS")):
            before = self.roles.path.read_bytes()

            def interrupt(source, target, destination=destination):
                if target == destination:
                    raise OSError("synthetic interrupted replacement")
                return replace(source, target)

            with patch("custom_components.vestahome.computer_policy.os.replace", interrupt):
                expected = LibraryError if destination == sidecar.path else LibraryStorageError
                with self.assertRaises(expected):
                    await self.send(
                        "alice", "client_version", app_version="1.2.3", platform=platform
                    )
            self.assertEqual(self.roles.path.read_bytes(), before)
            if destination == self.roles.path:
                await self.reopen_profile_host(self.directory)
            rows = (await self.send("controller", "computer_status"))["computers"]
            self.assertNotIn("platform", next(row for row in rows if row["client"] == "alice"))
            staged = sidecar.path.read_bytes() if destination == self.roles.path else None
            await self.send("alice", "client_version", app_version="1.2.3", platform=platform)
            if staged is not None:
                self.assertEqual(sidecar.path.read_bytes(), staged)
            roles = await self.worker(self.roles.read)
            self.assertEqual(
                await self.worker(partial(sidecar.display, roles)), {"alice": platform}
            )

    async def test_controller_can_inspect_restore_hold_without_releasing_or_approving_it(self):
        def hold():
            value = self.roles.read()
            self.roles.change(value["revision"], lambda row: row.update(restore_pending=True), live)

        await self.worker(hold)
        before = self.roles.path.read_bytes()
        self.assertTrue((await self.send("controller", "computer_status"))["restore_pending"])
        self.assertEqual(before, self.roles.path.read_bytes())
        with self.assertRaises(LibraryError):
            await self.send("controller", "computer_status", role="Admin")

    def browser(self):
        hass = SimpleNamespace(data={"vestahome_library": self.library}, is_stopping=False)
        return hass, ReviewBrowser(hass)

    async def test_normal_computers_entry_uses_bound_browser_and_rejects_old_execution_changes(
        self,
    ):
        hass, browser = self.browser()
        message = dict(id=1, type="vestahome/computers", action="status")
        await async_status(hass, browser.connection, message, self.library, bind=browser.bind)
        self.assertEqual(browser.result["version"], 2)
        self.assertEqual(browser.result["result"], await self.send("controller", "computer_status"))
        self.assertEqual(browser.connection.subscriptions, {})
        before = self.roles.path.read_bytes()
        browser.result = None
        await async_status(
            hass,
            browser.connection,
            message | {"action": "edit", "publishing": True},
            self.library,
            bind=browser.bind,
        )
        self.assertIsNone(browser.result)
        self.assertEqual(browser.error, "computer_change_unconfirmed")
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_computer_status_denies_dedicated_tokens_and_retired_ha_library(self):
        for retired in (False, True):
            hass, browser = self.browser()
            if retired:
                hass.data["vestahome_library"] = object()
            else:
                browser.connection.user.refresh_tokens[
                    "synthetic-browser"
                ].token_type = "long_lived_access_token"
            await async_status(
                hass,
                browser.connection,
                dict(id=1, type="vestahome/computers", action="status"),
                self.library,
                bind=browser.bind,
            )
            self.assertIsNone(browser.result)
            self.assertEqual(browser.error, "computer_change_unconfirmed")

    async def test_connection_close_suppresses_computer_metadata_delivery_and_cleans_request_lease(
        self,
    ):
        hass, browser = self.browser()
        original = self.library.connected_library.request

        async def disconnect(*args):
            result = await original(*args)
            browser.connection.subscriptions["vestahome_connected_computer_status"]()
            return result

        with patch.object(self.library.connected_library, "request", disconnect):
            await async_status(
                hass,
                browser.connection,
                dict(id=1, type="vestahome/computers", action="status"),
                self.library,
                bind=browser.bind,
            )
        self.assertIsNone(browser.result)
        self.assertIsNone(browser.error)
        self.assertEqual(browser.connection.subscriptions, {})

    async def test_link_keeps_private_records_names_and_creators_with_one_common_role(self):
        first = await self.worker(partial(self.create, "alice", "Same name", True))
        second = await self.worker(partial(self.create, "bob", "Same name", True))
        first_id, second_id = first["id"], second["id"]
        before = self.repository.database._path.read_bytes()
        original = await self.send("alice", "get", identity=first_id)
        generation = (await self.send("alice", "policy"))["generation"]
        with self.assertRaises(LibraryError):
            await self.send(
                "alice", "get_boards", identities=[first_id, second_id], generation=generation
            )
        review, operation, result = await self.manage("link", "alice", "bob")
        self.assertTrue(review["shares_private_access"])
        self.assertEqual(review["role"], "User")
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        policy = await self.send("alice", "policy")
        self.assertEqual(policy["group"], (await self.send("bob", "policy"))["group"])
        names = await self.send("alice", "find_name", name="Same name")
        self.assertEqual(set(names["ids"]), {first_id, second_id})
        self.assertEqual(await self.send("bob", "get", identity=first_id), original)
        batch = await self.send(
            "alice", "get_boards", identities=[first_id, second_id], generation=policy["generation"]
        )
        self.assertEqual(batch["generation"], policy["generation"])
        self.assertEqual(
            batch["entries"],
            [
                await self.send("alice", "get", identity=identity)
                for identity in (first_id, second_id)
            ],
        )
        self.assertEqual(
            await self.send("controller", "computer_original", operation=operation), result
        )
        # A fresh linked member may change privacy without changing creation identity.
        await self.worker(
            partial(
                self.execute,
                "bob",
                "set_privacy",
                dict(identity=first_id, revision="1", private=False),
            )
        )
        updated = await self.send("alice", "get", identity=first_id)
        self.assertEqual(updated["ownership"]["creator_computer"], "alice")

    async def test_role_changes_apply_to_all_aliases_and_old_context_is_stale(self):
        captured = await self.worker(partial(self.authority.capture, self.actors["alice"]))
        await self.manage("link", "alice", "admin")
        self.assertEqual((await self.send("admin", "policy"))["role"], "User")
        with self.assertRaises(LibraryError):
            await self.worker(captured.check)
        await self.manage("role", "alice", "alice", role="Owner")
        for actor in ("alice", "admin"):
            self.assertEqual((await self.send(actor, "policy"))["role"], "Owner")

    async def test_alias_chains_flatten_without_losing_archive_ownership_or_receipts(self):
        board = await self.worker(partial(self.create, "alice", "Original private", True))
        result = await self.worker(
            partial(
                self.execute,
                "alice",
                "overwrite",
                self.item_arguments(board) | {"message": self.message},
            )
        )
        archive = await self.send("alice", "get", identity=result["references"][1][0])
        await self.manage("link", "alice", "bob")
        await self.manage("link", "bob", "owner")
        value = await self.worker(self.roles.read)
        self.assertTrue(all(target not in value["aliases"] for target in value["aliases"].values()))
        same = await self.send("owner", "get", identity=archive["id"])
        self.assertEqual(same, archive)
        await self.worker(
            partial(
                self.execute,
                "owner",
                "set_privacy",
                self.item_arguments(archive) | {"private": False},
            )
        )
        self.assertFalse(
            (await self.send("alice", "get", identity=archive["id"]))["ownership"]["private"]
        )

    async def test_device_credential_write_rechecks_live_admin_role_before_commit(self):
        from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
        from custom_components.vestahome.connected_settings_policy import ConnectedCredentialGateway
        from custom_components.vestahome.domain.shared_settings import SharedSettingsError
        from custom_components.vestahome.gateway_commit_fence import CommitFence
        from tests.test_shared_settings import BOARD, Permit

        before, _host = await host_tests.ConnectedLibraryHostTests.seed_settings(self)
        private = BoardProvisioningStore(self.directory / "board-provisioning", before.context)
        await self.worker(partial(private.initialize, Permit()))
        await self.worker(
            partial(private.bind, BOARD, "native-a", frozenset({"native-a"}), Permit())
        )
        gate = ConnectedCredentialGateway(None, self.library.connected_library)
        user = await self.worker(partial(self.authority.capture, self.actors["alice"]))
        fence = CommitFence(live)
        try:
            with self.assertRaises(LibraryError):
                gate.protect_credential(user, fence)
            admin = await self.worker(partial(self.authority.capture, self.actors["admin"]))
            guarded = gate.protect_credential(admin, fence)
            await self.manage("role", "admin", "admin", role="User")
            with self.assertRaises(SharedSettingsError):
                await self.worker(
                    partial(
                        private.receive,
                        str(uuid4()),
                        "synthetic-admin",
                        BOARD,
                        "local_api_key",
                        "1",
                        "synthetic-key",
                        guarded,
                    )
                )
            self.assertEqual((await self.worker(private.read)).document()["entries"], [])
        finally:
            gate.release(fence)
            fence.retire()

    async def test_replacement_revokes_old_binding_without_replaying_or_rewriting_content(self):
        board = await self.worker(partial(self.create, "alice", "Retained", True))
        identity = board["id"]
        review, operation, result = await self.manage("replace", "alice", "bob")
        self.assertTrue(review["revokes_source"])
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy")
        self.assertEqual(
            (await self.send("bob", "get", identity=identity))["ownership"]["creator_computer"],
            "alice",
        )
        # Lost management reply reconciles/repeats exactly once, by its real actor.
        repeated = await self.send(
            "controller", "computer_commit", operation=operation, review=review, confirmed=True
        )
        self.assertEqual(repeated, result)

    async def test_failed_revoked_replacement_keeps_policy_and_retires_the_worker(self):
        import errno
        from unittest.mock import patch

        from custom_components.vestahome.library_database import LibraryStorageError

        await self.manage("revoke", "alice", "alice")
        review = await self.send(
            "controller", "computer_review", kind="replace", source="alice", target="bob"
        )
        before = await self.worker(self.roles.path.read_bytes)
        with patch(
            "custom_components.vestahome.computer_policy.os.replace",
            side_effect=PermissionError(errno.EACCES, "PRIVATE"),
        ) as replace:
            with self.assertLogs(level="ERROR") as logs:
                with self.assertRaises(LibraryStorageError):
                    await self.send(
                        "controller",
                        "computer_commit",
                        operation=str(uuid4()),
                        review=review,
                        confirmed=True,
                    )
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(before, await self.worker(self.roles.path.read_bytes))
        self.assertEqual(self.library.service.state, "failed")
        self.assertIn("stage=replace code=13", "".join(logs.output))
        self.assertNotIn("PRIVATE", "".join(logs.output))

    async def test_replacement_can_recover_records_of_an_already_revoked_lost_computer(self):
        board = await self.worker(partial(self.create, "alice", "Lost computer private", True))
        await self.manage("revoke", "alice", "alice")
        await self.manage("replace", "alice", "bob")
        updated = await self.send("bob", "get", identity=board["id"])
        self.assertEqual(updated["ownership"], board["ownership"])
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy")

    async def test_stale_review_and_missing_confirmation_leave_authority_unchanged(self):
        review = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        before = self.roles.path.read_bytes()
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=False,
            )
        self.assertEqual(before, self.roles.path.read_bytes())
        await self.manage("role", "admin", "admin", role="Owner")
        before = self.roles.path.read_bytes()
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=True,
            )
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_computer_even_admin_cannot_manage_roles_or_link(self):
        for actor in ("alice", "owner", "admin"):
            with self.assertRaises(LibraryError):
                await self.send(actor, "computer_review", kind="link", source="alice", target="bob")

    async def test_watch_wakes_on_commit_with_metadata_only_and_revocation_denies(self):
        revision = (await self.send("alice", "policy"))["policy_revision"]
        watch = asyncio.create_task(self.send("alice", "policy_watch", revision=revision))
        await self.manage("role", "alice", "alice", role="Owner")
        result = await asyncio.wait_for(watch, 3)
        self.assertEqual(set(result), {"policy_revision"})
        self.assertGreater(int(result["policy_revision"]), int(revision))
        await self.manage("revoke", "alice", "alice")
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy_watch", revision=revision)

    async def test_coherent_restore_keeps_aliases_content_and_originals_but_no_approval(self):
        board = await self.worker(partial(self.create, "alice", "Private saved", True))
        await self.manage("link", "alice", "bob")
        before = await self.worker(self.roles.read)
        target, restored = self.directory / "bundle", self.directory / "restored"
        snapshot = await self.worker(partial(content_backup.backup, self.directory, target))
        self.assertIsNotNone(snapshot.roles)
        self.assertEqual(json.loads((target / content_backup.COMPLETE).read_bytes())["version"], 5)
        identity = await self.worker(partial(content_backup.restore_backup, target, restored))
        await self.worker(
            partial(content_backup.activate_restore, restored, identity, confirm=True)
        )
        roles = ConnectedRoleStore(restored / "roles.json")
        after = await self.worker(roles.read)
        self.assertEqual(after["aliases"], before["aliases"])
        self.assertEqual(after["operations"], before["operations"])
        self.assertTrue(after["restore_pending"])
        self.assertFalse(after["auto_approve"])
        self.assertTrue(all(not row["approved"] for row in after["computers"].values()))
        with self.assertRaises(ApprovalError):
            await self.worker(partial(roles.resolve, "bob", "user_bob", "token_bob"))
        # The current live installation's approval and source bytes were untouched.
        self.assertEqual(await self.worker(self.roles.read), before)
        self.assertIsNotNone(await self.send("bob", "get", identity=board["id"]))

    async def test_content_restore_retains_the_physical_publication_original(self):
        from custom_components.vestahome.publication_originals import (
            DATABASE,
            REGISTRATION,
            PublicationOriginals,
        )

        operation = str(uuid4())
        actor = "a" * 64
        collection = (await self.send("alice", "policy"))["collection"]
        receipt = dict(
            collection=collection,
            operation=operation,
            permit=str(uuid4()),
            target=str(uuid4()),
            name="Synthetic Note",
            zone="UTC",
            quiet_blocked=False,
            fingerprint="b" * 64,
            state="uncertain",
        )
        source = PublicationOriginals(self.directory)
        await self.worker(partial(source.retain, actor, receipt, first=True))
        target, restored = self.directory / "bundle", self.directory / "restored"
        await self.worker(partial(content_backup.backup, self.directory, target))
        manifest = json.loads((target / content_backup.COMPLETE).read_bytes())
        self.assertEqual(manifest["version"], 7)
        self.assertIn(DATABASE, manifest["files"])
        self.assertIn(REGISTRATION, manifest["files"])
        await self.worker(partial(content_backup.restore_backup, target, restored))
        copies = PublicationOriginals(restored)
        self.assertEqual(
            await self.worker(partial(copies.read, operation)), dict(actor=actor, receipt=receipt)
        )

        (target / REGISTRATION).unlink()
        files = tuple(name for name in sorted(manifest["files"]) if name != REGISTRATION)
        sealed = await self.worker(
            partial(content_backup._seal, target, files, manifest["id"], lambda: None)
        )
        (target / content_backup.COMPLETE).write_bytes(sealed)
        upgraded = self.directory / "restored-v6"
        await self.worker(partial(content_backup.restore_backup, target, upgraded))
        restored_seal = json.loads((upgraded / content_backup.COMPLETE).read_bytes())
        self.assertEqual(restored_seal["version"], 7)
        self.assertEqual(
            await self.worker(partial(PublicationOriginals(upgraded).read, operation)),
            dict(actor=actor, receipt=receipt),
        )

        with patch("custom_components.vestahome.publication_originals.MAXIMUM_ORIGINALS", 1):
            with self.assertRaisesRegex(LibraryError, "publication_original_capacity"):
                await self.worker(
                    partial(source.retain, actor, dict(receipt, operation=str(uuid4())), first=True)
                )
            self.assertEqual(
                await self.worker(partial(source.read, operation)),
                dict(actor=actor, receipt=receipt),
            )

        source.path.unlink()
        await self.library.async_stop(None)
        self.library = LibraryHost(
            InstallationRepository(self.directory / "library.sqlite3"), self.worker
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        with self.assertLogs(
            "custom_components.vestahome.connected_library_host", level="ERROR"
        ) as logged:
            await self.library.async_attach_existing_connected(live)
        self.assertIn("publication_original_unavailable", logged.output[0])
        self.assertEqual((await self.send("alice", "policy"))["collection"], collection)
        with self.assertRaisesRegex(LibraryError, "publication_original_unavailable"):
            await self.worker(partial(source.read, operation))
        with self.assertRaises(content_backup.BackupError):
            await self.worker(
                partial(content_backup.backup, self.directory, self.directory / "incomplete")
            )

    async def test_interrupted_restore_has_no_completion_and_missing_roles_fail_whole_bundle(self):
        target, restored = self.directory / "bundle", self.directory / "restored"
        await self.worker(partial(content_backup.backup, self.directory, target))

        def interrupted(_directory, name):
            if name == "roles.json":
                raise OSError()

        with (
            patch.object(content_backup, "_phase", interrupted),
            self.assertRaises(content_backup.BackupError),
        ):
            await self.worker(partial(content_backup.restore_backup, target, restored))
        self.assertFalse((restored / content_backup.COMPLETE).exists())
        self.assertTrue((restored / content_backup.PENDING).exists())
        (target / "roles.json").unlink()
        with self.assertRaises(content_backup.BackupError):
            await self.worker(partial(content_backup.validate_backup, target))

    async def test_restore_review_does_not_reapprove_computers(self):
        value = await self.worker(self.roles.read)
        await self.worker(
            partial(
                self.roles.change,
                value["revision"],
                lambda row: row.update(restore_pending=True),
                live,
            )
        )
        value = await self.worker(self.roles.read)
        with self.assertRaises(LibraryError):
            await self.send(
                "admin", "computer_restore_review", revision=str(value["revision"]), confirmed=True
            )
        result = await self.send(
            "controller", "computer_restore_review", revision=str(value["revision"]), confirmed=True
        )
        self.assertTrue(result["fresh_approval_required"])
        with self.assertRaises(LibraryError):
            await self.send("bob", "policy")
        await self.manage("approve", "bob", "bob")
        self.assertEqual((await self.send("bob", "policy"))["role"], "User")
