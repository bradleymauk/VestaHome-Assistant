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
        self.details = {}

    def capture(self):
        return self.rows

    def add_physical(self):
        """Opt-in fictional hardware metadata for the product address editor."""
        self.rows += (
            NativeBoardSettings(
                "demo-physical",
                "Synthetic Vestaboard",
                False,
                "demo-physical-device",
                "demo-area",
                True,
                board_id="synthetic-board-id",
                origin="http://192.0.2.10:7000",
            ),
        )

    def areas(self):
        return [
            {"area_id": "demo-area", "name": "Synthetic Living room"},
            {"area_id": "demo-office", "name": "Synthetic Office"},
        ]

    def available(self, entry_id):
        return any(row.entry_id == entry_id for row in self.rows)

    def validate(self, rows):
        if any(
            row.area_id is not None
            and row.area_id not in {area["area_id"] for area in self.areas()}
            for row in rows
        ):
            raise BoardSettingsError("board_settings_changed")

    def apply(self, old, new):
        self.validate((new,))
        current = next((row for row in self.rows if row.entry_id == old.entry_id), None)
        if current is None or not old.accepts_intermediate(current, new):
            raise BoardSettingsError("board_settings_changed")
        self.rows = tuple(new if row.entry_id == new.entry_id else row for row in self.rows)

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
            self.details.pop(flow, None)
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
        details = self.details.setdefault(flow, {"origin": ""})
        details.update(
            {
                key: data[key]
                for key in ("origin", "name", "appearance", "special_bit", "area_id")
                if key in data
            }
        )
        errors = {} if data == {"next_step_id": "board"} else {"base": "cannot_connect"}
        checked = data.get("action") == "check_address"
        if checked:
            errors = {}
        elif data.get("api_key"):
            errors = {"base": self._synthetic_read_error(details["origin"])}
        # Real product form/decoder, synthetic REST boundary. Never certify a
        # physical board, retain entered credentials, or perform network I/O.
        return {
            "type": "form",
            "handler": "vestahome",
            "flow_id": flow,
            "step_id": "board",
            "data_schema": [{"name": key, "default": value} for key, value in details.items()],
            "description_placeholders": {
                "address_checked_origin": details["origin"] if checked else ""
            },
            "errors": errors,
        }

    @staticmethod
    def _synthetic_read_error(origin):
        import json

        from custom_components.vestahome._protocol import decode_message
        from custom_components.vestahome.errors import LocalApiError

        matrix = [[0] * 15 for _ in range(3)]
        if origin == "http://note-bare.synthetic.invalid":
            payload = matrix
        elif origin == "http://note-wrapped.synthetic.invalid":
            payload = {"message": matrix}
        elif origin == "http://malformed.synthetic.invalid":
            payload = [[0] * 14 for _ in range(3)]
        elif origin == "http://invalid-code.synthetic.invalid":
            matrix[0][0] = 999
            payload = matrix
        else:
            return "cannot_connect"
        try:
            decode_message(json.dumps(payload).encode())
        except LocalApiError as error:
            return error.code
        raise AssertionError("Synthetic mismatch response must fail closed")
