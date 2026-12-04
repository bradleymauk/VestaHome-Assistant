"""Shared logical contracts only; not text/VBML compiler or HA runtime proof."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from custom_components.vestahome.domain.message import (
    LogicalMessage,
    MessageFormatError,
    NoteMessage,
    NoteMessageFormatError,
    decode_board_frame,
)
from custom_components.vestahome.domain.values import COLUMNS, LOGICAL_VALUES, ROWS

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "contracts/spec/test-vectors"


def mutate(document, case):
    """Apply the mutation vocabulary shared with .NET."""
    action = case["mutation"]
    if action == "replace-first-value":
        document["bits"][0][0] = case["value"]
    elif action == "remove-property":
        del document[case["property"]]
    elif action == "duplicate-property":
        key = case["property"]
        return (
            json.dumps(document)[:-1]
            + ","
            + json.dumps(key)
            + ":"
            + json.dumps(document[key])
            + "}"
        )
    elif action == "rename-property":
        document[case["value"]] = document.pop(case["property"])
    elif action == "add-unknown-property":
        document["unknown"] = "synthetic"
    elif action == "replace-dimension":
        document[case["property"]] = case["value"]
    elif action == "remove-row":
        document["bits"].pop()
    elif action == "remove-column":
        document["bits"][0].pop()
    elif action == "null-row":
        document["bits"][0] = None
    else:
        raise AssertionError("Unimplemented shared mutation: " + action)
    return json.dumps(document)


class LogicalMessageTests(unittest.TestCase):
    def test_stored_note_samples_only_admit_the_explicit_note_product(self):
        corpus = json.loads(
            (ROOT / "tests/fixtures/note-library-samples-v1.json").read_text(encoding="utf-8")
        )
        self.assertEqual(corpus["version"], 1)
        self.assertEqual(len(corpus["boards"]), 3)
        for sample in corpus["boards"]:
            text = json.dumps(sample["frame"])
            self.assertEqual(sample["device_type"], "Note")
            self.assertEqual(decode_board_frame("Note", text), NoteMessage.from_json(text))
            with self.assertRaises(MessageFormatError):
                decode_board_frame("Flagship", text)
            with self.assertRaisesRegex(ValueError, "Unsupported board product"):
                decode_board_frame("NoteArray", text)
        flagship = LogicalMessage.blank()
        self.assertEqual(decode_board_frame("Flagship", flagship.to_json()), flagship)

    def test_both_products_reject_wrong_geometry_and_ambiguous_document_metadata(self):
        note = NoteMessage.blank()
        flagship = LogicalMessage.blank()
        for owner, other, error in (
            (note, flagship, NoteMessageFormatError),
            (flagship, note, MessageFormatError),
        ):
            raw = owner.to_json()
            valid = owner.to_data()
            missing_version = {key: value for key, value in valid.items() if key != "version"}
            for invalid in (
                other.to_json(),
                raw[:-1] + ',"rows":3}',
                json.dumps(missing_version),
                json.dumps({**valid, "columns": str(valid["columns"])}),
            ):
                with self.subTest(product=type(owner).__name__), self.assertRaises(error):
                    type(owner).from_json(invalid)

    def test_all_shared_negative_vectors(self):
        source = json.loads(
            (VECTORS / "portable-message-invalid-v1.json").read_text(encoding="utf-8")
        )
        self.assertEqual(source["schemaVersion"], 1)
        self.assertEqual(len(source["cases"]), len({case["id"] for case in source["cases"]}))
        for case in source["cases"]:
            with self.subTest(case=case["id"]):
                document = json.loads(LogicalMessage.blank().to_json())
                with self.assertRaises(MessageFormatError):
                    LogicalMessage.from_json(mutate(document, case))

    def test_success_fixture_cells_round_trip_without_claiming_compiler_parity(self):
        source = json.loads((VECTORS / "playground-v1.json").read_text(encoding="utf-8"))
        cases = [case for case in source["vectors"] if "expectedErrorCode" not in case]
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case=case["id"]):
                rows = [["Blank"] * COLUMNS for _ in range(ROWS)]
                for cell in case["expectedCells"]:
                    rows[cell["row"]][cell["column"]] = cell["value"]
                message = LogicalMessage(rows)
                self.assertEqual(message, LogicalMessage.from_json(message.to_json()))
                self.assertEqual(message.bits, tuple(tuple(row) for row in rows))

    def test_entire_vocabulary_matches_schema_and_round_trips(self):
        schema = json.loads(
            (ROOT / "contracts/spec/message.schema.json").read_text(encoding="utf-8")
        )
        names = schema["properties"]["bits"]["items"]["items"]["enum"]
        self.assertEqual(LOGICAL_VALUES, frozenset(names))
        for name in names:
            with self.subTest(value=name):
                message = LogicalMessage([[name] * COLUMNS for _ in range(ROWS)])
                self.assertEqual(message, LogicalMessage.from_json(message.to_json()))

    def test_defensive_copy_and_immutable_storage(self):
        rows = [["A"] * COLUMNS for _ in range(ROWS)]
        message = LogicalMessage(rows)
        rows[0][0] = "B"
        self.assertEqual(message.bits[0][0], "A")
        with self.assertRaises(TypeError):
            message.bits[0][0] = "B"
        with self.assertRaises(FrozenInstanceError):
            message.bits = ()

    def test_noninteger_metadata(self):
        for key in ("version", "rows", "columns"):
            for value in (True, False, 1.0, 6.0, 22.0, "1", None):
                with self.subTest(key=key, value=value):
                    document = json.loads(LogicalMessage.blank().to_json())
                    document[key] = value
                    with self.assertRaises(MessageFormatError):
                        LogicalMessage.from_json(json.dumps(document))

    def test_invalid_json_shapes_constants_and_escaped_duplicate(self):
        valid = LogicalMessage.blank().to_json()
        for text in (
            None,
            b"{}",
            "",
            " ",
            "null",
            "[]",
            "1",
            "{",
            "{}{}",
            "NaN",
            "Infinity",
            valid[:-1] + ',"ver\\u0073ion":1}',
            "[" * 2000,
        ):
            with self.assertRaises(MessageFormatError):
                LogicalMessage.from_json(text)

    def test_constructor_does_not_bypass_validation(self):
        for rows in (
            None,
            "A" * 132,
            [],
            [["Blank"] * COLUMNS] * 5,
            [["Blank"] * 23] * ROWS,
            [[True] * COLUMNS] * ROWS,
            [[" A "] * COLUMNS] * ROWS,
            [[{}] * COLUMNS] * ROWS,
        ):
            with self.assertRaises(MessageFormatError):
                LogicalMessage(rows)

    def test_redacted_errors_repr_and_input_bound(self):
        private = "SYNTHETIC_PRIVATE_MESSAGE"
        with self.assertRaises(MessageFormatError) as result:
            LogicalMessage.from_json(private)
        self.assertEqual(result.exception.code, "invalid_message")
        self.assertEqual(result.exception.category, "validation")
        self.assertNotIn(private, str(result.exception))
        self.assertNotIn("bits=", repr(LogicalMessage.blank()))
        with self.assertRaises(MessageFormatError):
            LogicalMessage.from_json(" " * (128 * 1024 + 1))
