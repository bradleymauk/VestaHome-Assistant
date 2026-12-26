"""Run actual HA fixtures in an isolated Linux environment without external I/O."""

import argparse
import importlib.metadata
import json
import logging
import os
import platform
import socket
import sys
import tempfile
import warnings
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
UNIX_FAMILY = getattr(socket, "AF_UNIX", None)
sys.path.insert(0, str(ROOT))

from tools.review_ha_lock import read_pins  # noqa: E402 - Script-root bootstrap.

# Select the two required cases by node ID so a removal fails collection even
# when the companion registry and service modules still have passing tests.
NATIVE_TARGETS = (
    "tests/ha/test_native_features.py::test_playground_siblings_filter_live_events_with_both_activity_feeds_off",
    "tests/ha/test_native_features.py::test_calendar_names_follow_exact_devices_and_entry_titles",
    "tests/ha/test_native_calendar_service.py",
    "tests/ha/test_board_room_lifecycle.py",
)


def deny_network(event, arguments):
    if event == "socket.__new__" and (UNIX_FAMILY is None or arguments[1] != UNIX_FAMILY):
        raise PermissionError("Internet/network sockets are forbidden in HA tests.")
    if event in {
        "socket.connect",
        "socket.bind",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "socket.sendto",
        "socket.sendmsg",
    }:
        raise PermissionError("Network/DNS/service access is forbidden in HA tests.")


def check_environment():
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    if platform.system() != "Linux" or platform.python_version() != toolchain["python"]:
        raise ValueError("HA tests require the pinned Linux environment.")
    for name, pin in read_pins(
        (ROOT / "requirements/requirements-ha-linux.lock").read_text(encoding="utf-8")
    ).items():
        if importlib.metadata.version(name) != pin["version"]:
            raise ValueError("The installed HA test environment does not match its lock.")


def configure_upstream_warning_filter():
    # HA 2026.10.1 defines this aiohttp subclass during harness import. Its own
    # implementation, not VestaHome, triggers this known upstream deprecation.
    # Re-review on a baseline upgrade; all other warnings remain fatal.
    if (
        importlib.metadata.version("homeassistant") != "2026.10.1"
        or importlib.metadata.version("backoff") != "2.2.1"
    ):
        raise ValueError("Re-review the upstream warning exception for a new HA baseline.")
    warnings.filterwarnings(
        "ignore",
        message=r"^Inheritance class HomeAssistantApplication from web\.Application is discouraged$",
        category=DeprecationWarning,
        module=r"^homeassistant\.components\.http\.server$",
    )
    warnings.filterwarnings(
        "ignore",
        message=r"^'asyncio\.iscoroutinefunction' is deprecated and slated for removal in Python 3\.16; use inspect\.iscoroutinefunction\(\) instead$",
        category=DeprecationWarning,
        module=r"^backoff\.(?:_decorator|_async)$",
    )


def run_required_tests(configuration, tests, temporary, *, coverage=False):
    """Share fatal-warning/no-skip/file-log admission, not a network exception."""
    selections = (tests,) if isinstance(tests, str) else tests
    original_handler = logging.FileHandler.__init__

    def guarded_handler(instance, filename, *arguments, **keywords):
        if os.fspath(filename) != os.devnull:
            raise PermissionError("File logging is forbidden in HA tests.")
        return original_handler(instance, filename, *arguments, **keywords)

    coverage_env = {"COVERAGE_FILE": str(temporary / ".coverage")} if coverage else {}
    coverage_options = (
        [
            f"--cov={ROOT / 'custom_components' / 'vestahome'}",
            "--cov-branch",
            "--cov-report=term-missing",
        ]
        if coverage
        else []
    )
    with (
        patch.object(logging.FileHandler, "__init__", guarded_handler),
        patch.dict(os.environ, coverage_env),
    ):
        import pytest

        class RequiredResults:
            def pytest_sessionfinish(self, session, exitstatus):
                reporter = session.config.pluginmanager.getplugin("terminalreporter")
                if (
                    not session.testscollected
                    or reporter is None
                    or any(reporter.stats.get(kind) for kind in ("skipped", "xfailed", "xpassed"))
                ):
                    session.exitstatus = 1

        return pytest.main(
            [
                "-c",
                str(ROOT / configuration),
                "--rootdir",
                str(ROOT),
                "--basetemp",
                str(temporary),
                *coverage_options,
                *(str(ROOT / item) for item in selections),
            ],
            plugins=[RequiredResults()],
        )


def parse_arguments(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--native-attribution",
        action="store_true",
        help="Run only the BACK-078 native lifecycle fixture; all isolation and no-skip checks still apply.",
    )
    scope.add_argument(
        "--native-targets",
        action="store_true",
        help="Exercise Playground trigger routing, registry names, rooms and calendar services.",
    )
    scope.add_argument(
        "--coverage",
        action="store_true",
        help="Report native integration statement and branch coverage with the same isolation checks.",
    )
    return parser.parse_args(arguments)


def main(arguments=None):
    options = parse_arguments(arguments)
    check_environment()
    configure_upstream_warning_filter()
    root = ROOT / "artifacts/ha-tests"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    # A private Unix socketpair is required by asyncio's event-loop self-pipe.
    # No network socket, DNS, bind/connect or external Unix service is admitted.
    sys.addaudithook(deny_network)
    tests = "tests/ha"
    if options.native_attribution:
        tests = "tests/ha/test_native_attribution.py"
    elif options.native_targets:
        tests = NATIVE_TARGETS
    return run_required_tests("tests/pytest-ha.ini", tests, temporary, coverage=options.coverage)


if __name__ == "__main__":
    raise SystemExit(main())
