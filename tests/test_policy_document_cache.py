"""Fresh SQLite snapshots gate immutable decoding reuse and authority."""

import json
import os
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome import connected_role_rows
from custom_components.vestahome.connected_role_store import (
    ConnectedRoleStore,
    _copy_document,
    _freeze_document,
)
from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture


class PolicyDocumentCacheTests(ConnectedLibraryFixture, unittest.TestCase):
    def execute_role_sql(self, sql, parameters=()):
        with closing(sqlite3.connect(self.roles.path, autocommit=True)) as connection:
            connection.execute(sql, parameters)

    def test_authority_reads_reuse_only_immutable_input_with_fresh_source_checks(self):
        first = self.roles.read_authority()
        with (
            patch(
                "custom_components.vestahome.connected_role_store._copy_document",
                side_effect=AssertionError("Authority copied unrelated records"),
            ),
            patch.object(
                connected_role_rows, "_check_path", wraps=connected_role_rows._check_path
            ) as admitted,
        ):
            self.assertIs(self.roles.read_authority(), first)
            self.assertEqual(self.request("alice", "policy")["role"], "User")
        self.assertEqual(admitted.call_count, 3)
        with self.assertRaises(TypeError):
            first["computers"]["alice"]["approved"] = False
        self.execute_role_sql("UPDATE role_computers SET approved=0 WHERE id='alice'")
        self.assertIsNot(self.roles.read_authority(), first)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")

    def test_nested_json_arrays_round_trip_without_exposing_mutable_cache_data(self):
        value = {"nested": [{"flag": True}, None, 2, "text"]}
        frozen = _freeze_document(value)
        copied = _copy_document(frozen)
        self.assertEqual(copied, value)
        copied["nested"][0]["flag"] = False
        self.assertTrue(_copy_document(frozen)["nested"][0]["flag"])
        with self.assertRaises(TypeError):
            frozen["nested"][0]["flag"] = False

    def test_warm_policy_verifies_source_twice_without_redecoding(self):
        self.request("alice", "policy")
        with (
            patch.object(ConnectedRoleStore, "validate", side_effect=AssertionError("Decoded")),
            patch.object(
                connected_role_rows, "_check_path", wraps=connected_role_rows._check_path
            ) as admitted,
        ):
            self.assertEqual(self.request("alice", "policy")["role"], "User")
        self.assertEqual(admitted.call_count, 2)

    def test_returned_documents_are_independent_and_cache_is_deeply_immutable(self):
        original = self.roles.read()
        changed = self.roles.read()
        group = changed["computers"]["alice"]["group"]
        changed["groups"][group] = "Owner"
        changed["computers"]["alice"]["approved"] = False
        self.assertEqual(self.roles.read(), original)
        with self.assertRaises(TypeError):
            self.roles._validated_document["computers"]["alice"]["approved"] = False
        self.assertEqual(self.request("alice", "policy")["role"], "User")

    def test_exact_rows_not_mtime_or_revision_control_reuse(self):
        self.roles.read()
        timestamp = self.roles.path.stat()
        self.execute_role_sql("UPDATE role_computers SET approved=0 WHERE id='alice'")
        os.utime(self.roles.path, ns=(timestamp.st_atime_ns, timestamp.st_mtime_ns))
        with (
            patch.object(self.repository.database, "_connect", side_effect=AssertionError("SQL")),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            self.request("alice", "policy")

    def test_same_revision_role_change_during_query_fails_final_verification(self):
        original = self.repository._query

        def changed(catalog, access, request):
            result = original(catalog, access, request)
            self.execute_role_sql(
                "UPDATE role_groups SET role='Admin' WHERE id="
                "(SELECT group_id FROM role_computers WHERE id='alice')"
            )
            return result

        with (
            patch.object(self.repository, "_query", side_effect=changed),
            self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
        ):
            self.request("alice", "policy")

    def test_same_revision_display_change_revalidates_once_before_warm_reuse(self):
        self.request("alice", "policy")
        self.execute_role_sql(
            "INSERT INTO role_options VALUES('client_labels', ?)", ('{"alice":"Desktop"}',)
        )
        original, calls = ConnectedRoleStore.validate, []

        def validate(value):
            calls.append(1)
            return original(value)

        with patch.object(ConnectedRoleStore, "validate", staticmethod(validate)):
            self.assertEqual(self.request("alice", "policy")["role"], "User")
            self.assertEqual(self.request("alice", "policy")["role"], "User")
        self.assertEqual(len(calls), 1)

    def test_same_revision_alias_or_category_grant_change_fails_final_verification(self):
        baseline = self.roles.path.read_bytes()
        query = self.repository._query
        for mode in ("alias", "category"):
            self.roles.path.write_bytes(baseline)
            self.roles.read()

            def changed(catalog, access, request, mode=mode):
                result = query(catalog, access, request)
                if mode == "alias":
                    self.execute_role_sql(
                        "INSERT INTO role_aliases SELECT forward.group_id,canonical.group_id "
                        "FROM role_computers forward,role_computers canonical "
                        "WHERE forward.id='bob' AND canonical.id='alice'"
                    )
                else:
                    policy = dict(
                        schema_version=1,
                        policy_revision=1,
                        manage_category={
                            key: "allow" for key in ("user", "owner", "admin", "ha_controller")
                        },
                    )
                    self.execute_role_sql(
                        "INSERT INTO role_options VALUES('category_permissions',?)",
                        (json.dumps(policy, sort_keys=True, separators=(",", ":")),),
                    )
                return result

            with (
                self.subTest(mode=mode),
                patch.object(self.repository, "_query", side_effect=changed),
                self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
            ):
                self.request("alice", "policy", category_permissions=1)

    def test_malformed_rows_and_foreign_schema_cannot_reuse_cached_authority(self):
        data = self.roles.path.read_bytes()
        for sql in (
            "PRAGMA user_version=999",
            "CREATE TABLE extra (id INTEGER PRIMARY KEY)",
            "INSERT INTO role_options VALUES('client_labels','{')",
            """INSERT INTO role_options VALUES('client_labels','{"alice":"A","alice":"B"}')""",
            "UPDATE role_computers SET group_id='absent' WHERE id='alice'",
        ):
            self.roles.path.write_bytes(data)
            self.roles.read()
            self.execute_role_sql(sql)
            with (
                patch.object(
                    self.repository.database, "_connect", side_effect=AssertionError("SQL")
                ),
                self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
            ):
                self.request("alice", "policy")
            self.assertIsNone(self.roles._validated_rows)
            self.assertIsNone(self.roles._validated_document)

    def test_missing_marker_or_restore_hold_denies_warm_cache(self):
        self.roles.read()
        marker = self.roles.marker.read_bytes()
        self.roles.marker.unlink()
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")
        self.assertIsNone(self.roles._validated_document)
        self.roles.marker.write_bytes(marker)
        self.execute_role_sql("UPDATE role_state SET restore_pending=1")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")

    def test_overlong_option_is_denied_even_with_a_valid_header(self):
        self.roles.read()
        self.execute_role_sql(
            "INSERT INTO role_options VALUES('client_labels',?)",
            ("x" * (connected_role_rows.MAX_POLICY_BYTES + 4097),),
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")
        self.assertIsNone(self.roles._validated_document)

    def test_role_update_rewarms_from_new_source_and_new_store_starts_empty(self):
        value = self.roles.read()
        self.roles.change(
            value["revision"],
            lambda row: row["groups"].update({row["computers"]["alice"]["group"]: "Admin"}),
            lambda: None,
        )
        self.assertEqual(self.request("alice", "policy")["role"], "Admin")
        self.assertIsNotNone(self.roles._validated_rows)
        fresh = ConnectedRoleStore(self.roles.path)
        self.assertIsNone(fresh._validated_document)
        self.assertEqual(fresh.read(), self.roles.read())
