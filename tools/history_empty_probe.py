"""Paired empty History reads in disposable stores; no live path or network."""

import json
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome.author_presentation import present
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.history_wire import dispatch
from custom_components.vestahome.library_service import _history_request
from custom_components.vestahome.owned_merge_history import authors
from tools.validate import deny_network


def prior(owner):
    """Development-only former algorithm; never a runtime fallback."""
    return present(dispatch(owner, '{"op":"list"}'), None, imported_actors=authors(owner))


def main():
    if sys.version_info[:3] != (3, 14, 8):
        raise RuntimeError("Use the repository-pinned Python.")
    sys.addaudithook(deny_network)
    with TemporaryDirectory(prefix="vestahome-empty-history-probe-") as directory:
        owner = HistoryRepository(Path(directory) / "publication.sqlite3")
        owner.create()
        paths = (lambda: prior(owner), lambda: _history_request(owner, '{"op":"list"}'))
        expected = paths[0]()
        samples = ([], [])
        for iteration in range(40):
            for index in (0, 1) if iteration % 2 else (1, 0):
                started = perf_counter()
                actual = paths[index]()
                samples[index].append((perf_counter() - started) * 1000)
                if actual != expected:
                    raise AssertionError("History response changed.")
        admissions = []
        for call in paths:
            with patch.object(owner, "_run", wraps=owner._run) as reads:
                call()
            admissions.append(reads.call_count)
    print(
        json.dumps(
            dict(
                samples=40,
                before_ms=median(samples[0]),
                after_ms=median(samples[1]),
                before_admissions=admissions[0],
                after_admissions=admissions[1],
                equal_response=True,
                live_latency_claim=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
