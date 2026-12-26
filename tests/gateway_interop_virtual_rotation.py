"""Exercise the real Rotation ledger from a paired client on both virtual targets."""

from uuid import UUID

from custom_components.vestahome.domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.errors import DeliveryUncertain
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from tests.gateway_interop_history import HistoryFixture
from tests.test_connected_playground_publication import playground_type


class VirtualRotationFixture(HistoryFixture):
    async def start(self, execute, note):
        self.note = note
        await super().start(execute, note)
        self.attempts = 0
        self.interrupt = False
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        if note:
            owner = self.library.note_playground
            owner.publication = self.observe(owner.publication, note=True)
            identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        else:
            coordinator = self.library.shared_settings.host.store.context[0]
            identity = assistant_playground_identity(coordinator)
            descriptor = AssistantPlaygroundTarget(identity, "interop-virtual-flagship", "Heart")
            self.library.assistant_playground = lambda: descriptor
            self.virtual_flagship = target = playground_type()(
                self.library, target_id=descriptor.native, name=lambda: "Interop virtual Flagship"
            )
            await target.async_start()
            self.addAsyncCleanup(target.async_shutdown)
            dispatch = target._async_publish_captured

            async def delivered(message, **options):
                await dispatch(message, **options)
                self.sends.append(message)

            target._async_publish_captured = self.observe(delivered)
            resolve = host.resolve

            def route(native):
                return target if native == descriptor.native else resolve(native)

            host.resolve = route
            host.publications.context.resolve = route
            self.library.connected_library.publications.resolve = route
        return {
            "collection": self.collection,
            "target": identity,
            "definition": to_data(self.definition),
        }

    def observe(self, dispatch, *, note=False):
        async def send(*args, **kwargs):
            if not note or args[0]["op"] == "publish_execute":
                self.attempts += 1
                if self.interrupt:
                    raise DeliveryUncertain()
            return await dispatch(*args, **kwargs)

        return send

    async def read_run(self, operation):
        # Read the persisted run as an independent oracle for the paired client.
        host = self.library.connected_rotations
        run = await host.call(host.store.original, UUID(operation))
        return {"state": str(run.status), "attempts": self.attempts}
