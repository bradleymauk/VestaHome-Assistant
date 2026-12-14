"""Trusted native actor capture, durable receipt replay and journal fault recovery."""

import ast
import asyncio
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from custom_components.vestahome import native_attribution as native
from custom_components.vestahome.attribution_store import NATIVE_ACTOR, AttributionStore
from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_journal import BoardSaveJournal
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.board_save import BoardSaveIntent
from custom_components.vestahome.domain.board_settings import BoardSettingsError
from custom_components.vestahome.domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_setup_origin,
)
from custom_components.vestahome.errors import LocalApiError
from custom_components.vestahome.native_removals import NativeRemovals
from tests.storage_failure_evidence import storage_failure_evidence
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_save import NativeOwner, intent
from tests.test_schedule_authority import production_body


class NativeAttributionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="vestahome-native-actor-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.audit = AttributionStore(self.root / "action-attribution.sqlite3")
        worker = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(worker.shutdown)

        async def execute(call, *args):
            future = worker.submit(call, *args)
            async with asyncio.timeout(5):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        self.execute = execute
        self.library = SimpleNamespace(
            service=SimpleNamespace(attribution_store=self.audit, _call=execute, state="ready")
        )
        self.setup = patch(
            "custom_components.vestahome.library_host.async_setup_library",
            AsyncMock(return_value=self.library),
        )
        self.setup.start()
        self.addCleanup(self.setup.stop)

    async def test_receipt_survives_restart_and_cannot_be_reassigned_by_replay(self):
        stamp = native.receipt("original-user", "create_board")
        entry = SimpleNamespace(
            entry_id="board-a", options={native.OPTION: json.loads(json.dumps(stamp))}
        )
        await native.project(None, entry)
        subject = entry.entry_id + ":" + stamp["operation"]
        self.assertEqual(
            await self.execute(self.audit.resolve, native.SCOPE, "create_board", subject),
            "original-user",
        )
        entry.options[native.OPTION]["actor"] = "another-admin"
        await native.project(None, entry)
        self.assertEqual(
            await self.execute(
                AttributionStore(self.audit.path).resolve, native.SCOPE, "create_board", subject
            ),
            "original-user",
        )
        entry.options = {}
        await native.project(None, entry)
        self.assertEqual(len(await self.execute(self.audit.snapshot)), 1)

    async def test_unknown_actor_does_not_create_metadata_or_inherit_previous_entry_receipt(self):
        self.assertEqual(
            native.options(
                {native.OPTION: native.receipt("old", "create_board"), "setup_appearance": "White"},
                None,
                "edit_board",
            ),
            {"setup_appearance": "White"},
        )
        await native.project(None, SimpleNamespace(options={}, entry_id="legacy"))
        self.assertFalse(self.audit.path.exists())

    async def test_removal_hook_retains_original_actor_and_cleans_schedules_when_metadata_fails(
        self,
    ):
        from custom_components.vestahome import async_remove_entry
        from custom_components.vestahome.library_host import DATA_KEY

        removals = NativeRemovals(self.audit)
        self.library.native_removals = removals
        cleaned = []
        schedules = SimpleNamespace(remove_target=cleaned.append)
        self.library.service._schedules = schedules
        hass = SimpleNamespace(data={DATA_KEY: self.library})
        entry = SimpleNamespace(
            entry_id="removed-board",
            options={native.OPTION: native.receipt("creator", "create_board")},
        )
        with (
            patch.object(native, "request_actor", return_value="deleting-admin"),
            patch.object(self.audit, "record", side_effect=OSError("private metadata failure")),
        ):
            with self.assertRaises(OSError):
                await async_remove_entry(hass, entry)
        self.assertEqual(cleaned, ["removed-board"])
        ((entry_id, operation, actor),) = await self.execute(removals.snapshot)
        self.assertEqual((entry_id, actor), (entry.entry_id, "deleting-admin"))
        self.assertEqual(
            await self.execute(
                removals.prepare, entry.entry_id, native.receipt("different-user", "delete_board")
            ),
            (operation, actor),
        )
        await self.execute(NativeRemovals(AttributionStore(self.audit.path)).recover, schedules)
        rows = await self.execute(self.audit.snapshot)
        self.assertEqual(
            rows,
            (
                (
                    native.SCOPE,
                    "delete_board",
                    entry.entry_id + ":" + operation,
                    "deleting-admin",
                ),
            ),
        )

    async def test_removal_recovery_preserves_all_receipts_and_cleans_every_target_on_metadata_error(
        self,
    ):
        removals = NativeRemovals(self.audit)
        for identity in ("first", "second"):
            await self.execute(removals.prepare, identity, native.receipt("admin", "delete_board"))
        original = self.audit.path.read_bytes()
        cleaned = []
        with patch.object(self.audit, "record", side_effect=OSError("private failure")):
            with self.assertRaises(BoardSettingsError):
                await self.execute(removals.recover, SimpleNamespace(remove_target=cleaned.append))
        self.assertEqual(cleaned, ["first", "second"])
        self.assertEqual(self.audit.path.read_bytes(), original)

    async def test_foreign_attribution_header_blocks_removal_recovery_without_reset(self):
        removals = NativeRemovals(self.audit)
        await self.execute(
            removals.prepare, "removed-board", native.receipt("admin", "delete_board")
        )
        with closing(sqlite3.connect(self.audit.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=1")
        raw = self.audit.path.read_bytes()
        cleaned = []
        with self.assertRaises(BoardSettingsError):
            await self.execute(removals.recover, SimpleNamespace(remove_target=cleaned.append))
        self.assertEqual(cleaned, [])
        self.assertEqual(self.audit.path.read_bytes(), raw)

    @storage_failure_evidence
    async def test_native_save_failure_retains_original_actor_for_explicit_restart_recovery(self):
        value = replace(intent(), actor_id="original-user", operation_id=str(uuid4()))
        store = BoardSettingsStore(self.root / "settings")
        journal = BoardSaveJournal(store.directory)
        adapter = NativeOwner(value)
        record = AsyncMock(side_effect=OSError("private synthetic disk failure"))
        transaction = CombinedBoardSave(store, journal, self.execute, adapter, record)
        with self.assertRaises(BoardSettingsError):
            await transaction.save(value)
        pending = await self.execute(journal.load)
        self.assertFalse(pending.completed)
        self.assertEqual(pending.actor_id, "original-user")
        self.assertEqual(journal.path, store.path)
        self.assertEqual(adapter.rows, value.native_after)
        transaction = CombinedBoardSave(
            store,
            journal,
            self.execute,
            adapter,
            lambda recorded: native.record_save(None, recorded),
        )
        token = NATIVE_ACTOR.set("recovering-admin")
        try:
            await transaction.recover()
        finally:
            NATIVE_ACTOR.reset(token)
        await transaction.recover()
        rows = await self.execute(self.audit.snapshot)
        self.assertTrue(rows)
        self.assertEqual({row[3] for row in rows}, {"original-user"})
        self.assertTrue((await self.execute(journal.load)).completed)
        self.assertEqual(len(rows), len(set(rows)))

    @storage_failure_evidence
    async def test_completion_journal_replace_failure_preserves_pending_actor_and_explicit_recovery(
        self,
    ):
        value = replace(intent(), actor_id="original-user", operation_id=str(uuid4()))
        store = BoardSettingsStore(self.root / "settings")
        journal = BoardSaveJournal(store.directory)
        adapter = NativeOwner(value)
        transaction = CombinedBoardSave(
            store, journal, self.execute, adapter, lambda saved: native.record_save(None, saved)
        )
        replace_journal = journal.replace

        def fail_completion(expected, proposed):
            if proposed is not None and proposed.completed:
                with patch(
                    "custom_components.vestahome.board_settings_store.BoardSettingsStore._before_commit",
                    side_effect=OSError(22, "synthetic private filesystem failure"),
                ):
                    return replace_journal(expected, proposed)
            return replace_journal(expected, proposed)

        with patch.object(journal, "replace", side_effect=fail_completion):
            with self.assertRaisesRegex(BoardSettingsError, "^settings_unavailable$"):
                await transaction.save(value)
        pending = await self.execute(journal.load)
        self.assertFalse(pending.completed)
        self.assertEqual(pending.actor_id, "original-user")
        self.assertEqual(adapter.rows, value.native_after)
        self.assertEqual(await self.execute(store.load), value.after)
        before = await self.execute(self.audit.snapshot)
        self.assertTrue(before)
        retained = journal.path.read_bytes()
        self.assertNotIn(b"synthetic private filesystem failure", retained)
        transaction = CombinedBoardSave(
            store, journal, self.execute, adapter, lambda saved: native.record_save(None, saved)
        )
        token = NATIVE_ACTOR.set("recovering-admin")
        try:
            await transaction.recover()
            await transaction.recover()
        finally:
            NATIVE_ACTOR.reset(token)
        self.assertTrue((await self.execute(journal.load)).completed)
        self.assertEqual(await self.execute(self.audit.snapshot), before)
        self.assertEqual({row[3] for row in before}, {"original-user"})

    async def test_intent_actor_is_server_context_and_legacy_intents_remain_unknown(self):
        value = intent()
        self.assertIsNone(BoardSaveIntent.from_document(value.document()).actor_id)
        token = NATIVE_ACTOR.set("trusted-user")
        try:
            admitted = BoardManagement.intent(
                value.before, value.after, value.native_before, value.native_after
            )
        finally:
            NATIVE_ACTOR.reset(token)
        self.assertEqual(admitted.actor_id, "trusted-user")
        self.assertEqual(BoardSaveIntent.from_document(admitted.document()), admitted)
        for field, invalid in (
            ("actor_id", "bad actor"),
            ("operation_id", "bad"),
            ("actor_id", None),
        ):
            document = admitted.document()
            document[field] = invalid
            with self.subTest(field=field), self.assertRaises(BoardSettingsError):
                BoardSaveIntent.from_document(document)

    def test_actor_comes_from_authenticated_admin_request_only(self):
        request = ContextVar("synthetic-request", default=None)
        with patch.dict(
            "sys.modules", {"homeassistant.helpers.http": SimpleNamespace(current_request=request)}
        ):
            self.assertIsNone(native.request_actor())
            for user, expected in (
                (SimpleNamespace(id="admin", is_admin=True), "admin"),
                (SimpleNamespace(id="user", is_admin=False), None),
                (SimpleNamespace(id="invalid actor", is_admin=True), None),
                (None, None),
            ):
                token = request.set({"hass_user": user, "user_id": "forged"})
                try:
                    self.assertEqual(native.request_actor(), expected)
                finally:
                    request.reset(token)

    def test_invalid_or_future_native_receipts_are_preserved_not_reset(self):
        for value in (
            {},
            {**native.receipt("admin", "edit_board"), "version": 2},
            {**native.receipt("admin", "edit_board"), "operation": "bad"},
            {**native.receipt("admin", "edit_board"), "actor": "bad actor"},
        ):
            with self.subTest(value=value), self.assertRaises(BoardSettingsError):
                native.validate(value)

    def test_native_create_entry_adds_server_receipt_without_replacing_existing_options(self):
        class Base:
            def __init_subclass__(cls, **_kwargs):
                pass

            def async_create_entry(self, **values):
                return values

        namespace = dict(
            __package__="custom_components.vestahome",
            BoardSetupFlow=type("Setup", (), {}),
            ConfigFlow=Base,
            ConfigEntry=SimpleNamespace,
            ConfigFlowResult=dict,
            Any=object,
            DOMAIN="vestahome",
        )
        flow_type = production_body(
            Path(__file__).parents[1] / "custom_components/vestahome/config_flow.py",
            "VestaHomeConfigFlow",
            namespace,
        )
        with patch.object(native, "request_actor", return_value="authenticated-admin"):
            result = flow_type().async_create_entry(
                title="Synthetic", data={"playground": True}, options={"setup_appearance": "White"}
            )
        self.assertEqual(result["options"]["setup_appearance"], "White")
        self.assertEqual(result["options"][native.OPTION]["actor"], "authenticated-admin")
        self.assertEqual(result["options"][native.OPTION]["action"], "create_board")
        self.assertEqual(result["data"], {"playground": True})

    async def test_reconfigure_retains_actor_and_rechecks_native_options_after_projection(self):
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            ConfigEntry=SimpleNamespace,
            ConfigFlowResult=dict,
            Any=object,
            CONF_PLAYGROUND="playground",
            CONF_ORIGIN="origin",
            CONF_PRODUCT="product",
            CONF_API_KEY="api_key",
            DOMAIN="vestahome",
            ConnectionDraft=ConnectionDraft,
            InvalidCredential=InvalidCredential,
            InvalidOrigin=InvalidOrigin,
            normalize_setup_origin=normalize_setup_origin,
            LocalApiError=LocalApiError,
            async_verify_connection=AsyncMock(),
        )
        path = Path(__file__).parents[1] / "custom_components/vestahome/config_flow.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owner = next(node for node in tree.body if isinstance(node, ast.ClassDef))
        method = next(
            node for node in owner.body if getattr(node, "name", None) == "_async_connection_step"
        )
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
        for change, product in ((False, "Flagship"), (False, "Note"), (True, "Note")):
            entry = SimpleNamespace(
                entry_id="board-a",
                data={
                    "origin": "http://synthetic.invalid:7000",
                    "api_key": "synthetic-key",
                    **({"product": product} if product == "Note" else {}),
                },
                options={"setup_appearance": "White"},
            )
            flow = SimpleNamespace(
                flow_id="flow",
                hass=SimpleNamespace(
                    config_entries=SimpleNamespace(
                        async_get_entry=lambda _key, entry=entry: entry,
                        flow=SimpleNamespace(
                            async_progress_by_handler=lambda *_args, **_kwargs: [
                                {"flow_id": "flow"}
                            ]
                        ),
                    )
                ),
                _async_abort_entries_match=MagicMock(),
                _setup_alive=MagicMock(),
                async_update_reload_and_abort=MagicMock(
                    return_value={"type": "abort", "reason": "reconfigure_successful"}
                ),
                async_abort=lambda **value: {"type": "abort", **value},
            )

            async def project(_hass, current, *, change=change):
                if change:
                    current.options = {"setup_appearance": "Black"}

            with (
                patch.object(native, "request_actor", return_value="trusted-admin"),
                patch.object(native, "project", side_effect=project),
            ):
                result = await namespace["_async_connection_step"](
                    flow, "reconfigure", {"origin": entry.data["origin"]}, entry
                )
            self.assertEqual(
                result["reason"], "configuration_changed" if change else "reconfigure_successful"
            )
            self.assertEqual(
                namespace["async_verify_connection"].await_args.kwargs,
                {"product": "Note"} if product == "Note" else {},
            )
            if change:
                flow.async_update_reload_and_abort.assert_not_called()
            else:
                retained = flow.async_update_reload_and_abort.call_args.kwargs["options"]
                self.assertEqual(retained["setup_appearance"], "White")
                self.assertEqual(retained[native.OPTION]["actor"], "trusted-admin")
