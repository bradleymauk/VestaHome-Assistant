"""Explicit source/hash presence vectors; no imported contracts or network."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.discovery import matches  # noqa: E402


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
            or set(case) not in ({"id", "json", "matches"}, {"id", "hex", "matches"})
            or type(case["id"]) is not str
            or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
            or case["id"] in ids
            or type(case["matches"]) is not bool
        ):
            raise ValueError()
        ids.add(case["id"])
        text = case.get("json", case.get("hex"))
        if type(text) is not str or len(text) > 8192:
            raise ValueError()
        data = text.encode("utf-8") if "json" in case else bytes.fromhex(text)
        if matches(data) != case["matches"]:
            raise ValueError()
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
    print(f"Product presence cases: {read_vectors(args.vectors, args.sha256)}")


if __name__ == "__main__":
    main()
