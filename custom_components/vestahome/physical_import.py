"""Retained own-source import into native HA configuration and existing bindings."""

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from functools import partial
from uuid import UUID, uuid4, uuid5

from .connected_settings_policy import SettingsFence
from .domain.board_settings import BoardSettingsError
from .domain.hardware_identity import identity_key
from .domain.library import LibraryError, _identity
from .physical_import_diagnostics import ImportTrace
from .physical_import_wire import profile as validate_profile
from .room_catalog import room_catalog
from .shared_board_application import PENDING
from .shared_board_registration_store import register
from .target_roster import resolve_coordinator

OPTION = "physical_import_receipts"
_FLOW_INPUTS = {}


@dataclass(frozen=True, slots=True, repr=False)
class _FlowInput:
    hass: object
    admission: object
    payload: dict


def reserve_flow(hass, admission, payload):
    """Keep secrets/callbacks out of HA's JSON-visible flow context."""
    if len(_FLOW_INPUTS) >= 32:
        raise LibraryError("physical_import_limit")
    permit = str(uuid4())
    _FLOW_INPUTS[permit] = _FlowInput(hass, admission, payload)
    return permit


def take_flow(hass, permit):
    if type(permit) is not str:
        return None
    value = _FLOW_INPUTS.pop(permit, None)
    return value if value is not None and value.hass is hass else None


def release_flow(permit):
    _FLOW_INPUTS.pop(permit, None)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def configuration_admission(library, access, admission, register_check):
    """Mirror the existing authority epoch on-loop between fresh worker checks."""
    store, authority = access.authority.store, access.authority
    epoch = store.execution_epoch

    def authority_current():
        if (
            library.connected_library.authority is not authority
            or authority.store is not store
            or store.execution_epoch != epoch
            or store.snapshot is None
            or store.snapshot["revision"] != access.revision
        ):
            raise LibraryError("connected_policy_changed")

    register_check(authority_current)

    def current():
        admission()
        authority_current()

    return current


def native_owner(native, admission):
    from .board_settings_host import DATA_KEY

    owner = getattr(native.hass, "data", {}).get(DATA_KEY)
    if (
        owner is None
        or owner.closed
        or owner.management is None
        or owner.management.native is not native
    ):
        raise LibraryError("native_board_edit_unavailable")

    def current():
        admission()
        if native.hass.data.get(DATA_KEY) is not owner or owner.closed:
            raise LibraryError("native_board_edit_unavailable")

    return owner, current


async def native_healthy(native, admission):
    try:
        owner, current = native_owner(native, admission)
        observed = None

        async def inspect():
            nonlocal observed
            observed = asyncio.current_task()
            return await owner.management.snapshot(current)

        async with asyncio.timeout(30):
            while True:
                while owner.busy:
                    await asyncio.shield(owner._pending)
                    current()
                snapshot = await owner.run_management(inspect, current)
                current()
                # Completion of the retained read can wake another management
                # request first. Only the latest operation can prove readiness.
                if owner._pending is observed:
                    return snapshot["recovery"] is None
    except BoardSettingsError, TimeoutError:
        return False


def ready_target(owner, entry, target, product):
    """Physical imports and edits require the same live, fully applied binding."""
    binding = owner.library.board_provisioning.host.current_bindings()
    if (
        owner.native.hass.config_entries.async_get_entry(entry.entry_id) is not entry
        or entry.options.get(PENDING) is not None
        or entry.data.get("product", "Flagship") != product
        or binding.native.get(target) != entry.entry_id
    ):
        return None
    return resolve_coordinator(
        owner.library.connected_library.publications.resolve, entry.entry_id, product
    )


async def ready_binding(owner, entry, target, product, admission, register_check):
    """A reload while native health is pending must not certify a different owner."""
    coordinator = ready_target(owner, entry, target, product)
    if coordinator is None or not await native_healthy(owner.native, admission):
        return None
    admission()
    if ready_target(owner, entry, target, product) is not coordinator:
        return None
    binding = owner.library.board_provisioning.host.current_bindings()

    def current():
        if (
            owner.library.board_provisioning.host.current_bindings() is not binding
            or ready_target(owner, entry, target, product) is not coordinator
        ):
            raise LibraryError("shared_board_registry_changed")

    register_check(current)
    return binding


