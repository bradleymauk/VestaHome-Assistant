"""Atomic opt-in adoption on real temporary SQLite; no sockets or HA instance."""

import json
import shutil
import subprocess
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.gateway_library_adoption_wire import (
    encode_response,
    read_request,
    read_response,
)
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_gateway_library_mutations import MutationTests


class AdoptionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    execute = MutationTests.execute
    mutate = MutationTests.mutate
    writer_session = MutationTests.writer_session

    async def asyncSetUp(self):
        await MutationTests.asyncSetUp(self)
        self.store = AdoptionReceiptStore(self.path.with_name(FILENAME))
        self.catalog_repository = await self.execute(lambda: self.repository.repository)
        await self.execute(lambda: self.store.initialize(self.request.stamp.collection))
        catalog = await self.execute(
            lambda: self.repository.repository._transaction(
                lambda records: records.connection.execute("SELECT * FROM catalog_state").fetchone()
            )
        )
        stamp = self.request.stamp
        self.category, self.board = str(uuid4()), str(uuid4())
        self.proposal = {
            "stamp": {
                "version": 1,
                "coordinator": stamp.coordinator,
                "history": stamp.history,
                "collection": stamp.collection,
                "generation": str(stamp.generation),
            },
            "catalog": {"id": catalog[1], "revision": str(catalog[2]), "sha256": catalog[3].hex()},
            "command": "adopt_saved_copies",
            "categories": [{"source": "0", "id": self.category, "name": "Adopted category"}],
            "boards": [
                {
                    "source": "0",
                    "id": self.board,
                    "name": "Adopted board",
                    "category": self.category,
                    "category_revision": None,
                    "captured": "2025-01-02T03:04:05.000000Z",
                    "message": json.loads(LogicalMessage.blank().to_json()),
                }
            ],
        }

    def envelope(self, phase, token=None):
        value = {
            "version": 1,
            "kind": "library-adoption",
            "request": str(uuid4()),
            "phase": phase,
            "proposal": self.proposal,
            "token": None,
        }
        if token:
            value["token"] = {
                "collection": token.collection_id,
                "sequence": str(token.sequence),
                "nonce": token.nonce,
            }
        result = read_request(json.dumps(value).encode())
        self.assertIsNotNone(result)
        return result

    async def phase(self, phase, token=None, *, writer=None):
        envelope = self.envelope(phase, token)
        result = await (writer or self.writer).perform_adoption(self.service, self.store, envelope)
        response = encode_response(envelope, result)
        self.assertIsNotNone(read_response(response, envelope))
        return result

    async def snapshot(self):
        return await self.execute(
            lambda: self.repository.repository._transaction(
                lambda catalog: tuple(
                    (
                        table,
                        tuple(catalog.connection.execute("SELECT * FROM " + table + " ORDER BY 1")),
                    )
                    for table in ("collection", "categories", "items", "catalog_overlays")
                )
            )
        )

    async def test_atomic_commit_preserves_existing_and_capture_and_original_receipt(self):
        before = await self.service.async_get(self.item_id)
        positions = (await self.snapshot())[1]
        token = await self.phase("prepare")
        self.assertIsNone(await self.phase("reconcile", token))
        result = await self.phase("execute", token)
        self.assertEqual(await self.service.async_get(self.item_id), before)
        after_positions = dict((row[0], row) for row in (await self.snapshot())[1][1])
        for row in positions[1]:
            actual = after_positions[row[0]]
            self.assertEqual(actual[:4], row[:4])
            self.assertEqual(actual[5:], row[5:])
            self.assertEqual(actual[4], row[4] + (1 if row[0] == SAVED_CATEGORY_ID else 0))
        adopted = await self.service.async_get(self.board)
        self.assertEqual(adopted.captured_utc, "2025-01-02T03:04:05Z")
        self.assertEqual(adopted.revision, 1)
        receipt = json.loads(result.payload)
        self.assertEqual(receipt["generation"], str(self.request.stamp.generation + 1))
        self.assertGreater(
            datetime.fromisoformat(receipt["committed"]), datetime(2025, 1, 2, tzinfo=UTC)
        )
        await self.mutate("rename", self.board, 1, "Later name")
        self.assertEqual(
            (await self.phase("reconcile", token, writer=self.writer_session())).payload,
            result.payload,
        )
        self.assertEqual((await self.phase("execute", token)).payload, result.payload)
        self.assertEqual((await self.service.async_get(self.board)).revision, 2)

    async def test_changed_original_proposal_is_rejected_without_any_creation(self):
        token = await self.phase("prepare")
        self.proposal["boards"][0]["name"] = "Synthetic original"
        before = await self.snapshot()
        with self.assertRaises(LibraryError):
            await self.phase("execute", token)
        self.assertEqual(await self.snapshot(), before)

    async def test_duplicate_is_rejected_before_reservation(self):
        self.proposal["boards"][0]["name"] = "Synthetic original"
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            await self.phase("prepare")

    async def test_before_commit_failure_rolls_back_content_and_receipt(self):
        token = await self.phase("prepare")
        before = await self.snapshot()
        with patch.object(self.catalog_repository, "_before_commit", side_effect=OSError()):
            with self.assertRaises(LibraryStorageError):
                await self.phase("execute", token)
        self.assertEqual(await self.snapshot(), before)
        await self.service.async_start()
        self.assertIsNone(await self.phase("reconcile", token))

    async def test_lost_reply_reopen_lookup_settles_without_executing(self):
        token = await self.phase("prepare")
        with patch.object(self.catalog_repository, "_after_commit", side_effect=OSError()):
            with self.assertRaises(LibraryStorageError):
                await self.phase("execute", token)
        await self.service.async_start()
        reopened = AdoptionReceiptStore(self.store.path)
        await self.execute(lambda: reopened.initialize(token.collection_id))
        self.store = reopened
        result = await self.phase("reconcile", token, writer=self.writer_session())
        self.assertEqual(
            json.loads(result.payload)["boards"], [{"id": self.board, "revision": "1"}]
        )
        self.assertEqual((await self.service.async_get(self.board)).revision, 1)

    async def test_receipt_capacity_preserves_pending_and_refuses_admission(self):
        token = await self.phase("prepare")
        with patch("custom_components.vestahome.library_adoption_receipts.MAX_OPERATIONS", 1):
            with self.assertRaisesRegex(LibraryError, "adoption_receipts_full"):
                await self.phase("prepare")
            self.assertIsNone(await self.phase("reconcile", token))
            self.assertIsNotNone(await self.phase("execute", token))

    async def test_scope_catalog_and_actor_changes_cannot_settle_original(self):
        token = await self.phase("prepare")
        self.proposal["catalog"]["sha256"] = "0" * 64
        with self.assertRaises(LibraryError):
            await self.phase("execute", token)
        with self.assertRaises(LibraryError):
            await self.phase("reconcile", token)

    async def test_original_actor_epoch_is_required_for_receipt_lookup(self):
        token = await self.phase("prepare")
        await self.phase("execute", token)
        self.pairings.unpair("client-a")
        self.pairings.approve(self.principal, "client-a", frozenset({"content"}), frozenset())
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            await self.phase("reconcile", token, writer=self.writer_session())

    async def test_old_library_restore_with_newer_receipts_fails_closed(self):
        backup = self.path.with_name("before.sqlite3")
        await self.execute(lambda: self.catalog_repository.backup(backup))
        token = await self.phase("prepare")
        await self.phase("execute", token)
        await self.execute(lambda: shutil.copyfile(backup, self.path))
        await self.execute(self.repository.validate_startup)
        with self.assertRaisesRegex(LibraryStorageError, "adoption_receipts_unavailable"):
            await self.phase("reconcile", token)

    async def test_precommit_authority_retirement_rolls_back_whole_selection(self):
        token = await self.phase("prepare")
        before = await self.snapshot()
        checks = 0

        def retire():
            nonlocal checks
            checks += 1
            if checks == 2:
                self.pairings.unpair("client-a")

        envelope = self.envelope("execute", token)
        with self.assertRaisesRegex(LibraryError, "gateway_unauthorized"):
            await self.writer.perform_adoption(
                self.service, self.store, envelope, check_current=retire
            )
        self.assertEqual(await self.snapshot(), before)

    async def test_append_preserves_source_order_and_existing_category_positions(self):
        self.proposal["categories"] = []
        boards = self.proposal["boards"]
        boards[0]["category"], boards[0]["category_revision"] = SAVED_CATEGORY_ID, "1"
        boards.append({**boards[0], "id": str(uuid4()), "source": "1", "name": "Second adopted"})
        before = await self.snapshot()
        token = await self.phase("prepare")
        await self.phase("execute", token)
        first, second = (
            await self.service.async_get(self.board),
            await self.service.async_get(boards[1]["id"]),
        )
        existing = await self.service.async_get(self.item_id)
        self.assertGreater(existing.order, first.order)
        self.assertGreater(first.order, second.order)
        self.assertEqual((await self.snapshot())[1], before[1])

    async def test_actual_process_exit_before_and_after_commit_preserves_atomic_outcome(self):
        for boundary, code in (("before", 71), ("after", 72)):
            with self.subTest(boundary=boundary):
                token = await self.phase("prepare")
                identity = self.identity
                value = {
                    "library": str(self.path),
                    "receipts": str(self.store.path),
                    "boundary": boundary,
                    "identity": [
                        identity.origin,
                        identity.coordinator,
                        identity.history,
                        identity.revision,
                    ],
                    "binding": self.writer._binding,
                    "request": json.loads(self.envelope("execute", token).encode()),
                }
                result = await self.execute(
                    lambda value=value: subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            "-B",
                            "-W",
                            "error",
                            str(Path(__file__).with_name("adoption_crash_peer.py")),
                        ],
                        input=json.dumps(value),
                        text=True,
                        capture_output=True,
                        timeout=25,
                        check=False,
                    )
                )
                self.assertEqual(result.returncode, code)
                await self.execute(self.repository.validate_startup)
                await self.execute(lambda token=token: self.store.initialize(token.collection_id))
                receipt = await self.phase("reconcile", token)
                self.assertEqual(receipt is None, boundary == "before")
                if boundary == "after":
                    self.assertEqual((await self.service.async_get(self.board)).revision, 1)
