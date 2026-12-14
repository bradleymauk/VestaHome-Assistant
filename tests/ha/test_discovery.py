"""Real HA view objects with synthetic hosts only; no socket or real configuration."""

import base64
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, PropertyMock, patch

import pytest
from aiohttp import web
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from homeassistant.setup import async_setup_component
from yarl import URL

from custom_components.vestahome.discovery import PATH, RESPONSE
from custom_components.vestahome.discovery_http import (
    DiscoveryView,
    _async_register,
    async_schedule_discovery,
    async_set_discovery_ready,
)
from custom_components.vestahome.guided_enrollment import client_proof_message
from custom_components.vestahome.guided_enrollment_http import (
    EnrollmentIdentityView,
    EnrollmentProofView,
    PendingEnrollmentView,
)


@pytest.fixture(autouse=True)
async def notifications(hass):
    """Pairing persistence and notifications use only HA's temporary config."""
    assert await async_setup_component(hass, "persistent_notification", {})


def test_schedule_is_lazy_and_idempotent():
    hass = SimpleNamespace(data={})
    with patch("custom_components.vestahome.discovery_http.async_when_setup") as when:
        async_schedule_discovery(hass)
        async_schedule_discovery(hass)
    when.assert_called_once_with(hass, "http", _async_register)
    assert not hass.data["vestahome_discovery"]["ready"]


async def test_registration_and_presence_require_completed_setup_and_deny_stop(hass):
    register = Mock()
    hass.http = SimpleNamespace(register_view=register)
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    await _async_register(hass, "http")
    assert register.call_count == 6
    view = register.call_args_list[0].args[0]
    assert isinstance(view, DiscoveryView)
    assert view.url == PATH and view.requires_auth is False
    assert (await view.get(None)).status == 503
    await async_set_discovery_ready(hass, True)
    response = await view.get(None)
    assert response.status == 200 and response.body == RESPONSE
    assert response.content_type == "application/json"
    assert response.headers["Cache-Control"] == "no-store"
    await async_set_discovery_ready(hass, False)
    assert (await view.get(None)).status == 503
    await async_set_discovery_ready(hass, True)
    with patch.object(type(hass), "is_stopping", new_callable=PropertyMock, return_value=True):
        assert (await view.get(None)).status == 503


def pending_request(payload, address="192.168.1.10"):
    async def chunks(_size):
        yield payload

    return SimpleNamespace(
        transport=SimpleNamespace(get_extra_info=lambda _name: (address, 1234)),
        remote=address,
        headers={},
        content_type="application/json",
        content_length=None,
        content=SimpleNamespace(iter_chunked=chunks),
    )


async def test_secure_gateway_requires_an_active_generation_and_private_nonbrowser_peer(hass):
    register = Mock()
    hass.config.api = SimpleNamespace(use_ssl=False, port=8123)
    hass.http = SimpleNamespace(register_view=register)
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    view = register.call_args_list[5].args[0]
    assert view.url == "/api/vestahome/gateway/secure"
    with pytest.raises(web.HTTPForbidden):
        await view.get(pending_request(b""))
    await async_set_discovery_ready(hass, True)
    with pytest.raises(web.HTTPForbidden):
        await view.get(pending_request(b"", "203.0.113.5"))
    browser = pending_request(b"")
    browser.headers["Origin"] = "http://synthetic.invalid:8123"
    with pytest.raises(web.HTTPForbidden):
        await view.get(browser)


async def test_http_credential_claim_requires_configured_loopback_before_issuance(hass):
    register = Mock()
    hass.http = SimpleNamespace(register_view=register)
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    await async_set_discovery_ready(hass, True)
    view = register.call_args_list[4].args[0]
    request = pending_request(b"{}")
    request.secure = False
    assert view.url == "/api/vestahome/enrollment/claim"
    result = await view.post(request)
    assert result.status == 503
    assert json.loads(result.body) == {"error": "enrollment_unavailable"}


