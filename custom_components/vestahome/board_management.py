"""Combined editor contract over the retained journal and injected native owners."""

from contextlib import nullcontext
from uuid import uuid4

from .attribution_store import NATIVE_ACTOR
from .domain.board_save import BoardSaveIntent, native_boards
from .domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID, BoardSettingsError


class BoardManagement:
    def __init__(self, owner, transaction, native, *, verify_note_startup=None, hass=None):
        self.owner, self.transaction, self.native = owner, transaction, native
        self.verify_note_startup = verify_note_startup
        self.hass = hass

    async def virtual_settings(self, request, admission):
        """Retain the shared settings lease while the virtual Note adapter commits."""
        from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        from .note_playground import STORAGE_KEY

        if self.hass is None:
            raise BoardSettingsError("settings_unavailable")
        target = self.hass.data.get(STORAGE_KEY)
        if target is None:
            raise BoardSettingsError("settings_unavailable")

        def current():
            admission()
            if self.hass.data.get(STORAGE_KEY) is not target:
                raise BoardSettingsError("settings_closed")

        current()
        if request is None:
            result = await target.snapshot()
        else:
            if request.get("target") != VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                raise BoardSettingsError("invalid_board_settings")
            settings = {key: value for key, value in request.items() if key != "target"}
            if (
                set(settings)
                not in (
                    {"revision", "visible"},
                    {"revision", "favorite"},
                    {"revision", "profile"},
                )
                or type(settings["revision"]) is not int
                or settings["revision"] < 0
            ):
                raise BoardSettingsError("invalid_board_settings")
            for field in ("visible", "favorite"):
                if field in settings and type(settings[field]) is not bool:
                    raise BoardSettingsError("invalid_board_settings")
            if "visible" in settings:
                return await self.commit_note_visibility(
                    target, settings["revision"], settings["visible"], current
                )

            def admit_area_change(area):
                if area is not None and not any(
                    row["area_id"] == area for row in self.native.areas()
                ):
                    raise BoardSettingsError("board_settings_changed")

            result = await target.set_preferences(
                **settings, admission=current, admit_area_change=admit_area_change
            )
        current()
        return result

    async def commit_note_visibility(
        self, target, revision, visible, admission, *, visibility_original=None, before_commit=None
    ):
        """Settle Note visibility, its startup favorite, and Schedule under the held lease."""
        startup_clear = await self._review_note_startup_hide(admission) if not visible else None

        def current():
            admission()
            if (
                startup_clear is not None
                and self.native.capture() != startup_clear[2].native_before
            ):
                raise BoardSettingsError("board_settings_changed")

        epoch = target.visibility_epoch
        try:
            result = await target.set_preferences(
                revision=revision,
                visible=visible,
                admission=current,
                visibility_original=visibility_original,
                before_commit=before_commit,
                startup_clear=startup_clear,
            )
            if result["committed"] and startup_clear is not None:
                self.owner.state = startup_clear[2].after
                self.owner.ready = True
        finally:
            if epoch != target.visibility_epoch:
                from homeassistant.helpers.dispatcher import async_dispatcher_send

                from .note_playground import VISIBILITY_SIGNAL

                async_dispatcher_send(self.hass, VISIBILITY_SIGNAL)
        current()
        return result

    async def _review_note_startup_hide(self, admission):
        state, receipt = await self.transaction.inspect(admission)
        if state.preferred != VIRTUAL_NOTE_STARTUP_ENTRY_ID:
            return None
        rows = self.native.capture()
        if self.needs_recovery(state, receipt, rows):
            raise BoardSettingsError("board_save_recovery_required")
        proposed = state.clear_hidden_note_startup()
        return (
            self.owner.store,
            receipt,
            BoardSaveIntent(state, proposed, rows, rows, completed=True),
        )

    async def workspace(self, admission):
        boards = await self.dispatch("read", None, admission)
        try:
            note = await self.virtual_settings(None, admission)
        except BoardSettingsError as error:
            if error.code != "settings_unavailable":
                raise
            note = None
        except OSError, ValueError:
            note = None
        admission()
        return {"boards": boards, "note": note}

    async def startup_admission(self, request, admission):
        if (
            isinstance(request, dict)
            and request.get("preferred_entry_id") == VIRTUAL_NOTE_STARTUP_ENTRY_ID
        ):
            if self.verify_note_startup is None:
                raise BoardSettingsError("board_settings_changed")
            revision, current = await self.verify_note_startup(admission)
            return True, revision, current
        return False, None, admission

    @staticmethod
    def intent(state, proposed, before, after):
        actor = NATIVE_ACTOR.get()
        return BoardSaveIntent(
            state,
            proposed,
            before,
            after,
            actor_id=actor,
            operation_id=str(uuid4()) if actor is not None else None,
        )

    def needs_recovery(self, state, receipt, rows):
        # A completed Save is evidence of that operation, not a permanent lock
        # on HA's native registry membership. Surviving settings remain fenced.
        self.transaction.hiding = (
            frozenset(receipt.after.hidden) - frozenset(receipt.before.hidden)
            if receipt is not None and not receipt.completed
            else frozenset()
        )
        return receipt is not None and (
            not receipt.completed
            or state != receipt.after
            or not receipt.retains_native_values(rows)
        )

    async def observe_external_rooms(self, before, after, admission):
        """Internal observer entry; the host retains exclusive management admission."""

        async def operation():
            retired = await self.transaction.observe_external_rooms(before, after, admission)
            state, receipt = await self.transaction.inspect(admission)
            self.owner.state = state
            self.owner.ready = not self.needs_recovery(state, receipt, self.native.capture())
            return retired

        return await self.owner.run_management(operation, admission)

    async def read_settled(self, admission):
        state, receipt = await self.transaction.inspect(admission)
        if self.needs_recovery(state, receipt, self.native.capture()):
            raise BoardSettingsError("board_save_recovery_required")
        self.owner.state, self.owner.ready = state, True
        return state

    async def snapshot(self, admission):
        state, receipt = await self.transaction.inspect(admission)
        rows, areas = self.native.capture(), self.native.areas()
        admission()
        recovery = self.needs_recovery(state, receipt, rows)
        self.owner.state, self.owner.ready = state, not recovery
        profiles = dict(state.profiles)
        can_finish = bool(recovery and receipt.accepts(state, rows))
        if can_finish:
            try:
                self.native.validate(receipt.native_after)
            except BoardSettingsError:
                can_finish = False
        return {
            "version": 2,
            "revision": str(state.revision),
            "preferred_entry_id": state.preferred_for(self.owner.note_startup_revision()),
            "baseline": self.transaction.review_token(state, receipt),
            "areas": areas,
            "boards": [
                {
                    **row.document(),
                    **({"visible": False} if not state.is_visible(row.entry_id) else {}),
                    "available": self.native.available(row.entry_id),
                    "appearance": profiles.get(
                        row.entry_id,
                        getattr(self.native, "appearance", lambda _key: None)(row.entry_id),
                    ),
                }
                for row in rows
            ],
            "recovery": None
            if not recovery
            else {
                "can_finish": can_finish,
                "requested": {
                    "preferred_entry_id": receipt.after.preferred,
                    "boards": [
                        {
                            **row.document(),
                            "appearance": dict(receipt.after.profiles).get(row.entry_id),
                        }
                        for row in receipt.native_after
                    ],
                },
            },
        }

    async def dispatch(self, action, request, admission):
        with getattr(self.native, "fence", nullcontext)():
            return await self._dispatch(action, request, admission)

    async def _dispatch(self, action, request, admission):
        if action == "check_address":
            from .provisioning import async_check_origin

            if type(request) is not dict or set(request) != {"entry_id", "origin"}:
                raise BoardSettingsError("invalid_board_settings")
            entry = next(
                (
                    row
                    for row in self.native.capture()
                    if row.entry_id == request["entry_id"] and not row.virtual
                ),
                None,
            )
            if entry is None:
                raise BoardSettingsError("board_settings_changed")
            await async_check_origin(request["origin"])
            admission()
            self.native.check_fence()
            return await self.snapshot(admission)
        if action == "set_startup":
            if type(request) is not dict or set(request) != {
                "revision",
                "baseline",
                "preferred_entry_id",
            }:
                raise BoardSettingsError("invalid_board_settings")
            state, receipt = await self.transaction.inspect(admission)
            if request["baseline"] != self.transaction.review_token(state, receipt):
                raise BoardSettingsError("board_settings_changed")
            rows = self.native.capture()
            if self.needs_recovery(state, receipt, rows):
                raise BoardSettingsError("board_save_recovery_required")
            note, note_revision, startup_current = await self.startup_admission(request, admission)
            target = request["preferred_entry_id"]
            advanced = state.select_startup(
                request["revision"],
                target,
                available={row.entry_id for row in rows if self.native.available(row.entry_id)},
                note_revision=note_revision,
            )

            def current():
                startup_current()
                if not note and not self.native.available(target):
                    raise BoardSettingsError("board_settings_changed")

            if advanced != state:
                await self.transaction.save(self.intent(state, advanced, rows, rows), current)
        elif action == "save":
            if type(request) is not dict or set(request) - {"hidden_entry_ids"} != {
                "revision",
                "preferred_entry_id",
                "appearances",
                "baseline",
                "native_before",
                "native_after",
            }:
                raise BoardSettingsError("invalid_board_settings")
            state, receipt = await self.transaction.inspect(admission)
            if request["baseline"] != self.transaction.review_token(state, receipt):
                raise BoardSettingsError("board_settings_changed")
            before, after = (
                native_boards(request["native_before"]),
                native_boards(request["native_after"]),
            )
            self.native.validate(after)
            note, note_revision, admission = await self.startup_admission(request, admission)
            proposed = state.edit(
                {key: request[key] for key in ("revision", "preferred_entry_id", "appearances")},
                {row.entry_id for row in before},
                hidden_entry_ids=request.get("hidden_entry_ids"),
                virtual_note_admitted=note,
                note_startup_revision=note_revision,
            )
            await self.transaction.save(self.intent(state, proposed, before, after), admission)
        elif action in ("finish", "keep_current"):
            if (
                type(request) is not dict
                or set(request) != {"baseline", "confirm"}
                or request["confirm"] is not True
            ):
                raise BoardSettingsError("invalid_board_settings")
            await self.transaction.recover(
                admission, token=request["baseline"], keep_current=action == "keep_current"
            )
        elif action != "read":
            raise BoardSettingsError("invalid_board_settings")
        result = await self.snapshot(admission)
        if action in ("save", "set_startup", "finish", "keep_current"):
            from .refresh_changes import changed

            changed(self.owner, "boards")
        return result
