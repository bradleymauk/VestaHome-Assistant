"""Independently pinned owned-merge evidence; existing contract pins are unchanged."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def import_or_check(source=None):
    pin = json.loads(
        (ROOT / "contracts/locks/owned-merge-contracts.lock.json").read_text(encoding="utf-8")
    )
    checked = []
    for relative, expected in pin["files"].items():
        if relative not in {
            "spec/test-vectors/owned-merge-names-v1.json",
            "spec/owned-merge-v1.json",
            "spec/owned-merge-metadata-v2.json",
            "spec/test-vectors/owned-merge-schedule-clocks-v1.json",
        }:
            raise ValueError("unsupported_owned_merge_contract")
        destination = ROOT / "contracts" / relative
        path = destination if source is None else source / relative
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("owned_merge_contract_mismatch")
        checked.append((destination, data))
    if source is not None:
        for destination, data in checked:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check and args.source is None:
        parser.error("--source is required for an explicit import")
    import_or_check(None if args.check else args.source)


if __name__ == "__main__":
    main()
