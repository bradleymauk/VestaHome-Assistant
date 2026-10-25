"""Transient physical setup draft; HA alone persists the verified entry."""

import asyncio

import probatio
from homeassistant.helpers import area_registry
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_ORIGIN, DEFAULT_ORIGIN, DOMAIN
from .domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_origin,
)
from .errors import DeliveryUncertain, LocalApiError
from .provisioning import async_activate, async_resolve_origin


class BoardSetupFlow:
    """No settings writes, notifications, device sends or automatic activation retries."""

    def _setup_alive(self):
        if not any(
            row["flow_id"] == self.flow_id
            for row in self.hass.config_entries.flow.async_progress_by_handler(
                DOMAIN, include_uninitialized=True
            )
        ):
            raise asyncio.CancelledError()

    def _setup_form(self, errors=None):
        details = getattr(self, "_board_details", {})
        return self.async_show_form(
            step_id="board",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        "origin", default=details.get("origin", DEFAULT_ORIGIN)
                    ): TextSelector(),
                    probatio.Optional(
                        "name", default=details.get("name", "Vestaboard Flagship")
                    ): str,
                    probatio.Optional(
                        "appearance", default=details.get("appearance", "Black")
                    ): probatio.In(["Black", "White"]),
                    probatio.Optional("area_id", default=details.get("area_id", "")): str,
                    probatio.Optional("polling", default=details.get("polling", True)): bool,
                    probatio.Optional("action", default="verify"): probatio.In(
                        ["verify", "discover", "back"]
                    ),
                    probatio.Optional("api_key"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    probatio.Optional("enablement_token"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors or {},
        )

    async def _async_board_setup(self, user_input):
        if user_input is None:
            return self._setup_form()
        errors = {}
        try:
            origin = normalize_origin(user_input["origin"])
            name = user_input.get("name", "Vestaboard Flagship").strip()
            appearance, area, polling = (
                user_input.get("appearance", "Black"),
                user_input.get("area_id", ""),
                user_input.get("polling", True),
            )
            if (
                not name
                or len(name) > 256
                or any(ord(char) < 32 for char in name)
                or name.casefold() == "playground"
            ):
                errors["name"] = "invalid_name"
            if appearance not in ("Black", "White") or type(polling) is not bool:
                errors["base"] = "invalid_response"
            if area and area_registry.async_get(self.hass).async_get_area(area) is None:
                errors["area_id"] = "invalid_area"
            if errors:
                return self._setup_form(errors)
            self._board_details = {
                "origin": origin,
                "name": name,
                "appearance": appearance,
                "area_id": area,
                "polling": polling,
            }
            self._async_abort_entries_match({CONF_ORIGIN: origin})
            if user_input.get("action") == "discover":
                resolved = await async_resolve_origin(origin)
                self._setup_alive()
                self._board_details["origin"] = resolved
                return self._setup_form()
            token, key = user_input.get("enablement_token", ""), user_input.get("api_key", "")
            if token and key:
                raise InvalidCredential()
            if token:
                # The returned key stays only in this flow until explicit save.
                self._generated = await async_activate(self.hass, origin, token)
                self._setup_alive()
                return await self.async_step_activated()
            draft = ConnectionDraft(origin, key)
            return await self._async_finish_setup(draft)
        except InvalidOrigin:
            errors["origin"] = "invalid_origin"
        except InvalidCredential:
            errors["api_key"] = "invalid_key"
        except DeliveryUncertain:
            # Do not leave an activation form that can silently repeat the POST.
            self._generated = None
            return self.async_abort(reason="activation_uncertain")
        except LocalApiError as error:
            errors["base"] = error.code
        return self._setup_form(errors)

    async def async_step_activated(self, user_input=None):
        """Only a newly issued, not stored key is offered for explicit backup."""
        draft = getattr(self, "_generated", None)
        if draft is None:
            return self.async_abort(reason="configuration_changed")
        errors = {}
        if user_input is not None:
            if user_input.get("action") == "back":
                if user_input.get("confirm") is True:
                    self._generated = None
                    return self._setup_form()
            elif user_input.get("confirm") is True:
                try:
                    return await self._async_finish_setup(draft)
                except LocalApiError as error:
                    errors["base"] = error.code
        return self.async_show_form(
            step_id="activated",
            data_schema=probatio.Schema(
                {
                    probatio.Optional("confirm", default=False): bool,
                    probatio.Optional("action", default="verify"): probatio.In(["verify", "back"]),
                }
            ),
            description_placeholders={"generated_key": draft.api_key},
            errors=errors,
        )

    async def _async_finish_setup(self, draft):
        from .config_flow import async_verify_connection

        self._setup_alive()
        self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
        await async_verify_connection(self.hass, draft)
        self._setup_alive()
        self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
        details = self._board_details
        area = details["area_id"]
        if area and area_registry.async_get(self.hass).async_get_area(area) is None:
            return self._setup_form({"area_id": "invalid_area"})
        result = self.async_create_entry(
            title=details["name"],
            data={CONF_ORIGIN: draft.origin, "api_key": draft.api_key},
            options={
                "setup_appearance": details["appearance"],
                "initial_area_id": area or None,
                "initial_polling": details["polling"],
            },
        )
        self._generated = None
        return result
