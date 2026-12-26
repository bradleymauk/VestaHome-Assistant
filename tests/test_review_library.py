"""Product Library wire/storage in a disposable review; no sockets or HA."""

import io
import json
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from tests.test_scheduling import original_reference
from tools.frontend_review import ReviewHandler
from tools.review_boards import ReviewBoards
from tools.review_library import ReviewLibrary


class ConnectedComputerReviewTests(unittest.TestCase):
    def test_grouped_review_uses_real_policy_reviews_commits_and_originals(self):
        from uuid import uuid4

        with ReviewLibrary(connected_computers=True) as review:

            def send(op, **fields):
                reply = review.request(
                    dict(
                        type="vestahome/library",
                        action="request",
                        payload=json.dumps(dict(version=2, op=op, **fields)),
                    )
                )
                return json.loads(reply["payload"])["result"]

            status = review.request(dict(type="vestahome/computers", action="status"))
            self.assertEqual(status["version"], 2)
            rows = {row["client"]: row for row in status["result"]["computers"]}
            self.assertEqual({row["role"] for row in rows.values()}, {"User", "Owner", "Admin"})
            self.assertEqual(rows["Studio-desktop"]["group"], rows["Studio-laptop"]["group"])
            self.assertFalse(rows["New-laptop"]["approved"])
            proposal = send(
                "computer_review",
                kind="role",
                source="Studio-desktop",
                target="Studio-desktop",
                role="Owner",
            )
            operation = str(uuid4())
            result = send("computer_commit", operation=operation, review=proposal, confirmed=True)
            self.assertEqual(send("computer_original", operation=operation), result)
            updated = {row["client"]: row for row in send("computer_status")["computers"]}
            self.assertEqual(updated["Studio-laptop"]["role"], "Owner")
            self.assertEqual(review._runtime.sends, 0)


