"""Actual observation authorization/adapter bodies with synthetic HA identities."""

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome import refresh_authority
from custom_components.vestahome.gateway_client_host import _CLIENT_KEY, _Client
from custom_components.vestahome.gateway_management import STATE_KEY, GatewayManagement
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.refresh_observation import (
    PendingObservation,
    RefreshObservation,
    requested_scopes,
)
from tests import test_connected_library_host as host_fixture
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body


class RefreshAuthorityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.closed, self.actors, self.restore_flags = [], [], []
        self.current = True
        self.principal = SimpleNamespace(
            user_id="user_alice",
            token_id="token_alice",
            check=lambda: None,
            close=lambda: self.closed.append(True),
        )

        async def worker(call, *, read, ready):
            self.assertTrue(read)
            ready()
            return call()

        def capture(actor, *, restore_review=False):
            self.actors.append(actor)
            self.restore_flags.append(restore_review)

        self.connected = SimpleNamespace(_call=worker, authority=SimpleNamespace(capture=capture))
        self.library = SimpleNamespace(connected_library=self.connected, _stop_task=None)
        self.connection = SimpleNamespace(subscriptions={})
        self.hass = SimpleNamespace(data={DATA_KEY: self.library}, is_stopping=False)

        async def reviewer(_hass, _connection, owner, current):
            self.assertTrue(current(owner))
            return self.principal

        self.module = patch.dict(
            sys.modules,
            {
                "custom_components.vestahome.gateway_ha": SimpleNamespace(
                    async_bind_reviewer=reviewer
                )
            },
        )
        self.module.start()
        self.addCleanup(self.module.stop)

    async def test_normal_browser_uses_actual_reviewer_and_fresh_controller_context(self):
        authorize, close, scopes = await refresh_authority.bind(
            self.hass, self.connection, self.library, lambda: self.current
        )
        self.assertIsNone(scopes)
        self.assertTrue(self.actors[-1].controller)
        self.assertIsNone(self.actors[-1].client)
        self.assertTrue(self.restore_flags[-1])
        self.current = False
        with self.assertRaises(ValueError):
            await authorize()
        close()
        self.assertEqual(self.closed, [True])

    async def test_resumed_computer_reuses_exact_grant_without_controller_or_management_scope(self):
        manager = GatewayManagement(SimpleNamespace(host=None, owner=object()))
        grants = []
        grant = SimpleNamespace(check=lambda: grants.append("checked"))
        client = SimpleNamespace(
            principal=self.principal,
            _resumed_client="alice",
            check=lambda: None,
            sessions=SimpleNamespace(
                admit=lambda principal, identity, scope: (
                    grant
                    if (principal is self.principal and identity == "alice" and scope == "content")
                    else None
                )
            ),
        )
        holder = object.__new__(_Client)
        holder.manager, holder.client, holder.active = manager, client, True
        self.connection.subscriptions[_CLIENT_KEY] = holder
        self.hass.data[STATE_KEY] = manager
        authorize, close, scopes = await refresh_authority.bind(
            self.hass, self.connection, self.library, lambda: self.current
        )
        self.assertNotIn("computers", scopes)
        self.assertEqual(self.actors[-1].client, "alice")
        self.assertFalse(self.actors[-1].controller)
        self.assertFalse(self.restore_flags[-1])
        self.assertEqual(grants, ["checked", "checked"])
        original = self.connected._call

        async def replaced(*args, **kwargs):
            await original(*args, **kwargs)
            self.hass.data[STATE_KEY] = GatewayManagement(manager.sessions)

        self.connected._call = replaced
        with self.assertRaisesRegex(ValueError, "connected_unauthorized"):
            await authorize()
        self.hass.data[STATE_KEY] = manager
        close()
        self.assertEqual(self.closed, [])
        holder.active = False
        with self.assertRaises(ValueError):
            await authorize()

    async def test_forged_holder_and_replaced_connected_owner_are_denied(self):
        self.connection.subscriptions[_CLIENT_KEY] = SimpleNamespace(active=True)
        with self.assertRaises(ValueError):
            await refresh_authority.bind(self.hass, self.connection, self.library, lambda: True)
        self.connection.subscriptions.clear()
        authorize, close, _ = await refresh_authority.bind(
            self.hass, self.connection, self.library, lambda: True
        )
        self.library.connected_library = object()
        with self.assertRaises(ValueError):
            await authorize()
        close()

    async def test_bounded_library_backpressure_waits_for_actual_owner_without_new_session(self):
        worker = asyncio.get_running_loop().create_future()
        self.library.service = SimpleNamespace(_worker=worker)
        original, attempts = self.connected._call, []

        async def busy(call, *, read, ready):
            attempts.append(True)
            if len(attempts) == 1:
                raise LibraryStorageError("library_busy")
            return await original(call, read=read, ready=ready)

        self.connected._call = busy
        task = asyncio.create_task(
            refresh_authority.bind(self.hass, self.connection, self.library, lambda: self.current)
        )
        await asyncio.sleep(0)
        self.assertFalse(task.done())
        self.assertEqual(self.actors, [])
        worker.set_result(None)
        _authorize, close, _scopes = await task
        self.assertEqual(len(attempts), 2)
        self.assertTrue(self.actors[-1].controller)
        close()


class RefreshRestoreTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = host_fixture.ConnectedLibraryHostTests.worker
    send = host_fixture.ConnectedLibraryHostTests.send

    async def test_real_restore_hold_allows_browser_signals_but_denies_computer_and_content(self):
        await host_fixture.ConnectedLibraryHostTests.asyncSetUp(self)
        await self.worker(
            lambda: self.roles.change(
                self.roles.read()["revision"],
                lambda value: value.update(restore_pending=True),
                lambda: None,
            )
        )
        principal = SimpleNamespace(
            user_id="user_alice", token_id="token_alice", check=lambda: None, close=lambda: None
        )
        connection = SimpleNamespace(subscriptions={})
        hass = SimpleNamespace(data={DATA_KEY: self.library}, is_stopping=False)

        async def reviewer(_hass, _connection, owner, current):
            self.assertTrue(current(owner))
            return principal

        with patch.dict(
            sys.modules,
            {
                "custom_components.vestahome.gateway_ha": SimpleNamespace(
                    async_bind_reviewer=reviewer
                )
            },
        ):
            authorize, close, scopes = await refresh_authority.bind(
                hass, connection, self.library, lambda: True
            )
            self.assertIsNone(scopes)
            await authorize()
            close()
            # Observation did not release the hold or authorize normal content.
            self.assertTrue((await self.worker(self.roles.read))["restore_pending"])
            with self.assertRaises(ValueError):
                await self.send("controller", "policy")

            manager = GatewayManagement(SimpleNamespace(host=None, owner=object()))
            client = SimpleNamespace(
                principal=principal,
                _resumed_client="alice",
                check=lambda: None,
                sessions=SimpleNamespace(admit=lambda *_args: SimpleNamespace(check=lambda: None)),
            )
            holder = object.__new__(_Client)
            holder.manager, holder.client, holder.active = manager, client, True
            connection.subscriptions[_CLIENT_KEY] = holder
            hass.data[STATE_KEY] = manager
            with self.assertRaises(ValueError):
                await refresh_authority.bind(hass, connection, self.library, lambda: True)


class RefreshAdapterTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.events, self.results, self.errors, self.removed = [], [], [], []
        self.revoke = None
        self.listeners = {}
        self.library = SimpleNamespace(
            refresh_changes=SimpleNamespace(
                add=lambda callback: lambda: self.removed.append("hub"), enabled=True
            )
        )

        def watch(_token, callback):
            self.revoke = callback
            return lambda: self.removed.append("token")

        def listen(name, callback):
            self.listeners[name] = callback
            return lambda: self.listeners.pop(name, None)

        self.hass = SimpleNamespace(
            data={DATA_KEY: self.library},
            auth=SimpleNamespace(async_register_revoke_token_callback=watch),
            bus=SimpleNamespace(async_listen=listen),
        )
        self.connection = SimpleNamespace(
            subscriptions={},
            user=SimpleNamespace(id="admin"),
            refresh_token_id="normal-browser",
            send_result=lambda *args: self.results.append(args),
            send_error=lambda *args: self.errors.append(args),
            send_event=lambda *args: self.events.append(args),
        )
        self.gate = None

        async def bind(_hass, _connection, _library, active):
            if self.gate is not None:
                await self.gate.wait()

            async def authorize():
                if not active():
                    raise ValueError()

            return authorize, lambda: self.removed.append("principal"), None

        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            bind=bind,
            PendingObservation=PendingObservation,
            RefreshObservation=RefreshObservation,
            requested_scopes=requested_scopes,
            callback=lambda value: value,
            websocket_api=SimpleNamespace(
                websocket_command=lambda _schema: lambda value: value,
                require_admin=lambda value: value,
            ),
            probatio=SimpleNamespace(Required=lambda value: value),
            ACK_COMMAND="vestahome/observe_ack",
        )
        path = Path(__file__).parents[1] / "custom_components/vestahome/refresh_websocket.py"
        for name in ("websocket_observe", "websocket_observe_ack"):
            production_body(path, name, namespace)
        self.subscribe = namespace["websocket_observe"]
        self.ack = namespace["websocket_observe_ack"]
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for value in tuple(self.connection.subscriptions.values()):
            if isinstance(value, RefreshObservation):
                value.close()
            else:
                value()

    async def start(self, identity=1):
        await self.subscribe(
            self.hass,
            self.connection,
            dict(id=identity, type="vestahome/observe", scopes=["library", "boards"]),
        )

    async def test_result_precedes_initial_event_and_exact_ack_is_correlated(self):
        await self.start()
        self.assertEqual(self.events, [])
        self.assertEqual(self.results, [(1, dict(version=1, scopes=["boards", "library"]))])
        stream = self.connection.subscriptions[1]
        await stream.task
        self.ack(
            self.hass,
            self.connection,
            dict(id=2, type="vestahome/observe_ack", subscription=1, sequence="1"),
        )
        await stream.task
        self.assertEqual(self.results[-1], (2,))
        self.assertEqual(self.errors, [])

    async def test_token_revocation_bypasses_ack_and_cleans_all_listener_owners(self):
        await self.start()
        await self.connection.subscriptions[1].task
        self.revoke()
        await asyncio.sleep(0)
        self.assertEqual(
            self.events[-1][1],
            dict(version=1, subscription=1, closed=True, reason="authority_changed"),
        )
        self.assertEqual(self.connection.subscriptions, {})
        self.assertEqual(set(self.removed), {"hub", "token", "principal"})
        self.assertEqual(self.listeners, {})

    async def test_async_admission_reservation_rejects_a_second_subscription(self):
        self.gate = asyncio.Event()
        first = asyncio.create_task(self.start(1))
        await asyncio.sleep(0)
        await self.start(2)
        self.assertEqual(self.errors[0][0], 2)
        self.gate.set()
        await first
        stream = self.connection.subscriptions[1]
        if stream.task is not None:
            await stream.task
        self.assertEqual(len(self.events), 1)

    async def test_unknown_private_outer_fields_return_only_fixed_errors(self):
        await self.subscribe(
            self.hass,
            self.connection,
            dict(
                id=1, type="vestahome/observe", scopes=["library"], credential="synthetic-private"
            ),
        )
        self.assertEqual(self.results, [])
        self.assertNotIn("synthetic-private", repr(self.errors))
        self.assertEqual(self.connection.subscriptions, {})

    def test_composition_observes_actual_registry_and_native_entry_signals_once(self):
        scopes, listeners, removed = [], {}, []

        def listen(name, callback):
            listeners[name] = callback
            return lambda: removed.append(name)

        changes = SimpleNamespace(enabled=False, removers=[], notify=scopes.append)
        settings = SimpleNamespace(management=SimpleNamespace(transaction=SimpleNamespace()))
        library = SimpleNamespace(refresh_changes=changes)
        hass = SimpleNamespace(
            data={"vestahome_board_settings": settings}, bus=SimpleNamespace(async_listen=listen)
        )
        modules = {
            "homeassistant": SimpleNamespace(),
            "homeassistant.helpers": SimpleNamespace(
                **{
                    name + "_registry": SimpleNamespace(
                        **{"EVENT_" + name.upper() + "_REGISTRY_UPDATED": name}
                    )
                    for name in ("area", "device", "entity", "floor")
                }
            ),
            "homeassistant.config_entries": SimpleNamespace(SIGNAL_CONFIG_ENTRY_CHANGED="entries"),
            "homeassistant.helpers.dispatcher": SimpleNamespace(
                async_dispatcher_connect=lambda _hass, name, callback: listen(name, callback)
            ),
        }
        namespace = dict(__package__="custom_components.vestahome", callback=lambda value: value)
        path = Path(__file__).parents[1] / "custom_components/vestahome/refresh_websocket.py"
        setup = production_body(path, "setup_observation", namespace)
        with patch.dict(sys.modules, modules):
            setup(hass, library)
            setup(hass, library)
        self.assertTrue(changes.enabled)
        self.assertEqual(len(changes.removers), 5)
        for name in ("area", "device", "entity", "floor"):
            listeners[name](object())
        listeners["entries"]("updated", SimpleNamespace(domain="other"))
        self.assertEqual(len(scopes), 4)
        listeners["entries"]("updated", SimpleNamespace(domain="vestahome"))
        self.assertEqual(scopes, [("boards",)] * 5)
        self.assertIs(settings.management.transaction._refresh_notify, changes.notify)
        for remove in changes.removers:
            remove()
        self.assertEqual(set(removed), {"area", "device", "entity", "floor", "entries"})

    def test_board_observation_closes_when_the_exact_target_is_hidden(self):
        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                self._verify_hidden_board_observation(product)

    def _verify_hidden_board_observation(self, product):
        path = Path(__file__).parents[1] / "custom_components/vestahome/websocket.py"
        removed, events, errors = [], [], []
        entry = SimpleNamespace(entry_id="physical-board")
        visible = True

        def add_listener(update, _close):
            coordinator.update = update
            return lambda: removed.append(True)

        coordinator = SimpleNamespace(product=product, async_add_presentation_listener=add_listener)
        connection = SimpleNamespace(
            subscriptions={},
            user=SimpleNamespace(is_admin=True),
            send_result=lambda *_args: None,
            send_event=lambda *args: events.append(args),
            send_error=lambda *args: errors.append(args),
        )
        namespace = dict(
            __package__="custom_components.vestahome",
            callback=lambda value: value,
            _loaded_board=lambda _hass, key: (
                (entry, coordinator) if key == entry.entry_id else None
            ),
            _snapshot=lambda _board: {"current": {"rows": 3, "columns": 15}},
            MAX_CONNECTION_SUBSCRIPTIONS=8,
            SUBSCRIBE_COMMAND="vestahome/subscribe",
            websocket_api=SimpleNamespace(
                websocket_command=lambda _schema: lambda value: value,
                require_admin=lambda value: value,
            ),
            probatio=SimpleNamespace(Required=lambda value: value, Optional=lambda value: value),
        )
        for name in (
            "_request_board",
            "_capture_board_read",
            "BoardSubscription",
            "websocket_subscribe",
        ):
            namespace[name] = production_body(path, name, namespace)
        subscribe = namespace["websocket_subscribe"]
        request = {"id": 7, "entry_id": entry.entry_id, "product": product}
        with patch(
            "custom_components.vestahome.board_settings_host.board_visible",
            side_effect=lambda *_: visible,
        ):
            subscribe(self.hass, connection, request)
            self.assertEqual(
                events[0], (7, {"sequence": 1, "state": {"current": {"rows": 3, "columns": 15}}})
            )
            visible = False
            coordinator.update()
            coordinator.update()
            self.assertEqual(events[-1], (7, {"closed": True, "code": "board_visibility_changed"}))
            self.assertEqual(len(events), 2)
            self.assertEqual(removed, [True])
            self.assertFalse(connection.subscriptions)
            subscribe(self.hass, connection, request | {"id": 8})
            subscribe(self.hass, connection, {"id": 9, "entry_id": entry.entry_id})
            self.assertEqual(
                [(row[0], row[1]) for row in errors],
                [
                    (8, "board_visibility_changed"),
                    (9, "board_unavailable" if product == "Note" else "board_visibility_changed"),
                ],
            )

            visible = True
            subscribe(self.hass, connection, request | {"id": 10})
            namespace["_loaded_board"] = lambda *_: (entry, SimpleNamespace(product=product))
            coordinator.update()
            self.assertEqual(events[-1], (10, {"closed": True, "code": "board_unavailable"}))
            self.assertFalse(connection.subscriptions)

    def test_native_capabilities_advertise_only_composed_observation_without_library_open(self):
        from custom_components.vestahome.frontend_targets import (
            shared_execution_required,
            workspace_routes,
        )

        namespace = dict(
            __package__="custom_components.vestahome",
            callback=lambda value: value,
            websocket_api=SimpleNamespace(
                websocket_command=lambda _schema: lambda value: value,
                require_admin=lambda value: value,
            ),
            probatio=SimpleNamespace(Required=lambda value: value),
            CAPABILITIES_COMMAND="vestahome/capabilities",
            DOMAIN="vestahome",
            CONF_PLAYGROUND="playground",
            workspace_routes=workspace_routes,
            shared_execution_required=shared_execution_required,
            workspace_metadata=lambda: {},
            board_display_name=lambda _hass, entry: entry.entry_id,
            _loaded_board=lambda _hass, _entry: None,
        )
        path = Path(__file__).parents[1] / "custom_components/vestahome/websocket.py"
        capabilities = production_body(path, "websocket_capabilities", namespace)
        self.hass.config_entries = SimpleNamespace(async_entries=lambda _domain: [])
        self.library.refresh_changes.enabled = False
        capabilities(self.hass, self.connection, {"id": 1})
        self.assertNotIn("observation_version", self.results[-1][1])
        self.library.refresh_changes.enabled = True
        capabilities(self.hass, self.connection, {"id": 2})
        self.assertEqual(self.results[-1][1]["observation_version"], 1)

        from custom_components.vestahome.const import CONF_PRODUCT

        note = SimpleNamespace(entry_id="note", data={CONF_PRODUCT: "Note"})
        self.hass.config_entries = SimpleNamespace(async_entries=lambda _domain: [note])
        namespace["_loaded_board"] = lambda _hass, _entry: (note, SimpleNamespace(product="Note"))
        capabilities(self.hass, self.connection, {"id": 3})
        self.assertEqual(self.results[-1][1]["setup_status"], "ready")
        self.assertEqual(self.results[-1][1]["boards"][0]["product"], "Note")
        self.assertEqual(self.results[-1][1]["boards"][0]["entry_id"], note.entry_id)
        self.assertEqual(self.results[-1][1]["boards"][0]["publication_mode"], "direct")
        self.assertNotIn("shared_board", self.results[-1][1]["boards"][0])
        self.library.connected_required = True
        capabilities(self.hass, self.connection, {"id": 4})
        self.assertEqual(self.results[-1][1]["boards"][0]["publication_mode"], "connected")
        self.assertNotIn("shared_board", self.results[-1][1]["boards"][0])
