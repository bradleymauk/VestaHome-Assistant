"""Execute production adapter bodies without importing HA or opening sockets.

The installed lane separately verifies HA decorators/registration. These tests
exercise the actual lease/user/owner guard, not a reimplemented predicate.
"""

import ast
import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.errors import LocalApiError
from custom_components.vestahome.frontend_targets import shared_execution_required
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.note_schedule_request import execute_note_schedule
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR
from custom_components.vestahome.schedule_wire import NativeSchedulePayload, encode
from tests.test_animation_player import SocketFreeTestLoop


def production_body(path, name, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(item for item in tree.body if getattr(item, "name", None) == name)
    if isinstance(node, ast.AsyncFunctionDef):
        node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


class ScheduleAuthorityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_authority_changes_while_awaiting_claim_never_dispatch(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        lease = production_body(root / "library_websocket.py", "_RequestLease", {})
        namespace = dict(
            __name__="custom_components.vestahome.schedule_websocket",
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            ScheduleError=ScheduleError,
            LibraryError=LibraryError,
            LibraryStorageError=LibraryStorageError,
            LocalApiError=LocalApiError,
            DATA_KEY="owner",
            LEASE="lease",
            _RequestLease=lease,
            ASSISTANT_ACTOR=ASSISTANT_ACTOR,
            NativeSchedulePayload=NativeSchedulePayload,
            shared_execution_required=shared_execution_required,
            execute_note_schedule=execute_note_schedule,
            encode=encode,
        )
        adapter = production_body(root / "schedule_websocket.py", "websocket_schedules", namespace)
        for mode in (
            "disconnect",
            "revoke",
            "user",
            "owner",
            "runtime",
            "shutdown",
            "note-revoke",
            "note-replace",
        ):
            with self.subTest(mode=mode):
                entered, release = asyncio.Event(), asyncio.Event()
                sends, replies = [], []

                async def manual(
                    _payload, *, admission, publisher, entered=entered, release=release, sends=sends
                ):
                    self.assertEqual(publisher, ASSISTANT_ACTOR)
                    entered.set()
                    await release.wait()
                    admission()
                    sends.append("dispatch")
                    return "{}"

                scheduler = SimpleNamespace(manual=manual, closed=False)

                async def schedules(entered=entered, release=release):
                    entered.set()
                    await release.wait()
                    return {"entries": []}

                owner = SimpleNamespace(
                    scheduler=scheduler, note_playground=SimpleNamespace(schedules=schedules)
                )
                user = SimpleNamespace(is_admin=True)
                client = SimpleNamespace(
                    user=user,
                    subscriptions={},
                    send_result=lambda *args, replies=replies: replies.append(args),
                    send_error=lambda *args, replies=replies: replies.append(args),
                )
                token = SimpleNamespace(token_type="normal", user=user)
                hass = SimpleNamespace(
                    data={"owner": owner},
                    config=SimpleNamespace(time_zone="UTC"),
                    auth=SimpleNamespace(
                        async_get_refresh_token=lambda _identity, token=token: token
                    ),
                )
                task = asyncio.create_task(
                    adapter(
                        hass,
                        client,
                        {
                            "id": 1,
                            "type": "vestahome/schedules",
                            "payload": '{"product":"Note","op":"list"}'
                            if mode.startswith("note-")
                            else json.dumps(
                                dict(
                                    op="publish_now",
                                    id=str(uuid4()),
                                    store_id=str(uuid4()),
                                    generation="1",
                                    request_id=str(uuid4()),
                                    revision=1,
                                    confirm=True,
                                    override_quiet=False,
                                )
                            ),
                        },
                    )
                )
                try:
                    async with asyncio.timeout(2):
                        await entered.wait()
                    if mode == "disconnect":
                        client.subscriptions["lease"]()
                    elif mode in ("revoke", "note-revoke"):
                        user.is_admin = False
                    elif mode == "note-replace":
                        owner.note_playground = object()
                    elif mode == "user":
                        client.user = SimpleNamespace(is_admin=True)
                    elif mode == "owner":
                        hass.data["owner"] = object()
                    elif mode == "runtime":
                        owner.scheduler = SimpleNamespace(closed=False)
                    else:
                        scheduler.closed = True
                finally:
                    release.set()
                await task
                self.assertEqual(sends, [])
                self.assertEqual(len(replies), 0 if mode == "disconnect" else 1)
                if mode.startswith("note-"):
                    self.assertEqual(
                        replies[0][1],
                        "unauthorized" if mode == "note-revoke" else "schedules_unavailable",
                    )
                self.assertEqual(client.subscriptions, {})
