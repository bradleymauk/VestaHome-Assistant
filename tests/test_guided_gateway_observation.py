"""Pinned relay observation over synthetic same-socket peers, never HA/network."""

import asyncio
import json
import unittest
from unittest.mock import patch

from custom_components.vestahome.guided_gateway_relay import relay_guided_gateway
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_guided_gateway_websocket import RelayPeer


class NativeObservationPeer:
    def __init__(self, *, events=()):
        self.incoming = asyncio.Queue()
        self.incoming.put_nowait(dict(type="auth_required"))
        self.sent = []
        self.events = events
        self.readers = self.maximum_readers = 0

    async def receive(self):
        self.readers += 1
        self.maximum_readers = max(self.maximum_readers, self.readers)
        try:
            value = await self.incoming.get()
            return None if value is None else json.dumps(value)
        finally:
            self.readers -= 1

    async def send(self, raw):
        request = json.loads(raw)
        self.sent.append(request)
        if request["type"] == "auth":
            result = dict(type="auth_ok")
        else:
            result = dict(id=request["id"], type="result", success=True)
            if request["type"] == "vestahome/observe":
                result["result"] = dict(version=1, scopes=request["scopes"])
            elif request["type"] == "vestahome/observe_ack":
                result["result"] = None
        self.incoming.put_nowait(result)
        if request["type"] == "vestahome/observe":
            for event in self.events:
                self.incoming.put_nowait(dict(id=request["id"], type="event", event=event))


def commands():
    return [
        dict(type="auth", access_token="synthetic"),
        dict(id=1, type="vestahome/connection/check", version=1),
        dict(id=2, type="vestahome/gateway/client", payload="{}"),
        dict(id=3, type="vestahome/observe", scopes=["boards", "library"]),
    ]


def signal(sequence="1"):
    return dict(version=1, subscription=3, sequence=sequence, scopes=["boards"])


class InteractiveClient:
    def __init__(self, received):
        self.incoming = asyncio.Queue()
        for command in commands():
            self.incoming.put_nowait(command)
        self.sent, self.received = [], received

    async def receive(self):
        value = await self.incoming.get()
        return None if value is None else json.dumps(value)

    async def send(self, raw):
        value = json.loads(raw)
        self.sent.append(value)
        await self.received(self, value)


class GuidedGatewayObservationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_same_socket_client_can_subscribe_after_existing_gateway_commands(self):
        client, upstream = RelayPeer(commands()), NativeObservationPeer()
        await asyncio.wait_for(relay_guided_gateway(client, upstream), 2)
        self.assertEqual(upstream.sent, commands())
        self.assertEqual(client.sent[-1]["result"], dict(version=1, scopes=["boards", "library"]))

    async def test_unsolicited_event_allows_ordinary_client_read_before_ack_on_same_socket(self):
        async def received(client, value):
            if value.get("id") == 3 and value["type"] == "result":
                client.incoming.put_nowait(
                    dict(id=4, type="vestahome/gateway/client", payload="{}")
                )
            elif value.get("id") == 4:
                client.incoming.put_nowait(
                    dict(id=5, type="vestahome/observe_ack", subscription=3, sequence="1")
                )
            elif value.get("id") == 5:
                client.incoming.put_nowait(None)

        upstream, client = NativeObservationPeer(events=[signal()]), InteractiveClient(received)
        await asyncio.wait_for(relay_guided_gateway(client, upstream), 2)
        self.assertEqual(
            [row["type"] for row in upstream.sent[-2:]],
            ["vestahome/gateway/client", "vestahome/observe_ack"],
        )
        self.assertEqual(
            [row["event"] for row in client.sent if row["type"] == "event"], [signal()]
        )
        self.assertEqual(upstream.maximum_readers, 1)

    async def test_held_rotation_preview_allows_primary_result_to_overtake_it(self):
        await self._verify_primary_overtakes_preview(dict(version=2, op="rotation_get"))

    async def test_held_note_preview_allows_primary_result_to_overtake_it(self):
        await self._verify_primary_overtakes_preview(
            dict(
                version=2,
                product="Note",
                op="get",
                identity="11111111-1111-4111-8111-111111111111",
            )
        )

    async def _verify_primary_overtakes_preview(self, payload):
        preview = dict(
            id=4,
            type="vestahome/gateway/client",
            payload=json.dumps(payload),
            rotation_preview=True,
        )
        primary = dict(id=5, type="vestahome/gateway/client", payload="{}")

        class HeldPreviewPeer(NativeObservationPeer):
            async def send(self, raw):
                request = json.loads(raw)
                if request.get("rotation_preview") is True:
                    self.sent.append(request)
                    return
                await super().send(raw)
                if request.get("id") == 5:
                    self.incoming.put_nowait(dict(id=4, type="result", success=True))

        async def received(client, value):
            if value.get("id") == 3:
                client.incoming.put_nowait(preview)
                client.incoming.put_nowait(primary)
            elif value.get("id") == 4:
                client.incoming.put_nowait(None)

        upstream, client = HeldPreviewPeer(), InteractiveClient(received)
        await asyncio.wait_for(relay_guided_gateway(client, upstream), 2)
        self.assertEqual(upstream.sent[-2:], [preview, primary])
        self.assertEqual([row["id"] for row in client.sent[-2:]], [5, 4])
        self.assertEqual(upstream.maximum_readers, 1)

    async def test_terminal_bypasses_unacknowledged_event_and_is_forwarded_once(self):
        terminal = dict(version=1, subscription=3, closed=True, reason="authority_changed")

        async def received(client, value):
            if value.get("event", {}).get("closed"):
                client.incoming.put_nowait(None)

        upstream = NativeObservationPeer(events=[signal(), terminal])
        client = InteractiveClient(received)
        await asyncio.wait_for(relay_guided_gateway(client, upstream), 2)
        self.assertEqual(
            [row["event"] for row in client.sent if row["type"] == "event"], [signal(), terminal]
        )
        self.assertEqual(len(upstream.sent), 4)

    async def test_invalid_subscribe_or_ack_never_reaches_native_socket(self):
        for rejected in (
            dict(id=3, type="get_states"),
            dict(id=3, type="vestahome/observe", scopes=["computers"]),
            dict(id=3, type="vestahome/observe", scopes=["boards", "boards"]),
            dict(id=3, type="vestahome/observe", scopes=["boards"], actor="claimed"),
            dict(id=True, type="vestahome/observe", scopes=["boards"]),
            dict(id=2**31, type="vestahome/observe", scopes=["boards"]),
            dict(id=3, type="vestahome/observe_ack", subscription=3, sequence="1"),
        ):
            with self.subTest(command=rejected):
                upstream = NativeObservationPeer()
                with self.assertRaises(ValueError):
                    await asyncio.wait_for(
                        relay_guided_gateway(RelayPeer(commands()[:3] + [rejected]), upstream), 2
                    )
                self.assertEqual(upstream.sent, commands()[:3])

    async def test_subscribe_before_any_client_exchange_is_rejected_locally(self):
        upstream = NativeObservationPeer()
        with self.assertRaises(ValueError):
            await relay_guided_gateway(RelayPeer(commands()[:2] + [commands()[3]]), upstream)
        self.assertEqual(upstream.sent, commands()[:2])

    async def test_invalid_event_shapes_sequences_or_payloads_close_before_delivery(self):
        for events in (
            [signal("2")],
            [signal("01")],
            [signal(str(2**63))],
            [signal() | dict(subscription=4)],
            [signal() | dict(scopes=["computers"])],
            [signal() | dict(message="private-canary")],
            [signal(), signal("2")],
            [dict(version=1, subscription=3, closed=True, reason="private-canary")],
        ):

            async def received(_client, _value):
                pass

            with self.subTest(events=events):
                client = InteractiveClient(received)
                with self.assertRaises(ValueError) as failure:
                    await asyncio.wait_for(
                        relay_guided_gateway(client, NativeObservationPeer(events=events)), 2
                    )
                self.assertNotIn("private-canary", str(failure.exception))
                self.assertLessEqual(sum(row["type"] == "event" for row in client.sent), 1)

    async def test_slow_event_delivery_bounds_commands_without_queuing_multiple_results(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def received(client, value):
            if value.get("id") == 3 and value["type"] == "result":
                client.incoming.put_nowait(
                    dict(id=4, type="vestahome/gateway/client", payload="{}")
                )
                client.incoming.put_nowait(
                    dict(id=5, type="vestahome/gateway/client", payload="{}")
                )
            if value["type"] == "event":
                entered.set()
                await release.wait()
            if value.get("id") == 5:
                client.incoming.put_nowait(None)

        client, upstream = InteractiveClient(received), NativeObservationPeer(events=[signal()])
        task = asyncio.create_task(relay_guided_gateway(client, upstream))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            self.assertNotIn(5, [row.get("id") for row in upstream.sent])
            self.assertFalse(task.done())
        finally:
            release.set()
            await asyncio.wait_for(task, 2)

    async def test_cleanup_retains_ignoring_cancel_native_read_until_actual_completion(self):
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        upstream = NativeObservationPeer()
        receive = upstream.receive

        async def held_receive():
            if len(upstream.sent) >= 4 and upstream.incoming.empty():
                entered.set()
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    cancelled.set()
                    await release.wait()
                return None
            return await receive()

        upstream.receive = held_receive
        task = asyncio.create_task(relay_guided_gateway(RelayPeer(commands()), upstream))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            await asyncio.wait_for(cancelled.wait(), 2)
            self.assertFalse(task.done())
        finally:
            release.set()
            await asyncio.wait_for(task, 2)

    async def test_only_actual_command_reply_is_deadlined_not_quiet_subscription_input(self):
        subscribed = asyncio.Event()

        async def received(client, value):
            if value.get("id") == 3:
                subscribed.set()

        with patch("custom_components.vestahome.guided_gateway_relay._COMMAND_SECONDS", 0.05):
            client = InteractiveClient(received)
            task = asyncio.create_task(relay_guided_gateway(client, NativeObservationPeer()))
            try:
                await asyncio.wait_for(subscribed.wait(), 2)
                await asyncio.sleep(0.1)
                self.assertFalse(task.done())
            finally:
                client.incoming.put_nowait(None)
                await asyncio.wait_for(task, 2)

    async def test_missing_command_reply_times_out_without_replaying(self):
        upstream = NativeObservationPeer()
        send = upstream.send

        async def held_send(raw):
            if json.loads(raw)["type"] == "vestahome/gateway/client":
                upstream.sent.append(json.loads(raw))
                return
            await send(raw)

        upstream.send = held_send
        with patch("custom_components.vestahome.guided_gateway_relay._COMMAND_SECONDS", 0.01):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(relay_guided_gateway(RelayPeer(commands()), upstream), 2)
        self.assertEqual(upstream.sent, commands()[:3])

    async def test_decision_wait_survives_command_deadline_and_drains_on_disconnect(self):
        for disconnect in (False, True):
            upstream = NativeObservationPeer()
            send = upstream.send
            entered, received = asyncio.Event(), asyncio.Event()
            context = dict(
                version=1, coordinator="coordinator", client="computer", challenge="challenge"
            )
            payload = dict(
                context, kind="reconcile-watch", history="history", operationId="operation"
            )
            if not disconnect:
                payload = dict(
                    context,
                    kind="approval-watch",
                    history="history",
                    identityRevision="1",
                    request=dict(
                        context,
                        kind="request",
                        operation="resume",
                        epoch="1",
                        revision="1",
                        review="review",
                        scopes=["content"],
                        boards=[],
                    ),
                )
            request = dict(
                id=2,
                type="vestahome/gateway/client",
                payload=json.dumps(payload),
            )

            async def held_send(
                raw, request=request, upstream=upstream, entered=entered, send=send
            ):
                value = json.loads(raw)
                if value == request:
                    upstream.sent.append(value)
                    entered.set()
                else:
                    await send(raw)

            async def reply(client, value, received=received):
                if value.get("id") == 2:
                    received.set()

            upstream.send = held_send
            client = InteractiveClient(reply)
            while not client.incoming.empty():
                client.incoming.get_nowait()
            for command in (*commands()[:2], request):
                client.incoming.put_nowait(command)
            with patch("custom_components.vestahome.guided_gateway_relay._COMMAND_SECONDS", 0.05):
                task = asyncio.create_task(relay_guided_gateway(client, upstream))
                try:
                    await asyncio.wait_for(entered.wait(), 2)
                    await asyncio.sleep(0.1)
                    self.assertFalse(task.done())
                    if not disconnect:
                        upstream.incoming.put_nowait(dict(id=2, type="result", success=True))
                        await asyncio.wait_for(received.wait(), 2)
                finally:
                    client.incoming.put_nowait(None)
                    await asyncio.wait_for(task, 2)
            self.assertEqual(upstream.sent, [*commands()[:2], request])
            self.assertEqual(upstream.readers, 0)
