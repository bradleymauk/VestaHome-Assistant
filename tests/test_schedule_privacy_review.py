"""Exact, read-only source review through the paired carrier and disposable SQL stores."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from functools import partial
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome import library_tag_queries, rotation_records
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.library_records import LibraryRecords
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from tests import role_fixture
from tests import test_connected_scheduling as fixture
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import definition, request
from tests.test_shared_settings import BOARD


class SchedulePrivacyReviewTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = fixture.ConnectedScheduleTests.worker
    asyncSetUp = fixture.ConnectedScheduleTests.asyncSetUp
    send = fixture.ConnectedScheduleTests.send
    use_physical_note = fixture.ConnectedScheduleTests.use_physical_note
    update_targets = fixture.ConnectedScheduleTests.update_targets

    async def review(self, identity, expected, kind="board", product="Flagship", actor="alice"):
        policy = await self.send(actor, "policy")
        fields = dict(product=product, source_kind=kind, source_id=identity)
        with (
            patch.object(
                ConnectedLibraryRepository, "_query_board_page", side_effect=AssertionError
            ),
            patch.object(LibraryRecords, "item", side_effect=AssertionError),
            patch.object(library_tag_queries, "download_metadata", side_effect=AssertionError),
            patch.object(rotation_records, "read", side_effect=AssertionError),
            patch.object(self.store, "snapshot", side_effect=AssertionError),
            patch.object(self.store, "read_snapshot", side_effect=AssertionError),
        ):
            result = await self.send(actor, "schedule_privacy_review", **fields)
        self.assertEqual(
            result,
            fields
            | dict(
                collection=policy["collection"],
                policy_revision=policy["policy_revision"],
                affected=expected,
            ),
        )

    def mutate(self, product, command, arguments):
        fields = dict(command=command, arguments=arguments, generation=self.generation())
        if product == "Note":
            fields["product"] = product
        token = self.request("alice", "prepare", **fields)["token"]
        receipt = self.request("alice", "execute", **fields, token=token, confirmed=False)
        scope = {"product": "Note"} if product == "Note" else {}
        self.assertEqual(receipt, self.request("alice", "reconcile", token=token, **scope))

    async def tighten(self, item, product="Flagship"):
        args = self.item_arguments(item) | {"private": True}
        await self.worker(partial(self.mutate, product, "set_privacy", args))

    async def test_saved_rotation_and_member_match_their_own_product_after_original_read(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            if product == "Note":
                await self.use_physical_note()
            board = await self.worker(partial(self.create_product_board, "alice", product, product))
            message = encode(
                BoardRotation(
                    tuple(RotationEntry(uuid4(), UUID(board["id"]), frame) for _ in range(2)),
                    product=product,
                )
            )
            source = str(uuid4())
            arguments = dict(
                identity=source,
                revision="0",
                category_id=ROOT_ID,
                name=product,
                definition=message["definition"],
            )
            await self.worker(partial(self.mutate, product, "rotation_save", arguments))
            scheduled = definition(
                target=BOARD, local=f"2026-10-19T12:0{1 if product == 'Note' else 2}"
            )
            scheduled["message"] = message
            identity = str(uuid4())
            await self.send(
                "alice",
                "schedule_rotation_change",
                change=request(
                    await self.send("alice", "schedules"), id=identity, definition=scheduled
                ),
                confirmed=False,
                private=False,
                saved_rotation=dict(identity=source, revision="1"),
            )
            await self.review(source, [], "rotation", product)
            arguments.update(private=True, revision="1")
            await self.worker(partial(self.mutate, product, "rotation_save", arguments))
            await self.tighten(board, product)
            before = await self.worker(self.store.snapshot)
            await self.review(source, [identity], "rotation", product)
            await self.review(board["id"], [identity], product=product)
            await self.review(
                source, [], "rotation", "Note" if product == "Flagship" else "Flagship"
            )
            await self.review(source, [], "rotation", product, "admin")
            await self.review(board["id"], [], product=product, actor="bob")
            self.assertEqual(before, await self.worker(self.store.snapshot))
            self.assertFalse(any(row["ownership"]["private"] for row in before["entries"]))
        self.assertEqual(self.sends, [])

    async def test_only_exact_own_pending_public_board_counts_and_deletion_stops_review(self):
        board = await self.worker(self.create)
        other = await self.worker(partial(self.create, "alice", "Identical frame"))
        matches = sorted([str(uuid4()), str(uuid4())])
        for minute, actor, private, source in (
            (1, "bob", False, board),
            (2, "alice", True, board),
            (3, "alice", False, other),
            (4, "alice", False, other),
        ):
            page = await self.send(actor, "schedules")
            fields = definition(target=BOARD, local=f"2026-10-19T12:0{minute}")
            identity = matches[4 - minute] if source is other else str(uuid4())
            await self.send(
                actor,
                "schedule_change",
                change=request(page, id=identity, definition=fields),
                private=private,
                confirmed=False,
                source_id=source["id"],
            )
        await self.tighten(board)
        await self.tighten(other)
        await self.review(board["id"], [])
        await self.review(board["id"], [], actor="bob")
        await self.review(other["id"], matches)
        await self.review(other["id"], [], product="Note")
        await self.review(other["id"], [], kind="rotation")
        peer = await self.send("admin", "schedules", snapshot_tag=None)
        self.assertEqual(sum(row["redacted"] for row in peer["entries"]), 1)
        for row in peer["entries"]:
            detail = await self.send(
                "admin", "schedule_get", generation=peer["generation"], id=row["id"]
            )
            self.assertEqual(row["redacted"], detail["entry"]["redacted"])
            for hidden in ("saved_board_id", board["id"], other["id"]):
                self.assertNotIn(hidden, json.dumps([row, detail]))

        def delete():
            item = self.request("alice", "get", identity=other["id"])
            self.execute("alice", "delete", self.item_arguments(item))

        await self.worker(delete)
        await self.review(other["id"], [])
        await self.review(str(uuid4()), [])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.review(other["id"], [], actor="controller")
        with self.assertRaises(LibraryError):
            await self.review(board["id"], [], kind="other")

    async def test_library_without_schedule_store_returns_an_authorized_empty_review(self):
        board = await self.worker(self.create)
        await self.tighten(board)
        with patch.object(self.library.service, "_schedules", None):
            await self.review(board["id"], [])
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.review(board["id"], [], actor="controller")

    async def test_linked_peer_has_exact_group_matches_only_until_revocation(self):
        board = await self.worker(self.create)
        identity = str(uuid4())
        for minute, actor, occurrence in ((1, "alice", identity), (2, "admin", str(uuid4()))):
            page = await self.send(actor, "schedules")
            fields = definition(target=BOARD, local=f"2026-10-19T12:0{minute}")
            await self.send(
                actor,
                "schedule_change",
                change=request(page, id=occurrence, definition=fields),
                private=False,
                confirmed=False,
                source_id=board["id"],
            )
        await self.tighten(board)
        await self.review(board["id"], [], actor="bob")
        link = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=link, confirmed=True
        )
        await self.review(board["id"], [identity], actor="bob")
        read = self.store.read_privacy_candidates

        def revoke(*args):
            result = read(*args)
            role_fixture.set_approval(
                self.roles, self.roles.read()["revision"], "bob", False, before_commit=live
            )
            return result

        with (
            patch.object(self.store, "read_privacy_candidates", revoke),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.review(board["id"], [], actor="bob")

    async def test_virtual_note_board_uses_the_same_verified_identity(self):
        history = await self.worker(lambda: self.store.history.repository)
        adapter = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        self.library.note_playground = NotePlayground(adapter)
        board = await self.worker(partial(self.create_product_board, "alice", "Note", "Note"))
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        due = (datetime.now(UTC) + timedelta(days=1)).replace(hour=12, minute=0)
        fields = definition(target=target, local=due.strftime("%Y-%m-%dT%H:%M"))
        fields["message"] = NoteMessage.blank().to_data()
        identity = str(uuid4())
        await self.send(
            "alice",
            "schedule_change",
            product="Note",
            change=request(dict(store_id=target, generation=0), id=identity, definition=fields),
            source_id=board["id"],
            private=False,
            confirmed=False,
        )
        await self.tighten(board, "Note")
        peer = await self.send("bob", "schedules", product="Note")
        self.assertNotIn(board["id"], json.dumps(peer))
        self.assertNotIn("saved_board_id", json.dumps(peer))
        with patch.object(self.library, "connected_schedules", None):
            await self.review(board["id"], [identity], product="Note")
            await self.review(board["id"], [])

    async def test_physical_note_remains_reviewable_while_paused_but_not_after_cancel(self):
        await self.use_physical_note()
        board = await self.worker(partial(self.create_product_board, "alice", "Note", "Note"))
        fields = definition(target=BOARD)
        fields["message"] = encode(NoteMessage.blank())
        identity = str(uuid4())
        page = await self.send(
            "alice",
            "schedule_change",
            change=request(self.snapshot, id=identity, definition=fields),
            source_id=board["id"],
            private=False,
            confirmed=False,
        )
        self.assertNotIn("saved_board_id", page["entries"][0])
        await self.tighten(board, "Note")
        await self.review(board["id"], [identity], product="Note")
        await self.worker(partial(self.store.pause_targets, {BOARD}, authorize=lambda *_: None))
        await self.review(board["id"], [identity], product="Note")
        current = await self.send("alice", "schedules")
        await self.send(
            "alice",
            "schedule_change",
            change=request(current, "delete", id=identity, confirm=True),
            private=False,
            confirmed=True,
        )
        await self.review(board["id"], [], product="Note")
