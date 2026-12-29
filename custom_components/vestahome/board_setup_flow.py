"""Transient physical setup draft; HA alone persists the verified entry."""

import asyncio
from urllib.parse import urlsplit

import probatio
from homeassistant.helpers import area_registry
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_ORIGIN, CONF_PRODUCT, DOMAIN
from .domain.board_save import board_name
from .domain.board_settings import BoardSettingsError
from .domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_setup_origin,
)
from .domain.configuration_file import ConfigurationFileError, parse_configuration_file
from .domain.hardware_identity import board_identity, identity_key
from .errors import DeliveryUncertain, LocalApiError
from .provisioning import async_activate, async_check_origin


class ImportedBoardCollision(ConfigurationFileError):
    def __init__(self, code):
        super().__init__()
        self.code = code


class BoardSetupFlow:
    """No settings writes, notifications, device sends or automatic activation retries."""

    async def async_step_note(self, user_input=None):
        """Select Note before entering the shared physical board form."""
        return await self._async_board_setup(user_input, select_note=True)

    def _setup_alive(self, details=None):
        if details is not None and getattr(self, "_board_details", None) is not details:
            raise asyncio.CancelledError()
        if not any(
            row["flow_id"] == self.flow_id
            for row in self.hass.config_entries.flow.async_progress_by_handler(
                DOMAIN, include_uninitialized=True
            )
        ):
            raise asyncio.CancelledError()

    def _setup_form(self, errors=None, checked_origin=None, imported=None, *, tested_origin=None):
        details = getattr(self, "_board_details", {})
        note = details.get(CONF_PRODUCT) == "Note"
        importing = getattr(self, "_importing", False)
        return self.async_show_form(
            step_id="board",
            data_schema=probatio.Schema(
                {
                    probatio.Required("board_id", default=details.get("board_id", "")): str,
                    probatio.Required("origin", default=details.get("origin", "")): TextSelector(),
                    probatio.Optional(
                        "name", default=details.get("name", "Vestaboard Flagship")
                    ): str,
                    probatio.Optional(
                        "appearance", default=details.get("appearance", "Black")
                    ): probatio.In(["Black", "White"]),
                    probatio.Optional("area_id", default=details.get("area_id", "")): str,
                    **(
                        {
                            probatio.Optional(
                                "area_reviewed", default=details.get("area_reviewed", False)
                            ): bool
                        }
                        if importing
                        else {}
                    ),
                    **(
                        {}
                        if note
                        else {
                            probatio.Optional(
                                "special_bit", default=details.get("special_bit", "Heart")
                            ): probatio.In(["Heart", "Degree"])
                        }
                    ),
                    probatio.Optional("polling", default=details.get("polling", True)): bool,
                    probatio.Optional("action", default="verify"): probatio.In(
                        ["verify", "test_address", "check_address", "back"]
                    ),
                    probatio.Optional(
                        "api_key", **({"default": imported["Local API Key"]} if imported else {})
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                    probatio.Optional(
                        "enablement_token",
                        **({"default": imported["Enablement Token"]} if imported else {}),
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                }
            ),
            errors=errors or {},
            description_placeholders={
                **({"tested_origin": tested_origin} if tested_origin else {}),
                "address_checked_origin": checked_origin or "",
                "configuration_product": details.get(CONF_PRODUCT, "Flagship"),
                "import_ready": "true" if importing else "",
                "import_location": getattr(self, "_import_location", ""),
            },
        )

    def _check_import_unique(self, origin, name, board_id):
        parsed = urlsplit(normalize_setup_origin(origin))
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if identity_key(entry.data.get("board_id", "")) == identity_key(board_id):
                raise ImportedBoardCollision("duplicate_configuration_board_id")
            if entry.title.strip().casefold() == name.strip().casefold():
                raise ImportedBoardCollision("duplicate_configuration_name")
            if entry.data.get(CONF_ORIGIN):
                existing = urlsplit(normalize_setup_origin(entry.data[CONF_ORIGIN]))
                if (existing.hostname, existing.port or 80) == (parsed.hostname, parsed.port or 80):
                    raise ImportedBoardCollision("duplicate_configuration_endpoint")

    async def _async_enablement_review(self):
        if getattr(self, "_enablement_uncertain", False):
            return self.async_abort(reason="activation_uncertain")
        if getattr(self, "_enablement_in_progress", False):
            return self._setup_form({"base": "activation_in_progress"})
        if getattr(self, "_generated", None) is not None:
            return await self.async_step_activated()
        return None

    async def async_step_import_configuration(self, user_input=None):
        if (review := await self._async_enablement_review()) is not None:
            return review
        errors = {}
        if user_input is not None:
            try:
                imported = parse_configuration_file(user_input.get("configuration_file"))
                self._check_import_unique(
                    imported["Endpoint"], imported["Name"], imported["Board ID"]
                )
                await async_check_origin(imported["Endpoint"])
                self._setup_alive()
                if (review := await self._async_enablement_review()) is not None:
                    return review
                self._check_import_unique(
                    imported["Endpoint"], imported["Name"], imported["Board ID"]
                )
                matches = [
                    area.id
                    for area in area_registry.async_get(self.hass).async_list_areas()
                    if area.name.strip().casefold() == imported["Location"].strip().casefold()
                ]
                area = matches[0] if len(matches) == 1 else ""
                self._board_details = {
                    "board_id": imported["Board ID"],
                    "origin": imported["Endpoint"],
                    "name": imported["Name"],
                    "appearance": imported["Color"],
                    "special_bit": imported.get("Bit", "Heart"),
                    "area_id": area,
                    "polling": True,
                    CONF_PRODUCT: imported["Product"],
                }
                self._importing = True
                self._import_location = imported["Location"]
                return self._setup_form(checked_origin=imported["Endpoint"], imported=imported)
            except ImportedBoardCollision as error:
                errors["base"] = error.code
            except ConfigurationFileError, InvalidOrigin:
                errors["base"] = "invalid_configuration_file"
            except LocalApiError:
                errors["base"] = "address_unreachable"
        return self.async_show_form(
            step_id="import_configuration",
            data_schema=probatio.Schema({probatio.Required("configuration_file"): str}),
            errors=errors,
        )

    async def _async_board_setup(self, user_input, *, select_note=False):
        if (review := await self._async_enablement_review()) is not None:
            return review
        if select_note:
            self._board_details = {CONF_PRODUCT: "Note", "name": "Vestaboard Note"}
        if user_input is None:
            return self._setup_form()
        if user_input.get("action") == "back":
            self._board_details = {}
            self._importing = False
            self._import_location = ""
            return await self.async_step_user()
        errors = {}
        details = None
        try:
            product = getattr(self, "_board_details", {}).get(CONF_PRODUCT, "Flagship")
            if user_input.get("action") == "test_address":
                # The plug can run before Board ID is entered. It never changes
                # the retained draft or grants access to the credential step.
                details = self._board_details = dict(getattr(self, "_board_details", {}))
                await async_check_origin(user_input["origin"])
                self._setup_alive(details)
                return self._setup_form(tested_origin=user_input["origin"])
            origin = normalize_setup_origin(user_input["origin"])
            try:
                hardware_id = board_identity(user_input.get("board_id"))
            except ValueError:
                return self._setup_form({"board_id": "invalid_board_id"})
            name = user_input.get("name", f"Vestaboard {product}").strip()
            appearance, area, polling = (
                user_input.get("appearance", "Black"),
                user_input.get("area_id", ""),
                user_input.get("polling", True),
            )
            try:
                board_name(name)
            except BoardSettingsError:
                errors["name"] = "invalid_name"
            if name.casefold() == "playground":
                errors["name"] = "invalid_name"
            special_bit = user_input.get("special_bit", "Heart")
            if (
                appearance not in ("Black", "White")
                or type(polling) is not bool
                or type(user_input.get("subscribe_to_updates", True)) is not bool
                or special_bit not in ("Heart", "Degree")
                or (product == "Note" and special_bit != "Heart")
            ):
                errors["base"] = "invalid_response"
            area_reviewed = not area and user_input.get("area_reviewed") is True
            if not self._setup_area_valid(area, area_reviewed):
                errors["area_id"] = "invalid_area"
            if errors:
                return self._setup_form(errors)
            details = self._board_details = {
                "board_id": hardware_id,
                "origin": origin,
                "name": name,
                "appearance": appearance,
                "special_bit": special_bit,
                "area_id": area,
                "polling": polling,
                "subscribe_to_updates": user_input.get("subscribe_to_updates", True),
                "area_reviewed": area_reviewed,
                CONF_PRODUCT: product,
            }
            self._async_abort_entries_match({CONF_ORIGIN: origin})
            try:
                self._check_import_unique(origin, name, hardware_id)
            except ImportedBoardCollision as error:
                return self._setup_form({"base": error.code})
            if user_input.get("action") == "check_address":
                await async_check_origin(origin)
                self._setup_alive(details)
                return self._setup_form(checked_origin=origin, tested_origin=user_input["origin"])
            token, key = user_input.get("enablement_token", ""), user_input.get("api_key", "")
            if token:
                # Existing-key setup validates the entered token but never sends
                # another one-time enablement request or persists setup history.
                ConnectionDraft(origin, token)
            if token and not key:
                # The returned key stays only in this flow until explicit save.
                self._enablement_in_progress = True
                try:
                    generated = await async_activate(self.hass, origin, token)
                except DeliveryUncertain, asyncio.CancelledError:
                    self._enablement_uncertain = True
                    raise
                finally:
                    self._enablement_in_progress = False
                self._setup_alive(details)
                self._generated = generated
                self._generated_details = details
                self._generated_token = token
                return await self.async_step_activated()
            draft = ConnectionDraft(origin, key)
            return await self._async_finish_setup(draft)
        except InvalidOrigin:
            errors["origin"] = "invalid_origin"
        except InvalidCredential:
            errors["api_key"] = "invalid_key"
        except DeliveryUncertain:
            self._setup_alive(details)
            # Do not leave an activation form that can silently repeat the POST.
            self._generated = None
            return self.async_abort(reason="activation_uncertain")
        except LocalApiError as error:
            self._setup_alive(details)
            if user_input.get("action") in ("test_address", "check_address"):
                errors["origin"] = "address_unreachable"
            else:
                errors["base"] = error.code
        return self._setup_form(errors)

    async def async_step_activated(self, user_input=None):
        """Only a newly issued, not stored key is offered for explicit backup."""
        draft = getattr(self, "_generated", None)
        if draft is None or getattr(self, "_generated_details", None) is not self._board_details:
            return self.async_abort(reason="configuration_changed")
        errors = {}
        if user_input is not None:
            if user_input.get("action") == "back":
                if user_input.get("confirm") is True:
                    self._generated = None
                    self._generated_token = None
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
            description_placeholders={
                "generated_key": draft.api_key,
                "generated_token": getattr(self, "_generated_token", "") or "",
                "configuration_name": self._board_details["name"],
                "configuration_board_id": self._board_details["board_id"],
                "configuration_location": getattr(
                    area_registry.async_get(self.hass).async_get_area(
                        self._board_details["area_id"]
                    ),
                    "name",
                    "No Area",
                ),
                "configuration_color": self._board_details["appearance"],
                "configuration_bit": self._board_details.get("special_bit", "Heart"),
                "configuration_product": self._board_details.get(CONF_PRODUCT, "Flagship"),
                "configuration_endpoint": draft.origin,
            },
            errors=errors,
        )

    def _setup_area_valid(self, area, reviewed):
        if area:
            return area_registry.async_get(self.hass).async_get_area(area) is not None
        return not getattr(self, "_importing", False) or reviewed

    async def _async_finish_setup(self, draft):
        from .config_flow import async_verify_connection

        details = self._board_details
        self._setup_alive(details)
        self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
        product = details.get(CONF_PRODUCT, "Flagship")
        try:
            await async_verify_connection(self.hass, draft, product=product)
        finally:
            self._setup_alive(details)
        await self.async_set_unique_id(identity_key(details["board_id"]))
        self._setup_alive(details)
        self._async_abort_entries_match({CONF_ORIGIN: draft.origin})
        try:
            self._check_import_unique(draft.origin, details["name"], details["board_id"])
        except ImportedBoardCollision as error:
            return self._setup_form({"base": error.code})
        self._abort_if_unique_id_configured()
        area = details["area_id"]
        if not self._setup_area_valid(area, details.get("area_reviewed", False)):
            return self._setup_form({"area_id": "invalid_area"})
        result = self.async_create_entry(
            title=details["name"],
            data={
                CONF_ORIGIN: draft.origin,
                "api_key": draft.api_key,
                "board_id": details["board_id"],
                **({CONF_PRODUCT: product} if product == "Note" else {}),
            },
            options={
                "setup_appearance": details["appearance"],
                "special_bit": details.get("special_bit", "Heart"),
                "initial_area_id": area or None,
                "initial_polling": details["polling"],
                "subscribe_to_updates": details.get("subscribe_to_updates", True),
            },
        )
        self._generated = None
        self._generated_token = None
        return result
