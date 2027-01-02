"""Exercise negotiated deltas through the real authorized Library dispatcher."""

import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_library_delta
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture, live


class ConnectedLibraryDeltaTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_peer_retains_unlinked_saved_edit(self):
        board = self.create("bob")
        base = self.generation()
        self.execute(
            "bob",
            "edit",
            self.item_arguments(board) | {"name": "Peer edited", "category_id": SAVED_CATEGORY_ID},
        )
        delta = self.peer_read(base)
        self.assertEqual(delta["entries"][0]["name"], "Peer edited")
        self.assertEqual(delta["entries"][0]["revision"], "2")

    def test_edit_receipts_project_metadata_without_a_board_frame(self):
        board = self.create(name="Receipt metadata")
        edited_board = connected_library_delta._edited_board

        def metadata_only(*args):
            with patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")):
                return edited_board(*args)

        for command, change in (
            ("rename", {"name": "Receipt renamed"}),
            ("edit", {"name": "Receipt edited", "category_id": SAVED_CATEGORY_ID}),
            ("set_tags", {"tags": ["Updated"]}),
        ):
            with (
                self.subTest(command=command),
                patch.object(connected_library_delta, "_edited_board", side_effect=metadata_only),
            ):
                result, request = self.delta(command, self.item_arguments(board) | change)
                (entry,) = result["delta"]["entries"]
                self.assertTrue(entry["frame_unchanged"])
                self.assertNotIn("message", entry)
                self.assertEqual(
                    self.request("alice", "reconcile", token=request["token"]),
                    {key: value for key, value in result.items() if key != "delta"},
                )
                updated = self.request("alice", "get", identity=board["id"])
                self.assertEqual(updated["message"], board["message"])
                self.assertEqual(updated["revision"], entry["revision"])
                board = updated
        self.assertEqual(board["tags"], ["Updated"])

    def test_linked_rename_and_edit_keep_full_refresh_for_restored_original(self):
        for command in ("rename", "edit"):
            with self.subTest(command=command):
                review = self.request("owner", "review_original", identity=CANDLE)
                result = self.execute(
                    "owner",
                    "replace_original",
                    {"review": review, "message": self.message},
                    confirmed=True,
                )
                board = self.request("owner", "get", identity=result["references"][0][0])
                base = self.generation()
                arguments = self.item_arguments(board) | {"name": "Detached " + command}
                if command == "edit":
                    arguments["category_id"] = SAVED_CATEGORY_ID
                outcome, _request = self.delta(command, arguments, actor="admin", confirmed=True)
                self.assertNotIn("delta", outcome)
                self.assertIsNone(self.peer_read(base, actor="owner"))
                self.assertFalse(self.request("owner", "get", identity=CANDLE)["hidden"])

    def test_failed_linked_edit_does_not_unhide_the_original_or_write_a_receipt(self):
        review = self.request("owner", "review_original", identity=CANDLE)
        result = self.execute(
            "owner", "replace_original", {"review": review, "message": self.message}, confirmed=True
        )
        board = self.request("admin", "get", identity=result["references"][0][0])
        arguments = self.item_arguments(board) | {
            "name": "Detached",
            "category_id": SAVED_CATEGORY_ID,
        }
        prepared, generation = self.prepare("admin", "edit", arguments)
        token = prepared["token"]
        request = dict(
            command="edit",
            arguments=arguments,
            generation=generation,
            token=token,
            confirmed=prepared["confirmation_required"],
        )
        path = self.repository.database._path
        before = path.read_bytes()
        with (
            patch.object(
                LibraryRecords, "write_item_metadata", side_effect=LibraryError("synthetic")
            ),
            self.assertRaisesRegex(LibraryError, "synthetic"),
        ):
            self.request("admin", "execute", **request)
        self.assertEqual(path.read_bytes(), before)
        self.assertIsNone(self.request("admin", "reconcile", token=token))
        self.assertTrue(self.request("owner", "get", identity=CANDLE)["hidden"])
        self.assertEqual(self.request("admin", "get", identity=board["id"]), board)
        committed = self.request("admin", "execute", **request)
        self.assertEqual(self.request("admin", "reconcile", token=token), committed)
        self.assertFalse(self.request("owner", "get", identity=CANDLE)["hidden"])

    def test_peer_retains_ordinary_rename_and_tags_with_exact_receipts(self):
        board = self.create("bob")
        base = self.generation()
        self.execute("bob", "rename", self.item_arguments(board) | {"name": "Peer renamed"})
        current = self.request("bob", "get", identity=board["id"])
        self.execute("bob", "set_tags", self.item_arguments(current) | {"tags": ["Sample"]})
        delta = self.peer_read(base)
        self.assertEqual(len(delta["entries"]), 1)
        self.assertEqual(delta["entries"][0]["name"], "Peer renamed")
        self.assertEqual(delta["entries"][0]["tags"], ["Sample"])
        self.assertEqual(delta["entries"][0]["revision"], "3")
        self.assertEqual(delta["generation"], self.generation())

    def test_compact_flagship_renames_return_only_authorized_board_metadata(self):
        public = self.create("bob", "Flagship peer original")
        private = self.create("bob", "Flagship private original", private=True)
        base = self.generation()
        for board, name in ((public, "Flagship peer rename"), (private, "Flagship private rename")):
            self.execute("bob", "rename", self.item_arguments(board) | {"name": name})
        policy = self.request("controller", "policy")
        self.assertEqual(policy["move_floors"]["board_renames"], base)
        delta = self.peer_read(base, compact=True)
        self.assertEqual(delta["entries"], [])
        self.assertEqual(
            delta["board_renames"],
            [
                dict(
                    id=public["id"],
                    revision="2",
                    category_id=SAVED_CATEGORY_ID,
                    trashed=False,
                    name="Flagship peer rename",
                )
            ],
        )
        self.assertNotIn(private["id"], str(delta))
        self.assertNotIn("message", str(delta))

    def test_peer_decline_diagnostics_are_bounded_and_debug_only(self):
        logger = "custom_components.vestahome.connected_library_delta"
        base = self.generation()
        board = self.create("bob", "Sensitive private name", True)
        with self.repository.peer_changes_lock:
            self.repository.peer_changes.clear()
        with self.assertLogs(logger, level="DEBUG") as captured:
            self.assertIsNone(self.peer_read(base))
        self.assertEqual(len(captured.records), 1)
        self.assertEqual(captured.records[0].levelname, "DEBUG")
        self.assertEqual(
            captured.records[0].getMessage(),
            "Library peer delta unavailable: reason=untracked_generation",
        )
        self.assertNotIn(board["id"], str(captured.output))
        self.assertNotIn("Sensitive", str(captured.output))
        with self.assertLogs(logger, level="DEBUG") as captured:
            self.assertIsNone(self.peer_read(self.generation()))
        self.assertIn("reason=generation_window", captured.output[0])

    def test_linked_board_pages_and_peer_edits_agree_without_decoding_frames(self):
        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                self._linked_board_edits(product)

    def _linked_board_edits(self, product):
        scope = {"product": product} if product == "Note" else {}
        public = self.create_product_board("bob", "Edited public Board", product)
        private = self.create_product_board("bob", "Edited private Board", product, private=True)
        page = dict(presentation=True, users_only=True, include_permissions=True, **scope)
        self.assertNotIn(private["id"], str(self.request("alice", "items", **page)))
        roles = self.roles.read()
        source = roles["computers"]["bob"]["group"]
        target = roles["computers"]["alice"]["group"]
        self.roles.change(
            roles["revision"], lambda document: document["aliases"].update({source: target}), live
        )
        base = self.generation()
        for board in (public, private):
            request = dict(
                command="set_tags",
                arguments=self.item_arguments(board) | {"tags": ["PeerEdit"]},
                generation=self.generation(),
                **scope,
            )
            token = self.request("bob", "prepare", **request)["token"]
            self.request("bob", "execute", token=token, confirmed=False, **request)
        current = self.request("alice", "get", identity=private["id"], **scope)
        self.assertEqual(current["ownership"], private["ownership"])
        self.assertEqual(current["ownership"]["creator_computer"], "bob")
        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")):
            rows = self.request("alice", "items", **page)["entries"]
            row = next(entry for entry in rows if entry["id"] == private["id"])
            self.assertTrue(row["can_set_tags"])
            if scope:
                self.assertTrue(row["private"])
                self.assertNotIn("ownership", row)
            else:
                self.assertEqual(row["ownership"], private["ownership"])
                self.assertNotIn("private", row)
            options = dict(compact=True, board_metadata=True, users_only=True, **scope)
            delta = self.peer_read(base, **options)
            peer = self.peer_read(base, actor="admin", **options)
        roles = self.roles.read()
        self.roles.change(roles["revision"], lambda doc: doc["aliases"].clear(), live)
        self.assertNotIn(private["id"], str(self.request("alice", "items", **page)))
        self.assertIsNotNone(delta)
        self.assertEqual(delta["entries"], [])
        self.assertEqual(
            {entry["id"] for entry in delta["board_edits"]}, {public["id"], private["id"]}
        )
        self.assertEqual(delta["active_counts"]["active"], "2")
        self.assertEqual(peer["active_counts"]["active"], "1")
        (edit,) = peer["board_edits"]
        self.assertEqual(
            (edit["id"], edit["revision"], edit["tags"]), (public["id"], "2", ["PeerEdit"])
        )
        self.assertNotIn("message", str(peer))
        self.assertNotIn(private["id"], str(peer))

    def peer_read(self, base, actor="alice", revision=None, *, compact=False, **options):
        policy = self.request(actor, "policy")
        return self.request(
            actor,
            "library_peer_delta",
            collection=policy["collection"],
            generation=policy["generation"],
            base_generation=base,
            policy_revision=policy["policy_revision"] if revision is None else revision,
            **({"compact_moves": True} if compact else {}),
            **options,
        )["delta"]

    def test_peer_catches_up_multiple_commits_without_disclosing_private_ids(self):
        base = self.generation()
        public = self.create("bob", "Peer public")
        private = self.create("bob", "Peer private", True)
        self.execute("bob", "overwrite", self.item_arguments(public) | {"message": self.message})
        delta = self.peer_read(base)
        self.assertEqual([entry["id"] for entry in delta["entries"]], [public["id"]])
        self.assertEqual(delta["entries"][0]["revision"], "2")
        self.assertNotIn(private["id"], str(delta))
        self.assertIsNone(self.peer_read(base, revision="0"))

    def test_peer_declines_untracked_generation_and_retired_history(self):
        base = self.generation()
        board = self.create("bob")
        self.assertIsNotNone(self.peer_read(base))
        with self.repository.peer_changes_lock:
            self.repository.peer_changes.clear()
        self.assertIsNone(self.peer_read(base))
        base = self.generation()
        self.execute("bob", "set_privacy", self.item_arguments(board) | {"private": True})
        self.create("bob", "Later public")
        self.assertIsNone(self.peer_read(base))

    def test_peer_projection_keeps_the_32_row_limit(self):
        base = self.generation()
        for index in range(33):
            self.create("bob", f"Window board {index}")
        self.assertIsNone(self.peer_read(base))
        delta = self.peer_read(str(int(base) + 1))
        self.assertEqual(len(delta["entries"]), 32)

    def test_peer_window_collapses_repeated_changes_and_remains_bounded(self):
        board = self.create("bob")
        base = self.generation()
        for index in range(129):
            current = self.request("bob", "get", identity=board["id"])
            self.execute(
                "bob", "rename", self.item_arguments(current) | {"name": f"Window edit {index}"}
            )
        self.assertIsNone(self.peer_read(base))
        delta = self.peer_read(str(int(base) + 1))
        self.assertEqual(len(delta["entries"]), 1)
        self.assertEqual(delta["entries"][0]["name"], "Window edit 128")
        self.assertEqual(delta["entries"][0]["revision"], "130")

    def delta(self, command, arguments, actor="alice", confirmed=False):
        prepared, generation = self.prepare(actor, command, arguments)
        request = dict(
            command=command,
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=confirmed,
            delta=1,
        )
        return self.request(actor, "execute", **request), request

    def test_saved_edit_projects_only_the_committed_board_and_recovers_the_original(self):
        board = self.create("bob", "Edited board")
        category = self.execute("admin", "add_category", {"name": "Destination"})["references"][0][
            0
        ]
        base = self.generation()
        with (
            patch.object(LibraryRecords, "item", side_effect=AssertionError("Board frame opened")),
            patch.object(
                LibraryRecords, "write_item", side_effect=AssertionError("Board frame written")
            ),
        ):
            result, request = self.delta(
                "edit",
                self.item_arguments(board) | {"name": "Renamed board", "category_id": category},
                actor="bob",
            )
        (entry,) = result["delta"]["entries"]
        self.assertEqual(result["delta"]["base_generation"], base)
        self.assertEqual([entry["id"], entry["revision"]], result["references"][0])
        self.assertEqual(entry["name"], "Renamed board")
        self.assertEqual(entry["category_id"], category)
        self.assertTrue(entry["frame_unchanged"])
        self.assertNotIn("message", entry)
        saved = self.request(
            "bob", "get", identity=board["id"], expected_revision=entry["revision"]
        )
        self.assertEqual(saved["message"], self.message)
        recovered = self.request("bob", "reconcile", token=request["token"])
        self.assertEqual(recovered, {key: value for key, value in result.items() if key != "delta"})
        self.assertEqual(self.generation(), result["generation"])

    def test_optional_projection_uses_live_authority_and_cannot_lose_the_receipt(self):
        read = self.roles.read_authority
        for denied in (False, True):
            arguments = dict(
                name=f"New {denied}", category_id=SAVED_CATEGORY_ID, message=self.message
            )
            prepared, generation = self.prepare("alice", "create", arguments)
            policy = self.request("alice", "policy")
            token = prepared["token"]

            def read_roles(denied=denied):
                # Fail the optional read after the committed receipt was verified.
                if denied and reads.call_count == 4:
                    raise LibraryError("connected_unauthorized")
                return read()

            with patch.object(self.roles, "read_authority", side_effect=read_roles) as reads:
                result = self.request(
                    "alice",
                    "execute",
                    command="create",
                    arguments=arguments,
                    generation=generation,
                    collection=policy["collection"],
                    token=token,
                    confirmed=False,
                    delta=1,
                )
            self.assertEqual(reads.call_count, 4 if denied else 5)
            self.assertEqual("delta" in result, not denied)
            result.pop("delta", None)
            with patch.object(self.repository, "execute", side_effect=AssertionError("resend")):
                self.assertEqual(self.request("alice", "reconcile", token=token), result)

    def test_create_and_overwrite_only_project_receipt_rows_in_page_order(self):
        self.create("bob", "Unrelated", True)
        saved, _ = self.delta(
            "create", dict(name="New board", category_id=SAVED_CATEGORY_ID, message=self.message)
        )
        (entry,) = saved["delta"]["entries"]
        self.assertEqual([entry["id"], entry["revision"]], saved["references"][0])
        self.assertEqual(entry["position"], 0)
        self.assertEqual(entry["message"], self.message)
        overwritten, request = self.delta(
            "overwrite", self.item_arguments(entry) | {"message": self.message}
        )
        active, archive = overwritten["delta"]["entries"]
        self.assertEqual(active["id"], entry["id"])
        self.assertTrue(archive["trashed"])
        for row in (active, archive):
            page = self.request("alice", "items", presentation=True, trashed=row["trashed"])
            self.assertEqual(page["entries"][row["position"]]["id"], row["id"])
        receipt = self.request("alice", "reconcile", token=request["token"])
        self.assertEqual(
            receipt, {key: value for key, value in overwritten.items() if key != "delta"}
        )
        self.create("alice", "Intervening write")
        self.assertEqual(self.request("alice", "execute", **request), receipt)

    def test_controller_moves_bundled_placement_with_a_verified_delta(self):
        page = self.request("controller", "items", presentation=True)
        original = next(
            row for row in page["entries"] if row["is_original"] and row["id"] != COLOR_FIELD
        )
        self.execute("controller", "add_category", {"name": "Bundled destination"})
        categories = self.request("controller", "categories")["entries"]
        target = next(row["id"] for row in categories if row["name"] == "Bundled destination")
        moved, request = self.delta(
            "move_original",
            dict(
                identity=original["id"],
                revision=original["revision"],
                generation=self.generation(),
                category_id=target,
            ),
            actor="controller",
        )
        (entry,) = moved["delta"]["entries"]
        self.assertEqual([entry["id"], entry["revision"]], moved["references"][0])
        self.assertEqual(entry["category_id"], target)
        self.assertTrue(entry["is_original"])
        self.assertEqual(entry["tags"], [])
        self.assertFalse(entry["hidden"] or entry["purged"])
        self.assertNotIn("message", entry)
        self.assertEqual(
            self.request("controller", "reconcile", token=request["token"]),
            {key: value for key, value in moved.items() if key != "delta"},
        )

    def test_move_and_category_reorder_send_no_board_messages(self):
        item = self.create()
        self.execute("admin", "add_category", {"name": "Second"})
        categories = self.request("admin", "categories")["entries"]
        target = next(row["id"] for row in categories if row["name"] == "Second")
        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Board frame opened")):
            moved, _ = self.delta("move", self.item_arguments(item) | {"category_id": target})
        (entry,) = moved["delta"]["entries"]
        self.assertEqual(entry["category_id"], target)
        self.assertTrue(entry["frame_unchanged"])
        self.assertEqual(entry["captured_utc"], item["captured_utc"])
        self.assertNotIn("message", entry)

        order = [row["id"] for row in categories if row["id"] not in {target, SAVED_CATEGORY_ID}]
        order = [target, *order, SAVED_CATEGORY_ID]
        reordered, _ = self.delta(
            "reorder_categories", {"identities": order, "generation": self.generation()}, "admin"
        )
        self.assertEqual(reordered["delta"]["category_order"], order)
        self.assertEqual(reordered["delta"]["entries"], [])

    def test_user_creates_category_with_only_its_verified_projection(self):
        command, arguments = "add_category", {"name": "Delta category"}
        prepared, generation = self.prepare("alice", command, arguments)
        request = dict(
            command=command,
            arguments=arguments,
            collection=self.request("alice", "policy")["collection"],
            generation=generation,
            token=prepared["token"],
            confirmed=False,
            delta=1,
        )
        database = self.repository.database
        with patch.object(database, "_connect", wraps=database._connect) as opened:
            result = self.request("alice", "execute", **request)
        opened.assert_called_once_with(readonly=False)
        delta = result["delta"]
        category = delta["category"]
        self.assertEqual(result["references"], [[category["id"], "1"]])
        self.assertEqual(delta["entries"], [])
        self.assertIsNone(delta["category_order"])
        self.assertEqual(category["name"], "Delta category")
        rows = self.request("alice", "categories")["entries"]
        self.assertEqual(rows[category["position"]]["id"], category["id"])
        self.assertEqual(rows[category["position"] + 1]["id"], SAVED_CATEGORY_ID)
        receipt = self.request("alice", "reconcile", token=request["token"])
        self.assertEqual(receipt, {key: value for key, value in result.items() if key != "delta"})
        peer = self.peer_read(delta["base_generation"], actor="bob")
        self.assertEqual(peer["categories"], [category])
        self.assertEqual(peer["entries"], [])
        self.assertEqual(peer["category_order"], [row["id"] for row in rows])
        self.assertEqual(self.request("alice", "execute", **request), result)
        self.create("alice", "Intervening write")
        self.assertEqual(self.request("alice", "execute", **request), receipt)

    def test_peer_archive_declines_projection_without_exposing_archive_content(self):
        item = self.create("bob")
        outcome, request = self.delta(
            "overwrite", self.item_arguments(item) | {"message": self.message}, "owner", True
        )
        self.assertNotIn("delta", outcome)
        self.assertEqual(self.request("owner", "reconcile", token=request["token"]), outcome)
