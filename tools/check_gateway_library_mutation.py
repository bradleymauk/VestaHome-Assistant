"""Opt-in hash-bound candidate check; never imports contracts or enables writes."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_library_mutation_wire import (  # noqa: E402
    read_request,
    read_response,
)
from custom_components.vestahome.gateway_pairing_json import _constant, _pairs  # noqa: E402


def check_document(data):
    value = json.loads(data, object_pairs_hook=_pairs, parse_constant=_constant)
    if (
        set(value) != {"version", "cases"}
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise ValueError("Invalid mutation candidate corpus.")
    cases = value["cases"]
    if type(cases) is not list or not cases or len(cases) > 512:
        raise ValueError("Invalid mutation candidate corpus.")
    names = set()
    for case in cases:
        if (
            type(case) is not dict
            or set(case) != {"name", "request", "response", "accepted"}
            or type(case["name"]) is not str
            or not case["name"]
            or case["name"] in names
            or type(case["accepted"]) is not bool
            or type(case["request"]) is not str
            or (case["response"] is not None and type(case["response"]) is not str)
        ):
            raise ValueError("Invalid mutation candidate case.")
        names.add(case["name"])
        request = read_request(case["request"].encode("utf-8"))
        accepted = request is not None
        if case["response"] is not None:
            if request is None:
                raise ValueError("Response case requires an admitted original request.")
            accepted = read_response(case["response"].encode("utf-8"), request) is not None
        if accepted != case["accepted"]:
            raise ValueError("Mutation candidate admission mismatch.")
    return len(cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    data = args.vectors.read_bytes()
    if hashlib.sha256(data).hexdigest() != args.sha256:
        raise ValueError("Candidate source hash mismatch.")
    count = check_document(data)
    print(f"Library mutation candidate passed {count} cases.")


if __name__ == "__main__":
    main()
