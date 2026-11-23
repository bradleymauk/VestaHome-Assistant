"""Offline foundation gate: pinned contracts, source hygiene and all tests."""

import argparse
import ast
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The rendered integration/header icons are the only admitted binary sources. Exact bytes
# keep arbitrary binary files and changed assets outside the text-source gate.
PUBLIC_BINARY_ASSETS = {
    "custom_components/vestahome/brand/icon.png": "e0ff880517fe085d083cee71b8aa69eb91bd20cb011b5c2eaa226adaa7ec578e",
    "custom_components/vestahome/frontend/icon.png": "e0ff880517fe085d083cee71b8aa69eb91bd20cb011b5c2eaa226adaa7ec578e",
}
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
    deleted = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--deleted"],
        capture_output=True,
        check=True,
        timeout=15,
    )
    removed = set(deleted.stdout.decode("utf-8").split("\0"))
    for relative in inventory.stdout.decode("utf-8").split("\0"):
        if not relative:
            continue
        path = ROOT / relative
        # Match committed-tree validation while a tracked deletion is unstaged.
        # Recreated paths still pass every normal content check.
        if relative in removed and not path.exists():
            continue
        data = path.read_bytes()
        if relative in PUBLIC_BINARY_ASSETS:
            if hashlib.sha256(data).hexdigest() != PUBLIC_BINARY_ASSETS[relative]:
                raise ValueError("Public asset differs from reviewed bytes: " + relative)
            continue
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


def test_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_cases(item)
        else:
            yield item


def partition_suite(suite, index, count):
    if not 1 <= index <= count <= 8:
        raise ValueError("Use a one-based shard within a maximum of eight.")
    cases = list(test_cases(suite))
    inventory = [case.id() for case in cases]
    if len(inventory) != len(set(inventory)):
        raise ValueError("Duplicate test IDs cannot establish complete shard coverage.")
    # Keep module fixtures together and preserve unittest discovery order.
    selected = [
        case
        for case in cases
        if int(hashlib.sha256(type(case).__module__.encode()).hexdigest(), 16) % count == index - 1
    ]
    return unittest.TestSuite(selected), sorted(inventory), sorted(case.id() for case in selected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shard", default="1/1")
    arguments = parser.parse_args()
    index, count = (int(value) for value in arguments.shard.split("/"))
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
    suite, inventory, selected = partition_suite(suite, index, count)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = passed_required_tests(result) and result.testsRun == len(selected)
    evidence = ROOT / "artifacts/foundation"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / f"shard-{index}.json").write_text(
        json.dumps(
            {
                "platform": platform.system(),
                "index": index,
                "count": count,
                "inventory": inventory,
                "selected": selected,
                "executed": result.testsRun,
                "passed": passed,
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    if not passed:
        return 1
    print("Offline foundation gate passed; HA/runtime/HACS/device validation not included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
