"""Guard the validation evidence itself; no real endpoints or credentials."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import validate


class ValidationTests(unittest.TestCase):
    def test_only_git_reported_absent_deletions_are_excluded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            kept = root / "kept.js"
            kept.write_bytes(b"// Kept product source.\n")
            inventory = SimpleNamespace(stdout=b"removed.js\0kept.js\0")
            deleted = SimpleNamespace(stdout=b"removed.js\0")
            with (
                patch.object(validate, "ROOT", root),
                patch.object(
                    validate.subprocess,
                    "run",
                    side_effect=lambda args, **_kwargs: (
                        deleted if "--deleted" in args else inventory
                    ),
                ),
            ):
                validate.check_text()
                kept.write_bytes(b"// Invalid line endings.\r\n")
                with self.assertRaisesRegex(ValueError, "Source text policy"):
                    validate.check_text()
                kept.write_bytes(b"// Kept product source.\n")
                deleted.stdout = b""
                with self.assertRaises(FileNotFoundError):
                    validate.check_text()
                deleted.stdout = b"removed.js\0"
                (root / "removed.js").write_bytes(b"// Recreated invalid source.\r\n")
                with self.assertRaisesRegex(ValueError, "Source text policy"):
                    validate.check_text()

    def test_only_the_exact_public_brand_icon_can_bypass_utf8_decoding(self):
        relative = "custom_components/vestahome/brand/icon.png"
        data = (validate.ROOT / relative).read_bytes()
        inventory = SimpleNamespace(stdout=(relative + "\0").encode())
        with patch.object(
            validate.subprocess,
            "run",
            side_effect=lambda args, **_kwargs: (
                SimpleNamespace(stdout=b"") if "--deleted" in args else inventory
            ),
        ):
            validate.check_text()
            with patch.object(validate.Path, "read_bytes", return_value=data[:-1]):
                with self.assertRaisesRegex(ValueError, "reviewed bytes"):
                    validate.check_text()
            inventory.stdout = b"custom_components/vestahome/brand/other.png\0"
            with patch.object(validate.Path, "read_bytes", return_value=data):
                with self.assertRaises(UnicodeDecodeError):
                    validate.check_text()

    def test_wrong_runtime_or_linter_fails_before_commands_run(self):
        with patch.object(validate.subprocess, "run") as command:
            with patch.object(validate.platform, "python_version", return_value="3.12.14"):
                with self.assertRaises(ValueError):
                    validate.check_toolchain()
            with patch.object(validate.importlib.metadata, "version", return_value="0.0.0"):
                with self.assertRaises(ValueError):
                    validate.check_toolchain()
            command.assert_not_called()

    def test_linter_and_formatter_are_required_bounded_commands(self):
        with patch.object(validate.subprocess, "run") as command:
            validate.check_toolchain()
        self.assertEqual(command.call_count, 2)
        self.assertIn("check", command.call_args_list[0].args[0])
        self.assertIn("format", command.call_args_list[1].args[0])
        self.assertIn("--check", command.call_args_list[1].args[0])
        for call in command.call_args_list:
            self.assertTrue(call.kwargs["check"])
            self.assertEqual(call.kwargs["timeout"], 60)
            self.assertEqual(call.kwargs["cwd"], validate.ROOT)

    def test_zero_tests_skips_expected_failures_and_failures_never_pass(self):
        good = dict(testsRun=1, skipped=[], expectedFailures=[], wasSuccessful=lambda: True)
        self.assertTrue(validate.passed_required_tests(SimpleNamespace(**good)))
        for change in (
            {"testsRun": 0},
            {"skipped": [("case", "reason")]},
            {"expectedFailures": [("case", "reason")]},
            {"wasSuccessful": lambda: False},
        ):
            self.assertFalse(validate.passed_required_tests(SimpleNamespace(**(good | change))))

    def test_actual_child_socket_operations_are_denied_before_network_access(self):
        code = """
