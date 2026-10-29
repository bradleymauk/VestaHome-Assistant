"""Compare independent role rules with explicitly hash-bound parent vectors."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.connected_access import (  # noqa: E402
    Principal,
    Resource,
    evaluate,
)


def check(path, digest):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("role_vector_digest_mismatch")
    vectors = json.loads(data)
    if vectors["version"] != 1 or vectors["privacyBoundary"] != "presentation":
        raise ValueError("unsupported_role_vectors")
    count = 0
    for case in vectors["cases"]:
        row = case["resource"]
        resource = Resource(
            row["kind"], row["owner"], row["private"], row["deleted"], row["catalogAsset"]
        )
        for role, expected in case["expected"].items():
            controller = role == "Controller"
            principal = Principal(
                None if controller else vectors["group"],
                "User" if controller else role,
                controller=controller,
            )
            if evaluate(principal, case["action"], resource) != expected:
                raise ValueError("role_vector_mismatch: " + case["id"] + "/" + role)
            unavailable = Principal(principal.group, principal.role, False, controller)
            if evaluate(unavailable, case["action"], resource) != "Denied":
                raise ValueError("unavailable_role_granted_access")
            count += 1
    if not count:
        raise ValueError("empty_role_vectors")
    print(
        f"Connected role vectors: {count} decisions and {count} unavailable-policy denials passed."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", required=True)
    parser.add_argument("--sha256", required=True)
    arguments = parser.parse_args()
    check(arguments.vectors, arguments.sha256)
