"""Synthetic SSL/BIO ownership tests; no sockets, certificates or HA state."""

import asyncio
import ssl
import unittest

from custom_components.vestahome.guided_gateway_stream import (
    NETWORK_LIMIT,
    PROTOCOL,
    GuidedGatewayStream,
)
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class FakeTls:
    def __init__(self, incoming, outgoing):
        self.incoming, self.outgoing = incoming, outgoing
        self.write_needs_input = False
        self.large_output = False
        self.no_progress = False
        self.read_output = False

    def do_handshake(self):
        return None

    def selected_alpn_protocol(self):
        return PROTOCOL

    def read(self, size):
        if not self.incoming.pending:
            if self.read_output:
                self.outgoing.write(b"request")
                self.read_output = False
            raise ssl.SSLWantReadError()
        return self.incoming.read(size)

    def write(self, data):
        if self.no_progress:
            raise ssl.SSLWantWriteError()
        if self.write_needs_input:
            if not self.incoming.pending:
                raise ssl.SSLWantReadError()
            self.incoming.read(1)
            self.write_needs_input = False
        self.outgoing.write(b"A" * NETWORK_LIMIT + b"B" if self.large_output else data)
        self.large_output = False
        return len(data)


class Context:
    def wrap_bio(self, incoming, outgoing, *, server_side):
        assert server_side
        self.tls = FakeTls(incoming, outgoing)
        return self.tls


class Carrier:
    def __init__(self):
        self.input = asyncio.Queue()
        self.receiving = asyncio.Event()
        self.receives = 0
        self.active = 0
        self.maximum = 0
        self.writes = []

    async def receive(self):
        self.active += 1
        self.maximum = max(self.maximum, self.active)
        self.receives += 1
        self.receiving.set()
        try:
            return await self.input.get()
        finally:
            self.active -= 1

    async def send(self, data):
        self.writes.append(data)


class GuidedGatewayStreamTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_idle_read_does_not_block_upstream_push_write(self):
        carrier, context = Carrier(), Context()
        stream = GuidedGatewayStream(context, carrier.receive, carrier.send)
        try:
            await stream.authenticate()
            reader = asyncio.create_task(stream.read(6))
            await asyncio.wait_for(carrier.receiving.wait(), 2)
            await asyncio.wait_for(stream.write(b"event"), 2)
            self.assertEqual(carrier.writes, [b"event"])
            self.assertFalse(reader.done())
            carrier.input.put_nowait(b"client")
            self.assertEqual(await asyncio.wait_for(reader, 2), b"client")
            self.assertEqual(carrier.maximum, 1)
        finally:
            await stream.aclose()

    async def test_read_and_write_wanting_input_share_one_actual_receive(self):
        carrier, context = Carrier(), Context()
        stream = GuidedGatewayStream(context, carrier.receive, carrier.send)
        try:
            await stream.authenticate()
            reader = asyncio.create_task(stream.read(1))
            await asyncio.wait_for(carrier.receiving.wait(), 2)
            context.tls.write_needs_input = True
            writer = asyncio.create_task(stream.write(b"event"))
            carrier.input.put_nowait(b"xy")
            read, _ = await asyncio.wait_for(asyncio.gather(reader, writer), 2)
            self.assertIn(read, (b"x", b"y"))
            self.assertEqual(carrier.receives, 1)
            self.assertEqual(carrier.maximum, 1)
            self.assertEqual(carrier.writes, [b"event"])
        finally:
            await stream.aclose()

    async def test_output_flush_keeps_record_order_while_carrier_is_blocked(self):
        carrier, context = Carrier(), Context()
        entered, release = asyncio.Event(), asyncio.Event()

        async def send(data):
            carrier.writes.append(data)
            if len(carrier.writes) == 1:
                entered.set()
                await release.wait()

        stream = GuidedGatewayStream(context, carrier.receive, send)
        try:
            await stream.authenticate()
            context.tls.large_output = True
            first = asyncio.create_task(stream.write(b"first"))
            await asyncio.wait_for(entered.wait(), 2)
            second = asyncio.create_task(stream.write(b"second"))
            self.assertEqual(carrier.writes, [b"A" * NETWORK_LIMIT])
            release.set()
            await asyncio.wait_for(asyncio.gather(first, second), 2)
            self.assertEqual(carrier.writes, [b"A" * NETWORK_LIMIT, b"B", b"second"])
        finally:
            release.set()
            await stream.aclose()

    async def test_failed_shared_input_retires_both_waiters_without_another_receive(self):
        carrier, context = Carrier(), Context()
        stream = GuidedGatewayStream(context, carrier.receive, carrier.send)
        try:
            await stream.authenticate()
            reader = asyncio.create_task(stream.read(1))
            await asyncio.wait_for(carrier.receiving.wait(), 2)
            context.tls.write_needs_input = True
            writer = asyncio.create_task(stream.write(b"event"))
            carrier.input.put_nowait(None)
            results = await asyncio.wait_for(
                asyncio.gather(reader, writer, return_exceptions=True), 2
            )
            self.assertTrue(all(isinstance(result, EOFError) for result in results))
            self.assertEqual(carrier.receives, 1)
            self.assertEqual(carrier.maximum, 1)
            self.assertEqual(carrier.writes, [])
            with self.assertRaises(EOFError):
                await stream.write(b"late")
        finally:
            await stream.aclose()

    async def test_close_retains_receive_that_ignores_cancellation(self):
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def receive():
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            return b"late"

        async def send(_data):
            self.fail("A retired input cannot produce output")

        stream = GuidedGatewayStream(Context(), receive, send)
        await stream.authenticate()
        reader = asyncio.create_task(stream.read(1))
        await asyncio.wait_for(entered.wait(), 2)
        closing = asyncio.create_task(stream.aclose())
        try:
            await asyncio.wait_for(cancelled.wait(), 2)
            self.assertFalse(closing.done())
            closing.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await closing
            joined = asyncio.create_task(stream.aclose())
            self.assertFalse(joined.done())
        finally:
            release.set()
            await asyncio.wait_for(stream.aclose(), 2)
        await asyncio.wait_for(joined, 2)
        with self.assertRaises(EOFError):
            await reader

    async def test_cancelled_writer_and_close_drain_actual_blocked_output(self):
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def send(_data):
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()

        async def receive():
            self.fail("This output does not require input")

        stream = GuidedGatewayStream(Context(), receive, send)
        await stream.authenticate()
        writer = asyncio.create_task(stream.write(b"event"))
        await asyncio.wait_for(entered.wait(), 2)
        writer.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await writer
        closing = asyncio.create_task(stream.aclose())
        try:
            await asyncio.wait_for(cancelled.wait(), 2)
            self.assertFalse(closing.done())
            with self.assertRaises(EOFError):
                await stream.write(b"late")
        finally:
            release.set()
            await asyncio.wait_for(closing, 2)

    async def test_want_write_without_output_fails_instead_of_spinning(self):
        carrier, context = Carrier(), Context()
        stream = GuidedGatewayStream(context, carrier.receive, carrier.send)
        try:
            await stream.authenticate()
            context.tls.no_progress = True
            with self.assertRaises(ssl.SSLError):
                await stream.write(b"event")
            with self.assertRaises(EOFError):
                await stream.read(1)
        finally:
            await stream.aclose()

    async def test_close_during_want_read_flush_cannot_start_a_late_receive(self):
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def send(_data):
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()

        async def receive():
            self.fail("Closing output must not start a new unowned input read")

        context = Context()
        stream = GuidedGatewayStream(context, receive, send)
        await stream.authenticate()
        context.tls.read_output = True
        reader = asyncio.create_task(stream.read(1))
        await asyncio.wait_for(entered.wait(), 2)
        closing = asyncio.create_task(stream.aclose())
        try:
            await asyncio.wait_for(cancelled.wait(), 2)
            self.assertFalse(closing.done())
        finally:
            release.set()
            await asyncio.wait_for(closing, 2)
        with self.assertRaises(EOFError):
            await reader
