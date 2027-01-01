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

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_schema import (
    OPERATION_PRODUCT_VERSION,
    initialize,
)
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import (
    InstallationRepository,
    packaged_catalog,
    resolve_connected_repository,
)
from custom_components.vestahome.library_service import LibraryService
from tests.library_header_fixture import seed_retired_library_header
from tests.test_animation_player import SocketFreeTestLoop


class InstallationSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-installation-probe-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "vestahome" / "library.sqlite3"
        self.owner = InstallationRepository(self.path)

    def test_shipped_library_records_do_not_define_alternative_command_owners(self):
        from custom_components.vestahome.domain import catalog_library, library

        self.assertFalse(hasattr(library, "MemoryLibrary"))
        self.assertFalse(hasattr(catalog_library, "MemoryCatalogLibrary"))
        self.assertFalse(hasattr(catalog_library, "CatalogGraphic"))

    def test_fresh_release_library_contains_only_color_field_and_reopens_user_boards(self):
        statements = []
        connect = self.owner.database._connect

        def trace(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_trace_callback(statements.append)
            return connection

        with patch.object(self.owner.database, "_connect", side_effect=trace):
            initial = self.owner.validate_startup()
        if os.name == "posix":
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            [sql for sql in statements if sql.startswith("PRAGMA user_version=")],
            [f"PRAGMA user_version={OPERATION_PRODUCT_VERSION}"],
        )
        for table in (
            "connected_board_savers",
            "connected_board_deletions",
        ):
            self.assertEqual(sum(sql.startswith(f"CREATE TABLE {table}(") for sql in statements), 1)
        execution_tables = (
            "rotation_runs",
            "rotation_run_definitions",
            "rotation_run_slots",
            "rotation_run_originals",
            "rotation_run_removed",
            "rotation_execution_targets",
            "rotation_history_savers",
            "rotation_delivery_feed",
        )
        self.assertFalse(
            any(
                sql.startswith(f"CREATE TABLE {table}(")
                for sql in statements
                for table in execution_tables
            )
        )
        self.assertTrue(
            any(sql.startswith("CREATE TABLE rotation_source_retirements(") for sql in statements)
        )
        self.assertFalse(any(sql.startswith("DROP INDEX") for sql in statements))
        self.assertFalse(any(sql.startswith("CREATE TABLE playground ") for sql in statements))
        authority = ConnectedAuthority(ConnectedRoleStore(self.path.parent / "roles.sqlite3"))
        actor = ServerActor(None, "ha_admin", "ha_browser", True)

        class Fence:
            def claim(self):
                pass

        def request(op, **values):
            payload = json.dumps(dict(version=2, op=op, **values))
            return json.loads(dispatch(self.owner.repository, authority, actor, payload, Fence()))[
                "result"
            ]

        page = request("categories")
        self.assertEqual({row["name"] for row in page["entries"]}, {"Color", "Saved"})
        self.assertEqual(page["counts"]["active"], "1")
        flagship = request("items", presentation=True, include_permissions=True)
        self.assertEqual([row["id"] for row in flagship["entries"]], [COLOR_FIELD])
        self.assertTrue(flagship["entries"][0]["can_copy"])
        self.assertFalse(flagship["entries"][0]["can_delete"])
        self.assertEqual(request("categories", product="Note")["counts"]["active"], "0")
        note = request(
            "items", product="Note", users_only=False, presentation=True, include_categories=True
        )
        self.assertEqual([row["id"] for row in note["entries"]], [COLOR_FIELD])
        self.assertTrue(note["entries"][0]["is_original"])
        self.assertEqual(note["category_page"]["counts"]["active"], "1")
        note_original = request("get", product="Note", identity=COLOR_FIELD)
        self.assertEqual(
            (note_original["message"]["rows"], note_original["message"]["columns"]), (3, 15)
        )
        self.assertTrue(note_original["color_pattern"])
        note_blue = request(
            "get_original_variant", product="Note", identity=COLOR_FIELD, color="Blue"
        )
        self.assertEqual(note_blue["message"]["bits"], [["Blue"] * 15 for _ in range(3)])
        original = request("get", identity=COLOR_FIELD)
        self.assertEqual(original["name"], "Color field")
        policy = request("policy")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            request(
                "prepare",
                command="hide_original",
                generation=policy["generation"],
                collection=policy["collection"],
                arguments=dict(
                    identity=COLOR_FIELD,
                    revision=original["revision"],
                    generation=policy["generation"],
                ),
            )
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(
                connection.execute("SELECT id FROM catalog_assets").fetchall(), [(COLOR_FIELD,)]
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM catalog_overlays").fetchone(), (1,)
            )
        arguments = dict(
            name="Candle",
            category_id=SAVED_CATEGORY_ID,
            message=json.loads(LogicalMessage.blank().to_json()),
        )
        policy = request("policy")
        command = dict(
            command="create",
            arguments=arguments,
            generation=policy["generation"],
            collection=policy["collection"],
        )
        prepared = request("prepare", **command)
        token = prepared["token"]
        receipt = request(
            "execute", **command, token=token, confirmed=prepared["confirmation_required"]
        )
        self.owner = InstallationRepository(self.path)
        self.assertEqual(self.owner.validate_startup().collection_id, initial.collection_id)
        self.assertEqual(request("categories")["counts"]["active"], "2")
        self.assertEqual(request("get", identity=COLOR_FIELD), original)
        self.assertEqual(request("reconcile", token=token), receipt)
        identity, revision = receipt["references"][0]
        self._assert_release_deleted_window(request, identity, revision)

        options = {"product": "Note"}
        policy = request("policy")
        create_note = dict(
            options,
            command="create",
            collection=policy["collection"],
            generation=policy["generation"],
            arguments=dict(
                name="Candle",
                category_id=SAVED_CATEGORY_ID,
                message=NoteMessage.blank().to_data(),
            ),
        )
        permit = request("prepare", **create_note)
        note_receipt = request(
            "execute",
            **create_note,
            token=permit["token"],
            confirmed=permit["confirmation_required"],
        )
        note_id, note_revision = note_receipt["references"][0]
        self._assert_release_deleted_window(request, note_id, note_revision, **options)
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                self._assert_release_color_field_copy(request, **product)
                self._assert_release_order(request, authority.capture(actor), **product)

    def _assert_release_order(self, request, access, **product):
        from custom_components.vestahome import connected_library_delta as delta

        options = dict(product, presentation=True, users_only=False, limit=2)
        first = request("items", **options)
        last = request("items", cursor=first["next_cursor"], **options)
        back = request("items", cursor=last["previous_cursor"], backwards=True, **options)
        self.assertEqual(first["entries"], back["entries"])
        visible = first["entries"] + last["entries"]
        self.assertEqual(len(visible), 3)
        self.assertEqual([row["id"] for row in visible if row["is_original"]], [COLOR_FIELD])
        self.assertTrue(all("message" not in row for row in visible))
        expected = {row["id"]: index for index, row in enumerate(visible)}

        def verify(catalog):
            self.assertEqual(delta._board_positions(catalog, access, tuple(expected)), expected)
            for row in visible:
                self.assertEqual(
                    delta._position(catalog, access, row["id"], row["is_original"], False),
                    expected[row["id"]],
                )

        with self.owner.repository.board_scope(product.get("product", "Flagship")):
            self.owner.repository._transaction(verify, access=access)

    def _assert_release_color_field_copy(self, request, **product):
        before = request("get", identity=COLOR_FIELD, **product)
        policy = request("policy")
        values = dict(
            product,
            command="copy",
            collection=policy["collection"],
            generation=policy["generation"],
            arguments=dict(
                identity=COLOR_FIELD,
                revision=before["revision"],
                name="Color study",
                category_id=SAVED_CATEGORY_ID,
                private=False,
            ),
        )
        permit = request("prepare", **values)
        receipt = request(
            "execute",
            **values,
            token=permit["token"],
            confirmed=permit["confirmation_required"],
        )
        identity, _revision = receipt["references"][0]
        self.assertNotEqual(identity, COLOR_FIELD)
        self.assertEqual(request("get", identity=identity, **product)["message"], before["message"])
        self.assertEqual(request("get", identity=COLOR_FIELD, **product), before)
        self.assertEqual(request("reconcile", token=permit["token"], **product), receipt)

    def _assert_release_deleted_window(self, request, identity, revision, **product):
        def execute(command, arguments):
            policy = request("policy")
            values = dict(
                product,
                command=command,
                arguments=arguments,
                generation=policy["generation"],
                collection=policy["collection"],
            )
            permit = request("prepare", **values)
            receipt = request(
                "execute",
                **values,
                token=permit["token"],
                confirmed=permit["confirmation_required"],
            )
            return permit["token"], receipt

        execute("delete", dict(identity=identity, revision=revision))
        statements = []
        query = self.owner.repository._query

        def traced(catalog, access, incoming):
            catalog.connection.set_trace_callback(statements.append)
            try:
                return query(catalog, access, incoming)
            finally:
                catalog.connection.set_trace_callback(None)

        with patch.object(self.owner.repository, "_query", traced):
            page = request(
                "items",
                trashed=True,
                **(product or {"presentation": True}),
                recent=True,
                include_details=True,
                include_permissions=True,
                include_categories=True,
            )
        self.assertNotIn("deleted_originals", page)
        self.assertFalse(any("FROM catalog_deletions" in sql for sql in statements))
        self.assertFalse(any("UNION ALL SELECT o.id,a.name" in sql for sql in statements))
        (record,) = page["entries"]
        self.assertEqual(record["id"], identity)
        if not product:
            self.assertGreater(int(record["catalog_rank"]), 0)
        self.assertTrue(record["can_restore"])
        self.assertEqual(page["category_page"]["counts"]["deleted"], "1")
        token, receipt = execute("restore", dict(identity=identity, revision=record["revision"]))
        self.assertEqual(request("reconcile", token=token, **product), receipt)
        self.assertEqual(request("categories", **product)["counts"]["deleted"], "0")

    def test_preexisting_directory_and_missing_store_never_become_fresh(self):
        self.path.parent.mkdir()
        for _ in range(2):
            with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
                self.owner.validate_startup()
            self.assertFalse(self.path.exists())
            self.assertFalse(self.owner.catalog_supported)

    def test_failed_creation_preserves_partial_file_and_retry_does_not_reset(self):
        def failed(connection, text, identity):
            initialize(connection, text, identity)
            raise LibraryStorageError("library_unavailable")

        with patch("custom_components.vestahome.connected_library_schema.initialize", failed):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.owner.validate_startup()
        self.assertTrue(self.path.is_file())
        self.assertFalse(self.path.with_name("roles.sqlite3").exists())
        self.assertFalse(self.path.with_name("roles.registered").exists())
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
            _ = self.owner.repository

    def test_truncated_header_is_preserved(self):
        self.path.parent.mkdir()
        data = b"private truncated data"
        self.path.write_bytes(data)
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.owner.validate_startup()
        self.assertEqual(self.path.read_bytes(), data)

    def test_retired_and_future_headers_are_refused_without_loading_catalog(self):
        source = self.path.parent.parent / "current" / "library.sqlite3"
        InstallationRepository(source).validate_startup()
        for version in (4, 5, 6, 12, 13, 14, 15, 16, 999):
            target = self.path.parent.parent / f"v{version}" / "library.sqlite3"
            seed_retired_library_header(source, target, version)
            owner = InstallationRepository(target)
            before = target.read_bytes()
            with (
                self.subTest(version=version),
                patch(
                    "custom_components.vestahome.library_installation.packaged_catalog",
                    side_effect=AssertionError("Unsupported headers must not load the catalog"),
                ),
            ):
                with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
                    owner.validate_startup()
                self.assertFalse(owner.catalog_supported)
                self.assertEqual(owner.database.header_version(), version)
                self.assertFalse(target.with_name("roles.sqlite3").exists())
                self.assertEqual(target.read_bytes(), before)

    def test_required_attribution_table_cannot_be_recreated_by_startup(self):
        for table in (
            "connected_board_savers",
            "connected_board_deletions",
        ):
            with self.subTest(table=table):
                path = self.path.parent.parent / table / "library.sqlite3"
                InstallationRepository(path).validate_startup()
                with closing(sqlite3.connect(path, autocommit=True)) as connection:
                    connection.execute(f"DROP TABLE {table}")
                before = path.read_bytes()
                with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                    InstallationRepository(path).validate_startup()
                self.assertEqual(path.read_bytes(), before)

    def test_required_rotation_saver_table_cannot_be_recreated_by_history_startup(self):
        self.owner.validate_startup()
        history = self.path.with_name("publication.sqlite3")
        HistoryInstallation(history).initialize()
        with closing(sqlite3.connect(history, autocommit=True)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM sqlite_schema WHERE name='rotation_history_savers'"
                ).fetchone(),
                (1,),
            )
            connection.execute("DROP TABLE rotation_history_savers")
        before = history.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            HistoryInstallation(history).validate_startup()
        self.assertEqual(history.read_bytes(), before)

    def test_package_failure_does_not_reserve_a_store_or_enable_catalog(self):
        with patch.object(Path, "open", side_effect=PermissionError("private package path")):
            with self.assertRaisesRegex(LibraryStorageError, "^invalid_library_store$"):
                self.owner.validate_startup()
        self.assertTrue(self.path.parent.is_dir())
        self.assertFalse(self.path.exists())
        with self.assertRaisesRegex(LibraryStorageError, "library_store_missing"):
            self.owner.validate_startup()

    def test_worker_resolves_only_the_admitted_owner_at_the_bound_path(self):
        self.owner.validate_startup()
        selected = self.owner.repository
        self.assertIs(resolve_connected_repository(self.owner), selected)
        self.assertIs(resolve_connected_repository(selected), selected)
        self.assertIsNone(resolve_connected_repository(object()))
        other = InstallationRepository(self.path.parent.parent / "other" / self.path.name)
        other.validate_startup()
        with patch.object(self.owner, "_repository", other.repository):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                resolve_connected_repository(self.owner)
        with patch.object(selected, "_admitted", False):
            with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
                resolve_connected_repository(self.owner)

    def test_active_loop_and_unadmitted_calls_never_touch_files(self):
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            resolve_connected_repository(self.owner)
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            _ = self.owner.repository
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                resolve_connected_repository(self.owner)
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

        def first_page():
            authority = ConnectedAuthority(ConnectedRoleStore(path.with_name("roles.sqlite3")))
            actor = ServerActor(None, "ha_admin", "ha_browser", True)
            return json.loads(
                dispatch(
                    repository.repository,
                    authority,
                    actor,
                    '{"version":2,"op":"items","limit":1}',
                    None,
                )
            )["result"]

        page = await service.async_startup_read(first_page)
        self.assertEqual([row["id"] for row in page["entries"]], [COLOR_FIELD])
        self.assertIsNone(page["next_cursor"])
        await service.async_close()
        self.assertEqual(service.state, "closed")
