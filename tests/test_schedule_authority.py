"""Execute production adapter bodies without importing HA or opening sockets.

The installed lane separately verifies HA decorators/registration. These tests
exercise the actual lease/user/owner guard, not a reimplemented predicate.
"""

import ast
import asyncio
import json
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication_content import decode
from custom_components.vestahome.domain.rotations import BoardRotation
from custom_components.vestahome.domain.scheduling import ScheduleError, definition_content
from custom_components.vestahome.errors import LocalApiError
from custom_components.vestahome.frontend_targets import shared_execution_required
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR
from custom_components.vestahome.schedule_wire import NativeSchedulePayload, encode
from tests import test_scheduling as schedules
from tests.schedule_due_fixture import target_change
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import MemoryStore


def production_body(path, name, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(item for item in tree.body if getattr(item, "name", None) == name)
    if isinstance(node, ast.AsyncFunctionDef):
        node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


class ScheduleAuthorityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    def setUp(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        lease = production_body(root / "library_websocket.py", "_RequestLease", {})
        namespace = dict(
            __name__="custom_components.vestahome.schedule_websocket",
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            ScheduleError=ScheduleError,
            decode=decode,
            definition_content=definition_content,
            BoardRotation=BoardRotation,
            LibraryError=LibraryError,
            LibraryStorageError=LibraryStorageError,
            LocalApiError=LocalApiError,
            DATA_KEY="owner",
            LEASE="lease",
            _RequestLease=lease,
            ASSISTANT_ACTOR=ASSISTANT_ACTOR,
            NativeSchedulePayload=NativeSchedulePayload,
            shared_execution_required=shared_execution_required,
            encode=encode,
        )
        self.adapter = production_body(
            root / "schedule_websocket.py", "websocket_schedules", namespace
        )

    async def test_native_schedule_resume_rechecks_owner_and_visibility_on_loop(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        await schedules.ScheduleRuntimeTests.asyncSetUp(self)
        epoch = 0
        target = (object(), self.target)
        owner = SimpleNamespace(scheduler=self.runtime, service=self.service)
        hass = SimpleNamespace(
            data={"owner": owner},
            config=SimpleNamespace(time_zone="UTC"),
            auth=SimpleNamespace(
                async_get_refresh_token=lambda _: SimpleNamespace(token_type="normal")
            ),
        )
        replies = []
        client = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            refresh_token_id="test",
            subscriptions={},
            send_result=lambda _, result: replies.append(json.loads(result["payload"])),
            send_error=lambda _, code, message: replies.append(code),
        )

        def visible(_):
            asyncio.get_running_loop()
            return True

        self.adapter.__globals__["_loaded_board"] = lambda _hass, _target: target
        self.runtime.target_visible = visible
        self.runtime.target_visibility_stamp = lambda _: epoch
        recheck = CommitFence._check_on_loop

        def retire(fence):
            nonlocal epoch
            epoch += 1
            recheck(fence)

        async def submit(command):
            await self.adapter(
                hass, client, dict(id=1, type="vestahome/schedules", payload=json.dumps(command))
            )
            self.assertEqual(client.subscriptions, {})
            return replies.pop()

        with patch("custom_components.vestahome.schedule_wire.datetime", wraps=datetime) as clock:
            clock.now.return_value = schedules.NOW
            state = await self.worker(self.store.snapshot)
            identity = str(uuid4())
            create = schedules.request(state, id=identity, definition=schedules.definition())
            self.target.publish_status = "sending"
            self.assertEqual(await submit(create), "target_unavailable")
            self.assertEqual(await self.worker(self.store.snapshot), state)
            self.target.publish_status = "acknowledged"
            self.target.readback_status = "pending"
            self.assertEqual(await submit(create), "target_unavailable")
            self.assertEqual(await self.worker(self.store.snapshot), state)
            self.target.readback_status = "matched"
            self.assertEqual((await submit(create))["entries"][0]["state"], "active")
            owner.note_playground = NotePlayground(MemoryStore())
            combined = await submit(dict(op="list", installation=True))
            self.assertEqual(combined["installation"]["entries"][0]["id"], identity)
            self.assertEqual(combined["target"]["entries"], [])
            self.assertEqual(
                await submit(dict(op="list", installation=1)), "invalid_schedule_request"
            )
            await self.runtime.pause_for_visibility({"synthetic"})
            paused = await self.worker(self.store.snapshot)
            resume = schedules.request(
                paused, "resume", id=identity, revision=paused["entries"][0]["revision"]
            )
            for flag in ("private", "confirmed"):
                with self.subTest(flag=flag):
                    self.assertEqual(
                        await submit(resume | {flag: True}), "invalid_schedule_request"
                    )
                    self.assertEqual(await self.worker(self.store.snapshot), paused)
            with patch.object(CommitFence, "_check_on_loop", retire):
                self.assertEqual(await submit(resume), "target_unavailable")
            self.assertEqual(await self.worker(self.store.snapshot), paused)

            def start_readback(fence):
                self.target.readback_status = "pending"
                recheck(fence)

            with patch.object(CommitFence, "_check_on_loop", start_readback):
                self.assertEqual(await submit(resume), "target_unavailable")
            self.assertEqual(await self.worker(self.store.snapshot), paused)
            self.target.readback_status = "matched"
            self.assertEqual((await submit(resume))["entries"][0]["state"], "active")
            self.assertEqual(self.sends, [])

    worker = schedules.ScheduleRuntimeTests.worker

    async def test_note_commit_and_result_require_current_native_authority(self):
        from tests.test_note_playground import FileStore

        for stage in ("load", "commit", "reply", "publish_commit", "publish_reply"):
            for change in ("provision", "revoke", "unload"):
                with self.subTest(stage=stage, change=change), TemporaryDirectory() as root:
                    await self.check_note_authority(FileStore(Path(root) / "note"), stage, change)
        with TemporaryDirectory() as root:
            await self.check_note_authority(FileStore(Path(root) / "note"), "commit", "visibility")

    async def check_note_authority(self, store, stage, change):
        now = datetime(2026, 12, 1, tzinfo=UTC)
        note = NotePlayground(store)
        page = await target_change(
            note,
            0,
            "create",
            now,
            local="2026-12-02T08:00",
            repeat="once",
            timezone="UTC",
            proposed=NoteMessage.blank(),
        )
        scheduler = schedules.ScheduleRuntime(
            SimpleNamespace(), lambda _: None, lambda: "UTC", clock=lambda: now
        )
        owner = SimpleNamespace(scheduler=scheduler, note_playground=note)
        user = SimpleNamespace(id="admin", is_admin=True)
        hass = SimpleNamespace(
            data={"owner": owner},
            config=SimpleNamespace(time_zone="UTC"),
            auth=SimpleNamespace(
                async_get_refresh_token=lambda _: SimpleNamespace(token_type="normal")
            ),
        )
        replies = []
        client = SimpleNamespace(
            user=user,
            subscriptions={},
            send_result=lambda _, result: replies.append(json.loads(result["payload"])),
            send_error=lambda _, code, message: replies.append(code),
        )
        operation = str(uuid4())
        original = dict(op="original", store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID, operation=operation)
        request = (
            dict(op="list")
            if stage == "load"
            else dict(
                op="delete",
                store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                generation="1",
                id=page["entries"][0]["id"],
                confirm=True,
                request_id=operation,
            )
        )

        if change == "visibility":
            del request["confirm"]
            request.update(
                op="edit",
                definition=dict(
                    target_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                    message=NoteMessage.blank().to_data(),
                    options={},
                    local="2026-12-02T09:00",
                    repeat="once",
                ),
            )
        if stage.startswith("publish_"):
            stage = stage.removeprefix("publish_")
            request.update(op="publish_now", revision=1, override_quiet=False)

        async def submit(command):
            payload = json.dumps(dict(product="Note", **command))
            await self.adapter(
                hass, client, dict(id=1, type="vestahome/schedules", payload=payload)
            )
            self.assertEqual(client.subscriptions, {})

        entered, release = asyncio.Event(), asyncio.Event()
        method = "async_load_schedule_read" if stage == "load" else "async_save_with_history"
        action = getattr(store, method)

        async def held(*args, **kwargs):
            if stage != "commit":
                result = await action(*args, **kwargs)
            entered.set()
            await release.wait()
            return await action(*args, **kwargs) if stage == "commit" else result

        with patch.object(store, method, held):
            task = asyncio.create_task(submit(request))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                if change == "provision":
                    owner.connected_required = True
                elif change == "visibility":
                    # A Hide and Show while the worker waits retires the reviewed target.
                    note.visibility_epoch += 1
                elif change == "revoke":
                    user.is_admin = False
                else:
                    owner.scheduler = None
            finally:
                release.set()
            await task
        self.assertEqual(len(replies), 1)
        self.assertIsInstance(replies[0], str)
        owner.scheduler, owner.connected_required, user.is_admin = scheduler, True, True
        owner.note_playground = NotePlayground(type(store)(store.path))
        reopened = await owner.note_playground.schedules()
        self.assertEqual(reopened["entries"], [] if stage == "reply" else page["entries"])
        await submit(original)
        self.assertEqual(
            replies[-1]["receipt"],
            {"request_id": operation, "revision": 2} if stage == "reply" else None,
        )
        await submit(original | {"collection": str(uuid4())})
        self.assertEqual(replies[-1], "connected_policy_required")
        await submit(dict(op="list"))
        self.assertEqual(replies[-1], "connected_policy_required")
        user.id = "other"
        await submit(original)
        self.assertIsNone(replies[-1]["receipt"])
        self.assertEqual(await owner.note_playground.schedules(), reopened)

    async def test_authority_changes_while_awaiting_claim_never_dispatch(self):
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
                    _payload,
                    *,
                    admission,
                    publisher,
                    target_commit,
                    entered=entered,
                    release=release,
                    sends=sends,
                ):
                    self.assertIsNone(target_commit)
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
                    self.adapter(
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
