"""Synthetic HA metadata/REST transport boundary; all editor logic is product code."""

from custom_components.vestahome.domain.board_save import NativeBoardSettings
from custom_components.vestahome.domain.board_settings import BoardSettingsError


class ReviewBoards:
    def __init__(self):
        self.rows = (
            NativeBoardSettings(
                "demo-living", "Synthetic Playground", True, "demo-device", "demo-area", False
            ),
        )
        self.flows = {}
        self.sequence = 0

    def capture(self):
        return self.rows

    def areas(self):
        return [
            {"area_id": "demo-area", "name": "Synthetic Living room"},
            {"area_id": "demo-office", "name": "Synthetic Office"},
        ]

    def available(self, entry_id):
        return entry_id == "demo-living"

    def validate(self, rows):
        if any(
            row.area_id is not None
            and row.area_id not in {area["area_id"] for area in self.areas()}
            for row in rows
        ):
            raise BoardSettingsError("board_settings_changed")

    def apply(self, old, new):
        self.validate((new,))
        if len(self.rows) != 1 or not old.accepts_intermediate(self.rows[0], new):
            raise BoardSettingsError("board_settings_changed")
        self.rows = (new,)

    async def reload(self, entry_id):
        return None

    def api(self, method, path, data):
        if (
            method == "POST"
            and path == "config/config_entries/flow"
            and data == {"handler": "vestahome"}
        ):
            self.sequence += 1
            flow = f"synthetic-flow-{self.sequence}"
            self.flows[flow] = "user"
            return {
                "type": "menu",
                "handler": "vestahome",
                "flow_id": flow,
                "step_id": "user",
                "menu_options": ["board", "playground", "import_configuration"],
            }
        prefix = "config/config_entries/flow/"
        if not path.startswith(prefix) or (flow := path[len(prefix) :]) not in self.flows:
            raise BoardSettingsError("settings_unavailable")
        if method == "DELETE":
            self.flows.pop(flow)
            return None
        if method != "POST":
            raise BoardSettingsError("invalid_board_settings")
        if data == {"next_step_id": "import_configuration"} or "configuration_file" in data:
            # The review can parse a selected synthetic file, never certify hardware.
            from custom_components.vestahome.domain.configuration_file import (
                ConfigurationFileError,
                parse_configuration_file,
            )

            errors = {}
            if "configuration_file" in data:
                try:
                    parse_configuration_file(data["configuration_file"])
                    errors["base"] = "address_unreachable"
                except ConfigurationFileError:
                    errors["base"] = "invalid_configuration_file"
            return {
                "type": "form",
                "flow_id": flow,
                "step_id": "import_configuration",
                "errors": errors,
            }
        if data == {"next_step_id": "playground"}:
            self.flows.pop(flow)
            return {"type": "abort", "reason": "already_configured"}
        self.flows[flow] = "board"
        # No fake physical verification success, key retention or I/O in review.
        return {
            "type": "form",
            "handler": "vestahome",
            "flow_id": flow,
            "step_id": "board",
            "data_schema": [{"name": "origin", "default": "http://synthetic.invalid"}],
            "errors": {} if data == {"next_step_id": "board"} else {"base": "cannot_connect"},
        }
