"""Execute actual adapter bodies with inert HA bases and fake transport, like schedule fixtures."""

import asyncio
import json
import logging
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from custom_components.vestahome._protocol import publication_payload
from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.const import (
    CONF_PRODUCT,
    DOMAIN,
    PLAYGROUND_UNIQUE_ID,
    board_poll_interval,
)
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import (
    LogicalMessage,
    MessageFormatError,
    NoteMessage,
)
from custom_components.vestahome.domain.publication import PublishStatus, ReadbackStatus
from custom_components.vestahome.errors import (
    BoardTypeMismatch,
    CannotConnect,
    DeliveryUncertain,
    InvalidAuth,
    InvalidTransition,
    LocalApiError,
    OperationBusy,
)
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.playground_presentation import board_display_name
from custom_components.vestahome.publication_scope import ROTATION_SLOT
from custom_components.vestahome.publish_action_service import publish_from_action
from custom_components.vestahome.publish_action_settings import PublishActionError, baseline
from custom_components.vestahome.publish_actions_host import KEY
from tests.native_socket_fixture import native_socket
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_connected_playground_publication import presentation_type
from tests.test_note_playground import MemoryStore, publish_frame
from tests.test_publish_actions import context, fixture
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).resolve().parents[1] / "custom_components/vestahome"


class Base:
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, hass, *_args, **_kwargs):
        self.hass = hass


async def native_store(case, coordinator=None):
    from concurrent.futures import ThreadPoolExecutor
    from tempfile import TemporaryDirectory

    from custom_components.vestahome.history_installation import HistoryInstallation
    from custom_components.vestahome.library_host import LibraryHost
    from custom_components.vestahome.library_installation import InstallationRepository

    directory = TemporaryDirectory(prefix="vestahome-native-publication-")
    case.addCleanup(directory.cleanup)
    pool = ThreadPoolExecutor(max_workers=1)
    case.addCleanup(pool.shutdown, wait=True)

    async def worker(call):
        future = pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    root = Path(directory.name) / "content"
    host = LibraryHost(
        InstallationRepository(root / "library.sqlite3"),
        worker,
        history=HistoryInstallation(root / "publication.sqlite3"),
    )
    case.addAsyncCleanup(host.service.async_close)
    await host.async_start()
    if coordinator is not None:
        coordinator._history = PublishHistory(host.service, "physical", lambda: "Test", "physical")
        case.addAsyncCleanup(coordinator._history.async_close)
    return host.service


