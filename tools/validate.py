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
    if importlib.metadata.version("PyYAML") != toolchain["pyyaml"]:
        raise ValueError("Use the hash-locked YAML parser release.")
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


def parse_workflow(text):
    # Lazy import keeps the socket-guard child usable without third-party sites.
    import yaml

    try:
        document = yaml.load(text, Loader=yaml.BaseLoader)
    except yaml.YAMLError:
        raise ValueError("Workflow YAML syntax is invalid.") from None
    if not isinstance(document, dict) or not document.get("on") or not document.get("jobs"):
        raise ValueError("Workflow must declare triggers and jobs.")
    return document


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
        if relative.startswith(".github/workflows/") and path.suffix in {".yaml", ".yml"}:
            parse_workflow(text)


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
    from tools.import_owned_merge_contracts import import_or_check as check_owned_merge

    check_owned_merge()
    from tools.import_rotation_contracts import import_or_check as check_rotations

    check_rotations()
    from tools.import_hashtag_contracts import import_or_check as check_hashtags

    check_hashtags()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not passed_required_tests(result):
        return 1
    print("Offline foundation gate passed; HA/runtime/HACS/device validation not included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