class OwnedReviewLibraryTests(unittest.TestCase):
    def test_owned_rotation_uses_fake_provider_and_real_history_without_legacy_playground(self):
        from uuid import UUID, uuid4

        from custom_components.vestahome.domain import rotation_json
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        with ReviewLibrary(shared_targets=True) as review:

            def send(op, **fields):
                result = review.request(
                    dict(
                        type="vestahome/library",
                        action="request",
                        payload=json.dumps(dict(version=2, op=op, **fields)),
                    )
                )
                return json.loads(result["payload"])["result"]

            collection = send("policy")["collection"]
            target = send("schedules", collection=collection)["targets"][0]["id"]
            source = next(
                row for row in send("items", limit=32)["entries"] if row["name"] == "HA saved board"
            )
            definition = rotation_json.to_data(
                BoardRotation(
                    tuple(
                        RotationEntry(uuid4(), UUID(source["id"]), LogicalMessage.blank())
                        for _ in range(2)
                    )
                )
            )
            operation = str(uuid4())
            prepared = send(
                "rotation_publish_prepare",
                collection=collection,
                target=target,
                operation=operation,
                name="Synthetic rotation",
                definition=definition,
            )
            self.assertEqual(review._runtime.sends, 0)
            result = send(
                "rotation_publish_execute",
                collection=collection,
                operation=operation,
                permit=prepared["permit"],
                confirmed=False,
            )
            self.assertEqual(result["state"], "running")
            self.assertEqual(review._runtime.sends, 1)
            original = send("rotation_publish_original", collection=collection, operation=operation)
            self.assertEqual(original["acknowledged_slots"], 1)
            self.assertEqual(review._runtime.sends, 1)
            history = send("rotation_history_mixed", collection=collection)
            self.assertEqual([row["kind"] for row in history["entries"]], ["rotation"])

    def test_uninitialized_review_uses_the_real_confirmed_fresh_activation_path(self):
        with ReviewLibrary(shared_targets=True, uninitialized_schedules=True) as review:

            def send(op, **fields):
                reply = review.request(
                    dict(
                        type="vestahome/library",
                        action="request",
                        payload=json.dumps(dict(version=2, op=op, **fields)),
                    )
                )
                return json.loads(reply["payload"])["result"]

            collection = send("policy")["collection"]
            before = send("schedules", collection=collection)
            self.assertEqual(before["state"], "uninitialized")
            self.assertTrue(before["can_initialize"])
            page = send(
                "schedule_initialize",
                collection=collection,
                store_id=before["store_id"],
                generation=before["generation"],
                confirmed=True,
            )
            self.assertEqual(page["entries"], [])
            self.assertTrue(page["executor"])
            self.assertEqual(
                review.request(dict(type="vestahome/current", entry_id="demo-living"))[
                    "simulated_sends"
                ],
                0,
            )

    def test_controller_schedule_create_edit_cancel_and_original_use_real_worker(self):
        from datetime import UTC, datetime, timedelta
        from uuid import uuid4

        with ReviewLibrary(shared_targets=True) as review:

            def send(op, **fields):
                reply = review.request(
                    dict(
                        type="vestahome/library",
                        action="request",
                        payload=json.dumps(dict(version=2, op=op, **fields)),
                    )
                )
                return json.loads(reply["payload"])["result"]

            collection = send("policy")["collection"]
            page = send("schedules", collection=collection)
            identity = str(uuid4())
            fields = dict(
                target_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                local=(datetime.now(UTC) + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M"),
                repeat="once",
                message=json.loads(LogicalMessage.blank().to_json()),
                options={},
            )
            for op in ("create", "edit", "delete"):
                operation = str(uuid4())
                change = dict(
                    op=op,
                    request_id=operation,
                    store_id=page["store_id"],
                    generation=page["generation"],
                    id=identity,
                )
                if op == "delete":
                    change["confirm"] = True
                else:
                    fields["repeat"] = "weekly" if op == "edit" else "once"
                    change["definition"] = fields.copy()
                page = send(
                    "schedule_change",
                    collection=collection,
                    change=change,
                    private=False,
                    confirmed=True,
                )
                receipt = send(
                    "schedule_original",
                    collection=collection,
                    store_id=page["store_id"],
                    operation=operation,
                )
                self.assertEqual(receipt["outcome"], "committed")
                own = [row for row in page["entries"] if row["id"] == identity]
                self.assertEqual(len(own), 0 if op == "delete" else 1)
                if own:
                    self.assertTrue(own[0]["own_group"])
                    self.assertEqual(own[0]["repeat"], fields["repeat"])
            current = review.request(dict(type="vestahome/current", entry_id="demo-living"))
            self.assertEqual(current["simulated_sends"], 0)

    def test_owned_preview_shows_private_saved_records_and_redacts_private_schedules(self):
        with ReviewLibrary(shared_targets=True) as review:
            status = review.request(dict(type="vestahome/library", action="status"))
            self.assertTrue(status["connected"])
            current = review.request(dict(type="vestahome/current", entry_id="demo-living"))
            self.assertFalse(current["read_success"])
            self.assertEqual(current["simulated_sends"], 0)

            def send(op, **fields):
                reply = review.request(
                    dict(
                        type="vestahome/library",
                        action="request",
                        payload=json.dumps(dict(version=2, op=op, **fields)),
                    )
                )
                return json.loads(reply["payload"])["result"]

            page = send("items", presentation=True, limit=64)
            self.assertTrue(send("computer_status")["computers"])
            schedule_page = send("schedules", collection=send("policy")["collection"])
            self.assertEqual(len(schedule_page["entries"]), 3)
            private = next(row for row in schedule_page["entries"] if row["private"])
            self.assertTrue(private["redacted"])
            self.assertIsNone(private["creator_computer"])
            visible = next(row for row in schedule_page["entries"] if not row["redacted"])
            preview = send(
                "schedule_get",
                collection=send("policy")["collection"],
                generation=schedule_page["generation"],
                id=visible["id"],
            )
            self.assertIn("message", preview["entry"])
            self.assertEqual(
                {row["author"] for row in schedule_page["entries"] if not row["redacted"]},
                {"Alex", "Jordan"},
            )
            self.assertIn("Alex public board", {row["name"] for row in page["entries"]})
            saved_private = next(
                row for row in page["entries"] if row["name"] == "Alex private board"
            )
            self.assertTrue(saved_private["ownership"]["private"])
            self.assertIsNone(send("find_original", name="Independent copy"))
            self.assertIsNone(send("find_original", name="Candle"))
            with self.assertRaises(LibraryError):
                send("find_original", name="Color Field")
            source = next(row for row in page["entries"] if row["name"] == "Alex public board")
            policy = send("policy")
            arguments = dict(
                identity=source["id"],
                revision=source["revision"],
                name="Independent copy",
                category_id=SAVED_CATEGORY_ID,
            )
            request = dict(
                command="copy",
                arguments=arguments,
                collection=policy["collection"],
                generation=policy["generation"],
            )
            prepared = send("prepare", **request)
            self.assertFalse(prepared["confirmation_required"])
            result = send("execute", **request, token=prepared["token"], confirmed=False)
            copied = send("get", identity=result["references"][0][0], presentation=True)
            self.assertIsNone(copied["ownership"]["owner_group"])
            self.assertFalse(copied["ownership"]["private"])
            self.assertNotEqual(copied["id"], source["id"])
            self.assertEqual(send("reconcile", token=prepared["token"]), result)

            note_policy = send("policy")
            frame = NoteMessage.blank().to_data()
            change = dict(
                product="Note",
                command="create",
                collection=note_policy["collection"],
                generation=note_policy["generation"],
                arguments=dict(
                    name=copied["name"], category_id=SAVED_CATEGORY_ID, message=frame, private=True
                ),
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                send("prepare", **change)
            change["arguments"]["private"] = False
            reserve = send("prepare", **change)
            original = send("execute", **change, token=reserve["token"], confirmed=False)
            self.assertEqual(send("reconcile", product="Note", token=reserve["token"]), original)
            note_id, revision = original["references"][0]
            saved_note = send("get", product="Note", identity=note_id, expected_revision=revision)
            self.assertEqual(saved_note["message"], frame)
            self.assertFalse(saved_note["ownership"]["private"])
            self.assertEqual(send("find_name", name=copied["name"])["ids"], [copied["id"]])
            self.assertEqual(
                send("find_name", product="Note", name=copied["name"])["ids"], [note_id]
            )
            self.assertEqual(review._runtime.sends, 0)


class ReviewLibraryTests(unittest.TestCase):
    def setUp(self):
        self.review = self.enterContext(ReviewLibrary())

    def test_board_mismatch_review_decodes_real_envelopes_without_registration_or_credentials(self):
        boards = ReviewBoards()
        before = boards.capture()
        for host, expected in (
            ("note-bare", "board_type_mismatch"),
            ("note-wrapped", "board_type_mismatch"),
            ("malformed", "invalid_response"),
            ("invalid-code", "invalid_response"),
        ):
            with self.subTest(host=host):
                flow = boards.api("POST", "config/config_entries/flow", {"handler": "vestahome"})
                path = "config/config_entries/flow/" + flow["flow_id"]
                details = {
                    "origin": f"http://{host}.synthetic.invalid",
                    "name": "Synthetic mismatch",
                }
                checked = boards.api("POST", path, {**details, "action": "check_address"})
                self.assertEqual(checked["errors"], {})
                self.assertEqual(
                    checked["description_placeholders"]["address_checked_origin"], details["origin"]
                )
                failed = boards.api("POST", path, {**details, "api_key": "synthetic-secret"})
                self.assertEqual(failed["type"], "form")
                self.assertEqual(failed["errors"], {"base": expected})
                self.assertEqual(
                    {row["name"]: row["default"] for row in failed["data_schema"]}, details
                )
                self.assertEqual(boards.capture(), before)
                self.assertNotIn("synthetic-secret", repr(boards.__dict__))
                boards.api("DELETE", path, {})
                self.assertNotIn(flow["flow_id"], boards.details)

    def test_profile_preview_uses_fixed_product_identity(self):
        self.assertEqual(
            self.review.request({"type": "vestahome/profile", "action": "read"}),
            {"name": "VestaHome Assistant"},
        )
        with self.assertRaises(LibraryError):
            self.review.request({"type": "vestahome/profile", "action": "save", "name": "Alex"})
        self.assertEqual(
            self.review.request({"type": "vestahome/profile", "action": "read"}),
            {"name": "VestaHome Assistant"},
        )
        self.assertEqual(
            len(
                self.review.request({"type": "vestahome/board_management", "action": "read"})[
                    "boards"
                ]
            ),
            1,
        )

    def test_full_board_editor_uses_real_journal_and_retains_native_metadata_without_publish(self):
        read = {"type": "vestahome/board_management", "action": "read"}
        before = self.review.request(read)
        row = before["boards"][0]
        native = {
            key: row[key]
            for key in ("entry_id", "name", "virtual", "device_id", "area_id", "polling")
        }
        edit = {
            "revision": before["revision"],
            "baseline": before["baseline"],
            "preferred_entry_id": row["entry_id"],
            "appearances": [{"entry_id": row["entry_id"], "appearance": "White"}],
            "native_before": [native],
            "native_after": [{**native, "name": "Synthetic Office", "area_id": "demo-office"}],
        }
        saved = self.review.request(
            {"type": "vestahome/board_management", "action": "save", "settings": json.dumps(edit)}
        )
        self.assertIsNone(saved["recovery"])
        self.assertEqual(saved["boards"][0]["name"], "Synthetic Office")
        self.assertEqual(saved["boards"][0]["area_id"], "demo-office")
        self.assertEqual(saved["boards"][0]["appearance"], "White")
        self.assertEqual(self.review.request(read), saved)
        current = self.review.request({"type": "vestahome/current", "entry_id": "demo-living"})
        self.assertEqual(current["simulated_sends"], 0)

    def test_startup_setting_uses_the_board_save_journal_without_publication(self):
        read = {"type": "vestahome/board_management", "action": "read"}
        before = self.review.request(read)
        saved = self.review.request(
            {
                "type": "vestahome/board_management",
                "action": "set_startup",
                "settings": json.dumps(
                    {
                        "revision": before["revision"],
                        "baseline": before["baseline"],
                        "preferred_entry_id": "demo-living",
                    }
                ),
            }
        )
        self.assertEqual(saved["boards"]["preferred_entry_id"], "demo-living")
        self.assertEqual(saved["boards"]["boards"], before["boards"])
        self.assertEqual(self.review.request(read | {"action": "read_workspace"}), saved)
        current = self.review.request({"type": "vestahome/current", "entry_id": "demo-living"})
        self.assertEqual(current["simulated_sends"], 0)

    def test_settings_category_commands_share_library_counts_and_receipts_without_publication(self):
        reference = self.mutate("add_category", name="Settings synthetic")["references"][0]
        self.mutate(
            "rename_category",
            identity=reference[0],
            revision=reference[1],
            name="Settings renamed",
        )
        page = self.call("categories", limit=64)
        self.assertIsNone(page["next_cursor"])
        category = next(row for row in page["entries"] if row["id"] == reference[0])
        self.assertEqual((category["name"], category["active_count"]), ("Settings renamed", "0"))
        identities = [row["id"] for row in page["entries"]]
        identities.remove(category["id"])
        identities.insert(0, category["id"])
        self.mutate("reorder_categories", identities=identities, generation=page["generation"])
        reordered = self.call("categories", limit=64)
        self.assertEqual(reordered["entries"][0]["id"], category["id"])
        self.assertEqual(reordered["entries"][-1]["id"], SAVED_CATEGORY_ID)
        current = self.call("get_category", identity=category["id"])
        self.mutate(
            "delete_category",
            identity=current["id"],
            revision=current["revision"],
            generation=reordered["generation"],
            disposition="keep",
        )
        self.assertNotIn(category["id"], [row["id"] for row in self.call("categories")["entries"]])
        observed = self.review.request({"type": "vestahome/current", "entry_id": "demo-living"})
        self.assertEqual(observed["simulated_sends"], 0)

    def test_direct_virtual_receipt_failure_rolls_back_current_and_history(self):
        from unittest.mock import patch
        from uuid import uuid4

        from custom_components.vestahome.publication_originals import VirtualOriginal

        operation = str(uuid4())
        current = {"type": "vestahome/current", "entry_id": "demo-living"}
        before = self.review.request(current)
        frame = json.loads(LogicalMessage.blank().to_json())
        frame["bits"][0][0] = "A" if before["current"]["bits"][0][0] != "A" else "B"
        command = current | {
            "type": "vestahome/send",
            "operation": operation,
            "message": json.dumps(frame),
        }
        with (
            patch.object(VirtualOriginal, "insert", side_effect=LibraryError("original_failed")),
            self.assertRaises(LibraryError),
        ):
            self.review.request(command)
        self.assertEqual(self.review.request(current)["current"], before["current"])
        self.assertIsNone(self.review.request(current | {"operation": operation})["state"])
        history = {"type": "vestahome/history", "payload": json.dumps({"op": "list"})}
        self.assertEqual(json.loads(self.review.request(history)["payload"])["entries"], [])

    def test_publish_retains_selected_transition_without_mutating_current_on_invalid_options(self):
        from uuid import uuid4

        command = {
            "type": "vestahome/send",
            "operation": str(uuid4()),
            "entry_id": "demo-living",
            "message": LogicalMessage.blank().to_json(),
            "strategy": "reverse-column",
            "step_size": 2,
            "step_interval_ms": 150,
        }
        self.review.request(command)
        current = {"type": "vestahome/current", "entry_id": "demo-living"}
        self.assertEqual(
            self.review.request(current | {"operation": command["operation"]})["state"], "published"
        )
        self.review.request(command)
        state = self.review.request(current)
        expected = {key: command[key] for key in ("strategy", "step_size", "step_interval_ms")}
        self.assertEqual(state["playground_transition"], expected)
        state["playground_transition"]["step_size"] = 999
        self.assertEqual(self.review.request(current)["playground_transition"], expected)
        from custom_components.vestahome.errors import InvalidTransition

        with self.assertRaises(InvalidTransition):
            self.review.request({**command, "strategy": "unknown"})
        self.assertEqual(self.review.request(current)["simulated_sends"], 1)
        self.review.request(
            {key: value for key, value in command.items() if key not in expected}
            | {"operation": str(uuid4())}
        )
        self.assertEqual(self.review.request(current)["playground_transition"], {})

    def test_standalone_schedule_and_current_survive_library_cutover(self):
        from datetime import UTC, datetime, timedelta
        from uuid import uuid4

        def schedule(**values):
            result = self.review.request(
                {"type": "vestahome/schedules", "payload": json.dumps(values)}
            )
            return json.loads(result["payload"])

        self.assertEqual(self.call("computer_status")["computers"], [])
        self.assertEqual(schedule(op="list")["state"], "uninitialized")
        state = schedule(op="initialize", confirm=True)
        bits = [["Blue"] * 22 for _ in range(6)]
        message = json.loads(LogicalMessage(bits).to_json())
        command = dict(
            op="create",
            id=str(uuid4()),
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation=state["generation"],
            definition=dict(
                target_id="demo-living",
                local=(datetime.now(UTC) + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M"),
                repeat="weekly",
                message=message,
                options={},
            ),
        )
        scheduled = schedule(**command)
        self.assertEqual(scheduled["entries"][0]["content_kind"], "board")
        self.assertEqual(schedule(**original_reference(command))["original_outcome"], "committed")
        row = schedule(
            op="get",
            store_id=state["store_id"],
            generation=scheduled["generation"],
            id=command["id"],
        )
        self.assertEqual(row["entry"]["message"], message)
        before = self.review.request({"type": "vestahome/current", "entry_id": "demo-living"})
        self.assertEqual(before["simulated_sends"], 0)
        self.review.request(
            {
                "type": "vestahome/send",
                "operation": "9237acfc-125d-4b21-96f6-2a7e65da5692",
                "entry_id": "demo-living",
                "message": json.dumps(message),
            }
        )
        after = self.review.request({"type": "vestahome/current", "entry_id": "demo-living"})
        self.assertEqual(after["simulated_sends"], 1)
        self.assertEqual(after["current"], message)
        self.assertEqual(after["history_status"], "saved")
        self.assertEqual(schedule(op="list")["entries"], scheduled["entries"])

    def test_templates_review_uses_production_wire_store_without_changing_boards(self):
        before = self.call("items", users_only=True)

        def request(**values):
            return json.loads(
                self.review.request({"type": "vestahome/templates", "payload": json.dumps(values)})[
                    "payload"
                ]
            )

        self.assertEqual(request(op="status")["state"], "uninitialized")
        state = request(op="initialize")
        request(
            op="hide",
            request_id="00000000-0000-4000-8000-000000000123",
            store_id=state["store_id"],
            generation=state["generation"],
            identities=["warm-welcome"],
        )
        self.assertTrue(request(op="status")["entries"][0]["hidden"])
        self.assertEqual(self.call("items", users_only=True), before)

    def call(self, op, **values):
        envelope = self.review.request(
            {
                "type": "vestahome/library",
                "action": "request",
                "payload": json.dumps({"version": 2, "op": op, **values}),
            }
        )
        return json.loads(envelope["payload"])["result"]

    def mutate(self, command, **values):
        policy = self.call("policy")
        exact = dict(
            command=command,
            arguments=values,
            collection=policy["collection"],
            generation=policy["generation"],
        )
        prepared = self.call("prepare", **exact)
        commit = dict(token=prepared["token"], confirmed=prepared["confirmation_required"], **exact)
        result = self.call("execute", **commit)
        self.assertEqual(self.call("reconcile", token=prepared["token"]), result)
        self.assertEqual(self.call("execute", **commit), result)
        return result

    def create(self, name):
        result = self.mutate(
            "create",
            name=name,
            category_id=SAVED_CATEGORY_ID,
            message=json.loads(LogicalMessage.blank().to_json()),
        )
        return self.call("get", identity=result["references"][0][0])

    def test_exact_board_read_projects_last_saver_and_list_keeps_metadata_bounded(self):
        self.assertEqual(self.call("find_name", name="Synthetic author")["ids"], [])
        created = self.create("Synthetic author")
        self.assertEqual(created["last_saver"]["name"], "VestaHome Assistant")
        page = self.call("items", users_only=True, include_details=True)
        self.assertEqual(page["entries"][0]["id"], created["id"])
        self.assertNotIn("message", page["entries"][0])

    def test_shipped_catalog_and_user_projection_use_the_product_repository(self):
        self.assertEqual(
            self.review.request({"type": "vestahome/library", "action": "status"}),
            {
                "state": "ready",
                "error": None,
                "catalog": True,
                "connected": True,
                "shared_execution": False,
            },
        )
        categories = self.call("categories")
        self.assertGreater(int(categories["counts"]["active"]), 0)
        self.assertIsNone(self.call("find_original", name="Candle"))
        with self.assertRaisesRegex(LibraryError, "unsupported_connected_library"):
            self.review.request(
                dict(type="vestahome/library", action="request", payload='{"op":"page_items"}')
            )
        self.assertEqual(self.call("items", users_only=True, include_details=True)["entries"], [])
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            self.review.request({"type": "vestahome/send", "action": "status"})

    def test_saved_rows_edit_metadata_delete_and_restore_keep_identity_and_payload(self):
        item = self.create("Synthetic first")
        category = self.mutate("add_category", name="Synthetic category")["references"][0][0]
        timestamp = "2026-10-19T14:00:00Z"
        with patch.object(LibraryMutations, "_timestamp", return_value=timestamp):
            self.mutate(
                "edit",
                identity=item["id"],
                revision=item["revision"],
                name="Edited first",
                category_id=category,
            )
        saved = self.call("items", users_only=True, include_details=True)["entries"][0]
        self.assertEqual(
            (saved["id"], saved["name"], saved["category_name"]),
            (item["id"], "Edited first", "Synthetic category"),
        )
        self.assertEqual(saved["captured_utc"], timestamp)
        self.assertNotIn("message", saved)
        self.mutate("delete", identity=saved["id"], revision=saved["revision"])
        deleted = self.call("get", identity=item["id"])
        self.assertTrue(deleted["trashed"])
        self.mutate("restore", identity=deleted["id"], revision=deleted["revision"])
        restored = self.call("get", identity=item["id"])
        self.assertFalse(restored["trashed"])
        self.assertEqual(restored["captured_utc"], timestamp)
        self.assertEqual(restored["message"], item["message"])

    def test_bulk_selection_uses_actual_atomic_receipts_and_collision_rules(self):
        first, second = self.create("Synthetic one"), self.create("Synthetic two")
        page = self.call("items", users_only=True)
        identities = [first["id"], second["id"]]
        result = self.mutate(
            "delete_selected", identities=identities, generation=page["generation"]
        )
        self.assertEqual(result["affected"], 2)
        self.create("Synthetic one")
        deleted = self.call("items", trashed=True)
        self.mutate("restore_selected", identities=identities, generation=deleted["generation"])
        self.assertEqual(
            self.call("get", identity=first["id"])["name"], "Synthetic one (restored 1)"
        )
        self.assertEqual(self.call("get", identity=second["id"])["name"], "Synthetic two")

    def test_store_is_retained_between_requests_and_removed_on_server_close(self):
        with ReviewLibrary() as other:
            directory = Path(other._directory.name)
            self.assertTrue(directory.exists())
            self.assertTrue(other.authorizes(other.token))
            self.assertFalse(other.authorizes("wrong"))
            self.assertFalse(other.authorizes(None))
            self.assertNotEqual(self.review.token, other.token)
        self.assertFalse(directory.exists())
        with self.assertRaisesRegex(LibraryError, "library_closed"):
            other.request({"type": "vestahome/library", "action": "status"})

    def test_busy_worker_rejects_instead_of_queuing_and_reentry_cannot_replace_the_store(self):
        with self.assertRaisesRegex(LibraryError, "library_busy"):
            self.review.__enter__()
        self.review._slots.acquire()
        try:
            with self.assertRaisesRegex(LibraryError, "library_busy"):
                self.review.request(
                    {
                        "type": "vestahome/library",
                        "action": "request",
                        "payload": '{"op":"page_categories"}',
                    }
                )
        finally:
            self.review._slots.release()
        self.assertGreater(len(self.call("categories")["entries"]), 0)


class ReviewHttpAdmissionTests(unittest.TestCase):
    def handler(self, headers=None):
        handler = object.__new__(ReviewHandler)
        handler.path = "/__review/library"
        handler.headers = Message()
        for key, value in (
            headers
            or {
                "Host": "127.0.0.1:8765",
                "Origin": "http://127.0.0.1:8765",
                "X-VestaHome-Review": "test",
                "Content-Type": "application/json",
                "Content-Length": "2",
            }
        ).items():
            handler.headers[key] = value
        handler.server = SimpleNamespace(
            server_address=("127.0.0.1", 8765),
            review_library=SimpleNamespace(authorizes=lambda value: value == "test"),
        )
        handler.rfile = io.BytesIO(b"{}")
        handler.wfile = io.BytesIO()
        handler.send_error = lambda code: setattr(handler, "failure", code)
        return handler

    def test_foreign_origin_host_missing_capability_and_duplicate_host_fail_before_read(self):
        for field, value in (
            ("Origin", "https://evil.example"),
            ("Host", "homeassistant.local:8123"),
            ("X-VestaHome-Review", "wrong"),
        ):
            handler = self.handler()
            handler.headers.replace_header(field, value)
            handler.do_POST()
            self.assertEqual(handler.failure, 403)
            self.assertEqual(handler.rfile.tell(), 0)
        handler = self.handler()
        handler.headers["Host"] = "127.0.0.1:8765"
        self.assertFalse(handler.allowed_origin())

    def test_unbounded_ambiguous_and_chunked_bodies_are_refused(self):
        for length in ("-1", "0", "999999999", "bad"):
            handler = self.handler()
            handler.headers.replace_header("Content-Length", length)
            handler.do_POST()
            self.assertIn(handler.failure, (400, 413))
            self.assertEqual(handler.rfile.tell(), 0)
        handler = self.handler()
        handler.headers["Transfer-Encoding"] = "chunked"
        handler.do_POST()
        self.assertEqual(handler.failure, 403)
