"""Paired complete startup/codec costs over disposable stores, with no live input."""

import cProfile
import json
import pstats
import sys
from contextlib import closing
from dataclasses import replace
from itertools import batched
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome import rotation_validation
from custom_components.vestahome.domain.saved_rotation import SavedRotationDecoder
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_installation import InstallationRepository
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.startup_validation_probe import PointDecoder, definition_payloads
from tools.validate import deny_network


def unique_definition(index, value):
    first, *rest = value.definition.entries
    bits = first.message.bits
    first_row = ("A" if index % 2 else "B", *bits[0][1:])
    entry = replace(
        first,
        id=UUID(int=1_000_000 + index),
        message=replace(first.message, bits=(first_row, *bits[1:])),
    )
    return replace(value, definition=replace(value.definition, entries=(entry, *rest)))


def measure(count, unique):
    fixture = Fixture(count)
    try:
        if unique:
            with closing(fixture.repository.database._connect(readonly=False)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                fixture.rewrite_rotations(connection, unique_definition)
                connection.execute("COMMIT")
        payloads = definition_payloads(fixture, count)
        if len(set(payloads)) != (len(payloads) if unique else 1):
            raise AssertionError("Unexpected definition reuse in the synthetic store.")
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
                decoder = PointDecoder if mode == "before" else SavedRotationDecoder
                for batch in batched(payloads, rotation_validation.BATCH_SIZE, strict=False):
                    decoders = {
                        product: decoder(product=product) for product in ("Flagship", "Note")
                    }
                    for product, payload in batch:
                        decoders[product].definition(payload)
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
