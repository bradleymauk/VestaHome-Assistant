"""Standalone native metadata and later explicit gateway first-use retain IDs."""

import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_identity_store import IdentityStore
from custom_components.vestahome.gateway_provisioning_store import (
    ProvisionTarget,
    library_collection,
    provision,
)
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_connected_library import Fence
from tests.test_shared_settings import BOARDS, ZONES, profile_state


class NativeRotationContextTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.installation = InstallationRepository(
            self.directory / "native-library" / "library.sqlite3", connected_fresh=True
        )
        self.installation.validate_startup()
        self.collection = library_collection(self.installation)
        self.value = profile_state(collection=self.collection)
        self.store = SharedSettingsStore(self.directory / "shared-settings", self.value.context)

    def test_read_only_native_context_does_not_create_or_repair_metadata(self):
        self.assertIsNone(SharedSettingsStore.read_context(self.store.directory, self.collection))
        self.assertFalse(self.store.directory.exists())
        self.store.directory.mkdir()
        with self.assertRaises(SharedSettingsError):
            SharedSettingsStore.read_context(self.store.directory, self.collection)
        self.assertEqual(list(self.store.directory.iterdir()), [])

    def test_existing_native_context_validates_collection_and_all_retained_metadata(self):
        self.store.initialize(self.value, BOARDS, ZONES)
        self.assertEqual(
            SharedSettingsStore.read_context(self.store.directory, self.collection),
            self.value.context,
        )
        with self.assertRaises(SharedSettingsError):
            SharedSettingsStore.read_context(self.store.directory, str(uuid4()))
        self.assertEqual(self.store.read(), self.value)

    def test_explicit_gateway_first_use_retains_native_ids_without_rewriting_settings(self):
        self.store.initialize(self.value, BOARDS, ZONES)
        before = self.store.path.read_bytes()
        target = ProvisionTarget(
            self.directory / "gateway",
            self.directory / "checkpoint",
            "https://synthetic.invalid",
            self.collection,
        )
        receipts = AdoptionReceiptStore(self.installation.database._path.parent / FILENAME)
        provision(
            target,
            self.installation,
            receipts,
            str(uuid4()),
            "Synthetic",
            Fence(),
            identity_context=self.value.context,
        )
        identity = IdentityStore(target.directory / "identity", target.origin).load()
        self.assertEqual((identity.coordinator, identity.history), self.value.context[:2])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_invalid_first_use_context_does_not_reserve_a_remote_original(self):
        target = ProvisionTarget(
            self.directory / "gateway",
            self.directory / "checkpoint",
            "https://synthetic.invalid",
            self.collection,
        )
        receipts = AdoptionReceiptStore(self.installation.database._path.parent / FILENAME)
        with self.assertRaises(ApprovalError):
            provision(
                target,
                self.installation,
                receipts,
                str(uuid4()),
                "Synthetic",
                Fence(),
                identity_context=("same", "same", self.collection),
            )
        self.assertFalse(target.directory.exists())