import json, socket, sys
sys.path.insert(0, sys.argv[1])
from tools.validate import deny_network
sys.addaudithook(deny_network)
blocked = []
for name, operation in [('socket', socket.socket),
                        ('dns', lambda: socket.getaddrinfo('example.invalid', 80))]:
    try:
        operation()
    except PermissionError:
        blocked.append(name)
print(json.dumps(blocked))
"""
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        child = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", code, str(validate.ROOT)],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
            env=environment,
        )
        self.assertEqual(json.loads(child.stdout), ["socket", "dns"])

    def test_workflow_keeps_pinned_actions_same_gate_and_safe_permissions(self):
        workflow = (validate.ROOT / ".github/workflows/validation.yml").read_text(encoding="utf-8")
        uses = re.findall(r"uses: ([^\s]+)", workflow)
        self.assertGreaterEqual(len(uses), 9)
        self.assertTrue(all(re.fullmatch(r"actions/[a-z-]+@[a-f0-9]{40}", item) for item in uses))
        for required in (
            "contents: read",
            "persist-credentials: false",
            "timeout-minutes: 10",
            "python-version-file: .python-version",
            "--require-hashes",
            "--no-deps",
            "--only-binary=:all:",
            "python -B -W error tools/validate.py --shard",
            "ubuntu-24.04",
            "windows-2025",
        ):
            self.assertIn(required, workflow)
        self.assertNotIn("webkit-prerequisite-inventory", validate.parse_workflow(workflow)["jobs"])
        self.assertEqual(
            set(validate.parse_workflow(workflow)["jobs"]),
            {
                "offline-frontend",
                "offline-foundation",
                "foundation-complete",
                "library-scale",
                "isolated-ha-runtime",
                "isolated-ha-browser",
            },
        )

    def test_requirements_are_exactly_the_reviewed_zero_dependency_tools(self):
        toolchain = json.loads((validate.ROOT / "toolchain.json").read_text(encoding="utf-8"))
        lock = (validate.ROOT / "requirements/requirements-dev.lock").read_text(encoding="utf-8")
        declarations = [
            line.strip()
            for line in lock.splitlines()
            if line and not line.startswith("#") and not line.strip().startswith("--hash")
        ]
        self.assertEqual(
            declarations,
            ["ruff==" + toolchain["ruff"] + " \\", "PyYAML==" + toolchain["pyyaml"] + " \\"],
        )
        self.assertEqual(len(re.findall(r"--hash=sha256:[a-f0-9]{64}", lock)), 4)

    def test_workflow_yaml_parser_rejects_the_actual_prejob_failure(self):
        with self.assertRaises(ValueError):
            validate.parse_workflow(
                "on: push\njobs:\n  check:\n    run: pip --only-binary=:all: --no-deps\n"
            )
        workflow = (validate.ROOT / ".github/workflows/validation.yml").read_text(encoding="utf-8")
        parsed = validate.parse_workflow(workflow)
        self.assertIn("push", parsed["on"])
        self.assertIn("offline-foundation", parsed["jobs"])
        self.assertEqual(
            parsed["jobs"]["offline-foundation"]["strategy"]["matrix"]["shard"], ["1", "2"]
        )
        self.assertEqual(parsed["jobs"]["foundation-complete"]["needs"], "offline-foundation")

    def test_python_bootstrap_requires_hash_before_extraction_or_execution(self):
        script = (validate.ROOT / "tools/bootstrap_windows.ps1").read_text(encoding="utf-8")
        self.assertLess(script.index("Get-FileHash"), script.index("Expand-Archive"))
        self.assertLess(script.index("Expand-Archive"), script.index("$actualVersion = & $python"))
        for required in (
            "--require-hashes",
            "--only-binary=:all:",
            "--no-deps",
            "Partial runtime directory exists",
            "artifacts/tooling",
        ):
            self.assertIn(required, script)
