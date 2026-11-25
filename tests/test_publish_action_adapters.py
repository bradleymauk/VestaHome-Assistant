"""Execute actual adapter bodies with inert HA bases and fake transport, like schedule fixtures."""

import asyncio
import json
import logging
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome._protocol import encode_message
from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus, ReadbackStatus
from custom_components.vestahome.errors import (
    CannotConnect,
    DeliveryUncertain,
    LocalApiError,
    OperationBusy,
)
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.publication_scope import ROTATION_SLOT
from custom_components.vestahome.publish_action_service import publish_from_action
from custom_components.vestahome.publish_action_settings import PublishActionError, baseline
from custom_components.vestahome.publish_actions_host import KEY
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_publish_actions import context, fixture
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).resolve().parents[1] / "custom_components/vestahome"


class Base:
    def __class_getitem__(cls, item):
        return cls


def coordinator_type(send):
    return production_body(
        ROOT / "coordinator.py",
        "BoardCoordinator",
        dict(
            __package__="custom_components.vestahome",
            PresentationSource=type("PresentationBase", (), {}),
            DataUpdateCoordinator=type("CoordinatorBase", (Base,), {}),
            HomeAssistant=object,
            ConfigEntry=object,
            LogicalMessage=LogicalMessage,
            callback=lambda method: method,
            PublishStatus=PublishStatus,
            ReadbackStatus=ReadbackStatus,
            OperationBusy=OperationBusy,
            LocalApiError=LocalApiError,
            DeliveryUncertain=DeliveryUncertain,
            encode_message=encode_message,
            asyncio=asyncio,
            _LOGGER=logging.getLogger("vestahome.synthetic-null"),
            async_publish_message=send,
        ),
    )


class PublishActionAdapterTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.host, self.hass, _, _ = fixture()
        self.hass.data = {KEY: self.host}
        self.addAsyncCleanup(self.host.stop)
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        self.host.save("physical", baseline(None), selected, lambda: None)
        self.sends = 0

    def coordinator(self, send=None):
        async def successful(*_args, **_options):
            self.sends += 1

        kind = coordinator_type(send or successful)
        owner = object.__new__(kind)
        owner.hass = self.hass
        from custom_components.vestahome.activity import BoardActivity

        owner.activity = BoardActivity(self.hass, "physical")
        owner._action_target = "physical"
        owner._history = None
        owner._closing = False
        owner._publishing = False
        owner._generation = 0
        owner._read_task = None
        owner._read_lock = asyncio.Lock()
        owner._draft = object()
        owner._verification_tasks = set()
        owner._invalidate_readback = lambda: None
        owner._schedule_refresh = lambda: None
        owner._notify_presentation = lambda: None

        async def readback(*_args):
            return None

        owner._async_readback = readback
        return owner

    async def drain(self, owner):
        tasks = tuple(self.host.dispatcher.tasks | owner._verification_tasks)
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), 1)

    async def test_real_ack_hook_releases_send_lock_and_failure_keeps_acknowledgement(self):
        owner = self.coordinator()

        async def action():
            self.assertFalse(owner._read_lock.locked())
            self.assertFalse(owner._publishing)
            raise RuntimeError("PRIVATE ACTION BODY")

        self.hass.services.callback = action
        await owner._async_publish_captured(LogicalMessage.blank())
        await self.drain(owner)
        self.assertEqual(self.sends, 1)
        self.assertEqual(owner.publish_status, PublishStatus.ACKNOWLEDGED)
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "failed")

    async def test_failed_or_cancelled_physical_send_never_admits_action(self):
        for error in (CannotConnect(), asyncio.CancelledError()):

            async def failed(*_args, _error=error, **_options):
                raise _error

            owner = self.coordinator(failed)
            with self.assertRaises(type(error)):
                await owner._async_publish_captured(LogicalMessage.blank())
            self.assertFalse(self.host.dispatcher.tasks)
            self.assertEqual(self.hass.services.calls, [])

    async def test_rotation_ack_keeps_matching_physical_read_out_of_observed_history(self):
        records = []

        async def metadata():
            return NS(revision=len(records)), []

        async def observe(record, revision):
            records.append((record, revision))

        owner = self.coordinator()
        owner._history = PublishHistory(
            NS(async_history_metadata=metadata, async_observe_history=observe),
            "synthetic",
            lambda: "Synthetic",
            "physical",
        )
        published = LogicalMessage.blank()
        changed = json.loads(published.to_json())
        changed["bits"][0][0] = "A"
        external = LogicalMessage.from_json(json.dumps(changed))
        await owner._history.observed(external)
        scope = ROTATION_SLOT.set(True)
        try:
            await owner._async_publish_captured(published)
            await self.drain(owner)
        finally:
            ROTATION_SLOT.reset(scope)
        await owner._history.observed(published)
        self.assertEqual(records, [])
        await owner._history.observed(external)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0][0].summary.source, "observed")

    async def test_quiet_hours_or_policy_admission_failure_never_sends_or_starts_script(self):
        for reason in ("quiet_hours", "policy_denied"):
            owner = self.coordinator()

            def blocked(reason=reason):
                raise PermissionError(reason)

            with self.assertRaises(PermissionError):
                await owner._async_publish_captured(LogicalMessage.blank(), admission=blocked)
            self.assertEqual(self.sends, 0)
            self.assertFalse(self.host.dispatcher.tasks)
            self.assertEqual(self.hass.services.calls, [])

    async def test_physical_publish_returns_after_ack_without_waiting_for_script_start(self):
        owner = self.coordinator()
        entered, release = asyncio.Event(), asyncio.Event()

        async def starting():
            self.assertEqual(owner.publish_status, PublishStatus.ACKNOWLEDGED)
            entered.set()
            await release.wait()

        self.hass.services.callback = starting
        try:
            await asyncio.wait_for(owner._async_publish_captured(LogicalMessage.blank()), 1)
            await asyncio.wait_for(entered.wait(), 1)
            self.assertEqual(self.sends, 1)
            self.assertFalse(release.is_set())
            self.assertTrue(self.host.dispatcher.tasks)
        finally:
            release.set()
            await self.drain(owner)

    async def test_action_origin_service_uses_real_publisher_without_recursive_action(self):
        owner = self.coordinator()
        owner.async_publish = owner._async_publish_captured
        entry = self.hass.config_entries.rows[0]
        root = context()
        self.host.dispatcher.remember(root)
        call = NS(
            context=context(root.id),
            data=dict(entry_id="physical", message=LogicalMessage.blank().to_json()),
        )
        modules = {
            "custom_components.vestahome.websocket": NS(
                _loaded_board=lambda _hass, key: (entry, owner) if key == "physical" else None
            )
        }
        with patch.dict(sys.modules, modules):
            await publish_from_action(self.hass, self.host, call)
        await self.drain(owner)
        self.assertEqual(self.sends, 1)
        self.assertEqual(self.hass.services.calls, [])
        call.data["message"] = json.loads(LogicalMessage.blank().to_json())
        with patch.dict(sys.modules, modules):
            await publish_from_action(self.hass, self.host, call)
        await self.drain(owner)
        self.assertEqual(self.sends, 2)
        self.assertEqual(self.hass.services.calls, [])
        call.context = context()
        with patch.dict(sys.modules, modules), self.assertRaises(PublishActionError):
            await publish_from_action(self.hass, self.host, call)

    async def test_rotation_member_metadata_reaches_the_normal_ack_hook(self):
        owner = self.coordinator()
        owner.async_publish = owner._async_publish_captured
        member = uuid4()
        run_id = uuid4()
        board_id = uuid4()
        run = NS(
            id=run_id,
            publisher="vhc_original",
            definition=NS(
                entries=[
                    NS(board_id=board_id, message=LogicalMessage.blank(), transition=None)
                    for _ in range(2)
                ]
            ),
        )
        slot = NS(entry_index=0, entry=member, slot=3)
        checks = []
        binding = NS(
            coordinator=owner,
            check_target=lambda host: checks.append(host),
            access=object(),
            scheduled=False,
        )
        runtime = object.__new__(ConnectedRotationHost)
        runtime.bindings = {run_id: binding}
        runtime.available_for = lambda _run: {board_id}

        async def call(function, *args):
            return function(*args)

        runtime.call = call
        await runtime.publish(run, slot)
        self.assertTrue(checks)
        await self.drain(owner)
        metadata = self.hass.services.calls[0][2]["variables"]["vestahome"]
        self.assertEqual(metadata["rotation_id"], str(run_id))
        self.assertEqual(metadata["member_id"], str(member))
        self.assertEqual(metadata["occurrence"], 3)
        self.assertEqual(metadata["publisher_id"], "vhc_original")

    async def test_real_websocket_body_rejects_nonadmin_and_arbitrary_service_fields(self):
        handler = production_body(
            ROOT / "publish_actions_websocket.py",
            "websocket_publish_actions",
            dict(KEY=KEY, PublishActionError=PublishActionError),
        )
        replies = []
        errors = []
        connection = NS(
            user=NS(is_admin=True),
            send_result=lambda *args: replies.append(args),
            send_error=lambda *args: errors.append(args),
        )
        await handler(
            self.hass, connection, dict(id=1, type="vestahome/publish_actions", action="read")
        )
        self.assertEqual(len(replies), 1)
        await handler(
            self.hass,
            connection,
            dict(id=2, type="vestahome/publish_actions", action="read", service="light.turn_on"),
        )
        connection.user = NS(is_admin=False)
        await handler(
            self.hass, connection, dict(id=3, type="vestahome/publish_actions", action="read")
        )
        self.assertEqual(len(errors), 2)
        self.assertEqual(len(replies), 1)
