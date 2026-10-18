"""Real first-use/catalog selection against disposable stores, never live HA."""

import asyncio
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_initialization import InstallationLibrary
from custom_components.vestahome.library_installation import (
    InstallationRepository,
    packaged_catalog,
)
from custom_components.vestahome.library_service import LibraryService, _dispatch
from tests.test_animation_player import SocketFreeTestLoop

CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


class InstallationSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-installation-probe-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "vestahome" / "library.sqlite3"
        self.owner = InstallationRepository(self.path)

    def request(self, op, **values):
        return json.loads(_dispatch(self.owner, json.dumps({"op": op, **values})))

    def test_fresh_catalog_preserves_identity_payloads_receipts_and_current_after_reopen(self):
        self.assertFalse(self.owner.catalog_supported)
        metadata = self.owner.validate_startup()
        self.assertTrue(self.owner.catalog_supported)
        self.assertEqual(self.owner.database.header_version(), 5)
        page = self.request("page_categories", include_counts=True)
        self.assertEqual(len(page["entries"]), 8)
        self.assertEqual(page["counts"]["active"], "30")
        self.assertEqual(page["entries"][-1]["id"], SAVED_CATEGORY_ID)
        review = self.request("find_original", name=" candle ")
        arguments = {"review": review, "message": json.loads(LogicalMessage.blank().to_json())}
        token = self.request("prepare", command="replace_original", arguments=arguments)
        result = self.request(
            "execute", command="replace_original", arguments=arguments, token=token
        )
        current = self.owner.get_playground()
        self.owner.publish_playground(LogicalMessage.blank(), current.revision)
        self.owner = InstallationRepository(self.path)
        self.assertEqual(self.owner.validate_startup().collection_id, metadata.collection_id)
        self.assertEqual(self.request("reconcile", token=token), result)
        self.assertTrue(self.request("get_original", identity=CANDLE)["hidden"])
        self.assertEqual(self.owner.get_playground().revision, current.revision + 1)
        if os.name == "posix":
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_existing_user_store_is_not_upgraded_renamed_or_dependent_on_catalog(self):
        legacy = InstallationLibrary(self.path)
        metadata = legacy.validate_startup()
        item = legacy.create("Candle", SAVED_CATEGORY_ID, LogicalMessage.blank())
        before = self.path.read_bytes()
        with patch(
            "custom_components.vestahome.library_installation.packaged_catalog",
            side_effect=AssertionError("Legacy admission must not load catalog"),
        ):
            self.assertEqual(self.owner.validate_startup().collection_id, metadata.collection_id)
        self.assertFalse(self.owner.catalog_supported)
        self.assertEqual(self.owner.database.header_version(), 4)
        self.assertEqual(self.owner.get(item.id), item)
        self.assertNotIn("is_original", self.request("get", identity=item.id))
        self.assertEqual(self.path.read_bytes(), before)

    def test_preexisting_directory_and_missing_store_never_become_fresh(self):
        self.path.parent.mkdir()
        for _ in range(2):
            with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
                self.owner.validate_startup()
            self.assertFalse(self.path.exists())
            self.assertFalse(self.owner.catalog_supported)

    def test_failed_creation_preserves_partial_file_and_retry_does_not_reset(self):
        from custom_components.vestahome.library_catalog_schema import initialize_catalog_candidate

        def failed(connection, text, identity):
            initialize_catalog_candidate(connection, text, identity)
            raise LibraryStorageError("library_unavailable")

        with patch(
            "custom_components.vestahome.library_installation.initialize_catalog_candidate", failed
        ):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.owner.validate_startup()
        self.assertTrue(self.path.is_file())
        before = self.path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.owner.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.owner.catalog_supported)

    def test_header_selection_never_bypasses_semantic_validation_or_resets_invalid_store(self):
        self.owner.validate_startup()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("CREATE TABLE unrelated (id INTEGER)")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.owner.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.owner.catalog_supported)
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            self.owner.page_items()

    def test_foreign_future_and_truncated_headers_are_preserved(self):
        self.path.parent.mkdir()
        for data, code in [(b"private truncated data", "invalid_library_store")]:
            self.path.write_bytes(data)
            with self.assertRaisesRegex(LibraryStorageError, code):
                self.owner.validate_startup()
            self.assertEqual(self.path.read_bytes(), data)
        self.path.unlink()
        LibraryDatabase(self.path).create()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA user_version=999")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            self.owner.validate_startup()
        self.assertEqual(self.path.read_bytes(), before)

    def test_package_failure_does_not_reserve_a_store_or_enable_catalog(self):
        with patch.object(Path, "open", side_effect=PermissionError("private package path")):
            with self.assertRaisesRegex(LibraryStorageError, "^invalid_library_store$"):
                self.owner.validate_startup()
        self.assertTrue(self.path.parent.is_dir())
        self.assertFalse(self.path.exists())
        with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
            self.owner.validate_startup()

    def test_active_loop_and_unadmitted_calls_never_touch_files(self):
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            self.owner.page_items()
        with patch("asyncio.get_running_loop", return_value=object()):
            for operation in (self.owner.validate_startup, packaged_catalog):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    operation()
        self.assertFalse(self.path.parent.exists())

    def test_redirects_and_creation_races_never_admit_or_overwrite(self):
        with patch.object(Path, "mkdir", side_effect=FileExistsError):
            with patch.object(Path, "lstat", return_value=os.stat_result((0o120777,) * 10)):
                with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                    self.owner.validate_startup()
        self.assertFalse(self.path.parent.exists())

        original = self.owner.database._create

        def race(*args, **kwargs):
            self.path.write_bytes(b"synthetic competing creator")
            return original(*args, **kwargs)

        with patch.object(self.owner.database, "_create", side_effect=race):
            with self.assertRaisesRegex(LibraryStorageError, "library_already_exists"):
                self.owner.validate_startup()
        self.assertEqual(self.path.read_bytes(), b"synthetic competing creator")
        self.assertFalse(self.owner.catalog_supported)


class InstallationWorkerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_cancelled_first_use_retains_one_owner_then_drains_without_board_io(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-installation-probe-")
        self.addCleanup(directory.cleanup)
        pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(pool.shutdown, wait=True)
        path = Path(directory.name) / "vestahome" / "library.sqlite3"
        repository = InstallationRepository(path)
        entered, release = threading.Event(), threading.Event()
        main_thread = threading.get_ident()

        async def executor(call):
            future = pool.submit(call)
            while not future.done():
                await asyncio.sleep(0.001)
            return future.result()

        service = LibraryService(repository, executor)
        self.addAsyncCleanup(service.async_close)
        original = repository.validate_startup

        def held():
            self.assertNotEqual(threading.get_ident(), main_thread)
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Synthetic release timeout")
            return original()

        with patch.object(repository, "validate_startup", held):
            starting = asyncio.create_task(service.async_start())
            try:
                async with asyncio.timeout(2):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                starting.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await starting
                self.assertEqual(service.state, "starting")
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await service.async_start()
            finally:
                release.set()
            async with asyncio.timeout(3):
                while service._worker is not None:
                    await asyncio.sleep(0.001)
        self.assertEqual(service.state, "ready")
        self.assertTrue(service.catalog_supported)
        page = json.loads(await service.async_request('{"op":"page_items","limit":1}'))
        self.assertTrue(page["entries"][0]["is_original"])
        self.assertEqual(page["next_cursor"]["scope"][0], "catalog-items")
        await service.async_close()
        self.assertEqual(service.state, "closed")
