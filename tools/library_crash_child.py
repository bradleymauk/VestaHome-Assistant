"""Abrupt-exit fixture worker, restricted to a named disposable probe directory."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import library_database  # noqa: E402
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID  # noqa: E402
from custom_components.vestahome.domain.message import LogicalMessage  # noqa: E402
from custom_components.vestahome.library_receipts import OperationToken  # noqa: E402
from custom_components.vestahome.library_records import LibraryRecords  # noqa: E402
from custom_components.vestahome.library_repository import SqliteLibrary  # noqa: E402
from tools.validate import deny_network  # noqa: E402

CRASH_EXIT = 73


def crash(*_args):
    os._exit(CRASH_EXIT)  # Deliberate fixture process death: no Python rollback/finally.


def main():
    sys.addaudithook(deny_network)
    phase = sys.argv[1]
    directory = Path(sys.argv[2]).resolve()
    if not directory.is_dir() or not directory.name.startswith("vestahome-library-probe-"):
        raise ValueError("Disposable fixture directory required")
    path = directory / "library.sqlite3"
    request = json.loads(sys.stdin.read())
    if phase == "initialization":
        original = library_database.create_schema

        def create(connection, identity, *, products=False):
            original(connection, identity, products=products)
            crash()

        library_database.create_schema = create
        library_database.LibraryDatabase(path).create()
        raise AssertionError("Crash phase not reached")
    if phase == "backup":
        calls = 0
        original = library_database.time.monotonic

        def clock():
            nonlocal calls
            calls += 1
            if calls == 2:
                crash()
            return original()

        library_database.time.monotonic = clock
        library_database.LibraryDatabase(path).backup(directory / "backup.sqlite3")
        raise AssertionError("Crash phase not reached")
    store = SqliteLibrary(path)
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
    elif phase == "category":
        original_retire = LibraryRecords.retire_members

        def retire(records, *args):
            original_retire(records, *args)
            crash()

        LibraryRecords.retire_members = retire
    elif phase == "restore_category":
        original_activate = LibraryRecords.activate_category

        def activate(records, *args, **kwargs):
            original_activate(records, *args, **kwargs)
            crash()

        LibraryRecords.activate_category = activate
    else:
        raise ValueError("Invalid fixture phase")
    token = OperationToken(**request["token"])
    operation = request["operation"]
    if operation == "create":
        store.execute(token, "create", "Crash create", SAVED_CATEGORY_ID, LogicalMessage.blank())
    elif operation == "overwrite":
        store.execute(
            token,
            "overwrite",
            request["id"],
            request["revision"],
            LogicalMessage([["Red"] * 22 for _ in range(6)]),
        )
    elif operation == "category":
        store.execute(
            token,
            "delete_category",
            request["id"],
            request["revision"],
            request["generation"],
            disposition="delete",
        )
    elif operation == "restore":
        store.execute(token, "restore", request["id"], request["revision"])
    elif operation == "playground":
        store.publish_playground(LogicalMessage([["Red"] * 22 for _ in range(6)]), 0)
    else:
        raise ValueError("Invalid fixture operation")
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
