"""Pinned dependency-free JS syntax/tests with denied optional Node capabilities."""

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    node = shutil.which("node")
    if node is None:
        raise ValueError("Use the exact Node release in .node-version.")
    result = subprocess.run(
        [node, "--version"], capture_output=True, text=True, check=True, timeout=10
    )
    if result.stdout.strip() != "v" + (ROOT / ".node-version").read_text().strip():
        raise ValueError("Node version does not match .node-version.")
    for source in sorted((ROOT / "custom_components/vestahome/frontend").glob("*.js")):
        subprocess.run([node, "--check", str(source)], cwd=ROOT, check=True, timeout=15)
    tests = sorted(str(path) for path in (ROOT / "tests_frontend").glob("*.test.mjs"))
    if not tests:
        raise ValueError("Frontend tests must not be empty.")
    result = subprocess.run(
        [
            node,
            "--permission",
            "--allow-fs-read=./",
            "--import",
            "./tests_frontend/isolation.mjs",
            "--test",
            "--test-isolation=none",
            "--test-reporter=tap",
            "tests_frontend/*.test.mjs",
        ],
        cwd=ROOT,
        check=True,
        timeout=60,
        capture_output=True,
        text=True,
    )
    print(result.stdout, end="")
    if result.stderr or not re.search(r"^# tests [1-9][0-9]*$", result.stdout, re.MULTILINE):
        raise ValueError("Frontend validation requires tests and no warnings.")
    for label in ("fail", "cancelled", "skipped", "todo"):
        if not re.search(rf"^# {label} 0$", result.stdout, re.MULTILINE):
            raise ValueError("Frontend validation cannot skip or omit required tests.")


if __name__ == "__main__":
    main()
