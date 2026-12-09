"""Immutable decode reuse cannot admit stale metadata, malformed JSON or indexes."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.saved_rotation import (
    SavedRotation,
    SavedRotationDecoder,
    SavedRotationError,
)
from tests.test_rotation_parsed_codec import saved


class RotationDecodeScopeTests(unittest.TestCase):
    def setUp(self):
        self.text = saved().to_json()
        self.document = json.loads(self.text)

    def test_only_identical_definitions_share_and_every_metadata_envelope_remains_fresh(self):
        decoder = SavedRotationDecoder()
        other = self.document | {
            "id": str(UUID(int=999)),
            "name": "Another rotation",
            "revision": 7,
            "isPrivate": True,
            "ownerGroupId": str(UUID(int=1000)),
        }
        with patch.object(rotation_json, "_from_data", wraps=rotation_json._from_data) as decode:
            first = decoder.from_json(self.text)
            second = decoder.from_json(json.dumps(other))
            self.assertIs(first.definition, second.definition)
            self.assertEqual(decode.call_count, 1)
            self.assertEqual(second, SavedRotation.from_json(json.dumps(other)))
            self.assertEqual(decode.call_count, 2)
            self.assertIsNot(
                first.definition, SavedRotationDecoder().from_json(self.text).definition
            )
            self.assertEqual(decode.call_count, 3)
        detached = rotation_json.to_data(first.definition)
        detached["entries"][0]["message"]["bits"][0][0] = "Red"
        self.assertEqual(decoder.from_json(self.text).to_json(), self.text)
        self.assertEqual(first.to_json(), self.text)

    def test_warm_definition_does_not_skip_outer_parse_or_metadata_validation(self):
        decoder = SavedRotationDecoder()
        decoder.from_json(self.text)
        for changed in (
            self.text.replace('"version":1', '"version":1,"version":1', 1),
            self.text.replace('"rows":6', '"rows":6,"rows":6'),
            self.text.replace('"revision":0', '"revision":NaN'),
            json.dumps(self.document | {"revision": True}),
            json.dumps(self.document | {"isPrivate": 1}),
            json.dumps(self.document | {"id": "not-an-identity"}),
            json.dumps(self.document | {"createdUtc": "not-a-timestamp"}),
        ):
            with self.subTest(changed=changed[:20]):
                with self.assertRaises(SavedRotationError):
                    decoder.from_json(changed)

    def test_exact_nested_length_boundary_is_checked_even_on_a_hit(self):
        decoder = SavedRotationDecoder()
        decoder.from_json(self.text)
        length = len(json.dumps(self.document["definition"]))
        with patch.object(rotation_json, "MAX_CHARACTERS", length - 1):
            with self.assertRaises(SavedRotationError):
                decoder.from_json(self.text)
        with patch.object(rotation_json, "MAX_CHARACTERS", length):
            self.assertEqual(decoder.from_json(self.text).to_json(), self.text)

    def test_invalid_changed_messages_are_refused_and_not_retained(self):
        decoder = SavedRotationDecoder()
        decoder.from_json(self.text)
        for value in (True, 1, "Unknown", ["Blank"]):
            document = deepcopy(self.document)
            document["definition"]["entries"][0]["message"]["bits"][0][0] = value
            with self.assertRaises(SavedRotationError):
                decoder.from_json(json.dumps(document))
        self.assertEqual(len(decoder._definitions), 1)
        document = deepcopy(self.document)
        document["definition"]["entries"][0]["message"]["bits"][0][0] = "Red"
        changed = decoder.from_json(json.dumps(document))
        self.assertNotEqual(changed.definition, decoder.from_json(self.text).definition)

    def test_entry_and_character_budgets_fall_back_to_full_decode(self):
        for entry_budget, character_budget in ((2, 256 * 1024), (64, 1)):
            with (
                patch.object(SavedRotationDecoder, "MAX_ENTRIES", entry_budget),
                patch.object(SavedRotationDecoder, "MAX_KEY_CHARACTERS", character_budget),
            ):
                decoder = SavedRotationDecoder()
                for index in range(5):
                    document = deepcopy(self.document)
                    document["definition"]["entries"][0]["id"] = str(UUID(int=20 + index))
                    encoded = json.dumps(document)
                    self.assertEqual(decoder.from_json(encoded), SavedRotation.from_json(encoded))
                self.assertLessEqual(len(decoder._definitions), entry_budget)
                self.assertLessEqual(decoder._characters, character_budget)

    def test_unique_probe_releases_keys_and_uses_original_strict_decoder(self):
        decoder = SavedRotationDecoder()
        for index in range(decoder.PROBE_MISSES):
            document = deepcopy(self.document)
            document["definition"]["entries"][0]["id"] = str(UUID(int=20 + index))
            decoder.from_json(json.dumps(document))
        self.assertTrue(decoder._disabled)
        self.assertEqual(decoder._definitions, {})
        self.assertEqual(decoder._characters, 0)
        with patch.object(SavedRotation, "from_json", wraps=SavedRotation.from_json) as original:
            self.assertEqual(decoder.from_json(self.text).to_json(), self.text)
        original.assert_called_once_with(self.text, product="Flagship")
        with self.assertRaises(SavedRotationError):
            decoder.from_json(self.text.replace('"rows":6', '"rows":true'))
