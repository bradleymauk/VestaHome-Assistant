"""Approved computer reads reuse real temporary History and retained authority."""

import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.publication_author import computer_actor
from tests.catalog_fixture import catalog_installation
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ConnectedHistoryTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    def assert_capture(self, product, page, point):
        envelope = {key: value for key, value in page.items() if key != "entries"}
        self.assertEqual(envelope["schema_version"], 5)
        self.assertEqual(envelope["capture_schema_version"], 4)
        self.assertNotIn("product", envelope)
        entry = next(row for row in page["entries"] if row["product"] == product).copy()
        envelope["product"] = entry.pop("product")
        self.assertEqual(entry["kind"], "board")
        self.assertIsNone(entry["rotation_revision"])
        self.assertNotIn("target_id", entry)
        self.assertEqual(
            point, envelope | {"record": entry | {"message": point["record"]["message"]}}
        )

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        installation = HistoryInstallation(self.directory / "publication.sqlite3")
        await self.worker(installation.initialize)
        self.history = await self.worker(lambda: installation.repository)
        self.library = LibraryHost(
            catalog_installation(self.repository.database._path),
            self.worker,
            history=installation,
        )
        await self.library.async_start()
        await self.library.async_attach_connected_library(self.roles, live)
        self.addAsyncCleanup(self.library.async_stop, None)
        attribution = AttributionStore(self.directory / "attribution.sqlite3")
        await self.worker(attribution.initialize)
        self.library.service.attribution_store = attribution
        self.collection = self.library.service._startup_collection
        self.portable = str(uuid4())
        self.library.board_provisioning = SimpleNamespace(
            host=SimpleNamespace(
                current_bindings=lambda: BoardBindings(
                    {self.portable: "native_secret"}, frozenset()
                )
            )
        )
        self.addCleanup(lambda: setattr(self.library, "board_provisioning", None))
        self.identity = str(uuid4())
        self.record = HistoryRecord(
            HistorySummary(
                self.identity,
                "native_secret",
                "Synthetic board",
                "physical",
                "2026-10-30T12:00:00Z",
            ),
            LogicalMessage.blank(),
            computer_actor("alice"),
        )
        await self.library.service.async_record_history(self.record, PublishStatus.ACKNOWLEDGED)

    async def send(self, op="history_list", *, caller="alice", admission=live, **values):
        values.setdefault("collection", self.collection)
        loop = asyncio.get_running_loop()

        def on_loop():
            self.assertIs(asyncio.get_running_loop(), loop)
            admission()

        result = await self.library.connected_library.request(
            self.actors[caller], json.dumps(dict(version=2, op=op, **values)), on_loop
        )
        return json.loads(result)["result"]

    async def test_list_and_point_are_read_only_portable_and_revision_bound(self):
        self.forbid_collection_policy()
        page = await self.send()
        self.assertEqual(len(page["entries"]), 1)
        entry = page["entries"][0]
        self.assertEqual(entry["target"], self.portable)
        self.assertNotIn("target_id", entry)
        self.assertNotIn("native_secret", json.dumps(page))
        self.assertNotIn("message", entry)
        with patch.object(
            LogicalMessage, "to_json", side_effect=AssertionError("Frame was re-encoded")
        ):
            point = await self.send(
                "history_get",
                store_id=page["store_id"],
                revision=page["revision"],
                identity=self.identity,
            )
        self.assertEqual(point["record"]["message"], json.loads(self.record.message.to_json()))
        self.assert_capture("Flagship", page, point)
        after = await self.send()
        self.assertEqual(after, page)
        stale = await self.send(
            "history_get", store_id=page["store_id"], revision="0", identity=self.identity
        )
        self.assertEqual(stale["status"], "stale")
        self.assertEqual(stale["product"], "Flagship")
        self.assertEqual(stale["store_id"], page["store_id"])
        self.assertEqual(stale["revision"], "0")
        self.assertNotIn("record", stale)

    async def test_physical_note_ack_history_is_typed_portable_and_attributed(self):
        from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.history_capture import PublishHistory

        def customize():
            current = self.roles.read()
            group = current["computers"]["alice"]["group"]
            self.roles.change(
                current["revision"],
                lambda value: value.setdefault("customizations", {}).update(
                    {group: dict(name="Alice", accent="#3B82F6", preview="Simple")}
                ),
                live,
            )

        await self.worker(customize)
        publisher = PublishHistory(
            self.library.service, "native_secret", lambda: "Desk Note", "physical"
        )
        self.addAsyncCleanup(publisher.async_close)
        actor = PUBLICATION_ACTOR.set(computer_actor("alice"))
        try:
            record = publisher.prepare(NoteMessage.blank())
            self.assertTrue(await publisher.acknowledged(record))
        finally:
            PUBLICATION_ACTOR.reset(actor)

        from custom_components.vestahome import connected_history

        with patch.object(
            connected_history, "retained_rows", wraps=connected_history.retained_rows
        ) as retain:
            page = await self.send()
        retain.assert_called_once()
        self.assertCountEqual(
            [(row["id"], row["product"]) for row in page["entries"]],
            [(record.summary.identity, "Note"), (self.identity, "Flagship")],
        )
        row = next(row for row in page["entries"] if row["product"] == "Note")
        self.assertEqual(
            (row["id"], row["target"], row["product"], row["source"]),
            (record.summary.identity, self.portable, "Note", "physical"),
        )
        self.assertEqual((row["author"], row["author_accent"]), ("Alice", "#3B82F6"))
        self.assertNotIn("native_secret", json.dumps(page))
        point = await self.send(
            "history_get",
            product="Note",
            store_id=page["store_id"],
            revision=page["revision"],
            identity=row["id"],
        )
        self.assertEqual(point["record"]["message"], NoteMessage.blank().to_data())
        self.assert_capture("Note", page, point)
        self.assertEqual(await self.send(), page)

    async def test_history_role_reads_do_not_grow_with_publishers_or_rows(self):
        with patch.object(self.roles, "read_authority", wraps=self.roles.read_authority) as reads:
            await self.send()
            one_row = reads.call_count
        self.assertGreater(one_row, 0)
        for actor in ("alice", "bob", "owner"):
            other = HistoryRecord(
                replace(self.record.summary, identity=str(uuid4())),
                self.record.message,
                computer_actor(actor),
            )
            await self.library.service.async_record_history(other, PublishStatus.ACKNOWLEDGED)
        with patch.object(self.roles, "read_authority", wraps=self.roles.read_authority) as reads:
            self.assertEqual(len((await self.send())["entries"]), 4)
            self.assertEqual(reads.call_count, one_row)
            reads.reset_mock()
            for _ in range(2):
                native = await self.library.service.async_history_request('{"op":"list"}')
                self.assertEqual(len(json.loads(native)["entries"]), 4)
            self.assertEqual(reads.call_count, 2)

    async def test_role_loss_during_history_projection_blocks_the_response(self):
        from custom_components.vestahome import author_presentation

        present = author_presentation.present_document

        def revoke(*args, **kwargs):
            value = present(*args, **kwargs)
            self.roles.change(
                self.roles.read()["revision"],
                lambda document: document["computers"]["alice"].update(approved=False),
                live,
            )
            return value

        with (
            patch.object(author_presentation, "present_document", revoke),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send()

    async def test_originating_user_uses_current_name_and_accent_without_rewriting_history(self):
        def customize(name, accent):
            current = self.roles.read()
            group = current["computers"]["alice"]["group"]
            self.roles.change(
                current["revision"],
                lambda value: value.setdefault("customizations", {}).update(
                    {group: dict(name=name, accent=accent, preview="Simple")}
                ),
                live,
            )

        await self.worker(lambda: customize("Alice", "#3B82F6"))
        self.assertEqual((await self.send())["entries"][0]["author"], "Alice")
        await self.worker(lambda: customize("New Name", "#EF4444"))
        entry = (await self.send())["entries"][0]
        self.assertEqual((entry["author"], entry["author_accent"]), ("New Name", "#EF4444"))
        state, _ = await self.worker(self.history.list_metadata)
        self.assertEqual(state.revision, 1)

    async def test_foreign_collection_spoofed_fields_and_mutation_requests_are_refused(self):
        for values in (
            {"collection": str(uuid4())},
            {"actor": "alice"},
            {"role": "Admin"},
            {"confirm": True},
        ):
            with self.assertRaises(LibraryError):
                await self.send(**values)
        with self.assertRaises(LibraryError):
            await self.send("history_delete")
        current = await self.worker(self.roles.read)
        await self.worker(
            lambda: self.roles.change(
                current["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                live,
            )
        )
        with self.assertRaises(LibraryError):
            await self.send()

    async def test_history_rejects_rebound_target_on_either_product_before_return(self):
        loop = asyncio.get_running_loop()
        original = self.history.read_projection
        bindings = BoardBindings({self.portable: "native_secret"}, frozenset())

        def on_loop():
            self.assertIs(asyncio.get_running_loop(), loop)
            return bindings

        def replace_binding(*args, **kwargs):
            nonlocal bindings
            result = original(*args, **kwargs)
            bindings = BoardBindings({str(uuid4()): "native_secret"}, frozenset())
            return result

        self.library.board_provisioning.host.current_bindings = on_loop
        with (
            patch.object(self.history, "read_projection", replace_binding),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send()

    async def test_missing_native_mapping_preserves_history_without_private_id(self):
        self.library.board_provisioning = None
        entry = (await self.send())["entries"][0]
        self.assertIsNone(entry["target"])
        self.assertNotIn("target_id", entry)

    async def test_all_approved_roles_read_common_publication_history(self):
        for caller in ("alice", "bob", "owner", "admin", "controller"):
            with self.subTest(caller=caller):
                self.assertEqual(
                    (await self.send(caller=caller))["entries"][0]["id"], self.identity
                )

    async def test_removed_originating_computer_stays_unknown_to_other_viewers(self):
        current = await self.worker(self.roles.read)
        await self.worker(
            lambda: self.roles.change(
                current["revision"], lambda value: value["computers"].pop("alice"), live
            )
        )
        entry = (await self.send(caller="bob"))["entries"][0]
        self.assertIsNone(entry["author"])
        self.assertIsNone(entry["author_accent"])

    async def test_missing_history_is_not_initialized_by_read(self):
        await self.worker(self.history._path.unlink)
        with self.assertRaises(LibraryError):
            await self.send()
        self.assertFalse(self.history._path.exists())

    async def test_admission_loss_during_worker_read_does_not_return_content(self):
        active = True

        def admission():
            if not active:
                raise LibraryError("connected_unauthorized")

        original = self.history.read_projection

        def lose_access(*args, **kwargs):
            nonlocal active
            result = original(*args, **kwargs)
            active = False
            return result

        with patch.object(self.history, "read_projection", lose_access):
            with self.assertRaises(LibraryError):
                await self.send(admission=admission)
