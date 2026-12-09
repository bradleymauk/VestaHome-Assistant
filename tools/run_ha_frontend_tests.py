"""Separate disposable Linux HTTP gate, never the owner's HA or network."""

import importlib.metadata
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.bootstrap_ha_frontend import check_frontend_review  # noqa: E402
from tools.ha_loopback_policy import LoopbackPolicy  # noqa: E402
from tools.run_ha_tests import (  # noqa: E402
    check_environment,
    configure_upstream_warning_filter,
    run_required_tests,
)


def configure_frontend_warning_filter(category):
    """HA 2026.10.1 retains one string-key compatibility alias in HTTP setup."""
    warnings.filterwarnings(
        "ignore",
        message=r"^It is recommended to use web\.AppKey instances for keys\.\nhttps://docs\.aiohttp\.org/en/stable/web_advanced\.html#application-s-config$",
        category=category,
        module=r"^homeassistant\.components\.http\.server$",
    )
    # Pinned HA auth/const still use string Request keys; no VestaHome module
    # or unrelated aiohttp warning is exempted.
    warnings.filterwarnings(
        "ignore",
        message=r"^It is recommended to use web\.RequestKey instances for keys\.\nhttps://docs\.aiohttp\.org/en/stable/web_advanced\.html#request-s-storage$",
        category=category,
        module=r"^homeassistant\.components\.http\.(?:auth|const)$",
    )


def main():
    check_environment()
    report = check_frontend_review()
    if importlib.metadata.version(report["name"]) != report["version"]:
        raise ValueError("Install the reviewed HA frontend asset wheel first.")
    configure_upstream_warning_filter()
    from aiohttp.web_exceptions import NotAppKeyWarning

    configure_frontend_warning_filter(NotAppKeyWarning)
    root = ROOT / "artifacts/ha-frontend-tests"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    sys.addaudithook(LoopbackPolicy())
    return run_required_tests("tests/pytest-ha-frontend.ini", "tests/ha_frontend", temporary)


if __name__ == "__main__":
    raise SystemExit(main())
