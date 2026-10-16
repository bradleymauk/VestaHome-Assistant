"""Separate disposable Linux HTTP gate, never the owner's HA or network."""

import importlib.metadata
import sys
import tempfile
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


def main():
    check_environment()
    report = check_frontend_review()
    if importlib.metadata.version(report["name"]) != report["version"]:
        raise ValueError("Install the reviewed HA frontend asset wheel first.")
    configure_upstream_warning_filter()
    root = ROOT / "artifacts/ha-frontend-tests"
    root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    sys.addaudithook(LoopbackPolicy())
    return run_required_tests("pytest-ha-frontend.ini", "tests_ha_frontend", temporary)


if __name__ == "__main__":
    raise SystemExit(main())
