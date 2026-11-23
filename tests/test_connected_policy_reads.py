"""Fresh policy capture removes duplicate I/O, never the closing authority proof."""

import unittest
from unittest.mock import patch

from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture


class ConnectedPolicyReadTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_policy_reads_capture_and_close_without_an_adjacent_duplicate_capture(self):
        for actor in ("alice", "admin", "controller"):
            with (
                self.subTest(actor=actor),
                patch.object(
                    self.roles, "read_authority", wraps=self.roles.read_authority
                ) as reads,
            ):
                access = self.authority.capture(self.actors[actor])
                expected = self.repository.query(
                    access, {"op": "policy", "category_permissions": 1}
                )
                self.assertEqual(reads.call_count, 3)
                reads.reset_mock()
                actual = self.request(actor, "policy", category_permissions=1)
                self.assertEqual(actual, expected)
                self.assertEqual(reads.call_count, 2)

    def test_a_later_request_captures_the_current_role_instead_of_reusing_a_proof(self):
        first = self.request("alice", "policy")
        group = self.roles.read()["computers"]["alice"]["group"]
        self.roles.change(
            int(first["policy_revision"]),
            lambda value: value["groups"].update({group: "Admin"}),
            lambda: None,
        )
        second = self.request("alice", "policy")
        self.assertEqual(second["role"], "Admin")
        self.assertNotEqual(second["policy_revision"], first["policy_revision"])

    def test_revocation_or_role_change_during_sql_is_rejected_by_the_closing_check(self):
        for revoked in (False, True):
            with self.subTest(revoked=revoked):
                original = self.repository._query

                def changed(catalog, access, request, _original=original, _revoked=revoked):
                    result = _original(catalog, access, request)

                    def mutate(value):
                        computer = value["computers"]["alice"]
                        if _revoked:
                            computer["approved"] = False
                        else:
                            value["groups"][computer["group"]] = "Owner"

                    self.roles.change(access.revision, mutate, lambda: None)
                    return result

                with patch.object(self.repository, "_query", side_effect=changed):
                    code = "connected_unauthorized" if revoked else "connected_policy_changed"
                    with self.assertRaisesRegex(LibraryError, code):
                        self.request("alice", "policy")

    def test_corrupt_policy_during_sql_is_not_hidden_by_the_validated_snapshot(self):
        original = self.repository._query

        def corrupt(catalog, access, request):
            result = original(catalog, access, request)
            self.roles.path.write_text('{"revision":1,"revision":1}', encoding="utf-8")
            return result

        with patch.object(self.repository, "_query", side_effect=corrupt):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request("alice", "policy")

    def test_denied_initial_capture_never_opens_sql(self):
        value = self.roles.read()
        self.roles.change(
            value["revision"],
            lambda row: row["computers"]["alice"].update(approved=False),
            lambda: None,
        )
        with patch.object(self.repository.database, "_connect", side_effect=AssertionError("SQL")):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request("alice", "policy")

    def test_retained_context_still_requires_a_fresh_pre_transaction_check(self):
        access = self.authority.capture(self.actors["alice"])
        self.roles.change(
            access.revision,
            lambda value: value["computers"]["alice"].update(approved=False),
            lambda: None,
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.repository.query(access, {"op": "policy"})

    def test_fresh_policy_path_cannot_be_used_for_content_or_writes(self):
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.repository.current_policy(self.authority, self.actors["alice"], {"op": "get"})
