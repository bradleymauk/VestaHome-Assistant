"""Paired old/streamed startup validation using owned disposable stores only."""

import json
import sys
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import library_validation_items
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_validation import _rows
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def point_validation(records, check_deadline, rank):
    for (identity,) in _rows(records.connection, "SELECT id FROM items"):
        check_deadline()
        if records.item(identity).order > rank:
            raise LibraryStorageError("invalid_library_store")


def measure(count):
    fixture = Fixture(count)
    scan = library_validation_items.validate_items
    connect = LibraryDatabase._connect
    selects = 0

    def opened(owner, *args, **kwargs):
        connection = connect(owner, *args, **kwargs)

        def trace(statement):
            nonlocal selects
            selects += int(statement.startswith("SELECT"))

        connection.set_trace_callback(trace)
        return connection

    samples = {"point": [], "scan": []}
    counts = {"point": [], "scan": []}
    expected = None
    try:
        for index in range(6):
            order = ("point", "scan") if index % 2 == 0 else ("scan", "point")
            for mode in order:
                _immutable_baseline.cache_clear()
                selects = 0
                owner = InstallationRepository(
                    fixture.repository.database._path, connected_fresh=True
                )
                with (
                    patch.object(
                        library_validation_items,
                        "validate_items",
                        point_validation if mode == "point" else scan,
                    ),
                    patch.object(LibraryDatabase, "_connect", opened),
                ):
                    started = perf_counter()
                    actual = owner.validate_startup()
                    elapsed = (perf_counter() - started) * 1000
                expected = actual if expected is None else expected
                if actual != expected:
                    raise AssertionError("Startup metadata changed between paired validators.")
                samples[mode].append(elapsed)
                counts[mode].append(selects)
        return dict(
            boards=count,
            rotations=count // 2,
            samples_ms=samples,
            median_ms={key: median(value) for key, value in samples.items()},
            selects=counts,
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps([measure(count) for count in (400, 2500)], indent=2))


if __name__ == "__main__":
    main()
