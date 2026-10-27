"""Disposable process-exit probe; inputs are synthetic fixture data from stdin."""

import asyncio
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.gateway_identity import CoordinatorIdentity
from custom_components.vestahome.gateway_library_adoption import adopt
from custom_components.vestahome.gateway_library_adoption_wire import read_request
from custom_components.vestahome.library_adoption_receipts import AdoptionReceiptStore
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_installation import packaged_catalog
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


async def run(value):
    fence = CommitFence(lambda: None)

    def worker():
        repository = CatalogRepository(value["library"], packaged_catalog())
        repository.validate_startup()
        store = AdoptionReceiptStore(value["receipts"])
        original = read_request(json.dumps(value["request"]).encode())
        store.initialize(value["request"]["proposal"]["stamp"]["collection"])
        if value["boundary"] == "before":
            repository._before_commit = lambda _connection: os._exit(71)
        else:
            repository._after_commit = lambda: os._exit(72)
        adopt(
            repository,
            store,
            CoordinatorIdentity(*value["identity"]),
            tuple(value["binding"]),
            original,
            fence,
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        while not future.done():
            await asyncio.sleep(0.001)
        future.result()


if __name__ == "__main__":
    from tools.validate import deny_network

    sys.addaudithook(deny_network)
    with asyncio.Runner(loop_factory=PollingWorkerLoop) as runner:
        runner.run(run(json.load(sys.stdin)))
