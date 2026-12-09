"""Shared saved-metadata corpus exercises the independent Python codec."""

import json
import unittest
from pathlib import Path
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import (
    SavedRotation,
    SavedRotationDecoder,
    SavedRotationError,
)
from custom_components.vestahome.rotation_queries import parse


class SavedRotationContractTests(unittest.TestCase):
    def test_note_saved_definition_uses_the_same_product_scoped_envelope(self):
        entries = tuple(RotationEntry(uuid4(), uuid4(), NoteMessage.blank()) for _ in range(2))
        saved = SavedRotation(str(uuid4()), "Note rotation", BoardRotation(entries))
        encoded = saved.to_json()
        decoder = SavedRotationDecoder(product="Note")
        first = decoder.from_json(encoded)
        self.assertEqual(first, saved)
        self.assertIs(first.definition, decoder.from_json(encoded).definition)
        with self.assertRaises(SavedRotationError):
            SavedRotation.from_json(encoded)

    def test_shared_lifecycle_and_wire_rejections(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "contracts/spec/test-vectors/saved-rotation-metadata-v1.json"
        )
        vectors = json.loads(path.read_text(encoding="utf-8"))
        for vector in vectors["cases"]:
            with self.subTest(name=vector["name"]):
                text = json.dumps(vector["value"])
                if not vector["valid"]:
                    with self.assertRaises(SavedRotationError):
                        SavedRotation.from_json(text)
                else:
                    value = SavedRotation.from_json(text)
                    restored = SavedRotation.from_json(value.to_json())
                    self.assertEqual(value, restored)
                    self.assertFalse(restored.has_content)

    def test_metadata_query_page_bounds_and_strict_types(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "contracts/spec/test-vectors/saved-rotation-metadata-v1.json"
        )
        vectors = json.loads(path.read_text(encoding="utf-8"))
        base = dict(
            version=2,
            op="rotation_items",
            collection="11111111-1111-4111-8111-111111111111",
            tags=["Independent"],
            match_all=True,
            trashed=True,
            limit=64,
            cursor=None,
        )
        for vector in vectors["queryLimits"]:
            with self.subTest(limit=vector["limit"]):
                value = base | dict(limit=vector["limit"])
                if vector["valid"]:
                    result = parse(value)
                    self.assertTrue(result["trashed"])
                    self.assertEqual(result["limit"], vector["limit"])
                    self.assertNotIn("definition", result)
                else:
                    with self.assertRaises(LibraryError):
                        parse(value)
        for changes in (dict(limit=True), dict(trashed=1), dict(match_all=1), dict(unknown=True)):
            with self.subTest(changes=changes), self.assertRaises(LibraryError):
                parse(base | changes)
