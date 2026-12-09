"""Run evidence and deletion cursor; no HA, sockets or production data."""

import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from custom_components.vestahome.domain import rotation_run_json
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import decode, encode
from custom_components.vestahome.domain.rotation_execution import (
    RunError,
    RunRecord,
    RunSlot,
    RunStatus,
    SlotOutcome,
    next_slot,
)
from custom_components.vestahome.domain.rotations import (
    TICKS_PER_MINUTE,
    BoardRotation,
    RotationEntry,
    RotationTiming,
)


class RotationExecutionTests(unittest.TestCase):
    def setUp(self):
        self.entries = tuple(
            RotationEntry(uuid4(), uuid4(), LogicalMessage.blank()) for _ in range(3)
        )
        self.run = RunRecord(
            uuid4(),
            uuid4(),
            "computer:synthetic",
            uuid4(),
            "Synthetic rotation",
            BoardRotation(self.entries, RotationTiming(5, 25)),
            datetime(2026, 10, 31, tzinfo=UTC),
        )

    def test_original_sequence_survives_deletion_and_overdue_slots_do_not_burst(self):
        first = RunSlot(
            1,
            self.entries[1].id,
            1,
            SlotOutcome.PUBLISHED,
            self.run.started_utc + timedelta(minutes=5),
        )
        run = replace(self.run, slots=(first,))
        available = {self.entries[0].board_id, self.entries[2].board_id}
        self.assertEqual(next_slot(run, 10 * TICKS_PER_MINUTE, available), (2, 2))
        self.assertEqual(next_slot(run, 20 * TICKS_PER_MINUTE, available), (4, 2))
        self.assertIsNone(next_slot(run, 25 * TICKS_PER_MINUTE, available))
        self.assertIsNone(next_slot(run, 5 * TICKS_PER_MINUTE, available))

    def test_claim_is_not_permission_to_replay_and_codec_retains_original_publisher(self):
        claim = RunSlot(0, self.entries[0].id, 0, SlotOutcome.CLAIMED, self.run.started_utc)
        run = replace(self.run, revision=1, slots=(claim,))
        self.assertIsNone(
            next_slot(run, 5 * TICKS_PER_MINUTE, {entry.board_id for entry in self.entries})
        )
        text = rotation_run_json.to_json(run)
        decoded = rotation_run_json.from_json(text)
        self.assertEqual(rotation_run_json.to_json(decoded), text)
        self.assertEqual(decoded.publisher, "computer:synthetic")
        self.assertEqual(decoded.slots, run.slots)
        self.assertEqual(decoded.definition.entries, run.definition.entries)
        self.assertNotIn("tags", json.loads(rotation_run_json.to_json(run)))

    def test_note_run_retains_the_typed_frame_and_never_replays_a_claim(self):
        entries = tuple(replace(entry, message=NoteMessage.blank()) for entry in self.entries)
        claim = RunSlot(0, entries[0].id, 0, SlotOutcome.CLAIMED, self.run.started_utc)
        run = replace(self.run, definition=BoardRotation(entries), revision=1, slots=(claim,))
        text = rotation_run_json.to_json(run)
        decoded = rotation_run_json.from_json(text)
        self.assertEqual(rotation_run_json.to_json(decoded), text)
        self.assertEqual(decoded.definition.product, "Note")
        self.assertEqual(decoded.definition.entries, entries)
        self.assertEqual(decoded.slots, (claim,))
        self.assertIsNone(
            next_slot(decoded, 5 * TICKS_PER_MINUTE, {entry.board_id for entry in entries})
        )

    def test_malformed_evidence_is_rejected_without_private_payload_in_the_error(self):
        value = json.loads(rotation_run_json.to_json(self.run))
        cases = [
            value | {"version": True},
            value | {"revision": -1},
            value | {"status": "ACTIVE"},
            value | {"tags": ["secret"]},
            value | {"publisher": "display name"},
        ]
        for candidate in cases:
            with self.subTest(fields=tuple(candidate)):
                with self.assertRaisesRegex(RunError, "^invalid_rotation_run$"):
                    rotation_run_json.from_json(json.dumps(candidate))
        self.assertIsNone(
            next_slot(
                replace(self.run, status=RunStatus.INTERRUPTED),
                0,
                {entry.board_id for entry in self.entries},
            )
        )

    def test_scheduled_rotation_preserves_the_persisted_product_and_definition_order(self):
        for message, product, version in (
            (LogicalMessage.blank(), "Flagship", 1),
            (NoteMessage.blank(), "Note", 2),
        ):
            with self.subTest(product=product):
                entries = tuple(replace(entry, message=message) for entry in self.entries)
                rotation = BoardRotation(entries)
                stored = encode(rotation)
                self.assertEqual(list(stored), ["version", "kind", "definition"])
                definition = stored["definition"]
                self.assertEqual(definition.get("product"), None if version == 1 else "Note")
                self.assertEqual(definition["version"], version)
                self.assertEqual(
                    [row["id"] for row in definition["entries"]], [str(e.id) for e in entries]
                )
                self.assertEqual(decode(stored), rotation)
                self.assertEqual(encode(decode(stored)), stored)
