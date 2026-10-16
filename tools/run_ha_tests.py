"""Run actual HA fixtures in an isolated Linux environment without external I/O."""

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
        (ROOT / "requirements-ha-linux.lock").read_text(encoding="utf-8")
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


def run_required_tests(configuration, tests, temporary):
    """Share fatal-warning/no-skip/file-log admission, not a network exception."""
    original_handler = logging.FileHandler.__init__

    def guarded_handler(instance, filename, *arguments, **keywords):
        if os.fspath(filename) != os.devnull:
            raise PermissionError("File logging is forbidden in HA tests.")
        return original_handler(instance, filename, *arguments, **keywords)

    with patch.object(logging.FileHandler, "__init__", guarded_handler):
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
                "--basetemp",
                str(temporary),
                str(ROOT / tests),
            ],
            plugins=[RequiredResults()],
        )


def main():
    check_environment()
    configure_upstream_warning_filter()
    root = ROOT / "artifacts/ha-tests"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    # A private Unix socketpair is required by asyncio's event-loop self-pipe.
    # No network socket, DNS, bind/connect or external Unix service is admitted.
    sys.addaudithook(deny_network)
    return run_required_tests("pytest-ha.ini", "tests_ha", temporary)


if __name__ == "__main__":
    raise SystemExit(main())
