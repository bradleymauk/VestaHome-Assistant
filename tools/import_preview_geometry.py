"""Hash-bound Flagship presentation geometry; no execution or automatic pin advance."""

import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "spec/flagship-preview-geometry-v1.json"
JAVASCRIPT = "custom_components/vestahome/frontend/preview-geometry-profile.js"


def generated(data):
    """Validate the complete measured profile before generating inert constants."""
    profile = json.loads(data)
    fields = {
        "width",
        "height",
        "firstFaceX",
        "firstFaceY",
        "faceWidth",
        "faceHeight",
        "columnPitch",
        "rowPitch",
    }
    if (
        set(profile) != fields | {"version"}
        or type(profile["version"]) is not int
        or profile["version"] != 1
        or any(
            type(profile[key]) not in (int, float)
            or not math.isfinite(profile[key])
            or profile[key] <= 0
            for key in fields
        )
        or profile["columnPitch"] <= profile["faceWidth"]
        or profile["rowPitch"] <= profile["faceHeight"]
    ):
        raise ValueError("Invalid Flagship preview geometry profile.")
    return (
        "// Generated from the authenticated Flagship preview profile; do not edit.\n"
        "export const FLAGSHIP_PREVIEW_PROFILE=Object.freeze("
        + json.dumps(profile, ensure_ascii=True, indent=2)
        + ");\n"
    ).encode()


def import_or_check(source=None):
    lock = json.loads((ROOT / "contracts/locks/preview-geometry-contracts.lock.json").read_text())
    if (
        set(lock) != {"schemaVersion", "sourcePath", "sourceKind", "sha256"}
        or type(lock["schemaVersion"]) is not int
        or lock["schemaVersion"] != 1
        or lock["sourcePath"] != SOURCE
        or lock["sourceKind"] != "reviewed-working-tree"
    ):
        raise ValueError("Invalid Flagship preview geometry pin.")
    data = ((source if source is not None else ROOT / "contracts") / SOURCE).read_bytes()
    data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != lock["sha256"]:
        raise ValueError("Preview geometry hash mismatch; explicit review is required.")
    outputs = {JAVASCRIPT: generated(data)}
    if source is not None:
        outputs["contracts/" + SOURCE] = data
    for name, value in outputs.items():
        destination = ROOT / name
        if source is None:
            if destination.read_bytes() != value:
                raise ValueError("Generated preview geometry drifted.")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    import_or_check(parser.parse_args().source)
