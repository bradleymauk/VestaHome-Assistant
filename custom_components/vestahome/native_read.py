"""One current-scope metadata read owner for native projections, never writes."""

import asyncio
from functools import partial
from uuid import UUID

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError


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

    async def schedules(self, projection=None, *, calendar=False, note_rows=None):
        self.check()

        def project():
            access = None
            if self.connected is not None:
                from .connected_library_authority import ServerActor
                from .publication_author import ASSISTANT_ACTOR

                access = self.library.authority.capture(
                    ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True)
                )
            state = self.service._schedules.snapshot()
            if state["state"] == "uninitialized":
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
                for row in state["entries"]:
                    if (
                        note_rows is not None
                        and row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                    ):
                        continue
                    owner = row.get("ownership", {})
                    private = owner.get("private", False)
                    if private and not calendar:
                        continue
                    result = {
                        key: row[key]
                        for key in ("id", "target_id", "local", "zone", "repeat", "state")
                    }
                    if author is not None:
                        result.update(private=private, author=author(row, owner))
                        if not private and (message := row.get("message")) is not None:
                            result["publication_type"] = (
                                "rotation"
                                if type(message) is dict and message.get("kind") == "rotation"
                                else "board"
                            )
                    rows.append(result)
            targets = (
                self.targets
                if self.connected is not None
                else {row["target_id"]: row["target_id"] for row in rows}
            )
            if note_rows is not None:
                native_target = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                author = self._schedule_author(access, state)
                for row in state.get("note_entries", note_rows):
                    owner = row.get("ownership", {})
                    rows.append(
                        {key: row[key] for key in ("id", "local", "zone", "repeat", "state")}
                        | {
                            "target_id": native_target,
                            "private": owner.get("private", False),
                            "author": author(row, owner),
                            "publication_type": "board",
                        }
                    )
                targets = {native_target: NOTE_HISTORY_TARGET}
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

    async def note_schedules(self):
        """Read only the reserved virtual Note target across its two schedule kinds."""
        from .note_playground import STORAGE_KEY

        note = self.hass.data.get(STORAGE_KEY)
        if note is None:
            raise NativeScopeChanged("Virtual Note owner is unavailable.")
        visible, epoch, fallback = await note.native_schedule_metadata()
        rows, targets = (
            await self.schedules(calendar=True, note_rows=fallback) if visible else ([], {})
        )
        self.check()
        if self.hass.data.get(STORAGE_KEY) is not note or note.visibility_epoch != epoch:
            raise NativeScopeChanged("Virtual Note visibility changed.")
        return visible, (note, epoch), rows, targets

    def _schedule_author(self, access, state):
        from .connected_role_store import canonical
        from .publication_author import ASSISTANT_ACTOR, PREFIX
        from .user_profiles import ASSISTANT_NAME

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

    async def rotation_status(self, entry_id):
        self.check()
        host = self.rotations
        if self.connected is None:
            scheduler = getattr(self.owner, "scheduler", None)
            native = getattr(scheduler, "native_rotations", None)
            if native is None or not native.runtime.initialized:
                return None
            state = await self.service._read(
                partial(native.store.active_status, native.target_key(entry_id))
            )
            self.check()
            return self._run_status(state)
        if host is None or not host.runtime.initialized:
            return None
        target = (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            if entry_id == NOTE_HISTORY_TARGET
            else next((key for key, native in self.targets.items() if native == entry_id), None)
        )
        if target is None:
            return None
        state = await host.connected._call(
            partial(host.store.active_status, UUID(target)), read=True
        )
        self.check()
        return self._run_status(state)

    @staticmethod
    def _run_status(state):
        return "idle" if state is None else "uncertain" if str(state) == "uncertain" else "running"

    async def next_publication(self, entry_id):
        from datetime import UTC, datetime

        from .native_projection import next_scheduled_publications

        self.check()
        key = "vestahome_native_schedule_wave"
        prior = self.hass.data.get(key)
        scope = (
            self.owner,
            self.service,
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
                now = datetime.now(UTC)
                return await self.schedules(
                    lambda rows, targets: next_scheduled_publications(
                        rows,
                        {key: native for key, native in targets.items() if native in entries},
                        now,
                    )
                )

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
        return result.get(entry_id)


async def calendar_events(hass, entry_id, start, end):
    from .native_projection import schedule_occurrences

    read = NativeRead(hass)
    if entry_id == NOTE_HISTORY_TARGET:
        _, _, rows, targets = await read.note_schedules()
        return schedule_occurrences(rows, targets, start, end)
    return await read.schedules(
        lambda rows, targets: schedule_occurrences(
            rows, {key: value for key, value in targets.items() if value == entry_id}, start, end
        ),
        calendar=True,
    )