def ready_delivery(native, result, register_check):
    """Do not deliver ready after another native operation/recovery has started."""
    if result["status"] == "ready":
        owner, same_owner = native_owner(native, lambda: None)

        def current():
            same_owner()
            if owner.busy or not owner.ready:
                raise LibraryError("native_board_edit_unavailable")

        register_check(current)
    return result


class PhysicalBoardImport:
    """No startup replay, native credential overwrite, activation or automatic repair."""

    def __init__(self, library, native):
        self.library, self.native = library, native

    def receipts(self):
        rows = []
        for entry in self.native.entries():
            receipts = getattr(entry, "options", {}).get(OPTION, [])
            if type(receipts) is not list or len(receipts) > 256:
                raise LibraryError("physical_import_unavailable")
            for receipt in receipts:
                if type(receipt) is not dict or set(receipt) != {
                    "operation",
                    "actor",
                    "fingerprint",
                    "profile",
                    "target",
                    "status",
                    "collection",
                }:
                    raise LibraryError("physical_import_unavailable")
                try:
                    _identity(receipt["operation"])
                    _identity(receipt["collection"])
                    if receipt["target"] is not None:
                        _identity(receipt["target"])
                    if (
                        receipt["status"] not in {"held", "ready"}
                        or type(receipt["actor"]) is not str
                        or re.fullmatch(r"[0-9a-f]{64}", receipt["actor"]) is None
                        or validate_profile(receipt["profile"]) != receipt["profile"]
                        or receipt["fingerprint"] != digest(receipt["profile"])
                        or entry.data.get("playground") is True
                        or identity_key(entry.data.get("board_id", ""))
                        != identity_key(receipt["profile"]["board_id"])
                    ):
                        raise ValueError
                except Exception:
                    raise LibraryError("physical_import_unavailable") from None
                rows.append((entry, receipt))
        if len(rows) > 256:
            raise LibraryError("physical_import_limit")
        return rows

    async def original(self, access, request, admission, register_check):
        matches = [
            (entry, row)
            for entry, row in self.receipts()
            if row["operation"] == request["operation"]
        ]
        if len(matches) > 1:
            raise LibraryError("physical_import_unavailable")
        if not matches:
            return self.result(request, "unknown", None, None)
        entry, row = matches[0]
        if row["actor"] != access.actor.digest.hex() or row["collection"] != request["collection"]:
            raise LibraryError("connected_unauthorized")
        status = "held"
        product = row["profile"].get("device_type", "Flagship")
        if (
            row["status"] == "ready"
            and await ready_binding(self, entry, row["target"], product, admission, register_check)
            is not None
        ):
            status = "ready"
        return self.result(request, status, row["target"], row["profile"])

    @staticmethod
    def result(request, status, target, profile):
        return dict(
            collection=request["collection"],
            operation=request["operation"],
            status=status,
            target=target,
            profile=profile,
        )

    async def state(self, access, request, admission):
        library = self.library
        admission()
        if (
            access.actor.controller
            or library._stop_task is not None
            or library.service.backup_paused
            or library.board_configuration.backup_held
        ):
            raise LibraryError("physical_import_unavailable")
        host = library.connected_library
        await host._call(access.check)
        policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
        if policy["collection"] != request["collection"]:
            raise LibraryError("connected_library_changed")
        loader = library.connected_board_settings
        if library.shared_settings is None and await loader.load_existing() is None:
            raise LibraryError("shared_settings_unavailable")
        shared = await library.shared_settings.host.read(admission)
        admission()
        if shared.context[2] != request["collection"]:
            raise LibraryError("connected_library_changed")
        return shared, room_catalog(loader.rooms(), request["collection"])

    def review(self, access, request, shared, rooms):
        source = request["profile"]
        native = tuple(self.native.capture())
        matched = [
            row
            for row in native
            if not row.virtual and identity_key(row.board_id) == identity_key(source["board_id"])
        ]
        if len(matched) > 1:
            raise LibraryError("physical_import_collision")
        profile = dict(source)
        mode = "associate" if matched else "create"
        room = source["room"]
        if matched:
            selected = matched[0]
            if selected.product != source.get("device_type", "Flagship"):
                raise LibraryError("physical_import_collision")
            catalog = {row["id"]: row for row in rooms["rooms"]}
            current = next(
                row
                for row in self.library.connected_board_settings.capture()
                if row["native"] == selected.entry_id
            )
            profile = {key: current[key] for key in source if key not in {"room", "room_selection"}}
            profile["room"] = (
                None
                if selected.area_id is None
                else dict(id=selected.area_id, revision=rooms["revision"])
            )
            profile["room_selection"] = "none" if selected.area_id is None else "selected"
            if selected.area_id is not None and selected.area_id not in catalog:
                raise LibraryError("shared_board_registry_changed")
        else:
            for row in native:
                if not row.virtual and (
                    row.name.casefold() == source["name"].casefold()
                    or row.origin == source["endpoint"]
                ):
                    raise LibraryError("physical_import_collision")
            if source["room_selection"] == "unresolved":
                matches = [
                    row
                    for row in rooms["rooms"]
                    if row["name"].strip().casefold() == source["location"].strip().casefold()
                ]
                if len(matches) == 1:
                    room = dict(id=matches[0]["id"], revision=rooms["revision"])
                    profile["room_selection"] = "selected"
            elif source["room_selection"] == "none":
                profile["location"] = "Not set"
            if room is not None:
                selected = next((row for row in rooms["rooms"] if row["id"] == room["id"]), None)
                if selected is None or room["revision"] != rooms["revision"]:
                    raise LibraryError("shared_board_registry_changed")
                profile["location"] = selected["name"]
            profile["room"] = room
        validate_profile(profile)
        requires_room = mode == "create" and profile["room_selection"] == "unresolved"
        review = digest(
            [
                access.actor.digest.hex(),
                access.revision,
                request["collection"],
                request["operation"],
                shared.document(),
                [row.document() for row in native],
                rooms,
                profile,
                mode,
            ]
        )
        return dict(
            collection=request["collection"],
            operation=request["operation"],
            mode=mode,
            review=review,
            profile=profile,
            rooms=rooms,
            requires_room=requires_room,
        )

    async def request(self, access, request, admission, fence, register_check=lambda _check: None):
        trace = ImportTrace()

        def guarded(check):
            def current():
                try:
                    check()
                except Exception as error:
                    trace.failure(error, delivery=True)
                    raise

            register_check(current)

        try:
            return await self._request(access, request, admission, fence, guarded, trace)
        except Exception as error:
            trace.failure(error)
            raise

    async def _request(self, access, request, admission, fence, register_check, trace):
        admission = configuration_admission(self.library, access, admission, register_check)
        shared, rooms = await self.state(access, request, admission)
        trace.phase = "original"
        if request["op"] == "physical_board_import_original":
            result = await self.original(access, request, admission, register_check)
            await self.library.connected_library._call(access.check)
            admission()
            if await self.original(access, request, admission, register_check) != result:
                raise LibraryError("shared_board_registry_changed")
            return ready_delivery(self.native, result, register_check)
        prior = await self.original(access, request, admission, register_check)
        if prior["status"] != "unknown":
            if request["op"] != "physical_board_import_commit":
                raise LibraryError("physical_import_operation_exists")
            row = next(
                row for _entry, row in self.receipts() if row["operation"] == request["operation"]
            )
            if row["fingerprint"] != digest(request["profile"]):
                raise LibraryError("physical_import_operation_mismatch")
            return ready_delivery(self.native, prior, register_check)
        trace.phase = "native_health"
        if not await native_healthy(self.native, admission):
            raise LibraryError("physical_import_recovery_required")
        trace.phase = "review"
        reviewed = self.review(access, request, shared, rooms)
        if request["op"] == "physical_board_import_review":
            epoch = self.library.shared_settings.host.execution_epoch
            await self.library.connected_library._call(access.check)
            admission()
            if (
                epoch != self.library.shared_settings.host.execution_epoch
                or self.review(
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
            if len(json.dumps(dict(version=2, result=reviewed)).encode()) > 262144:
                raise LibraryError("physical_import_limit")
            return reviewed
        if (
            reviewed["review"] != request["review"]
            or reviewed["profile"] != request["profile"]
            or reviewed["requires_room"]
        ):
            raise LibraryError("shared_board_registry_changed")
        if (reviewed["mode"] == "associate") != (request["credential"] is None):
            raise LibraryError("invalid_library_request")
        application = self.library.board_configuration
        trace.phase = "receipt_capacity"
        if len(self.receipts()) >= 256:
            raise LibraryError("physical_import_limit")

        async def exclusive():
            async with self.library.connected_board_settings.gate:
                return await self.commit(
                    access, request, reviewed, shared, admission, fence, register_check, trace
                )

        trace.phase = "native_admission"
        result = await application.run_owned(exclusive)
        if result["status"] == "ready":
            # Verify after returning from the retained task: a queued metadata
            # read may have acquired native management during that handoff.
            trace.phase = "delivery_verification"
            result = await self.original(access, request, admission, register_check)
        return ready_delivery(self.native, result, register_check)

    async def commit(
        self, access, request, reviewed, shared, admission, fence, register_check, trace
    ):
        trace.phase = "commit_review"
        library, profile = self.library, request["profile"]
        host, loader = library.connected_library, library.connected_board_settings
        await host._call(access.check)
        admission()
        current, rooms = await self.state(access, request, admission)
        if current != shared or self.review(access, request, current, rooms) != reviewed:
            raise LibraryError("shared_board_registry_changed")
        receipt = dict(
            collection=request["collection"],
            operation=request["operation"],
            actor=access.actor.digest.hex(),
            fingerprint=digest(profile),
            profile=profile,
            target=None,
            status="held",
        )
        trace.phase = "retain_original"
        if reviewed["mode"] == "create":
            baseline = tuple(self.native.capture())

            def creating():
                admission()
                if (
                    tuple(self.native.capture()) != baseline
                    or room_catalog(loader.rooms(), request["collection"]) != rooms
                ):
                    raise LibraryError("shared_board_registry_changed")

            entry = await self.create_native(request, receipt, creating)
        else:
            entry = next(
                entry
                for entry in self.native.entries()
                if identity_key(entry.data.get("board_id", "")) == identity_key(profile["board_id"])
            )
            self.save_receipt(entry, receipt)
        trace.retained = True
        # Every effect is now discoverable by actor/operation in the native entry.
        # Failures retain that explicit hold and never replay the creation.
        try:
            trace.phase = "registration"
            await host._call(access.check)
            admission()
            if reviewed["mode"] == "create":
                from .board_native import apply_initial_settings

                apply_initial_settings(self.native.hass, entry)
                await self.seal_initial(entry, profile, admission)
            native = loader.capture()
            row = next(row for row in native if row["native"] == entry.entry_id)
            settings, private = library.shared_settings, library.board_provisioning.host
            observed = tuple(self.native.capture())
            native_entries = tuple(self.native.entries())

            def unchanged():
                if (
                    tuple(self.native.capture()) != observed
                    or room_catalog(loader.rooms(), request["collection"]) != rooms
                    or library.shared_settings is not settings
                    or library.board_provisioning.host is not private
                    or any(
                        self.native.hass.config_entries.async_get_entry(part.entry_id) is not part
                        for part in native_entries
                    )
                ):
                    raise LibraryError("shared_board_registry_changed")

            register_check(unchanged)
            binding = private.current_bindings()
            target = next(
                (board for board, key in binding.native.items() if key == entry.entry_id), None
            )
            if target is None:
                settings.host.execution_epoch += 1
                private.execution_epoch += 1
                target = str(uuid5(UUID(shared.context[2]), "registration:" + entry.entry_id))
                portable = dict(
                    board=target, **{key: value for key, value in row.items() if key != "native"}
                )
                await settings.host._run(
                    partial(
                        register,
                        settings.host.store,
                        private.store,
                        shared,
                        portable,
                        entry.entry_id,
                        frozenset(part["native"] for part in native),
                        settings.zones | {shared.document()["quiet_hours"]["time_zone"]},
                        request["operation"],
                        "boards_" + access.actor.digest.hex(),
                        SettingsFence(access, fence),
                        credential=request["credential"] if reviewed["mode"] == "create" else None,
                    ),
                    admission,
                    fence,
                    peer=private,
                )
                await private.load_bindings(
                    frozenset(part["native"] for part in loader.capture()), admission
                )
            receipt = receipt | dict(target=target)
            self.save_receipt(entry, receipt)
            await host._call(access.check)
            admission()
            if reviewed["mode"] == "create":
                options = dict(entry.options)
                options.pop(PENDING, None)
                self.native.hass.config_entries.async_update_entry(entry, options=options)
                if not await self.native.hass.config_entries.async_reload(entry.entry_id):
                    raise LibraryError("physical_import_unavailable")
            admission()
            product = profile.get("device_type", "Flagship")
            coordinator = ready_target(self, entry, target, product)
            if coordinator is None:
                raise LibraryError("physical_import_unavailable")
            await host._call(access.check)
            admission()
            if ready_target(self, entry, target, product) is not coordinator:
                raise LibraryError("physical_import_unavailable")
            self.save_receipt(entry, receipt | dict(status="ready"))
            changes = getattr(library, "refresh_changes", None)
            if changes is not None:
                changes.notify(("boards", "library"))
            return self.result(request, "ready", target, profile)
        except Exception as error:
            trace.failure(error)
            if reviewed["mode"] == "create":
                if self.native.hass.config_entries.async_get_entry(entry.entry_id) is entry:
                    self.native.hass.config_entries.async_update_entry(
                        entry, options={**entry.options, PENDING: True}
                    )
            return self.result(request, "held", receipt["target"], profile)

    def save_receipt(self, entry, receipt):
        manager = self.native.hass.config_entries
        if manager.async_get_entry(entry.entry_id) is not entry:
            raise LibraryError("shared_board_registry_changed")
        rows = list(entry.options.get(OPTION, []))
        rows = [row for row in rows if row["operation"] != receipt["operation"]]
        if len(rows) >= 256:
            raise LibraryError("physical_import_limit")
        manager.async_update_entry(entry, options={**entry.options, OPTION: [*rows, receipt]})

    async def seal_initial(self, entry, profile, admission):
        """Retain native lost-write recovery evidence before releasing the setup hold."""
        owner, current = native_owner(self.native, admission)

        async def seal():
            manager = owner.management
            snapshot = await manager.snapshot(current)
            if snapshot["recovery"] is not None:
                raise BoardSettingsError("board_save_recovery_required")
            rows = self.native.capture()
            return await manager.dispatch(
                "save",
                dict(
                    revision=snapshot["revision"],
                    preferred_entry_id=snapshot["preferred_entry_id"],
                    baseline=snapshot["baseline"],
                    appearances=[
                        dict(
                            entry_id=row["entry_id"],
                            appearance=profile["appearance"]
                            if row["entry_id"] == entry.entry_id
                            else row["appearance"] or "Black",
                        )
                        for row in snapshot["boards"]
                    ],
                    native_before=[row.document() for row in rows],
                    native_after=[row.document() for row in rows],
                ),
                current,
            )

        await owner.run_management(seal, current)

    async def create_native(self, request, receipt, admission):
        manager = self.native.hass.config_entries
        permit = reserve_flow(
            self.native.hass,
            admission,
            dict(profile=request["profile"], credential=request["credential"], receipt=receipt),
        )
        try:
            result = await manager.flow.async_init(
                "vestahome",
                context={"source": "import", "vestahome_import_permit": permit},
                data=None,
            )
        finally:
            release_flow(permit)
        entry = result.get("result")
        if (
            result.get("type") != "create_entry"
            or entry is None
            or manager.async_get_entry(entry.entry_id) is not entry
        ):
            raise LibraryError("physical_import_unavailable")
        return entry