def coordinator_type(send, read=None):
    return production_body(
        ROOT / "coordinator.py",
        "BoardCoordinator",
        dict(
            __package__="custom_components.vestahome",
            PresentationSource=presentation_type(),
            DataUpdateCoordinator=type("CoordinatorBase", (Base,), {}),
            HomeAssistant=object,
            ConfigEntry=object,
            ConfigEntryError=ValueError,
            CONF_PRODUCT=CONF_PRODUCT,
            LogicalMessage=LogicalMessage,
            NoteMessage=NoteMessage,
            callback=lambda method: method,
            PublishStatus=PublishStatus,
            PublishHistory=PublishHistory,
            ReadbackStatus=ReadbackStatus,
            OperationBusy=OperationBusy,
            LocalApiError=LocalApiError,
            CannotConnect=CannotConnect,
            InvalidAuth=InvalidAuth,
            UpdateFailed=RuntimeError,
            DeliveryUncertain=DeliveryUncertain,
            publication_payload=publication_payload,
            asyncio=asyncio,
            _LOGGER=logging.getLogger("vestahome.synthetic-null"),
            async_publish_message=send,
            async_verify_connection=read,
            BoardTypeMismatch=BoardTypeMismatch,
            board_display_name=board_display_name,
            board_poll_interval=board_poll_interval,
            timedelta=timedelta,
            utcnow=lambda: datetime.now(UTC),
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

    async def test_virtual_note_has_its_own_action_and_dispatches_only_after_commit(self):
        entry = self.hass.config_entries.rows[1]
        entry.unique_id = PLAYGROUND_UNIQUE_ID
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        self.host.save(NOTE_HISTORY_TARGET, baseline(None), selected, lambda: None)
        boards = {row["entry_id"]: row for row in self.host.snapshot()["boards"]}
        self.assertEqual(boards[NOTE_HISTORY_TARGET]["selection"], selected)
        self.assertIsNone(boards[entry.entry_id]["selection"])
        store = MemoryStore()
        owner = NotePlayground(store, action_provider=lambda: self.host)
        store.reject_save = True
        with self.assertRaises(OSError):
            await publish_frame(owner, 0, NoteMessage.blank())
        self.assertFalse(self.host.dispatcher.tasks)
        store.reject_save = False
        await publish_frame(owner, 0, NoteMessage.blank())
        await asyncio.gather(*self.host.dispatcher.tasks)
        actor, collection, operation = next(iter(store.data["originals"].values()))["owner"]
        original = await owner.publication(
            {"op": "publish_original", "collection": collection, "operation": operation},
            actor,
            AsyncMock(),
        )
        self.assertTrue(original["receipt"]["committed"])
        await publish_frame(owner, 0, NoteMessage.blank())
        await owner.snapshot()
        self.assertEqual(len(self.hass.services.calls), 1)
        data = self.hass.services.calls[0][2]
        self.assertEqual(data["variables"]["vestahome"]["entry_id"], NOTE_HISTORY_TARGET)

    def coordinator(self, send=None, read=None):
        async def successful(*_args, **_options):
            self.sends += 1

        kind = coordinator_type(send or successful, read)
        owner = object.__new__(kind)
        owner.hass = self.hass
        from custom_components.vestahome.activity import BoardActivity

        owner.activity = BoardActivity(self.hass, "physical")
        owner._action_target = "physical"
        owner.product = "Flagship"
        owner._history = None
        owner._closing = False
        owner._publishing = False
        owner._publication_admitted = False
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

    async def test_physical_note_observation_is_typed_and_does_not_enable_a_flagship_send(self):
        read = AsyncMock(return_value=NoteMessage.blank())
        send = AsyncMock()
        kind = coordinator_type(send, read)
        entry = NS(entry_id="physical-note", data={"product": "Note"}, options={})
        owner = kind(self.hass, entry, object())
        with patch("custom_components.vestahome.activity.emit") as emit:
            self.assertEqual(await owner._async_update_data(), NoteMessage.blank())
            read.assert_awaited_once_with(self.hass, owner._draft, product="Note")
            emit.assert_not_called()
            changed = NoteMessage([["Heart"] * 15 for _ in range(3)])
            read.return_value = changed
            self.assertEqual(await owner._async_update_data(), changed)
            await owner._async_update_data()
            emit.assert_called_once_with(self.hass, entry.entry_id, "observed")
        with self.assertRaises(BoardTypeMismatch):
            await owner.async_publish(LogicalMessage.blank())
        send.assert_not_awaited()

    async def test_physical_note_dispatch_accepts_only_exact_product_and_never_retries(self):
        send = AsyncMock()
        owner = self.coordinator(send)
        owner._library_owner = None
        owner.product = "Note"
        frame = NoteMessage.blank()
        with self.assertRaises(BoardTypeMismatch):
            await owner.async_publish(LogicalMessage.blank())
        with self.assertRaises(InvalidTransition):
            await owner.async_publish(frame, strategy="Classic")
        send.assert_not_awaited()
        await owner.async_publish(frame)
        await self.drain(owner)
        self.assertEqual(owner.publish_status, PublishStatus.ACKNOWLEDGED)
        send.assert_awaited_once_with(self.hass, owner._draft, frame)
        send.reset_mock(side_effect=True)
        send.side_effect = DeliveryUncertain()
        with self.assertRaises(DeliveryUncertain):
            await owner.async_publish(frame)
        self.assertEqual(owner.publish_status, PublishStatus.UNCERTAIN)
        send.assert_awaited_once_with(self.hass, owner._draft, frame)

    async def test_native_physical_claim_survives_loss_at_each_delivery_boundary(self):
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.native_publication import native_request
        from custom_components.vestahome.native_publication_original import lookup

        for product, codec in (("Flagship", LogicalMessage), ("Note", NoteMessage)):
            for stage in ("before", "provider", "after_ack", "after_commit"):
                with self.subTest(product=product, stage=stage):
                    calls = []
                    operation = str(uuid4())

                    async def provider(*_, stage=stage, calls=calls, **__):
                        calls.append(1)
                        if stage == "provider":
                            raise DeliveryUncertain()

                    target = self.coordinator(provider)
                    target.async_publish = target._async_publish_captured
                    target.product = product
                    service = await native_store(self, target)
                    self.hass.data[LIBRARY_KEY] = NS(service=service)
                    database = service._history_owner()._store._path
                    entry = NS(entry_id="physical")
                    options = dict(
                        product=product,
                        actor="admin",
                        operation=operation,
                        lookup=lambda entry=entry, target=target: (entry, target),
                        authorize=lambda _execution: None,
                    )
                    args = (self.hass, entry.entry_id, entry, target, codec.blank())
                    if stage == "before":
                        target._closing = True
                        with self.assertRaises(asyncio.CancelledError):
                            await native_request(*args, **options)
                        target._closing = False
                    elif stage == "after_ack":
                        with (
                            patch.object(
                                target._history, "acknowledged", AsyncMock(return_value=False)
                            ),
                            self.assertRaises(DeliveryUncertain),
                        ):
                            await native_request(*args, **options)
                    elif stage == "provider":
                        with self.assertRaises(DeliveryUncertain):
                            await native_request(*args, **options)
                    else:
                        await native_request(*args, **options)
                    await self.drain(target)
                    service._history = HistoryInstallation(database)
                    state = await lookup(service, operation, "admin", "physical", product, False)
                    expected = {"before": "blocked", "after_commit": "published"}.get(
                        stage, "uncertain"
                    )
                    self.assertEqual(state, expected)
                    for actor, key in (("other", "physical"), ("admin", "other")):
                        with self.assertRaisesRegex(LibraryError, "unauthorized"):
                            await lookup(service, operation, actor, key, product, False)
                    if stage == "after_commit":
                        await native_request(*args, **options)
                        for change in (
                            dict(options={"strategy": "column"}),
                            dict(quiet_override=True),
                        ):
                            with self.assertRaisesRegex(LibraryError, "publication_not_confirmed"):
                                await native_request(*args, **options, **change)
                    else:
                        with self.assertRaisesRegex(LibraryError, "publication_not_confirmed"):
                            await native_request(*args, **options)
                    self.assertEqual(len(calls), int(stage != "before"))
                    _, rows = await service.async_history_metadata()
                    self.assertEqual(len(rows), int(stage == "after_commit"))

    async def test_native_publication_applies_quiet_hours_before_either_adapter(self):
        from custom_components.vestahome.native_publication import native_request

        service = await native_store(self)
        for product, codec in (("Flagship", LogicalMessage), ("Note", NoteMessage)):
            for virtual in (False, True):
                with self.subTest(product=product, virtual=virtual):
                    entry = NS(entry_id="test-board")
                    sends = []

                    async def publish(frame, *, admission, sends=sends):
                        admission()
                        sends.append(frame)

                    async def guard(identity, *, override, entry=entry):
                        self.assertEqual(identity, entry.entry_id)
                        if not override:
                            raise LibraryError("quiet_hours")
                        return lambda: None

                    target = NS(
                        product=product,
                        virtual=virtual,
                        async_publish=publish,
                        atomic_schedule_settlement=True,
                    )
                    owner = NS(
                        scheduler=NS(publication_guard=guard),
                        connected_rotations=None,
                        service=service,
                    )
                    hass = NS(data={LIBRARY_KEY: owner})
                    frame = codec.blank()
                    fields = dict(
                        product=product,
                        lookup=lambda entry=entry, target=target: (entry, target),
                        authorize=lambda _execution: None,
                        actor="admin",
                        operation=str(uuid4()),
                    )
                    with self.assertRaisesRegex(LibraryError, "quiet_hours"):
                        await native_request(hass, entry.entry_id, entry, target, frame, **fields)
                    self.assertEqual(sends, [])
                    with patch(
                        "custom_components.vestahome.library_service._playground_owner",
                        return_value=(None, object()),
                    ):
                        await native_request(
                            hass,
                            entry.entry_id,
                            entry,
                            target,
                            frame,
                            quiet_override=True,
                            **fields,
                        )
                    self.assertEqual(sends, [frame])

    async def test_browser_can_send_direct_physical_note_and_rechecks_mode_before_dispatch(self):
        state = NS(LOADED=object())
        routed = NS(product="Note", closed=False, atomic_schedule_settlement=True)
        entry = NS(entry_id="physical", domain=DOMAIN, state=state.LOADED, runtime_data=routed)
        user = NS(id="admin", is_admin=True)
        connection = NS(user=user, subscriptions={}, send_result=Mock(), send_error=Mock())
        sends = []
        owner = NS(
            connected_rotations=None, connected_required=False, service=await native_store(self)
        )

        async def policy(identity, *, override):
            self.assertEqual(identity, entry.entry_id)
            if not override:
                raise LibraryError("quiet_hours")
            return lambda: None

        owner.scheduler = NS(publication_guard=policy)

        async def publish(frame, *, admission, **options):
            admission()
            sends.append((frame, options))

        routed.async_publish = publish
        hass = NS(
            data={LIBRARY_KEY: owner},
            auth=NS(async_get_refresh_token=lambda _: NS(token_type="normal")),
            config_entries=NS(async_get_entry=lambda key: entry if key == entry.entry_id else None),
        )
        socket = native_socket(state.LOADED)
        send = socket.websocket_send
        frame = NoteMessage.blank()
        request = {
            "id": 1,
            "type": "vestahome/send",
            "operation": str(uuid4()),
            "entry_id": entry.entry_id,
            "product": "Note",
            "message": frame.to_json(),
            "strategy": "reverse-column",
        }
        await send(hass, connection, request)
        self.assertEqual(connection.send_error.call_args.args[1], "quiet_hours")
        self.assertEqual(sends, [])
        await send(hass, connection, request | {"quiet_override": True})
        connection.send_result.assert_called_once_with(
            1, {"publish_status": "acknowledged", "operation": request["operation"]}
        )
        self.assertEqual(sends, [(frame, {"strategy": "reverse-column"})])

        await socket.websocket_get(
            hass,
            connection,
            {
                "id": 2,
                "type": "vestahome/current",
                "operation": request["operation"],
                "entry_id": entry.entry_id,
                "product": "Note",
            },
        )
        self.assertEqual(
            connection.send_result.call_args.args[1]["operation"], request["operation"]
        )
        self.assertIn("state", connection.send_result.call_args.args[1])
        self.assertEqual(connection.subscriptions, {})

        async def retire(identity, *, override):
            guard = await policy(identity, override=override)
            owner.connected_required = True
            return guard

        owner.scheduler.publication_guard = retire
        await send(hass, connection, request | {"quiet_override": True})
        self.assertEqual(connection.send_error.call_args.args[1], "connected_policy_required")
        await send(hass, connection, request | {"quiet_override": True})
        self.assertEqual(connection.send_error.call_args.args[1], "connected_policy_required")
        self.assertEqual(len(sends), 1)

    async def test_physical_note_read_route_requires_product_and_retires_held_refresh(self):
        frame = NoteMessage.blank()
        entry = NS(entry_id="physical-note")
        owner = NS(
            product="Note",
            data=frame,
            last_update_success=True,
            last_observed_at=None,
            publish_status=PublishStatus.IDLE,
            readback_status=ReadbackStatus.IDLE,
        )
        connection = NS(
            user=NS(is_admin=True), subscriptions={}, send_result=Mock(), send_error=Mock()
        )
        namespace = vars(native_socket())
        namespace["_loaded_board"] = lambda _hass, key: (
            (entry, owner) if key == entry.entry_id else None
        )
        request = {"id": 1, "entry_id": entry.entry_id}
        await namespace["websocket_get"](self.hass, connection, request)
        connection.send_error.assert_called_once()
        connection.send_result.assert_not_called()
        request["product"] = "Note"
        await namespace["websocket_get"](self.hass, connection, request)
        self.assertEqual(connection.send_result.call_args.args[1]["current"], frame.to_data())
        connection.send_result.reset_mock()
        self.hass.data["vestahome_board_settings"] = NS(
            state=NS(is_visible=lambda _key: True),
            management=NS(transaction=NS(hiding=set(), visibility_generation={})),
        )

        async def refresh_failure():
            raise RuntimeError("Synthetic read failure")

        owner.async_request_refresh = refresh_failure
        await namespace["websocket_refresh"](self.hass, connection, request)
        self.assertEqual(connection.send_error.call_args.args[1], "refresh_failed")

        for fails in (False, True):

            async def hide_then_show(should_fail=fails):
                generations = self.hass.data[
                    "vestahome_board_settings"
                ].management.transaction.visibility_generation
                generations[entry.entry_id] = generations.get(entry.entry_id, 0) + 2
                if should_fail:
                    await refresh_failure()

            owner.async_request_refresh = hide_then_show
            await namespace["websocket_refresh"](self.hass, connection, request)
            connection.send_result.assert_not_called()
            self.assertEqual(connection.send_error.call_args.args[1], "board_unavailable")

        for product in ("Flagship", "Note"):
            owner.product = product
            owner.data = LogicalMessage.blank() if product == "Flagship" else frame
            selected = {key: value for key, value in request.items() if key != "product"}
            if product == "Note":
                selected["product"] = product
            self.hass.data["vestahome_board_settings"].state.is_visible = lambda _key: False
            owner.async_request_refresh = AsyncMock()
            for route in ("websocket_get", "websocket_refresh"):
                with self.subTest(product=product, route=route):
                    connection.send_error.reset_mock()
                    await namespace[route](self.hass, connection, selected)
                    connection.send_error.assert_called_once()
                    self.assertEqual(connection.send_error.call_args.args[1], "board_unavailable")
                    connection.send_result.assert_not_called()
            owner.async_request_refresh.assert_not_awaited()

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
        self.hass.data[LIBRARY_KEY] = NS(service=await native_store(self, owner))
        owner.async_publish = owner._async_publish_captured
        entry = self.hass.config_entries.rows[0]
        root = context()
        self.host.dispatcher.remember(root)
        call = NS(
            context=context(root.id),
            data=dict(
                entry_id="physical",
                message=LogicalMessage.blank().to_json(),
                operation=str(uuid4()),
            ),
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
        with patch.dict(sys.modules, modules):
            await publish_from_action(
                self.hass,
                self.host,
                NS(
                    context=call.context,
                    data=dict(
                        entry_id="physical", operation=call.data["operation"], original_only=True
                    ),
                ),
            )
            await publish_from_action(self.hass, self.host, call)
        self.assertEqual(self.sends, 1)
        call.data["operation"] = str(uuid4())
        call.data["message"] = json.loads(LogicalMessage.blank().to_json())
        with patch.dict(sys.modules, modules):
            await publish_from_action(self.hass, self.host, call)
        await self.drain(owner)
        self.assertEqual(self.sends, 2)
        self.assertEqual(self.hass.services.calls, [])
        call.context = context()
        with patch.dict(sys.modules, modules), self.assertRaises(PublishActionError):
            await publish_from_action(self.hass, self.host, call)

    async def test_trusted_script_accepts_note_frame_for_exact_note_target(self):
        from custom_components.vestahome.domain.message import NoteMessage

        frames = []

        async def publish(frame, *, admission):
            admission()
            frames.append(frame)

        self.hass.data[LIBRARY_KEY] = NS(service=await native_store(self))
        board = NS(
            product="Note", virtual=False, async_publish=publish, atomic_schedule_settlement=True
        )
        entry = NS(entry_id="physical")
        root = context()
        self.host.dispatcher.remember(root)
        call = NS(
            context=context(root.id),
            data=dict(
                entry_id="physical", message=NoteMessage.blank().to_json(), operation=str(uuid4())
            ),
        )
        module = NS(_loaded_board=lambda *_: (entry, board))
        with patch.dict(sys.modules, {"custom_components.vestahome.websocket": module}):
            await publish_from_action(self.hass, self.host, call)
            call.data["message"] = LogicalMessage.blank().to_json()
            with self.assertRaises(MessageFormatError):
                await publish_from_action(self.hass, self.host, call)
        self.assertEqual(frames, [NoteMessage.blank()])

    async def test_trusted_script_retires_when_target_visibility_changes_during_policy_read(self):
        from custom_components.vestahome.domain.library import LibraryError
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.library_host import DATA_KEY

        sends = []
        transaction = NS(hiding=set(), visibility_generation={})
        self.hass.data["vestahome_board_settings"] = NS(
            state=NS(is_visible=lambda _key: True),
            management=NS(transaction=transaction),
        )

        async def publication_guard(identity, **_options):
            transaction.hiding.add(identity)
            transaction.visibility_generation[identity] += 1
            if show_again:
                transaction.hiding.clear()
            return lambda: None

        async def publish(frame, **_options):
            sends.append(frame)

        board = NS(virtual=False, async_publish=publish)
        entry = NS(entry_id="physical")
        self.hass.data[DATA_KEY] = NS(scheduler=NS(publication_guard=publication_guard))
        root = context()
        self.host.dispatcher.remember(root)
        module = NS(_loaded_board=lambda *_: (entry, board))
        with patch.dict(sys.modules, {"custom_components.vestahome.websocket": module}):
            for product, codec in (("Flagship", LogicalMessage), ("Note", NoteMessage)):
                for show_again in (True, False):
                    board.product = product
                    transaction.hiding.clear()
                    transaction.visibility_generation[entry.entry_id] = 0
                    call = NS(
                        context=context(root.id),
                        data=dict(
                            entry_id="physical",
                            message=codec.blank().to_json(),
                            operation=str(uuid4()),
                        ),
                    )
                    with (
                        self.subTest(product=product, show_again=show_again),
                        self.assertRaisesRegex(LibraryError, "target_unavailable"),
                    ):
                        await publish_from_action(self.hass, self.host, call)
                    self.assertEqual(transaction.visibility_generation[entry.entry_id], 1)
        self.assertEqual(sends, [])

    async def test_rotation_member_metadata_reaches_the_normal_ack_hook(self, before_confirm=None):
        owner = self.coordinator()
        owner.async_publish = owner._async_publish_captured
        member = uuid4()
        run_id = uuid4()
        board_id = uuid4()
        slot = NS(entry_index=0, entry=member, slot=3)
        run = NS(
            id=run_id,
            last=slot,
            source="physical",
            publisher="vhc_original",
            definition=NS(
                entries=[
                    NS(board_id=board_id, message=LogicalMessage.blank(), transition=None)
                    for _ in range(2)
                ]
            ),
        )
        checks = []
        binding = NS(
            coordinator=owner,
            check_target=lambda host, *, slot: checks.append((host, slot)),
            target_binding=NS(native="physical"),
            access=object(),
            scheduled=False,
            initial_admission=None,
        )
        runtime = object.__new__(ConnectedRotationHost)
        runtime.connected = NS(library=NS(service=NS()))
        runtime.bindings = {run_id: binding}
        runtime.available_for = lambda _run: {board_id}

        async def call(function, *args):
            return function(*args)

        runtime.call = call
        delivery = await runtime.publish(run, slot)
        self.assertTrue(checks)
        self.assertTrue(all(value == (runtime, slot) for value in checks))
        self.assertEqual(self.hass.services.calls, [])
        if before_confirm is not None:
            before_confirm()
        delivery.confirmed()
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
