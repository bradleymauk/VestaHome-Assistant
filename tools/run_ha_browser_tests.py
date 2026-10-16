"""Require a private network namespace before loading browser/HA code."""

import importlib.metadata
import os
import socket
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.bootstrap_ha_browser import browser_entries, check_browser_review  # noqa: E402
from tools.ha_loopback_policy import LoopbackPolicy  # noqa: E402
from tools.run_ha_frontend_tests import configure_frontend_warning_filter  # noqa: E402
from tools.run_ha_tests import (  # noqa: E402
    check_environment,
    configure_upstream_warning_filter,
    run_required_tests,
)


def check_namespace():
    """Python audit hooks do not propagate into driver/browser children."""
    if os.geteuid() == 0 or {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise ValueError("Browser tests require an unprivileged, loopback-only network namespace.")


def main():
    check_environment()
    check_namespace()
    report = check_browser_review()
    for package in report["packages"]:
        if importlib.metadata.version(package["name"]) != package["version"]:
            raise ValueError("Install only reviewed browser tooling first.")
    for browser in browser_entries(report):
        if not (ROOT / "artifacts/browser-bin" / browser["executable"]).is_file():
            raise ValueError("Prepare every reviewed browser binary first.")
    configure_upstream_warning_filter()
    from aiohttp.web_exceptions import NotAppKeyWarning

    configure_frontend_warning_filter(NotAppKeyWarning)
    root = ROOT / "artifacts/ha-frontend-tests"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="browser-", dir=root))
    sys.addaudithook(LoopbackPolicy())
    return run_required_tests("pytest-ha-browser.ini", "tests_ha_browser", temporary)


if __name__ == "__main__":
    raise SystemExit(main())
