"""Independent Python consumer of authenticated Windows color-field cases."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome.domain.color_pattern import ColorPatternError, create_color_pattern
from custom_components.vestahome.domain.graphic_catalog import COLORS

ROOT = Path(__file__).resolve().parents[1]


class ColorPatternTests(unittest.TestCase):
    def test_all_shared_cases_match_every_cell_of_both_products(self):
        document = json.loads(
            (ROOT / "contracts/spec/test-vectors/color-pattern-v1.json").read_text()
        )
        self.assertEqual(document["schemaVersion"], 1)
        self.assertEqual(document["palette"], list(COLORS))
        self.assertEqual(len(document["cases"]), 17)
        # The authenticated vectors supply inputs, placement and solid colors.
        # Retire these frozen draws when the seven-color vectors are imported.
        draws = json.loads((ROOT / "tests/fixtures/color-pattern-random.json").read_text())
        for case in document["cases"]:
            with self.subTest(case=case["id"]):
                inputs = case["color"], case["randomColors"], case["density"], case["seed"]
                symbols = "".join(case["rows"])
                if case["randomColors"]:
                    stream = iter(draws[str(case["seed"])])
                    symbols = "".join("." if cell == "." else next(stream) for cell in symbols)
                    self.assertNotIn("K", symbols)
                expected = [document["legend"][symbol] for symbol in symbols]
                for product, rows, columns in (("Flagship", 6, 22), ("Note", 3, 15)):
                    message = create_color_pattern(*inputs, product=product)
                    self.assertEqual(
                        message.bits,
                        tuple(
                            tuple(expected[row * columns : (row + 1) * columns])
                            for row in range(rows)
                        ),
                    )

    def test_invalid_inputs_have_payload_free_errors_without_coercion(self):
        baseline = ["Blue", False, 0.5, 42]
        for index, values in (
            (0, ("Blank", "blue", "private rejected content", None, True)),
            (1, (0, 1, "true", None)),
            (2, (-0.1, 1.1, float("nan"), float("inf"), -float("inf"), True, "0.5", 10**1000)),
            (3, (True, 42.0, "42", None, -(2**31) - 1, 2**31)),
        ):
            for value in values:
                arguments = baseline.copy()
                arguments[index] = value
                with self.assertRaises(ColorPatternError) as error:
                    create_color_pattern(*arguments)
                self.assertEqual(str(error.exception), "invalid_color_pattern")

    def test_independent_color_stream_preserves_placement_and_ignores_random_mode_color(self):
        solid = create_color_pattern("Black", False, 0.375, -42)
        random = create_color_pattern("Black", True, 0.375, -42)
        other = create_color_pattern("Red", True, 0.375, -42)
        self.assertEqual(random, other)
        for solid_row, random_row in zip(solid.bits, random.bits, strict=True):
            self.assertEqual(
                [cell == "Blank" for cell in solid_row], [cell == "Blank" for cell in random_row]
            )

    def test_fresh_messages_are_immutable_and_black_remains_occupied(self):
        message = create_color_pattern("Black", False, 0.01, 17)
        self.assertEqual(sum(cell == "Black" for row in message.bits for cell in row), 1)
        self.assertEqual(sum(cell == "Blank" for row in message.bits for cell in row), 131)
        with self.assertRaises(TypeError):
            message.bits[0][0] = "Red"
        self.assertEqual(message, create_color_pattern("Black", False, 0.01, 17))
