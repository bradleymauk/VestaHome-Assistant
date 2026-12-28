"""Check merge and Rotation snapshots offline, or promote one reviewed Windows commit."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from tools.import_contracts import ROOT, SOURCE, git_blob, require_commit

GROUPS = {
    "owned-merge": {
        "spec/test-vectors/owned-merge-names-v1.json",
        "spec/owned-merge-v1.json",
        "spec/owned-merge-metadata-v2.json",
        "spec/test-vectors/owned-merge-schedule-clocks-v1.json",
    },
    "rotation": {
        "spec/board-rotations.md",
        "spec/test-vectors/board-rotations-v1.json",
        "spec/test-vectors/saved-rotation-metadata-v1.json",
        "spec/connected-rotation-execution-v1.md",
        "spec/test-vectors/connected-rotation-execution-v1.json",
    },
}


def check_snapshots():
    contracts = ROOT / "contracts"
    pins = {}
    for group, allowed in GROUPS.items():
        path = contracts / "locks" / f"{group}-contracts.lock.json"
        pin = json.loads(path.read_text(encoding="utf-8"))
        if (
            pin.get("version") != 1
            or not isinstance(pin.get("files"), dict)
            or set(pin["files"]) != allowed
            or pin.get("source_repository", SOURCE) != SOURCE
        ):
            raise ValueError(f"Invalid {group} contract pin.")
        if "revision" in pin and (
            pin.get("source_repository") != SOURCE
            or not re.fullmatch(r"[a-f0-9]{40}", str(pin["revision"]))
        ):
            raise ValueError(f"Invalid {group} source revision.")
        for name, expected in pin["files"].items():
            data = (contracts / name).read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"Contract mismatch for {name}.")
        pins[path] = pin
    if len({pin.get("revision") for pin in pins.values()}) != 1:
        raise ValueError("Incomplete merge and Rotation snapshot promotion.")
    return pins


def refresh(source, revision):
    require_commit(source, revision)
    # Verify both groups and read every blob before replacing any reviewed evidence.
    snapshots = {}
    locks = {}
    for path, pin in check_snapshots().items():
        hashes = {}
        for name in pin["files"]:
            data = git_blob(source, revision, name).replace(b"\r\n", b"\n")
            hashes[name] = hashlib.sha256(data).hexdigest()
            if hashes[name] != pin["files"][name]:
                snapshots[ROOT / "contracts" / name] = data
        updated = {
            "version": 1,
            "source_repository": SOURCE,
            "revision": revision,
            "files": hashes,
        }
        if updated != pin:
            locks[path] = (json.dumps(updated, indent=2) + "\n").encode()
    for path, data in (snapshots | locks).items():
        path.write_bytes(data)
        print(path.relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--source", type=Path)
    parser.add_argument("--revision")
    args = parser.parse_args()
    if (args.source is None) != (args.revision is None):
        parser.error("--source and --revision must be supplied together.")
    if args.check:
        check_snapshots()
    else:
        refresh(args.source, args.revision)


if __name__ == "__main__":
    main()
