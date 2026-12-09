"""Explicit isolated Linux HA test install; never starts Home Assistant."""

import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.review_ha_lock import SOURCE_EXCEPTIONS, read_pins  # noqa: E402 - Script-root bootstrap.


def check_review():
    lock = (ROOT / "requirements/requirements-ha-linux.lock").read_bytes()
    report = json.loads((ROOT / "docs/ha-dependencies.json").read_text(encoding="utf-8"))
    if hashlib.sha256(lock).hexdigest() != report["lockSha256"]:
        raise ValueError("The reviewed HA lock changed.")
    pins = read_pins(lock.decode("utf-8"))
    packages = {item["name"]: item for item in report["packages"]}
    if len(packages) != len(report["packages"]) or set(packages) != set(pins):
        raise ValueError("Dependency review must cover every package exactly once.")
    for name, pin in pins.items():
        package = packages[name]
        if (
            package["version"] != pin["version"]
            or pin["hashes"] != {package["artifact"]["sha256"]}
            or package["vulnerabilities"]
        ):
            raise ValueError("Dependency review version/hash/advisory mismatch.")
        if package["sourceException"]:
            if SOURCE_EXCEPTIONS.get(name) != (pin["version"], package["artifact"]["sha256"]):
                raise ValueError("An unreviewed source build is forbidden.")
        elif not package["artifact"]["filename"].endswith(".whl"):
            raise ValueError("Binary-only dependency policy mismatch.")
    return pins


def main():
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or platform.python_version() != toolchain["python"]
        or importlib.metadata.version("uv") != "0.13.1"
    ):
        raise ValueError("Use pinned CPython and uv on Linux x64; do not install HA on Windows.")
    check_review()
    environment = {
        "PATH": "/usr/bin:/bin",
        "UV_CACHE_DIR": str(ROOT / "artifacts/ha-uv-cache"),
        "HOME": str(ROOT / "artifacts/ha-build-home"),
    }
    destination = ROOT / "artifacts/ha-env"
    if destination.exists():
        raise ValueError(
            "Use a fresh isolated HA environment; existing directories are never overwritten."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-I", "-m", "venv", "--without-pip", str(destination)],
        check=True,
        timeout=60,
        env=environment,
    )
    command = [
        sys.executable,
        "-I",
        "-m",
        "uv",
        "--no-config",
        "pip",
        "sync",
        "requirements/requirements-ha-linux.lock",
        "--python",
        str(destination / "bin/python"),
        "--require-hashes",
        "--only-binary",
        ":all:",
        "--no-binary",
        "mock-open,pyric",
        "--build-constraints",
        "requirements/requirements-build.lock",
        "--require-build-hashes",
        "--no-python-downloads",
        "--default-index",
        "https://pypi.org/simple",
        "--keyring-provider",
        "disabled",
        "--strict",
    ]
    subprocess.run(command, cwd=ROOT, env=environment, check=True, timeout=480)
    print("Isolated HA test environment prepared; Home Assistant has not been started.")


if __name__ == "__main__":
    main()
