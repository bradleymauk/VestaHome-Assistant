"""Require exhaustive, disjoint passing shard evidence on each supported OS."""

import json
import sys
from pathlib import Path


def verify(reports):
    for system in ("Linux", "Windows"):
        group = [report for report in reports if report["platform"] == system]
        if len(group) != 2 or {report["index"] for report in group} != {1, 2}:
            raise ValueError("Both foundation shards are required on each OS.")
        inventory = group[0]["inventory"]
        selected = []
        for report in group:
            if (
                report["count"] != 2
                or report["inventory"] != inventory
                or report["passed"] is not True
                or report["executed"] != len(report["selected"])
                or not report["selected"]
            ):
                raise ValueError("Foundation shard failed or inventories differ.")
            selected.extend(report["selected"])
        if sorted(selected) != inventory or len(set(selected)) != len(selected):
            raise ValueError("Foundation evidence omitted or duplicated tests.")


if __name__ == "__main__":
    verify([json.loads(path.read_text()) for path in Path(sys.argv[1]).rglob("shard-*.json")])
    print("Both platforms executed the complete foundation inventory with zero skips.")