async def test_pending_endpoint_bounds_origin_and_lifetime_without_exposing_key(hass):
    register = Mock()
    hass.http = SimpleNamespace(register_view=register)
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    view = register.call_args_list[1].args[0]
    payload = json.dumps(
        {
            "version": 1,
            "operation": str(uuid.uuid4()),
            "label": "Synthetic computer",
            "client_key": base64.urlsafe_b64encode(bytes(32)).rstrip(b"=").decode(),
        }
    ).encode()
    assert (await view.post(pending_request(payload))).status == 503
    await async_set_discovery_ready(hass, True)
    assert (await view.post(pending_request(payload, "203.0.113.5"))).status == 403
    assert (await view.post(pending_request(b" " * 2049))).status == 413
    first = await view.post(pending_request(payload))
    assert first.status == 202
    assert first.headers["Cache-Control"] == "no-store"
    assert set(json.loads(first.body)) == {"version", "request", "state"}
    assert (await view.post(pending_request(payload))).body == first.body
    await async_set_discovery_ready(hass, False)
    assert (await view.post(pending_request(payload))).status == 503
    await async_set_discovery_ready(hass, True)
    # Unproved intake is intentionally ephemeral; only proved originals persist.
    assert (await view.post(pending_request(payload))).body != first.body


async def test_pending_proof_checks_the_real_signature_and_still_grants_no_credential(hass):
    register = Mock()
    hass.http = SimpleNamespace(register_view=register)
    with patch("custom_components.vestahome.discovery_http.async_when_setup"):
        async_schedule_discovery(hass)
    await _async_register(hass, "http")
    await async_set_discovery_ready(hass, True)
    views = [call.args[0] for call in register.call_args_list]
    intake, proof, identity = (
        next(view for view in views if type(view) is kind)
        for kind in (PendingEnrollmentView, EnrollmentProofView, EnrollmentIdentityView)
    )
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    operation = uuid.uuid4()
    payload = {
        "version": 1,
        "operation": str(operation),
        "label": "Synthetic computer",
        "client_key": base64.urlsafe_b64encode(public).rstrip(b"=").decode(),
    }
    response = await intake.post(pending_request(json.dumps(payload).encode()))
    request = uuid.UUID(json.loads(response.body)["request"])
    transcript = client_proof_message(operation, request, public)
    proof_payload = {"version": 1, "operation": str(operation), "request": str(request)}
    wrong = ec.generate_private_key(ec.SECP256R1())
    for signer, status in ((wrong, 403), (key, 200), (key, 200)):
        signature = signer.sign(transcript, ec.ECDSA(hashes.SHA256()))
        proof_payload["signature"] = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
        response = await proof.post(pending_request(json.dumps(proof_payload).encode()))
        assert response.status == status
        if status == 200:
            assert json.loads(response.body) == {
                "version": 1,
                "request": str(request),
                "state": "proved",
            }
    signed_request = pending_request(json.dumps(proof_payload).encode())
    signed_request.url = URL("http://homeassistant.local:8123/api/vestahome/enrollment/identity")
    first = await identity.post(signed_request)
    assert first.status == 200
    second = await identity.post(signed_request)
    assert second.status == 200
    value = json.loads(first.body)
    assert value["installation_key"] == json.loads(second.body)["installation_key"]
    assert value["origin"] == "http://homeassistant.local:8123/"
    assert set(value) == {
        "version",
        "origin",
        "operation",
        "request",
        "installation_key",
        "signature",
    }
    await async_set_discovery_ready(hass, False)
    await async_set_discovery_ready(hass, True)
    recovered = await intake.post(pending_request(json.dumps(payload).encode()))
    assert json.loads(recovered.body)["request"] == str(request)
    key_path = Path(hass.config.path("vestahome-guided-identity")) / "signing-key.der"
    key_path.write_bytes(b"broken")
    assert (await identity.post(signed_request)).status == 503
    assert key_path.read_bytes() == b"broken"
