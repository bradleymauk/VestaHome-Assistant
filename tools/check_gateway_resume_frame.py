"""Explicit hash-bound candidate Resume vectors; no import, endpoint or grant."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_client_frame import matches_resume, read_resume  # noqa: E402
from custom_components.vestahome.gateway_pairing_json import _pairs  # noqa: E402
from tools.check_gateway_reconciliation import merge  # noqa: E402


def _edited(samples, name, patch):
    if type(name) is not str or name not in ("request", "result"):
        raise ValueError()
    return read_resume(json.dumps(merge(samples[name], patch)).encode("utf-8"))


def check_document(document):
    if (
        type(document) is not dict
        or set(document) != {"version", "status", "samples", "decode", "matches"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["status"] != "candidateResumeFrameOnly"
        or type(document["samples"]) is not dict
        or set(document["samples"]) != {"request", "result"}
    ):
        raise ValueError()
    samples, ids = document["samples"], set()
    if any(_edited(samples, name, {}) is None for name in ("request", "result")):
        raise ValueError()
    for section in ("decode", "matches"):
        cases = document[section]
        if type(cases) is not list or not 1 <= len(cases) <= 128:
            raise ValueError()
        for case in cases:
            _case(samples, section, case, ids)
    return len(ids)


def _case(samples, section, case, ids):
    fields = (
        {"id", "sample", "patch", "valid"}
        if section == "decode"
        else {"id", "request", "result", "match"}
    )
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
    actual = (
        _edited(samples, case["sample"], case["patch"]) is not None
        if section == "decode"
        else matches_resume(
            _edited(samples, "request", case["request"]), _edited(samples, "result", case["result"])
        )
    )
    if actual != case[expected]:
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
        raise SystemExit("Candidate Resume vectors failed; no private input is reported.") from None
    print(f"Candidate Resume framing passed {count} cases; not installed authority proof.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
