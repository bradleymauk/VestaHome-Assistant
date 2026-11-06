"""Explicit existing-key setup, admitted only after a complete Flagship read."""

import asyncio
from typing import Any

import probatio
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .board_setup_flow import BoardSetupFlow
from .connection import async_verify_connection
from .const import CONF_ORIGIN, CONF_PLAYGROUND, DEFAULT_ORIGIN, DOMAIN, PLAYGROUND_UNIQUE_ID
from .domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_setup_origin,
)
from .errors import LocalApiError


class VestaHomeConfigFlow(BoardSetupFlow, ConfigFlow, domain=DOMAIN):
    """Manual setup; endpoint deduplication is not physical device identity."""

    VERSION = 1

    async def async_step_import(self, user_input=None):
        """Only the retained approved-computer import owner supplies this source."""
        from .physical_import import OPTION, take_flow
        from .physical_import_wire import profile as validate_profile
        from .shared_board_application import PENDING

        supplied = take_flow(self.hass, self.context.get("vestahome_import_permit"))
        if supplied is None:
            return self.async_abort(reason="configuration_changed")
        user_input, admission = supplied.payload, supplied.admission
        profile = validate_profile(user_input["profile"])
        credential, receipt = user_input["credential"], user_input["receipt"]
        admission()
        room = profile["room"]
        from homeassistant.helpers import area_registry

        from .domain.hardware_identity import identity_key

        if profile["room_selection"] == "unresolved" or (
            room is not None
            and area_registry.async_get(self.hass).async_get_area(room["id"]) is None
        ):
            return self.async_abort(reason="configuration_changed")
        self._check_import_unique(profile["endpoint"], profile["name"], profile["board_id"])
        draft = ConnectionDraft(profile["endpoint"], credential["local_api_key"])
        await async_verify_connection(self.hass, draft)
        admission()
        self._setup_alive()
        self._check_import_unique(profile["endpoint"], profile["name"], profile["board_id"])
        await self.async_set_unique_id(identity_key(profile["board_id"]))
        admission()
        self._abort_if_unique_id_configured()
        if (
            room is not None
            and area_registry.async_get(self.hass).async_get_area(room["id"]) is None
        ):
            return self.async_abort(reason="configuration_changed")
        return self.async_create_entry(
            title=profile["name"],
            data={
                CONF_ORIGIN: draft.origin,
                CONF_API_KEY: draft.api_key,
                "board_id": profile["board_id"],
                **(
                    {"enablement_token": credential["enablement_token"]}
                    if credential["enablement_token"] is not None
                    else {}
                ),
            },
            options={
                PENDING: True,
                OPTION: [receipt],
                "setup_appearance": profile["appearance"],
                "special_bit": profile["special_bit"],
                "initial_area_id": None if room is None else room["id"],
                "initial_polling": True,
                "subscribe_to_updates": True,
            },
        )

    def async_create_entry(self, *, title, data, options=None, **kwargs):
        """Capture the trusted principal in the native entry's persistence unit."""
        from .native_attribution import options as attributed_options
        from .native_attribution import request_actor

        return super().async_create_entry(
            title=title,
            data=data,
            options=attributed_options(options or {}, request_actor(), "create_board"),
            **kwargs,
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="user", menu_options=["playground", "board", "import_configuration"]
        )

    async def async_step_board(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Physical boards still require a successful complete read before setup."""
        # Preserve explicit existing-key clients; the full editor submits its
        # metadata draft together with authentication, not separate writes.
        return await self._async_board_setup(user_input)

    async def async_step_playground(self, user_input=None):
        """One explicitly virtual installation entry, without address/key fields."""
        await self.async_set_unique_id(PLAYGROUND_UNIQUE_ID)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            from .playground_room_setup import COMPLETE

            return self.async_create_entry(
                title="Playground", data={CONF_PLAYGROUND: True}, options={COMPLETE: False}
            )
        return self.async_show_form(step_id="playground", data_schema=probatio.Schema({}))

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the endpoint, optionally replacing the existing key."""
        return await self._async_connection_step(
            "reconfigure", user_input, self._get_reconfigure_entry()
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """HA supplies saved data here; it is never treated as submitted new input."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Require an explicitly entered replacement key for this saved endpoint."""
        return await self._async_connection_step(
            "reauth_confirm", user_input, self._get_reauth_entry()
        )

    async def _async_connection_step(
        self, step: str, user_input: dict[str, Any] | None, entry: ConfigEntry | None = None
    ) -> ConfigFlowResult:
        errors = {}
        if entry and entry.data.get(CONF_PLAYGROUND) is True:
            return self.async_abort(reason="playground_entry")
        original = dict(entry.data) if entry else None
        if entry:
            if not hasattr(self, "_entry_snapshot"):
                self._entry_snapshot = original
            elif original != self._entry_snapshot:
                return self.async_abort(reason="configuration_changed")
        origin = original[CONF_ORIGIN] if original else DEFAULT_ORIGIN
        if user_input is not None:
            try:
                key = user_input.get(CONF_API_KEY, "")
                if step == "reconfigure" and key == "":
                    key = original[CONF_API_KEY]
                draft = ConnectionDraft(
                    origin
                    if step == "reauth_confirm"
                    else normalize_setup_origin(user_input[CONF_ORIGIN]),
                    key,
                )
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
                    if not any(
                        flow["flow_id"] == self.flow_id
                        for flow in self.hass.config_entries.flow.async_progress_by_handler(
                            DOMAIN, include_uninitialized=True
                        )
                    ):
                        # The manager already removed this flow. Returning another
                        # abort would try to finish it twice; propagate cancellation.
                        raise asyncio.CancelledError()
                    if entry and (
                        self.hass.config_entries.async_get_entry(entry.entry_id) is not entry
                        or dict(entry.data) != original
                    ):
                        return self.async_abort(reason="configuration_changed")
                    # Recheck after awaiting: another flow may have saved meanwhile.
                    self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
                    data = {CONF_ORIGIN: draft.origin, CONF_API_KEY: draft.api_key}
                    if entry:
                        from .native_attribution import options, project, request_actor

                        actor = request_actor()
                        original_options = dict(entry.options)
                        await project(self.hass, entry)
                        if (
                            self.hass.config_entries.async_get_entry(entry.entry_id) is not entry
                            or dict(entry.data) != original
                            or dict(entry.options) != original_options
                        ):
                            return self.async_abort(reason="configuration_changed")
                        if not any(
                            flow["flow_id"] == self.flow_id
                            for flow in self.hass.config_entries.flow.async_progress_by_handler(
                                DOMAIN, include_uninitialized=True
                            )
                        ):
                            raise asyncio.CancelledError()
                        self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
                        return self.async_update_reload_and_abort(
                            entry,
                            data_updates=data,
                            options=options(entry.options, actor, "edit_board"),
                        )
                    return self.async_create_entry(
                        title="Vestaboard Flagship",
                        data=data,
                    )
        # Never echo the entered key through defaults/suggestions or error text.
        schema = {}
        if step != "reauth_confirm":
            schema[probatio.Required(CONF_ORIGIN, default=origin)] = TextSelector()
        key_field = (
            probatio.Optional(CONF_API_KEY)
            if step == "reconfigure"
            else probatio.Required(CONF_API_KEY)
        )
        schema[key_field] = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
        return self.async_show_form(
            step_id=step,
            data_schema=probatio.Schema(schema),
            errors=errors,
        )
