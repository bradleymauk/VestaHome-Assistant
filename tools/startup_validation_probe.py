"""Network-blocked startup/codec comparisons in internally owned disposable stores."""

import json
import sys
from contextlib import closing
from statistics import median
from time import perf_counter

from custom_components.vestahome.domain.saved_rotation import SavedRotation
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_tag_records import read_rotation_tags
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def measure(count):
    fixture = Fixture(count)
    try:
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            payloads = [
                (payload, product, read_rotation_tags(connection, identity))
                for identity, payload, product in connection.execute(
                    "SELECT id,payload,product FROM rotations"
                )
            ]
        samples, codecs = [], []
        for _ in range(5):
            _immutable_baseline.cache_clear()
            owner = InstallationRepository.for_catalog_fixture(fixture.repository.database._path)
            started = perf_counter()
            owner.validate_startup()
            samples.append((perf_counter() - started) * 1000)
            started = perf_counter()
            for payload, product, tags in payloads:
                SavedRotation.from_storage_json(payload, product=product, tags=tags)
            codecs.append((perf_counter() - started) * 1000)
        return dict(
            boards=count,
            rotations=len(payloads),
            startup_ms=samples,
            startup_median_ms=median(samples),
            codec_ms=codecs,
            codec_median_ms=median(codecs),
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps([measure(count) for count in (400, 2500)], indent=2))


if __name__ == "__main__":
    main()
