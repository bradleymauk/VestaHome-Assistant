"""Independent strict ownership consumer of explicitly hash-bound parent vectors."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.connected_ownership import Ownership  # noqa: E402


def pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError("duplicate_ownership_member")
        result[key] = value
    return result


def check(path, digest):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("ownership_vector_digest_mismatch")
    vectors = json.loads(data)
    if vectors["version"] != 1 or not vectors["cases"]:
        raise ValueError("unsupported_ownership_vectors")
    for case in vectors["cases"]:
        try:
            ownership = Ownership.from_data(json.loads(case["json"], object_pairs_hook=pairs))
            if Ownership.from_data(ownership.as_data()) != ownership:
                raise ValueError("ownership_round_trip_mismatch")
        except ValueError, TypeError:
            accepted = False
        else:
            accepted = True
        if accepted != case["accepted"]:
            raise ValueError("ownership_vector_mismatch: " + case["id"])
    print(f"Connected ownership vectors: {len(vectors['cases'])} passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", required=True)
    parser.add_argument("--sha256", required=True)
    arguments = parser.parse_args()
    check(arguments.vectors, arguments.sha256)
