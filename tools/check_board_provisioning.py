"""Hash-bound original source corpus; never imports contracts or uses a real key."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.board_provisioning import BoardProvisioning  # noqa: E402
from custom_components.vestahome.domain.shared_settings import SharedSettingsError  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vectors", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    data = args.vectors.read_bytes()
    if hashlib.sha256(data).hexdigest() != args.sha256:
        raise ValueError("Provisioning corpus hash mismatch")
    corpus = json.loads(data)
    for row in corpus["cases"]:
        try:
            BoardProvisioning(row["json"].encode())
            accepted = True
        except SharedSettingsError:
            accepted = False
        if accepted != row["accepted"]:
            raise ValueError("Provisioning admission mismatch: " + row["name"])
    for row in corpus["transitions"]:
        before = BoardProvisioning(row["before"].encode())
        try:
            after, _ = before.receive(
                row["operation"],
                row["actor"],
                row["board"],
                row["kind"],
                row["revision"],
                row["value"],
            )
            accepted = True
        except SharedSettingsError:
            accepted = False
        if accepted != row["accepted"] or accepted and after.document() != json.loads(row["after"]):
            raise ValueError("Provisioning transition mismatch: " + row["name"])
    print(
        f"Provisioning passed {len(corpus['cases'])} admission and {len(corpus['transitions'])} transition cases."
    )


if __name__ == "__main__":
    main()
