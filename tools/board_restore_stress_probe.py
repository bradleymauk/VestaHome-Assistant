"""Offline collision, linked-original and mixed-owner restore qualification."""

import argparse
import json
import sys
from contextlib import ExitStack, closing
from dataclasses import replace
from statistics import median
from time import perf_counter
from uuid import UUID

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.graphic_catalog import parse_catalog
from tools.bulk_execution_probe import BulkProfile
from tools.delete_latency_probe import GROUP, STAMP, Fixture, check_probe_toolchain
from tools.validate import deny_network

SCENARIOS = ("duplicates", "mixed-owners", "linked-original")
PEER = str(UUID(int=901))


def run_command(fixture, command, arguments, *, delta=True):
    policy = fixture.request("policy")
    request = dict(
        command=command,
        arguments=arguments,
        generation=policy["generation"],
        collection=policy["collection"],
    )
    prepared = fixture.request("prepare", **request)
    result = fixture.request(
        "execute",
        **request,
        token=prepared["token"],
        confirmed=prepared["confirmation_required"],
        **({"delta": 1} if delta else {}),
    )
    return result


def stage(fixture, scenario, batch):
    """Fixture creation only, outside timings; never accepts a caller-owned path."""
    selected = fixture.ids[: batch if scenario != "linked-original" else batch - 2]
    with closing(fixture.repository.database._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        generation = connection.execute("SELECT generation FROM collection").fetchone()[0]
        records = ConnectedRecords(connection, generation)
        for index, identity in enumerate(selected):
            item = records.item(identity)
            records.write_item(
                replace(
                    item,
                    name=f"Linked target {index}" if scenario == "linked-original" else "Collision",
                    trashed=True,
                    deleted_utc=STAMP,
                    deleted_category_name="Saved",
                    revision=item.revision + 1,
                )
            )
            if scenario == "mixed-owners" and index % 2:
                connection.execute(
                    "UPDATE item_ownership SET owner_group=?,creator_computer='peer',private=0 WHERE id=?",
                    (PEER, identity),
                )
            elif scenario == "mixed-owners":
                connection.execute("UPDATE item_ownership SET private=1 WHERE id=?", (identity,))
        if scenario != "linked-original":
            for index in range(2 if scenario == "mixed-owners" else 1):
                identity = fixture.ids[batch + index]
                item = records.item(identity)
                records.write_item(replace(item, name="Collision", revision=item.revision + 1))
                if index:
                    connection.execute(
                        "UPDATE item_ownership SET owner_group=?,creator_computer='peer',private=0 WHERE id=?",
                        (PEER, identity),
                    )
        connection.execute("UPDATE collection SET generation=generation+1")
        connection.execute("COMMIT")
    if scenario == "linked-original":
        asset = next(
            asset
            for asset in parse_catalog(fixture.repository.text).assets
            if asset.preset_key != "FullColorSolid"
        )
        review = fixture.request("review_original", identity=asset.identity)
        message = json.loads(asset.message.to_json())
        result = run_command(fixture, "replace_original", dict(review=review, message=message))
        identity, revision = result["references"][0]
        run_command(fixture, "delete", dict(identity=identity, revision=revision))
        selected += [identity, asset.identity]
    fixture.repository.validate_startup()
    return selected


def profile_restore(count, scenario, samples=3, batch=64):
    if (
        type(count) is not int
        or not 128 <= count <= 2500
        or scenario not in SCENARIOS
        or type(samples) is not int
        or not 1 <= samples <= 5
        or type(batch) is not int
        or not 4 <= batch <= 64
    ):
        raise ValueError("Invalid isolated restore probe options.")
    fixture = Fixture(count)
    profile, totals = BulkProfile(), {"prepare": [], "execute": []}
    try:
        if scenario != "duplicates":
            roles = fixture.roles.read()

            def elevate(value):
                value["groups"][GROUP] = "Admin"
                value["groups"][PEER] = "User"
                value["computers"]["peer"] = dict(
                    user="synthetic-peer", token="synthetic-peer", group=PEER, approved=True
                )

            fixture.roles.change(roles["revision"], elevate, lambda: None)
        for measured in (False, True):
            for _sample in range(samples):
                identities = stage(fixture, scenario, batch)
                before = {
                    identity: fixture.request("get", identity=identity) for identity in identities
                }
                private_targets = sum(
                    bool(row.get("ownership") and row["ownership"]["private"])
                    for row in before.values()
                )
                if scenario == "mixed-owners" and private_targets != (batch + 1) // 2:
                    raise AssertionError("Mixed-owner fixture lacks own private targets.")
                policy = fixture.request("policy")
                arguments = dict(identities=identities, generation=policy["generation"])
                request = dict(
                    command="restore_selected",
                    arguments=arguments,
                    generation=policy["generation"],
                    collection=policy["collection"],
                )
                with profile.instrument(fixture) if measured else ExitStack():
                    with profile.stage("prepare.other") if measured else ExitStack():
                        started = perf_counter()
                        prepared = fixture.request("prepare", **request)
                        if not measured:
                            totals["prepare"].append((perf_counter() - started) * 1000)
                    with profile.stage("execute.other") if measured else ExitStack():
                        started = perf_counter()
                        result = fixture.request(
                            "execute",
                            **request,
                            token=prepared["token"],
                            confirmed=prepared["confirmation_required"],
                            delta=1,
                        )
                        if not measured:
                            totals["execute"].append((perf_counter() - started) * 1000)
                if (
                    result["affected"] != batch
                    or int(result["generation"]) != int(policy["generation"]) + 1
                ):
                    raise AssertionError("Restore receipt count/generation mismatch.")
                expected_delta = scenario != "linked-original"
                if bool(result.get("delta")) != expected_delta:
                    raise AssertionError("Unexpected delta/fallback shape.")
                if (
                    expected_delta
                    and [row["id"] for row in result["delta"]["entries"]] != identities
                ):
                    raise AssertionError("Restore delta selection changed.")
                seen = set()
                for identity in identities:
                    current = fixture.request("get", identity=identity)
                    if current["is_original"]:
                        if current["hidden"]:
                            raise AssertionError("Original remained hidden.")
                        continue
                    if (
                        current["trashed"]
                        or current["ownership"] != before[identity]["ownership"]
                        or current["message"] != before[identity]["message"]
                    ):
                        raise AssertionError("Restore changed content or ownership.")
                    key = (current["ownership"]["owner_group"], current["name"])
                    if key in seen or (
                        scenario != "linked-original"
                        and not current["name"].startswith("Collision (restored ")
                    ):
                        raise AssertionError("Recovery namespace collision.")
                    seen.add(key)
                original = fixture.request("reconcile", token=prepared["token"])
                if original != {key: value for key, value in result.items() if key != "delta"}:
                    raise AssertionError("Restore original changed.")
                replay = fixture.request(
                    "execute",
                    **request,
                    token=prepared["token"],
                    confirmed=prepared["confirmation_required"],
                )
                if replay != original:
                    raise AssertionError("Restore replay changed.")
                fixture.repository.validate_startup()
        return dict(
            boards_seeded=count,
            scenario=scenario,
            targets=batch,
            samples=samples,
            median_ms={phase: round(median(values), 3) for phase, values in totals.items()},
            exclusive_profile=profile.report(),
            originals_verified=True,
            private_targets=private_targets,
            fallback_expected=scenario == "linked-original",
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[128, 1000, 2500])
    parser.add_argument("--samples", type=int, default=3)
    options = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            dict(
                kind="offline-restore-stress",
                cases=[
                    profile_restore(size, scenario, options.samples)
                    for size in options.sizes
                    for scenario in SCENARIOS
                ],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
