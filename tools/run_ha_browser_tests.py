"""Require a private network namespace before loading browser/HA code."""

import argparse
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

ENGINES = ("chromium", "firefox")
SUITES = (
    "catalog_library",
    "library",
    "library_navigation",
    "playground",
    "templates",
    "themes",
    "workspace",
)
ENGINE_ENV = "VESTAHOME_TEST_BROWSER_ENGINE"


def browser_engines():
    """Fixtures consume only the runner's explicit engine partition."""
    engine = os.environ.get(ENGINE_ENV, "all")
    if engine == "all":
        return ENGINES
    if engine not in ENGINES:
        raise ValueError("Unknown browser engine partition.")
    return (engine,)


def parse_arguments(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--engine", choices=ENGINES)
    parser.add_argument("--suite", choices=SUITES)
    return parser.parse_args(arguments)


def configure_selection(options):
    """No ambient engine or arbitrary selector may silently narrow the full gate."""
    if options.engine not in (*ENGINES, None) or options.suite not in (*SUITES, None):
        raise ValueError("Unknown browser partition.")
    os.environ[ENGINE_ENV] = options.engine or "all"
    return f"tests/ha_browser/test_{options.suite}.py" if options.suite else "tests/ha_browser"


def check_namespace():
    """Python audit hooks do not propagate into driver/browser children."""
    if os.geteuid() == 0 or {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise ValueError("Browser tests require an unprivileged, loopback-only network namespace.")


def main(arguments=None):
    options = parse_arguments(arguments)
    check_environment()
    check_namespace()
    tests = configure_selection(options)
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
    return run_required_tests("tests/pytest-ha-browser.ini", tests, temporary)


if __name__ == "__main__":
    raise SystemExit(main())
