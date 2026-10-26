"""Opt-in original-byte pairing inspection corpus; no imports, authority or lock changes."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_pairing_context import read_result  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    data = args.vectors.read_bytes()
    if hashlib.sha256(data).hexdigest() != args.sha256:
        raise ValueError("Candidate source hash mismatch.")
    cases = json.loads(data)["cases"]
    for case in cases:
        if (read_result(case["json"].encode(), "client-a", "challenge-a") is not None) != case[
            "accepted"
        ]:
            raise ValueError("Candidate inspection admission mismatch.")
    print(f"Pairing context candidate passed {len(cases)} cases.")


if __name__ == "__main__":
    main()
