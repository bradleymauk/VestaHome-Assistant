"""Explicit optional asset install into the already reviewed disposable Linux venv."""

import importlib.metadata
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.bootstrap_ha import check_review  # noqa: E402 - Script-root bootstrap.
from tools.review_ha_lock import read_pins  # noqa: E402 - Script-root bootstrap.


def check_frontend_review():
    report = json.loads((ROOT / "docs/ha-frontend-dependency.json").read_text(encoding="utf-8"))
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    pins = read_pins(
        (ROOT / "requirements/requirements-ha-frontend.lock").read_text(encoding="utf-8")
    )
    if (
        report["schemaVersion"] != 1
        or report["homeassistantBaseline"] != toolchain["homeassistantBaseline"]
        or report["name"] != "home-assistant-frontend"
        or report["requirements"]
        or report["vulnerabilities"]
        or report["licenseExpression"] != "Apache-2.0"
        or not report["artifact"]["filename"].endswith("-py3-none-any.whl")
        or pins
        != {
            report["name"]: {"version": report["version"], "hashes": {report["artifact"]["sha256"]}}
        }
    ):
        raise ValueError("Re-review frontend assets for changed pins, graph or advisories.")
    return report


def install_supplement(lock_name):
    """Install a caller-reviewed supplementary lock, never resolve new dependencies."""
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or platform.python_version() != toolchain["python"]
        or importlib.metadata.version("uv") != "0.13.1"
    ):
        raise ValueError("Use pinned Python/uv on disposable Linux x64 only.")
    check_review()
    destination = ROOT / "artifacts/ha-env/bin/python"
    if not destination.is_file():
        raise ValueError("Prepare the reviewed base HA environment first.")
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "uv",
            "--no-config",
            "pip",
            "install",
            "--python",
            str(destination),
            "--require-hashes",
            "--only-binary",
            ":all:",
            "--no-deps",
            "--no-python-downloads",
            "--default-index",
            "https://pypi.org/simple",
            "--keyring-provider",
            "disabled",
            "--strict",
            "-r",
            lock_name,
        ],
        cwd=ROOT,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(ROOT / "artifacts/ha-build-home"),
            "UV_CACHE_DIR": str(ROOT / "artifacts/ha-uv-cache"),
        },
        check=True,
        timeout=180,
    )


def main():
    check_frontend_review()
    install_supplement("requirements/requirements-ha-frontend.lock")
    print("Reviewed frontend assets installed in disposable Linux venv; no HA server started.")


if __name__ == "__main__":
    main()
