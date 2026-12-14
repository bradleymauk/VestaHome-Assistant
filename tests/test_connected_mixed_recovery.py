"""Run the installed mixed recovery transaction on a disposable schema-17 Library."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_mixed_recovery import dispatch
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.template_store import TemplateStore
from tests.test_connected_library import ROOT, ConnectedLibraryFixture, live


class ConnectedMixedRecoveryTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.templates = TemplateStore(self.directory / "templates.sqlite3")
        state = self.templates.initialize()
        self.templates.mutate("hide", str(uuid4()), state["store_id"], 0, ["warm-welcome"])

    def deleted_board(self, product):
        options = {"product": product} if product == "Note" else {}
        message = NoteMessage.blank().to_data() if options else self.message

        def edit(command, arguments):
            values = dict(
                command=command, arguments=arguments, generation=self.generation(), **options
            )
            prepared = self.request("controller", "prepare", **values)
            return self.request(
                "controller", "execute", **values, token=prepared["token"], confirmed=True
            )

        created = edit(
            "create", {"name": product, "category_id": SAVED_CATEGORY_ID, "message": message}
        )
        identity, revision = created["references"][0]
        edit("delete", {"identity": identity, "revision": revision})
        return identity

    def mixed(self, phase, arguments, token=None, *, actor="controller", commit=live):
        request = {"op": "mixed_" + phase, "arguments": arguments}
        if token is not None:
            request["token"] = token
        return json.loads(
            dispatch(
                self.repository, self.templates, self.authority, self.actors[actor], request, commit
            )
        )

    def arguments(self, product, board, *, command="restore"):
        state = self.templates.snapshot()
        return {
            "command": command,
            "product": product,
            "board_ids": [board],
            "generation": self.generation(),
            "store_id": state["store_id"],
            "template_generation": state["generation"],
            "template_ids": ["warm-welcome"],
            "confirm": command == "purge",
        }

    def test_each_product_binds_original_and_recovers_without_the_template_file(self):
        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                board = self.deleted_board(product)
                command = "purge" if product == "Note" else "restore"
                arguments = self.arguments(product, board, command=command)
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.mixed("prepare", arguments, actor="admin")
                token = self.mixed("prepare", arguments)
                self.assertEqual(self.mixed("reconcile", arguments, token), {"status": "pending"})
                with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                    self.mixed(
                        "reconcile",
                        arguments | {"product": "Note" if product == "Flagship" else "Flagship"},
                        token,
                    )
                with patch.object(
                    self.repository, "_after_commit", side_effect=RuntimeError("lost reply")
                ):
                    with self.assertRaisesRegex(RuntimeError, "lost reply"):
                        self.mixed("execute", arguments, token)
                state = self.templates.snapshot()
                retained = self.templates.path.with_suffix(".held")
                self.templates.path.rename(retained)
                try:
                    result = self.mixed("reconcile", arguments, token)
                    self.assertEqual(
                        result,
                        {
                            "status": "committed",
                            "generation": str(int(arguments["generation"]) + 1),
                            "references": [],
                            "affected": "2",
                        },
                    )
                    self.assertEqual(self.mixed("execute", arguments, token), result)
                    self.assertFalse(self.templates.path.exists())
                finally:
                    retained.rename(self.templates.path)
                if command == "restore":
                    self.templates.mutate(
                        "hide",
                        str(uuid4()),
                        state["store_id"],
                        int(state["generation"]),
                        ["warm-welcome"],
                    )

    def test_precommit_retirement_rolls_back_both_stores_and_leaves_original_pending(self):
        from custom_components.vestahome.gateway_approvals import ApprovalError

        arguments = self.arguments("Flagship", self.deleted_board("Flagship"))
        token = self.mixed("prepare", arguments)
        before = self.repository.database._path.read_bytes(), self.templates.path.read_bytes()

        def retired():
            raise ApprovalError()

        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.mixed("execute", arguments, token, commit=retired)
        self.assertEqual(
            before, (self.repository.database._path.read_bytes(), self.templates.path.read_bytes())
        )
        self.assertEqual(self.mixed("reconcile", arguments, token), {"status": "pending"})
        self.assertEqual(self.mixed("execute", arguments, token)["status"], "committed")

    def test_malformed_or_oversized_board_selections_never_reserve_mixed_originals(self):
        for product in ("Flagship", "Note"):
            board = self.deleted_board(product)
            arguments = self.arguments(product, board)
            before = self.repository.database._path.read_bytes(), self.templates.path.read_bytes()
            for invalid in (board, [], [board, board], [str(uuid4()) for _ in range(64)]):
                with self.subTest(product=product, selection=invalid):
                    with self.assertRaisesRegex(LibraryError, "invalid_mixed_recovery"):
                        self.mixed("prepare", arguments | {"board_ids": invalid})
                    self.assertEqual(
                        before,
                        (
                            self.repository.database._path.read_bytes(),
                            self.templates.path.read_bytes(),
                        ),
                    )

    def test_process_exit_before_and_after_commit_keeps_both_stores_and_exact_original(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-connected-mixed-") as directory:
            root = Path(directory)
            self.repository = self.create_repository(root / "library.sqlite3", self.text)
            self.repository.validate_startup()
            roles = self.roles.read()
            from custom_components.vestahome.connected_library_authority import ConnectedAuthority
            from custom_components.vestahome.connected_role_store import ConnectedRoleStore

            self.roles = ConnectedRoleStore(root / "roles.sqlite3")
            self.roles.change(
                0,
                lambda value: value.update(groups=roles["groups"], computers=roles["computers"]),
                live,
            )
            self.authority = ConnectedAuthority(self.roles)
            self.templates.path.replace(root / "templates.sqlite3")
            self.templates = TemplateStore(root / "templates.sqlite3")
            arguments = self.arguments("Note", self.deleted_board("Note"))
            token = self.mixed("prepare", arguments)
            before_templates = self.templates.snapshot()
            for phase in ("before", "after"):
                with self.subTest(phase=phase):
                    process = subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            str(ROOT / "tools/mixed_recovery_crash_child.py"),
                            phase,
                            str(root),
                        ],
                        input=json.dumps(
                            {"op": "mixed_execute", "arguments": arguments, "token": token}
                        ),
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=12,
                    )
                    self.assertEqual(process.returncode, 73, process.stderr)
                    self.repository.validate_startup()
                    result = self.mixed("reconcile", arguments, token)
                    templates = self.templates.snapshot()
                    if phase == "before":
                        self.assertEqual(result, {"status": "pending"})
                        self.assertEqual(templates, before_templates)
                    else:
                        self.assertEqual((result["status"], result["affected"]), ("committed", "2"))
                        self.assertEqual(templates["generation"], "2")
                        self.assertEqual(self.mixed("execute", arguments, token), result)
