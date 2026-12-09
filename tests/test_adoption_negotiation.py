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
from custom_components.vestahome.gateway_library_adoption_wire import MAX_BOARDS, MAX_CATEGORIES
from custom_components.vestahome.gateway_library_adoption_wire import MAX_BYTES as OP_BYTES
from custom_components.vestahome.library_adoption_receipts import (
    FILENAME,
    MAX_OPERATIONS,
    MAX_RECEIPT_BYTES,
    AdoptionReceiptStore,
)
from tests import test_gateway_client_host as fixture
from tools import check_gateway_library_adoption as operation_vectors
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
    def test_pinned_operation_vectors_match_independent_codec(self):
        data = (
            pins.ROOT / "contracts/spec/test-vectors/home-assistant-library-adoption-v1.json"
        ).read_bytes()
        self.assertEqual(operation_vectors.check_document(data), 133)

    def test_pinned_shared_vectors_and_descriptor_match_independent_implementation(self):
        pins.import_or_check()
        data = (pins.ROOT / "contracts" / pins.DESCRIPTOR).read_bytes()
        descriptor = pins.descriptor(data)
        self.assertEqual(hashlib.sha256(data).hexdigest(), CONTRACT_SHA256)
        self.assertEqual(descriptor["limits"]["maximumRequestBytes"], OP_BYTES)
        self.assertEqual(descriptor["limits"]["maximumCategories"], MAX_CATEGORIES)
        self.assertEqual(descriptor["limits"]["maximumBoards"], MAX_BOARDS)
        self.assertEqual(descriptor["limits"]["maximumReceipts"], MAX_OPERATIONS)
        self.assertEqual(descriptor["limits"]["maximumReceiptBytes"], MAX_RECEIPT_BYTES)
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
    client_bind = fixture.ClientTransportTests.client_bind
    send = fixture.ClientTransportTests.send
    prepare_resume = fixture.ClientTransportTests.prepare_resume
    attach_library = fixture.ClientTransportTests.attach_library
    library_request = fixture.ClientTransportTests.library_request
    asyncSetUp = fixture.ClientTransportTests.asyncSetUp
    asyncTearDown = fixture.ClientTransportTests.asyncTearDown

    async def configure(self):
        library = await self.attach_library()
        store = AdoptionReceiptStore(self.root / "library" / FILENAME)
        library.adoption_receipts = store
        await self.send(await self.prepare_resume())
        return library, store

    async def test_supported_negotiation_retains_exact_owners_but_creates_no_receipt(self):
        library, store = await self.configure()
        self.assertFalse(store.path.exists())
        response = json.loads((await self.send(offer()))[1])
        self.assertEqual(response["status"], "supported")
        holder = next(iter(self.manager.clients))
        self.assertEqual(holder.client._adoption, (library.service, store))
        self.assertFalse(store.path.exists())
        self.assertFalse(store.marker.exists())

    async def test_unconfigured_or_mismatched_peer_refuses_without_disabling_reads(self):
        library, store = await self.configure()
        for request, status in (
            (offer(contract="0" * 64), "incompatible"),
            (offer(versions=[2]), "incompatible"),
            (offer(), "unsupported"),
        ):
            with self.subTest(status=status):
                if status == "unsupported":
                    library.adoption_receipts = None
                response = json.loads((await self.send(request))[1])
                self.assertEqual(response["status"], status)
                self.assertIsNone(response["selected"])
                self.assertIsNone(next(iter(self.manager.clients)).client._adoption)
                self.assertEqual(
                    json.loads((await self.send(self.library_request()))[1])["kind"], "categories"
                )
                self.assertFalse(store.path.exists())

    async def test_unresumed_client_cannot_negotiate(self):
        await self.attach_library()
        result = await self.send(offer())
        self.assertEqual(len(result), 3)
        self.assertEqual(result[1], "unconfirmed")

    async def test_changed_receipt_owner_requires_explicit_renegotiation(self):
        library, store = await self.configure()
        await self.send(offer())
        client = next(iter(self.manager.clients)).client
        library.adoption_receipts = AdoptionReceiptStore(store.path)
        self.assertNotEqual(client._adoption, (library.service, library.adoption_receipts))
        await self.send(offer())
        self.assertEqual(client._adoption, (library.service, library.adoption_receipts))

    async def test_no_negotiation_or_replaced_owner_never_invokes_adoption_worker(self):
        from custom_components.vestahome.gateway_approvals import ApprovalError
        from custom_components.vestahome.gateway_library_adoption_wire import (
            read_request as read_adoption,
        )
        from tests.test_gateway_library_adoption_wire import request

        library, store = await self.configure()
        client = next(iter(self.manager.clients)).client
        original = read_adoption(json.dumps(request()).encode())
        for negotiate in (False, True):
            if negotiate:
                await self.send(offer())
            target = store if not negotiate else AdoptionReceiptStore(store.path)
            with patch.object(library.service, "async_gateway_adoption") as worker:
                with self.assertRaises(ApprovalError):
                    await client.adopt_library_portable(
                        library.service, target, original, lambda: None
                    )
                worker.assert_not_called()
        self.assertFalse(store.path.exists())
