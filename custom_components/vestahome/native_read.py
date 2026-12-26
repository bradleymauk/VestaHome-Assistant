"""One current-scope metadata read owner for native projections, never writes."""

import asyncio
from datetime import UTC, datetime
from functools import partial
from uuid import UUID

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError

_EMPTY_STATUS = (None, False, None)


def _empty_before_handoff(state):
    # Note registers the ledger before an admin enables sharing. The manifest
    # counts even out-of-scope ordinary rows. Note keys survive if either Note
    # table has rows, including receipts and occurrences outside this page.
    return (
        state["state"] == "ready"
        and "connected" not in state
        and state.get("has_existing_data") is False
        and not state["entries"]
        and not state.get("receipts")
        and "note_entries" not in state
        and "note_receipts" not in state
    )


class NativeScopeChanged(ValueError):
    """A read's captured owners retired; its result must never be reused."""


class _ScheduleWave:
    def __init__(self, scope, virtual, entry_id):
        self.scope, self.virtual = scope, virtual
        self.entries = {entry_id}
        self.sealed = False
        self.task = None


class NativeRead:
    """Capture bindings on the loop; project through the retained Library worker."""

    def __init__(self, hass):
        from .library_host import DATA_KEY

        self.hass, self.key = hass, DATA_KEY
        self.owner = hass.data.get(DATA_KEY)
        if self.owner is None:
            raise ValueError("Native metadata is unavailable.")
        self.service = self.owner.service
        self.schedule_store = getattr(self.service, "_schedules", None)
        self.connected = self.owner.connected_schedules
        self.library = getattr(self.owner, "connected_library", None)
        self.rotations = getattr(self.owner, "connected_rotations", None)
        self.binding = self.connected.bindings() if self.connected is not None else None
        self.provider = (
            getattr(self.owner, "assistant_playground", None)
            if self.connected is not None
            else None
        )
        self.virtual = self.provider() if self.provider else None
        self.targets = (
            {identity: self.binding.native[identity] for identity in self.binding.available}
            if self.binding is not None
            else {}
        )
        if self.virtual is not None and self.connected is not None:
            self.targets[self.virtual.identity] = self.virtual.native
        self.check()

    def check(self):
        if (
            self.hass.data.get(self.key) is not self.owner
            or self.owner._stop_task is not None
            or self.owner.service is not self.service
            or getattr(self.service, "_schedules", None) is not self.schedule_store
            or self.service.backup_paused
            or self.owner.connected_schedules is not self.connected
            or getattr(self.owner, "connected_library", None) is not self.library
            or getattr(self.owner, "connected_rotations", None) is not self.rotations
            or self.connected is not None
            and self.connected.bindings() is not self.binding
            or self.connected is not None
            and getattr(self.owner, "assistant_playground", None) is not self.provider
            or self.provider is not None
            and self.provider() != self.virtual
        ):
            raise NativeScopeChanged("Native metadata ownership changed.")

    async def schedules(
        self, projection=None, *, calendar=False, virtual_note=False, active_for=(), status=False
    ):
        self.check()

        def project():
            access = None
            if self.connected is not None:
                from .connected_library_authority import ServerActor
                from .publication_author import ASSISTANT_ACTOR

                access = self.library.authority.capture(
                    ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True)
                )
            store = self.schedule_store
            targets = self.targets
            if virtual_note:
                targets = {VIRTUAL_NOTE_PLAYBACK_TARGET_ID: NOTE_HISTORY_TARGET}
            else:
                targets = (
                    {key: native for key, native in targets.items() if native in active_for}
                    if self.connected is not None
                    else {native: native for native in active_for}
                )
            if status:
                state = store.read_status_targets(targets)
            elif virtual_note:
                state = store.read_active_virtual_note()
            else:
                state = store.read_active_targets(targets)
            if state["state"] == "uninitialized" or (
                self.connected is not None and _empty_before_handoff(state)
            ):
                rows = []
            elif state["state"] != "ready":
                raise LibraryError("native_metadata_unavailable")
            else:
                if (
                    self.connected is not None
                    and state.get("connected", {}).get("collection")
                    != self.service._startup_collection
                ):
                    raise LibraryError("native_metadata_unavailable")
                author = self._schedule_author(access, state) if calendar else None
                rows = []
                entries = state["entries"] + (state.get("note_entries", []) if virtual_note else [])
                for row in entries:
                    owner = row.get("ownership", {})
                    private = owner.get("private", False)
                    if private and not calendar:
                        continue
                    result = {
                        key: row[key]
                        for key in ("id", "target_id", "local", "zone", "repeat", "state")
                    }
                    if author is not None:
                        result.update(
                            private=private, author=None if private else author(row, owner)
                        )
                        if not private and (message := row.get("message")) is not None:
                            result["publication_type"] = (
                                "rotation"
                                if type(message) is dict and message.get("kind") == "rotation"
                                else "board"
                            )
                    rows.append(result)
            try:
                result = projection(rows, targets) if projection is not None else (rows, targets)
            except ValueError, OverflowError:
                # Invalid/unsupported projection input is not a storage failure.
                # Snapshot, authority and integrity exceptions stay outside this
                # boundary and retain their original fail-closed classification.
                raise LibraryError("native_projection_unavailable") from None
            if access is not None:
                access.check()
            return result

        # The existing worker retains admission until actual completion, even
        # when its caller is cancelled. Do not launch an unowned executor task.
        result = await self.service._read(project)
        self.check()
        return result

    async def _note_schedule_read(self, *, status):
        from .note_playground import STORAGE_KEY

        note = self.hass.data.get(STORAGE_KEY)
        if note is None:
            raise NativeScopeChanged("Virtual Note owner is unavailable.")
        visible, epoch = await note.native_schedule_visibility()
        result = None
        if visible:
            result = (
                await self._status_projection(virtual_note=True)
                if status
                else await self.schedules(calendar=True, virtual_note=True)
            )
        self.check()
        if self.hass.data.get(STORAGE_KEY) is not note or note.visibility_epoch != epoch:
            raise NativeScopeChanged("Virtual Note visibility changed.")
        return visible, (note, epoch), result

    async def note_schedules(self):
        """Read active virtual Note Boards and Rotations for calendar events."""
        visible, stamp, result = await self._note_schedule_read(status=False)
        rows, targets = result if visible else ([], {})
        return visible, stamp, rows, targets

    async def note_schedule_status(self):
        """Keep visibility ownership across both kinds of virtual Note schedule."""
        visible, stamp, result = await self._note_schedule_read(status=True)
        status = result.get(NOTE_HISTORY_TARGET, _EMPTY_STATUS) if visible else _EMPTY_STATUS
        return visible, stamp, *status

    def _schedule_author(self, access, state):
        from .connected_role_store import canonical
        from .publication_author import ASSISTANT_ACTOR, ASSISTANT_NAME, PREFIX

        if access is not None:
            roles = self.library.authority.store.read()
            profiles = roles.get("customizations", {})

            def connected_author(_row, owner):
                if "creator" not in owner:
                    return None
                creator = owner["creator"]
                if creator is None or creator == ASSISTANT_ACTOR:
                    return ASSISTANT_NAME
                if computer := roles["computers"].get(creator):
                    return profiles.get(canonical(roles, computer["group"]), {}).get("name")
                return None

            return connected_author

        audit = self.service.attribution_store
        scope = state.get("store_id")
        actors = (
            {
                subject: actor
                for row_scope, action, subject, actor in audit.snapshot() or ()
                if row_scope == scope and action == "schedule_creator"
            }
            if audit is not None and scope is not None
            else {}
        )

        def local_author(row, _owner):
            actor = actors.get(row["id"])
            return ASSISTANT_NAME if actor is not None and not actor.startswith(PREFIX) else None

        return local_author

    def _rotation_host(self):
        if self.connected is not None:
            return self.rotations
        scheduler = getattr(self.owner, "scheduler", None)
        if (
            scheduler is None
            or scheduler.closed
            or scheduler.connected is not None
            or not scheduler.direct_note_allowed()
        ):
            return None
        return getattr(scheduler, "native_rotations", None)

    async def rotation_status(self, entry_id):
        self.check()
        host = self._rotation_host()
        if host is None or host.runtime.closed:
            return None
        board = None
        visibility = None
        if self.connected is None:
            # Virtual Note has no entry of its own. Its caller holds the verified
            # Note visibility epoch for the entire metadata read.
            if entry_id != NOTE_HISTORY_TARGET:
                board = host.scheduler.resolve(entry_id)
                if board is None or not host.scheduler.target_visible(entry_id):
                    return None
                visibility = host.scheduler.target_visibility_stamp(entry_id)
            target = host.target_key(entry_id)
            read = self.service._read
        else:
            identity = (
                VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                if entry_id == NOTE_HISTORY_TARGET
                else next((key for key, native in self.targets.items() if native == entry_id), None)
            )
            if identity is None:
                return None
            target = UUID(identity)
            read = partial(host.connected._call, read=True)

        # Execution starts lazily. Its initializer interrupts retained runs, so a
        # passive observation must never invoke it or claim that a prior run resumed.
        runtime = host.runtime
        initialized = runtime.initialized
        state = await read(partial(host.store.active_status, target))
        self.check()
        if host is not self._rotation_host() or host.runtime is not runtime or runtime.closed:
            raise NativeScopeChanged("Rotation owner changed.")
        if board is not None and (
            host.scheduler.resolve(entry_id) is not board
            or not host.scheduler.target_visible(entry_id)
            or host.scheduler.target_visibility_stamp(entry_id) != visibility
        ):
            raise NativeScopeChanged("Rotation target changed.")
        if state is None:
            return "idle"
        if not initialized:
            return None
        return "uncertain" if str(state) == "uncertain" else "running"

    async def _status_projection(self, *, active_for=(), virtual_note=False):
        from .native_projection import schedule_statuses

        now = datetime.now(UTC)
        return await self.schedules(
            lambda rows, targets: schedule_statuses(rows, targets, now),
            active_for=active_for,
            virtual_note=virtual_note,
            status=True,
        )

    async def next_publication(self, entry_id):
        due, _, _ = await self.schedule_status(entry_id)
        return due

    async def schedule_status(self, entry_id):
        self.check()
        key = "vestahome_native_schedule_wave"
        prior = self.hass.data.get(key)
        scope = (
            self.owner,
            self.service,
            self.schedule_store,
            self.connected,
            self.library,
            self.rotations,
            self.binding,
            self.provider,
        )
        if (
            prior is not None
            and not prior.task.done()
            and all(left is right for left, right in zip(scope, prior.scope, strict=True))
            and self.virtual == prior.virtual
            and (not prior.sealed or entry_id in prior.entries)
        ):
            if not prior.sealed:
                prior.entries.add(entry_id)
            task = prior.task
        else:
            wave = _ScheduleWave(scope, self.virtual, entry_id)

            async def project_wave():
                # One loop turn collects ready callers without a timer or TTL.
                # Seal on the loop before submitting work: a single-board read
                # must not parse every unrelated board's schedule timestamps.
                await asyncio.sleep(0)
                wave.sealed = True
                entries = frozenset(wave.entries)
                return await self._status_projection(active_for=entries)

            task = wave.task = self.hass.async_create_background_task(
                project_wave(), "VestaHome native schedule projection"
            )
            self.hass.data[key] = wave

            def drained(completion):
                if self.hass.data.get(key) is wave:
                    self.hass.data.pop(key)
                if not completion.cancelled():
                    completion.exception()

            task.add_done_callback(drained)
        # Only overlapping readers share an in-flight public metadata projection.
        # No completed snapshot/authority is cached; cancellation cannot abandon
        # the existing Library worker or cancel another board's read.
        await asyncio.wait((task,))
        result = task.result()
        self.check()
        return result.get(entry_id, _EMPTY_STATUS)


async def calendar_events(hass, entry_id, start, end):
    from .native_projection import schedule_occurrences

    read = NativeRead(hass)
    if entry_id == NOTE_HISTORY_TARGET:
        _, _, rows, targets = await read.note_schedules()
        return schedule_occurrences(rows, targets, start, end)
    return await read.schedules(
        lambda rows, targets: schedule_occurrences(rows, targets, start, end),
        calendar=True,
        active_for=frozenset({entry_id}),
    )
