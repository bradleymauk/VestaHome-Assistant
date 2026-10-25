"""Explicit path/hash portable response cases; no contract import or live HA."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome.gateway_library_response import validate_response  # noqa: E402
from custom_components.vestahome.gateway_snapshot_stamp import decode  # noqa: E402


def read_vectors(path, expected_hash):
    with Path(path).open("rb") as stream:
        data = stream.read(512 * 1024 + 1)
    if len(data) > 512 * 1024 or hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError("Invalid portable corpus")
    fixture = json.loads(data)
    stamp = decode(json.dumps(fixture["stamp"]).encode())
    if stamp is None or fixture["version"] != 1:
        raise ValueError("Invalid portable corpus")
    ids = set()
    for case in fixture["cases"]:
        if case["id"] in ids or type(case["accepted"]) is not bool:
            raise ValueError("Invalid portable case")
        ids.add(case["id"])
        accepted = validate_response(
            case["json"].encode(), fixture["request"], case["kind"], fixture["catalog"], stamp
        )
        if accepted != case["accepted"]:
            raise ValueError("Portable response mismatch: " + case["id"])
    return len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(f"Portable response cases: {read_vectors(args.vectors, args.sha256)}")


if __name__ == "__main__":
    main()
