"""Abrupt-exit worker restricted to an owned catalog probe directory; no live I/O."""

import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import (  # noqa: E402 - Script-root bootstrap.
    library_database,
    library_installation,
)
from custom_components.vestahome.domain.catalog_library import CatalogReview  # noqa: E402
from custom_components.vestahome.domain.message import LogicalMessage  # noqa: E402
from custom_components.vestahome.library_catalog_records import CatalogRecords  # noqa: E402
from custom_components.vestahome.library_catalog_repository import CatalogRepository  # noqa: E402
from custom_components.vestahome.library_receipts import OperationToken  # noqa: E402
from custom_components.vestahome.library_records import LibraryRecords  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)  # Deliberate process death, bypassing Python finally/rollback.


def main():
    sys.addaudithook(deny_network)
    phase, directory, filename = sys.argv[1:]
    directory = Path(directory).resolve()
    if (
        not directory.is_dir()
        or not directory.name.startswith("vestahome-catalog-probe-")
        or re.fullmatch(r"catalog[1-9][0-9]*\.sqlite3", filename) is None
    ):
        raise ValueError("Disposable catalog fixture required")
    path = directory / filename
    if phase in {"installation-before", "installation-after"}:
        target = directory / phase / filename
        if phase == "installation-before":
            original_initialize = library_installation.initialize_catalog_candidate

            def initialize(*args):
                original_initialize(*args)
                crash()

            library_installation.initialize_catalog_candidate = initialize
        else:
            original_create = library_database.LibraryDatabase._create

            def create(*args, **kwargs):
                original_create(*args, **kwargs)
                crash()

            library_database.LibraryDatabase._create = create
        library_installation.InstallationRepository(target).validate_startup()
        raise AssertionError("Crash phase not reached")
    text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
        encoding="utf-8"
    )
    request = json.loads(sys.stdin.read())
    store = CatalogRepository(path, text)
    store.validate_startup()
    if phase == "backup":
        calls, original_clock = 0, library_database.time.monotonic

        def clock():
            nonlocal calls
            calls += 1
            if calls == 2:
                crash()
            return original_clock()

        library_database.time = SimpleNamespace(monotonic=clock)
        store.backup(directory / "backup.sqlite3")
        raise AssertionError("Crash phase not reached")
    original_connect = store.database._connect

    def connect(*, readonly):
        connection = original_connect(readonly=readonly)
        if not readonly:
            connection.execute("PRAGMA cache_size=1")
        return connection

    store.database._connect = connect
    if phase == "before":
        store._before_commit = crash
    elif phase == "after":
        store._after_commit = crash
    elif phase == "archive":
        original_write = LibraryRecords.write_item

        def write(records, item):
            original_write(records, item)
            crash()

        LibraryRecords.write_item = write
    elif phase == "overlay":
        original_update = CatalogRecords.update

        def update(catalog, *args, **kwargs):
            original_update(catalog, *args, **kwargs)
            crash()

        CatalogRecords.update = update
    elif phase == "category":
        original_retire = LibraryRecords.retire_members

        def retire(records, *args):
            original_retire(records, *args)
            crash()

        LibraryRecords.retire_members = retire
    else:
        raise ValueError("Invalid fixture phase")
    token = OperationToken(**request["token"])
    command = request["command"]
    if command == "replace_original":
        values = request["review"]
        values["message"] = LogicalMessage.from_json(values["message"])
        store.execute(
            token,
            command,
            CatalogReview(**values),
            LogicalMessage([["Red"] * 22 for _ in range(6)]),
        )
    elif command in {
        "rename",
        "edit",
        "delete_category",
        "delete_selected",
        "restore_selected",
        "purge_selected",
    }:
        store.execute(token, command, *request["args"], **request.get("kwargs", {}))
    else:
        raise ValueError("Invalid fixture command")
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
