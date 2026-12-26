"""Network-blocked startup/codec comparisons in internally owned disposable stores."""

import json
import sys
from contextlib import closing
from statistics import median
from time import perf_counter

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_installation import InstallationRepository
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


class PointDecoder:
    """Admit one stored definition at a time without batch reuse."""

    def __init__(self, *, product):
        self.product = product

    def definition(self, text):
        return rotation_json.from_data(rotation_json.object_from_json(text), product=self.product)


def definition_payloads(fixture, count):
    with closing(fixture.repository.database._connect(readonly=True)) as connection:
        payloads = connection.execute(
            "SELECT product,payload FROM rotation_definitions ORDER BY rotation_id"
        ).fetchall()
    if len(payloads) != count // 2:
        raise AssertionError("Missing synthetic Rotation definitions.")
    return payloads


def measure(count):
    fixture = Fixture(count)
    try:
        payloads = definition_payloads(fixture, count)
        decoders = {product: PointDecoder(product=product) for product in ("Flagship", "Note")}
        samples, codecs = [], []
        for _ in range(5):
            _immutable_baseline.cache_clear()
            owner = InstallationRepository.for_catalog_fixture(fixture.repository.database._path)
            started = perf_counter()
            owner.validate_startup()
            samples.append((perf_counter() - started) * 1000)
            started = perf_counter()
            for product, payload in payloads:
                decoders[product].definition(payload)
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
