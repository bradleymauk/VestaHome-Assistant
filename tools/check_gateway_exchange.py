"""Explicit path/hash candidate exchanges; no import, dispatch or authority proof."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_exchange import (  # noqa: E402
    matches_describe,
    matches_failure,
    matches_mutation,
    read_document,
)
from custom_components.vestahome.gateway_pairing_json import (  # noqa: E402
    _pairs,
)
from custom_components.vestahome.gateway_pairing_json import (  # noqa: E402
    read_document as read_pairing,
)
from tools.check_gateway_reconciliation import merge  # noqa: E402

SAMPLES = frozenset(
    {
        "describeRequest",
        "describeResult",
        "mutationRequest",
        "mutationResult",
        "review",
        "failurePair",
        "failureDescribe",
    }
)
CASE_FIELDS = {
    "decode": {"id", "sample", "patch", "valid"},
    "mutations": {"id", "request", "review", "response", "match"},
    "describes": {"id", "request", "response", "match"},
    "failures": {
        "id",
        "sample",
        "patch",
        "operation",
        "client",
        "challenge",
        "operationId",
        "match",
    },
}


def _edited(samples, sample, patch, pairing=False):
    if type(sample) is not str or sample not in SAMPLES:
        raise ValueError()
    data = json.dumps(merge(samples[sample], patch)).encode()
    return (read_pairing if pairing else read_document)(data)


def _actual(samples, section, case):
    if section == "decode":
        return _edited(samples, case["sample"], case["patch"]) is not None
    if section == "mutations":
        return matches_mutation(
            _edited(samples, "mutationRequest", case["request"]),
            _edited(samples, "review", case["review"], True),
            _edited(samples, "mutationResult", case["response"]),
        )
    if section == "describes":
        return matches_describe(
            _edited(samples, "describeRequest", case["request"]),
            _edited(samples, "describeResult", case["response"]),
        )
    return matches_failure(
        case["operation"],
        case["client"],
        case["challenge"],
        case["operationId"],
        _edited(samples, case["sample"], case["patch"]),
    )


def check_document(document):
    if (
        type(document) is not dict
        or set(document) != {"version", "status", "samples"} | CASE_FIELDS.keys()
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["status"] != "candidateExchangeOnly"
        or type(document["samples"]) is not dict
        or set(document["samples"]) != SAMPLES
    ):
        raise ValueError()
    samples, ids = document["samples"], set()
    for name in SAMPLES:
        if _edited(samples, name, {}, name == "review") is None:
            raise ValueError()
    for section, fields in CASE_FIELDS.items():
        cases = document[section]
        if type(cases) is not list or not 1 <= len(cases) <= 128:
            raise ValueError()
        for case in cases:
            _check_case(samples, section, fields, case, ids)
    return len(ids)


def _check_case(samples, section, fields, case, ids):
    expected = "valid" if section == "decode" else "match"
    if (
        type(case) is not dict
        or set(case) != fields
        or type(case["id"]) is not str
        or re.fullmatch(r"[a-z0-9-]{1,128}", case["id"]) is None
        or case["id"] in ids
        or type(case[expected]) is not bool
    ):
        raise ValueError()
    ids.add(case["id"])
    if _actual(samples, section, case) != case[expected]:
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
        raise SystemExit("Candidate exchange failed; no private input is reported.") from None
    print(f"Candidate exchanges passed {count} cases; not installed authority proof.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
