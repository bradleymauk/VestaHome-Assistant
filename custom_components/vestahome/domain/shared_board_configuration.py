"""Explicit native configuration projection, independent of HA/device execution."""

from dataclasses import dataclass

from .board_provisioning import BoardProvisioning
from .shared_settings import SharedSettings, SharedSettingsError


@dataclass(frozen=True, slots=True, repr=False)
class SharedBoardConfiguration:
    name: str
    location: str
    endpoint: str
    appearance: str
    special_bit: str
    api_key: str | None
    enablement_token: str | None
    board_id: str = ""


def project(settings, provisioned, native):
    """No inferred IDs, old-key fallback, local HA area mutation or provider calls."""
    if (
        type(settings) is not SharedSettings
        or type(provisioned) is not BoardProvisioning
        or settings.context != provisioned.context
        or settings.document()["version"] != 2
    ):
        raise SharedSettingsError("shared_board_configuration_unavailable")
    board = next(
        (board for board, target in provisioned.bindings.items() if target == native), None
    )
    row = next((row for row in settings.document()["boards"] if row["board"] == board), None)
    if row is None:
        raise SharedSettingsError("shared_board_configuration_unavailable")
    return SharedBoardConfiguration(
        row["name"],
        row["location"],
        row["endpoint"],
        row["appearance"],
        row["special_bit"],
        provisioned.resolve(native, "local_api_key"),
        provisioned.resolve(native, "enablement_token"),
        row["board_id"],
    )
