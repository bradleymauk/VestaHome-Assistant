"""Production setup bodies with synthetic HA/HTTP seams, no sockets or secrets."""

import asyncio
import json
import socket
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlsplit

from custom_components.vestahome.board_native import apply_initial_settings, setup_appearance
from custom_components.vestahome.domain.board_save import board_name
from custom_components.vestahome.domain.board_settings import BoardSettingsError
from custom_components.vestahome.domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_origin,
    normalize_setup_origin,
)
from custom_components.vestahome.domain.configuration_file import (
    ConfigurationFileError,
    parse_configuration_file,
)
from custom_components.vestahome.domain.hardware_identity import board_identity, identity_key
from custom_components.vestahome.errors import (
    CannotConnect,
    DeliveryUncertain,
    InvalidAuth,
    LocalApiError,
)
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).parents[1] / "custom_components/vestahome"
ORIGIN = "http://synthetic.invalid:7000"
DETAILS = {
    "board_id": "synthetic-board-id",
    "origin": ORIGIN,
    "name": "Studio",
    "appearance": "White",
    "area_id": "studio",
    "polling": False,
}


class HttpFailure(Exception):
    pass


def transport():
    namespace = dict(
        asyncio=asyncio,
        json=json,
        ConnectionDraft=ConnectionDraft,
        InvalidCredential=InvalidCredential,
        DeliveryUncertain=DeliveryUncertain,
        InvalidAuth=InvalidAuth,
        MAX_RESPONSE_BYTES=16384,
        REQUEST_TIMEOUT_SECONDS=8,
        aiohttp=SimpleNamespace(ClientError=HttpFailure, ClientTimeout=lambda **values: values),
    )
    production_body(ROOT / "provisioning.py", "_pairs", namespace)
    return production_body(ROOT / "provisioning.py", "async_enable_local_api", namespace)


def response_session(payload, status=200, headers=None):
    class Chunks:
        def __init__(self):
            self.pending = True

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self.pending:
                raise StopAsyncIteration
            self.pending = False
            return payload

    response = SimpleNamespace(
        status=status,
        headers=headers or {},
        content=SimpleNamespace(iter_chunked=lambda _size: Chunks()),
    )
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=response)
    context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.post.return_value = context
    return session


def flow_fixture(verify=None, activate=None):
    areas = {"studio"}
    progress = [{"flow_id": "synthetic-flow"}]
    resolve = AsyncMock(return_value="http://192.0.2.20:7000")
    activate = activate or AsyncMock(return_value=ConnectionDraft(ORIGIN, "new-synthetic-key"))
    namespace = dict(
        __package__="custom_components.vestahome",
        asyncio=asyncio,
        probatio=SimpleNamespace(
            Required=lambda name, **_kw: name,
            Optional=lambda name, **_kw: name,
            Schema=lambda value: value,
            In=lambda value: value,
        ),
        TextSelector=lambda *args: None,
        TextSelectorConfig=lambda **values: values,
        TextSelectorType=SimpleNamespace(PASSWORD="password"),
        area_registry=SimpleNamespace(
            async_get=lambda _hass: SimpleNamespace(
                async_get_area=lambda key: key if key in areas else None
            )
        ),
        CONF_ORIGIN="origin",
        CONF_PRODUCT="product",
        DEFAULT_ORIGIN=ORIGIN,
        DOMAIN="vestahome",
        ConnectionDraft=ConnectionDraft,
        InvalidCredential=InvalidCredential,
        InvalidOrigin=InvalidOrigin,
        normalize_origin=normalize_origin,
        normalize_setup_origin=normalize_setup_origin,
        LocalApiError=LocalApiError,
        DeliveryUncertain=DeliveryUncertain,
        async_activate=activate,
        async_resolve_origin=resolve,
        async_check_origin=AsyncMock(),
        ConfigurationFileError=ConfigurationFileError,
        parse_configuration_file=parse_configuration_file,
        board_identity=board_identity,
        board_name=board_name,
        BoardSettingsError=BoardSettingsError,
        identity_key=identity_key,
        urlsplit=urlsplit,
    )
    namespace["ImportedBoardCollision"] = production_body(
        ROOT / "board_setup_flow.py", "ImportedBoardCollision", namespace
    )
    cls = production_body(ROOT / "board_setup_flow.py", "BoardSetupFlow", namespace)
    flow = cls()
    flow.flow_id = "synthetic-flow"
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            flow=SimpleNamespace(async_progress_by_handler=lambda *args, **kw: progress)
        )
    )
    flow.async_show_form = lambda **values: {"type": "form", **values}
    flow.async_create_entry = MagicMock(
        side_effect=lambda **values: {"type": "create_entry", **values}
    )
    flow.async_abort = lambda **values: {"type": "abort", **values}
    flow._async_abort_entries_match = MagicMock()
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = MagicMock()
    flow.hass.config_entries.async_entries = lambda _domain: []
    verifier = verify or AsyncMock(return_value=None)
    return flow, progress, areas, resolve, activate, verifier


class BoardSetupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_back_from_note_setup_retires_the_draft_without_verification(self):
        flow, _progress, _areas, _resolve, activate, verify = flow_fixture()
        flow.async_step_user = AsyncMock(return_value={"type": "menu"})
        await flow.async_step_note()

        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            result = await flow._async_board_setup(
                DETAILS | {"action": "back", "enablement_token": "synthetic-token"}
            )

        self.assertEqual(result, {"type": "menu"})
        flow.async_step_user.assert_awaited_once()
        self.assertEqual(
            (await flow._async_board_setup(None))["description_placeholders"][
                "configuration_product"
            ],
            "Flagship",
        )
        verify.assert_not_awaited()
        activate.assert_not_awaited()
        flow.async_create_entry.assert_not_called()

    async def test_manual_note_selection_reuses_setup_and_saves_a_verified_note(self):
        flow, _progress, _areas, _resolve, activate, verify = flow_fixture()
        form = await flow.async_step_note()
        self.assertEqual(form["step_id"], "board")
        self.assertEqual(form["description_placeholders"]["configuration_product"], "Note")
        self.assertNotIn("special_bit", form["data_schema"])
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            result = await flow._async_board_setup(DETAILS | {"api_key": "synthetic-note-key"})
        self.assertEqual(result["data"]["product"], "Note")
        self.assertEqual(result["options"]["special_bit"], "Heart")
        self.assertEqual(verify.await_args.kwargs, {"product": "Note"})
        activate.assert_not_awaited()

    async def test_existing_token_and_key_verify_without_activation_or_token_persistence(self):
        flow, _progress, _areas, _resolve, activate, verify = flow_fixture()
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            result = await flow._async_board_setup(
                DETAILS | {"enablement_token": "synthetic-token", "api_key": "synthetic-key"}
            )
        activate.assert_not_awaited()
        verify.assert_awaited_once()
        verified_hass, draft = verify.await_args.args
        self.assertIs(verified_hass, flow.hass)
        self.assertEqual(draft.origin, ORIGIN)
        self.assertEqual(draft.api_key, "synthetic-key")
        self.assertEqual(
            result["data"],
            {"origin": ORIGIN, "api_key": "synthetic-key", "board_id": DETAILS["board_id"]},
        )
        self.assertNotIn("synthetic-token", repr(result))
        self.assertNotIn("enablement_token", flow._board_details)

    async def test_invalid_token_with_existing_key_never_activates_verifies_or_saves(self):
        for token in ("unsafe token", "token\nline", 1):
            with self.subTest(token_type=type(token).__name__):
                flow, _progress, _areas, _resolve, activate, verify = flow_fixture()
                result = await flow._async_board_setup(
                    DETAILS | {"enablement_token": token, "api_key": "synthetic-key"}
                )
                self.assertEqual(result["errors"], {"api_key": "invalid_key"})
                activate.assert_not_awaited()
                verify.assert_not_awaited()
                flow.async_create_entry.assert_not_called()

    async def test_unshareable_or_reserved_labels_are_rejected_before_any_network_work(self):
        flow, _progress, _areas, resolve, activate, verify = flow_fixture()
        for name in (" playground ", "a" * 101, "\U0001f4a1" * 51, "one\u202etwo"):
            result = await flow._async_board_setup(
                DETAILS | {"name": name, "api_key": "synthetic-key"}
            )
            self.assertEqual(result["errors"], {"name": "invalid_name"})
        flow.async_create_entry.assert_not_called()
        resolve.assert_not_awaited()
        activate.assert_not_awaited()
        verify.assert_not_awaited()

    async def test_initial_preferences_apply_once_and_never_overwrite_later_native_edits(self):
        class ConfigError(Exception):
            pass

        entry = SimpleNamespace(
            entry_id="new-board",
            title="Studio",
            data={"product": "Note"},
            options={
                "setup_appearance": "White",
                "initial_area_id": "studio",
                "initial_polling": False,
                "subscribe_to_updates": True,
            },
        )
        devices = SimpleNamespace(
            async_get_or_create=MagicMock(return_value=SimpleNamespace(id="device")),
            async_update_device=MagicMock(),
        )
        areas = {"studio"}
        helpers = SimpleNamespace(
            area_registry=SimpleNamespace(
                async_get=lambda _h: SimpleNamespace(
                    async_get_area=lambda key: key if key in areas else None
                )
            ),
            device_registry=SimpleNamespace(async_get=lambda _h: devices),
        )

        def update(target, **values):
            for key, value in values.items():
                setattr(target, key, value)

        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=MagicMock(side_effect=update))
        )
        with patch.dict(
            "sys.modules",
            {
                "homeassistant": SimpleNamespace(),
                "homeassistant.exceptions": SimpleNamespace(ConfigEntryError=ConfigError),
                "homeassistant.helpers": helpers,
            },
        ):
            apply_initial_settings(hass, entry)
            self.assertEqual(devices.async_get_or_create.call_args.kwargs["model"], "Note")
            self.assertTrue(entry.pref_disable_polling)
            self.assertEqual(
                entry.options, {"setup_appearance": "White", "subscribe_to_updates": True}
            )
            devices.async_update_device.assert_called_once_with("device", area_id="studio")
            self.assertEqual(setup_appearance(entry), "White")
            apply_initial_settings(hass, entry)
            hass.config_entries.async_update_entry.assert_called_once()
            entry.options = {
                "setup_appearance": "White",
                "initial_area_id": "removed",
                "initial_polling": True,
            }
            with self.assertRaises(ConfigError):
                apply_initial_settings(hass, entry)
            devices.async_update_device.assert_called_once()

    async def test_enablement_is_one_bounded_private_post_not_a_message_send(self):
        session = response_session(b'{"message":"Local API enabled","apiKey":"new-synthetic-key"}')
        result = await transport()(session, ORIGIN, "synthetic-token")
        self.assertEqual(result.api_key, "new-synthetic-key")
        session.post.assert_called_once()
        args, kwargs = session.post.call_args
        self.assertEqual(args, (ORIGIN + "/local-api/enablement",))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertIsNone(kwargs["proxy"])
        self.assertFalse(kwargs["auto_decompress"])
        self.assertEqual(
            kwargs["headers"]["X-Vestaboard-Local-Api-Enablement-Token"], "synthetic-token"
        )
        session.get.assert_not_called()
        self.assertNotIn("synthetic", repr(result))

    async def test_enablement_bad_or_uncertain_replies_never_retry_or_echo(self):
        for payload, status, headers, error in (
            (b"{}", 401, {}, InvalidAuth),
            (b"{}", 302, {}, DeliveryUncertain),
            (b"{}", 200, {"Content-Encoding": "gzip"}, DeliveryUncertain),
            (b'{"apiKey":"secret","apiKey":"other","message":"ok"}', 200, {}, DeliveryUncertain),
            (b'{"message":"ok","apiKey":"unsafe key"}', 200, {}, DeliveryUncertain),
            (b"x" * 16385, 200, {}, DeliveryUncertain),
        ):
            session = response_session(payload, status, headers)
            with self.assertRaises(error) as caught:
                await transport()(session, ORIGIN, "synthetic-token")
            self.assertNotIn("secret", str(caught.exception))
            session.post.assert_called_once()

    async def test_cancel_and_network_failure_are_not_automatic_activation_retries(self):
        for failure in (asyncio.CancelledError(), HttpFailure("private"), TimeoutError()):
            session = MagicMock()
            session.post.side_effect = failure
            with self.assertRaises(
                asyncio.CancelledError
                if isinstance(failure, asyncio.CancelledError)
                else DeliveryUncertain
            ):
                await transport()(session, ORIGIN, "synthetic-token")
            session.post.assert_called_once()

    async def test_discovery_resolves_only_entered_host_without_saving_or_authenticating(self):
        flow, _progress, _areas, resolve, activate, verify = flow_fixture()
        result = await flow._async_board_setup(DETAILS | {"action": "discover"})
        self.assertEqual(result["type"], "form")
        self.assertEqual(flow._board_details["origin"], "http://192.0.2.20:7000")
        resolve.assert_awaited_once_with(ORIGIN)
        activate.assert_not_awaited()
        verify.assert_not_awaited()
        flow.async_create_entry.assert_not_called()

    async def test_uncertain_activation_aborts_without_save_or_resubmission(self):
        flow, _progress, _areas, _resolve, activate, verify = flow_fixture(
            activate=AsyncMock(side_effect=DeliveryUncertain())
        )
        result = await flow._async_board_setup(DETAILS | {"enablement_token": "synthetic-token"})
        self.assertEqual(result, {"type": "abort", "reason": "activation_uncertain"})
        self.assertEqual(
            await flow._async_board_setup(DETAILS | {"enablement_token": "synthetic-token"}),
            result,
        )
        flow.async_create_entry.assert_not_called()
        verify.assert_not_awaited()
        activate.assert_awaited_once()

    async def test_concurrent_enablement_never_replays_or_replaces_the_key_review(self):
        started = asyncio.Event()
        release = asyncio.Event()

        async def hold_activation(*_args):
            started.set()
            await release.wait()
            return ConnectionDraft(ORIGIN, "synthetic-issued-key")

        flow, _progress, _areas, _resolve, activate, verify = flow_fixture(
            activate=AsyncMock(side_effect=hold_activation)
        )
        submit = DETAILS | {"enablement_token": "synthetic-token"}
        operation = asyncio.create_task(flow._async_board_setup(submit))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            assert (await flow._async_board_setup(submit))["errors"] == {
                "base": "activation_in_progress"
            }
            assert (await flow.async_step_note())["errors"] == {"base": "activation_in_progress"}
        finally:
            release.set()
        original = await operation
        repeated = await flow._async_board_setup(submit)
        self.assertEqual(original["step_id"], "activated")
        self.assertEqual(repeated["description_placeholders"], original["description_placeholders"])
        activate.assert_awaited_once()
        verify.assert_not_awaited()
        flow.async_create_entry.assert_not_called()

    async def test_new_key_backup_and_failed_read_retain_key_without_reenabling(self):
        flow, _progress, _areas, _resolve, activate, verify = flow_fixture(
            verify=AsyncMock(side_effect=[CannotConnect(), None])
        )
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            result = await flow._async_board_setup(
                DETAILS | {"enablement_token": "synthetic-token"}
            )
            self.assertEqual(result["step_id"], "activated")
            flow.async_create_entry.assert_not_called()
            result = await flow.async_step_activated({"confirm": True})
            self.assertEqual(result["errors"], {"base": "cannot_connect"})
            self.assertEqual(flow._generated.api_key, "new-synthetic-key")
            result = await flow.async_step_activated({"confirm": True})
        self.assertEqual(result["title"], "Studio")
        self.assertEqual(
            result["data"],
            {"origin": ORIGIN, "api_key": "new-synthetic-key", "board_id": DETAILS["board_id"]},
        )
        self.assertEqual(
            result["options"],
            {
                "setup_appearance": "White",
                "special_bit": "Heart",
                "initial_area_id": "studio",
                "initial_polling": False,
                "subscribe_to_updates": True,
            },
        )
        self.assertIsNone(flow._generated)
        activate.assert_awaited_once()
        self.assertEqual(verify.await_count, 2)

    async def test_cancellation_and_removed_area_after_verification_never_create_entry(self):
        for product in ("Flagship", "Note"):
            for mode in ("cancel", "area"):
                with self.subTest(product=product, mode=mode):
                    await self.verify_setup_retirement(product, mode)

    async def verify_setup_retirement(self, product, mode):
        flow, progress, areas, _resolve, activate, verify = flow_fixture()
        if product == "Note":
            await flow.async_step_note()

        async def during_read(*_args, **fields):
            self.assertEqual(fields.get("product", "Flagship"), product)
            if mode == "cancel":
                progress.clear()
            else:
                areas.clear()

        verify.side_effect = during_read
        submit = DETAILS | {"api_key": "synthetic-key"}
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            if mode == "cancel":
                with self.assertRaises(asyncio.CancelledError):
                    await flow._async_board_setup(submit)
            else:
                result = await flow._async_board_setup(submit)
                self.assertEqual(result["errors"], {"area_id": "invalid_area"})
        verify.assert_awaited_once()
        flow.async_create_entry.assert_not_called()
        activate.assert_not_awaited()

    async def test_hostname_resolution_is_ipv4_bounded_and_preserves_the_entered_port(self):
        namespace = dict(
            asyncio=asyncio,
            socket=socket,
            normalize_origin=normalize_origin,
            urlsplit=__import__("urllib.parse", fromlist=["urlsplit"]).urlsplit,
            ipaddress=__import__("ipaddress"),
            REQUEST_TIMEOUT_SECONDS=8,
            CannotConnect=CannotConnect,
        )
        resolve = production_body(ROOT / "provisioning.py", "async_resolve_origin", namespace)
        with patch.object(
            asyncio.get_running_loop(),
            "getaddrinfo",
            AsyncMock(return_value=[(None, None, None, None, ("192.0.2.5", 7000))]),
        ) as lookup:
            self.assertEqual(await resolve(ORIGIN), "http://192.0.2.5:7000")
            self.assertEqual(lookup.await_args.args, ("synthetic.invalid", 7000))
            self.assertEqual(lookup.await_args.kwargs["family"], socket.AF_INET)
