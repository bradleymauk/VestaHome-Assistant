"""Offline admission checks for Linux environment tooling; no HA imports."""

import ast
import socket
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from tools import bootstrap_ha, review_ha_lock, run_ha_tests
from tools.validate import ROOT, parse_workflow


class HaEnvironmentPolicyTests(unittest.TestCase):
    def test_manual_native_ci_selection_is_narrow_and_preserves_default_gates(self):
        workflow = parse_workflow(
            (ROOT / ".github/workflows/validation.yml").read_text(encoding="utf-8")
        )
        selection = workflow["on"]["workflow_dispatch"]["inputs"]["native_attribution"]
        self.assertEqual(selection["type"], "boolean")
        self.assertEqual(selection["default"], "false")
        self.assertEqual(workflow["on"]["push"]["branches"], ["main"])
        normal = "github.event_name != 'workflow_dispatch' || inputs.native_attribution != true"
        focused = "github.event_name == 'workflow_dispatch' && inputs.native_attribution == true"
        for name in ("offline-foundation", "offline-frontend"):
            self.assertEqual(workflow["jobs"][name]["if"], normal)
        runtime = workflow["jobs"]["isolated-ha-runtime"]
        self.assertEqual(runtime["runs-on"], "ubuntu-24.04")
        commands = {step.get("run"): step for step in runtime["steps"] if "run" in step}
        self.assertNotIn("if", commands["python -B -W error tools/bootstrap_ha.py"])
        self.assertEqual(
            commands["artifacts/ha-env/bin/python -B -W error tools/run_ha_tests.py --coverage"][
                "if"
            ],
            normal,
        )
        self.assertEqual(
            commands[
                "artifacts/ha-env/bin/python -B -W error tools/run_ha_tests.py --native-attribution"
            ]["if"],
            focused,
        )
        for step in runtime["steps"]:
            if "frontend" in step.get("run", "") or "browser" in step.get("run", ""):
                self.assertEqual(step["if"], normal)
        self.assertEqual(workflow["permissions"], {"contents": "read"})

    def test_native_selections_keep_fixed_paths_and_isolation_guards(self):
        for arguments, selected in (
            ([], "tests/ha"),
            (["--coverage"], "tests/ha"),
            (["--native-attribution"], "tests/ha/test_native_attribution.py"),
            (["--native-targets"], run_ha_tests.NATIVE_TARGETS),
        ):
            with self.subTest(arguments=arguments), tempfile.TemporaryDirectory() as temporary:
                with (
                    patch.object(run_ha_tests, "ROOT", Path(temporary)),
                    patch.object(run_ha_tests, "check_environment") as environment,
                    patch.object(
                        run_ha_tests, "configure_upstream_warning_filter"
                    ) as warnings_check,
                    patch.object(run_ha_tests.sys, "addaudithook") as audit,
                    patch.object(run_ha_tests, "run_required_tests", return_value=0) as required,
                ):
                    self.assertEqual(run_ha_tests.main(arguments), 0)
                    environment.assert_called_once_with()
                    warnings_check.assert_called_once_with()
                    audit.assert_called_once_with(run_ha_tests.deny_network)
                    configuration, tests, directory = required.call_args.args
                    self.assertEqual(
                        required.call_args.kwargs, {"coverage": "--coverage" in arguments}
                    )
                    self.assertEqual((configuration, tests), ("tests/pytest-ha.ini", selected))
                    self.assertTrue(
                        directory.is_relative_to(Path(temporary) / "artifacts/ha-tests")
                    )

    def test_native_selection_does_not_bypass_wrong_platform_or_run_partial_tests(self):
        with patch.object(
            run_ha_tests, "check_environment", side_effect=ValueError("Pinned Linux required")
        ):
            with patch.object(run_ha_tests, "run_required_tests") as required:
                for option in ("--native-attribution", "--native-targets"):
                    with self.assertRaises(ValueError):
                        run_ha_tests.main([option])
                required.assert_not_called()

    def test_native_target_selection_matches_authored_fixtures_without_importing_ha(self):
        for selector in run_ha_tests.NATIVE_TARGETS:
            file, _, name = selector.partition("::")
            source = ROOT / file
            self.assertEqual(source.parent, ROOT / "tests/ha")
            tree = ast.parse(source.read_text(encoding="utf-8"))
            tests = {
                item.name
                for item in tree.body
                if isinstance(item, ast.AsyncFunctionDef) and item.name.startswith("test_")
            }
            self.assertTrue(tests, file)
            if name:
                self.assertIn(name, tests, file)

    def test_upstream_warning_exception_does_not_hide_other_warnings(self):
        with patch.object(
            run_ha_tests.importlib.metadata,
            "version",
            side_effect={"homeassistant": "2026.10.1", "backoff": "2.2.1"}.__getitem__,
        ):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                run_ha_tests.configure_upstream_warning_filter()
                warnings.warn_explicit(
                    "Inheritance class HomeAssistantApplication from web.Application is discouraged",
                    DeprecationWarning,
                    "synthetic.py",
                    156,
                    module="homeassistant.components.http.server",
                )
                warnings.warn_explicit(
                    "'asyncio.iscoroutinefunction' is deprecated and slated for removal in Python 3.16; use inspect.iscoroutinefunction() instead",
                    DeprecationWarning,
                    "synthetic.py",
                    201,
                    module="backoff._decorator",
                )
                warnings.warn_explicit(
                    "'asyncio.iscoroutinefunction' is deprecated and slated for removal in Python 3.16; use inspect.iscoroutinefunction() instead",
                    DeprecationWarning,
                    "synthetic.py",
                    11,
                    module="backoff._async",
                )
                with self.assertRaises(DeprecationWarning):
                    warnings.warn_explicit(
                        "Unrelated",
                        DeprecationWarning,
                        "synthetic.py",
                        156,
                        module="homeassistant.components.http.server",
                    )
        with patch.object(run_ha_tests.importlib.metadata, "version", return_value="future"):
            with self.assertRaises(ValueError):
                run_ha_tests.configure_upstream_warning_filter()

    def test_complete_review_covers_exact_artifact_lock(self):
        pins = bootstrap_ha.check_review()
        self.assertEqual(pins["homeassistant"]["version"], "2026.10.1")
        self.assertEqual(pins["pytest-homeassistant-custom-component"]["version"], "0.13.372")

    def test_bad_lock_shapes_never_become_environment_requirements(self):
        for text in (
            "",
            "thing>=1",
            "thing @ https://example.invalid/package.whl",
            "thing==1",
            "thing==1 \\\n    --hash=sha256:" + "a" * 64 + "\nthing==2",
        ):
            with self.assertRaises(ValueError):
                review_ha_lock.read_pins(text)

    def test_metadata_identity_cannot_redirect_or_inject_url_content(self):
        self.assertEqual(
            review_ha_lock.metadata_url("homeassistant", "2026.10.1"),
            "https://pypi.org/pypi/homeassistant/2026.10.1/json",
        )
        for name, version in (("../private", "1"), ("name", "1?secret"), ("name", "1/path")):
            with self.assertRaises(ValueError):
                review_ha_lock.metadata_url(name, version)

    def test_changed_reviewed_lock_is_rejected(self):
        original = bootstrap_ha.ROOT.joinpath(
            "requirements/requirements-ha-linux.lock"
        ).read_bytes()
        with patch("pathlib.Path.read_bytes", return_value=original + b" "):
            with self.assertRaises(ValueError):
                bootstrap_ha.check_review()

    def test_unix_eventloop_socket_is_only_creation_exception(self):
        for family in (socket.AF_INET, socket.AF_INET6):
            with self.assertRaises(PermissionError):
                run_ha_tests.deny_network("socket.__new__", (None, family, 1, 0))
        # Windows policy tests need not create an actual Unix socket.
        with patch.object(run_ha_tests, "UNIX_FAMILY", 1):
            run_ha_tests.deny_network("socket.__new__", (None, 1, 1, 0))
        for event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto"):
            with self.assertRaises(PermissionError):
                run_ha_tests.deny_network(event, ())

    def test_windows_cannot_start_linux_installer(self):
        with patch.object(bootstrap_ha.platform, "system", return_value="Windows"):
            with patch.object(bootstrap_ha.subprocess, "run") as command:
                with self.assertRaises(ValueError):
                    bootstrap_ha.main()
                command.assert_not_called()
