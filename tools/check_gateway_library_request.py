"""Opt-in independent candidate request check; no import, endpoint or lock changes."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.gateway_library_request import read_request  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    data = args.vectors.read_bytes()
    if hashlib.sha256(data).hexdigest() != args.sha256:
        raise ValueError("Candidate source hash mismatch.")
    cases = json.loads(data)["cases"]
    for case in cases:
        if (read_request(case["json"].encode("utf-8")) is not None) != case["accepted"]:
            raise ValueError("Candidate request admission mismatch.")
    print(f"Library request candidate passed {len(cases)} cases.")


if __name__ == "__main__":
    main()
