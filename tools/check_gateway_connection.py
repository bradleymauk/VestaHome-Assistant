"""Explicit parent response vectors; no contract import, network or runtime setup."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_connection import classify_response  # noqa: E402

STATUSES = {"Completed", "Incompatible", "InvalidMessage", "AuthenticationRejected", "Rejected"}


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
            or set(case) not in ({"id", "json", "status"}, {"id", "hex", "status"})
            or type(case["id"]) is not str
            or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
            or case["id"] in ids
            or type(case["status"]) is not str
            or case["status"] not in STATUSES
        ):
            raise ValueError()
        ids.add(case["id"])
        text = case.get("json", case.get("hex"))
        if type(text) is not str or len(text) > 8192:
            raise ValueError()
        data = text.encode("utf-8") if "json" in case else bytes.fromhex(text)
        if classify_response(data) != case["status"]:
            raise ValueError("Connection vector mismatch: " + case["id"])
    return len(ids)


def read_vectors(path, expected_hash):
    with Path(path).open("rb") as stream:
        data = stream.read(128 * 1024 + 1)
    if (
        len(data) > 128 * 1024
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
    print(f"Connection check cases: {read_vectors(args.vectors, args.sha256)}")


if __name__ == "__main__":
    main()
