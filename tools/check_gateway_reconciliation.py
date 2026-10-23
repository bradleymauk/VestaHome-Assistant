"""Explicit path/hash candidate receipts; never imports or installed durability proof."""

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_pairing_json import (  # noqa: E402
    _object,
    _pairs,
)
from custom_components.vestahome.gateway_reconciliation import (  # noqa: E402
    matches_commit,
    read_document,
)


def merge(original, patch, depth=0):
    if type(original) is not dict or type(patch) is not dict or depth > 4:
        raise ValueError()
    result = copy.deepcopy(original)
    for name, value in patch.items():
        if name == "$omit":
            if type(value) is not list or any(type(item) is not str for item in value):
                raise ValueError()
            for field in value:
                del result[field]
        else:
            result[name] = (
                merge(result[name], value, depth + 1)
                if type(value) is dict and type(result.get(name)) is dict
                else copy.deepcopy(value)
            )
    return result


def check_document(document):
    if (
        type(document) is not dict
        or set(document) != {"version", "status", "query", "review", "response", "cases"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["status"] != "candidateReconciliationOnly"
        or type(document["cases"]) is not list
        or not 1 <= len(document["cases"]) <= 128
    ):
        raise ValueError()
    ids = set()
    for case in document["cases"]:
        _check_case(document, case, ids)
    return len(ids)


def _check_case(document, case, ids):
    if (
        type(case) is not dict
        or set(case)
        != {
            "id",
            "query",
            "review",
            "response",
            "queryValid",
            "reviewValid",
            "responseValid",
            "commit",
        }
        or type(case["id"]) is not str
        or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
        or case["id"] in ids
        or any(
            type(case[name]) is not bool
            for name in ("queryValid", "reviewValid", "responseValid", "commit")
        )
    ):
        raise ValueError()
    ids.add(case["id"])
    query = read_document(json.dumps(merge(document["query"], case["query"])).encode())
    review = _object(merge(document["review"], case["review"]))
    response = read_document(json.dumps(merge(document["response"], case["response"])).encode())
    if (
        (query is not None) != case["queryValid"]
        or (review is not None) != case["reviewValid"]
        or (response is not None) != case["responseValid"]
        or matches_commit(query, review, response) != case["commit"]
    ):
        raise ValueError()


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
        raise SystemExit("Candidate reconciliation failed; no private input is reported.") from None
    print(f"Candidate reconciliation passed {count} cases; not installed durability proof.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
