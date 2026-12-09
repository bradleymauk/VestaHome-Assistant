"""Pinned dependency-free JS syntax/tests with denied optional Node capabilities."""

import re
import shutil
import subprocess
import sys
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
    review = (ROOT / "tests/frontend/workspace-review.html").read_text(encoding="utf-8")
    module = re.search(r'<script type="module">(.*?)</script>', review, re.DOTALL)
    if module is None:
        raise ValueError("Private review must contain its explicit module script.")
    subprocess.run(
        [node, "--input-type=module", "--check"],
        input=module.group(1).replace("__TYPING_METADATA__", "{}"),
        text=True,
        check=True,
        timeout=15,
    )
    tests = sorted(str(path) for path in (ROOT / "tests/frontend").glob("*.test.mjs"))
    if not tests:
        raise ValueError("Frontend tests must not be empty.")
    result = subprocess.run(
        [
            node,
            "--permission",
            "--allow-fs-read=./",
            "--import",
            "./tests/frontend/isolation.mjs",
            "--test",
            "--test-isolation=none",
            "--test-reporter=tap",
            "tests/frontend/*.test.mjs",
        ],
        cwd=ROOT,
        check=False,
        timeout=60,
        capture_output=True,
        text=True,
    )
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr, end="", file=sys.stderr)
        raise ValueError("Frontend tests failed; see the reported assertions above.")
    if result.stderr or not re.search(r"^# tests [1-9][0-9]*$", result.stdout, re.MULTILINE):
        raise ValueError("Frontend validation requires tests and no warnings.")
    for label in ("fail", "cancelled", "skipped", "todo"):
        if not re.search(rf"^# {label} 0$", result.stdout, re.MULTILINE):
            raise ValueError("Frontend validation cannot skip or omit required tests.")


if __name__ == "__main__":
    main()
