"""Retained combined-save coordinator over injected native HA metadata owners."""

import asyncio
import hashlib
import json
from dataclasses import replace

from .domain.board_save import BoardSaveIntent
from .domain.board_settings import BoardSettingsError


class CombinedBoardSave:
    """Explicit recovery only; there is no startup replay or implicit overwrite."""

    def __init__(self, store, execute, native, record_attribution=None, settle_visibility=None):
        self.store, self.execute, self.native = store, execute, native
        self.settle_visibility = settle_visibility
        self.hiding = frozenset()
        self.visibility_generation = {}
        self.record_attribution = record_attribution
        self._pending = None
        self._loop = None
        self._deadline = None
        self.closed = False
        self._room_proof = None

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    def _admit(self):
        loop = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = loop
        if self._loop is not loop or self.closed:
            raise BoardSettingsError("settings_closed")
        if self.busy:
            raise BoardSettingsError("settings_busy")

    async def _run(self, operation, admission):
        self._admit()
        admission()

        async def retained():
            try:
                return await operation()
            except BoardSettingsError:
                raise
            except Exception, asyncio.CancelledError:
                raise BoardSettingsError() from None

        self._pending = asyncio.create_task(retained(), name="vestahome-combined-board-save")
        # Retrieve a late exception even when the requesting connection has disappeared.
        self._pending.add_done_callback(lambda task: None if task.cancelled() else task.exception())
        return await asyncio.shield(self._pending)

    async def inspect(self, admission=lambda: None, *, visibility_owner=None, rename_owner=None):
        """Read the current save and optionally one paired result without executing it."""

        async def operation():
            if rename_owner is not None:
                result = await self.execute(lambda: self.store.inspect_rename(rename_owner))
                state, intent, _ = result
            elif visibility_owner is None:
                state, intent = await self.execute(self.store.inspect)
                result = state, intent
            else:
                result = await self.execute(lambda: self.store.inspect_visibility(visibility_owner))
                state, intent, _ = result
            admission()
            if self.closed:
                raise BoardSettingsError("settings_closed")
            rows = tuple(self.native.capture())
            if (
                intent is not None
                and intent.completed
                and state == intent.after
                and intent.retains_native_values(rows)
            ):
                self._room_proof = state, intent, rows
            return result

        return await self._run(operation, admission)

    async def observe_external_rooms(self, before, after, admission):
        """Retire a verified completed receipt after an external room or name edit."""

        async def operation():
            state, intent = await self.execute(self.store.inspect)
            admission()
            if self.closed:
                raise BoardSettingsError("settings_closed")
            current = tuple(self.native.capture())
            proof = self._room_proof
            if current != after:
                return False
            if (
                intent is not None
                and intent.completed
                and state == intent.after
                and intent.retains_native_values(current)
            ):
                self._room_proof = state, intent, current
                return False
            if (
                proof is None
                or proof != (state, intent, before)
                or intent is None
                or not intent.completed
                or state != intent.after
                or before == after
                or len(before) != len(after)
                or any(
                    replace(
                        old,
                        area_id=new.area_id,
                        note_area_id=new.note_area_id,
                        name=new.name,
                        note_name=new.note_name,
                    )
                    != new
                    for old, new in zip(before, after, strict=True)
                )
            ):
                self._room_proof = None
                return False
            # The HA-loop admission and full row read precede the CAS submission
            # without yielding. Only the completed journal is retired; native
            # owners and shared owned-operation receipts are untouched.
            self.native.validate(after)
            admission()
            await self.execute(lambda: self.store.replace_intent(intent, None))
            if tuple(self.native.capture()) != after:
                # Native HA can edit while filesystem persistence yields. Restore
                # the exact completed evidence before releasing this sole owner.
                await self.execute(lambda: self.store.replace_intent(None, intent))
                self._room_proof = None
                return False
            admission()
            self._room_proof = None
            return True

        return await self._run(operation, admission)

    async def save(self, intent, admission=lambda: None, *, before_prepare=None):
        """Validate every owner before the durable prepare record and first effect."""

        async def operation():
            admitted = BoardSaveIntent.from_document(intent.document())
            if admitted.completed:
                raise BoardSettingsError("invalid_board_settings")
            state, previous = await self.execute(self.store.inspect)
            current = self.native.capture()
            admission()
            if previous is not None and (
                not previous.completed
                or state != previous.after
                or not previous.retains_native_values(current)
            ):
                raise BoardSettingsError("board_save_recovery_required")
            if state != admitted.before or tuple(current) != admitted.native_before:
                raise BoardSettingsError("board_settings_changed")
            if (
                set(admitted.after.hidden) - set(admitted.before.hidden)
                and self.settle_visibility is None
            ):
                raise BoardSettingsError("settings_unavailable")
            self.hiding = frozenset(admitted.after.hidden) - frozenset(admitted.before.hidden)
            for target in self.hiding:
                self.visibility_generation[target] = self.visibility_generation.get(target, 0) + 1

            if before_prepare is None:
                await self.execute(lambda: self.store.replace_intent(previous, admitted))
            else:
                writing = False

                def prepare():
                    nonlocal writing
                    before_prepare()
                    writing = True
                    self.store.replace_intent(previous, admitted)

                try:
                    await self.execute(prepare)
                except Exception:
                    if not writing:
                        self.hiding = frozenset()
                    raise
            return await self._finish(admitted, admission)

        return await self._run(operation, admission)

    def review_token(self, state, intent):
        """Bind explicit recovery decisions to the exact reviewed native/store images."""
        value = {
            "state": state.document(),
            "intent": None if intent is None else intent.document(),
            "native": [row.document(registry=True) for row in self.native.capture()],
            "generation": getattr(self.native, "generation", lambda: None)(),
        }
        return hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    async def recover(self, admission=lambda: None, *, token=None, keep_current=False):
        """Only an explicitly confirmed recovery can finish the recorded intent."""

        async def operation():
            state, intent = await self.execute(self.store.inspect)
            if intent is None:
                raise BoardSettingsError("board_settings_changed")
            admission()
            if self.closed:
                raise BoardSettingsError("settings_closed")
            if token is not None and token != self.review_token(state, intent):
                raise BoardSettingsError("board_settings_changed")
            if keep_current:
                if token is None:
                    raise BoardSettingsError("invalid_board_settings")
                if not intent.completed and intent.before.hidden != intent.after.hidden:
                    raise BoardSettingsError("board_save_recovery_required")
                await self.execute(lambda: self.store.replace_intent(intent, None))
                from .refresh_changes import changed

                changed(self, "boards")
                return state
            return await self._finish(intent, admission)

        return await self._run(operation, admission)

    async def _finish(self, intent, admission):
        async def check():
            state = await self.execute(self.store.load)
            admission()
            getattr(self.native, "check_fence", lambda: None)()
            if self.closed or not intent.accepts(state, self.native.capture()):
                raise BoardSettingsError("board_save_recovery_required")
            return state

        await check()
        verify = getattr(self.native, "verify_changes", None)
        if verify is not None:
            await verify(intent.native_before, intent.native_after, admission)
            await check()
        for old, new in zip(intent.native_before, intent.native_after, strict=True):
            if old == new:
                continue
            await check()
            # The adapter must recheck the same old/new field fence immediately
            # before each synchronous registry/config-entry mutation.
            self.native.apply(old, new)
        hidden = frozenset(intent.after.hidden) - frozenset(intent.before.hidden)
        if hidden:
            if self.settle_visibility is None:
                raise BoardSettingsError("board_save_recovery_required")
            await self.settle_visibility(hidden, intent, admission)
        elif intent.visibility_owner is not None:
            await check()
            await self.execute(lambda: self.store.settle_show(intent))
        else:
            state = await check()
            await self.execute(lambda: self.store.save(state, intent.after))
        for old, new in zip(intent.native_before, intent.native_after, strict=True):
            if (
                old.polling != new.polling
                or old.origin != new.origin
                or old.poll_interval_minutes != new.poll_interval_minutes
            ):
                await check()
                await self.native.reload(new.entry_id)
        state = await check()
        if state != intent.after or tuple(self.native.capture()) != intent.native_after:
            raise BoardSettingsError("board_save_recovery_required")
        admission()
        if self.record_attribution is not None:
            await self.record_attribution(intent)
            if intent.note_profile is not None:
                await check()
        # Native HA owners debounce persistence. Retain the complete receipt so
        # restart can detect/recover a lost native write. An in-memory readback
        # is not a native filesystem durability fence.
        completed = replace(intent, completed=True)
        await self.execute(lambda: self.store.replace_intent(intent, completed))
        self._room_proof = state, completed, completed.native_after
        from .refresh_changes import changed

        changed(self, "boards")
        return state

    async def async_stop(self, _event=None):
        if self._loop is not None and self._loop is not asyncio.get_running_loop():
            raise BoardSettingsError("settings_closed")
        self.closed = True
        if self._loop is None:
            return
        if self._deadline is None:
            self._deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._deadline):
                    await asyncio.shield(self._pending)
            except BoardSettingsError, TimeoutError:
                # Shutdown never repairs storage or releases a still-running
                # owner. Any prepared/complete receipt remains for explicit recovery.
                pass
