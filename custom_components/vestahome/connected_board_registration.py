"""Reviewed registration of HA-configured physical boards, without credential delivery."""

import hashlib
import json
from functools import partial
from uuid import UUID, uuid5

from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettings, SharedSettingsError
from .shared_board_registration_store import register


class ConnectedBoardRegistration:
    def __init__(self, owner):
        self.owner = owner

    def candidates(self, shared, bindings):
        context = shared.context
        current = shared.document()
        native = self.owner.capture()
        result = []
        for row in native:
            if row["native"] in bindings.native.values():
                continue
            profile = dict(
                board=str(uuid5(UUID(context[2]), "registration:" + row["native"])),
                **{key: value for key, value in row.items() if key != "native"},
            )
            proposal = current | dict(
                revision=str(shared.revision + 1),
                boards=sorted([*current["boards"], profile], key=lambda part: part["board"]),
            )
            try:
                SharedSettings(json.dumps(proposal).encode())
            except SharedSettingsError:
                # Duplicate identities/names must be resolved in normal HA setup,
                # never by repointing an existing shared board's binding.
                continue
            review = hashlib.sha256(
                json.dumps(
                    [context, shared.revision, native, profile],
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            result.append(dict(profile=profile, review=review))
        return sorted(result, key=lambda row: row["profile"]["board"])

    async def request(self, access, request, participant, shared, admission, fence, register_check):
        from .connected_settings_policy import SettingsFence

        if evaluate(access.principal, "ManageDevices", Resource("SharedSettings")) != "Allowed":
            raise LibraryError("connected_unauthorized")
        library = self.owner.library
        if (
            library.service.backup_paused
            or library.board_configuration.backup_held
            or library.board_configuration.pending is not None
        ):
            raise LibraryError("shared_settings_unavailable")
        private = library.board_provisioning.host
        candidates = self.candidates(shared, participant.bindings())
        if request["op"] == "board_settings_candidates":
            return dict(
                collection=shared.context[2], revision=str(shared.revision), candidates=candidates
            )
        candidate = next(
            (row for row in candidates if row["profile"]["board"] == request["board"]), None
        )
        if (
            not request["confirmed"]
            or candidate is None
            or candidate["review"] != request["review"]
            or request["revision"] != shared.revision
        ):
            raise LibraryError("shared_board_registry_changed")
        native = self.owner.capture()
        # Recompute against this exact capture before selecting the private native
        # identity. Neither native IDs nor bindings come from a request payload.
        if candidate not in self.candidates(shared, participant.bindings()):
            raise LibraryError("shared_board_registry_changed")
        target = next(
            row["native"]
            for row in native
            if str(uuid5(UUID(shared.context[2]), "registration:" + row["native"]))
            == request["board"]
        )

        def check_target():
            self.owner.current(lambda: None, shared.context, native)
            if (
                library.shared_settings is not participant
                or library.board_provisioning.host is not private
                or private.closed
                or private.paused
                or library.service.backup_paused
                or library.board_configuration.backup_held
                or library.board_configuration.pending is not None
            ):
                raise LibraryError("shared_settings_unavailable")

        def current():
            admission()
            check_target()

        register_check(check_target)
        participant.host.execution_epoch += 1
        private.execution_epoch += 1
        result = await participant.host._run(
            partial(
                register,
                participant.host.store,
                private.store,
                shared,
                candidate["profile"],
                target,
                frozenset(row["native"] for row in native),
                participant.zones | {shared.document()["quiet_hours"]["time_zone"]},
                request["operation"],
                "boards_" + access.actor.digest.hex(),
                SettingsFence(access, fence),
            ),
            current,
            fence,
            peer=private,
        )
        await private.load_bindings(
            frozenset(row["native"] for row in self.owner.capture()), admission
        )
        return result
