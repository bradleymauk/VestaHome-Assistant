"""Profile three rotation moves with fresh policy fences in disposable stores only."""

import argparse
import json
import sys
from contextlib import ExitStack, closing
from statistics import median
from time import perf_counter
from uuid import UUID

from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.rotation_bulk_probe import RotationProfile
from tools.validate import deny_network


def profile_moves(size, samples=3, *, legacy_execute_policy=False):
    """Measure sequential three-move fences and their verified original outcomes."""
    if size not in (512, 2500) or not 1 <= samples <= 5:
        raise ValueError("Use 512/2500 boards and 1–5 samples.")
    fixture = Fixture(size)
    destination = str(UUID(int=800000))
    timings = {key: [] for key in ("policy", "prepare", "execute", "reconcile")}
    profiles = RotationProfile()
    try:
        policy = fixture.request("policy")
        request = dict(
            command="rotation_add_category",
            arguments=dict(identity=destination, parent=ROOT_ID, name="Move profile"),
            generation=policy["generation"],
            collection=policy["collection"],
        )
        fixture.execute(fixture.request("prepare", **request), request)
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            identities = [
                row[0] for row in connection.execute("SELECT id FROM rotations ORDER BY id LIMIT 3")
            ]
        for measured in (False, True):
            for _sample in range(samples):
                for category in (destination, ROOT_ID):
                    totals = dict.fromkeys(timings, 0.0)

                    def call(phase, op, *, totals=totals, **fields):
                        started = perf_counter()
                        result = fixture.request(op, **fields)
                        totals[phase] += (perf_counter() - started) * 1000
                        return result

                    with profiles.instrument(fixture) if measured else ExitStack():
                        for identity in identities:
                            record = fixture.request(
                                "rotation_get", identity=identity, collection=fixture.collection
                            )
                            policy = call("policy", "policy")
                            request = dict(
                                command="rotation_move",
                                arguments=dict(
                                    identity=identity,
                                    revision=record["revision"],
                                    category_id=category,
                                ),
                                generation=policy["generation"],
                                collection=policy["collection"],
                            )
                            call("policy", "policy")  # Fresh write admission.
                            with profiles.stage("prepare.other") if measured else ExitStack():
                                prepared = call("prepare", "prepare", **request)
                            if legacy_execute_policy:
                                call("policy", "policy")  # Previous redundant client fence.
                            started = perf_counter()
                            with profiles.stage("execute.other") if measured else ExitStack():
                                result = fixture.execute(prepared, request)
                            totals["execute"] += (perf_counter() - started) * 1000
                            original = call("reconcile", "reconcile", token=prepared["token"])
                            if any(result[key] != value for key, value in original.items()):
                                raise AssertionError("Recovered original differs from commit.")
                            if not result.get("delta"):
                                raise AssertionError("Verified move delta missing.")
                            call("policy", "policy")  # Delta closing proof.
                            call("policy", "policy")  # Browser closing proof.
                            current = fixture.request(
                                "rotation_get", identity=identity, collection=fixture.collection
                            )
                            if current["category_id"] != category:
                                raise AssertionError("Move did not settle in destination.")
                        call("policy", "policy")  # One coalesced quiet observation.
                    if not measured:
                        for phase, value in totals.items():
                            timings[phase].append(value)
        fixture.repository.validate_startup()
        return dict(
            boards=size,
            moves_per_burst=3,
            policy_reads_per_burst=16 if legacy_execute_policy else 13,
            samples=samples * 2,
            uninstrumented_median_ms={
                key: round(median(values), 3) for key, values in timings.items()
            },
            exclusive_profile=profiles.report(),
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--legacy-execute-policy", action="store_true")
    args = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            {
                "kind": "offline-three-rotation-moves",
                "note": "Disposable local stores; excludes HA scheduler and LAN latency. Nested stages must not be added.",
                "results": [
                    profile_moves(
                        size, args.samples, legacy_execute_policy=args.legacy_execute_policy
                    )
                    for size in (512, 2500)
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
