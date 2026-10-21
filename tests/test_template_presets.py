"""Starter defaults and durable lifecycle over disposable files, without HA."""

import json
import os
import re
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.template_presets import PRESETS, render_preset
from custom_components.vestahome.template_store import TemplateStore
from custom_components.vestahome.template_wire import dispatch


class TemplatePresetTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="vestahome-starters-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "templates.sqlite3"
        self.store = TemplateStore(self.path)

    def call(self, **request):
        return json.loads(dispatch(self.store, json.dumps(request)))

    def mutation(self, command, keys, **extra):
        state = self.store.snapshot()
        return self.call(
            op=command,
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation=state["generation"],
            identities=keys,
            **extra,
        )

    def test_four_wpf_defaults_have_independently_authored_centered_cells(self):
        placements = [(7, 0), (4, 3), (5, 4), (4, 2)]
        for item, (first, second) in zip(PRESETS, placements, strict=True):
            result = render_preset(item.id, {"heading": item.heading, "message": item.message})
            expected = [["Blank"] * 22 for _ in range(6)]
            for row, column, text in ((2, first, item.heading), (3, second, item.message)):
                values = [
                    {" ": "Blank", "'": "SingleQuote", "_": "QuestionMark"}.get(char, char)
                    for char in text
                ]
                expected[row][column : column + len(values)] = values
            self.assertEqual(result.message.bits, tuple(tuple(row) for row in expected))
            self.assertEqual(len(result.warnings), 4 if item.id == "be-right-back" else 0)

    def test_defaults_names_and_descriptions_match_authenticated_wpf_source(self):
        root = Path(__file__).resolve().parents[1] / "contracts/src/VestaHome.Wpf"
        source = (root / "Services/Messages/PlaygroundAssetCatalog.cs").read_text(encoding="utf-8")
        labels = (root / "Resources/Text/AppText.Playground.cs").read_text(encoding="utf-8")
        constants = dict(re.findall(r'public const string (\w+) = ("[^"\\]*");', labels))
        rows = re.findall(
            r'CreateTemplate\("([a-z-]+)", AppText\.(\w+), AppText\.(\w+),\s*'
            r'AppText\.(\w+), ("(?:[^"\\]|\\.)*")\)',
            source,
        )
        expected = [
            (
                identity,
                json.loads(constants[name]),
                json.loads(constants[category]),
                json.loads(constants[description]),
                json.loads(text),
            )
            for identity, name, category, description, text in rows
        ]
        self.assertEqual(len(expected), 4)
        self.assertEqual(
            [
                (p.id, p.name, p.category, p.description, p.heading + "\n" + p.message)
                for p in PRESETS
            ],
            expected,
        )

    def test_browsing_and_parameter_preview_never_create_or_persist_data(self):
        state = self.call(op="status")
        self.assertEqual(state["state"], "uninitialized")
        self.assertEqual(len(state["catalog"]), 4)
        result = self.call(
            op="preview",
            id="warm-welcome",
            store_id=None,
            generation=None,
            parameters={"heading": "PRIVATE PARAMETERS", "message": "{{secret}}"},
        )
        self.assertEqual(result["warning_count"], 4)
        self.assertEqual(len(result["message"]["bits"]), 6)
        self.assertFalse(self.path.exists())
        self.call(op="initialize")
        before = self.path.read_bytes()
        state = self.call(op="status")
        self.call(
            op="preview",
            id="warm-welcome",
            store_id=state["store_id"],
            generation=state["generation"],
            parameters={"heading": "PRIVATE", "message": ""},
        )
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn(b"PRIVATE", before)

    def test_initialize_is_explicit_idempotent_and_foreign_or_partial_files_never_reset(self):
        first = self.call(op="initialize")
        before = self.path.read_bytes()
        self.assertEqual(self.call(op="initialize"), first)
        self.assertEqual(self.path.read_bytes(), before)
        with closing(self.store._connection(write=True)) as connection:
            connection.execute("PRAGMA user_version=99")
        before = self.path.read_bytes()
        for op in ("status", "initialize"):
            with self.assertRaises(LibraryError):
                self.call(op=op)
        self.assertEqual(self.path.read_bytes(), before)

    def test_mutations_reopen_replay_and_bind_original_descriptor(self):
        state = self.call(op="initialize")
        request = dict(
            op="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation=state["generation"],
            identities=["warm-welcome"],
        )
        with patch.object(self.store, "_after_commit", side_effect=OSError("private reply")):
            with self.assertRaises(LibraryError):
                self.call(**request)
        self.store = TemplateStore(self.path)
        state = self.call(op="status")
        self.assertTrue(state["entries"][0]["hidden"])
        before = self.path.read_bytes()
        self.assertEqual(self.call(**request)["generation"], "1")
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "template_operation_reused"):
            self.call(**(request | {"identities": ["meeting-reminder"]}))
        self.mutation("restore", ["warm-welcome"])
        self.assertFalse(self.call(op="status")["entries"][0]["hidden"])

    def test_atomic_batch_rollback_stale_scope_and_purge_confirmation(self):
        self.call(op="initialize")
        before = self.path.read_bytes()
        with patch.object(
            self.store, "_before_commit", side_effect=sqlite3.OperationalError("private")
        ):
            with self.assertRaises(LibraryError):
                self.mutation("hide", ["warm-welcome", "meeting-reminder"])
        self.assertEqual(self.path.read_bytes(), before)
        self.mutation("hide", ["warm-welcome", "meeting-reminder"])
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "template_confirmation_required"):
            self.mutation("purge", ["warm-welcome"])
        self.assertEqual(self.path.read_bytes(), before)
        self.mutation("purge", ["warm-welcome"], confirm=True)
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "stale_templates"):
            self.mutation("restore", ["warm-welcome", "meeting-reminder"])
        self.assertEqual(self.path.read_bytes(), before)
        state = self.call(op="status")
        with self.assertRaisesRegex(LibraryError, "template_missing"):
            self.call(
                op="preview",
                id="warm-welcome",
                store_id=state["store_id"],
                generation=state["generation"],
                parameters={"heading": "A", "message": "B"},
            )

    def test_malformed_parameters_requests_and_stale_views_cannot_mutate_or_render(self):
        state = self.call(op="initialize")
        before = self.path.read_bytes()
        for payload in (
            "[]",
            "{}",
            '{"op":"status","op":"initialize"}',
            '{"op":"status","source":"private"}',
            "NaN",
            " " * 8193,
        ):
            with self.assertRaises(LibraryError):
                dispatch(self.store, payload)
        for parameters in (
            {},
            {"heading": "A", "message": "B", "source": "X"},
            {"heading": "\n", "message": ""},
            {"heading": "A" * 81, "message": ""},
            {"heading": "\ud800", "message": ""},
        ):
            with self.assertRaises(LibraryError):
                self.call(
                    op="preview",
                    id="warm-welcome",
                    store_id=state["store_id"],
                    generation=state["generation"],
                    parameters=parameters,
                )
        self.assertEqual(self.path.read_bytes(), before)
        self.mutation("hide", ["meeting-reminder"])
        with self.assertRaisesRegex(LibraryError, "stale_templates"):
            self.call(
                op="preview",
                id="warm-welcome",
                store_id=state["store_id"],
                generation="0",
                parameters={"heading": "A", "message": "B"},
            )

    def run_child(self, phase, **request):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.path.parent), TMP=str(self.path.parent))
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(Path(__file__).resolve().parents[1] / "tools/template_crash_child.py"),
                phase,
                str(self.path.parent),
            ],
            input=json.dumps(request).encode(),
            capture_output=True,
            timeout=20,
            env=environment,
        )
        self.assertEqual((child.returncode, child.stdout, child.stderr), (73, b"", b""))

    def test_abrupt_exit_before_and_after_commit_reopens_without_replaying_mutation(self):
        state = self.call(op="initialize")
        args = dict(
            command="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation=0,
            identities=["warm-welcome"],
        )
        self.run_child("before", **args)
        state = self.store.snapshot()
        self.assertEqual(state["generation"], "0")
        self.assertFalse(state["entries"][0]["hidden"])
        self.run_child("after", **args)
        state = self.store.snapshot()
        self.assertEqual(state["generation"], "1")
        self.assertTrue(state["entries"][0]["hidden"])
        before = self.path.read_bytes()
        self.assertEqual(self.store.mutate(**args)["generation"], "1")
        self.assertEqual(self.path.read_bytes(), before)

    def test_interrupted_initialization_is_retained_not_reset(self):
        self.run_child("initialize")
        self.assertTrue(self.path.exists())
        before = self.path.read_bytes()
        with self.assertRaises(LibraryError):
            self.store.initialize()
        self.assertEqual(self.path.read_bytes(), before)

    def test_receipts_are_bounded_and_evicted_originals_cannot_reexecute(self):
        state = self.call(op="initialize")
        original = dict(
            command="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation=0,
            identities=["warm-welcome"],
        )
        self.store.mutate(**original)
        for index in range(257):
            self.mutation("restore" if index % 2 == 0 else "hide", ["warm-welcome"])
        with closing(self.store._connection()) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM receipts").fetchone(), (256,))
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "stale_templates"):
            self.store.mutate(**original)
        self.assertEqual(self.path.read_bytes(), before)

    def test_parameter_overflow_returns_no_partial_board(self):
        with self.assertRaisesRegex(LibraryError, "text_overflow"):
            render_preset("warm-welcome", {"heading": "A" * 80, "message": "B" * 80})

    def test_deleted_hover_is_read_only_generation_fenced_and_cannot_load_purged_starters(self):
        self.call(op="initialize")
        self.mutation("hide", ["warm-welcome"])
        state = self.store.snapshot()
        args = dict(
            id="warm-welcome",
            store_id=state["store_id"],
            generation=state["generation"],
            parameters={"heading": "WELCOME", "message": "SYNTHETIC"},
        )
        before = self.path.read_bytes()
        preview = self.call(op="preview_deleted", **args)
        self.assertEqual(len(preview["message"]["bits"]), 6)
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "template_missing"):
            self.call(op="preview", **args)
        self.mutation("purge", ["warm-welcome"], confirm=True)
        with self.assertRaisesRegex(LibraryError, "stale_templates"):
            self.call(op="preview_deleted", **args)
        args["generation"] = self.store.snapshot()["generation"]
        with self.assertRaisesRegex(LibraryError, "template_missing"):
            self.call(op="preview_deleted", **args)
