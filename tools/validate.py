"""Offline foundation gate: pinned contracts, source hygiene and all tests."""

import ast
import importlib.metadata
import json
import platform
import subprocess
import sys
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.import_contracts import import_or_check  # noqa: E402 - Explicit script-root bootstrap.


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("Network access is forbidden in foundation validation.")


def check_toolchain():
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    if (
        platform.python_implementation() != "CPython"
        or platform.python_version() != toolchain["python"]
        or (ROOT / ".python-version").read_text(encoding="utf-8").strip() != toolchain["python"]
    ):
        raise ValueError(
            "Use the repository-pinned CPython runtime; no silent fallback is allowed."
        )
    if importlib.metadata.version("ruff") != toolchain["ruff"]:
        raise ValueError("Use the hash-locked Ruff release.")
    for arguments in (("check", "--no-cache"), ("format", "--check", "--no-cache")):
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "ruff",
                *arguments,
                "--config",
                str(ROOT / "pyproject.toml"),
                ".",
            ],
            cwd=ROOT,
            check=True,
            timeout=60,
        )


def check_text():
    inventory = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        check=True,
        timeout=15,
    )
    for relative in inventory.stdout.decode("utf-8").split("\0"):
        if not relative:
            continue
        path = ROOT / relative
        data = path.read_bytes()
        text = data.decode("utf-8")
        if (
            data.startswith(b"\xef\xbb\xbf")
            or b"\r" in data
            or not text.endswith("\n")
            or any(line.rstrip() != line for line in text.splitlines())
        ):
            raise ValueError("Source text policy failed: " + relative)
        if path.suffix == ".py":
            ast.parse(text, filename=relative)


def passed_required_tests(result):
    return (
        bool(result.testsRun)
        and result.wasSuccessful()
        and not (result.skipped or result.expectedFailures)
    )


def main():
    warnings.simplefilter("error")
    check_toolchain()
    sys.addaudithook(deny_network)
    check_text()
    import_or_check()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not passed_required_tests(result):
        return 1
    print("Offline foundation gate passed; HA/runtime/HACS/device validation not included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
