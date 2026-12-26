"""Real management/native adapter bodies over synthetic HA metadata owners."""

import asyncio
import copy
import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_native import NativeBoards
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import DATA_KEY, BoardSettingsHost
from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.domain.board_settings import BoardSettingsError, parse_request
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_settings import MemoryStore, draft
from tests.test_schedule_authority import production_body


class SecretFreeData:
    def get(self, key, default=None):
        # Addresses and manufacturer IDs are editable public metadata. Browsing
        # must still never inspect the credential value.
        if key == "playground":
            return False
        if key in {"board_id", "origin", "product"}:
            return default
        raise AssertionError("Board metadata reads must not inspect credentials")


class Entries:
    def __init__(self):
        self.entry = SimpleNamespace(
            entry_id="board-a",
            title="Original",
            domain=DOMAIN,
            data=SecretFreeData(),
            pref_disable_polling=False,
            modified_at=0,
        )
        self.rows = {self.entry.entry_id: self.entry}
        self.writes, self.reloads = [], []

    def async_entries(self, domain):
        return [row for row in self.rows.values() if row.domain == domain]

    def async_get_entry(self, key):
        return self.rows.get(key)

    def async_update_entry(self, entry, **fields):
        self.writes.append(fields)
        for key, value in fields.items():
            setattr(entry, key, value)
        entry.modified_at += 1

    async def async_reload(self, key):
        self.reloads.append(key)
        return True


class Devices:
    def __init__(self):
        self.device = SimpleNamespace(id="device-a", area_id=None)
        self.writes = []

    def async_get_device_by_identifier(self, identifier, entry_id):
        from custom_components.vestahome.playground_presentation import playground_note_device

        if identifier == (DOMAIN, playground_note_device()[0]):
            return getattr(self, "note_device", None)
        assert identifier == (DOMAIN, entry_id)
        return self.device

    def async_update_device(self, device_id, **fields):
        target = self.device if device_id == self.device.id else self.note_device
        assert device_id == target.id
        self.writes.append(fields)
        for key, value in fields.items():
            setattr(target, key, value)


def native_fixture():
    native = object.__new__(NativeBoards)
    entries, devices = Entries(), Devices()
    native.hass = SimpleNamespace(config_entries=entries)
    native.devices, native._fence = devices, None
    areas = [
        SimpleNamespace(id="area-a", name="Living room"),
        SimpleNamespace(id="area-b", name="Office"),
    ]
    native.area_registry = SimpleNamespace(
        async_list_areas=lambda: areas,
        async_get_area=lambda key: next((area for area in areas if area.id == key), None),
    )
    native.available = lambda key: key in entries.rows
    return native, entries, devices


class ManagementTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        await ManagementTests.open_settings(self)

    async def open_settings(self):
        self.store = MemoryStore()
        self.native, self.entries, self.devices = native_fixture()

        async def execute(call):
            return call()

        self.owner = BoardSettingsHost(self.store)
        self.transaction = CombinedBoardSave(self.store, execute, self.native)
        self.manager = self.owner.management = BoardManagement(
            self.owner, self.transaction, self.native
        )
        await self.owner.read()

    async def request(self, action="read", value=None, admission=lambda: None):
        return await self.owner.run_management(
            lambda: self.manager.dispatch(action, value, admission), admission
        )

    async def edit(self):
        read = await self.request()
        row = read["boards"][0]
        before = [
            {
                key: row[key]
                for key in ("entry_id", "name", "virtual", "device_id", "area_id", "polling")
            }
        ]
        return {
            **draft(),
            "baseline": read["baseline"],
            "native_before": before,
            "native_after": [
                {**before[0], "name": "Updated", "area_id": "area-a", "polling": False}
            ],
        }

    async def test_combined_save_updates_native_owners_and_preferences_without_secret_access(self):
        saved = await self.request("save", await self.edit())
        row = saved["boards"][0]
        self.assertEqual(
            (row["name"], row["area_id"], row["polling"], row["appearance"]),
            ("Updated", "area-a", False, "White"),
        )
        self.assertEqual(saved["preferred_entry_id"], "board-a")
        self.assertIsNone(saved["recovery"])
        self.assertEqual(self.entries.reloads, ["board-a"])
        self.assertTrue(self.store.intent.completed)
        self.assertEqual(set(self.entries.writes[0]), {"title", "pref_disable_polling"})
        self.assertEqual(self.devices.writes, [{"area_id": "area-a"}])

    async def test_workspace_rechecks_current_publication_binding_after_show(self):
        async def settle(targets, intent, admission):
            admission()
            self.assertEqual(targets, {"board-a"})
            self.store.save(intent.before, intent.after)

        bindings = SimpleNamespace(native={}, available=set())
        owner = SimpleNamespace(
            connected_required=True,
            board_provisioning=SimpleNamespace(
                host=SimpleNamespace(current_bindings=lambda: bindings)
            ),
        )
        for product in ("Flagship", "Note"):
            if product == "Note":
                await self.open_settings()
            self.manager.hass = SimpleNamespace(data={"vestahome_library": owner})
            self.transaction.settle_visibility = settle
            self.entries.entry.data = {"product": product}
            for binding in ("before", "after"):
                bindings.native = {binding: "board-a"}
                bindings.available = {binding}
                read = await self.request("read_workspace")
                row = read["boards"]["boards"][0]
                self.assertEqual(row["shared_board"], binding)
                self.assertEqual(row["publication_mode"], "connected")
                for visible in (False, True):
                    state = read["boards"]
                    read = await self.request(
                        "save_target",
                        dict(
                            baseline=state["baseline"],
                            revision=state["revision"],
                            entry_id="board-a",
                            visible=visible,
                        ),
                    )
                    self.assertEqual(read, await self.request("read_workspace"))
                    self.assertEqual(
                        read["boards"]["boards"][0].get("shared_board"),
                        binding if visible else None,
                    )

    async def test_visible_registered_note_uses_shared_workspace_favorite(self):
        self.entries.entry.data = {"product": "Note"}
        read = await self.request()
        self.assertEqual(read["boards"][0]["product"], "Note")
        rows = [row.document() for row in self.native.capture()]
        saved = await self.request(
            "save",
            {
                **draft(),
                "baseline": read["baseline"],
                "native_before": rows,
                "native_after": rows,
            },
        )
        self.assertEqual(saved["preferred_entry_id"], "board-a")
        self.assertEqual((await self.request())["preferred_entry_id"], "board-a")
        self.assertEqual(self.entries.writes, [])
        self.assertTrue(self.store.intent.completed)

    async def test_poll_interval_is_per_entry_and_reloads_only_the_changed_board(self):
        second = copy.copy(self.entries.entry)
        second.entry_id, second.title = "board-b", "Second"
        self.entries.rows[second.entry_id] = second
        read = await self.request()
        before = [row.document() for row in self.native.capture()]
        after = [{**before[0], "poll_interval_minutes": 45}, before[1]]
        result = await self.request(
            "save",
            {
                **draft(keys=("board-a", "board-b")),
                "baseline": read["baseline"],
                "native_before": before,
                "native_after": after,
            },
        )
        self.assertEqual(self.entries.entry.options["poll_interval_minutes"], 45)
        self.assertFalse(hasattr(second, "options"))
        self.assertEqual(self.entries.reloads, ["board-a"])
        self.assertEqual(result["boards"][0]["poll_interval_minutes"], 45)
        self.assertNotIn("poll_interval_minutes", result["boards"][1])
        self.assertEqual(self.store.intent.native_after[0].poll_interval_minutes, 45)

    async def test_confirmed_native_removal_after_completed_save_is_not_interrupted_save(self):
        await self.request("save", await self.edit())
        self.entries.rows.clear()
        current = await self.request()
        self.assertEqual(current["boards"], [])
        self.assertIsNone(current["recovery"])
        self.assertTrue(self.owner.ready)
        # Keep retired profile/default references; deletion does not erase content.
        self.assertEqual(current["preferred_entry_id"], "board-a")

    async def test_completed_save_still_requires_recovery_for_changed_surviving_values(self):
        await self.request("save", await self.edit())
        self.entries.entry.title = "Native rename"
        current = await self.request()
        self.assertIsNotNone(current["recovery"])

    async def test_verified_external_room_after_completed_save_retires_only_journal(self):
        await self.request("save", await self.edit())
        before = tuple(self.native.capture())
        state = self.store.load()
        self.devices.device.area_id = "area-b"
        after = tuple(self.native.capture())
        self.assertTrue(await self.manager.observe_external_rooms(before, after, lambda: None))
        self.assertIsNone(self.store.intent)
        self.assertEqual(self.store.load(), state)
        self.assertIsNone((await self.request())["recovery"])
        self.assertEqual(self.devices.writes, [{"area_id": "area-a"}])

    async def test_external_room_cannot_retire_startup_unknown_or_incomplete_receipt(self):
        await self.request("save", await self.edit())
        before = tuple(self.native.capture())
        self.devices.device.area_id = "area-b"
        after = tuple(self.native.capture())
        receipt = self.store.intent
        self.transaction._room_proof = None
        self.assertFalse(await self.manager.observe_external_rooms(before, after, lambda: None))
        self.assertEqual(self.store.intent, receipt)
        self.store.intent = replace(receipt, completed=False)
        self.assertFalse(await self.manager.observe_external_rooms(before, after, lambda: None))
        self.assertIsNotNone((await self.request())["recovery"])

    async def test_observing_own_save_learns_new_receipt_without_retiring_it(self):
        before = tuple(self.native.capture())
        await self.request("save", await self.edit())
        after = tuple(self.native.capture())
        receipt = self.store.intent
        self.assertFalse(await self.manager.observe_external_rooms(before, after, lambda: None))
        self.assertEqual(self.store.intent, receipt)
        self.devices.device.area_id = None
        self.assertTrue(
            await self.manager.observe_external_rooms(
                after, tuple(self.native.capture()), lambda: None
            )
        )

    async def test_external_native_change_during_journal_retirement_restores_evidence(self):
        await self.request("save", await self.edit())
        before = tuple(self.native.capture())
        self.devices.device.area_id = "area-b"
        after = tuple(self.native.capture())
        receipt, original = self.store.intent, self.store.replace_intent

        def changed(expected, proposed):
            original(expected, proposed)
            if proposed is None:
                self.entries.entry.title = "Concurrent native rename"

        self.store.replace_intent = changed
        self.assertFalse(await self.manager.observe_external_rooms(before, after, lambda: None))
        self.assertEqual(self.store.intent, receipt)
        self.assertIsNotNone((await self.request())["recovery"])

    async def test_registry_observer_admits_rename_but_holds_replaced_identity(self):
        for field, value in (("name", "Native rename"), ("device_id", "replacement")):
            await self.asyncSetUp()
            await self.request("save", await self.edit())
            before = tuple(self.native.capture())
            if field == "name":
                self.entries.entry.title = value
            else:
                self.devices.device.id = value
            self.devices.device.area_id = "area-b"
            after = tuple(self.native.capture())
            observed = await self.manager.observe_external_rooms(before, after, lambda: None)
            if field == "name":
                self.assertTrue(observed)
                self.assertIsNone((await self.request())["recovery"])
                continue
            self.assertFalse(observed)
            self.assertIsNotNone(self.store.intent)
            self.assertIsNotNone((await self.request())["recovery"])

    async def test_virtual_note_startup_uses_shared_journal_and_survives_readback(self):
        from custom_components.vestahome.domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID

        target = VIRTUAL_NOTE_STARTUP_ENTRY_ID

        async def choose():
            reviewed = await self.request()
            return await self.request(
                "set_startup",
                {
                    "preferred_entry_id": target,
                    "revision": reviewed["revision"],
                    "baseline": reviewed["baseline"],
                },
            )

        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await choose()
        self.assertIsNone(self.store.intent)

        visibility = 0
        self.owner.note_startup_revision = lambda: visibility

        async def verify_note(admission):
            admission()
            if visibility is None:
                raise BoardSettingsError("board_settings_changed")
            return visibility, admission

        self.manager.verify_note_startup = verify_note
        saved = (await choose())["boards"]
        self.assertEqual(saved["preferred_entry_id"], target)
        self.assertEqual(self.store.intent.after.preferred, target)
        self.assertEqual(self.store.intent.after.profiles, ())
        self.assertEqual((await self.request())["preferred_entry_id"], target)
        self.assertEqual(self.entries.writes, [])
        visibility = None
        self.assertIsNone((await self.request())["preferred_entry_id"])
        visibility = 4
        self.assertIsNone((await self.request())["preferred_entry_id"])
        selected = (await choose())["boards"]
        self.assertEqual(self.store.intent.after.note_startup_revision, 4)
        self.assertEqual(int(selected["revision"]), int(saved["revision"]) + 1)
        self.assertEqual((await self.request())["preferred_entry_id"], target)

    async def test_startup_selects_both_products_without_rewriting_profiles_or_native_rows(self):
        for product in ("Note", "Flagship"):
            with self.subTest(product=product):
                await self.asyncSetUp()
                self.entries.entry.data = {"product": product}
                before = await self.request()
                change = {key: before[key] for key in ("baseline", "revision")}
                change["preferred_entry_id"] = "board-a"
                receipt = await self.request("set_startup", change)
                self.assertEqual(receipt, await self.request("read_workspace"))
                after = receipt["boards"]
                self.assertEqual(after["preferred_entry_id"], "board-a")
                self.assertEqual(after["boards"], before["boards"])
                self.assertEqual(self.store.load().profiles, ())
                self.assertEqual(self.store.intent.native_before, self.store.intent.native_after)
                original = self.store.intent
                with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
                    await self.request("set_startup", change)
                repeated = {key: after[key] for key in ("baseline", "revision")}
                repeated["preferred_entry_id"] = "board-a"
                self.assertEqual(await self.request("set_startup", repeated), receipt)
                self.assertIs(self.store.intent, original)
                cleared = await self.request("set_startup", repeated | {"preferred_entry_id": None})
                self.assertIsNone(cleared["boards"]["preferred_entry_id"])
                self.assertEqual(cleared["boards"]["boards"], before["boards"])
                self.assertEqual(self.store.load().profiles, ())
                self.assertEqual(
                    self.entries.writes + self.devices.writes + self.entries.reloads, []
                )

    async def test_held_workspace_pairs_the_live_note_area_with_its_review_token(self):
        from custom_components.vestahome.note_playground import STORAGE_KEY

        self.entries.entry.data = {"playground": True}
        self.devices.note_device = SimpleNamespace(id="native-note", area_id="area-a")

        async def metadata():
            return {"revision": 1, "profile": {"appearance": "White", "area_id": "area-a"}}

        self.manager.hass = SimpleNamespace(
            data={STORAGE_KEY: SimpleNamespace(settings_snapshot=metadata)}
        )
        original = await self.request("read_workspace")
        inspect = self.transaction.inspect
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(admission):
            entered.set()
            await release.wait()
            return await inspect(admission)

        self.transaction.inspect = held
        pending = asyncio.create_task(self.request("read_workspace"))
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            self.devices.note_device.area_id = "area-b"
        finally:
            release.set()
        result = await pending
        self.assertEqual(result["note"]["profile"]["area_id"], "area-b")
        self.assertNotEqual(result["boards"]["baseline"], original["boards"]["baseline"])
        self.assertEqual(result, await self.request("read_workspace"))

        entered.clear()
        release.clear()
        pending = asyncio.create_task(self.request("read_workspace"))
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            self.manager.hass.data[STORAGE_KEY] = object()
        finally:
            release.set()
        with self.assertRaisesRegex(BoardSettingsError, "settings_closed"):
            await pending

    async def test_virtual_flagship_edit_uses_reviewed_target_and_preserves_selection(self):
        self.entries.entry.data = {"playground": True}
        before = (await self.request("read_workspace"))["boards"]
        startup = await self.request(
            "set_startup",
            {
                "preferred_entry_id": "board-a",
                "revision": before["revision"],
                "baseline": before["baseline"],
            },
        )
        change = {
            "entry_id": "board-a",
            "revision": startup["boards"]["revision"],
            "baseline": startup["boards"]["baseline"],
            "profile": {"appearance": "White", "area_id": "area-a", "special_bit": "Degree"},
        }
        saved = await self.request("save_target", change)
        self.assertEqual(saved, await self.request("read_workspace"))
        self.assertEqual(saved["boards"]["preferred_entry_id"], "board-a")
        board = saved["boards"]["boards"][0]
        self.assertEqual({key: board[key] for key in change["profile"]}, change["profile"])
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await self.request("save_target", change)
        self.assertEqual(len(self.devices.writes), 1)
        self.assertEqual(await self.request("read_workspace"), saved)

    async def test_special_bit_edit_is_native_metadata_and_can_return_to_heart(self):
        change = await self.edit()
        change["native_after"][0]["special_bit"] = "Degree"
        saved = await self.request("save", change)
        self.assertEqual(saved["boards"][0]["special_bit"], "Degree")
        self.assertEqual(self.entries.entry.options["special_bit"], "Degree")
        old = self.native.capture()[0]
        self.native.apply(old, replace(old, special_bit="Heart"))
        self.assertEqual(self.native.capture()[0].special_bit, "Heart")

    async def test_invalid_native_field_or_changed_membership_is_refused_before_prepare(self):
        for change in ("unknown", "virtual", "device", "area", "missing", "secret"):
            request = await self.edit()
            if change == "unknown":
                request["native_after"][0]["extra"] = True
            elif change == "virtual":
                request["native_after"][0]["virtual"] = True
            elif change == "device":
                request["native_after"][0]["device_id"] = "replacement"
            elif change == "area":
                request["native_after"][0]["area_id"] = "not-an-area"
            elif change == "missing":
                request["native_after"] = []
            else:
                request["api_key"] = "synthetic-private"
            with self.subTest(change=change), self.assertRaises(BoardSettingsError):
                await self.request("save", request)
            self.assertIsNone(self.store.intent)
            self.assertEqual(self.entries.writes, [])

    async def test_native_credential_revision_change_fences_stale_draft_without_reading_data(self):
        request = await self.edit()
        self.entries.entry.modified_at += 1
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            await self.request("save", request)
        self.assertIsNone(self.store.intent)

    async def test_native_entry_replacement_during_prepare_leaves_receipt_without_effect(self):
        request = await self.edit()
        original = self.store.replace_intent

        def replaced(expected, proposed):
            result = original(expected, proposed)
            self.entries.rows["board-a"] = copy.copy(self.entries.entry)
            return result

        self.store.replace_intent = replaced
        with self.assertRaises(BoardSettingsError):
            await self.request("save", request)
        self.assertIsNotNone(self.store.intent)
        self.assertEqual(self.entries.writes, [])

    async def test_partial_native_failure_requires_explicit_reviewed_recovery(self):
        request = await self.edit()
        original = self.devices.async_update_device

        def failed(*args, **kwargs):
            raise OSError("synthetic-private")

        self.devices.async_update_device = failed
        with self.assertRaises(BoardSettingsError):
            await self.request("save", request)
        read = await self.request()
        self.assertTrue(read["recovery"]["can_finish"])
        self.assertEqual(read["recovery"]["requested"]["boards"][0]["area_id"], "area-a")
        with self.assertRaises(BoardSettingsError):
            await self.owner.read()
        self.devices.async_update_device = original
        saved = await self.request("finish", {"baseline": read["baseline"], "confirm": True})
        self.assertIsNone(saved["recovery"])
        self.assertEqual(saved["boards"][0]["area_id"], "area-a")

    async def test_external_conflict_can_be_kept_without_overwriting_native_values(self):
        await self.request("save", await self.edit())
        self.entries.entry.title = "External change"
        self.entries.entry.modified_at += 1
        read = await self.request()
        self.assertFalse(read["recovery"]["can_finish"])
        writes = len(self.entries.writes)
        kept = await self.request("keep_current", {"baseline": read["baseline"], "confirm": True})
        self.assertEqual(kept["boards"][0]["name"], "External change")
        self.assertIsNone(kept["recovery"])
        self.assertEqual(len(self.entries.writes), writes)
        self.assertIsNone(self.store.intent)

    async def test_deleted_area_disables_finish_instead_of_offering_a_failing_recovery(self):
        await self.request("save", await self.edit())
        self.store.intent = replace(self.store.intent, completed=False)
        self.native.area_registry.async_get_area = lambda key: None
        read = await self.request()
        self.assertFalse(read["recovery"]["can_finish"])
        writes = len(self.entries.writes)
        kept = await self.request("keep_current", {"baseline": read["baseline"], "confirm": True})
        self.assertIsNone(kept["recovery"])
        self.assertEqual(len(self.entries.writes), writes)

    async def test_recovery_confirmation_cannot_apply_a_different_or_changed_review(self):
        await self.request("save", await self.edit())
        self.entries.entry.title = "External"
        read = await self.request()
        self.entries.entry.title = "Newer external"
        for value in (
            {"baseline": read["baseline"], "confirm": True},
            {"baseline": read["baseline"], "confirm": False},
        ):
            with self.assertRaises(BoardSettingsError):
                await self.request("keep_current", value)
        self.assertIsNotNone(self.store.intent)

    async def test_metadata_read_is_side_effect_free_and_never_reads_keys(self):
        read = await self.request()
        self.assertEqual(read["version"], 2)
        self.assertEqual(len(read["areas"]), 2)
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.store.intent_writes, 0)
        self.assertNotIn("api_key", json.dumps(read))

    async def test_failed_startup_read_leaves_editor_and_preference_writes_unavailable(self):
        ready = await self.request()

        def corrupt():
            raise BoardSettingsError("invalid_board_settings")

        self.store.load = corrupt
        with self.assertRaisesRegex(BoardSettingsError, "invalid_board_settings"):
            await self.owner.read()
        self.assertFalse(self.owner.ready)
        startup = {key: ready[key] for key in ("revision", "baseline")}
        startup["preferred_entry_id"] = "board-a"
        with self.assertRaisesRegex(BoardSettingsError, "invalid_board_settings"):
            await self.request("set_startup", startup)
        self.assertEqual(self.store.writes, 0)
        self.assertEqual(self.store.intent_writes, 0)
        self.assertEqual(self.entries.writes, [])

    async def test_cancelled_request_retains_gate_and_permission_loss_stops_before_native_mutation(
        self,
    ):
        request = await self.edit()
        entered, release = asyncio.Event(), asyncio.Event()
        admitted = True

        def admission():
            if not admitted:
                raise BoardSettingsError("unauthorized")

        async def held(call):
            if call.__name__ == "<lambda>":
                entered.set()
                await asyncio.wait_for(release.wait(), 2)
            return call()

        self.transaction.execute = held
        task = asyncio.create_task(self.request("save", request, admission))
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaisesRegex(BoardSettingsError, "settings_busy"):
            await self.owner.read()
        admitted = False
        release.set()
        await self.owner._pending
        self.assertIsNotNone(self.store.intent)
        self.assertEqual(self.entries.writes, [])
        self.assertFalse(self.owner.busy)

    async def test_shutdown_closes_shared_gate_and_retains_prepared_recovery(self):
        request = await self.edit()
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            if call.__name__ == "<lambda>":
                entered.set()
                await asyncio.wait_for(release.wait(), 2)
            return call()

        self.transaction.execute = held

        task = asyncio.create_task(self.request("save", request))
        await asyncio.wait_for(entered.wait(), 2)
        stop = asyncio.create_task(self.owner.async_stop())
        await asyncio.sleep(0)
        self.assertTrue(self.owner.closed)
        deadline = self.owner._stop_deadline
        try:
            stop.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await stop
            self.assertTrue(self.owner.busy)
            repeated = asyncio.create_task(self.owner.async_stop())
            await asyncio.sleep(0)
            self.assertEqual(self.owner._stop_deadline, deadline)
        finally:
            release.set()
        with self.assertRaises(BoardSettingsError):
            await task
        await repeated
        self.assertIsNotNone(self.store.intent)
        self.assertEqual(self.entries.writes, [])

    async def test_admin_websocket_body_rechecks_connection_owner_and_role(self):
        path = (
            Path(__file__).parents[1] / "custom_components/vestahome/board_management_websocket.py"
        )
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            LEASE="lease",
            BoardSettingsError=BoardSettingsError,
            parse_request=parse_request,
        )
        from custom_components.vestahome.board_settings_host import ERRORS

        namespace["ERRORS"] = ERRORS
        namespace["_Lease"] = production_body(path, "_Lease", namespace)
        namespace["_error"] = production_body(path, "_error", namespace)
        body = production_body(path, "websocket_board_management", namespace)
        replies = []
        user = SimpleNamespace(is_admin=True)
        client = SimpleNamespace(
            user=user,
            subscriptions={},
            send_result=lambda *args: replies.append(("ok", args)),
            send_error=lambda *args: replies.append(("error", args)),
        )
        hass = SimpleNamespace(data={DATA_KEY: self.owner})
        self.owner.management.hass = hass
        await body(hass, client, {"id": 1, "type": "vestahome/board_management", "action": "read"})
        self.assertEqual(replies[0][0], "ok")
        self.assertEqual(client.subscriptions, {})
        from custom_components.vestahome.note_playground import STORAGE_KEY

        request = {"id": 2, "type": "vestahome/board_management", "action": "read_workspace"}
        note = {
            "revision": 2,
            "device_id": None,
            "profile": {"appearance": "Black", "area_id": None},
        }

        async def note_snapshot():
            return note

        hass.data[STORAGE_KEY] = SimpleNamespace(settings_snapshot=note_snapshot)
        await body(hass, client, request)
        self.assertEqual(replies[-1][1][1], {"boards": replies[0][1][1], "note": note})
        self.assertEqual(client.subscriptions, {})

        async def unavailable_note():
            raise OSError()

        hass.data[STORAGE_KEY] = SimpleNamespace(settings_snapshot=unavailable_note)
        await body(hass, client, request)
        self.assertEqual(replies[-1][1][1], {"boards": replies[0][1][1], "note": None})

        async def retired_note():
            hass.data[STORAGE_KEY] = object()
            return note

        hass.data[STORAGE_KEY] = SimpleNamespace(settings_snapshot=retired_note)
        await body(hass, client, request)
        self.assertEqual(replies[-1][1][1], "settings_closed")
        self.assertEqual(client.subscriptions, {})
        replies.clear()
        client.user.is_admin = False
        await body(hass, client, {"id": 2, "type": "vestahome/board_management", "action": "read"})
        self.assertEqual(replies[0][1][1], "unauthorized")
        self.assertEqual(client.subscriptions, {})
