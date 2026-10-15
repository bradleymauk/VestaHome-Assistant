"""Independent compilation of pinned VBML/template vectors and safety edges."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome._native_values import NATIVE_VALUES, VBML_VALUES
from custom_components.vestahome.domain.formatting import format_text
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.templates import TemplateError, render_template
from custom_components.vestahome.vbml import VbmlError, compile_vbml

ROOT = Path(__file__).resolve().parents[1]


def compile_component(template, **style):
    return compile_vbml(json.dumps({"components": [{"template": template, "style": style}]}))


class CompositionTests(unittest.TestCase):
    def test_shared_negative_vectors_require_typed_codes_and_declared_paths(self):
        document = json.loads(
            (ROOT / "contracts/spec/test-vectors/composition-invalid-v1.json").read_bytes()
        )
        self.assertEqual(document["schemaVersion"], 1)
        self.assertGreaterEqual(len(document["vectors"]), 40)
        self.assertEqual(
            len(document["vectors"]), len({vector["id"] for vector in document["vectors"]})
        )
        for vector in document["vectors"]:
            with self.subTest(id=vector["id"]):
                if vector["kind"] == "vbml":
                    with self.assertRaises(VbmlError) as caught:
                        compile_vbml(vector["input"])
                    if "expectedPath" in vector:
                        self.assertEqual(caught.exception.path, vector["expectedPath"])
                else:
                    self.assertEqual(vector["kind"], "template")
                    with self.assertRaises(TemplateError) as caught:
                        render_template(vector["input"], vector["data"])
                self.assertEqual(caught.exception.code, vector["expectedErrorCode"])

    def test_all_pinned_vbml_and_template_vectors_compile_every_cell(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/playground-v1.json").read_bytes()
        )["vectors"]
        covered = {"vbml": 0, "template": 0}
        for vector in vectors:
            if vector["kind"] not in covered:
                continue
            covered[vector["kind"]] += 1
            with self.subTest(id=vector["id"]):
                if vector["kind"] == "vbml":
                    actual = compile_vbml(vector["input"])
                else:
                    rendered = render_template(vector["input"], vector["data"])
                    self.assertEqual(rendered, vector["expectedText"])
                    options = vector["options"]
                    actual = format_text(
                        rendered,
                        horizontal_alignment=options["horizontalAlignment"],
                        vertical_alignment=options["verticalAlignment"],
                        unsupported_character_policy=options["unsupportedCharacterPolicy"],
                    ).message
                expected = [["Blank"] * 22 for _ in range(6)]
                for cell in vector["expectedCells"]:
                    expected[cell["row"]][cell["column"]] = cell["value"]
                self.assertEqual(actual, LogicalMessage(expected))
                self.assertEqual(LogicalMessage.from_json(actual.to_json()), actual)
        self.assertGreaterEqual(covered["vbml"], 2)
        self.assertGreaterEqual(covered["template"], 1)

    def test_props_decode_before_layout_and_justified_bias_matches_windows(self):
        actual = compile_vbml(
            json.dumps(
                {
                    "props": {"time": "{36}{33}:{29}{31}"},
                    "components": [
                        {"template": "{{time}}", "style": {"justify": "center", "align": "center"}}
                    ],
                }
            )
        )
        self.assertEqual(actual.bits[2][8:13], ("Zero", "Seven", "Colon", "Three", "Five"))
        actual = compile_component(
            "Testing Testing 123456789", justify="justified", align="justified"
        )
        self.assertEqual(actual.bits[2][3], "T")
        self.assertEqual(actual.bits[2][11], "T")
        self.assertEqual(actual.bits[3][3], "One")
        self.assertEqual(actual.bits[3][11], "Nine")
        self.assertEqual(compile_component("A", align="justified").bits[3][0], "A")

    def test_raw_precedence_absolute_overlay_order_and_blank_region_erasure(self):
        absolute = {
            "rawCharacters": [[63]],
            "template": "{{missing}}",
            "style": {"width": 2, "height": 1, "absolutePosition": {"x": 0, "y": 0}},
        }
        background = {"rawCharacters": [[67] * 22 for _ in range(6)]}
        later = {
            "template": "B",
            "style": {"width": 1, "height": 1, "absolutePosition": {"x": 0, "y": 0}},
        }
        actual = compile_vbml(json.dumps({"components": [absolute, background, later]}))
        self.assertEqual(actual.bits[0][:3], ("B", "Blank", "Blue"))

    def test_mixed_height_flow_and_long_words(self):
        actual = compile_vbml(
            json.dumps(
                {
                    "components": [
                        {"template": "A", "style": {"width": 10, "height": 2}},
                        {"template": "B", "style": {"width": 12, "height": 1}},
                        {"template": "C", "style": {"width": 22, "height": 1}},
                    ]
                }
            )
        )
        self.assertEqual(actual.bits[0][10], "B")
        self.assertEqual(actual.bits[2][0], "C")
        actual = compile_component("ABCDE", width=3, height=2)
        self.assertEqual(actual.bits[0][:3], ("A", "B", "C"))
        self.assertEqual(actual.bits[1][:2], ("D", "E"))

    def test_vbml_mapping_allows_filled_without_weakening_local_api(self):
        self.assertNotIn(71, NATIVE_VALUES)
        self.assertEqual(compile_component("{71}{62}").bits[0][:2], ("Filled", "Degree"))
        for code, name in VBML_VALUES.items():
            self.assertEqual(compile_component("{" + str(code) + "}").bits[0][0], name)

    def test_structured_vbml_failures_and_paths(self):
        cases = [
            ({"props": []}, "vbml_shape", "$.props"),
            ({"props": {"value": 1}, "components": []}, "vbml_prop", "$.props.value"),
            (
                {"components": [{"template": "A", "style": []}]},
                "vbml_style",
                "$.components[0].style",
            ),
            (
                {"components": [{"template": "A", "style": {"width": "22"}}]},
                "vbml_number",
                "$.components[0].style.width",
            ),
            (
                {"components": [{"template": "A", "style": {"absolutePosition": []}}]},
                "vbml_shape",
                "$.components[0].style.absolutePosition",
            ),
            (
                {"components": [{"rawCharacters": [1]}]},
                "vbml_raw",
                "$.components[0].rawCharacters[0]",
            ),
            (
                {"components": [{"rawCharacters": [[99]]}]},
                "vbml_character_code",
                "$.components[0].rawCharacters[0][0]",
            ),
            ({"components": [{"template": "🙂"}]}, "vbml_character", "$.components[0].template"),
            (
                {"components": [{"template": "{{secret}}"}]},
                "vbml_prop_missing",
                "$.components[0].template",
            ),
            ({"components": []}, "vbml_components", "$.components"),
            ({"style": {"width": 15}}, "vbml_dimensions", "$.style"),
        ]
        for value, code, path in cases:
            with self.subTest(code=code, path=path):
                with self.assertRaises(VbmlError) as caught:
                    compile_vbml(json.dumps(value))
                self.assertEqual((caught.exception.code, caught.exception.path), (code, path))

    def test_invalid_scalars_raw_overflow_and_json_rejected(self):
        for value in (True, None, 1.0, "1", 43, -1, 999):
            with self.assertRaises(VbmlError):
                compile_vbml(json.dumps({"components": [{"rawCharacters": [[value]]}]}))
        for text in (
            "",
            "null",
            "[]",
            "{",
            '{"components":[],"components":[]}',
            '{"props":{"x":NaN}}',
            "[" * 2000,
        ):
            with self.assertRaises(VbmlError):
                compile_vbml(text)
        for component in (
            {"template": "ONE TWO", "style": {"width": 3, "height": 1}},
            {"rawCharacters": [[1, 2]], "style": {"width": 1, "height": 1}},
            {"rawCharacters": [[], []], "style": {"height": 1}},
            {"template": "A", "style": {"width": True}},
            {"template": "A", "style": {"absolutePosition": {"x": -1}}},
        ):
            with self.assertRaises(VbmlError):
                compile_vbml(json.dumps({"components": [component]}))

    def test_false_values_and_selected_branches_only(self):
        template = "{{#if active}}{{missing}}{{else}}OFF{{/if}}"
        for value in (None, "", " ", "false", "FALSE", "0"):
            self.assertEqual(render_template(template, {"active": value}), "OFF")
        self.assertEqual(render_template(template, {}), "OFF")
        for value in ("true", "1", " false "):
            self.assertEqual(render_template("{{#if x}}ON{{else}}OFF{{/if}}", {"x": value}), "ON")
        self.assertEqual(render_template("{{x}}", {"x": None}), "")

    def test_templates_never_reparse_inserted_values_or_execute_expressions(self):
        self.assertEqual(
            render_template("{{value}}", {"value": "{{#if x}}INERT{{/if}}"}),
            "{{#if x}}INERT{{/if}}",
        )
        self.assertEqual(render_template("{{entity.name}}", {"entity.name": "LITERAL"}), "LITERAL")
        for source in (
            "{{value()}}",
            "{{value + 1}}",
            "{{/if}}",
            "{{else}}",
            "{{#if x}}A",
            "{{",
            "}}",
            "{{#if x}}{{#if y}}A{{/if}}{{/if}}",
            "{{#if x}}A{{else}}B{{else}}C{{/if}}",
        ):
            with self.assertRaises(TemplateError) as caught:
                render_template(source, {})
            self.assertEqual(caught.exception.code, "template_syntax")
        with self.assertRaises(TemplateError) as caught:
            render_template("{{privateVariable}}", {})
        self.assertEqual(caught.exception.code, "template_variable_missing")
        self.assertNotIn("privateVariable", str(caught.exception))

    def test_limits_private_errors_and_pathological_delimiters(self):
        for text in ("{{" * 60000, "A" * (128 * 1024 + 1)):
            with self.assertRaises(TemplateError):
                render_template(text, {})
        with self.assertRaises(TemplateError):
            render_template("{{x}}" * 10000, {"x": "A" * 100})
        with self.assertRaises(VbmlError) as caught:
            compile_component("SYNTHETIC_PRIVATE_🙂")
        self.assertNotIn("SYNTHETIC_PRIVATE", repr(caught.exception))
