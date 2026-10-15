"""Explicit existing-key setup, admitted only after a complete Flagship read."""

from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .connection import async_verify_connection
from .const import CONF_ORIGIN, DEFAULT_ORIGIN, DOMAIN
from .domain.configuration import ConnectionDraft, InvalidCredential, InvalidOrigin
from .errors import LocalApiError


class VestaHomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Manual setup; endpoint deduplication is not physical device identity."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            try:
                draft = ConnectionDraft(user_input[CONF_ORIGIN], user_input[CONF_API_KEY])
            except InvalidOrigin:
                errors[CONF_ORIGIN] = "invalid_origin"
            except InvalidCredential:
                errors[CONF_API_KEY] = "invalid_key"
            else:
                self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
                try:
                    await async_verify_connection(self.hass, draft)
                except LocalApiError as error:
                    errors["base"] = error.code
                else:
                    # Recheck after awaiting: another flow may have saved meanwhile.
                    self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
                    return self.async_create_entry(
                        title="Vestaboard Flagship",
                        data={CONF_ORIGIN: draft.origin, CONF_API_KEY: draft.api_key},
                    )
        # Never echo the entered key through defaults/suggestions or error text.
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_ORIGIN, default=DEFAULT_ORIGIN): TextSelector(),
                    probatio.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors,
        )
