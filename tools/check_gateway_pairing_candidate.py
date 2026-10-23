"""Explicit hash-bound candidate vector consumption; never imports/contracts lock.

The source may be uncommitted. This opt-in checker does not turn those bytes into
an authenticated committed contract or a production deployment permission.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_approvals import ApprovalError  # noqa: E402
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError  # noqa: E402
from custom_components.vestahome.gateway_pairing_binding import (  # noqa: E402
    PairingBinding,
    PairingReply,
)


def check_document(document):
    if (
        type(document) is not dict
        or set(document)
        != {"version", "status", "binding", "request", "reply", "transport", "cases"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["status"] != "candidateBindingOnly"
        or type(document["cases"]) is not list
        or not 1 <= len(document["cases"]) <= 128
    ):
        raise ValueError("Invalid candidate corpus.")
    ids = set()
    for case in document["cases"]:
        _check_case(document, case, ids)
    return len(ids)


def _check_case(document, case, ids):
    allowed = {
        "id",
        "begin",
        "accept",
        "retained",
        "request",
        "reply",
        "transport",
        "cancel",
        "staleCallback",
    }
    if (
        type(case) is not dict
        or not {"id", "begin", "accept", "retained"} <= case.keys()
        or case.keys() - allowed
        or type(case["id"]) is not str
        or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
        or case["id"] in ids
        or any(type(case[name]) is not bool for name in ("begin", "accept", "retained"))
        or any(name in case and case[name] is not True for name in ("cancel", "staleCallback"))
    ):
        raise ValueError("Invalid candidate case.")
    ids.add(case["id"])
    request, reply, transport = (
        _merge(document, case, name) for name in ("request", "reply", "transport")
    )
    owner = PairingBinding(**document["binding"])
    generation = owner.begin(**request)
    if bool(generation) != case["begin"]:
        raise ValueError("Candidate request mismatch.")
    response = PairingReply(**reply)
    if case.get("staleCallback") and owner.accept(generation - 1, True, True, response) != (
        False,
        False,
    ):
        raise ValueError("Obsolete callback accepted.")
    if case.get("cancel"):
        owner.cancel()
    result = owner.accept(generation, transport["protected"], transport["authenticated"], response)
    if result != (case["accept"], case["retained"]):
        raise ValueError("Candidate reply mismatch.")
    if owner.accept(generation, True, True, response) != (False, False):
        raise ValueError("Consumed candidate callback accepted twice.")


def _merge(document, case, name):
    baseline, override = document[name], case.get(name, {})
    if (
        type(baseline) is not dict
        or type(override) is not dict
        or override.keys() - baseline.keys()
    ):
        raise ValueError("Invalid candidate override.")
    return baseline | override


def read_vectors(path, expected_hash):
    with Path(path).open("rb") as stream:
        data = stream.read(128 * 1024 + 1)
    if (
        len(data) > 128 * 1024
        or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None
        or hashlib.sha256(data).hexdigest() != expected_hash
    ):
        raise ValueError("Candidate hash/budget mismatch.")

    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate candidate member.")
            result[key] = value
        return result

    return check_document(json.loads(data, object_pairs_hook=pairs))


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
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        ApprovalError,
        GatewayAuthorizationError,
    ):
        raise SystemExit(
            "Candidate pairing validation failed; no private input is reported."
        ) from None
    print(
        f"Candidate binding passed {count} transcripts; not installed pairing or permission proof."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
