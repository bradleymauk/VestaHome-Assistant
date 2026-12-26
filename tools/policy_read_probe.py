"""Fresh policy profiling on owned disposable stores; no paths or credentials accepted."""

import argparse
import json
import sys
from contextlib import ExitStack, contextmanager
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome import (
    connected_role_rows,
    connected_role_store,
    library_catalog_records,
    library_read_timing,
)
from custom_components.vestahome.connected_library_authority import (
    AccessContext,
    ConnectedAuthority,
)
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain import connected_access
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_database import LibraryDatabase
from tools.delete_latency_probe import Fixture, Profile, check_probe_toolchain
from tools.validate import deny_network


@contextmanager
def reference_group_parser():
    """Development-only prior algorithm for matched timing; never a runtime fallback."""

    def prior(value):
        try:
            return type(value) is str and str(UUID(value)) == value and UUID(value).int != 0
        except ValueError:
            return False

    with (
        patch.object(connected_access, "group_identity", prior),
        patch.object(connected_role_store, "group_identity", prior),
    ):
        yield


class PolicyProfile(Profile):
    """Exclusive development-only spans; production calls always run unmodified."""

    def __init__(self):
        super().__init__()
        self.phase = "policy"

    @contextmanager
    def instrument(self, fixture):
        with ExitStack() as stack:
            stack.enter_context(super().instrument(fixture))
            for owner, name, label in (
                (ConnectedAuthority, "_capture", "authority.capture"),
                (AccessContext, "verified_roles", "authority.verify"),
                (CatalogRecords, "__init__", "catalog.setup"),
                (library_catalog_records, "baseline", "catalog.baseline"),
                (ConnectedLibraryRepository, "_query", "query"),
                (library_read_timing, "encode_with", "response.encode"),
                (connected_role_rows, "_check_path", "role.filesystem_checks"),
                (connected_role_store, "read_role_rows", "role.row_snapshot"),
                (connected_role_store, "_copy_document", "role.copy"),
            ):
                stack.enter_context(
                    patch.object(owner, name, self.wrap(label, getattr(owner, name)))
                )
            stack.enter_context(
                patch.object(
                    LibraryDatabase,
                    "_metadata",
                    staticmethod(self.wrap("sql.metadata", LibraryDatabase._metadata)),
                )
            )
            stack.enter_context(
                patch.object(
                    ConnectedRoleStore,
                    "validate",
                    staticmethod(self.wrap("role.validation", ConnectedRoleStore.validate)),
                )
            )
            yield


def profile_policy(boards=128, computers=1, samples=7):
    """Verify fresh captures and exact wire results before reporting timing/counts."""
    if (
        type(boards) is not int
        or not 128 <= boards <= 2500
        or type(computers) is not int
        or not 1 <= computers <= 256
        or type(samples) is not int
        or not 1 <= samples <= 21
    ):
        raise ValueError("Bounded synthetic sizes required.")
    fixture = Fixture(boards)
    try:
        if computers > 1:

            def seed(value):
                for index in range(1, computers):
                    group = str(UUID(int=100000 + index))
                    value["groups"][group] = "User"
                    value["computers"][f"probe{index}"] = dict(
                        user=f"synthetic{index}",
                        token=f"synthetic{index}",
                        group=group,
                        approved=True,
                    )

            fixture.roles.change(fixture.roles.read()["revision"], seed, lambda: None)
        expected = fixture.request("policy")
        plain, profile = [], PolicyProfile()
        for measured in (False, True):
            with profile.instrument(fixture) if measured else ExitStack():
                for _ in range(samples):
                    with profile.stage("total") if measured else ExitStack():
                        started = perf_counter()
                        actual = fixture.request("policy")
                        if not measured:
                            plain.append((perf_counter() - started) * 1000)
                    if actual != expected:
                        raise AssertionError("Fresh policy response changed.")
        return dict(
            boards=boards,
            computers=computers,
            samples=samples,
            median_ms=round(median(plain), 3),
            exclusive_profile=profile.report(),
            fresh_policy_verified=True,
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boards", type=int, nargs="+", default=[128, 2500])
    parser.add_argument("--computers", type=int, nargs="+", default=[1, 64, 256])
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--reference-group-parser", action="store_true")
    parser.add_argument("--uncached", action="store_true")
    parser.add_argument("--copy-authority", action="store_true")
    options = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    with ExitStack() as stack:
        if options.reference_group_parser:
            stack.enter_context(reference_group_parser())
        if options.uncached:
            decode = ConnectedRoleStore._decode_rows

            def uncached_rows(store, rows):
                store._validated_rows = None
                return decode(store, rows)

            stack.enter_context(patch.object(ConnectedRoleStore, "_decode_rows", uncached_rows))
        if options.copy_authority:
            immutable_read = ConnectedRoleStore.read_authority

            def copied_read(store):
                return connected_role_store._copy_document(immutable_read(store))

            stack.enter_context(patch.object(ConnectedRoleStore, "read_authority", copied_read))
        result = dict(
            kind="offline-fresh-policy-profile",
            reference_group_parser=options.reference_group_parser,
            validated_document_cache=not options.uncached,
            copied_authority=options.copy_authority,
            note="Warm synthetic stores, exclusive spans include instrumentation overhead; no live HA latency claim.",
            cases=[
                profile_policy(boards, computers, options.samples)
                for boards in options.boards
                for computers in options.computers
            ],
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
