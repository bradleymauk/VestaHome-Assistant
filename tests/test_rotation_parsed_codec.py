"""Strict nested logical contracts without redundant JSON serialization."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.message import LogicalMessage, MessageFormatError
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry, RotationError
from custom_components.vestahome.domain.saved_rotation import SavedRotation, SavedRotationError
from custom_components.vestahome.domain.values import LOGICAL_VALUES


def saved():
    definition = BoardRotation((RotationEntry(UUID(int=1), UUID(int=2), LogicalMessage.blank()),))
    return SavedRotation(
        str(UUID(int=3)), "Synthetic", definition, created_utc="2026-01-01T00:00:00Z"
    )


class ParsedRotationCodecTests(unittest.TestCase):
    def test_all_logical_values_round_trip_and_return_detached_rows(self):
        for value in LOGICAL_VALUES:
            message = LogicalMessage([[value] * 22 for _ in range(6)])
            document = message.to_data()
            self.assertEqual(document, json.loads(message.to_json()))
            self.assertEqual(LogicalMessage.from_data(document), message)
            document["bits"][0][0] = "synthetic-invalid"
            self.assertEqual(message.bits[0][0], value)

    def test_parsed_message_checks_match_strict_json_for_malformed_shapes_and_types(self):
        base = LogicalMessage.blank().to_data()
        variants = [None, [], base | {"extra": None}, base | {"rows": True}]
        variants += [base | {"version": 1.0}, base | {"columns": 21}]
        variants += [base | {"bits": []}, base | {"bits": [[0] * 22 for _ in range(6)]}]
        variants += [base | {"bits": [["synthetic-invalid"] * 22 for _ in range(6)]}]
        for document in variants:
            with self.subTest(document_type=type(document).__name__):
                with self.assertRaises(MessageFormatError):
                    LogicalMessage.from_data(document)
                with self.assertRaises(MessageFormatError):
                    LogicalMessage.from_json(json.dumps(document))

    def test_nested_duplicate_keys_and_nonfinite_constants_remain_rejected(self):
        text = saved().to_json()
        for changed in (
            text.replace('"rows":6', '"rows":6,"rows":6'),
            text.replace('"version":1', '"version":1,"version":1', 1),
            text.replace('"frequency_minutes":5', '"frequency_minutes":NaN'),
        ):
            self.assertNotEqual(changed, text)
            with self.assertRaises(SavedRotationError):
                SavedRotation.from_json(changed)

    def test_nested_definition_keeps_previous_default_json_length_boundary(self):
        value = saved()
        document = json.loads(value.to_json())
        definition = document["definition"]
        length = len(json.dumps(definition))
        with patch.object(rotation_json, "MAX_CHARACTERS", length - 1):
            with self.assertRaises(RotationError):
                rotation_json.from_data(definition)
            with self.assertRaises(RotationError):
                rotation_json.object_from_json(json.dumps(definition), length - 1)
            with self.assertRaises(SavedRotationError):
                SavedRotation.from_json(value.to_json())
        with patch.object(rotation_json, "MAX_CHARACTERS", length):
            self.assertEqual(rotation_json.from_data(definition), value.definition)

    def test_nested_codec_rejects_invalid_logical_data_and_retains_canonical_output(self):
        value = saved()
        original = value.to_json()
        document = json.loads(original)
        for key, bad in (("rows", True), ("columns", 0), ("bits", [[1] * 22] * 6)):
            changed = deepcopy(document)
            changed["definition"]["entries"][0]["message"][key] = bad
            with self.assertRaises(SavedRotationError):
                SavedRotation.from_json(json.dumps(changed))
        self.assertEqual(SavedRotation.from_json(original).to_json(), original)
        detached = rotation_json.to_data(value.definition)
        detached["entries"][0]["message"]["bits"][0][0] = "Red"
        self.assertEqual(value.to_json(), original)

    def test_saved_nested_object_uses_one_strict_parse(self):
        text = saved().to_json()
        with patch.object(
            rotation_json, "object_from_json", wraps=rotation_json.object_from_json
        ) as parse:
            self.assertEqual(SavedRotation.from_json(text).to_json(), text)
        parse.assert_called_once()
