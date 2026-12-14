"""Paired complete startup/codec costs over disposable stores, with no live input."""

import cProfile
import json
import pstats
import sys
from contextlib import closing
from functools import partial
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome import rotation_validation
from custom_components.vestahome.domain.saved_rotation import SavedRotation, SavedRotationDecoder
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_tag_records import read_rotation_tags
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


class PointDecoder:
    """Decode stored envelopes without the bounded definition reuse."""

    def __init__(self, *, product="Flagship"):
        self.from_storage_json = partial(SavedRotation.from_storage_json, product=product)


def measure(count, unique):
    fixture = Fixture(count)
    try:
        if unique:
            with closing(fixture.repository.database._connect(readonly=False)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                for index, (identity, payload) in enumerate(
                    connection.execute("SELECT id,payload FROM rotations")
                ):
                    value = json.loads(payload)
                    entry = value["definition"]["entries"][0]
                    entry["id"] = str(UUID(int=1_000_000 + index))
                    entry["message"]["bits"][0][0] = "A" if index % 2 else "B"
                    connection.execute(
                        "UPDATE rotations SET payload=? WHERE id=?", (json.dumps(value), identity)
                    )
                    connection.execute(
                        "UPDATE rotation_sources SET entry_id=? WHERE rotation_id=? AND source_id=?",
                        (entry["id"], identity, entry["board"]),
                    )
                connection.execute("COMMIT")
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            payloads = [
                (payload, read_rotation_tags(connection, identity))
                for identity, payload in connection.execute("SELECT id,payload FROM rotations")
            ]
        samples = {mode: [] for mode in ("before", "after")}
        codecs = {mode: [] for mode in samples}
        metadata = None
        for repeat in range(6):
            for mode in ("before", "after") if repeat % 2 == 0 else ("after", "before"):
                _immutable_baseline.cache_clear()
                owner = InstallationRepository.for_catalog_fixture(
                    fixture.repository.database._path
                )
                with patch.object(
                    rotation_validation,
                    "SavedRotationDecoder",
                    PointDecoder if mode == "before" else SavedRotationDecoder,
                ):
                    started = perf_counter()
                    result = owner.validate_startup()
                    samples[mode].append((perf_counter() - started) * 1000)
                metadata = result if metadata is None else metadata
                if result != metadata:
                    raise AssertionError("Startup metadata changed.")
                started = perf_counter()
                for offset in range(0, len(payloads), 64):
                    decoder = PointDecoder() if mode == "before" else SavedRotationDecoder()
                    for payload, tags in payloads[offset : offset + 64]:
                        decoder.from_storage_json(payload, tags=tags)
                codecs[mode].append((perf_counter() - started) * 1000)
        return dict(
            boards=count,
            rotations=len(payloads),
            unique=unique,
            samples_ms=samples,
            codec_ms=codecs,
            startup_median_ms={k: median(v) for k, v in samples.items()},
            codec_median_ms={k: median(v) for k, v in codecs.items()},
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    if sys.argv[1:] == ["--profile"]:
        fixture = Fixture(2500)
        try:
            profile = cProfile.Profile()
            profile.runcall(
                InstallationRepository.for_catalog_fixture(
                    fixture.repository.database._path
                ).validate_startup
            )
            pstats.Stats(profile).strip_dirs().sort_stats("cumtime").print_stats(30)
        finally:
            fixture.close()
    elif sys.argv[1:]:
        raise ValueError("Only the optional content-free --profile flag is supported.")
    else:
        print(
            json.dumps(
                [measure(size, unique) for size in (400, 2500) for unique in (False, True)],
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
