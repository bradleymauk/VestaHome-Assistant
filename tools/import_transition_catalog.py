"""Hash-bound shared transition metadata; no source execution or automatic pin advance."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "spec/transitions-v1.json"
JAVASCRIPT = "custom_components/vestahome/frontend/transition-catalog.js"
PYTHON = "custom_components/vestahome/_transition_catalog.py"


def generated(data):
    document = json.loads(data)
    rows = document.get("transitions")
    if document.get("schemaVersion") != 1 or type(rows) is not list or len(rows) != 7:
        raise ValueError("Unsupported shared transition catalog.")
    strategies, codes, choices = set(), [], []
    for index, row in enumerate(rows):
        if set(row) != {"strategy", "apiCode", "name", "description"}:
            raise ValueError("Invalid shared transition row.")
        strategy, code = row["strategy"], row["apiCode"]
        if index == 0:
            if strategy is not None or code is not None:
                raise ValueError("Classic must omit API overrides.")
        elif (
            type(strategy) is not str
            or not re.fullmatch(r"[A-Z][A-Za-z]+", strategy)
            or code != re.sub(r"(?<!^)([A-Z])", r"-\1", strategy).lower()
            or strategy in strategies
        ):
            raise ValueError("Invalid shared transition strategy.")
        else:
            strategies.add(strategy)
            codes.append(code)
        if any(type(row[key]) is not str or not row[key] for key in ("name", "description")):
            raise ValueError("Invalid shared transition text.")
        choices.append(
            {"value": code or "", "name": row["name"], "description": row["description"]}
        )
    javascript = (
        "// Generated from the authenticated shared transition catalog; do not edit.\n"
        "export const TRANSITIONS=Object.freeze("
        + json.dumps(choices, ensure_ascii=True, indent=2)
        + ".map(choice=>Object.freeze(choice)));\n"
    ).encode()
    python = (
        '"""Generated from the authenticated shared transition catalog; do not edit."""\n\n'
        + "STRATEGIES = (\n"
        + "".join(f'    "{code}",\n' for code in codes)
        + ")\n"
    ).encode()
    return {JAVASCRIPT: javascript, PYTHON: python}


def import_or_check(source=None):
    lock = json.loads(
        (ROOT / "contracts/locks/transition-contracts.lock.json").read_text(encoding="utf-8")
    )
    if (
        set(lock) != {"schemaVersion", "sourcePath", "sourceKind", "sha256"}
        or type(lock["schemaVersion"]) is not int
        or lock["schemaVersion"] != 1
        or lock["sourcePath"] != SOURCE
        or lock["sourceKind"] != "reviewed-working-tree"
    ):
        raise ValueError("Invalid transition metadata pin.")
    data = ((source if source is not None else ROOT / "contracts") / SOURCE).read_bytes()
    data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != lock["sha256"]:
        raise ValueError("Shared transition hash mismatch; explicit review is required.")
    outputs = generated(data)
    if source is not None:
        outputs["contracts/" + SOURCE] = data
    for name, value in outputs.items():
        path = ROOT / name
        if source is None:
            if path.read_bytes() != value:
                raise ValueError("Generated transition metadata drifted.")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    import_or_check(parser.parse_args().source)
