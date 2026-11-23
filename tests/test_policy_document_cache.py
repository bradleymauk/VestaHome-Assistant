"""Fresh bytes gate immutable decoding reuse; cached data never grants authority."""

import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome import computer_policy
from custom_components.vestahome.computer_policy import MAX_POLICY_BYTES, ComputerPolicyStore
from custom_components.vestahome.connected_role_store import (
    ConnectedRoleStore,
    _copy_document,
    _freeze_document,
)
from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture


class PolicyDocumentCacheTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_authority_reads_reuse_only_immutable_input_with_fresh_source_checks(self):
        first = self.roles.read_authority()
        with (
            patch(
                "custom_components.vestahome.connected_role_store._copy_document",
                side_effect=AssertionError("Authority copied unrelated records"),
            ),
            patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened,
        ):
            self.assertIs(self.roles.read_authority(), first)
            self.assertEqual(self.request("alice", "policy")["role"], "User")
        self.assertEqual(sum(call.args[0] == self.roles.path for call in opened.call_args_list), 3)
        with self.assertRaises(TypeError):
            first["computers"]["alice"]["approved"] = False
        changed = self.roles.read()
        changed["computers"]["alice"]["approved"] = False
        self.roles.path.write_text(json.dumps(changed), encoding="utf-8")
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

    def test_warm_policy_reads_source_and_marker_twice_without_redecoding(self):
        self.request("alice", "policy")
        opened, original = [], Path.open

        def open_file(path, *args, **kwargs):
            if path in (self.roles.path, self.roles.marker):
                opened.append(path)
            return original(path, *args, **kwargs)

        with (
            patch.object(Path, "open", open_file),
            patch.object(
                ComputerPolicyStore, "_decode_document", side_effect=AssertionError("Decoded")
            ),
            patch.object(computer_policy, "_plain", wraps=computer_policy._plain) as plain,
        ):
            self.assertEqual(self.request("alice", "policy")["role"], "User")
        self.assertEqual(opened.count(self.roles.path), 2)
        self.assertEqual(opened.count(self.roles.marker), 2)
        self.assertEqual(plain.call_count, 2 * (2 + len(self.roles.path.parents)))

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

    def test_exact_bytes_not_mtime_or_revision_control_reuse(self):
        before = self.roles.read()
        timestamp = self.roles.path.stat()
        before["computers"]["alice"]["approved"] = False
        self.roles.path.write_text(json.dumps(before), encoding="utf-8")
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
            value = self.roles.read()
            value["groups"][value["computers"]["alice"]["group"]] = "Admin"
            self.roles.path.write_text(json.dumps(value), encoding="utf-8")
            return result

        with (
            patch.object(self.repository, "_query", side_effect=changed),
            self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
        ):
            self.request("alice", "policy")

    def test_whitespace_change_revalidates_once_before_warm_reuse(self):
        self.request("alice", "policy")
        self.roles.path.write_bytes(self.roles.path.read_bytes() + b"\r\n")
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
                value = self.roles.read()
                if mode == "alias":
                    value["aliases"][value["computers"]["bob"]["group"]] = value["computers"][
                        "alice"
                    ]["group"]
                else:
                    value["category_permissions"] = dict(
                        schema_version=1,
                        policy_revision=1,
                        manage_category={
                            key: "allow" for key in ("user", "owner", "admin", "ha_controller")
                        },
                    )
                self.roles.path.write_text(json.dumps(value), encoding="utf-8")
                return result

            with (
                self.subTest(mode=mode),
                patch.object(self.repository, "_query", side_effect=changed),
                self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
            ):
                self.request("alice", "policy", category_permissions=1)

    def test_malformed_or_duplicate_source_cannot_reuse_previous_valid_data(self):
        data = self.roles.path.read_bytes()
        for invalid in (
            b"{",
            b"\xff",
            b'{"revision":1,"revision":1}',
            data.replace(b'"approved":true', b'"approved":true,"approved":false', 1),
        ):
            self.roles.path.write_bytes(data)
            self.roles.read()
            self.roles.path.write_bytes(invalid)
            with (
                patch.object(
                    self.repository.database, "_connect", side_effect=AssertionError("SQL")
                ),
                self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
            ):
                self.request("alice", "policy")
            self.assertIsNone(self.roles._validated_bytes)
            self.assertIsNone(self.roles._validated_document)

    def test_missing_marker_or_restore_hold_denies_warm_cache(self):
        self.roles.read()
        marker = self.roles.marker.read_bytes()
        self.roles.marker.unlink()
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")
        self.assertIsNone(self.roles._validated_document)
        self.roles.marker.write_bytes(marker)
        value = self.roles.read()
        value["restore_pending"] = True
        self.roles.path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "policy")

    def test_file_growth_after_stat_is_bounded_and_denied(self):
        self.roles.read()
        original, reads = Path.open, []

        class Growing(io.BytesIO):
            def read(self, size=-1):
                reads.append(size)
                return super().read(size)

        def open_file(path, *args, **kwargs):
            if path == self.roles.path:
                return Growing(b"x" * (MAX_POLICY_BYTES + 1))
            return original(path, *args, **kwargs)

        with (
            patch.object(Path, "open", open_file),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            self.request("alice", "policy")
        self.assertEqual(reads, [MAX_POLICY_BYTES + 1])
        self.assertIsNone(self.roles._validated_document)

    def test_role_update_rewarms_from_new_source_and_new_store_starts_empty(self):
        value = self.roles.read()
        self.roles.change(
            value["revision"],
            lambda row: row["groups"].update({row["computers"]["alice"]["group"]: "Admin"}),
            lambda: None,
        )
        self.assertEqual(self.request("alice", "policy")["role"], "Admin")
        self.assertEqual(self.roles._validated_bytes, self.roles.path.read_bytes())
        fresh = ConnectedRoleStore(self.roles.path)
        self.assertIsNone(fresh._validated_document)
        self.assertEqual(fresh.read(), self.roles.read())
