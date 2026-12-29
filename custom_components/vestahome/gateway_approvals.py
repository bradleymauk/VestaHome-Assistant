"""Private approval snapshots, not a sync wire contract or active authority."""

import asyncio
import ipaddress
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .gateway_authorization import SCOPES, GatewayAuthorizationError, Registration, _identity

MAX_REVISION = 2**63 - 1
MAX_BYTES = 2 * 1024 * 1024


class ApprovalError(Exception):
    """Constant private-storage failure; no identities, SQL or paths."""

    def __init__(self):
        super().__init__("gateway_approval_unconfirmed")


def check_admission(loop, *, closed):
    """Reject new use after retirement, caller cancellation or an event-loop change.

    Disposal and worker drains must remain possible after cancellation.
    Host-specific identity, readiness and grant checks remain with their owners.
    """
    try:
        current = asyncio.get_running_loop()
    except RuntimeError:
        raise ApprovalError() from None
    task = asyncio.current_task()
    if current is not loop or closed or (task is not None and task.cancelling()):
        raise ApprovalError()


def protected_root(value):
    """Conservative ASCII root admission only, never endpoint/identity proof."""
    try:
        if type(value) is not str or len(value) > 2048 or not value.isascii():
            raise ApprovalError()
        if (
            re.fullmatch(r"https?://(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::[0-9]{1,5})?/?", value)
            is None
        ):
            raise ApprovalError()
        uri = urlsplit(value)
        if not uri.hostname or (uri.port is not None and not 1 <= uri.port <= 65535):
            raise ApprovalError()
        if ":" in uri.hostname:
            # IPv6/dual-stack remains deferred under BACK-080, matching clients.
            raise ApprovalError()
        elif len(uri.hostname) > 253 or any(
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) is None
            for label in uri.hostname.split(".")
        ):
            raise ApprovalError()
        try:
            address = ipaddress.IPv4Address(uri.hostname)
        except ipaddress.AddressValueError:
            address = None
        if address is not None and not any(address in network for network in _LOCAL_NETWORKS):
            raise ApprovalError()
        return value
    except ValueError:
        raise ApprovalError() from None


_LOCAL_NETWORKS = tuple(
    ipaddress.ip_network(value)
    for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16")
)


def validate_row(row, revision):
    if type(row) is not Registration:
        raise ApprovalError()
    for value in (row.client, row.user, row.token):
        _identity(value)
    if (
        type(row.epoch) is not int
        or not 1 <= row.epoch <= revision
        or type(row.scopes) is not frozenset
        or not row.scopes
        or not row.scopes <= SCOPES
        or type(row.boards) is not frozenset
        or len(row.boards) > 1024
    ):
        raise ApprovalError()
    for board in row.boards:
        _identity(board)


@dataclass(frozen=True, repr=False)
class ApprovalState:
    """Complete immutable approval intent; loading never activates registrations."""

    origin: str
    coordinator: str
    revision: int = 0
    rows: tuple[Registration, ...] = ()

    def __post_init__(self):
        try:
            protected_root(self.origin)
            _identity(self.coordinator)
            if (
                type(self.revision) is not int
                or not 0 <= self.revision <= MAX_REVISION
                or type(self.rows) is not tuple
                or len(self.rows) > 256
            ):
                raise ApprovalError()
            for row in self.rows:
                validate_row(row, self.revision)
            for name in ("client", "token", "epoch"):
                if len({getattr(row, name) for row in self.rows}) != len(self.rows):
                    raise ApprovalError()
            if self.rows != tuple(sorted(self.rows, key=lambda row: row.client)):
                raise ApprovalError()
        except GatewayAuthorizationError:
            raise ApprovalError() from None

    def approve(self, user, token, client, scopes, boards):
        row = Registration(client, user, token, self.revision + 1, scopes, boards)
        try:
            validate_row(row, self.revision + 1)
        except GatewayAuthorizationError:
            raise ApprovalError() from None
        return ApprovalState(
            self.origin,
            self.coordinator,
            self.revision + 1,
            tuple(sorted((*self.rows, row), key=lambda item: item.client)),
        )

    def unpair(self, client, epoch):
        if type(epoch) is not int or not any(
            row.client == client and row.epoch == epoch for row in self.rows
        ):
            raise ApprovalError()
        return ApprovalState(
            self.origin,
            self.coordinator,
            self.revision + 1,
            tuple(row for row in self.rows if row.client != client),
        )

    def encode(self):
        payload = json.dumps(
            {
                "version": 1,
                "origin": self.origin,
                "coordinator": self.coordinator,
                "revision": self.revision,
                "registrations": [
                    {
                        "client": row.client,
                        "user": row.user,
                        "token_id": row.token,
                        "epoch": row.epoch,
                        "scopes": sorted(row.scopes),
                        "boards": sorted(row.boards),
                    }
                    for row in self.rows
                ],
            },
            ensure_ascii=True,
            separators=(",", ":"),
        )
        if len(payload) > MAX_BYTES:
            raise ApprovalError()
        return payload

    @classmethod
    def decode(cls, payload):
        from .gateway_pairing_json import _pairs

        try:
            if type(payload) is not str or len(payload.encode("utf-8")) > MAX_BYTES:
                raise ApprovalError()
            value = json.loads(payload, object_pairs_hook=_pairs)
            if (
                type(value) is not dict
                or set(value) != {"version", "origin", "coordinator", "revision", "registrations"}
                or type(value["version"]) is not int
                or value["version"] != 1
                or type(value["registrations"]) is not list
                or len(value["registrations"]) > 256
            ):
                raise ApprovalError()
            rows = tuple(_decode_row(row) for row in value["registrations"])
            return cls(value["origin"], value["coordinator"], value["revision"], rows)
        except ValueError, TypeError, KeyError, RecursionError, GatewayAuthorizationError:
            raise ApprovalError() from None


def _decode_row(row):
    if type(row) is not dict or set(row) != {
        "client",
        "user",
        "token_id",
        "epoch",
        "scopes",
        "boards",
    }:
        raise ApprovalError()
    for name, limit in (("scopes", 3), ("boards", 1024)):
        values = row[name]
        if (
            type(values) is not list
            or len(values) > limit
            or any(type(item) is not str for item in values)
            or values != sorted(set(values))
        ):
            raise ApprovalError()
    return Registration(
        row["client"],
        row["user"],
        row["token_id"],
        row["epoch"],
        frozenset(row["scopes"]),
        frozenset(row["boards"]),
    )
