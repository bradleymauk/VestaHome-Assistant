"""Explicit original-byte shared settings corpus; no ordinary imports or pin changes."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.shared_settings import SharedSettings, SharedSettingsError  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    raw = args.vectors.read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.sha256:
        raise ValueError("Shared settings source hash mismatch.")
    corpus = json.loads(raw)
    cases = corpus["cases"]
    for case in cases:
        try:
            result = SharedSettings(case["json"].encode())
            accepted = SharedSettings(result.export()) == result
        except SharedSettingsError:
            accepted = False
        if accepted != case["accepted"]:
            raise ValueError("Shared settings admission mismatch: " + case["name"])
    for case in corpus["updates"]:
        before, proposed = (
            SharedSettings(case["before"].encode()),
            SharedSettings(case["proposed"].encode()),
        )
        try:
            before.validate_update(proposed, frozenset(case["available"]), frozenset(case["zones"]))
            accepted = True
        except SharedSettingsError:
            accepted = False
        if accepted != case["accepted"]:
            raise ValueError("Shared settings update mismatch: " + case["name"])
    print(
        f"Shared settings passed {len(cases)} admission and {len(corpus['updates'])} update cases."
    )


if __name__ == "__main__":
    main()
