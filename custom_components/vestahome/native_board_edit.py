"""Admin complete native edits with actor-bound phase evidence and original lookup."""

import re
from dataclasses import replace
from functools import partial

from .board_settings_host import DATA_KEY
from .domain.library import LibraryError, _identity
from .domain.shared_board_configuration import SharedBoardConfiguration
from .physical_import import configuration_admission, digest, native_healthy, ready_delivery
from .room_catalog import room_catalog
from .shared_board_application import PENDING, apply_entry

OPTION = "native_board_edit_receipts"


class NativeBoardEdit:
    """Portable SQL success alone never means native application succeeded."""

    def __init__(self, library, native):
        self.library, self.native = library, native

    async def state(self, access, request, admission):
        library = self.library
        admission()
        if (
            library._stop_task is not None
            or library.service.backup_paused
            or library.board_configuration.backup_held
        ):
            raise LibraryError("native_board_edit_unavailable")
        host, loader = library.connected_library, library.connected_board_settings
        await host._call(access.check)
        policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
        if request["collection"] != policy["collection"]:
            raise LibraryError("connected_library_changed")
        if library.shared_settings is None and await loader.load_existing() is None:
            raise LibraryError("shared_settings_unavailable")
        shared = await library.shared_settings.host.read(admission)
        if shared.context[2] != request["collection"]:
            raise LibraryError("connected_library_changed")
        return shared, room_catalog(loader.rooms(), request["collection"])

    def find(self, access, request):
        matches = []
        total = 0
        for entry in self.native.entries():
            rows = getattr(entry, "options", {}).get(OPTION, [])
            if type(rows) is not list or len(rows) > 256:
                raise LibraryError("native_board_edit_unavailable")
            for row in rows:
                total += 1
                if total > 256:
                    raise LibraryError("native_board_edit_limit")
                if type(row) is not dict or set(row) != {
                    "operation",
                    "actor",
                    "collection",
                    "fingerprint",
                    "target",
                    "status",
                    "native_only",
                    "revision",
                    "profile_hash",
                }:
                    raise LibraryError("native_board_edit_unavailable")
                try:
                    for key in ("operation", "collection", "target"):
                        _identity(row[key])
                    if row["status"] not in {"held", "ready"} or any(
                        type(row[key]) is not str or re.fullmatch(r"[0-9a-f]{64}", row[key]) is None
                        for key in ("actor", "fingerprint", "profile_hash")
                    ):
                        raise ValueError
                    if (
                        type(row["native_only"]) is not bool
                        or type(row["revision"]) is not int
                        or not 1 <= row["revision"] <= 2**63 - 1
                    ):
                        raise ValueError
                except Exception:
                    raise LibraryError("native_board_edit_unavailable") from None
                if row["operation"] == request["operation"]:
                    matches.append((entry, row))
        if len(matches) > 1:
            raise LibraryError("native_board_edit_unavailable")
        if not matches:
            return None
        entry, row = matches[0]
        if row["actor"] != access.actor.digest.hex() or row["collection"] != request["collection"]:
            raise LibraryError("connected_unauthorized")
        return entry, row

    def review(self, access, request, shared, rooms):
        if request["revision"] != shared.revision:
            raise LibraryError("stale_shared_settings")
        profile = dict(request["profile"])
        old = next(
            (row for row in shared.document()["boards"] if row["board"] == profile["board"]), None
        )
        if (
            old is None
            or old["board_id"] != profile["board_id"]
            or old["device_type"] != profile["device_type"]
        ):
            raise LibraryError("shared_board_changed")
        target = self.library.board_provisioning.host.current_bindings().native.get(
            profile["board"]
        )
        native = tuple(self.native.capture())
        selected = next(
            (
                row
                for row in native
                if row.entry_id == target
                and not row.virtual
                and row.board_id == profile["board_id"]
                and row.product == profile["device_type"]
            ),
            None,
        )
        coordinator = self.library.connected_library.publications.resolve(target)
        if selected is None or coordinator is None or coordinator.closed:
            raise LibraryError("shared_board_unavailable")
        if request.get("expected_name", selected.name) != selected.name:
            raise LibraryError("shared_board_registry_changed")
        room = request["room"]
        prefill = room == "current"
        if prefill:
            # Prefill reads the actual device assignment. Portable display labels
            # and entity overrides cannot identify its native Room.
            if profile != old:
                raise LibraryError("shared_board_changed")
            profile["name"] = selected.name
            room = (
                None
                if selected.area_id is None
                else dict(id=selected.area_id, revision=rooms["revision"])
            )
        if room is None:
            profile["location"] = "Not set"
        else:
            current = next((row for row in rooms["rooms"] if row["id"] == room["id"]), None)
            if current is None or room["revision"] != rooms["revision"]:
                raise LibraryError("shared_board_registry_changed")
            # A native label can exceed the portable profile's 100-character
            # bound. Keep the existing bounded profile readable for prefill;
            # normal reviewed commits still reject that canonical long label.
            if not prefill or len(current["name"].encode("utf-16-le")) <= 200:
                profile["location"] = current["name"]
        # Reuse the complete profile validator after canonicalizing the Room name.
        from .domain.shared_board_profiles import validate_profiles

        validate_profiles([profile])
        proposed = tuple(
            replace(
                row,
                name=profile["name"],
                special_bit=profile["special_bit"],
                area_id=None if room is None else room["id"],
                origin=profile["endpoint"],
            )
            if row.entry_id == target
            else row
            for row in native
        )
        self.native.validate(proposed)
        token = digest(
            [
                access.actor.digest.hex(),
                access.revision,
                request["collection"],
                request["operation"],
                shared.document(),
                [row.document() for row in native],
                rooms,
                profile,
                room,
            ]
        )
        return dict(
            collection=request["collection"],
            operation=request["operation"],
            revision=str(shared.revision),
            review=token,
            profile=profile,
            room=room,
            rooms=rooms,
        )

    async def original(self, access, request, admission):
        found = self.find(access, request)
        result = dict(
            collection=request["collection"],
            operation=request["operation"],
            status="unknown",
            settings=None,
        )
        if found is None:
            return result
        entry, receipt = found
        result["status"] = "held"
        participant = self.library.shared_settings.host
        if receipt["native_only"]:
            shared = await participant._run(
                partial(participant.store._native_edit_revision, receipt["revision"]), admission
            )
        else:
            shared = await participant.lookup(
                request["operation"], "boards_" + access.actor.digest.hex(), admission
            )
        if shared is None or receipt["status"] != "ready" or entry.options.get(PENDING) is not None:
            return result
        profile = next(
            (row for row in shared.document()["boards"] if row["board"] == receipt["target"]), None
        )
        if (
            profile is None
            or digest(profile) != receipt["profile_hash"]
            or shared.revision != receipt["revision"] + (not receipt["native_only"])
        ):
            raise LibraryError("native_board_edit_unavailable")
        bindings = self.library.board_provisioning.host.current_bindings()
        coordinator = self.library.connected_library.publications.resolve(entry.entry_id)
        if (
            bindings.native.get(receipt["target"]) != entry.entry_id
            or coordinator is None
            or coordinator.closed
            or getattr(coordinator, "virtual", False)
        ):
            return result
        if not await native_healthy(self.native, admission):
            return result
        result.update(
            status="ready",
            settings=dict(
                collection=request["collection"],
                snapshot=shared.document(),
                available=sorted(bindings.available),
            ),
        )
        return result

    async def request(self, access, request, admission, fence, register_check):
        admission = configuration_admission(self.library, access, admission, register_check)
        if request["op"].startswith(("native_board_edit_visibility_", "native_board_edit_name_")):
            from .connected_board_target_edit import request_target_edit

            return await request_target_edit(
                self, access, request, admission, fence, register_check
            )
        shared, rooms = await self.state(access, request, admission)
        if request["op"] == "native_board_edit_original":
            result = await self.original(access, request, admission)
            await self.library.connected_library._call(access.check)
            admission()
            return ready_delivery(self.native, result, register_check)
        found = self.find(access, request)
        fingerprint = digest([request["revision"], request["profile"], request["room"]])
        if found is not None:
            if found[1]["fingerprint"] != fingerprint:
                raise LibraryError("shared_settings_operation_mismatch")
            return ready_delivery(
                self.native, await self.original(access, request, admission), register_check
            )
        if not await native_healthy(self.native, admission):
            raise LibraryError("native_board_edit_recovery_required")
        if (
            await self.library.shared_settings.host.lookup(
                request["operation"], "boards_" + access.actor.digest.hex(), admission
            )
            is not None
        ):
            raise LibraryError("shared_settings_operation_mismatch")
        reviewed = self.review(access, request, shared, rooms)
        if request["op"] == "native_board_edit_review":
            await self.library.connected_library._call(access.check)
            admission()
            if (
                self.review(
                    access,
                    request,
                    shared,
                    room_catalog(
                        self.library.connected_board_settings.rooms(), request["collection"]
                    ),
                )
                != reviewed
            ):
                raise LibraryError("shared_board_registry_changed")
            return reviewed
        if request["profile"] != reviewed["profile"] or request["review"] != reviewed["review"]:
            raise LibraryError("shared_board_registry_changed")

        async def exclusive():
            async with self.library.connected_board_settings.gate:
                return await self.commit(
                    access, request, shared, reviewed, admission, fence, register_check
                )

        return await self.library.board_configuration.run_owned(exclusive)

    def save(self, entry, receipt, *, hold=False):
        manager = self.native.hass.config_entries
        if manager.async_get_entry(entry.entry_id) is not entry:
            raise LibraryError("shared_board_registry_changed")
        rows = list(entry.options.get(OPTION, []))
        rows = [row for row in rows if row["operation"] != receipt["operation"]]
        if len(rows) >= 256:
            raise LibraryError("native_board_edit_limit")
        manager.async_update_entry(
            entry,
            options={
                **entry.options,
                OPTION: [*rows, receipt],
                **({PENDING: True} if hold else {}),
            },
        )

    async def commit(self, access, request, shared, reviewed, admission, fence, register_check):
        library, loader = self.library, self.library.connected_board_settings
        host, settings = library.connected_library, library.shared_settings
        current, rooms = await self.state(access, request, admission)
        if current != shared or self.review(access, request, current, rooms) != reviewed:
            raise LibraryError("shared_board_registry_changed")
        target = library.board_provisioning.host.current_bindings().native[
            request["profile"]["board"]
        ]
        entry = self.native.hass.config_entries.async_get_entry(target)
        native_owner = self.native.hass.data.get(DATA_KEY)
        if native_owner is None or native_owner.management is None or native_owner.closed:
            raise LibraryError("native_board_edit_unavailable")
        before = tuple(self.native.capture())
        # Authenticate a changed endpoint using the existing native key before
        # recording an edit or changing either owner. Never receive a new key here.
        with self.native.fence():
            await self.native.verify_changes(
                before,
                tuple(
                    replace(row, origin=request["profile"]["endpoint"])
                    if row.entry_id == target
                    else row
                    for row in before
                ),
                admission,
            )
        await host._call(access.check)
        admission()
        if (
            tuple(self.native.capture()) != before
            or self.review(
                access, request, shared, room_catalog(loader.rooms(), request["collection"])
            )
            != reviewed
        ):
            raise LibraryError("shared_board_registry_changed")
        receipt = dict(
            operation=request["operation"],
            actor=access.actor.digest.hex(),
            collection=request["collection"],
            fingerprint=digest([request["revision"], request["profile"], request["room"]]),
            target=request["profile"]["board"],
            status="held",
            revision=request["revision"],
            profile_hash=digest(request["profile"]),
            native_only=next(
                row
                for row in shared.document()["boards"]
                if row["board"] == request["profile"]["board"]
            )
            == request["profile"],
        )
        stage = ["shared"]
        expected = [before]
        shared_epoch = [settings.host.execution_epoch]

        def native_current():
            if (
                self.native.hass.config_entries.async_get_entry(target) is not entry
                or room_catalog(loader.rooms(), request["collection"]) != rooms
                or library.shared_settings is not settings
                or (
                    (receipt["native_only"] or stage[0] != "shared")
                    and settings.host.execution_epoch != shared_epoch[0]
                )
                or (stage[0] != "applying" and tuple(self.native.capture()) != expected[0])
            ):
                raise LibraryError("shared_board_registry_changed")

        register_check(native_current)
        self.save(entry, receipt, hold=True)
        try:
            if receipt["native_only"]:
                from .connected_settings_policy import SettingsFence

                await host._call(SettingsFence(access, fence).claim)
                admission()
            else:
                await loader.change(
                    access,
                    dict(
                        op="board_settings_update",
                        operation=request["operation"],
                        revision=request["revision"],
                        profile=request["profile"],
                        confirmed=True,
                    ),
                    settings,
                    shared,
                    admission,
                    fence,
                    register_check,
                )
            shared_epoch[0] = settings.host.execution_epoch
            stage[0] = "applying"
            profile = request["profile"]
            proposed = SharedBoardConfiguration(
                profile["name"],
                profile["location"],
                profile["endpoint"],
                profile["appearance"],
                profile["special_bit"],
                None,
                None,
                profile["board_id"],
            )

            async def apply():
                transaction = native_owner.management.transaction
                execute = transaction.execute

                async def authorized(call):
                    result = await execute(call)
                    await host._call(access.check)
                    admission()
                    return result

                transaction.execute = authorized
                try:
                    return await apply_entry(
                        self.native.hass,
                        native_owner.management,
                        target,
                        proposed,
                        admission,
                        metadata_only=True,
                        room=None if request["room"] is None else request["room"]["id"],
                        reviewed=before,
                    )
                finally:
                    transaction.execute = execute

            outcome = await native_owner.run_management(apply, admission)
            if outcome != "applied":
                raise LibraryError("native_board_edit_unavailable")
            expected[0] = tuple(self.native.capture())
            stage[0] = "ready"
            await host._call(access.check)
            admission()
            self.save(entry, receipt | dict(status="ready"))
            changes = getattr(library, "refresh_changes", None)
            if changes is not None:
                changes.notify(("boards", "library"))
            return ready_delivery(
                self.native, await self.original(access, request, admission), register_check
            )
        except Exception:
            self.save(entry, receipt, hold=True)
            return dict(
                collection=request["collection"],
                operation=request["operation"],
                status="held",
                settings=None,
            )
