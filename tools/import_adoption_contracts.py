"""Explicit additive adoption pin; never refreshes existing label/resource pins."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://github.com/bradleymauk/VestaHome.git"
LOCK = "contracts/locks/adoption-contracts.lock.json"
DESCRIPTOR = "spec/home-assistant-library-adoption-v1.json"
PATHS = frozenset(
    {
        DESCRIPTOR,
        "spec/home-assistant-library-adoption.md",
        "spec/test-vectors/home-assistant-library-adoption-v1.json",
        "spec/test-vectors/home-assistant-library-adoption-negotiation-v1.json",
    }
)
GENERATED = "custom_components/vestahome/_adoption_contract.py"


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate adoption contract member.")
        result[key] = value
    return result


def descriptor(data):
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
    expected = {
        "schemaVersion": 1,
        "capability": "adopt_saved_copies",
        "version": 1,
        "wire": {
            "requestKind": "library-adoption",
            "resultKind": "library-adoption-result",
            "phases": ["prepare", "execute", "reconcile"],
        },
        "limits": {
            "maximumRequestBytes": 262144,
            "maximumResponseBytes": 262144,
            "maximumDepth": 8,
            "maximumCategories": 16,
            "maximumBoards": 32,
            "maximumReceipts": 256,
            "maximumReceiptBytes": 8192,
        },
        "logicalMessage": {"version": 1, "rows": 6, "columns": 22},
        "semantics": {
            "atomicWholeSelection": True,
            "ordering": "append-source-order-before-saved-sentinel",
            "captureTime": "source-utc-microseconds",
            "receipt": "complete-original-revision-one-stable-result",
            "recovery": "explicit-lookup-never-resend",
            "minimumBackupVersion": 3,
        },
    }
    # JSON spelling types matter: bool/float must not compare equal to integer 1.
    if (
        json.dumps(value, sort_keys=True) != json.dumps(expected, sort_keys=True)
        or b"\r" in data
        or data.startswith(b"\xef\xbb\xbf")
    ):
        raise ValueError("Unsupported adoption contract descriptor.")
    return value


def generated(data):
    value = descriptor(data)
    lines = [
        '"""Generated from authenticated adoption contracts; do not edit manually."""',
        "",
        f"VERSION = {value['version']}",
        f"CONTRACT_SHA256 = {json.dumps(hashlib.sha256(data).hexdigest())}",
        f"CAPABILITY = {json.dumps(value['capability'])}",
    ]
    return ("\n".join(lines) + "\n").encode()


def _source(source, revision):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("An exact committed revision is required.")
    contents = {}
    for path in sorted(PATHS):
        result = subprocess.run(
            ["git", "-C", str(source), "show", revision + ":" + path],
            capture_output=True,
            timeout=15,
            check=False,
        )
        if result.returncode:
            raise ValueError("Pinned adoption source blob unavailable.")
        contents[path] = result.stdout
    descriptor(contents[DESCRIPTOR])
    return contents


def authenticate(contents, lock):
    if (
        type(lock) is not dict
        or set(lock) != {"schemaVersion", "repository", "revision", "files"}
        or type(lock["schemaVersion"]) is not int
        or lock["schemaVersion"] != 1
        or lock["repository"] != SOURCE
        or type(lock["revision"]) is not str
        or re.fullmatch(r"[a-f0-9]{40}", lock["revision"]) is None
        or type(lock["files"]) is not dict
        or set(lock["files"]) != PATHS
        or set(contents) != PATHS
    ):
        raise ValueError("Invalid adoption contract lock.")
    if any(
        type(lock["files"][path]) is not str
        or hashlib.sha256(data).hexdigest() != lock["files"][path]
        for path, data in contents.items()
    ):
        raise ValueError("Adoption contract hash mismatch; no automatic pin advance.")
    descriptor(contents[DESCRIPTOR])


def _write(contents, lock):
    code = generated(contents[DESCRIPTOR])
    authenticate(contents, lock)
    for path, data in contents.items():
        destination = ROOT / "contracts" / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    (ROOT / GENERATED).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / GENERATED).write_bytes(code)
    (ROOT / LOCK).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / LOCK).write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8", newline="\n")


def pin(source, revision):
    """User-authorized pin update reads named committed blobs, never a dirty tree."""
    contents = _source(source, revision)
    lock = {
        "schemaVersion": 1,
        "repository": SOURCE,
        "revision": revision,
        "files": {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()},
    }
    _write(contents, lock)


def import_or_check(source=None):
    lock = json.loads((ROOT / LOCK).read_bytes(), object_pairs_hook=_pairs)
    contents = (
        _source(source, lock["revision"])
        if source is not None
        else {path: (ROOT / "contracts" / path).read_bytes() for path in PATHS}
    )
    authenticate(contents, lock)
    if source is not None:
        _write(contents, lock)
    elif (ROOT / GENERATED).read_bytes() != generated(contents[DESCRIPTOR]):
        raise ValueError("Generated adoption contract drifted.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--pin", action="store_true")
    args = parser.parse_args()
    if args.pin and args.source is not None and args.revision is not None and not args.check:
        pin(args.source, args.revision)
    elif args.check and args.source is None and args.revision is None and not args.pin:
        import_or_check()
    elif args.source is not None and args.revision is None and not args.check and not args.pin:
        import_or_check(args.source)
    else:
        raise ValueError("Choose explicit adoption pin/import or offline check.")
    print("Authenticated adoption contracts verified (offline).")


if __name__ == "__main__":
    main()
