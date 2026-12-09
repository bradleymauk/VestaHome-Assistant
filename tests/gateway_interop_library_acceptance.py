"""Disposable shared Library authority for desktop acceptance cases."""

from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tests.test_private_library_permissions import PrivateLibraryPermissionsTests


class LibraryAcceptanceFixture(PrivateLibraryPermissionsTests):
    async def start(self, execute, note):
        self.worker = execute
        self.actor = "alice"
        self.product = "Note" if note else "Flagship"
        await execute(self.setUp)
        return await execute(self.seed)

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
        operation = request.pop("op")
        request.pop("version")
        result = await self.worker(lambda: self.request(self.actor, operation, **request))
        if operation == "policy" and callable(getattr(self.repository, "note_scope", None)):
            # The HA host advertises this capability after raw Library dispatch.
            result["note_library_version"] = 1
        return result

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
