"""Exercise the Note Local API adapter with a disposable response and no sockets."""

import asyncio
import json
import sys
import unittest
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from unittest.mock import patch

from custom_components.vestahome._protocol import publication_payload
from custom_components.vestahome.const import MAX_RESPONSE_BYTES
from custom_components.vestahome.domain.configuration import ConnectionDraft
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.errors import (
    BoardTypeMismatch,
    CannotConnect,
    DeliveryUncertain,
    InvalidAuth,
    InvalidPublishMessage,
    InvalidTransition,
    LocalApiError,
)
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body


class Response:
    def __init__(self, payload=b"", *, status=200, headers=None):
        self.status = status
        self.headers = headers or {}
        self.content = self
        self.payload = payload
        self.chunks = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        if self.chunks is not None:
            await self.chunks.aclose()

    def iter_chunked(self, size):
        self.chunks = self._iter_chunked(size)
        return self.chunks

    async def _iter_chunked(self, size):
        for offset in range(0, len(self.payload), size):
            yield self.payload[offset : offset + size]


def note_client():
    path = Path(__file__).parents[1] / "custom_components/vestahome/client.py"
    spec = spec_from_file_location("custom_components.vestahome._note_test_client", path)
    module = module_from_spec(spec)
    # The Windows offline lane omits aiohttp. Only borrow its public transport
    # types here, and exercise the production methods against the fake session.
    http = SimpleNamespace(ClientSession=object, ClientTimeout=dict, ClientError=OSError)
    with patch.dict(sys.modules, {"aiohttp": http}):
        spec.loader.exec_module(module)
    return module


class NoteClientTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def setUp(self):
        self.connection = ConnectionDraft("http://note.invalid:7000", "synthetic-note-key")
        self.client = note_client()
        self.calls = []
        self.session = SimpleNamespace(get=self.get, post=self.post)
        self.response = Response()

    def get(self, url, **kwargs):
        return self.request("get", url, kwargs)

    def post(self, url, **kwargs):
        return self.request("post", url, kwargs)

    def request(self, method, url, kwargs):
        self.calls.append((method, url, kwargs))
        if isinstance(self.response, BaseException):
            raise self.response
        return self.response

    async def test_setup_verifies_the_declared_product_with_a_single_read(self):
        @contextmanager
        def private_session(_hass):
            yield self.session

        verify = production_body(
            Path(__file__).parents[1] / "custom_components/vestahome/connection.py",
            "async_verify_connection",
            dict(
                HomeAssistant=object,
                ConnectionDraft=ConnectionDraft,
                Literal=Literal,
                LogicalMessage=LogicalMessage,
                NoteMessage=NoteMessage,
                _private_session=private_session,
                async_read_message=self.client.async_read_message,
                async_read_note_message=self.client.async_read_note_message,
            ),
        )
        for product, frame_type, rows, columns in (
            ("Flagship", LogicalMessage, 6, 22),
            ("Note", NoteMessage, 3, 15),
        ):
            self.response = Response(json.dumps([[0] * columns for _ in range(rows)]).encode())
            self.assertIsInstance(await verify(None, self.connection, product=product), frame_type)
        with self.assertRaises(ValueError):
            await verify(None, self.connection, product="Array")
        with self.assertRaises(BoardTypeMismatch):
            await verify(None, self.connection, product="Flagship")
        self.assertEqual([call[0] for call in self.calls], ["get"] * 3)

    async def test_note_reads_bare_and_wrapped_frames_and_sends_exact_matrix(self):
        matrix = [[0] * 15 for _ in range(3)]
        matrix[0][0] = 62
        for readback in (matrix, {"message": matrix}):
            self.response = Response(json.dumps(readback).encode())
            message = await self.client.async_read_note_message(self.session, self.connection)
            self.assertEqual(message.bits[0][0], "Heart")
            self.assertEqual(message.bits[2][14], "Blank")
            self.response = Response(status=204)
            await self.client.async_send_note_message(self.session, self.connection, message)
        self.assertEqual([method for method, _, _ in self.calls], ["get", "post"] * 2)
        for method, url, kwargs in self.calls:
            self.assertEqual(url, "http://note.invalid:7000/local-api/message")
            self.assertEqual(kwargs["headers"]["X-Vestaboard-Local-Api-Key"], "synthetic-note-key")
            self.assertIs(kwargs["allow_redirects"], False)
            if method == "post":
                self.assertEqual(json.loads(kwargs["data"]), matrix)

    async def test_coordinator_connection_sends_the_typed_note_frame_once(self):
        sessions = []

        @contextmanager
        def private_session(_hass):
            sessions.append(self.session)
            yield self.session

        publish = production_body(
            Path(__file__).parents[1] / "custom_components/vestahome/connection.py",
            "async_publish_message",
            dict(
                HomeAssistant=object,
                ConnectionDraft=ConnectionDraft,
                LogicalMessage=LogicalMessage,
                NoteMessage=NoteMessage,
                _private_session=private_session,
                publication_payload=publication_payload,
                _async_send_payload=self.client._async_send_payload,
            ),
        )
        matrix = [[0] * 15 for _ in range(3)]
        matrix[-1][-1] = 62
        self.response = Response(json.dumps(matrix).encode())
        frame = await self.client.async_read_note_message(self.session, self.connection)
        with self.assertRaises(InvalidTransition):
            await publish(None, self.connection, frame, step_size=1)
        self.assertEqual(sessions, [])
        self.response = TimeoutError()
        with self.assertRaises(DeliveryUncertain):
            await publish(None, self.connection, frame)
        self.assertEqual(len(sessions), 1)
        self.assertEqual([call[0] for call in self.calls], ["get", "post"])
        self.assertEqual(json.loads(self.calls[-1][2]["data"]), matrix)

    async def test_note_rejects_malformed_or_oversized_readback(self):
        matrix = [[0] * 15 for _ in range(3)]
        malformed = (
            ("json", b"{"),
            ("duplicate envelope", b'{"message":[],"message":[]}'),
            ("narrow matrix", json.dumps([[0] * 14 for _ in range(3)]).encode()),
            ("oversized", b" " * (MAX_RESPONSE_BYTES + 1)),
        )
        matrix[0][0] = 71
        for label, payload in (*malformed, ("unsupported code", json.dumps(matrix).encode())):
            with self.subTest(label=label):
                self.calls.clear()
                self.response = Response(payload)
                with self.assertRaises(LocalApiError) as failure:
                    await self.client.async_read_note_message(self.session, self.connection)
                self.assertIs(type(failure.exception), LocalApiError)
                self.assertEqual([call[0] for call in self.calls], ["get"])

    async def test_note_rejects_flagship_readback_and_unencodable_publish(self):
        self.response = Response(json.dumps([[0] * 22 for _ in range(6)]).encode())
        with self.assertRaises(BoardTypeMismatch):
            await self.client.async_read_note_message(self.session, self.connection)
        filled = NoteMessage(tuple(("Filled",) * 15 for _ in range(3)))
        with self.assertRaises(InvalidPublishMessage):
            await self.client.async_send_note_message(self.session, self.connection, filled)
        self.assertEqual([call[0] for call in self.calls], ["get"])

    async def test_http_failure_does_not_repeat_or_expose_response(self):
        for method, status, expected in (
            ("get", 401, InvalidAuth),
            ("post", 403, InvalidAuth),
            ("get", 307, LocalApiError),
            ("post", 503, LocalApiError),
        ):
            with self.subTest(method=method, status=status):
                self.response = Response(b"private response", status=status)
                await self.assert_one_failure(method, expected)

    async def test_transport_failure_and_cancellation_are_never_retried(self):
        for method, expected in (("get", CannotConnect), ("post", DeliveryUncertain)):
            for fault in (TimeoutError, OSError, asyncio.CancelledError):
                with self.subTest(method=method, fault=fault):
                    cancelled = fault is asyncio.CancelledError
                    self.response = fault() if cancelled else fault("private response")
                    await self.assert_one_failure(method, fault if cancelled else expected)

    async def test_bad_acknowledgement_is_uncertain_and_never_retried(self):
        for response in (
            Response(b" " * (MAX_RESPONSE_BYTES + 1)),
            Response(headers={"Content-Encoding": "gzip"}),
        ):
            self.response = response
            await self.assert_one_failure("post", DeliveryUncertain)

    async def test_note_accepts_an_identity_acknowledgment_at_the_size_limit(self):
        self.response = Response(b"x" * MAX_RESPONSE_BYTES)
        await self.client.async_send_note_message(
            self.session, self.connection, NoteMessage.blank()
        )
        self.assertEqual([call[0] for call in self.calls], ["post"])

    async def test_uncertain_publish_leaves_readback_to_the_caller(self):
        self.response = OSError("private response")
        await self.assert_one_failure("post", DeliveryUncertain)

        matrix = [[0] * 15 for _ in range(3)]
        matrix[0][0] = 62
        self.response = Response(json.dumps(matrix).encode())
        observed = await self.client.async_read_note_message(self.session, self.connection)
        self.assertEqual(observed.bits[0][0], "Heart")
        self.assertEqual([call[0] for call in self.calls], ["post", "get"])

    async def assert_one_failure(self, method, expected):
        self.calls.clear()
        with self.assertRaises(expected) as failure:
            if method == "get":
                await self.client.async_read_note_message(self.session, self.connection)
            else:
                await self.client.async_send_note_message(
                    self.session, self.connection, NoteMessage.blank()
                )
        self.assertIs(type(failure.exception), expected)
        self.assertNotIn("private response", str(failure.exception))
        self.assertEqual([call[0] for call in self.calls], [method])
