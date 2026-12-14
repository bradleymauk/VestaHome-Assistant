"""Paired full admission with and without bounded joined-category reuse."""

import json
import sys
from statistics import median
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import library_validation_items as scan
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.domain.library import LibraryItem
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_tag_records import BOARD_TAG_PROJECTION
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def previous_scan(records, check_deadline, rank):
    """Prior joined scan, retained only for disposable differential measurement."""
    columns = ",".join("i." + column for column in scan.ITEM_COLUMNS.split(","))
    cursor = records.connection.execute(
        f"SELECT {columns},c.id,c.name,c.revision,c.position,c.active,c.name_key,{BOARD_TAG_PROJECTION} "
        "FROM items i LEFT JOIN categories c ON c.id=i.category_id"
    )
    try:
        while batch := cursor.fetchmany(64):
            for row in batch:
                check_deadline()
                fields = records._item_fields(row[:12])
                scan.category_metadata_fields(row[12:18])
                tags = HashtagSet.from_json(row[18])
                if LibraryItem(**fields, tags=tags).order > rank:
                    raise LibraryStorageError("invalid_library_store")
    finally:
        cursor.close()


def measure(count):
    fixture = Fixture(count)
    current = scan.validate_items
    decode = scan.category_metadata_fields
    samples = {mode: [] for mode in ("before", "after")}
    admissions = {mode: [] for mode in samples}
    expected = None
    try:
        # Count separately: Mock bookkeeping must not inflate the timed baseline.
        for mode in samples:
            with (
                patch.object(
                    scan, "validate_items", previous_scan if mode == "before" else current
                ),
                patch.object(scan, "category_metadata_fields", wraps=decode) as admit,
            ):
                InstallationRepository.for_catalog_fixture(
                    fixture.repository.database._path
                ).validate_startup()
                admissions[mode] = admit.call_count
        for repeat in range(6):
            for mode in ("before", "after") if repeat % 2 == 0 else ("after", "before"):
                _immutable_baseline.cache_clear()
                with (
                    patch.object(
                        scan, "validate_items", previous_scan if mode == "before" else current
                    ),
                ):
                    owner = InstallationRepository.for_catalog_fixture(
                        fixture.repository.database._path
                    )
                    started = perf_counter()
                    actual = owner.validate_startup()
                    samples[mode].append((perf_counter() - started) * 1000)
                expected = actual if expected is None else expected
                if actual != expected:
                    raise AssertionError("Batch reuse changed fresh startup metadata.")
        return dict(
            boards=count,
            rotations=count // 2,
            median_ms={mode: median(values) for mode, values in samples.items()},
            samples_ms=samples,
            joined_category_admissions=admissions,
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps([measure(count) for count in (400, 2500)], indent=2))


if __name__ == "__main__":
    main()
