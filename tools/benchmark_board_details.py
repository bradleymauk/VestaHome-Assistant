"""Offline numeric-only board detail measurements over disposable real stores."""

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import connected_board_detail_page as pages  # noqa: E402
from custom_components.vestahome.gateway_library_response import MAX_BYTES  # noqa: E402
from tests import test_connected_board_batches as fixtures  # noqa: E402
from tests.test_connected_board_batch_categories import distribute_categories  # noqa: E402
from tools.validate import check_toolchain, deny_network  # noqa: E402


def milliseconds(call, repeats=21):
    samples = []
    for _ in range(repeats + 1):
        start = perf_counter()
        call()
        samples.append((perf_counter() - start) * 1000)
    return round(statistics.median(samples[1:]), 4)


def measure(worst, deleted, category_count=1):
    fixture = fixtures.ConnectedBoardBatchTests()
    fixture.setUp()
    try:
        identities = fixture.seed_details(worst=worst, deleted=deleted)
        if category_count != 1:
            distribute_categories(fixture, identities, category_count)
        statements = Counter()
        captured = []
        query, encoder = fixture.repository._query, pages.encode_page

        def trace(statement):
            if statement.lstrip().upper().startswith("SELECT"):
                # Only table names/counters escape this disposable connection.
                table = re.search(r"\bFROM\s+([A-Za-z_]+)", statement, re.IGNORECASE)
                statements[table[1].lower() if table else "other"] += 1

        def measured_query(catalog, access, request):
            if request["op"] != "get_boards":
                return query(catalog, access, request)
            catalog.connection.set_trace_callback(trace)
            try:
                return query(catalog, access, request)
            finally:
                catalog.connection.set_trace_callback(None)

        def capture(result, requested, maximum):
            captured.append((result, requested))
            return encoder(result, requested, maximum)

        with (
            patch.object(fixture.repository, "_query", measured_query),
            patch.object(pages, "encode_page", capture),
        ):
            raw = fixture.raw_details(identities)
        result, requested = captured[0]
        with patch.object(json, "dumps", wraps=json.dumps) as serialize:
            encoder(result, requested, MAX_BYTES)
        page = json.loads(raw)["result"]
        return dict(
            worst=worst,
            deleted=deleted,
            categories=category_count,
            identities=len(identities),
            rows_in_first_reply=len(page["entries"]),
            remaining=len(page["remaining_ids"]),
            reply_bytes=len(raw),
            sql_selects=sum(statements.values()),
            sql_by_table=dict(sorted(statements.items())),
            encoder_json_serializations=serialize.call_count,
            encoder_median_ms=milliseconds(lambda: encoder(result, requested, MAX_BYTES)),
            complete_read_median_ms=milliseconds(lambda: fixture.raw_details(identities), 7),
        )
    finally:
        fixture.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts"):
        raise ValueError("Benchmark output must stay in repository artifacts.")
    check_toolchain()
    sys.addaudithook(deny_network)
    report = dict(
        python=sys.version.split()[0],
        samples=[
            measure(False, False),
            measure(True, False),
            measure(True, True),
            measure(False, False, 4),
            measure(False, False, 64),
        ],
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
