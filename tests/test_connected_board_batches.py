"""Bounded board-detail pages on disposable role-bound SQLite stores."""

import base64
import json
import unittest
from unittest.mock import patch

from custom_components.vestahome.connected_board_detail_page import encode_palette
from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.connected_library_wire import MAX_BYTES, dispatch
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.gateway_approvals import ApprovalError
from tests import role_fixture
from tests.test_connected_library import ConnectedLibraryFixture, Fence, live


class ConnectedBoardBatchTests(ConnectedLibraryFixture, unittest.TestCase):
    def seed_details(self, *, worst=False, deleted=False):
        def profile(value):
            group = value["computers"]["alice"]["group"]
            value.setdefault("customizations", {})[group] = dict(
                name="界" * 100 if worst else "Codex", accent="#3B82F6", preview="Simple"
            )

        self.roles.change(self.roles.read()["revision"], profile, live)
        access = self.authority.capture(self.actors["alice"])
        longest = max(LOGICAL_VALUES, key=len)
        message = LogicalMessage(tuple(tuple(longest for _ in range(22)) for _ in range(6)))

        def populate(catalog):
            commands = ConnectedCommands(
                catalog, access, new_id=self.repository.new_id, now=self.repository.now
            )
            identities = []
            for index in range(64):
                arguments = dict(
                    name=("界" * 78 if worst else "Batch ") + f"{index:02d}",
                    category_id=SAVED_CATEGORY_ID,
                    message=message if worst else LogicalMessage.blank(),
                    private=index % 2 == 0,
                )
                commands.admit("create", arguments)
                board = commands.execute("create", arguments)
                identities.append(board.id)
                if deleted:
                    arguments = dict(identity=board.id, revision=board.revision)
                    commands.admit("delete", arguments)
                    commands.execute("delete", arguments)
            return identities

        return self.repository._transaction(populate, write=True, before_commit=live, access=access)

    def raw_details(self, identities, generation=None, **options):
        payload = json.dumps(
            dict(
                version=2,
                op="get_boards",
                identities=identities,
                generation=generation or self.generation(),
                **options,
            )
        )
        return dispatch(self.repository, self.authority, self.actors["alice"], payload, Fence())

    def test_sixty_four_small_details_fit_one_authorized_response(self):
        identities = self.seed_details()
        before = self.repository.database._path.read_bytes()
        result = json.loads(self.raw_details(identities))["result"]
        self.assertEqual([row["id"] for row in result["entries"]], identities)
        self.assertEqual(result["remaining_ids"], [])
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        self.assertEqual({row["author"] for row in result["entries"]}, {"Codex"})

    def test_run_details_fit_the_utf8_budget_and_keep_the_verified_suffix(self):
        identities = self.seed_details(worst=True)
        generation = self.generation()
        before = self.repository.database._path.read_bytes()
        options = {"frame_format": "palette-runs-v1"}
        raw = self.raw_details(identities, generation, **options)
        old = self.raw_details(identities, generation, frame_format="palette-v1")
        self.assertIn("界", raw)
        self.assertLess(len(raw.encode("utf-8")), len(old.encode("utf-8")) * 0.75)
        result = json.loads(raw)["result"]
        self.assertEqual([row["id"] for row in result["entries"]], identities)
        self.assertEqual(result["remaining_ids"], [])
        for entry in result["entries"]:
            message = entry["message"]
            self.assertEqual(message["format"], "palette-runs-v1")
            self.assertEqual(message["palette"], [max(LOGICAL_VALUES, key=len)])
            self.assertEqual(base64.b64decode(message["runs"]), bytes((132, 0)))

        budget = 32 * 1024
        with patch("custom_components.vestahome.connected_library_wire.MAX_BYTES", budget):
            raw = self.raw_details(identities, generation, **options)
        page = json.loads(raw)["result"]
        self.assertEqual(page["generation"], generation)
        self.assertLessEqual(len(raw.encode("utf-8")), budget)
        self.assertTrue(page["entries"])
        self.assertTrue(page["remaining_ids"])
        self.assertEqual(page["remaining_ids"], identities[len(page["entries"]) :])
        entries = result["entries"][: len(page["entries"]) + 1]
        extended = dict(
            generation=generation, entries=entries, remaining_ids=identities[len(entries) :]
        )
        self.assertGreater(
            len(
                json.dumps(
                    dict(version=2, result=extended), ensure_ascii=False, separators=(",", ":")
                ).encode("utf-8")
            ),
            budget,
        )
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_compact_details_keep_literal_cells_when_runs_would_expand_them(self):
        for rows, columns in ((6, 22), (3, 15)):
            with self.subTest(rows=rows, columns=columns):
                message = {"bits": [["Blank", "A"] * (columns // 2) + ["A"] * (columns % 2)] * rows}
                self.assertEqual(encode_palette(message, allow_runs=True), encode_palette(message))

    def test_worst_case_saved_details_stay_inside_the_carrier_budget(self):
        self.verify_worst_case_details(False)

    def test_worst_case_deleted_details_stay_inside_the_carrier_budget(self):
        self.verify_worst_case_details(True)

    def verify_worst_case_details(self, deleted):
        identities = self.seed_details(worst=True, deleted=deleted)
        generation = self.generation()
        before = self.repository.database._path.read_bytes()
        pending, seen, pages = identities, [], 0
        while pending:
            raw = self.raw_details(pending, generation)
            self.assertLessEqual(len(raw), MAX_BYTES)
            page = json.loads(raw)["result"]
            entries = page["entries"]
            self.assertGreater(len(entries), 0)
            self.assertEqual(page["generation"], generation)
            self.assertEqual(page["remaining_ids"], pending[len(entries) :])
            self.assertTrue(all(row["trashed"] == deleted for row in entries))
            self.assertTrue(all(row["author"] == "界" * 100 for row in entries))
            if page["remaining_ids"]:
                next_item = self.request(
                    "alice", "get", identity=page["remaining_ids"][0], presentation=True
                )
                extended = dict(
                    generation=generation,
                    entries=entries + [next_item],
                    remaining_ids=page["remaining_ids"][1:],
                )
                self.assertGreater(
                    len(
                        json.dumps(
                            dict(version=2, result=extended),
                            ensure_ascii=True,
                            separators=(",", ":"),
                        )
                    ),
                    MAX_BYTES,
                    "Every continued reply must use the largest fitting prefix.",
                )
            seen.extend(row["id"] for row in entries)
            pending = page["remaining_ids"]
            pages += 1
        self.assertEqual(seen, identities)
        self.assertGreater(pages, 1, "This fixture must exercise the response byte budget.")
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_continuation_rejects_changed_generation_and_late_denial_before_prefix_delivery(self):
        identities = self.seed_details(worst=True)
        generation = self.generation()
        page = json.loads(self.raw_details(identities, generation))["result"]
        remaining = page["remaining_ids"]
        self.assertGreater(len(remaining), 0)
        self.create(name="Advance the generation")
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.raw_details(remaining, generation)
        foreign = self.create("bob", "Late foreign private", True)
        with self.assertRaises(LibraryError):
            self.raw_details(identities[:63] + [foreign["id"]])

    def test_continuation_rechecks_revoked_authority(self):
        identities = self.seed_details(worst=True)
        page = json.loads(self.raw_details(identities))["result"]
        revision = self.roles.read()["revision"]
        role_fixture.set_approval(self.roles, revision, "alice", False, before_commit=live)
        with self.assertRaises((LibraryError, ApprovalError)):
            self.raw_details(page["remaining_ids"], page["generation"])

    def test_batch_rejects_invalid_identity_sets_stale_generation_and_foreign_private(self):
        identities = self.seed_details()
        for invalid in ([], identities + [identities[0]], [identities[0]] * 2, [None]):
            with self.subTest(count=len(invalid)), self.assertRaises(LibraryError):
                self.raw_details(invalid)
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.raw_details(identities, "0")
        foreign = self.create("bob", "Foreign private", True)
        with self.assertRaises(LibraryError):
            self.raw_details(identities[:63] + [foreign["id"]])
        with (
            patch("custom_components.vestahome.connected_library_wire.MAX_BYTES", 128),
            self.assertRaisesRegex(LibraryError, "operation_too_large"),
        ):
            self.raw_details(identities[:1])
