"""Combined editor contract over the retained journal and injected native owners."""

from contextlib import nullcontext
from dataclasses import replace
from uuid import uuid4

from .attribution_store import NATIVE_ACTOR
from .domain.board_save import BoardSaveIntent, board_name, native_boards
from .domain.board_settings import (
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettingsError,
    identity,
    revision,
)
from .domain.configuration import InvalidOrigin
from .errors import CannotConnect


class BoardManagement:
    def __init__(self, owner, transaction, native, *, verify_note_startup=None, hass=None):
        self.owner, self.transaction, self.native = owner, transaction, native
        self.verify_note_startup = verify_note_startup
        self.hass = hass

    def _note_adapter(self, admission):
        from .note_playground import STORAGE_KEY

        target = self.hass.data.get(STORAGE_KEY) if self.hass is not None else None
        if target is None:
            raise BoardSettingsError("settings_unavailable")

        def current():
            admission()
            if self.hass.data.get(STORAGE_KEY) is not target:
                raise BoardSettingsError("settings_closed")

        current()
        return target, current

    async def _review(self, request, admission):
        state, receipt = await self.transaction.inspect(admission)
        if request["baseline"] != self.transaction.review_token(state, receipt):
            raise BoardSettingsError("board_settings_changed")
        rows = self.native.capture()
        if self.needs_recovery(state, receipt, rows):
            raise BoardSettingsError("board_save_recovery_required")
        return state, rows

    async def _save_target(self, request, admission):
        """Apply one reviewed profile or visibility edit, preserving all peer values."""
        if type(request) is not dict:
            raise BoardSettingsError("invalid_board_settings")
        entry = identity(request.get("entry_id"))
        is_note = entry == VIRTUAL_NOTE_STARTUP_ENTRY_ID
        fields = {"entry_id", "revision", "baseline"} | ({"target_revision"} if is_note else set())
        if set(request) not in (fields | {"profile"}, fields | {"visible"}):
            raise BoardSettingsError("invalid_board_settings")
        visible = request.get("visible")
        if "visible" in request and type(visible) is not bool:
            raise BoardSettingsError("invalid_board_settings")
        profile = request.get("profile")
        if visible is None:
            keys = {"appearance", "area_id"} | (set() if is_note else {"special_bit"})
            if (
                type(profile) is not dict
                or set(profile) - {"name"} != keys
                or profile["appearance"] not in ("Black", "White")
                or profile.get("special_bit", "Heart") not in ("Heart", "Degree")
            ):
                raise BoardSettingsError("invalid_board_settings")
            if "name" in profile:
                board_name(profile["name"])
            if profile["area_id"] is not None:
                identity(profile["area_id"])
        state, rows = await self._review(request, admission)
        if revision(request["revision"]) != state.revision:
            raise BoardSettingsError("stale_board_settings")
        if is_note:
            expected = request["target_revision"]
            if type(expected) is not int or expected < 0:
                raise BoardSettingsError("invalid_board_settings")
            target, current = self._note_adapter(admission)

            def check():
                current()
                if self.native.capture() != rows:
                    raise BoardSettingsError("board_settings_changed")

            if visible is not None:
                result = await self.commit_note_visibility(target, expected, visible, check)
            else:
                snapshot = await target.settings_snapshot()
                check()
                if snapshot["revision"] != expected:
                    raise BoardSettingsError("board_settings_changed")
                device, _area = note_device(rows)
                if device is None and (profile["area_id"] is not None or "name" in profile):
                    raise BoardSettingsError("board_settings_changed")
                after = tuple(
                    replace(
                        row,
                        note_area_id=profile["area_id"],
                        note_name=profile.get("name", row.note_name),
                    )
                    if row.virtual
                    else row
                    for row in rows
                )
                if after == rows and snapshot["profile"]["appearance"] == profile["appearance"]:
                    return
                self.native.validate(after)
                intent = replace(
                    self.intent(state, state, rows, after),
                    note_profile=(expected, profile["appearance"]),
                )
                await self.transaction.save(intent, current)
                self._changed_profile(target)
                return
            check()
            if not result["committed"]:
                raise BoardSettingsError("board_settings_changed")
            return

        original = next((row for row in rows if row.entry_id == entry), None)
        if original is None or (visible is None and not original.virtual):
            raise BoardSettingsError("board_settings_changed")
        after = rows
        if profile is not None:
            after = tuple(
                replace(
                    row,
                    name=profile.get("name", row.name),
                    area_id=profile["area_id"],
                    special_bit=profile["special_bit"],
                )
                if row == original
                else row
                for row in rows
            )
            self.native.validate(after)
        proposed = target_edit(state, rows, self.native, entry, visible, profile)
        if proposed != state or after != rows:
            await self.transaction.save(self.intent(state, proposed, rows, after), admission)
            from .refresh_changes import changed

            changed(self.owner, "boards")

    def _changed_profile(self, target):
        from .refresh_changes import changed

        target.target_presentation_epoch += 1
        changed(self.owner, "boards", "note_current")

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
        proposed = state.select_startup(str(state.revision), None, available=())
        return (
            self.owner.store,
            receipt,
            BoardSaveIntent(state, proposed, rows, rows, completed=True),
        )

    async def workspace(self, admission):
        try:
            target, current = self._note_adapter(admission)
            note = await target.settings_snapshot()
            current()
        except BoardSettingsError as error:
            if error.code != "settings_unavailable":
                raise
            note = None
        except OSError, ValueError:
            note = None
        admission()
        boards = await self.snapshot(admission)
        if note is not None:
            # Capture the native device on the same HA loop turn as the review token.
            current()
            captured = self.native.capture()
            device, area = note_device(captured)
            note = note | {
                "device_id": device,
                "profile": note["profile"] | {"area_id": area} | note_name(captured),
            }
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
        from .frontend_targets import workspace_routes

        state, receipt = await self.transaction.inspect(admission)
        rows, areas = self.native.capture(), self.native.areas()
        admission()
        recovery = self.needs_recovery(state, receipt, rows)
        self.owner.state, self.owner.ready = state, not recovery
        route = workspace_routes(self.hass) if self.hass is not None else None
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
                    **(
                        route(row.entry_id, row.virtual)
                        if route is not None and state.is_visible(row.entry_id)
                        else {}
                    ),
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
                    **(
                        {
                            "note": {
                                "appearance": receipt.note_profile[1],
                                "area_id": note_device(receipt.native_after)[1],
                                **note_name(receipt.native_after),
                            }
                        }
                        if receipt.note_profile is not None
                        else {"note_name": note_name(receipt.native_after)["name"]}
                        if receipt.rename is not None
                        and note_name(receipt.native_before) != note_name(receipt.native_after)
                        and note_name(receipt.native_after)
                        else {}
                    ),
                    "boards": [
                        {
                            **row.document(),
                            "appearance": dict(receipt.after.profiles).get(row.entry_id)
                            or getattr(self.native, "appearance", lambda _key: None)(row.entry_id)
                            or "Black",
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
            try:
                await async_check_origin(request["origin"])
            except InvalidOrigin:
                raise BoardSettingsError("invalid_origin") from None
            except CannotConnect:
                raise BoardSettingsError("address_unreachable") from None
            admission()
            self.native.check_fence()
            return {"entry_id": entry.entry_id, "tested_origin": request["origin"]}
        if action == "read_workspace":
            return await self.workspace(admission)
        if action == "save_target":
            await self._save_target(request, admission)
            return await self.workspace(admission)
        if action == "set_startup":
            if type(request) is not dict or set(request) != {
                "revision",
                "baseline",
                "preferred_entry_id",
            }:
                raise BoardSettingsError("invalid_board_settings")
            state, rows = await self._review(request, admission)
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
                if target is not None and not note and not self.native.available(target):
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
            state, rows = await self._review(request, admission)
            registry = {row.entry_id: row for row in rows}

            def reviewed_native(values):
                result = []
                for item in native_boards(values):
                    row = registry.get(item.entry_id)
                    if row is None or item.note_device_id is not None:
                        raise BoardSettingsError("board_settings_changed")
                    result.append(
                        replace(
                            item,
                            note_device_id=row.note_device_id,
                            note_area_id=row.note_area_id,
                            note_name=row.note_name,
                        )
                    )
                return tuple(result)

            before, after = (
                reviewed_native(request["native_before"]),
                reviewed_native(request["native_after"]),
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
            _, pending = await self.transaction.inspect(admission)
            note = None
            if pending is not None and pending.note_profile is not None and action == "finish":
                note, admission = self._note_adapter(admission)
                if not pending.completed:
                    metadata = await note.settings_snapshot()
                    admission()
                    if metadata["revision"] != pending.note_profile[0]:
                        raise BoardSettingsError("board_settings_changed")
            await self.transaction.recover(
                admission, token=request["baseline"], keep_current=action == "keep_current"
            )
            if note is not None:
                self._changed_profile(note)
        elif action != "read":
            raise BoardSettingsError("invalid_board_settings")
        # Return the reviewed targets with the preference under this same host
        # reservation. Another client can own the very next Settings request.
        if action == "set_startup":
            result = await self.workspace(admission)
        else:
            result = await self.snapshot(admission)
        if action in ("save", "set_startup", "finish", "keep_current"):
            from .refresh_changes import changed

            changed(self.owner, "boards")
        return result


def note_name(rows):
    return next(({"name": row.note_name} for row in rows if row.virtual and row.note_name), {})


def note_device(rows):
    """The two Playground devices share one config entry, never one Area."""
    return next(
        ((row.note_device_id, row.note_area_id) for row in rows if row.virtual), (None, None)
    )


def target_edit(state, rows, native, entry, visible, profile=None):
    """Use the same reviewed native target projection for browser and paired clients."""
    configured = {row.entry_id for row in rows}
    if entry not in configured:
        raise BoardSettingsError("board_settings_changed")
    hidden = set(state.hidden)
    if visible is True:
        hidden.discard(entry)
    elif visible is False:
        hidden.add(entry)
    profiles = dict(state.profiles)
    if profile is not None:
        profiles[entry] = profile["appearance"]
    return state.edit(
        {
            "revision": str(state.revision),
            "preferred_entry_id": state.preferred,
            "appearances": [
                {
                    "entry_id": key,
                    "appearance": profiles.get(key) or native.appearance(key) or "Black",
                }
                for key in sorted(configured)
            ],
        },
        configured,
        hidden_entry_ids=sorted(hidden),
    )
