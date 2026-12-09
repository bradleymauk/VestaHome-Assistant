"""Explicit Linux candidate-lock resolution; never installs or imports HA."""

import importlib.metadata
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    if (
        platform.python_version() != toolchain["python"]
        or importlib.metadata.version("uv") != "0.13.1"
    ):
        raise ValueError("Use the reviewed Python/resolver pins.")
    destination = ROOT / "artifacts/requirements-ha-linux.candidate.lock"
    destination.parent.mkdir(parents=True, exist_ok=True)
    environment = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
    environment["UV_CACHE_DIR"] = str(ROOT / "artifacts/resolver-cache")
    command = [
        sys.executable,
        "-I",
        "-m",
        "uv",
        "--no-config",
        "pip",
        "compile",
        "requirements/requirements-ha.in",
        "--python",
        sys.executable,
        "--python-version",
        toolchain["python"],
        "--python-platform",
        "x86_64-manylinux_2_28",
        "--no-python-downloads",
        "--only-binary",
        ":all:",
        "--no-binary",
        "mock-open,pyric",
        "--generate-hashes",
        "--build-constraints",
        "requirements/requirements-build.lock",
        "--require-build-hashes",
        "--default-index",
        "https://pypi.org/simple",
        "--keyring-provider",
        "disabled",
        "--exclude-newer",
        "2026-10-15T20:57:41Z",
        "--no-header",
        "--no-annotate",
        "--output-file",
        str(destination),
    ]
    subprocess.run(
        command, cwd=ROOT, env=environment, check=True, timeout=180, stdout=subprocess.DEVNULL
    )
    print("Candidate metadata lock only; dependency review and Linux execution remain required.")


if __name__ == "__main__":
    main()
