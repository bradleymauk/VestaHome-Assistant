"""Read-only candidate package inventory, not browser admission or installation."""

import json
import os
import platform
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def classify_packages(output, required):
    """Report exact installed amd64/all versions without treating absence as approval."""
    if (
        not required
        or len(set(required)) != len(required)
        or any(
            not isinstance(name, str) or re.fullmatch(r"[a-z0-9][a-z0-9.+-]*", name) is None
            for name in required
        )
    ):
        raise ValueError("Review the candidate's unique Ubuntu package list.")
    installed = {}
    for line in output.splitlines():
        fields = line.split("\t")
        if len(fields) != 3:
            raise ValueError("Unexpected dpkg inventory format.")
        package, status, version = fields
        name, _, architecture = package.partition(":")
        if status == "installed" and architecture in ("", "amd64") and name in required:
            if not version or name in installed:
                raise ValueError("Ambiguous installed package evidence.")
            installed[name] = version
    return {
        "installed": dict(sorted(installed.items())),
        "missing": sorted(set(required) - installed.keys()),
        "browserAdmitted": False,
    }


def main():
    if (
        platform.system() != "Linux"
        or platform.machine() != "x86_64"
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("RUNNER_OS") != "Linux"
    ):
        raise ValueError("This read-only inventory is for disposable Linux CI only.")
    candidate = json.loads((ROOT / "docs/ha-webkit-candidate.json").read_text(encoding="utf-8"))
    if candidate["status"] != "review-in-progress-not-admitted":
        raise ValueError("Reconcile candidate admission before running this inventory.")
    result = subprocess.run(
        [
            "/usr/bin/dpkg-query",
            "--show",
            "--showformat=${binary:Package}\t${db:Status-Status}\t${Version}\n",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    )
    print(
        json.dumps(classify_packages(result.stdout, candidate["requiredUbuntuPackages"]), indent=2)
    )


if __name__ == "__main__":
    main()
