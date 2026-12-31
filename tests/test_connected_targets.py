"""Common target discovery over the real owned carrier and disposable authority."""

import json
import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.target_roster import capture_roster
from tests import test_connected_publication as publication_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class ConnectedTargetsTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = publication_tests.ConnectedPublicationTests.asyncSetUp
    worker = publication_tests.ConnectedPublicationTests.worker
    send = publication_tests.ConnectedPublicationTests.send

    async def catalog(self, caller="alice", **values):
        return await self.send(caller, "targets", collection=self.collection, **values)

    async def test_physical_and_virtual_share_one_credential_free_projection(self):
        self.forbid_collection_policy()
        identity = assistant_playground_identity(self.value["coordinator"])
        virtual = AssistantPlaygroundTarget(identity, "native_virtual", "Degree")
        self.library.assistant_playground = lambda: virtual
        self.library.service._history = HistoryInstallation(self.directory / "publication.sqlite3")
        before = await self.library.service.async_get_playground()
        generation = (await self.send("alice", "policy"))["generation"]
        result = await self.catalog()
        self.assertEqual(result["format"], 1)
        self.assertEqual(result["collection"], self.collection)
        self.assertEqual(
            result["targets"],
            sorted(
                [
                    dict(id=BOARD, name="Synthetic board", special_bit="Heart"),
                    dict(id=identity, name="Playground Assistant", special_bit="Degree"),
                ],
                key=lambda row: row["id"],
            ),
        )
        self.assertEqual((await self.send("alice", "policy"))["generation"], generation)
        self.assertEqual(await self.library.service.async_get_playground(), before)
        self.assertEqual(self.sends, [])
        self.assertEqual(self.host.permits, {})
        self.assertEqual(json.dumps(result).count("native_virtual"), 0)
        self.assertNotIn("endpoint", json.dumps(result))
        self.assertNotIn("provider", json.dumps(result))

    async def test_sibling_resolution_and_retired_history_share_one_snapshot(self):
        identity = assistant_playground_identity(self.value["coordinator"])
        virtual = AssistantPlaygroundTarget(identity, "shared_entry", "Heart")
        self.library.assistant_playground = lambda: virtual
        self.library.note_playground = SimpleNamespace()
        self.binding = BoardBindings({BOARD: "retired"}, frozenset())
        roster = capture_roster(self.library, self.binding)
        self.assertEqual(roster.portable("shared_entry"), identity)
        self.assertEqual(roster.portable(NOTE_HISTORY_TARGET), VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        self.assertEqual(roster.native(VIRTUAL_NOTE_PLAYBACK_TARGET_ID), NOTE_HISTORY_TARGET)
        self.assertEqual(roster.native(identity), "shared_entry")
        self.assertIsNone(roster.portable("retired"))
        with self.assertRaises(LibraryError):
            roster.native(BOARD)
        for product in ("Note", "Flagship"):
            self.assertEqual(roster.historical(product)["retired"], BOARD)
        self.assertNotIn("shared_entry", roster.historical("Note"))
        self.assertEqual(roster.historical("Note")[NOTE_HISTORY_TARGET], NOTE_HISTORY_TARGET)
        self.library.note_playground = None
        self.assertFalse(roster.current(self.library, include_store=True))
        self.assertTrue(roster.current(self.library))
        self.library.assistant_playground = lambda: None
        self.assertFalse(roster.current(self.library))
        fresh = capture_roster(self.library, self.binding)
        self.assertNotIn(identity, fresh.targets)
        self.assertNotIn(VIRTUAL_NOTE_PLAYBACK_TARGET_ID, fresh.targets)
        self.assertEqual(fresh.portable(NOTE_HISTORY_TARGET), VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        self.assertEqual(fresh.native(VIRTUAL_NOTE_PLAYBACK_TARGET_ID), NOTE_HISTORY_TARGET)
        with self.assertRaises(LibraryError):
            fresh.target(VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        self.assertNotIn(NOTE_HISTORY_TARGET, fresh.historical("Note"))
        self.assertEqual(fresh.historical("Flagship")[identity], identity)

    async def test_capture_matches_profile_and_retires_replaced_targets_for_every_purpose(self):
        from custom_components.vestahome.execution_targets import TargetPurpose, capture_target

        for product, other in (("Note", "Flagship"), ("Flagship", "Note")):
            self.value["boards"][0]["device_type"] = product
            for purpose in TargetPurpose:
                with self.subTest(product=product, purpose=purpose):
                    self.target = SimpleNamespace(closed=False, product=product)
                    args = self.library, BOARD, self.host.resolve
                    options = dict(
                        purpose=purpose,
                        document=self.value,
                        provisioning=self.library.board_provisioning,
                    )
                    target = await capture_target(*args, product=product, **options)
                    self.assertIs(target.coordinator, self.target)
                    self.assertEqual(target.native, "synthetic")
                    with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                        await capture_target(*args, product=other, **options)
                    self.target = SimpleNamespace(closed=False, product=product)
                    with self.assertRaises(LibraryError):
                        if purpose is TargetPurpose.SETTINGS:
                            target.check_edit(self.library, self.host.resolve)
                        elif purpose is TargetPurpose.CURRENT:
                            target.check_current_binding(self.library, self.host.resolve)
                        else:
                            target.check_execution(self.library, self.host.resolve, "changed")
        self.assertEqual(self.sends, [])
        self.assertEqual(self.host.permits, {})

    async def test_reserved_and_ambiguous_mappings_fail_before_any_disclosure(self):
        for native in (
            {BOARD: "synthetic", str(uuid4()): "synthetic"},
            {VIRTUAL_NOTE_PLAYBACK_TARGET_ID: "synthetic"},
            {assistant_playground_identity(self.value["coordinator"]): "synthetic"},
            {BOARD: NOTE_HISTORY_TARGET},
        ):
            self.binding = SimpleNamespace(native=native, available=frozenset(native))
            with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                await self.catalog()
        self.assertEqual(self.sends, [])
        self.assertEqual(self.host.permits, {})

    async def test_retired_physical_targets_and_missing_virtual_are_omitted(self):
        self.library.assistant_playground = lambda: None
        current = self.target
        for invalid in (
            None,
            SimpleNamespace(closed=True),
            SimpleNamespace(closed=False, virtual=True),
            SimpleNamespace(closed=False, product="Note"),
        ):
            self.target = invalid
            self.assertEqual((await self.catalog())["targets"], [])
        self.target = current
        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset())
        self.assertEqual((await self.catalog())["targets"], [])

    async def test_wrong_collection_and_injected_fields_are_refused_before_projection(self):
        with self.assertRaises(LibraryError):
            await self.send("alice", "targets", collection=str(uuid4()))
        for key, value in (("actor", "admin"), ("native", "synthetic"), ("confirmed", True)):
            with self.subTest(key=key), self.assertRaises(LibraryError):
                await self.catalog(**{key: value})
        with self.assertRaises(LibraryError):
            parse('{"version":2,"op":"targets","collection":"x","collection":"y"}')

    async def test_virtual_identity_or_native_collision_never_retargets_a_physical_board(self):
        for identity, native in (
            (BOARD, "native_virtual"),
            (assistant_playground_identity(self.value["coordinator"]), "synthetic"),
        ):
            virtual = AssistantPlaygroundTarget(identity, native, "Heart")
            self.library.assistant_playground = lambda virtual=virtual: virtual
            with self.assertRaises(LibraryError):
                await self.catalog()

    async def test_virtual_retirement_during_projection_retires_the_whole_reply(self):
        virtual = AssistantPlaygroundTarget(
            assistant_playground_identity(self.value["coordinator"]), "native_virtual", "Heart"
        )
        calls = 0

        def provider():
            nonlocal calls
            calls += 1
            return virtual if calls == 1 else None

        self.library.assistant_playground = provider
        with self.assertRaises(LibraryError):
            await self.catalog()
        self.assertEqual(self.host.permits, {})

    async def test_revoked_computer_cannot_read_catalog(self):
        state = await self.worker(self.roles.read)

        def revoke(value):
            value["computers"]["alice"]["approved"] = False

        await self.worker(partial(self.roles.change, state["revision"], revoke, live))
        with self.assertRaises(LibraryError):
            await self.catalog()

    async def test_catalog_order_and_identity_survive_repeated_reads(self):
        virtual = AssistantPlaygroundTarget(
            assistant_playground_identity(self.value["coordinator"]), "native_virtual", "Heart"
        )
        self.library.assistant_playground = lambda: virtual
        first = await self.catalog()
        second = await self.catalog("bob")
        self.assertEqual(first, second)
        self.assertEqual(len({row["id"] for row in first["targets"]}), 2)

    async def test_negotiated_presentation_reads_native_rooms_without_changing_legacy_rows(self):
        identity = assistant_playground_identity(self.value["coordinator"])
        virtual = AssistantPlaygroundTarget(identity, "native_virtual", "Degree")
        self.library.assistant_playground = lambda: virtual
        self.library.note_playground = SimpleNamespace(
            target_presentation=AsyncMock(return_value=(7, True, "White")),
            target_presentation_epoch=7,
        )
        self.library.target_presentation = lambda: {
            "synthetic": ("physical", "Native room", "mdi:sofa", None, "Front hall"),
            "native_virtual": ("playground", "Office", None, "White", "Flagship virtual"),
            NOTE_HISTORY_TARGET: ("playground", "Desk", "mdi:desk", None, "Note virtual"),
        }
        current = await self.catalog(format=2)
        self.assertEqual(current["format"], 2)
        rows = {row["id"]: row for row in current["targets"]}
        self.assertEqual(rows[identity]["kind"], "playground")
        self.assertEqual(rows[identity]["location"], "Office")
        self.assertEqual(rows[identity]["appearance"], "White")
        self.assertEqual(rows[BOARD]["location"], "Native room")
        self.assertEqual(rows[BOARD]["location_icon"], "mdi:sofa")
        self.assertEqual(rows[BOARD]["name"], "Front hall")
        self.assertEqual(rows[identity]["name"], "Flagship virtual")
        self.assertEqual(rows[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["name"], "Note virtual")
        self.assertEqual(rows[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["location"], "Desk")
        self.assertEqual(rows[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["location_icon"], "mdi:desk")
        self.assertEqual(rows[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["appearance"], "White")
        self.library.note_playground.target_presentation_epoch += 1
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await self.catalog(format=2)
        self.assertNotIn("location_icon", rows[identity])
        legacy = await self.catalog()
        self.assertEqual(legacy["format"], 1)
        self.assertEqual(set(legacy["targets"][0]), {"id", "name", "special_bit"})
        self.assertEqual(
            {row["name"] for row in legacy["targets"]}, {"Synthetic board", virtual.name}
        )
        self.assertEqual(self.sends, [])

    async def test_roster_or_authority_change_across_note_read_retires_the_whole_catalog(self):
        identity = assistant_playground_identity(self.value["coordinator"])
        virtual = AssistantPlaygroundTarget(identity, "native_virtual", "Heart")
        self.library.assistant_playground = lambda: virtual
        rooms = {
            "synthetic": ("physical", "Office"),
            "native_virtual": ("playground", "Laundry"),
            NOTE_HISTORY_TARGET: ("playground", "Study"),
        }
        self.library.target_presentation = rooms.copy
        repository = self.library.connected_library.repository
        other = await self.worker(
            partial(self.create_repository, self.directory / "other.sqlite3", self.text)
        )
        original = repository.database
        for change in (*rooms, "product", "replacement", "collection", "role"):

            async def retire(change=change):
                if change in rooms:
                    rooms[change] = (rooms[change][0], "Different")
                elif change == "product":
                    self.target.product = "Note"
                elif change == "replacement":
                    self.target = SimpleNamespace(closed=False)
                elif change == "collection":
                    repository.database = other.database
                else:
                    state = await self.worker(self.roles.read)
                    await self.worker(
                        partial(
                            self.roles.change,
                            state["revision"],
                            lambda value: value["computers"]["alice"].update(approved=False),
                            live,
                        )
                    )
                return 1, True, "Black"

            self.library.note_playground = SimpleNamespace(
                target_presentation=retire, target_presentation_epoch=1
            )
            with self.subTest(change=change), self.assertRaises(LibraryError):
                await self.catalog(format=2)
            repository.database = original
            self.target.product = "Flagship"
        self.assertEqual(self.sends, [])

    async def test_missing_or_changed_native_presentation_never_returns_guessed_metadata(self):
        with self.assertRaises(LibraryError):
            await self.catalog(format=2)
        calls = 0

        def changed():
            nonlocal calls
            calls += 1
            return {
                "synthetic": ("physical", "Office", None, None, "Before" if calls == 1 else "After")
            }

        self.library.target_presentation = changed
        with self.assertRaises(LibraryError):
            await self.catalog(format=2)
        self.library.target_presentation = lambda: {"synthetic": ("playground", "Office")}
        with self.assertRaises(LibraryError):
            await self.catalog(format=2)

    async def test_unavailable_note_storage_does_not_block_verified_flagship_targets(self):
        from custom_components.vestahome.note_history_store import UnavailableNoteStore

        identity = assistant_playground_identity(self.value["coordinator"])
        self.library.assistant_playground = lambda: AssistantPlaygroundTarget(
            identity, "native_virtual", "Degree"
        )
        self.library.target_presentation = lambda: {
            "synthetic": ("physical", "Native room"),
            "native_virtual": ("playground", "Office"),
        }
        self.library.note_playground = NotePlayground(UnavailableNoteStore())

        self.assertEqual(
            {row["id"] for row in (await self.catalog(format=2))["targets"]},
            {
                BOARD,
                identity,
            },
        )

    async def test_target_presentation_format_is_exact_and_does_not_extend_other_operations(self):
        for value in (1, 3, True, "2", None):
            with self.subTest(value=value), self.assertRaises(LibraryError):
                await self.catalog(format=value)
        with self.assertRaises(LibraryError):
            await self.send(
                "alice", "target_current", collection=self.collection, target=BOARD, format=2
            )
