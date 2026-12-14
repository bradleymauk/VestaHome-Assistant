"""Pinned metadata and real candidate client admission; no HA, sockets or keys."""

import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from custom_components.vestahome._adoption_contract import CONTRACT_SHA256
from custom_components.vestahome.gateway_adoption_negotiation import (
    MAX_BYTES,
    read_request,
    read_response,
)
from tests import test_gateway_client_host as fixture
from tools import import_adoption_contracts as pins


def offer(**changes):
    return {
        "version": 1,
        "kind": "library-adoption-negotiate",
        "request": "11111111-1111-4111-8111-111111111111",
        "versions": [1],
        "contract": CONTRACT_SHA256,
    } | changes


class NegotiationCodecTests(unittest.TestCase):
    def test_pinned_shared_vectors_and_descriptor_match_independent_implementation(self):
        pins.import_or_check()
        data = (pins.ROOT / "contracts" / pins.DESCRIPTOR).read_bytes()
        descriptor = pins.descriptor(data)
        self.assertEqual(hashlib.sha256(data).hexdigest(), CONTRACT_SHA256)
        self.assertEqual(descriptor["wire"]["requestKind"], "library-adoption")
        corpus = json.loads(
            (
                pins.ROOT
                / "contracts/spec/test-vectors/home-assistant-library-adoption-negotiation-v1.json"
            ).read_bytes()
        )
        self.assertEqual(len(corpus["cases"]), 18)
        self.assertEqual(len({case["name"] for case in corpus["cases"]}), 18)
        for case in corpus["cases"]:
            with self.subTest(case=case["name"]):
                request = read_request(
                    case["request"].replace("$contract", CONTRACT_SHA256).encode()
                )
                accepted = request is not None
                if case["response"] is not None:
                    self.assertTrue(accepted)
                    accepted = (
                        read_response(
                            case["response"].replace("$contract", CONTRACT_SHA256).encode(), request
                        )
                        is not None
                    )
                self.assertEqual(accepted, case["accepted"])

    def test_malformed_metadata_never_throws_or_exposes_inputs(self):
        for data in (
            b"",
            b"\xff",
            b"\xef\xbb\xbf{}",
            b" " * (MAX_BYTES + 1),
            b"[" * 100,
            b'{"version":NaN}',
        ):
            self.assertIsNone(read_request(data))
        for change in (
            {"request": "invalid"},
            {"contract": "G" * 64},
            {"versions": [1] * 9},
            {"versions": [2147483648]},
            {"versions": [True]},
        ):
            self.assertIsNone(read_request(json.dumps(offer(**change)).encode()))
        self.assertIsNone(read_response(b"{}", None))

    def test_additive_pin_rejects_forgery_without_changing_ordinary_pins(self):
        contents = {path: (pins.ROOT / "contracts" / path).read_bytes() for path in pins.PATHS}
        lock = json.loads((pins.ROOT / pins.LOCK).read_bytes())
        baseline = (pins.ROOT / "contracts/locks/contracts.lock.json").read_bytes()
        for field, value in (
            ("revision", "main"),
            ("repository", "https://untrusted.invalid/"),
            ("schemaVersion", True),
        ):
            altered = copy.deepcopy(lock)
            altered[field] = value
            with self.assertRaises(ValueError):
                pins.authenticate(contents, altered)
        altered = dict(contents)
        altered[pins.DESCRIPTOR] += b" "
        with self.assertRaises(ValueError):
            pins.authenticate(altered, lock)
        altered_descriptor = json.loads(contents[pins.DESCRIPTOR])
        altered_descriptor["version"] = 1.0
        with self.assertRaises(ValueError):
            pins.descriptor(json.dumps(altered_descriptor).encode())
        pins.import_or_check()
        self.assertEqual((pins.ROOT / "contracts/locks/contracts.lock.json").read_bytes(), baseline)


class NegotiationHostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ClientTransportTests.loop_factory
    make_store = fixture.ClientTransportTests.make_store
    make_host = fixture.ClientTransportTests.make_host
    capture = fixture.ClientTransportTests.capture
    commit = fixture.ClientTransportTests.commit
    bind = fixture.ClientTransportTests.bind
    reconnect_library = fixture.ClientTransportTests.reconnect_library
    client_bind = fixture.ClientTransportTests.client_bind
    send = fixture.ClientTransportTests.send
    prepare_resume = fixture.ClientTransportTests.prepare_resume
    attach_library = fixture.ClientTransportTests.attach_library
    library_result = fixture.ClientTransportTests.library_result
    asyncSetUp = fixture.ClientTransportTests.asyncSetUp
    asyncTearDown = fixture.ClientTransportTests.asyncTearDown

    async def test_retired_negotiation_refuses_without_disabling_current_reads(self):
        await self.attach_library()
        await self.send(await self.prepare_resume())
        for request in (offer(contract="0" * 64), offer(versions=[2]), offer()):
            with self.subTest(request=request):
                response = json.loads((await self.send(request))[1])
                self.assertEqual(response["status"], "unsupported")
                self.assertIsNone(response["selected"])
                self.assertTrue((await self.library_result("categories"))["entries"])

    async def test_unresumed_client_cannot_negotiate(self):
        await self.attach_library()
        result = await self.send(offer())
        self.assertEqual(len(result), 3)
        self.assertEqual(result[1], "unconfirmed")

    async def test_v1_adoption_request_never_reaches_the_worker(self):
        library = await self.attach_library()
        resume = await self.prepare_resume()
        await self.send(resume)
        self.assertEqual(json.loads((await self.send(offer()))[1])["status"], "unsupported")
        vectors = json.loads(
            (
                pins.ROOT / "contracts/spec/test-vectors/home-assistant-library-adoption-v1.json"
            ).read_bytes()
        )
        operation_cases = {
            case["name"]: case["request"]
            for case in vectors["cases"]
            if case["name"] in {"prepare", "execute", "reconcile"}
            and case["accepted"]
            and case["response"] is None
        }
        self.assertEqual(set(operation_cases), {"prepare", "execute", "reconcile"})
        with patch.object(
            library.connected_library,
            "request",
            side_effect=AssertionError("Retired adoption frame reached the Library worker"),
        ) as worker:
            for phase, payload in operation_cases.items():
                with self.subTest(phase=phase):
                    self.assertEqual((await self.send(raw=payload))[1], "unconfirmed")
                    await self.reconnect_library(resume)
            worker.assert_not_called()
        self.assertTrue((await self.library_result("categories"))["entries"])
