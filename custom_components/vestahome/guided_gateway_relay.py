"""Relay only the existing VestaHome client commands to a same-host HA socket."""

import asyncio
import contextvars
import json
import re

from .connected_library_wire import is_rotation_preview_request
from .gateway_client_frame import read_resume
from .gateway_reconciliation import read_document
from .guided_gateway_websocket import MAX_MESSAGE_BYTES

_COMPATIBILITY = "vestahome/connection/check"
_CLIENT = "vestahome/gateway/client"
_OBSERVE = "vestahome/observe"
_ACK = "vestahome/observe_ack"
_SCOPES = frozenset({"library", "schedules", "history", "boards", "display"})
_COMMAND_SECONDS = 15


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate gateway field")
        result[name] = value
    return result


def _document(raw):
    if type(raw) is not str or not 0 < len(raw.encode("utf-8")) <= MAX_MESSAGE_BYTES:
        raise ValueError("Invalid gateway document")
    value = json.loads(raw, object_pairs_hook=_unique)
    if type(value) is not dict:
        raise ValueError("Invalid gateway document")
    return value


def _scopes(value):
    if (
        type(value) is not list
        or not 1 <= len(value) <= len(_SCOPES)
        or any(type(scope) is not str or scope not in _SCOPES for scope in value)
        or len(set(value)) != len(value)
    ):
        raise ValueError("Invalid gateway observation scopes")
    return frozenset(value)


def _decision_watch(request):
    if request["type"] != _CLIENT:
        return False
    raw = request["payload"]
    try:
        kind = _document(raw).get("kind")
        if kind == "approval-watch":
            return read_resume(raw.encode("utf-8")) is not None
        if kind == "reconcile-watch":
            return read_document(raw.encode("utf-8")) is not None
    except ValueError, RecursionError:
        pass
    return False


class _Relay:
    """One primary command, one optional Rotation preview and one acknowledged event."""

    def __init__(self, client, upstream, previous):
        self.client, self.upstream, self.previous = client, upstream, previous
        self.pending = None
        self.preview_id = None
        self.subscription, self.scopes = None, None
        self.sequence, self.outstanding = 0, False
        self.client_started, self.closed, self.observing = False, False, False

    def command(self, request):
        identifier, kind = request.get("id"), request.get("type")
        if type(identifier) is not int or not self.previous < identifier <= 2147483647:
            raise ValueError("Gateway command is out of scope")
        if kind == _CLIENT:
            fields = {"id", "type", "payload"}
            if request.get("rotation_preview") is True:
                fields.add("rotation_preview")
            if set(request) != fields or type(request["payload"]) is not str:
                raise ValueError("Gateway command is out of scope")
            if "rotation_preview" in fields and (
                not self.observing
                or self.preview_id is not None
                or not is_rotation_preview_request(request["payload"].encode("utf-8"))
            ):
                raise ValueError("Gateway preview is out of scope")
        elif kind == _OBSERVE:
            if (
                not self.client_started
                or self.subscription is not None
                or set(request) != {"id", "type", "scopes"}
            ):
                raise ValueError("Gateway command is out of scope")
            self.scopes = _scopes(request["scopes"])
            self.subscription = identifier
        elif kind == _ACK:
            if (
                self.closed
                or not self.outstanding
                or set(request) != {"id", "type", "subscription", "sequence"}
                or type(request["subscription"]) is not int
                or request["subscription"] != self.subscription
                or type(request["sequence"]) is not str
                or request["sequence"] != str(self.sequence)
            ):
                raise ValueError("Gateway command is out of scope")
        else:
            raise ValueError("Gateway command is out of scope")
        self.previous = identifier

    async def clients(self):
        next_read = None
        try:
            raw = await self.client.receive()
            while raw is not None:
                request = _document(raw)
                self.command(request)
                if request.get("rotation_preview") is True:
                    self.preview_id = request["id"]
                    await self.upstream.send(raw)
                    raw = await self.client.receive()
                    continue
                completed = asyncio.get_running_loop().create_future()
                self.pending = request, completed
                await self.upstream.send(raw)
                if _decision_watch(request):
                    # Read control frames and notice a disconnected desktop while
                    # the native handler owns the pending decision.
                    next_read = asyncio.create_task(self.client.receive())
                    await asyncio.wait((completed, next_read), return_when=asyncio.FIRST_COMPLETED)
                    if not completed.done():
                        if next_read.result() is None:
                            return
                        raise ValueError("Gateway command already pending")
                    raw = await next_read
                    next_read = None
                else:
                    async with asyncio.timeout(_COMMAND_SECONDS):
                        await completed
                    raw = await self.client.receive()
        finally:
            if next_read is not None:
                next_read.cancel()
                await asyncio.gather(next_read, return_exceptions=True)

    def event(self, response):
        if (
            set(response) != {"id", "type", "event"}
            or type(response["id"]) is not int
            or response["id"] != self.subscription
            or self.closed
            or not self.observing
        ):
            raise ValueError("Invalid gateway observation event")
        value = response["event"]
        if (
            type(value) is not dict
            or type(value.get("version")) is not int
            or value["version"] != 1
            or type(value.get("subscription")) is not int
            or value["subscription"] != self.subscription
        ):
            raise ValueError("Invalid gateway observation event")
        if set(value) == {"version", "subscription", "closed", "reason"}:
            if (
                value["closed"] is not True
                or type(value["reason"]) is not str
                or value["reason"] not in {"authority_changed", "unavailable"}
            ):
                raise ValueError("Invalid gateway observation event")
            self.closed = True
            return
        if (
            set(value) != {"version", "subscription", "sequence", "scopes"}
            or self.outstanding
            or type(value["sequence"]) is not str
            or re.fullmatch(r"[1-9][0-9]{0,18}", value["sequence"]) is None
            or int(value["sequence"]) != self.sequence + 1
            or int(value["sequence"]) > 2**63 - 1
            or not _scopes(value["scopes"]).issubset(self.scopes)
        ):
            raise ValueError("Invalid gateway observation event")
        self.sequence += 1
        self.outstanding = True

    async def results(self):
        while True:
            raw = await self.upstream.receive()
            response = _document(raw)
            if response.get("type") == "event":
                self.event(response)
                await self.client.send(raw)
                continue
            if (
                response.get("type") == "result"
                and type(response.get("id")) is int
                and response["id"] == self.preview_id
            ):
                self.preview_id = None
                await self.client.send(raw)
                continue
            if self.pending is None:
                raise ValueError("Gateway response does not match the command")
            request, completed = self.pending
            if (
                response.get("type") != "result"
                or type(response.get("id")) is not int
                or response["id"] != request["id"]
            ):
                raise ValueError("Gateway response does not match the command")
            self.result(request, response)
            await self.client.send(raw)
            self.pending = None
            completed.set_result(None)

    def result(self, request, response):
        kind = request["type"]
        if kind == _CLIENT:
            self.client_started |= response.get("success") is True
        if kind not in {_OBSERVE, _ACK}:
            return
        success = response.get("success")
        fields = {"id", "type", "success", "result" if success is True else "error"}
        if type(success) is not bool or set(response) != fields:
            raise ValueError("Invalid gateway observation result")
        if not success:
            error = response["error"]
            if (
                type(error) is not dict
                or set(error) != {"code", "message"}
                or type(error["code"]) is not str
                or type(error["message"]) is not str
                or not 0 < len(error["code"]) <= 128
                or len(error["message"]) > 1024
            ):
                raise ValueError("Invalid gateway observation result")
            self.closed = True
            return
        if kind == _OBSERVE:
            value = response["result"]
            if (
                type(value) is not dict
                or set(value) != {"version", "scopes"}
                or type(value["version"]) is not int
                or value["version"] != 1
                or _scopes(value["scopes"]) != self.scopes
            ):
                raise ValueError("Invalid gateway observation result")
            self.observing = True
        elif response["result"] is not None:
            raise ValueError("Invalid gateway observation result")
        else:
            self.outstanding = False

    async def run(self):
        client = asyncio.create_task(self.clients(), context=contextvars.Context())
        upstream = asyncio.create_task(self.results(), context=contextvars.Context())
        try:
            done, _ = await asyncio.wait((client, upstream), return_when=asyncio.FIRST_COMPLETED)
            await (client if client in done else upstream)
        finally:
            for task in (client, upstream):
                task.cancel()
            await asyncio.gather(client, upstream, return_exceptions=True)


