"""Pure synthetic rotation parity; no HA, sockets, storage or publication."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from uuid import UUID, uuid4

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.connected_ownership import Ownership
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationError,
    RotationPosition,
    RotationTiming,
    RotationTransition,
    can_include_source,
)

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[1] / "contracts/spec/test-vectors/board-rotations-v1.json"
    ).read_text(encoding="utf-8")
)


def entry(board_id=None):
    return RotationEntry(uuid4(), board_id or uuid4(), LogicalMessage.blank())


class RotationTests(unittest.TestCase):
    def test_note_rotation_shares_slots_and_requires_product_scoped_decoding(self):
        source = uuid4()
        frame = NoteMessage.blank()
        entries = tuple(RotationEntry(uuid4(), source, frame) for _ in range(2))
        original = BoardRotation(entries)
        serialized = rotation_json.to_json(original)
        decoded = rotation_json.from_json(serialized, product="Note")
        self.assertEqual(decoded, original)
        self.assertEqual(decoded.position_at(5 * 600_000_000).entry_index, 1)
        self.assertEqual(decoded.without_board(source).product, "Note")
        with self.assertRaises(RotationError):
            rotation_json.from_json(serialized)
        with self.assertRaises(RotationError):
            BoardRotation((entries[0], entry(source)))

    def test_shared_source_eligibility_uses_identity_and_keeps_retained_codecs_readable(self):
        from custom_components.vestahome.domain.rotations import is_eligible_source

        for item in VECTORS["sourceEligibility"]:
            identity = UUID(item["identity"])
            self.assertEqual(is_eligible_source(identity), item["eligible"])
            if not identity.int:
                continue
            definition = BoardRotation((entry(identity), entry()))
            self.assertEqual(definition.can_admit, item["eligible"])
            self.assertEqual(rotation_json.from_json(rotation_json.to_json(definition)), definition)

    def test_shared_minimum_counts_occurrences_and_keeps_pruned_payloads_readable(self):
        sources = (uuid4(), uuid4())
        for item in VECTORS["operationAdmission"]:
            definition = BoardRotation(tuple(entry(sources[index]) for index in item["sources"]))
            self.assertEqual(definition.has_required_occurrences, item["allowed"])
            self.assertEqual(rotation_json.from_json(rotation_json.to_json(definition)), definition)

    def test_shared_source_admission_never_accepts_another_groups_private_board(self):
        for item in VECTORS["sourceAdmission"]:
            source = Ownership(
                item["owner"],
                "source-computer" if item["owner"] is not None else None,
                item["private"],
                "33333333-3333-4333-8333-333333333333",
            )
            with self.subTest(item=item):
                self.assertEqual(can_include_source(item["group"], source), item["allowed"])

    def test_shared_timing_and_defaults(self):
        self.assertEqual(RotationTiming(), RotationTiming(5, 20))
        for frequency, duration in VECTORS["validTiming"]:
            self.assertEqual(RotationTiming(frequency, duration).frequency_minutes, frequency)
        for frequency, duration in VECTORS["invalidTiming"]:
            with self.subTest(frequency=frequency, duration=duration):
                with self.assertRaises(RotationError):
                    RotationTiming(frequency, duration)

    def test_shared_slot_boundaries(self):
        for item in VECTORS["positions"]:
            rotation = BoardRotation(
                tuple(entry() for _ in range(item["count"])),
                RotationTiming(item["frequency"], item["duration"]),
            )
            expected = item["expected"]
            with self.subTest(item=item):
                self.assertEqual(
                    rotation.position_at(item["elapsedSeconds"] * 10_000_000),
                    None
                    if expected is None
                    else RotationPosition(expected[0], expected[1], expected[2] * 10_000_000),
                )

    def test_order_content_and_transition_are_immutable(self):
        transition = RotationTransition("row", 75, 2)
        rows = [["Orange"] * 22 for _ in range(6)]
        occurrence = RotationEntry(uuid4(), uuid4(), LogicalMessage(rows), transition)
        original = [occurrence]
        rotation = BoardRotation(original)
        original.clear()
        rows[0][0] = "Blue"
        self.assertEqual(rotation.entries, (occurrence,))
        self.assertEqual(occurrence.message.bits[0][0], "Orange")
        with self.assertRaises(FrozenInstanceError):
            occurrence.transition = None
        with self.assertRaises(FrozenInstanceError):
            transition.step_size = 3

    def test_source_deletion_removes_all_occurrences_and_preserves_remaining_identity(self):
        removed, kept = uuid4(), entry()
        rotation = BoardRotation((entry(removed), kept, entry(removed)), RotationTiming(2, 10))
        remaining = rotation.without_board(removed)
        self.assertEqual(remaining.entries, (kept,))
        self.assertIs(remaining.timing, rotation.timing)
        self.assertEqual(len(rotation.entries), 3)
        empty = remaining.without_board(kept.board_id)
        self.assertFalse(empty.has_content)
        self.assertIsNone(empty.position_at(0))

    def test_invalid_identity_elapsed_and_options_are_rejected(self):
        occurrence = entry()
        cases = (
            lambda: RotationEntry(UUID(int=0), uuid4(), LogicalMessage.blank()),
            lambda: RotationEntry(uuid4(), UUID(int=0), LogicalMessage.blank()),
            lambda: BoardRotation((occurrence, occurrence)),
            lambda: BoardRotation((None,)),
            lambda: BoardRotation(()).without_board(UUID(int=0)),
            lambda: BoardRotation(()).position_at(-1),
            lambda: BoardRotation(()).position_at(True),
            lambda: RotationTiming(True, 20),
            lambda: RotationTiming(5, 20.0),
            lambda: RotationTransition("unknown"),
            lambda: RotationTransition("row", -1),
            lambda: RotationTransition("row", step_size=0),
        )
        for operation in cases:
            with self.assertRaises(RotationError):
                operation()
