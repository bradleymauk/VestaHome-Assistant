"""Paired tag admission on disposable stores; no production path or secret input."""

import json
import sys
from contextlib import closing
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import library_tag_records
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def point_validation(records, check):
    """Previous complete item-tag admission, retained only as the comparison oracle."""
    for identity, payload in records.connection.execute("SELECT id,payload FROM item_tags"):
        check()
        tags = HashtagSet.from_json(payload)
        expected = {(tag.key, tag.display) for tag in tags.tags}
        actual = set(
            records.connection.execute(
                "SELECT tag_key,display FROM item_tag_keys WHERE id=?", (identity,)
            )
        )
        if actual != expected or (
            tags.tags and not library_tag_records.eligible(records, identity)
        ):
            raise LibraryStorageError("invalid_library_store")


def seed_tags(fixture):
    with closing(fixture.repository.database._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        records = ConnectedRecords(connection, 0)
        for index, identity in enumerate(fixture.ids):
            library_tag_records.write(records, identity, HashtagSet(("Profile", f"Tag_{index}")))
        connection.execute("COMMIT")


def measure(count):
    fixture = Fixture(count)
    try:
        seed_tags(fixture)
        scan, connect = library_tag_records.validate_item_tags, LibraryDatabase._connect
        selects = 0

        def opened(owner, *args, **kwargs):
            connection = connect(owner, *args, **kwargs)

            def trace(statement):
                nonlocal selects
                selects += int(statement.startswith("SELECT"))

            connection.set_trace_callback(trace)
            return connection

        samples, statements, expected = {"point": [], "scan": []}, {"point": [], "scan": []}, None
        for index in range(6):
            for mode in ("point", "scan") if index % 2 == 0 else ("scan", "point"):
                _immutable_baseline.cache_clear()
                selects = 0
                owner = InstallationRepository(
                    fixture.repository.database._path, connected_fresh=True
                )
                with (
                    patch.object(
                        library_tag_records,
                        "validate_item_tags",
                        point_validation if mode == "point" else scan,
                    ),
                    patch.object(LibraryDatabase, "_connect", opened),
                ):
                    started = perf_counter()
                    actual = owner.validate_startup()
                    elapsed = (perf_counter() - started) * 1000
                expected = actual if expected is None else expected
                if actual != expected:
                    raise AssertionError("Startup metadata changed between validators.")
                samples[mode].append(elapsed)
                statements[mode].append(selects)
        return dict(
            boards=count,
            rotations=count // 2,
            samples_ms=samples,
            median_ms={key: round(median(values), 3) for key, values in samples.items()},
            selects=statements,
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps([measure(count) for count in (400, 2500)], indent=2))


if __name__ == "__main__":
    main()
