"""Private bindings/keys in disposable stores; no production credentials or devices."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.domain.board_provisioning import BoardProvisioning
from custom_components.vestahome.domain.shared_board_configuration import project
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from tests.test_shared_settings import BOARD, CONTEXT, Permit, profile_state


class ProvisioningTests(unittest.TestCase):
    def test_explicit_projection_respects_finish_bit_and_removal_without_old_key_fallback(self):
        settings = profile_state()
        state = BoardProvisioning.empty(settings.context).bind(
            BOARD, "native-a", frozenset({"native-a"})
        )
        self.assertIsNone(project(settings, state, "native-a").api_key)
        state, _ = state.receive(
            str(uuid4()), "computer-a", BOARD, "local_api_key", "1", "synthetic-key"
        )
        projected = project(settings, state, "native-a")
        self.assertEqual(
            (projected.appearance, projected.special_bit, projected.api_key),
            ("Black", "Heart", "synthetic-key"),
        )
        document = settings.document()
        document["boards"][0].update(appearance="White", special_bit="Degree")
        changed = type(settings)(json.dumps(document).encode())
        projected = project(changed, state, "native-a")
        self.assertEqual((projected.appearance, projected.special_bit), ("White", "Degree"))
        state, _ = state.receive(str(uuid4()), "computer-a", BOARD, "local_api_key", "2", None)
        self.assertIsNone(project(settings, state, "native-a").api_key)
        self.assertNotIn("synthetic-key", repr(projected))
        with self.assertRaises(SharedSettingsError):
            project(settings, state, "unbound-native")
        with self.assertRaises(SharedSettingsError):
            project(
                settings, BoardProvisioning.empty(("foreign", *settings.context[1:])), "native-a"
            )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="vestahome-board-provisioning-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = BoardProvisioningStore(self.root / "private", CONTEXT)
        self.store.initialize(Permit())
        self.store.bind(BOARD, "native-a", frozenset({"native-a"}), Permit())

    def test_restart_rotation_removal_and_exact_replay_preserve_latest(self):
        operation = str(uuid4())
        first = self.store.receive(
            operation, "computer-a", BOARD, "local_api_key", "1", "synthetic-key", Permit()
        )
        self.store.receive(
            str(uuid4()),
            "computer-a",
            BOARD,
            "local_api_key",
            "5",
            "rotated-synthetic-key",
            Permit(),
        )
        self.assertEqual(
            self.store.receive(
                operation, "computer-a", BOARD, "local_api_key", "1", "synthetic-key", Permit()
            ),
            first,
        )
        restarted = BoardProvisioningStore(self.store.directory, CONTEXT)
        self.assertEqual(
            restarted.read().resolve("native-a", "local_api_key"), "rotated-synthetic-key"
        )
        self.assertEqual(restarted.lookup(operation, "computer-a"), first)
        self.store.receive(str(uuid4()), "computer-a", BOARD, "local_api_key", "6", None, Permit())
        self.assertIsNone(restarted.read().resolve("native-a", "local_api_key"))
        self.assertEqual(restarted.lookup(operation, "computer-a"), first)

    def test_changed_operation_actor_stale_revision_and_revoked_commit_never_change_state(self):
        operation = str(uuid4())
        self.store.receive(
            operation, "computer-a", BOARD, "enablement_token", "1", "synthetic-token", Permit()
        )
        before = self.store.read()
        for owner, rev, value in (
            ("computer-b", "1", "synthetic-token"),
            ("computer-a", "2", "synthetic-token"),
            ("computer-a", "1", "changed-token"),
        ):
            with self.assertRaises(SharedSettingsError):
                self.store.receive(
                    operation, owner, BOARD, "enablement_token", rev, value, Permit()
                )
        with self.assertRaises(SharedSettingsError):
            self.store.lookup(operation, "computer-b")
        denied = Permit()
        denied.retire()
        unknown = str(uuid4())
        with self.assertRaises(SharedSettingsError):
            self.store.receive(
                unknown, "computer-a", BOARD, "enablement_token", "2", "new-token", denied
            )
        self.assertIsNone(self.store.lookup(unknown, "computer-a"))
        self.assertEqual(self.store.read(), before)
        with self.assertRaises(SharedSettingsError):
            self.store.receive(
                str(uuid4()),
                "computer-a",
                BOARD,
                "enablement_token",
                "1",
                "different-token",
                Permit(),
            )

    def test_bindings_are_explicit_immutable_and_native_targets_are_not_reused(self):
        before = self.store.read()
        self.store.bind(BOARD, "native-a", frozenset(), Permit())
        for board, native, available in (
            (BOARD, "native-b", {"native-b"}),
            (str(uuid4()), "native-a", {"native-a"}),
            (str(uuid4()), "unknown", set()),
        ):
            with self.assertRaises(SharedSettingsError):
                self.store.bind(board, native, frozenset(available), Permit())
        self.assertEqual(self.store.read(), before)
        detached = before.bindings
        detached.clear()
        self.assertEqual(self.store.read().bindings, {BOARD: "native-a"})

    def test_private_state_and_recovery_metadata_never_expose_values_or_fingerprints_in_repr(self):
        self.store.receive(
            str(uuid4()),
            "computer-a",
            BOARD,
            "local_api_key",
            "1",
            "synthetic-private-key",
            Permit(),
        )
        state = self.store.read()
        self.assertNotIn("synthetic-private-key", repr(state))
        metadata = state.recovery_metadata()
        self.assertNotIn(b"synthetic-private-key", metadata)
        self.assertNotIn(b"fingerprint", metadata)
        self.assertNotIn(b"native-a", metadata)
        self.assertNotIn(b"bindings", metadata)
        self.assertEqual(BoardProvisioning(state.private_bytes()), state)

    def test_missing_partial_foreign_and_tampered_state_is_never_initialized_or_repaired(self):
        absent = BoardProvisioningStore(self.root / "absent", CONTEXT)
        with self.assertRaises(SharedSettingsError):
            absent.read()
        self.assertFalse(absent.directory.exists())
        with self.assertRaises(SharedSettingsError):
            self.store.initialize(Permit())
        foreign = BoardProvisioningStore(self.store.directory, ("foreign", *CONTEXT[1:]))
        with self.assertRaises(SharedSettingsError):
            foreign.read()
        self.store.receive(
            str(uuid4()), "computer-a", BOARD, "local_api_key", "1", "synthetic-value", Permit()
        )
        document = self.store.read().document()
        document["entries"][0]["value"] = "altered"
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE state SET payload=?", (json.dumps(document).encode(),))
            db.commit()
        with self.assertRaises(SharedSettingsError):
            self.store.read()
