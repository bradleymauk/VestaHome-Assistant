"""Real mixed History stores, retained originals and atomic visibility deletion."""

import asyncio
import unittest
from uuid import uuid4

from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from tests import test_rotation_publication as fixture


class MixedHistoryTests(fixture.ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.PollingWorkerLoop
    worker = fixture.RotationPublicationTests.worker
    send = fixture.RotationPublicationTests.send
    rotation = fixture.RotationPublicationTests.rotation
    asyncSetUp = fixture.RotationPublicationTests.asyncSetUp
    api = fixture.RotationPublicationTests.api
    prepare_rotation = fixture.RotationPublicationTests.prepare_rotation
    execute_rotation = fixture.RotationPublicationTests.execute_rotation

    async def test_note_virtual_history_survives_lost_execution_owner(self):
        await self.check_history_authority(note=True, virtual=True)

    async def test_flagship_virtual_history_survives_lost_execution_owner(self):
        await self.check_history_authority(note=False, virtual=True)

    async def test_note_physical_history_survives_lost_execution_owner(self):
        await self.check_history_authority(note=True, virtual=False)

    async def test_flagship_physical_history_survives_lost_execution_owner(self):
        await self.check_history_authority(note=False, virtual=False)

    async def reopen_history(self):
        from custom_components.vestahome.history_installation import HistoryInstallation

        installation = HistoryInstallation(self.store.path)
        await self.worker(installation.validate_startup)
        self.library.service._history = installation

    async def check_history_authority(self, *, note, virtual):
        from unittest.mock import patch

        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.rotation_json import to_data
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from tests.test_connected_rotation_host import ConnectedRotationTests
        from tests.test_shared_settings import BOARD

        product = {"product": "Note"} if note else {}
        target = BOARD
        if note and virtual:
            target = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            owner, rotation = ConnectedRotationTests.note_rotation(self)
            history = await self.worker(lambda: self.store.history.repository)
            owner._store = NoteHistoryStore(history, self.store, execute=self.worker)
            await self.worker(owner._store.initialize_note_target)
        elif note:
            rotation = await fixture.RotationPublicationTests.physical_note(self)
        else:
            if virtual:
                host, _, _, _, descriptor, _ = await ConnectedRotationTests.linked_flagship(self)
                host.publications.context.resolve = host.resolve
                target = descriptor.identity
            rotation, _, _ = await self.rotation("controller")
        operation = str(uuid4())
        prepared = await self.api(
            "controller",
            "rotation_publish_prepare",
            operation=operation,
            target=target,
            name="Checked rotation",
            definition=to_data(rotation),
            **product,
        )
        self.assertTrue((await self.execute_rotation(prepared, "controller"))["first_acknowledged"])

        with (
            patch.object(self.library, "connected_rotations", None),
            patch.object(self.library, "assistant_playground", None, create=True),
        ):
            await self.reopen_history()
            self.assertNotIn("rotation_execution", await self.send("controller", "policy"))
            page = await self.api("controller", "rotation_history_mixed")
            (row,) = page["entries"]
            paired = await self.api("alice", "history_list")
            (peer,) = paired["entries"]
            source = "playground" if virtual else "physical"
            self.assertEqual(row["identity"], operation)
            self.assertEqual(peer["id"], operation)
            for item in (row, peer):
                self.assertEqual(item["kind"], "rotation")
                self.assertEqual(item["author"], "VestaHome Assistant")
                self.assertEqual(item["source"], source)
            lookup = dict(identity=operation, revision=row["revision"], cursor=0, **product)
            stale = lookup | {"revision": str(int(row["revision"]) + 1)}
            with self.assertRaisesRegex(LibraryError, "stale_rotation_history"):
                await self.api("alice", "rotation_history_get", **stale)
            for actor in ("alice", "controller"):
                point = await self.api(actor, "rotation_history_get", **lookup)
                self.assertEqual(point["record"]["target"], target)
                self.assertEqual([slot["slot"] for slot in point["slots"]], [0])
            remove = dict(
                operation=str(uuid4()),
                snapshot=page["snapshot"],
                identities=[row["id"]],
                confirmed=True,
            )
            # Concurrent reviews of the same row can only settle one deletion.
            reviews = (remove, remove | {"operation": str(uuid4())})
            results = await asyncio.gather(
                *(self.api("controller", "rotation_history_hide", **args) for args in reviews),
                return_exceptions=True,
            )
            self.assertEqual(sum(isinstance(result, dict) for result in results), 1, results)
            winner = 0 if isinstance(results[0], dict) else 1
            removed = results[winner]
            rejected = results[1 - winner]
            self.assertIsInstance(rejected, LibraryError)
            self.assertEqual(rejected.code, "stale_history")
            await self.reopen_history()
            original = await self.api(
                "controller", "rotation_history_hide", **reviews[winner], original_only=True
            )
            self.assertEqual(original["deletion"], removed["deletion"])
            with self.assertRaisesRegex(LibraryError, "stale_history"):
                await self.api(
                    "controller", "rotation_history_hide", **reviews[1 - winner], original_only=True
                )
            self.assertEqual((await self.api("alice", "history_list"))["entries"], [])
            with self.assertRaisesRegex(LibraryError, "stale_rotation_history"):
                await self.api("alice", "rotation_history_get", **lookup)
        self.assertEqual(len(self.sends), int(not virtual))
        receipt = await self.api("controller", "rotation_publish_original", operation=operation)
        self.assertEqual(receipt["acknowledged_slots"], 1)

    async def test_history_list_projects_metadata_without_deserializing_run_definitions(self):
        from unittest.mock import patch

        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")
        with (
            patch(
                "custom_components.vestahome.rotation_run_records.read",
                side_effect=AssertionError("List hydrated an execution"),
            ),
            patch(
                "custom_components.vestahome.history_wire.dispatch",
                side_effect=AssertionError("Internal projection reentered the native wire"),
            ),
        ):
            page = await self.api("controller", "rotation_history_mixed")
            connected = await self.api("alice", "history_list")
        self.assertEqual([row["id"] for row in connected["entries"]], [prepared["operation"]])
        self.assertEqual([row["identity"] for row in page["entries"]], [prepared["operation"]])
        self.assertNotIn("definition", page["entries"][0])
        policy = await self.send("controller", "policy")
        self.assertEqual(page["policy_revision"], policy["policy_revision"])

    async def test_both_products_share_one_indexed_tombstone_read_for_all_board_keys(self):
        from datetime import timedelta

        from custom_components.vestahome.domain.history_identity import history_key
        from custom_components.vestahome.rotation_mixed_history import _rows

        def inspect(records):
            entries = [
                dict(
                    id=str(uuid4()),
                    product="Note" if index % 2 else "Flagship",
                    published_utc=(self.now + timedelta(seconds=index)).isoformat(),
                )
                for index in range(30)
            ]
            hidden = [history_key("board", entry["id"]) for entry in entries[:2]]
            connection = records.connection
            connection.executemany(
                "INSERT INTO rotation_history_hidden VALUES(?)", ((key,) for key in hidden)
            )
            lookup_counts = []
            for count in (1, 30):
                sql = []
                connection.set_trace_callback(sql.append)
                try:
                    rows = _rows(None, records, {"entries": entries[:count]})
                finally:
                    connection.set_trace_callback(None)
                lookups = [query for query in sql if "FROM rotation_history_hidden WHERE" in query]
                lookup_counts.append(len(lookups))
                self.assertEqual(
                    [row["identity"] for row in rows],
                    [row["id"] for row in reversed(entries[2:count])],
                )
            return lookup_counts

        counts = await self.worker(
            lambda: self.library.connected_rotations.transaction(inspect, write=True)
        )
        self.assertEqual(counts, [1, 1])

    async def test_global_retention_does_not_reveal_an_expired_run_after_a_newer_entry_is_hidden(
        self,
    ):
        from datetime import timedelta

        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")

        def seed():
            history = self.library.service._history.repository
            state, _ = history.list_metadata()
            for index in range(30):
                record = HistoryRecord(
                    HistorySummary(
                        str(uuid4()),
                        "synthetic",
                        "Single",
                        "physical",
                        (self.now + timedelta(minutes=index + 1))
                        .isoformat()
                        .replace("+00:00", "Z"),
                    ),
                    LogicalMessage.blank(),
                )
                history.append(record, PublishStatus.ACKNOWLEDGED, state.revision)
                state, _ = history.list_metadata()

        await self.worker(seed)
        page = await self.api("controller", "rotation_history_mixed")
        self.assertEqual(len(page["entries"]), 30)
        self.assertTrue(all(row["kind"] == "board" for row in page["entries"]))
        result = await self.api(
            "controller",
            "rotation_history_hide",
            operation=str(uuid4()),
            snapshot=page["snapshot"],
            identities=[page["entries"][0]["id"]],
            confirmed=True,
        )
        self.assertEqual(len(result["entries"]), 29)
        self.assertNotIn(prepared["operation"], [row["identity"] for row in result["entries"]])

    async def test_mixed_order_bulk_hide_and_lost_reply_original_preserve_execution(self):
        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")

        def seed():
            history = self.library.service._history.repository
            state, _ = history.list_metadata()
            row = HistoryRecord(
                HistorySummary(
                    str(uuid4()),
                    "synthetic",
                    "Single board",
                    "physical",
                    self.now.isoformat().replace("+00:00", "Z"),
                ),
                LogicalMessage.blank(),
            )
            history.append(row, PublishStatus.ACKNOWLEDGED, state.revision)
            return row.summary.identity

        single = await self.worker(seed)
        client_page = await self.api("alice", "history_list")
        self.assertEqual(client_page["schema_version"], 5)
        self.assertEqual(client_page["capture_schema_version"], 4)
        self.assertEqual({row["kind"] for row in client_page["entries"]}, {"board", "rotation"})
        self.assertTrue(all("target_id" not in row for row in client_page["entries"]))
        page = await self.api("controller", "rotation_history_mixed")
        self.assertEqual({row["kind"] for row in page["entries"]}, {"board", "rotation"})
        identities = [row["id"] for row in page["entries"]]
        self.assertEqual(
            {row["identity"] for row in page["entries"]}, {single, prepared["operation"]}
        )
        operation = str(uuid4())
        args = dict(
            operation=operation, snapshot=page["snapshot"], identities=identities, confirmed=True
        )
        with self.assertRaises(LibraryError):
            await self.api("controller", "rotation_history_hide", original_only=True, **args)
        self.assertEqual(
            (await self.api("controller", "rotation_history_mixed"))["snapshot"], page["snapshot"]
        )
        hidden = await self.api("controller", "rotation_history_hide", **args)
        self.assertEqual(hidden["entries"], [])
        original = await self.api(
            "controller", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        repeated = await self.api("controller", "rotation_history_hide", original_only=True, **args)
        self.assertEqual(repeated["deletion"], hidden["deletion"])
        self.assertEqual(len(self.sends), 1)
        self.assertEqual((await self.api("alice", "history_list"))["entries"], [])
        with self.assertRaises(LibraryError):
            await self.api(
                "controller",
                "rotation_history_get",
                identity=prepared["operation"],
                revision=original["revision"],
            )

    async def test_note_history_hides_only_the_reviewed_product_and_recovers_the_original(self):
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.rotation_json import to_data
        from custom_components.vestahome.note_history_store import NoteHistoryStore
        from custom_components.vestahome.note_playground import NotePlayground
        from tests.test_note_playground import ACTOR
        from tests.test_shared_settings import BOARD

        definition = await fixture.RotationPublicationTests.physical_note(self)

        def seed():
            history = self.library.service._history.repository
            state, _ = history.list_metadata()
            record = HistoryRecord(
                HistorySummary(
                    str(uuid4()),
                    "synthetic",
                    "Flagship",
                    "physical",
                    self.now.isoformat().replace("+00:00", "Z"),
                ),
                LogicalMessage.blank(),
            )
            history.append(record, PublishStatus.ACKNOWLEDGED, state.revision)
            return history

        history = await self.worker(seed)
        adapter = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        note = NotePlayground(adapter)
        self.library.note_playground = note

        async def admitted():
            pass

        await note.publication(
            dict(
                op="publish_execute",
                collection=str(uuid4()),
                operation=str(uuid4()),
                revision=0,
                frame=NoteMessage.blank(),
            ),
            ACTOR,
            admitted,
        )
        run = await self.api(
            "admin",
            "rotation_publish_prepare",
            operation=str(uuid4()),
            target=BOARD,
            product="Note",
            name="Note Rotation",
            definition=to_data(definition),
        )
        self.assertTrue((await self.execute_rotation(run, "admin"))["first_acknowledged"])
        all_rows = await self.api("controller", "rotation_history_mixed")
        self.assertEqual(len(all_rows["entries"]), 3)
        reviewed = await self.api("controller", "rotation_history_mixed", product="Note")
        self.assertEqual({row["kind"] for row in reviewed["entries"]}, {"board", "rotation"})
        admitted = await self.api("alice", "history_list")
        self.assertCountEqual(
            [row["product"] for row in admitted["entries"]], ["Flagship", "Note", "Note"]
        )
        identities = [row["id"] for row in reviewed["entries"]]
        wrong = next(row["id"] for row in all_rows["entries"] if row["id"] not in identities)
        args = dict(
            operation=str(uuid4()), snapshot=reviewed["snapshot"], confirmed=True, product="Note"
        )
        with self.assertRaises(LibraryError):
            await self.api("controller", "rotation_history_hide", identities=[wrong], **args)
        with self.assertRaises(LibraryError):
            await self.api(
                "controller",
                "rotation_history_hide",
                identities=identities,
                original_only=True,
                **args,
            )
        authorized = await self.api("admin", "rotation_history_mixed", product="Note")
        args["snapshot"] = authorized["snapshot"]
        for role in ("alice", "owner"):
            with (
                self.subTest(role=role),
                self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
            ):
                await self.api(role, "rotation_history_hide", identities=identities, **args)
        removed = await self.api("admin", "rotation_history_hide", identities=identities, **args)
        await self.reopen_history()
        recovered = await self.api(
            "admin", "rotation_history_hide", identities=identities, original_only=True, **args
        )
        self.assertEqual(recovered["deletion"], removed["deletion"])
        self.assertEqual(removed["entries"], [])
        point = await self.api(
            "alice",
            "history_get",
            product="Note",
            store_id=admitted["store_id"],
            revision=admitted["revision"],
            identity=next(
                row["id"]
                for row in admitted["entries"]
                if row["product"] == "Note" and row["kind"] == "board"
            ),
        )
        self.assertEqual(point["status"], "stale")
        self.assertNotIn("record", point)
        remaining = await self.api("controller", "rotation_history_mixed")
        self.assertEqual([row["id"] for row in remaining["entries"]], [wrong])
        self.assertEqual(len(self.sends), 1)

    async def test_both_history_projections_roll_back_retention_when_admission_retires(self):
        from datetime import UTC, datetime, timedelta
        from functools import partial
        from types import SimpleNamespace

        from custom_components.vestahome.gateway_approvals import ApprovalError
        from custom_components.vestahome.rotation_mixed_history import retained_rows
        from tests.test_connected_library import live

        owner = self.library.connected_rotations
        start = datetime(2026, 10, 1, tzinfo=UTC)
        normal = {
            "entries": [
                dict(
                    id=str(uuid4()),
                    target_id="synthetic",
                    product="Note" if index % 2 else "Flagship",
                    published_utc=(start + timedelta(minutes=index)).isoformat(),
                )
                for index in range(31)
            ]
        }

        def revoked():
            raise ApprovalError()

        def count_hidden():
            return owner.transaction(
                lambda records: records.connection.execute(
                    "SELECT count(*) FROM rotation_history_hidden"
                ).fetchone()[0]
            )

        fence = SimpleNamespace(claim=revoked)
        for product in ("Flagship", "Note"):
            normal["entries"][0]["product"] = product
            with (
                self.subTest(product=product),
                self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
            ):
                await self.worker(
                    partial(
                        retained_rows,
                        owner,
                        normal,
                        fence,
                        live,
                        owner.connected.history_authors(),
                    )
                )
            self.assertEqual(await self.worker(count_hidden), 0)

    async def test_mixed_history_rejects_noncontroller_and_stale_delete_snapshot(self):
        with self.assertRaises(LibraryError):
            await self.api("alice", "rotation_history_mixed")
        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")
        page = await self.api("controller", "rotation_history_mixed")
        with self.assertRaises(LibraryError):
            await self.api(
                "controller",
                "rotation_history_hide",
                operation=str(uuid4()),
                snapshot="0" * 64,
                identities=[prepared["operation"]],
                confirmed=True,
            )
        self.assertEqual(
            (await self.api("controller", "rotation_history_mixed"))["entries"], page["entries"]
        )

    async def test_admin_can_hide_confirmed_shared_history_without_native_target_ids(self):
        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")
        page = await self.api("admin", "rotation_history_mixed")
        self.assertNotIn("target_id", page["entries"][0])
        request = dict(
            operation=str(uuid4()),
            snapshot=page["snapshot"],
            identities=[page["entries"][0]["id"]],
        )
        with self.assertRaisesRegex(LibraryError, "stale_history"):
            await self.api(
                "admin", "rotation_history_hide", **request, confirmed=True, original_only=True
            )
        self.assertEqual(
            (await self.api("admin", "rotation_history_mixed"))["entries"], page["entries"]
        )
        with self.assertRaises(LibraryError):
            await self.api("admin", "rotation_history_hide", **request, confirmed=False)
        result = await self.api("admin", "rotation_history_hide", **request, confirmed=True)
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["deletion"]["deleted_count"], 1)
        original = await self.api(
            "admin", "rotation_history_hide", **request, confirmed=True, original_only=True
        )
        self.assertEqual(original, result)

    async def test_board_and_rotation_with_same_original_id_have_independent_visibility(self):
        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")

        def seed():
            history = self.library.service._history.repository
            state, _ = history.list_metadata()
            history.append(
                HistoryRecord(
                    HistorySummary(
                        prepared["operation"],
                        "synthetic",
                        "Single",
                        "physical",
                        self.now.isoformat().replace("+00:00", "Z"),
                    ),
                    LogicalMessage.blank(),
                ),
                PublishStatus.ACKNOWLEDGED,
                state.revision,
            )

        await self.worker(seed)
        page = await self.api("controller", "rotation_history_mixed")
        self.assertEqual(len(page["entries"]), 2)
        self.assertEqual(len({row["id"] for row in page["entries"]}), 2)
        self.assertEqual({row["identity"] for row in page["entries"]}, {prepared["operation"]})
        connected = await self.api("alice", "history_list")
        self.assertEqual(len(connected["entries"]), 2)
        board = next(row for row in page["entries"] if row["kind"] == "board")
        point = dict(
            store_id=connected["store_id"],
            revision=connected["revision"],
            identity=prepared["operation"],
        )
        self.assertIn("record", await self.api("alice", "history_get", **point))
        hidden = await self.api(
            "controller",
            "rotation_history_hide",
            operation=str(uuid4()),
            snapshot=page["snapshot"],
            identities=[board["id"]],
            confirmed=True,
        )
        self.assertEqual([row["kind"] for row in hidden["entries"]], ["rotation"])
        await self.reopen_history()
        stale = await self.api("alice", "history_get", **point)
        self.assertEqual(stale["status"], "stale")
        self.assertNotIn("record", stale)
        detail = await self.api(
            "alice",
            "rotation_history_get",
            identity=point["identity"],
            revision=hidden["entries"][0]["revision"],
            cursor=0,
        )
        self.assertEqual(detail["record"]["id"], point["identity"])
        original = await self.api(
            "controller", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(len(self.sends), 1)
