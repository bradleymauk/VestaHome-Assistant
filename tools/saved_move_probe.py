"""Compare Saved move commands on disposable HA storage, without client or LAN time."""

import argparse
import json
import sys
from contextlib import ExitStack, closing, contextmanager, nullcontext
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import connected_role_rows, connected_role_store
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.rotation_bulk_probe import RotationProfile
from tools.validate import deny_network


class MoveProfile(RotationProfile):
    statements = 0

    def statement_label(self, sql):
        self.statements += 1
        return super().statement_label(sql)

    @contextmanager
    def instrument(self, fixture):
        # Separate file validation from row decoding. Every real check still runs.
        with ExitStack() as stack:
            stack.enter_context(super().instrument(fixture))
            for owner, name, label in (
                (connected_role_rows, "_check_path", "role.files"),
                (connected_role_store, "read_role_rows", "role.rows"),
                (fixture.roles, "_decode_rows", "role.decode"),
            ):
                stack.enter_context(
                    patch.object(owner, name, self.wrap(label, getattr(owner, name)))
                )
            yield


def destination(fixture, rotations):
    policy = fixture.request("policy")
    fields = dict(name="Move destination")
    if rotations:
        fields.update(identity=str(uuid4()), parent=ROOT_ID)
    request = dict(
        command="rotation_add_category" if rotations else "add_category",
        arguments=fields,
        generation=policy["generation"],
        collection=policy["collection"],
    )
    result = fixture.execute(fixture.request("prepare", **request), request)
    return fields["identity"] if rotations else result["references"][0][0]


def burst(fixture, product, rotations, identities, target, profile=None):
    elapsed = 0.0
    for identity in identities:
        policy = fixture.request("policy")
        detail = dict(identity=identity, **product)
        if rotations:
            detail["collection"] = policy["collection"]
        read = "rotation_get" if rotations else "get"
        row = fixture.request(read, **detail)
        if row["category_id"] == target:
            raise AssertionError("Wrong starting category")
        original = dict(
            nonce=str(uuid4()), generation=policy["generation"], collection=policy["collection"]
        )
        arguments = dict(identity=identity, revision=row["revision"], category_id=target)
        # Never include the independent exact-original check or readback in write latency.
        with profile.instrument(fixture) if profile else nullcontext():
            with profile.stage("execute.other") if profile else nullcontext():
                start = perf_counter()
                receipt = fixture.request(
                    "direct",
                    command="rotation_move" if rotations else "move",
                    policy_revision=policy["policy_revision"],
                    arguments=arguments,
                    delta=1,
                    rejections=2,
                    **product,
                    **original,
                )
                elapsed += (perf_counter() - start) * 1000
        delta = receipt.pop("delta")
        if delta["generation"] != receipt["generation"] or receipt != fixture.request(
            "reconcile_direct", **product, **original
        ):
            raise AssertionError("Missing delta or original")
        current = fixture.request(read, **detail)
        if current["category_id"] != target or int(current["revision"]) != int(row["revision"]) + 1:
            raise AssertionError("Move did not advance exactly one revision")
    return elapsed / len(identities)


def measure(product, count, pairs):
    scope = {"product": product} if product == "Note" else {}
    with closing(Fixture(146, product=product)) as fixture:
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            rotations = [
                row[0] for row in connection.execute("SELECT id FROM rotations ORDER BY id")
            ]
        cases = {
            "boards": (fixture.ids[:count], SAVED_CATEGORY_ID, destination(fixture, False)),
            "rotations": (rotations[:count], ROOT_ID, destination(fixture, True)),
        }
        results = {}
        for kind in cases:
            results[kind] = {"out": [], "back": []}
        for trial in range(pairs + 1):
            for kind in reversed(cases) if trial % 2 else cases:
                ids, root, folder = cases[kind]
                for direction, target in (("out", folder), ("back", root)):
                    cost = burst(fixture, scope, kind == "rotations", ids, target)
                    if trial:
                        results[kind][direction].append(round(cost, 4))
        for kind, (ids, _, folder) in cases.items():
            profile = MoveProfile()
            burst(fixture, scope, kind == "rotations", ids, folder, profile)
            result = results[kind]
            result["median_ms_per_write"] = {
                direction: round(median(result[direction]), 3) for direction in ("out", "back")
            }
            result["execute_calls"] = profile.statements
            result["exclusive_profile"] = profile.report()
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, choices=(3, 73), default=3)
    parser.add_argument("--pairs", type=int, choices=range(1, 6), default=5)
    args = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    report = {"count": args.count, "pairs": args.pairs}
    for product in ("Flagship", "Note"):
        report[product] = measure(product, args.count, args.pairs)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
