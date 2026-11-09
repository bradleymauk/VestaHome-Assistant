"""Rotation-only immutable blank through real domain, Library and execution owners."""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID, blank_source
from custom_components.vestahome.domain.rotations import (
    TICKS_PER_MINUTE,
    BoardRotation,
    RotationEntry,
    RotationError,
)
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tests import test_connected_rotations as saved
from tests import test_owned_merge_metadata as merge
from tests import test_rotation_end_to_end as execution
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


def definition(count=2):
    return BoardRotation(
        tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, LogicalMessage.blank()) for _ in range(count))
    )


class BlankDomainTests(unittest.TestCase):
    def test_canonical_empty_capture_roundtrips_and_repeats_count_independently(self):
        value = definition()
        self.assertTrue(value.can_admit)
        self.assertFalse(definition(1).can_admit)
        self.assertEqual(rotation_json.from_json(rotation_json.to_json(value)), value)
        self.assertEqual(blank_source()["name"], "blank")
        self.assertEqual(value.entries[0].message, LogicalMessage.blank())

    def test_blank_cannot_capture_nonblank_pixels_in_domain_or_json(self):
        bits = [list(row) for row in LogicalMessage.blank().bits]
        bits[0][0] = "Blue"
        with self.assertRaises(RotationError):
            RotationEntry(uuid4(), BLANK_SOURCE_ID, LogicalMessage(bits))
        payload = rotation_json.to_data(definition())
        payload["entries"][0]["message"]["bits"][0][0] = "Blue"
        with self.assertRaises(RotationError):
            rotation_json.from_json(json.dumps(payload))

    def test_source_read_owns_detached_pixels_without_normal_catalog_identity(self):
        first, second = blank_source(), blank_source()
        first["message"]["bits"][0][0] = "Blue"
        self.assertEqual(second["message"], json.loads(LogicalMessage.blank().to_json()))
        self.assertNotEqual(str(BLANK_SOURCE_ID), COLOR_FIELD)


class BlankLibraryTests(ConnectedLibraryFixture, unittest.TestCase):
    query = saved.ConnectedRotationTests.query
    definition = saved.ConnectedRotationTests.definition
    save = saved.ConnectedRotationTests.save

    def test_scoped_source_is_public_immutable_current_and_absent_from_normal_boards(self):
        before = self.repository.database._path.read_bytes()
        for actor in ("alice", "owner", "admin", "controller"):
            result = self.query(actor, "rotation_blank_source")
            self.assertEqual(
                set(result), {"id", "name", "message", "immutable", "generation", "excluded_source"}
            )
            self.assertEqual(result["id"], str(BLANK_SOURCE_ID))
            self.assertEqual(result["name"], "blank")
            self.assertTrue(result["immutable"])
            self.assertEqual(result["message"], self.message)
            self.assertEqual(result["generation"], self.generation())
            self.assertEqual(result["excluded_source"]["id"], COLOR_FIELD)
            with self.assertRaises(LibraryError):
                self.request(actor, "get", identity=str(BLANK_SOURCE_ID))
        page = self.request("alice", "items", limit=64, cursor=None)
        self.assertNotIn(str(BLANK_SOURCE_ID), [row["id"] for row in page["entries"]])
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_source_read_rejects_other_collection_fields_and_tracks_retained_hidden_overlay(self):
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            self.request("alice", "rotation_blank_source", collection=str(uuid4()))
        with self.assertRaises(LibraryError):
            self.query("alice", "rotation_blank_source", identity=str(BLANK_SOURCE_ID))
        with closing(sqlite3.connect(self.repository.database._path)) as connection:
            connection.execute("UPDATE catalog_overlays SET hidden=1 WHERE id=?", (COLOR_FIELD,))
            connection.execute("UPDATE collection SET generation=generation+1")
            connection.commit()
        before = self.repository.database._path.read_bytes()
        result = self.query("alice", "rotation_blank_source")
        self.assertIsNone(result["excluded_source"])
        self.assertEqual(result["generation"], self.generation())
        self.assertEqual(before, self.repository.database._path.read_bytes())

    def test_all_roles_save_repeated_blank_as_rotation_without_saver_or_board_row(self):
        for actor in ("alice", "owner", "admin"):
            value = self.save(actor, blank_source(), name="blank")
            self.assertFalse(value["private"])
            self.assertTrue(value["available"])
            self.assertEqual(len(value["definition"]["entries"]), 2)
            summary = self.query(actor, "rotation_metadata", identity=value["id"])
            self.assertTrue(summary["available"])
        with closing(sqlite3.connect(self.repository.database._path)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM items WHERE id=?", (str(BLANK_SOURCE_ID),)
                ).fetchone()[0],
                0,
            )
        self.repository.validate_startup()

    def test_one_blank_is_not_new_rotation_and_blank_does_not_bypass_other_private_source(self):
        args = dict(
            identity=str(uuid4()),
            revision="0",
            name="One",
            category_id=ROOT_ID,
            definition=rotation_json.to_data(definition(1)),
        )
        with self.assertRaisesRegex(LibraryError, "empty_rotation"):
            self.prepare("alice", "rotation_save", args)
        source = self.create("alice", "Private", private=True)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.save("admin", blank_source(), source)
        own = self.save("alice", blank_source(), source)
        self.assertTrue(own["private"])

    def test_original_replay_and_protected_source_retirement_do_not_rewrite_blank_rotation(self):
        args = dict(
            identity=str(uuid4()),
            revision="0",
            name="Original",
            category_id=ROOT_ID,
            definition=rotation_json.to_data(definition()),
        )
        prepared, generation = self.prepare("alice", "rotation_save", args)
        request = dict(
            command="rotation_save",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        result = self.request("alice", "execute", **request)
        self.assertEqual(self.request("alice", "execute", **request), result)
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), result)
        access = self.authority.capture(self.actors["alice"])

        def retire(catalog):
            from custom_components.vestahome.rotation_records import remove_source

            remove_source(catalog.records, str(BLANK_SOURCE_ID))

        self.repository._transaction(retire, access=access, write=True, before_commit=access.check)
        stored = self.query("alice", "rotation_get", identity=args["identity"])
        self.assertEqual(stored["definition"], args["definition"])
        self.assertTrue(stored["available"])


class BlankExecutionTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = execution.RotationEndToEndTests.worker
    send = execution.RotationEndToEndTests.send
    api = execution.RotationEndToEndTests.api
    asyncSetUp = execution.RotationEndToEndTests.asyncSetUp
    schedule = execution.RotationEndToEndTests.schedule

    async def test_blank_runs_publish_empty_slots_and_original_reads_never_replay(self):
        host = self.library.connected_rotations
        ticks = [0]
        host.clock = lambda: self.now
        host.runtime.clock = lambda: ticks[0]
        operation = str(uuid4())
        prepared = await self.api(
            "alice",
            "rotation_publish_prepare",
            operation=operation,
            target=BOARD,
            name="blank run",
            definition=rotation_json.to_data(definition()),
        )
        self.assertEqual(self.sends, [])
        await self.api(
            "alice",
            "rotation_publish_execute",
            operation=operation,
            permit=prepared["permit"],
            confirmed=False,
        )
        self.assertEqual(self.sends, [LogicalMessage.blank()])
        ticks[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [LogicalMessage.blank(), LogicalMessage.blank()])
        await self.api("alice", "rotation_publish_original", operation=operation)
        self.assertEqual(len(self.sends), 2)

    async def test_blank_schedule_fires_empty_without_regular_source_or_association(self):
        await self.schedule("alice", rotation_json.to_data(definition()))
        self.assertEqual(self.sends, [])
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [LogicalMessage.blank()])


class BlankMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    payload = merge.MetadataMergeTests.payload
    call = merge.MetadataMergeTests.call
    rotation = merge.MetadataMergeTests.rotation

    def test_rotation_blank_import_needs_no_board_association_and_original_is_read_only(self):
        identity = str(uuid4())
        item = self.rotation(identity, str(BLANK_SOURCE_ID))
        item["definition"] = rotation_json.to_data(definition())
        value = self.payload("rotation", item, identity=identity)
        from custom_components.vestahome.owned_merge_rotations import association

        def existing(catalog, request, kind, source):
            if kind == "board":
                self.fail("Blank must not resolve an ordinary board")
            return association(catalog, request, kind, source)

        with patch(
            "custom_components.vestahome.owned_merge_rotations.association", side_effect=existing
        ):
            result = self.call(value)
        self.assertEqual(result["state"], "committed")
        self.assertEqual(self.call(value), result)
        stored = self.request(
            "alice", "rotation_get", collection=value["collection"], identity=result["canonical"]
        )
        self.assertTrue(stored["available"])
        self.assertEqual(stored["definition"], item["definition"])

    def test_normal_source_cannot_be_canonically_remapped_to_public_blank(self):
        identity = str(uuid4())
        item = self.rotation(identity, str(uuid4()))
        value = self.payload("rotation", item, identity=identity)

        def forged(_catalog, _request, kind, _source):
            return (str(BLANK_SOURCE_ID),) if kind == "board" else None

        with patch(
            "custom_components.vestahome.owned_merge_rotations.association", side_effect=forged
        ):
            result = self.call(value)
        self.assertEqual((result["state"], result["reason"]), ("held", "merge_rotation_source"))
