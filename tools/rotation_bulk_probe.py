"""Profile sequential rotation lifecycle batches in internally owned disposable stores."""

import argparse
import json
import sys
from contextlib import ExitStack, closing, contextmanager
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import rotation_records
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.saved_rotation import SavedRotationDecoder
from tools.bulk_execution_probe import BulkProfile
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


class RotationProfile(BulkProfile):
    """Attribute codec and index churn without recording contents or SQL arguments."""

    def statement_label(self, sql):
        if sql.startswith("SELECT "):
            if "rotation_definitions" in sql:
                return "rotation.definition_read"
            if " FROM rotations " in sql:
                return "rotation.read"
        for prefix, label in (
            ("DELETE FROM rotation_sources", "rotation.sources.delete"),
            ("DELETE FROM rotation_tag_keys", "rotation.tags.delete"),
            ("INSERT INTO rotations", "rotation.write"),
            ("UPDATE rotations", "rotation.update"),
            ("INSERT INTO rotation_definitions", "rotation.definition_write"),
            ("UPDATE rotation_definitions", "rotation.definition_write"),
        ):
            if sql.startswith(prefix):
                return label
        return super().statement_label(sql)

    @contextmanager
    def instrument(self, fixture):
        with ExitStack() as stack:
            stack.enter_context(super().instrument(fixture))
            for owner, name, label in (
                (rotation_records, "read", "rotation.decode"),
                (rotation_records, "write", "rotation.full_write"),
                (rotation_json, "to_json", "rotation.encode"),
                (SavedRotationDecoder, "definition", "rotation.from_json"),
            ):
                stack.enter_context(
                    patch.object(owner, name, self.wrap(label, getattr(owner, name)))
                )
            yield


def profile_rotation_batches(size, selected, samples=3):
    """Measure exact <=64 transactions, verifying every original and final store."""
    if type(size) is not int or not 400 <= size <= 2500:
        raise ValueError("Synthetic board catalog size must be 400–2500.")
    if type(selected) is not int or not 1 <= selected <= min(200, size // 2):
        raise ValueError("Synthetic rotation selection must be 1–200 within the catalog.")
    if type(samples) is not int or not 1 <= samples <= 5:
        raise ValueError("Samples must be 1–5.")
    fixture = Fixture(size)
    commands = ("rotation_delete_selected", "rotation_restore_selected")
    profiles = {command: RotationProfile() for command in commands}
    totals = {
        command: {key: [] for key in ("prepare", "execute", "whole_sequence")}
        for command in commands
    }
    transactions = (selected + 63) // 64
    try:
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            identities = [
                row[0]
                for row in connection.execute(
                    "SELECT id FROM rotations ORDER BY id LIMIT ?", (selected,)
                )
            ]
        for measured in (False, True):
            for _sample in range(samples):
                for command in commands:
                    phase_totals = dict(prepare=0.0, execute=0.0)
                    sequence_start = perf_counter()
                    for start in range(0, selected, 64):
                        policy = fixture.request("policy")
                        batch = identities[start : start + 64]
                        with closing(
                            fixture.repository.database._connect(readonly=True)
                        ) as connection:
                            rows = connection.execute(
                                "SELECT id,revision FROM rotations WHERE id IN ("
                                + ",".join("?" for _ in batch)
                                + ") ORDER BY id",
                                batch,
                            ).fetchall()
                        request = dict(
                            command=command,
                            arguments=dict(
                                targets=[
                                    dict(identity=identity, revision=str(revision))
                                    for identity, revision in rows
                                ]
                            ),
                            generation=policy["generation"],
                            collection=policy["collection"],
                        )
                        profile = profiles[command]
                        with profile.instrument(fixture) if measured else ExitStack():
                            with profile.stage("prepare.other") if measured else ExitStack():
                                started = perf_counter()
                                prepared = fixture.request("prepare", **request)
                                phase_totals["prepare"] += (perf_counter() - started) * 1000
                            with profile.stage("execute.other") if measured else ExitStack():
                                started = perf_counter()
                                result = fixture.execute(prepared, request)
                                phase_totals["execute"] += (perf_counter() - started) * 1000
                        if (
                            result["affected"] != len(batch)
                            or int(result["generation"]) != int(policy["generation"]) + 1
                            or not result.get("delta")
                        ):
                            raise AssertionError("Sequential receipt/delta invariant failed.")
                        original = fixture.request("reconcile", token=prepared["token"])
                        if any(result[key] != value for key, value in original.items()):
                            raise AssertionError("Original recovery changed the committed result.")
                    if not measured:
                        for phase, elapsed in phase_totals.items():
                            totals[command][phase].append(elapsed)
                        totals[command]["whole_sequence"].append(
                            (perf_counter() - sequence_start) * 1000
                        )
        fixture.repository.validate_startup()
        return dict(
            boards=size,
            rotations=size // 2,
            selected=selected,
            batch_limit=64,
            transactions_per_sequence=transactions,
            samples=samples,
            commands={
                command: dict(
                    uninstrumented_median_ms={
                        phase: round(median(values), 3) for phase, values in totals[command].items()
                    },
                    exclusive_profile=profiles[command].report(),
                )
                for command in commands
            },
            original_recovery_verified=True,
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[512, 2500])
    parser.add_argument("--selections", type=int, nargs="+", default=[64, 128, 200])
    parser.add_argument("--samples", type=int, default=3)
    options = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            dict(
                kind="offline-sequential-rotation-bulk",
                note="Windows isolated stores and synthetic two-occurrence definitions; not HA ARM/server latency. Instrumented exclusive spans include wrapper overhead and are separate from plain medians.",
                cases=[
                    profile_rotation_batches(size, selected, options.samples)
                    for size in options.sizes
                    for selected in options.selections
                ],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
