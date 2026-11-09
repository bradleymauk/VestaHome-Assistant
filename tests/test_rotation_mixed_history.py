"""Real mixed History stores, retained originals and atomic visibility deletion."""

import unittest
from uuid import uuid4

from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import HistoryRepository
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

    async def test_history_list_projects_metadata_without_deserializing_run_definitions(self):
        from unittest.mock import patch

        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")
        with patch(
            "custom_components.vestahome.domain.rotation_run_json.from_json",
            side_effect=AssertionError("List read a run payload"),
        ):
            page = await self.api("controller", "rotation_history_mixed")
        self.assertEqual([row["identity"] for row in page["entries"]], [prepared["operation"]])
        self.assertNotIn("definition", page["entries"][0])

    async def test_global_retention_does_not_reveal_an_expired_run_after_a_newer_entry_is_hidden(
        self,
    ):
        from datetime import timedelta

        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")

        def seed():
            history = HistoryRepository(self.directory / "history-retention.sqlite3")
            state = history.create()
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
            self.library.service._history = history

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
            history = HistoryRepository(self.directory / "history-synthetic.sqlite3")
            state = history.create()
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
            self.library.service._history = history
            return row.summary.identity

        single = await self.worker(seed)
        client_page = await self.api("alice", "history_list")
        self.assertEqual(client_page["schema_version"], 5)
        self.assertEqual(client_page["capture_schema_version"], 3)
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
        hidden = await self.api("controller", "rotation_history_hide", **args)
        self.assertEqual(hidden["entries"], [])
        original = await self.api(
            "controller", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        repeated = await self.api("controller", "rotation_history_hide", **args)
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
        with self.assertRaises(LibraryError):
            await self.api("admin", "rotation_history_hide", **request, confirmed=False)
        result = await self.api("admin", "rotation_history_hide", **request, confirmed=True)
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["deletion"]["deleted_count"], 1)

    async def test_board_and_rotation_with_same_original_id_have_independent_visibility(self):
        prepared = await self.prepare_rotation("controller")
        await self.execute_rotation(prepared, "controller")

        def seed():
            history = HistoryRepository(self.directory / "history-collision.sqlite3")
            state = history.create()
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
            self.library.service._history = history

        await self.worker(seed)
        page = await self.api("controller", "rotation_history_mixed")
        self.assertEqual(len(page["entries"]), 2)
        self.assertEqual(len({row["id"] for row in page["entries"]}), 2)
        self.assertEqual({row["identity"] for row in page["entries"]}, {prepared["operation"]})
        connected = await self.api("alice", "history_list")
        self.assertEqual(len(connected["entries"]), 2)
        board = next(row for row in page["entries"] if row["kind"] == "board")
        hidden = await self.api(
            "controller",
            "rotation_history_hide",
            operation=str(uuid4()),
            snapshot=page["snapshot"],
            identities=[board["id"]],
            confirmed=True,
        )
        self.assertEqual([row["kind"] for row in hidden["entries"]], ["rotation"])
        original = await self.api(
            "controller", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(len(self.sends), 1)
