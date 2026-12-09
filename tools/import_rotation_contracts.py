"""Explicit hash-pinned rotation evidence import; existing protocol pins stay unchanged."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = frozenset(
    {
        "spec/board-rotations.md",
        "spec/test-vectors/board-rotations-v1.json",
        "spec/test-vectors/saved-rotation-metadata-v1.json",
        "spec/connected-rotation-execution-v1.md",
        "spec/test-vectors/connected-rotation-execution-v1.json",
    }
)


def import_or_check(source=None):
    pin = json.loads(
        (ROOT / "contracts/locks/rotation-contracts.lock.json").read_text(encoding="utf-8")
    )
    if pin.get("version") != 1 or set(pin.get("files", {})) != PATHS:
        raise ValueError("invalid_rotation_contract_pin")
    checked = []
    for relative, expected in pin["files"].items():
        destination = ROOT / "contracts" / relative
        path = destination if source is None else source / relative
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("rotation_contract_mismatch")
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
