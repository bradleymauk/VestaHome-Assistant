"""Hash-bound offline candidate JSON vectors, not imported/deployed contracts."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_pairing_json import (  # noqa: E402
    MAX_BYTES,
    _pairs,
    matches_review,
    read_document,
)


def check_document(document):
    if (
        type(document) is not dict
        or set(document) != {"version", "status", "review", "result", "cases"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["status"] != "candidateWireOnly"
        or type(document["cases"]) is not list
        or not 1 <= len(document["cases"]) <= 128
    ):
        raise ValueError()
    ids = set()
    for case in document["cases"]:
        if (
            type(case) is not dict
            or set(case) != {"id", "review", "result", "reviewValid", "resultValid", "match"}
            or type(case["id"]) is not str
            or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
            or case["id"] in ids
            or any(type(case[name]) is not bool for name in ("reviewValid", "resultValid", "match"))
        ):
            raise ValueError()
        ids.add(case["id"])
        review = read_document(_apply(document["review"], case["review"]).encode("utf-8"))
        result = read_document(_apply(document["result"], case["result"]).encode("utf-8"))
        if (
            (review is not None) != case["reviewValid"]
            or (result is not None) != case["resultValid"]
            or matches_review(review, result) != case["match"]
        ):
            raise ValueError()
    return len(ids)


def _apply(text, edits):
    if (
        type(text) is not str
        or len(text) > MAX_BYTES + 1
        or type(edits) is not list
        or len(edits) > 16
    ):
        raise ValueError()
    for edit in edits:
        if (
            type(edit) is not list
            or len(edit) != 2
            or any(type(value) is not str for value in edit)
            or not edit[0]
            or edit[0] not in text
        ):
            raise ValueError()
        if len(text) + text.count(edit[0]) * (len(edit[1]) - len(edit[0])) > MAX_BYTES + 1:
            raise ValueError()
        text = text.replace(*edit)
    return text


def read_vectors(path, expected_hash):
    with Path(path).open("rb") as stream:
        data = stream.read(128 * 1024 + 1)
    if (
        len(data) > 128 * 1024
        or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None
        or hashlib.sha256(data).hexdigest() != expected_hash
    ):
        raise ValueError()
    return check_document(json.loads(data, object_pairs_hook=_pairs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vectors", required=True)
    parser.add_argument("--sha256", required=True)
    arguments = parser.parse_args()

    def deny_network(event, _arguments):
        if event.startswith("socket."):
            raise PermissionError("Network forbidden in candidate validation.")

    sys.addaudithook(deny_network)
    try:
        count = read_vectors(arguments.vectors, arguments.sha256)
    except OSError, ValueError, TypeError, KeyError, RecursionError:
        raise SystemExit(
            "Candidate JSON validation failed; no private input is reported."
        ) from None
    print(f"Candidate JSON passed {count} cases; not installed pairing or permission proof.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
