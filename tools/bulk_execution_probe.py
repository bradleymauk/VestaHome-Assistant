"""Offline bulk execution stages; internally owned stores, never live paths or keys."""

import argparse
import json
import sqlite3
import sys
from contextlib import ExitStack, closing, contextmanager, nullcontext
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import (
    connected_library_delta,
    connected_library_wire,
    library_read_timing,
    library_receipts,
)
from custom_components.vestahome.connected_library_authority import (
    AccessContext,
    ConnectedAuthority,
)
from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_records import LibraryRecords
from tools.delete_latency_probe import Fixture, Profile, check_probe_toolchain
from tools.validate import deny_network

COMMANDS = (
    "delete_selected",
    "restore_selected",
    "rotation_delete_selected",
    "rotation_restore_selected",
)


class BulkProfile(Profile):
    """Development-only exclusive spans; wrappers always call the original code."""

    def statement_label(self, sql):
        if sql.startswith("UPDATE receipts SET result="):
            return "receipt.persist"
        if sql.startswith("SELECT count(*) FROM items i JOIN item_ownership o ON o.id=i.id "):
            return "board.namespace_count"
        if sql.startswith("SELECT 1 FROM items i JOIN item_ownership"):
            return "board.name_lookup"
        if sql.startswith("SELECT DISTINCT i.name_key FROM items i JOIN item_ownership"):
            return "board.name_batch"
        if sql.startswith("SELECT count(*) FROM items WHERE trashed=?"):
            return "board.position_count"
        return super().statement_label(sql)

    @contextmanager
    def instrument(self, fixture):
        with ExitStack() as stack:
            stack.enter_context(super().instrument(fixture))
            for owner, name, label in (
                (ConnectedAuthority, "_capture", "authority.capture"),
                (AccessContext, "verified_roles", "authority.check"),
                (ConnectedCommands, "admit", "authorization.admit"),
                (ConnectedCommands, "execute", "mutation"),
                (CatalogRecords, "__init__", "catalog.snapshot"),
                (LibraryRecords, "item", "board.detail"),
                (LibraryRecords, "category_state", "board.category"),
                (connected_library_wire, "parse", "request.parse"),
                (library_read_timing, "encode_with", "response.encode"),
                (library_receipts, "decode_result", "receipt.decode"),
                (connected_library_delta, "project_restores", "delta.project"),
                (connected_library_delta, "project_removals", "delta.project"),
            ):
                stack.enter_context(
                    patch.object(owner, name, self.wrap(label, getattr(owner, name)))
                )
            yield


def request_for(fixture, command, batch):
    policy = fixture.request("policy")
    if command.startswith("rotation_"):
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            rows = connection.execute(
                "SELECT id,revision FROM rotations ORDER BY id LIMIT ?", (batch,)
            ).fetchall()
        arguments = dict(
            targets=[dict(identity=identity, revision=str(revision)) for identity, revision in rows]
        )
    else:
        arguments = dict(identities=fixture.ids[:batch], generation=policy["generation"])
    return dict(
        command=command,
        arguments=arguments,
        generation=policy["generation"],
        collection=policy["collection"],
    )


def profile_bulk(count, samples=3, batch=64):
    """Compare real authorized prepare/execute and original receipts on disposable data."""
    if type(count) is not int or not 128 <= count <= 2500:
        raise ValueError("Synthetic size must be 128–2500.")
    if (
        type(samples) is not int
        or not 1 <= samples <= 5
        or type(batch) is not int
        or not 1 <= batch <= 64
    ):
        raise ValueError("Samples must be 1–5 and batch size 1–64.")
    fixture = Fixture(count)
    totals = {command: {"prepare": [], "execute": []} for command in COMMANDS}
    profiles = {command: BulkProfile() for command in COMMANDS}
    try:
        # Separate plain and instrumented runs. Each delete is followed by its
        # corresponding restore; rotation source boards remain outside the batch.
        for measured in (False, True):
            for _sample in range(samples):
                for command in COMMANDS:
                    request = request_for(fixture, command, batch)
                    profile = profiles[command]
                    with profile.instrument(fixture) if measured else ExitStack():
                        with profile.stage("prepare.other") if measured else ExitStack():
                            started = perf_counter()
                            prepared = fixture.request("prepare", **request)
                            if not measured:
                                totals[command]["prepare"].append((perf_counter() - started) * 1000)
                        with profile.stage("execute.other") if measured else ExitStack():
                            started = perf_counter()
                            result = fixture.execute(prepared, request)
                            if not measured:
                                totals[command]["execute"].append((perf_counter() - started) * 1000)
                    if (
                        type(result["affected"]) is not int
                        or result["affected"] != batch
                        or int(result["generation"]) != int(request["generation"]) + 1
                    ):
                        raise AssertionError("Bulk receipt count/generation mismatch.")
                    if not result.get("delta"):
                        raise AssertionError("Expected verified target delta is missing.")
                    original = fixture.request("reconcile", token=prepared["token"])
                    if {key: result[key] for key in original} != original:
                        raise AssertionError("Committed original changed.")
        fixture.repository.validate_startup()
        return dict(
            boards=count,
            rotations=count // 2,
            selected_per_transaction=batch,
            samples=samples,
            commands={
                command: dict(
                    uninstrumented_median_ms={
                        phase: round(median(values), 3) for phase, values in totals[command].items()
                    },
                    exclusive_profile=profiles[command].report(),
                )
                for command in COMMANDS
            },
            receipt_recovery_verified=True,
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[128, 1000, 2500])
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--uncached-mutations", action="store_true")
    options = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    with ExitStack() as stack:
        if options.uncached_mutations:
            stack.enter_context(
                patch.object(
                    ConnectedRecords, "board_mutation_read_scope", lambda _self: nullcontext()
                )
            )
        result = json.dumps(
            dict(
                kind="offline-bulk-execution-profile",
                mutation_read_cache=not options.uncached_mutations,
                sqlite=sqlite3.sqlite_version,
                note="Exclusive stages; instrumented spans include wrapper overhead. SQLite commit includes synchronization. No real network or HA storage measurement.",
                cases=[
                    profile_bulk(size, options.samples, options.batch) for size in options.sizes
                ],
            ),
            indent=2,
        )
    print(result)


if __name__ == "__main__":
    main()
