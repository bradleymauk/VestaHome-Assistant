"""Paired point/bounded rotation admission over internally owned disposable data."""

import json
import sys
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import rotation_records, rotation_validation
from custom_components.vestahome.domain.connected_ownership import Ownership
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def point_rows(records, check):
    connection = records.connection
    for (identity,) in connection.execute("SELECT id FROM rotations"):
        check()
        value = rotation_records.read(records, identity)
        name_key = connection.execute(
            "SELECT name_key FROM rotations WHERE id=?", (identity,)
        ).fetchone()[0]
        creator, lineage = connection.execute(
            "SELECT creator,lineage FROM rotations WHERE id=?", (identity,)
        ).fetchone()
        Ownership(value.owner_group, creator, value.private, lineage)
        sources = set(
            connection.execute(
                "SELECT entry_id,source_id FROM rotation_sources WHERE rotation_id=?", (identity,)
            )
        )
        tags = set(
            connection.execute(
                "SELECT tag_key,display FROM rotation_tag_keys WHERE rotation_id=?", (identity,)
            )
        )
        if (
            name_key != comparison_key(value.name).encode("utf-8")
            or sources
            != {(str(entry.id), str(entry.board_id)) for entry in value.definition.entries}
            or tags != {(tag.key, tag.display) for tag in value.tags.tags}
        ):
            raise LibraryStorageError("invalid_library_store")


def measure(count):
    fixture = Fixture(count)
    bounded = rotation_validation.validate_rows
    connect = LibraryDatabase._connect
    selects = 0

    def opened(owner, *args, **kwargs):
        connection = connect(owner, *args, **kwargs)

        def trace(statement):
            nonlocal selects
            selects += int(statement.startswith("SELECT"))

        connection.set_trace_callback(trace)
        return connection

    samples = {"point": [], "bounded": []}
    counts = {"point": [], "bounded": []}
    expected = None
    try:
        for index in range(6):
            order = ("point", "bounded") if index % 2 == 0 else ("bounded", "point")
            for mode in order:
                _immutable_baseline.cache_clear()
                selects = 0
                owner = InstallationRepository(
                    fixture.repository.database._path, connected_fresh=True
                )
                with (
                    patch.object(
                        rotation_validation,
                        "validate_rows",
                        point_rows if mode == "point" else bounded,
                    ),
                    patch.object(LibraryDatabase, "_connect", opened),
                ):
                    started = perf_counter()
                    actual = owner.validate_startup()
                    samples[mode].append((perf_counter() - started) * 1000)
                expected = actual if expected is None else expected
                if actual != expected:
                    raise AssertionError("Paired rotation admission changed startup metadata.")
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