async def _handshake(client, upstream):
    challenge = await upstream.receive()
    if _document(challenge).get("type") != "auth_required":
        raise ValueError("Missing gateway authentication challenge")
    await client.send(challenge)
    auth = await client.receive()
    if auth is None:
        return
    document = _document(auth)
    if (
        set(document) != {"type", "access_token"}
        or document["type"] != "auth"
        or type(document["access_token"]) is not str
        or not 0 < len(document["access_token"]) <= 4096
    ):
        raise ValueError("Invalid gateway authentication message")
    await upstream.send(auth)
    del auth, document
    result = await upstream.receive()
    state = _document(result).get("type")
    if state not in ("auth_ok", "auth_invalid"):
        raise ValueError("Invalid gateway authentication result")
    await client.send(result)
    if state != "auth_ok":
        return
    while (command := await client.receive()) is not None:
        request = _document(command)
        identifier = request.get("id")
        if (
            request.get("type") != _COMPATIBILITY
            or type(identifier) is not int
            or not 1 <= identifier <= 2147483647
        ):
            raise ValueError("Gateway command is out of scope")
        await upstream.send(command)
        reply = await upstream.receive()
        response = _document(reply)
        if (
            response.get("type") != "result"
            or type(response.get("id")) is not int
            or response["id"] != identifier
        ):
            raise ValueError("Gateway response does not match the command")
        await client.send(reply)
        # Native handlers on this same socket remain the authority for Resume,
        # scopes and roles; the relay never parses or adopts the private payload.
        return identifier


async def relay_guided_gateway(client, upstream):
    """Preserve native HA authentication and serialize primary commands."""
    async with asyncio.timeout(_COMMAND_SECONDS):
        identifier = await _handshake(client, upstream)
    if identifier is not None:
        await _Relay(client, upstream, identifier).run()
