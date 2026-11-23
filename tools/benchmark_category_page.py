"""Offline authorized category/page batching benchmark; no HA or credentials."""

import json
import statistics
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_connected_board_batches import ConnectedBoardBatchTests  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def measure(category_count):
    fixture = ConnectedBoardBatchTests()
    fixture.setUp()
    try:
        fixture.seed_details()
        for index in range(category_count):
            fixture.execute("alice", "add_category", {"name": f"Folder {index:03d}"})

        def read(combined):
            responses = [
                fixture.request(
                    "alice",
                    "items",
                    presentation=True,
                    users_only=True,
                    limit=32,
                    recent=True,
                    include_details=True,
                    **({"include_categories": True} if combined else {}),
                )
            ]
            page = responses[0].get("category_page") if combined else None
            if page is None:
                page = fixture.request(
                    "alice", "categories", presentation=True, users_only=True, limit=32
                )
                responses.append(page)
            entries = list(page["entries"])
            while page["next_cursor"] is not None:
                page = fixture.request(
                    "alice",
                    "categories",
                    presentation=True,
                    users_only=True,
                    limit=32,
                    cursor=page["next_cursor"],
                )
                responses.append(page)
                entries.extend(page["entries"])
            return responses, entries

        before, old_categories = read(False)
        after, new_categories = read(True)
        assert old_categories == new_categories
        assert before[0] == {
            key: value for key, value in after[0].items() if key != "category_page"
        }
        rows = {}
        for label, combined in (("separate", False), ("batched", True)):
            samples = []
            for _ in range(10):
                start = perf_counter()
                responses, _ = read(combined)
                samples.append((perf_counter() - start) * 1000)
            rows[label] = dict(
                median_ms=round(statistics.median(samples[1:]), 3),
                requests=len(responses),
                response_bytes=sum(
                    len(json.dumps(dict(version=2, result=row), separators=(",", ":")))
                    for row in responses
                ),
            )
        return dict(categories=len(new_categories), boards=64, measurements=rows)
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            dict(
                python=sys.version.split()[0],
                synthetic=True,
                samples=[measure(size) for size in (16, 48, 80, 144)],
            ),
            indent=2,
        )
    )
