"""Disposable shared Library authority for desktop acceptance cases."""

import json
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.connected_library_host import ConnectedLibraryHost
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.library_installation import packaged_catalog
from tests.test_connected_library import live
from tests.test_private_library_permissions import PrivateLibraryPermissionsTests


class LibraryAcceptanceFixture(PrivateLibraryPermissionsTests):
    catalog_text = staticmethod(packaged_catalog)

    async def start(self, execute, note):
        self.worker = execute
        self.actor = "alice"
        self.product = "Note" if note else "Flagship"
        await execute(self.setUp)
        # Exercise real policy decoration and management dispatch on this actor's store.
        service = SimpleNamespace(
            _scheduled=self._scheduled, _gateway_fences=set(), attribution_store=None
        )
        library = SimpleNamespace(service=service, _stop_task=None, connected_rotations=None)
        self.host = ConnectedLibraryHost(library, self.repository, self.authority)
        library.connected_library = self.host
        return await execute(self.seed)

    async def _scheduled(self, call, *, read=False, ready=None):
        if ready is not None:
            ready()
        return await self.worker(call)

    def seed(self):
        frame = NoteMessage.blank().to_data() if self.product == "Note" else self.message
        ids = {}
        for label, private in (("private", True), ("public", False), ("deleted", True)):
            receipt = self.commit_private(
                "alice",
                self.product,
                "create",
                dict(
                    name=f"Acceptance {label}",
                    category_id=SAVED_CATEGORY_ID,
                    message=frame,
                    private=private,
                ),
            )
            identity, revision = receipt["references"][0]
            ids[label] = identity
            if label == "deleted":
                self.commit_private(
                    "alice", self.product, "delete", dict(identity=identity, revision=revision)
                )
        return dict(collection=self.request("alice", "policy")["collection"], **ids)

    async def exchange(self, request):
        response = await self.host.request(self.actors[self.actor], json.dumps(request), live)
        return json.loads(response)["result"]

    async def close(self):
        await self.worker(self.doCleanups)

    def seed_deleted_rotation(self):
        frame = NoteMessage.blank() if self.product == "Note" else LogicalMessage.blank()
        definition = to_data(
            BoardRotation(tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)))
        )
        receipt = self.commit_private(
            "alice",
            self.product,
            "rotation_save",
            dict(
                identity=str(uuid4()),
                revision="0",
                name="Acceptance rotation",
                category_id=ROOT_ID,
                definition=definition,
                private=False,
            ),
        )
        identity, revision = receipt["references"][0]
        deleted = self.commit_private(
            "alice", self.product, "rotation_delete", dict(identity=identity, revision=revision)
        )
        return dict(identity=identity, revision=deleted["references"][0][1])

    def restore_as_controller(self, identity, revision, rotation):
        command = "rotation_restore" if rotation else "restore"
        return self.commit_private(
            "controller", self.product, command, dict(identity=identity, revision=revision)
        )
