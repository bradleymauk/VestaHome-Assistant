"""Actual native adapter bodies with bounded fake transport; no HA or network."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from custom_components.vestahome import connected_library_browser
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body


class LibrarySocketAdmissionTests(IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def adapter(self):
        path = Path(__file__).parents[1] / "custom_components/vestahome/library_websocket.py"
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            LibraryError=LibraryError,
            LibraryStorageError=LibraryStorageError,
            DATA_KEY="owner",
            _LEASE="leases",
            _ERRORS={
                "connected_unauthorized",
                "library_busy",
                "library_closed",
                "library_unavailable",
            },
        )
        for name in (
            "_RequestLease",
            "_RequestGroup",
            "_code",
            "_error",
            "_status",
            "websocket_library",
        ):
            production_body(path, name, namespace)
        return namespace["websocket_library"]

    async def check_requests(self, *, disconnect):
        run, entered, release = self.adapter(), asyncio.Event(), asyncio.Event()
        results, errors, starts = [], [], []
        connection = SimpleNamespace(
            subscriptions={},
            user=SimpleNamespace(is_admin=True),
            send_result=lambda *value: results.append(value),
            send_error=lambda *value: errors.append(value),
        )
        owner = SimpleNamespace(service=SimpleNamespace(state="ready"), connected_library=object())
        hass = SimpleNamespace(data={"owner": owner})

        async def request(*_args):
            starts.append(1)
            if len(starts) == 4:
                entered.set()
            await release.wait()
            return "{}"

        tasks = []
        with patch.object(connected_library_browser, "request", request):
            try:
                tasks = [
                    asyncio.create_task(
                        run(
                            hass,
                            connection,
                            dict(
                                id=index, type="vestahome/library", action="request", payload="{}"
                            ),
                        )
                    )
                    for index in range(4)
                ]
                async with asyncio.timeout(2):
                    await entered.wait()
                if disconnect:
                    connection.subscriptions["leases"]()
                    connection.subscriptions["leases"]()
                else:
                    await run(
                        hass,
                        connection,
                        dict(id=5, type="vestahome/library", action="request", payload="{}"),
                    )
                    self.assertEqual(errors[0][1], "library_busy")
                self.assertEqual(results, [])
            finally:
                release.set()
                await asyncio.gather(*tasks)
        self.assertEqual(len(starts), 4)
        self.assertEqual(len(results), 0 if disconnect else 4)
        self.assertEqual(connection.subscriptions, {})

    async def test_four_native_requests_multiplex_and_only_excess_work_is_rejected(self):
        await self.check_requests(disconnect=False)

    async def test_disconnect_retires_every_private_delivery_without_cancelling_sql(self):
        await self.check_requests(disconnect=True)

    async def test_unadmitted_connected_roles_cannot_retry_as_a_standalone_library(self):
        run = self.adapter()
        results, errors = [], []
        connection = SimpleNamespace(
            subscriptions={},
            user=SimpleNamespace(is_admin=True),
            send_result=lambda *row: results.append(row),
            send_error=lambda *row: errors.append(row),
        )
        owner = SimpleNamespace(
            service=SimpleNamespace(
                state="ready", catalog_supported=True, async_request=AsyncMock()
            ),
            connected_required=True,
            connected_library=None,
            error="connected_unauthorized",
            async_start=AsyncMock(),
        )
        hass = SimpleNamespace(data={"owner": owner})
        await run(hass, connection, dict(id=1, type="vestahome/library", action="retry"))
        await run(
            hass, connection, dict(id=2, type="vestahome/library", action="request", payload="{}")
        )
        self.assertEqual(
            results,
            [
                (
                    1,
                    dict(
                        state="ready", error="connected_unauthorized", catalog=True, connected=True
                    ),
                )
            ],
        )
        self.assertEqual(errors[0][:2], (2, "connected_unauthorized"))
        owner.connected_required = False
        await run(
            hass, connection, dict(id=3, type="vestahome/library", action="request", payload="{}")
        )
        self.assertEqual(errors[1][:2], (3, "connected_unauthorized"))
        owner.async_start.assert_not_awaited()
        owner.service.async_request.assert_not_awaited()

        policy = dict(revision=1, restore_pending=False, computers=[], groups=[])
        owner.error = None
        owner.native_execution_unprovisioned = True
        owner.connected_library = SimpleNamespace(
            authority=SimpleNamespace(store=SimpleNamespace(snapshot=policy))
        )
        for action in ("status", "retry"):
            await run(hass, connection, dict(id=4, type="vestahome/library", action=action))
            self.assertEqual(
                results[-1],
                (
                    4,
                    dict(
                        state="ready",
                        error=None,
                        catalog=True,
                        connected=True,
                        shared_execution=False,
                    ),
                ),
            )

    async def test_storage_diagnostics_drops_results_after_admin_revocation(self):
        run = self.adapter()
        results, errors = [], []
        user = SimpleNamespace(is_admin=True)
        connection = SimpleNamespace(
            subscriptions={},
            user=user,
            send_result=lambda *row: results.append(row),
            send_error=lambda *row: errors.append(row),
        )

        async def read():
            user.is_admin = False
            return {"total_bytes": 128}

        owner = SimpleNamespace(
            service=SimpleNamespace(state="ready", async_storage_diagnostics=read)
        )
        await run(
            SimpleNamespace(data={"owner": owner}),
            connection,
            dict(id=1, type="vestahome/library", action="storage_diagnostics"),
        )
        self.assertEqual(results, [])
        self.assertEqual(errors[0][1], "unauthorized")
        self.assertEqual(connection.subscriptions, {})
