"""Compile pinned shared vectors, not copies of expected formatter algorithms."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from custom_components.vestahome.domain.formatting import (
    MAX_TEXT_CHARACTERS,
    TextFormattingError,
    format_text,
    parse_text_character,
)
from custom_components.vestahome.domain.message import LogicalMessage

ROOT = Path(__file__).resolve().parents[1]


class TextFormattingTests(unittest.TestCase):
    def test_every_pinned_shared_text_vector_including_typed_failures_and_warnings(self):
        document = json.loads(
            (ROOT / "contracts/spec/test-vectors/playground-v1.json").read_bytes()
        )
        self.assertEqual(document["schemaVersion"], 1)
        vectors = [vector for vector in document["vectors"] if vector["kind"] == "text"]
        self.assertGreaterEqual(len(vectors), 16)
        self.assertEqual(len({vector["id"] for vector in vectors}), len(vectors))
        for vector in vectors:
            with self.subTest(id=vector["id"]):
                options = vector["options"]
                arguments = dict(
                    horizontal_alignment=options["horizontalAlignment"],
                    vertical_alignment=options["verticalAlignment"],
                    unsupported_character_policy=options["unsupportedCharacterPolicy"],
                )
                if "expectedErrorCode" in vector:
                    with self.assertRaises(TextFormattingError) as caught:
                        format_text(vector["input"], **arguments)
                    self.assertEqual(caught.exception.code, vector["expectedErrorCode"])
                    self.assertEqual(
                        caught.exception.source_index, vector.get("expectedSourceIndex")
                    )
                    continue
                result = format_text(vector["input"], **arguments)
                expected = [["Blank"] * 22 for _ in range(6)]
                for cell in vector["expectedCells"]:
                    expected[cell["row"]][cell["column"]] = cell["value"]
                self.assertEqual(result.message, LogicalMessage(expected))
                self.assertEqual(LogicalMessage.from_json(result.message.to_json()), result.message)
                self.assertEqual(
                    [
                        {
                            "sourceIndex": warning.source_index,
                            "sourceText": warning.source_text,
                            "replacementCharacter": warning.replacement_character,
                        }
                        for warning in result.warnings
                    ],
                    vector.get("expectedWarnings", []),
                )

    def test_all_ascii_letters_digits_punctuation_and_degree_aliases(self):
        groups = [
            ("abcdefghijklmnopqrstuvwxyz", tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")),
            (
                "0123456789",
                ("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"),
            ),
            (
                "!@#$()-+&=;:'\"%,./?*°",
                (
                    "ExclamationMark",
                    "At",
                    "Pound",
                    "Dollar",
                    "LeftParenthesis",
                    "RightParenthesis",
                    "Hyphen",
                    "Plus",
                    "Ampersand",
                    "Equal",
                    "Semicolon",
                    "Colon",
                    "SingleQuote",
                    "DoubleQuote",
                    "Percent",
                    "Comma",
                    "Period",
                    "Slash",
                    "QuestionMark",
                    "Degree",
                    "Degree",
                ),
            ),
        ]
        for text, names in groups:
            for character, name in zip(text, names, strict=True):
                with self.subTest(character=character):
                    result = format_text(character, unsupported_character_policy="Reject")
                    self.assertEqual(result.message.bits[0][0], name)
                    self.assertEqual(parse_text_character(character), name)
                    self.assertEqual(result.warnings, ())

    def test_utf16_positions_surrogates_crlf_and_no_full_case_expansion(self):
        result = format_text("a😀\r\nßıſ_")
        self.assertEqual([warning.source_index for warning in result.warnings], [1, 5, 6, 8])
        self.assertEqual(
            [warning.source_text for warning in result.warnings], ["😀", "ß", "ı", "_"]
        )
        self.assertEqual(
            result.message.bits[1][:4], ("QuestionMark", "QuestionMark", "S", "QuestionMark")
        )
        paired = format_text("\ud83d\ude00_")
        self.assertEqual([warning.source_index for warning in paired.warnings], [0, 2])
        self.assertEqual(paired.warnings[0].source_text, "😀")
        lone = format_text("\ud800_")
        self.assertEqual([warning.source_index for warning in lone.warnings], [0, 1])

    def test_all_alignments_use_upper_left_when_padding_is_odd(self):
        for horizontal, column in (("Left", 0), ("Center", 9), ("Right", 19)):
            for vertical, row in (("Top", 0), ("Center", 2), ("Bottom", 5)):
                with self.subTest(horizontal=horizontal, vertical=vertical):
                    result = format_text(
                        "ABC", horizontal_alignment=horizontal, vertical_alignment=vertical
                    )
                    expected = [["Blank"] * 22 for _ in range(6)]
                    expected[row][column : column + 3] = ("A", "B", "C")
                    self.assertEqual(result.message, LogicalMessage(expected))

    def test_exact_capacity_and_overflow_never_yield_partial_results(self):
        self.assertEqual(format_text("A" * 132).message.bits, tuple(("A",) * 22 for _ in range(6)))
        for text in ("A" * 133, "\n" * 6, "A\n" * 6):
            with self.assertRaises(TextFormattingError) as caught:
                format_text(text)
            self.assertEqual(caught.exception.code, "text_overflow")
            self.assertIsNone(caught.exception.source_index)
        # Normalization/unsupported-character validation precedes row overflow.
        with self.assertRaises(TextFormattingError) as caught:
            format_text("A" * 133 + "_", unsupported_character_policy="Reject")
        self.assertEqual(caught.exception.code, "unsupported_character")
        self.assertEqual(caught.exception.source_index, 133)

    def test_explicit_trailing_blank_rows_and_internal_spaces_are_preserved(self):
        result = format_text(" A  B\n\n", vertical_alignment="Bottom")
        self.assertEqual(result.message.bits[3][:4], ("A", "Blank", "Blank", "B"))
        self.assertEqual(result.message.bits[4:], (("Blank",) * 22,) * 2)

    def test_invalid_options_and_input_are_safe_failures(self):
        for value in (None, True, b"A", [], " " * (MAX_TEXT_CHARACTERS + 1)):
            with self.assertRaises(TextFormattingError) as caught:
                format_text(value)
            self.assertEqual(caught.exception.code, "invalid_text_input")
        for name in ("horizontal_alignment", "vertical_alignment", "unsupported_character_policy"):
            for value in (None, True, [], "unknown", " Center "):
                with self.assertRaises(TextFormattingError) as caught:
                    format_text("A", **{name: value})
                self.assertEqual(caught.exception.code, "invalid_formatting_options")

    def test_results_are_immutable_and_private_source_never_enters_repr_or_errors(self):
        private = "SYNTHETIC_PRIVATE_😀"
        result = format_text(private)
        self.assertNotIn(private, repr(result))
        self.assertNotIn("😀", repr(result.warnings[0]))
        with self.assertRaises(FrozenInstanceError):
            result.warnings[0].source_text = "changed"
        with self.assertRaises(FrozenInstanceError):
            result.message = LogicalMessage.blank()
        with self.assertRaises(TextFormattingError) as caught:
            format_text(private, unsupported_character_policy="Reject")
        self.assertNotIn(private, repr(caught.exception))
        self.assertNotIn("😀", str(caught.exception))
