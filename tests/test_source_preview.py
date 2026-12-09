"""Advanced previews reuse real compilers with no I/O, storage or publication."""

import ast
import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.source_preview import SourcePreviewError, preview_source
from tests.test_animation_player import SocketFreeTestLoop


def responder():
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components/vestahome/source_preview_websocket.py"
    )
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef))
    if not any(
        ast.unparse(node) == "websocket_api.require_admin" for node in function.decorator_list
    ):
        raise AssertionError("The production preview must require administrator access.")
    function.decorator_list = []
    lease = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    namespace = {
        "asyncio": asyncio,
        "preview_source": preview_source,
        "SourcePreviewError": SourcePreviewError,
        "_LEASE": "vestahome_source_preview",
    }
    exec(compile(ast.Module(body=[lease, function], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[function.name]


class SourcePreviewTests(unittest.TestCase):
    def test_note_preview_uses_the_shared_source_route_with_exact_geometry(self):
        request = {"mode": "text", "action": "preview", "product": "Note"}
        result = preview_source(request | {"source": "A♥*°"})
        self.assertEqual((result["message"]["rows"], result["message"]["columns"]), (3, 15))
        self.assertEqual(result["message"]["bits"][1][5:9], ["A", "Heart", "Heart", "QuestionMark"])
        self.assertEqual(result["warning_count"], 1)
        with self.assertRaisesRegex(SourcePreviewError, "^text_overflow$"):
            preview_source(request | {"source": "A" * 46})
        logical = request | {"mode": "logical_json"}
        self.assertEqual(
            preview_source(logical | {"source": NoteMessage.blank().to_json()})["message"],
            NoteMessage.blank().to_data(),
        )
        with self.assertRaisesRegex(SourcePreviewError, "^invalid_logical_message$"):
            preview_source(logical | {"source": LogicalMessage.blank().to_json()})

    def test_template_preview_reuses_the_product_text_formatter(self):
        request = {
            "mode": "template",
            "action": "preview",
            "source": "{{#if status}}{{status}}{{else}}OFF{{/if}}",
            "template_data": '{"status":"A♥"}',
            "text_options": {
                "horizontal_alignment": "Left",
                "vertical_alignment": "Top",
                "unsupported_character_policy": "Reject",
            },
        }
        for product, size, value, expected in (
            ("Note", (3, 15), "A♥", ["A", "Heart"]),
            ("Flagship", (6, 22), "AB", ["A", "B"]),
        ):
            message = preview_source(
                request | {"product": product, "template_data": json.dumps({"status": value})}
            )["message"]
            self.assertEqual((message["rows"], message["columns"]), size)
            self.assertEqual(message["bits"][0][:2], expected)
        self.assertEqual(
            preview_source(request | {"template_data": '{"status":null}'})["message"]["bits"][0][
                :3
            ],
            ["O", "F", "F"],
        )
        errors = (
            ({"template_data": '{"status":"A","status":"B"}'}, "duplicate_json_member"),
            ({"template_data": '{"status":4}'}, "template_data"),
            ({"template_data": "null"}, "template_input"),
            ({"template_data": "{}", "source": "{{unknown}}"}, "template_variable_missing"),
            ({"source": "A" * 46, "product": "Note"}, "text_overflow"),
            ({"mode": "text"}, "invalid_source_request"),
            ({"action": "format"}, "source_action_unavailable"),
        )
        for changes, code in errors:
            with (
                self.subTest(code=code),
                self.assertRaisesRegex(SourcePreviewError, "^" + code + "$"),
            ):
                preview_source(request | changes)

    def test_note_vbml_bounds_and_heart_use_existing_compiler(self):
        request = {"mode": "vbml", "action": "preview", "product": "Note"}
        source = json.dumps(
            {
                "style": {"height": 3, "width": 15},
                "props": {"mark": "❤️°{62}"},
                "components": [
                    {
                        "style": {"height": 1, "width": 1, "absolutePosition": {"x": 14, "y": 2}},
                        "rawCharacters": [[62]],
                    },
                    {"style": {"justify": "center", "align": "center"}, "template": "I{{mark}}U"},
                ],
            }
        )
        result = preview_source(request | {"source": source})["message"]
        self.assertEqual((result["rows"], result["columns"]), (3, 15))
        self.assertEqual(result["bits"][1][5:10], ["I", "Heart", "Heart", "Heart", "U"])
        self.assertEqual(result["bits"][2][14], "Heart")
        for edits, error in (
            ({"product": "Flagship"}, "vbml_dimensions"),
            ({"source": '{"components":[{"template":"A"}]}'}, "vbml_dimensions"),
            ({"source": source.replace('"x": 14', '"x": 2147483647')}, "vbml_bounds"),
        ):
            with self.assertRaisesRegex(SourcePreviewError, "^" + error + "$"):
                preview_source(request | {"source": source} | edits)
        flagship = self.request('{"components":[{"rawCharacters":[[62]]}]}', "vbml")
        self.assertEqual(flagship["message"]["bits"][0][0], "Degree")

    def test_utf16_source_budget_depth_and_expanding_output_match_editor_admission(self):
        message = LogicalMessage.blank().to_json()
        boundary = " " * (128 * 1024 - len(message)) + message
        self.assertEqual(self.request(boundary, "logical_json")["message"], json.loads(message))
        for source, mode, action, code in (
            ("🙂" * 65537, "text", "preview", "source_too_large"),
            ("[" * 65 + "0" + "]" * 65, "logical_json", "format", "invalid_json"),
            ('["' + "é" * 70000 + '"]', "logical_json", "format", "source_too_large"),
        ):
            with (
                self.subTest(mode=mode, action=action, code=code),
                self.assertRaisesRegex(SourcePreviewError, "^" + code + "$"),
            ):
                self.request(source, mode, action)
        self.assertEqual(
            self.request('"' + "[" * 100 + '"', "logical_json", "compact")["source"],
            '"' + "[" * 100 + '"',
        )

    def setUp(self):
        self.loop = SocketFreeTestLoop()
        self.addCleanup(self.loop.close)

    def request(self, source, mode="text", action="preview"):
        return preview_source({"source": source, "mode": mode, "action": action})

    def test_text_returns_complete_logical_board_and_replacement_count(self):
        result = self.request("HELLO\nHOME")
        self.assertEqual(result["message"]["bits"][2][8:13], list("HELLO"))
        self.assertEqual(len(result["message"]["bits"]), 6)
        self.assertTrue(all(len(row) == 22 for row in result["message"]["bits"]))
        self.assertEqual(result["warning_count"], 0)
        self.assertEqual(self.request("🙂")["warning_count"], 1)

    def test_text_options_match_wpf_placement_and_rejection_without_mutation(self):
        request = dict(
            source="HELLO",
            mode="text",
            action="preview",
            text_options=dict(
                horizontal_alignment="Right",
                vertical_alignment="Bottom",
                unsupported_character_policy="Reject",
            ),
        )
        self.assertEqual(preview_source(request)["message"]["bits"][5][17:22], list("HELLO"))
        request["source"] = "🙂"
        with self.assertRaises(SourcePreviewError):
            preview_source(request)
        for options in (
            {},
            dict(
                horizontal_alignment="Left",
                vertical_alignment="Top",
                unsupported_character_policy=True,
            ),
        ):
            request["text_options"] = options
            with self.assertRaises(SourcePreviewError):
                preview_source(request)

    def test_overflow_never_returns_a_partial_preview(self):
        with self.assertRaisesRegex(SourcePreviewError, "^text_overflow$"):
            self.request("A\n" * 7)

    def test_logical_round_trip_uses_existing_strict_parser(self):
        original = LogicalMessage([["Blank"] * 22 for _ in range(6)])
        self.assertEqual(
            self.request(original.to_json(), "logical_json")["message"],
            json.loads(original.to_json()),
        )
        with self.assertRaises(SourcePreviewError):
            self.request('{"version":1,"version":1}', "logical_json")

    def test_vbml_uses_existing_compiler(self):
        result = self.request('{"components":[{"template":"HELLO"}]}', "vbml")
        self.assertEqual(result["message"]["bits"][0][:5], list("HELLO"))
        with self.assertRaises(SourcePreviewError):
            self.request('{"components":[{"template":"' + "A" * 133 + '"}]}', "vbml")

    def test_existing_wpf_vbml_examples_compile_without_new_mapping_logic(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "custom_components/vestahome/frontend/official-vbml-sources.js"
        )
        examples = json.loads(
            path.read_text(encoding="utf-8").split(" = ", 1)[1].rstrip().removesuffix(";")
        )
        self.assertEqual(len(examples), 14)
        self.assertEqual(sum(row.get("product", "Flagship") == "Flagship" for row in examples), 13)
        for sample in examples:
            with self.subTest(name=sample["name"]):
                product = sample.get("product", "Flagship")
                message = preview_source(
                    {
                        "mode": "vbml",
                        "source": sample["source"],
                        "action": "preview",
                        "product": product,
                    }
                )["message"]
                if product == "Note":
                    self.assertEqual(message["rows"], 3)
                    self.assertEqual(message["bits"][1][6], "Heart")
                else:
                    self.assertEqual(message["rows"], 6)

    def test_format_and_compact_preserve_semantics(self):
        source = '{"a":[1,true,null],"b":"line\\nnext"}'
        for action in ("format", "compact"):
            with self.subTest(action=action):
                result = self.request(source, "vbml", action)["source"]
                self.assertEqual(json.loads(result), json.loads(source))
                self.assertEqual("\n" in result, action == "format")

    def test_repair_only_removes_comments_and_trailing_commas(self):
        source = '{/* heading */"a":[1,2,],// tail\n"b":"https://host/ /* keep */ ,]",}'
        result = self.request(source, "vbml", "repair")["source"]
        self.assertEqual(json.loads(result), {"a": [1, 2], "b": "https://host/ /* keep */ ,]"})

    def test_repair_respects_escaped_quotes_and_backslashes(self):
        value = {"a": 'quote " and \\ // literal', "b": ",}"}
        source = json.dumps(value)[:-1] + ", /* last */}"
        self.assertEqual(json.loads(self.request(source, "vbml", "repair")["source"]), value)

    def test_repair_never_guesses_missing_syntax_or_duplicate_members(self):
        for source in (
            '{"a":1',
            "{a:1}",
            '{"a":1 "b":2}',
            "[1,,]",
            "/* unfinished",
            '{"a":1,"a":2,}',
        ):
            with self.subTest(source=source), self.assertRaises(SourcePreviewError):
                self.request(source, "logical_json", "repair")

    def test_strict_actions_reject_comments_trailing_commas_and_nonfinite_numbers(self):
        for source in ('{"a":1,}', "/* comment */{}", '{"a":NaN}', '{"a":Infinity}'):
            for action in ("format", "compact"):
                with (
                    self.subTest(source=source, action=action),
                    self.assertRaises(SourcePreviewError),
                ):
                    self.request(source, "vbml", action)

    def test_invalid_modes_shapes_and_sizes_are_bounded(self):
        for request in (
            {},
            {"source": "", "mode": "text", "action": "preview", "publish": True},
            {"source": "A" * (128 * 1024 + 1), "mode": "text", "action": "preview"},
            {"source": "", "mode": [], "action": "preview"},
            {"source": "", "mode": "template", "action": "preview"},
        ):
            with self.subTest(request_keys=list(request)), self.assertRaises(SourcePreviewError):
                preview_source(request)

    def test_format_output_is_bounded_and_text_actions_are_unavailable(self):
        with self.assertRaises(SourcePreviewError):
            self.request("{}", "text", "format")
        with self.assertRaises(SourcePreviewError):
            self.request(json.dumps([0] * 50000), "vbml", "format")

    def test_errors_do_not_retain_parser_payloads_or_exception_causes(self):
        try:
            self.request('{"private_source_marker": invalid}', "logical_json")
        except SourcePreviewError as error:
            self.assertNotIn("private_source_marker", str(error))
            self.assertTrue(error.__suppress_context__)
        else:
            self.fail("Invalid private source must be rejected.")

    def test_actual_responder_requires_admin_and_only_calls_pure_preview(self):
        results, errors = [], []
        connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=False),
            subscriptions={},
            send_result=lambda *v: results.append(v),
            send_error=lambda *v: errors.append(v),
        )
        request = {
            "id": 1,
            "type": "vestahome/source_preview",
            "mode": "text",
            "source": "HELLO",
            "action": "preview",
        }

        async def executor(method, value):
            return method(value)

        handler = responder()
        hass = SimpleNamespace(async_add_executor_job=executor)
        self.loop.run_until_complete(handler(hass, connection, request))
        self.assertEqual(errors[-1][1], "unauthorized")
        self.assertFalse(results)
        connection.user.is_admin = True
        self.loop.run_until_complete(handler(hass, connection, request))
        self.assertEqual(results[-1][1]["message"]["bits"][2][8:13], list("HELLO"))
        request["text_options"] = dict(
            horizontal_alignment="Right",
            vertical_alignment="Bottom",
            unsupported_character_policy="Reject",
        )
        self.loop.run_until_complete(handler(hass, connection, request))
        self.assertEqual(results[-1][1]["message"]["bits"][5][17:22], list("HELLO"))
        self.loop.run_until_complete(handler(hass, connection, {**request, "publish": True}))
        self.assertEqual(errors[-1][1], "invalid_source_request")
        template = request | {
            "mode": "template",
            "product": "Note",
            "source": "{{status}}",
            "template_data": '{"status":"A♥"}',
        }
        self.loop.run_until_complete(handler(hass, connection, template))
        self.assertEqual(results[-1][1]["message"]["bits"][2][-2:], ["A", "Heart"])

    def test_one_worker_per_connection_and_retired_principals_receive_no_late_payload(self):
        async def verify(retirement):
            release, entered = asyncio.Event(), asyncio.Event()
            results, errors = [], []
            user = SimpleNamespace(is_admin=True)
            connection = SimpleNamespace(
                user=user,
                subscriptions={},
                send_result=lambda *v: results.append(v),
                send_error=lambda *v: errors.append(v),
            )

            async def executor(method, value):
                entered.set()
                await release.wait()
                return method(value)

            handler = responder()
            hass = SimpleNamespace(async_add_executor_job=executor)
            request = {
                "id": 1,
                "type": "vestahome/source_preview",
                "mode": "text",
                "source": "PRIVATE",
                "action": "preview",
            }
            task = asyncio.create_task(handler(hass, connection, request))
            await entered.wait()
            await handler(hass, connection, {**request, "id": 2})
            self.assertEqual(errors[-1][1], "source_busy")
            if retirement == "disconnect":
                next(iter(connection.subscriptions.values()))()
            elif retirement == "demote":
                user.is_admin = False
            else:
                connection.user = SimpleNamespace(is_admin=True)
            release.set()
            await task
            self.assertFalse(results)
            self.assertFalse(connection.subscriptions)

        for retirement in ("disconnect", "demote", "replace"):
            with self.subTest(retirement=retirement):
                self.loop.run_until_complete(verify(retirement))

    def test_worker_failures_and_cancellation_release_admission_without_payloads(self):
        async def verify(cancel):
            entered, release = asyncio.Event(), asyncio.Event()
            results, errors = [], []
            loop_errors = []
            self.loop.set_exception_handler(lambda _loop, context: loop_errors.append(context))
            connection = SimpleNamespace(
                user=SimpleNamespace(is_admin=True),
                subscriptions={},
                send_result=lambda *v: results.append(v),
                send_error=lambda *v: errors.append(v),
            )

            async def executor(_method, _value):
                entered.set()
                await release.wait()
                raise RuntimeError("Private worker source marker.")

            request = {
                "id": 1,
                "type": "vestahome/source_preview",
                "mode": "text",
                "source": "PRIVATE",
                "action": "preview",
            }
            task = asyncio.create_task(
                responder()(SimpleNamespace(async_add_executor_job=executor), connection, request)
            )
            await entered.wait()
            if cancel:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertFalse(errors)
                self.assertTrue(connection.subscriptions)
                await responder()(
                    SimpleNamespace(async_add_executor_job=executor), connection, request
                )
                self.assertEqual(errors[-1][1], "source_busy")
                errors.clear()
                release.set()
                # Drain the independent worker and its terminal callback.
                for _ in range(4):
                    await asyncio.sleep(0)
                self.assertFalse(errors)
            else:
                release.set()
                await task
                self.assertEqual(errors[-1][1], "source_unavailable")
                self.assertNotIn("Private worker source marker", str(errors))
            self.assertFalse(results)
            self.assertFalse(connection.subscriptions)
            self.assertFalse(loop_errors)

        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                self.loop.run_until_complete(verify(cancel))
