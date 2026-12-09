"""Explicit hash-authenticated hashtag evidence import; no network or existing pin refresh."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = frozenset(
    {
        "spec/library-hashtags.md",
        "spec/hashtag-characters-v1.json",
        "spec/hashtag-casefold-v1.json",
        "spec/test-vectors/library-hashtags-v1.json",
        "UNICODE-LICENSE.txt",
    }
)
RUNTIME = {
    "spec/hashtag-characters-v1.json",
    "spec/hashtag-casefold-v1.json",
    "UNICODE-LICENSE.txt",
}


def import_or_check(source=None):
    pin = json.loads(
        (ROOT / "contracts/locks/hashtag-contracts.lock.json").read_text(encoding="utf-8")
    )
    if (
        type(pin.get("version")) is not int
        or pin["version"] != 1
        or set(pin.get("files", {})) != PATHS
    ):
        raise ValueError("invalid_hashtag_contract_pin")
    checked = []
    for relative, expected in pin["files"].items():
        path = ROOT / "contracts" / relative if source is None else source / relative
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("hashtag_contract_mismatch")
        checked.append((relative, data))
    for relative, data in checked:
        if source is not None:
            target = ROOT / "contracts" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if relative in RUNTIME:
            target = ROOT / "custom_components/vestahome" / Path(relative).name
            if source is None:
                if target.read_bytes() != data:
                    raise ValueError("hashtag_runtime_contract_mismatch")
            else:
                target.write_bytes(data)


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
