"""Build a deterministic code-only development bundle after exact-commit CI."""

import argparse
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "custom_components/vestahome/"


def verify_validation(run, commit):
    if (
        not isinstance(run, dict)
        or re.fullmatch(r"[0-9a-f]{40}", commit) is None
        or run.get("head_sha") != commit
        or run.get("head_branch") != "main"
        or run.get("event") != "push"
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
        or run.get("path") != ".github/workflows/validation.yml"
        or run.get("repository", {}).get("full_name") != "bradleymauk/VestaHome-Assistant"
        or run.get("head_repository", {}).get("full_name") != "bradleymauk/VestaHome-Assistant"
        or type(run.get("id")) is not int
        or run["id"] <= 0
    ):
        raise ValueError(
            "Require successful full main-push validation of this exact source commit."
        )


def bundle_bytes(files):
    if not files or PREFIX + "manifest.json" not in files:
        raise ValueError("Integration manifest is required.")
    stream = io.BytesIO()
    checksums = {}
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(files.items()):
            parts = name.split("/")
            if (
                not name.startswith(PREFIX)
                or "\\" in name
                or any(part in {"", ".", "..", ".storage", "__pycache__"} for part in parts)
                or name.endswith((".pyc", ".pyo"))
            ):
                raise ValueError("Only tracked integration source belongs in the code bundle.")
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
            checksums[name] = hashlib.sha256(content).hexdigest()
    with zipfile.ZipFile(stream) as archive:
        if set(archive.namelist()) != set(files) or archive.testzip() is not None:
            raise ValueError("Release archive verification failed.")
    return stream.getvalue(), checksums


def git(*arguments):
    return subprocess.run(
        ["git", "-C", str(ROOT), *arguments], capture_output=True, check=True, timeout=60
    ).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation-run", type=Path, required=True)
    arguments = parser.parse_args()
    commit = git("rev-parse", "HEAD").decode().strip()
    run = json.loads(arguments.validation_run.read_text(encoding="utf-8"))
    verify_validation(run, commit)
    inventory = git("ls-tree", "-rz", commit, "--", PREFIX).split(b"\0")
    files = {}
    for record in filter(None, inventory):
        metadata, name_bytes = record.split(b"\t", 1)
        mode, kind, blob = metadata.split()
        if mode != b"100644" or kind != b"blob":
            raise ValueError("Release source must contain only regular tracked code files.")
        name = name_bytes.decode("utf-8")
        files[name] = git("cat-file", "blob", blob.decode())
    payload, checksums = bundle_bytes(files)
    destination = ROOT / "artifacts/release-bundle"
    destination.mkdir(parents=True, exist_ok=True)
    name = f"vestahome-{commit}.zip"
    with (destination / name).open("xb") as archive:
        archive.write(payload)
    manifest = {
        "sourceCommit": commit,
        "validationRun": run["id"],
        "channel": "development-code-only",
        "archive": name,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "files": checksums,
    }
    with (destination / "manifest.json").open("x", encoding="utf-8") as output:
        output.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(
        f"Verified code-only bundle: {len(files)} files; no deployment or HACS release performed."
    )


if __name__ == "__main__":
    main()
