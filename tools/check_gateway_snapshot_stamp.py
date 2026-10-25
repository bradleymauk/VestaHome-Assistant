"""Explicit-path/hash shared snapshot metadata cases, without imports or live HA."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome.gateway_snapshot_stamp import decode  # noqa: E402


def check_document(document):
    if (
        type(document) is not dict
        or set(document) != {"version", "cases"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or type(document["cases"]) is not list
        or not 1 <= len(document["cases"]) <= 128
    ):
        raise ValueError()
    ids = set()
    for case in document["cases"]:
        if (
            type(case) is not dict
            or set(case) not in ({"id", "json", "accepted"}, {"id", "hex", "accepted"})
            or type(case["id"]) is not str
            or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
            or case["id"] in ids
            or type(case["accepted"]) is not bool
        ):
            raise ValueError()
        ids.add(case["id"])
        value = case.get("json", case.get("hex"))
        if type(value) is not str or len(value) > 4096:
            raise ValueError()
        data = value.encode("utf-8") if "json" in case else bytes.fromhex(value)
        if (decode(data) is not None) != case["accepted"]:
            raise ValueError("Snapshot stamp vector mismatch: " + case["id"])
    return len(ids)


def read_vectors(path, expected_hash):
    with Path(path).open("rb") as stream:
        data = stream.read(128 * 1024 + 1)
    if (
        len(data) > 128 * 1024
        or type(expected_hash) is not str
        or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None
        or hashlib.sha256(data).hexdigest() != expected_hash
    ):
        raise ValueError()
    return check_document(json.loads(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(f"Snapshot stamp cases: {read_vectors(args.vectors, args.sha256)}")


if __name__ == "__main__":
    main()
