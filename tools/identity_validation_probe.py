"""Paired fresh identity admission using only owned disposable startup fixtures."""

import json
import sys
from contextlib import ExitStack
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain import library
from custom_components.vestahome.library_catalog_schema import _immutable_baseline
from custom_components.vestahome.library_installation import InstallationRepository
from tools.delete_latency_probe import Fixture, check_probe_toolchain
from tools.validate import deny_network


def previous(value):
    if type(value) is not str:
        raise library.LibraryError("invalid_identity")
    try:
        valid = str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        valid = False
    if not valid:
        raise library.LibraryError("invalid_identity")
    return value


def measure(count):
    fixture = Fixture(count)
    try:
        current = library._identity
        aliases = [
            module
            for name, module in tuple(sys.modules.items())
            if name.startswith("custom_components.vestahome")
            and getattr(module, "_identity", None) is current
        ]
        samples = {key: [] for key in ("before", "after")}
        counts = {key: [] for key in samples}
        expected = None
        for repeat in range(6):
            for mode in ("before", "after") if repeat % 2 == 0 else ("after", "before"):
                _immutable_baseline.cache_clear()
                calls = 0

                def tracked(value, implementation=previous if mode == "before" else current):
                    nonlocal calls
                    calls += 1
                    return implementation(value)

                with ExitStack() as stack:
                    for module in aliases:
                        stack.enter_context(patch.object(module, "_identity", tracked))
                    owner = InstallationRepository(
                        fixture.repository.database._path, connected_fresh=True
                    )
                    started = perf_counter()
                    actual = owner.validate_startup()
                    samples[mode].append((perf_counter() - started) * 1000)
                expected = actual if expected is None else expected
                if actual != expected:
                    raise AssertionError("Identity optimization changed startup metadata.")
                counts[mode].append(calls)
        return dict(
            boards=count,
            rotations=count // 2,
            samples_ms=samples,
            median_ms={key: median(values) for key, values in samples.items()},
            identity_admissions=counts,
        )
    finally:
        fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps([measure(count) for count in (400, 2500)], indent=2))


if __name__ == "__main__":
    main()
