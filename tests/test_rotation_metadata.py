"""Playback-only and saved-metadata codecs, logical snapshots and malformed input."""

import json
import unittest
from dataclasses import replace
from uuid import uuid4

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTiming,
    RotationTransition,
)
from custom_components.vestahome.domain.saved_rotation import SavedRotation, SavedRotationError


def saved():
    board = uuid4()
    definition = BoardRotation(
        (
            RotationEntry(uuid4(), board, LogicalMessage.blank(), RotationTransition("row", 75, 2)),
            RotationEntry(uuid4(), board, LogicalMessage.blank()),
        ),
        RotationTiming(2, 10),
    )
    return SavedRotation(
        str(uuid4()),
        "Synthetic rotation",
        definition,
        tags=HashtagSet(["Independent", "Straße"]),
        private=True,
        created_utc="2026-10-31T12:00:00.1234567+00:00",
    )


class RotationMetadataTests(unittest.TestCase):
    def test_independent_tags_and_metadata_roundtrip_without_entering_playback(self):
        value = saved()
        self.assertEqual(SavedRotation.from_json(value.to_json()), value)
        playback = rotation_json.to_json(value.definition)
        self.assertNotIn("Independent", playback)
        self.assertNotIn("tags", playback)
        self.assertEqual(rotation_json.from_json(playback), value.definition)
        self.assertNotIn(value.name, repr(value))
        self.assertEqual(value.definition.entries[0].board_id, value.definition.entries[1].board_id)
        self.assertNotEqual(value.definition.entries[0].id, value.definition.entries[1].id)

    def test_source_removal_keeps_tags_and_private_floor_and_can_represent_empty(self):
        value = saved()
        removed = replace(
            value,
            definition=value.definition.without_board(value.definition.entries[0].board_id),
            revision=1,
        )
        self.assertFalse(removed.has_content)
        self.assertTrue(removed.private)
        self.assertEqual(removed.tags, value.tags)
        self.assertEqual(SavedRotation.from_json(removed.to_json()), removed)

    def test_duplicate_future_fields_identity_types_and_bounds_are_rejected(self):
        text = saved().to_json()
        invalid = [
            text.replace('"version":1', '"version":1,"version":1', 1),
            text.replace('"version":1', '"version":2', 1),
            text[:-1] + ',"unknown":1}',
        ]
        data = json.loads(text)
        for field, value in (
            ("isDeleted", True),
            ("isDeleted", 1),
            ("deletedUtc", "2026-10-31T12:00:00Z"),
            ("id", "00000000-0000-0000-0000-000000000000"),
            ("revision", True),
            ("revision", -1),
            ("createdUtc", "2026-10-31T12:00:00"),
            ("name", " x "),
            ("tags", ["a", "b", "c", "d", "e", "f"]),
        ):
            invalid.append(json.dumps(data | {field: value}))
        for value in invalid:
            with (
                self.subTest(value=value[:30]),
                self.assertRaisesRegex(SavedRotationError, "invalid_saved_rotation"),
            ):
                SavedRotation.from_json(value)

    def test_playback_codec_requires_complete_entries_and_valid_transition(self):
        data = rotation_json.to_data(saved().definition)
        for field, value in (("frequency_minutes", 7), ("version", True), ("entries", None)):
            with self.assertRaises(ValueError):
                rotation_json.from_json(json.dumps(data | {field: value}))
        data["entries"][0]["transition"]["strategy"] = "invented"
        with self.assertRaises(ValueError):
            rotation_json.from_json(json.dumps(data))
