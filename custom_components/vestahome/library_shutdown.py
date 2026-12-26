"""One retained shutdown: isolate faults without releasing live operation owners."""

import asyncio


class LibraryShutdown:
    def __init__(self, owner, budget):
        self.owner = owner
        self.budget = budget
        self.failed = False
        self.participants = []
        self.scheduler = ()
        self.publications = ()
        self.rotations = ()
        self.native_rotations = None
        self.configuration = None
        self.native_metadata = None
        self.native_metadata_task = None
        self.activity_task = None

    def begin(self):
        owner = self.owner
        # Publish completion before callbacks; no caller cancellation owns this task.
        owner._stop_task = asyncio.create_task(self.drain(), name="vestahome-stop")
        activity_delivery = getattr(owner.service, "publication_activity", None)
        if activity_delivery is not None:
            self.activity_task = self.call(activity_delivery.begin_close)
        changes = getattr(owner, "refresh_changes", None)
        if changes is not None:
            self.call(changes.close)
        self.native_metadata = getattr(owner, "native_room_observer", None)
        if self.native_metadata is not None:
            self.native_metadata_task = self.native_metadata.task
            self.call(self.native_metadata.begin_close)
        self.configuration = getattr(owner.board_configuration, "pending", None)
        self.call(owner.board_configuration.begin_close)
        for participant in (owner.shared_settings, owner.board_provisioning):
            if participant is not None:
                host = participant.host
                self.participants.append((host, getattr(host, "_pending", None)))
                self.call(host.begin_close)
        if owner.connected_library is not None:
            publisher = owner.connected_library.publications
            self.publications = self.call(getattr(publisher, "begin_close", lambda: ())) or ()
        if owner.scheduler is not None:
            captured = (getattr(owner.scheduler, "task", None),)
            returned = self.call(owner.scheduler.begin_close) or ()
            self.scheduler = tuple(
                task for task in set(captured) | set(returned) if isinstance(task, asyncio.Future)
            )
        rotations = getattr(owner, "connected_rotations", None)
        if rotations is not None:
            self.rotations = self.call(rotations.begin_close) or ()
        native = getattr(owner.scheduler, "native_rotations", None)
        if native is not None:
            self.native_rotations = native.runtime
            self.rotations = (*self.rotations, *(self.call(native.runtime.begin_close) or ()))
        self.call(lambda: owner.service.begin_shutdown((*self.scheduler, *self.rotations)))

    def call(self, action):
        try:
            return action()
        except Exception, asyncio.CancelledError:
            self.failed = True
            return None

    async def attempt(self, action):
        try:
            await action()
        except Exception, asyncio.CancelledError:
            self.failed = True

    async def settle(self, tasks, *, allow_cancelled=False):
        tasks = tuple(task for task in tasks if isinstance(task, asyncio.Future))
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            self.failed |= any(
                isinstance(result, BaseException)
                and not (allow_cancelled and isinstance(result, asyncio.CancelledError))
                for result in results
            )

    async def drain(self):
        owner = self.owner
        await self.settle((self.activity_task,))
        if self.native_metadata is not None:
            await self.attempt(self.native_metadata.stop)
            await self.settle((self.native_metadata_task,))
        await self.attempt(owner.board_configuration.stop)
        await self.settle((self.configuration,))
        if owner.connected_library is not None:
            await self.attempt(owner.connected_library.publications.close)
        await self.settle(self.publications)
        if owner.scheduler is not None:
            await self.attempt(lambda: owner.scheduler.wait_closed(self.scheduler))
        # Elapsed Rotation work also owns the scheduler pass. The Rotation
        # owner cancels and drains it deliberately. Classify that task once,
        # with the other Rotation results below.
        await self.settle(task for task in self.scheduler if task not in self.rotations)
        rotations = getattr(owner, "connected_rotations", None)
        if rotations is not None:
            await self.attempt(rotations.close)
        if self.native_rotations is not None:
            await self.attempt(self.native_rotations.close)
        await self.settle(self.rotations, allow_cancelled=True)
        for participant, pending in self.participants:
            await self.attempt(participant.stop)
            await self.settle((pending,))
        # Includes late ACK capture tasks from publishers admitted before stop.
        # New external work remains fenced while their final writes settle.
        try:
            await owner.service.drain_publication_history()
        except Exception, asyncio.CancelledError:
            # Failure to prove settlement never releases storage ownership.
            owner._shutdown_incomplete()
            return
        await self.attempt(lambda: owner.service.async_close(timeout=self.budget))
        if self.failed:
            owner._shutdown_incomplete()
