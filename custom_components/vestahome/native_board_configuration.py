"""Admitted native Settings state and exact per-operation config-entry evidence."""

import asyncio
import hashlib
import json
import re

from .connected_settings_policy import SettingsFence
from .domain.board_settings import BoardSettingsError
from .domain.library import LibraryError, _identity
from .room_catalog import room_catalog
from .shared_board_application import PENDING
from .target_roster import resolve_coordinator

_MAX_RECEIPTS = 256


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


class NativeSettingsFence(SettingsFence):
    """Check the reviewed Library on the worker at claim and after asynchronous work."""

    def __init__(self, host, access, request, fence):
        super().__init__(access, fence)
        self.host = host
        self.collection = request["collection"]

    def check_access(self):
        return self.host.repository.require_collection(self.access, self.collection)

    async def verify(self, admission):
        admission()
        collection = await self.host._call(self.check_access)
        admission()
        return collection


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


class NativeBoardConfiguration:
    """The two physical operations have distinct codecs and independent journals."""

    def __init__(self, library, native):
        self.library, self.native = library, native

    async def state(self, fence, admission):
        library = self.library
        host, loader = fence.host, library.connected_board_settings

        def current():
            admission()
            if (
                library.connected_library is not host
                or library.connected_board_settings is not loader
                or library._stop_task is not None
                or library.service.backup_paused
                or library.board_configuration.backup_held
            ):
                raise LibraryError(self.unavailable)

        collection = await fence.verify(current)
        if library.shared_settings is None:
            if await loader.load_existing() is None:
                raise LibraryError("shared_settings_unavailable")
            current()
        settings = library.shared_settings
        shared = await settings.host.read(current)
        current()
        if library.shared_settings is not settings or shared.context[2] != collection:
            raise LibraryError("connected_library_changed")
        return shared, room_catalog(loader.rooms(), collection)

    def find(self, access, request, *, creating=False):
        """Validate the entire namespace before trusting even the first match."""
        found = None
        seen = set()
        for entry in self.native.entries():
            rows = getattr(entry, "options", {}).get(self.option, [])
            if type(rows) is not list or len(rows) > _MAX_RECEIPTS:
                raise LibraryError(self.unavailable)
            for row in rows:
                if len(seen) >= _MAX_RECEIPTS:
                    raise LibraryError(self.limit)
                try:
                    if type(row) is not dict or row.keys() != self.fields:
                        raise ValueError
                    _identity(row["operation"])
                    _identity(row["collection"])
                    if (
                        row["operation"] in seen
                        or row["status"] not in {"held", "ready"}
                        or entry.data.get("playground") is True
                        or not all(
                            type(row[key]) is str and re.fullmatch(r"[0-9a-f]{64}", row[key])
                            for key in self.hash_fields
                        )
                    ):
                        raise ValueError
                    self.validate_receipt(entry, row)
                except ValueError, TypeError, KeyError, AttributeError:
                    raise LibraryError(self.unavailable) from None
                seen.add(row["operation"])
                if row["operation"] == request["operation"]:
                    found = entry, row
        if found is not None:
            row = found[1]
            if (
                row["actor"] != access.actor.digest.hex()
                or row["collection"] != request["collection"]
            ):
                raise LibraryError("connected_unauthorized")
            if creating:
                raise LibraryError("shared_board_registry_changed")
        elif creating and len(seen) >= _MAX_RECEIPTS:
            raise LibraryError(self.limit)
        return found

    async def original(self, fence, request, admission, register_check, found):
        # The SQL/journal and health proofs may yield to another HA client.
        # Compare the entry identity and the exact evidence again before delivery.
        admission()
        proof = digest(found[1]) if found else None
        result = await self.resolve_original(
            fence.access, request, admission, register_check, found
        )
        await fence.verify(admission)
        current = self.find(fence.access, request)
        if (found is None) != (current is None) or (
            found and (current[0] is not found[0] or digest(current[1]) != proof)
        ):
            raise LibraryError("shared_board_registry_changed")
        return result

    def save_receipt(self, entry, receipt, *, hold=False):
        manager = self.native.hass.config_entries
        if manager.async_get_entry(entry.entry_id) is not entry:
            raise LibraryError("shared_board_registry_changed")
        rows = [
            row
            for row in entry.options.get(self.option, [])
            if row["operation"] != receipt["operation"]
        ]
        if len(rows) >= _MAX_RECEIPTS:
            raise LibraryError(self.limit)
        manager.async_update_entry(
            entry,
            options={
                **entry.options,
                self.option: [*rows, receipt],
                **({PENDING: True} if hold else {}),
            },
        )
