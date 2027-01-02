"""Lifecycle-only SQL updates retain strict payloads, indexes and original receipts."""

import json
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

from custom_components.vestahome import rotation_records
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from tests import role_fixture
from tools.delete_latency_probe import Fixture

STAMP = "2026-11-22T00:00:00Z"


class RotationLifecycleUpdateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture(32)
        self.addCleanup(self.fixture.close)

    def request(self, command, count=2):
        fixture = self.fixture
        policy = fixture.request("policy")
        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            targets = [
                dict(identity=identity, revision=str(revision))
                for identity, revision in connection.execute(
                    "SELECT id,revision FROM rotations ORDER BY id LIMIT ?", (count,)
                )
            ]
        return dict(
            command=command,
            arguments=dict(targets=targets),
            generation=policy["generation"],
            collection=policy["collection"],
        )

    @staticmethod
    def table_rows(connection):
        return tuple(
            tuple(connection.execute("SELECT * FROM " + name + " ORDER BY 1,2"))
            for name in (
                "rotations",
                "rotation_definitions",
                "rotation_sources",
                "rotation_tag_keys",
            )
        )

    def test_lifecycle_records_match_full_writer_oracle_without_touching_unchanged_indexes(self):
        with closing(self.fixture.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = ConnectedRecords(connection, 0)
            identity = connection.execute(
                "SELECT id FROM rotations ORDER BY id LIMIT 1"
            ).fetchone()[0]
            previous = replace(
                rotation_records.read(records, identity), tags=HashtagSet(["Keep", "Straße"])
            )
            creator, lineage = connection.execute(
                "SELECT creator,lineage FROM rotations WHERE id=?", (identity,)
            ).fetchone()
            rotation_records.write(records, previous, creator=creator, lineage=lineage)
            for deleted, name in ((True, previous.name), (False, previous.name + " (restored 1)")):
                value = replace(
                    previous,
                    revision=previous.revision + 1,
                    name=name,
                    deleted=deleted,
                    deleted_utc=STAMP if deleted else None,
                )
                connection.execute("SAVEPOINT oracle")
                rotation_records.write(records, value, creator=creator, lineage=lineage)
                expected = self.table_rows(connection)
                connection.execute("ROLLBACK TO oracle")
                connection.execute("RELEASE oracle")
                with patch.object(
                    rotation_records,
                    "write",
                    side_effect=AssertionError("Lifecycle must not rebuild indexes"),
                ):
                    metadata = rotation_records.read_metadata(records, identity, product="Flagship")
                    self.assertEqual(metadata.wire_size(), len(previous.to_json()))
                    rotation_records.write_metadata(
                        records,
                        metadata,
                        replace(
                            metadata,
                            revision=value.revision,
                            name=name,
                            deleted=deleted,
                            deleted_utc=value.deleted_utc,
                        ),
                    )
                self.assertEqual(self.table_rows(connection), expected)
                previous = value
            connection.execute("ROLLBACK")

    def test_retag_keeps_occurrences_and_only_writes_changed_tags(self):
        with closing(self.fixture.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = ConnectedRecords(connection, 0)
            identity = connection.execute(
                "SELECT id FROM rotations ORDER BY id LIMIT 1"
            ).fetchone()[0]
            previous = rotation_records.read_metadata(records, identity, product="Flagship")
            initial_tags = HashtagSet(["Drop", "Keep", "Work"])
            initial = replace(previous, tags=initial_tags, revision=previous.revision + 1)
            rotation_records.write_metadata(records, previous, initial)
            captured = []
            connection.set_trace_callback(captured.append)
            final = replace(
                initial, tags=HashtagSet(["Add", "Keep", "WORK"]), revision=initial.revision + 1
            )
            rotation_records.write_metadata(records, initial, final)
            writes = [sql for sql in captured if sql.startswith(("DELETE", "UPDATE", "INSERT"))]
            self.assertEqual(
                [sql.split()[0] for sql in writes if "rotation_tag_keys" in sql],
                ["DELETE", "UPDATE", "INSERT"],
            )
            self.assertFalse(any("rotation_sources" in sql for sql in writes))
            self.assertEqual(
                rotation_records.read_metadata(records, identity, product="Flagship"), final
            )
            self.assertEqual(rotation_records.read(records, identity).tags, final.tags)
            connection.rollback()

    def test_wire_delete_restore_preserve_definition_tags_ownership_and_exact_original(self):
        before = self.request("rotation_delete_selected")
        identities = [row["identity"] for row in before["arguments"]["targets"]]
        originals = [
            self.fixture.request(
                "rotation_get", identity=identity, collection=self.fixture.collection
            )
            for identity in identities
        ]
        for command in ("rotation_delete_selected", "rotation_restore_selected"):
            request = self.request(command)
            prepared = self.fixture.request("prepare", **request)
            result = self.fixture.execute(prepared, request)
            self.assertEqual(result["affected"], 2)
            self.assertEqual(result["references"], [])
            self.assertEqual(len(result["delta"]["rotations"]), 2)
            self.assertEqual(
                self.fixture.request("reconcile", token=prepared["token"]),
                {key: value for key, value in result.items() if key != "delta"},
            )
            for identity, prior in zip(identities, originals, strict=True):
                current = self.fixture.request(
                    "rotation_get", identity=identity, collection=self.fixture.collection
                )
                for field in (
                    "definition",
                    "tags",
                    "private",
                    "ownership",
                    "category_id",
                    "created_utc",
                    "name",
                ):
                    self.assertEqual(current[field], prior[field])
        self.fixture.repository.validate_startup()

    def test_restore_collision_renames_only_metadata_and_preserves_sources(self):
        request = self.request("rotation_delete_selected", 1)
        identity = request["arguments"]["targets"][0]["identity"]
        self.fixture.execute(self.fixture.request("prepare", **request), request)
        with closing(self.fixture.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = ConnectedRecords(connection, 0)
            previous = rotation_records.read(records, identity)
            clone = replace(
                previous,
                id="00000000-0000-0000-0000-000000999999",
                revision=1,
                deleted=False,
                deleted_utc=None,
            )
            rotation_records.write(records, clone, creator="probe", lineage=clone.id)
            connection.execute("COMMIT")
        request = self.request("rotation_restore_selected", 1)
        self.fixture.execute(self.fixture.request("prepare", **request), request)
        current = self.fixture.request(
            "rotation_get", identity=identity, collection=self.fixture.collection
        )
        self.assertEqual(current["name"], previous.name + " (restored 1)")
        self.assertEqual(current["definition"], json.loads(previous.to_json())["definition"])
        self.fixture.repository.validate_startup()

    def test_corrupt_sources_or_tags_fail_before_committing_metadata_or_receipt(self):
        for mode in (
            "missing_source",
            "extra_source",
            "wrong_source",
            "bad_tag_slot",
            "wrong_tag",
            "name_key",
        ):
            with self.subTest(mode=mode):
                fixture = Fixture(32)
                try:
                    self.fixture = fixture
                    request = self.request("rotation_delete_selected", 1)
                    identity = request["arguments"]["targets"][0]["identity"]
                    with closing(
                        fixture.repository.database._connect(readonly=False)
                    ) as connection:
                        records = ConnectedRecords(connection, 0)
                        value = replace(
                            rotation_records.read(records, identity), tags=HashtagSet(["Keep"])
                        )
                        rotation_records.write(records, value, creator="probe", lineage=identity)
                    prepared = fixture.request("prepare", **request)
                    with closing(
                        fixture.repository.database._connect(readonly=False)
                    ) as connection:
                        if mode == "missing_source":
                            connection.execute(
                                "DELETE FROM rotation_sources WHERE rotation_id=?", (identity,)
                            )
                        elif mode == "extra_source":
                            connection.execute(
                                "INSERT INTO rotation_sources VALUES(?,?,?)",
                                (identity, "00000000-0000-0000-0000-000000777777", fixture.ids[0]),
                            )
                        elif mode == "wrong_source":
                            connection.execute(
                                "UPDATE rotation_sources SET source_id=? WHERE rotation_id=?",
                                (fixture.ids[0], identity),
                            )
                        elif mode == "bad_tag_slot":
                            connection.execute("PRAGMA ignore_check_constraints=ON")
                            connection.execute(
                                "UPDATE rotation_tag_keys SET slot=5 WHERE rotation_id=?",
                                (identity,),
                            )
                        elif mode == "wrong_tag":
                            connection.execute(
                                "UPDATE rotation_tag_keys SET display=? WHERE rotation_id=?",
                                ("Wrong", identity),
                            )
                        else:
                            connection.execute(
                                "UPDATE rotations SET name_key=? WHERE id=?", (b"wrong", identity)
                            )
                    before = fixture.repository.database._path.read_bytes()
                    with self.assertRaises(LibraryStorageError):
                        fixture.execute(prepared, request)
                    self.assertEqual(fixture.repository.database._path.read_bytes(), before)
                    self.assertIsNone(fixture.request("reconcile", token=prepared["token"]))
                finally:
                    fixture.close()

    def test_duplicate_root_or_nested_stored_payload_fields_are_not_skipped(self):
        for nested in (False, True):
            with self.subTest(nested=nested):
                fixture = Fixture(32)
                try:
                    self.fixture = fixture
                    request = self.request("rotation_delete_selected", 1)
                    prepared = fixture.request("prepare", **request)
                    identity = request["arguments"]["targets"][0]["identity"]
                    with closing(
                        fixture.repository.database._connect(readonly=False)
                    ) as connection:
                        payload = connection.execute(
                            "SELECT payload FROM rotation_definitions WHERE rotation_id=?",
                            (identity,),
                        ).fetchone()[0]
                        payload = (
                            payload.replace('"board":', '"board":null,"board":', 1)
                            if nested
                            else payload.replace('"version":1,', '"version":1,"version":1,', 1)
                        )
                        connection.execute(
                            "UPDATE rotation_definitions SET payload=? WHERE rotation_id=?",
                            (payload, identity),
                        )
                    before = fixture.repository.database._path.read_bytes()
                    with self.assertRaises(LibraryStorageError):
                        fixture.execute(prepared, request)
                    self.assertEqual(fixture.repository.database._path.read_bytes(), before)
                finally:
                    fixture.close()

    def test_failure_after_first_target_and_precommit_roll_back_exact_original(self):
        for mode in ("second_target", "precommit"):
            request = self.request("rotation_delete_selected")
            prepared = self.fixture.request("prepare", **request)
            before = self.fixture.repository.database._path.read_bytes()
            original = rotation_records.write_metadata
            calls = 0

            def fail_second(*args, _original=original):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("Synthetic lifecycle failure")
                return _original(*args)

            fault = (
                patch.object(rotation_records, "write_metadata", fail_second)
                if mode == "second_target"
                else patch.object(
                    self.fixture.repository,
                    "_before_commit",
                    side_effect=OSError("Synthetic precommit failure"),
                )
            )
            with fault, self.assertRaises(LibraryStorageError):
                self.fixture.execute(prepared, request)
            self.assertEqual(self.fixture.repository.database._path.read_bytes(), before)
            self.assertIsNone(self.fixture.request("reconcile", token=prepared["token"]))
            self.fixture.repository.validate_startup()

    def test_committed_lost_reply_recovers_original_without_another_mutation(self):
        request = self.request("rotation_delete_selected")
        prepared = self.fixture.request("prepare", **request)
        with (
            patch.object(
                self.fixture.repository,
                "_after_commit",
                side_effect=OSError("Synthetic lost reply"),
            ),
            self.assertRaises(LibraryStorageError),
        ):
            self.fixture.execute(prepared, request)
        original = self.fixture.request("reconcile", token=prepared["token"])
        self.assertEqual(original["affected"], 2)
        with patch.object(
            rotation_records,
            "write_metadata",
            side_effect=AssertionError("Original replay must not mutate"),
        ):
            replay = self.fixture.execute(prepared, request)
        self.assertEqual({key: replay[key] for key in original}, original)
        self.fixture.repository.validate_startup()

    def test_changed_authority_after_prepare_cannot_use_lifecycle_update(self):
        request = self.request("rotation_delete_selected")
        prepared = self.fixture.request("prepare", **request)
        value = self.fixture.roles.read()
        role_fixture.set_approval(
            self.fixture.roles, value["revision"], "probe", False, before_commit=lambda: None
        )
        with (
            patch.object(
                rotation_records,
                "write_metadata",
                side_effect=AssertionError("Revoked target must not mutate"),
            ),
            self.assertRaises(LibraryError),
        ):
            self.fixture.execute(prepared, request)

    def test_lifecycle_payload_bound_rejects_before_any_update(self):
        with closing(self.fixture.repository.database._connect(readonly=False)) as connection:
            records = ConnectedRecords(connection, 0)
            identity = connection.execute(
                "SELECT id FROM rotations ORDER BY id LIMIT 1"
            ).fetchone()[0]
            previous = rotation_records.read_metadata(records, identity, product="Flagship")
            value = replace(
                previous, revision=previous.revision + 1, deleted=True, deleted_utc=STAMP
            )
            expected = replace(
                rotation_records.read(records, identity),
                revision=value.revision,
                deleted=True,
                deleted_utc=STAMP,
            )
            self.assertEqual(value.wire_size(), len(expected.to_json()))
            before = self.table_rows(connection)
            with self.assertRaisesRegex(LibraryError, "rotation_too_large"):
                rotation_records.write_metadata(
                    records, previous, value, limit=len(expected.to_json()) - 1
                )
            self.assertEqual(self.table_rows(connection), before)
