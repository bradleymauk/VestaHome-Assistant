"""Socket-free fixture driver: production services, fake target boundary only."""

import asyncio
import json
import selectors
import time
from types import SimpleNamespace

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import BoardSettingsHost
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.board_settings import parse_request
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_wire import NativeSchedulePayload
from custom_components.vestahome.transition_options import validate_transition


class _Selector(selectors.SelectSelector):
    def register(self, *_args, **_kwargs):
        raise RuntimeError("Review driver cannot register external I/O.")

    def select(self, timeout=None):
        if timeout is None or timeout > 1:
            raise RuntimeError("Review driver requires bounded worker polling.")
        if timeout:
            time.sleep(timeout)
        return []


class _Loop(asyncio.SelectorEventLoop):
    def __init__(self):
        super().__init__(selector=_Selector())

    def _make_self_pipe(self):
        pass

    def _close_self_pipe(self):
        pass

    def _write_to_self(self):
        # execute() polls its retained worker every millisecond; callbacks queued
        # by the product precommit fence are observed without creating a socket.
        pass


class ReviewRuntime:
    """Only requests drive fixture time; no unattended synthetic publications.

    The installed runtime owns its normal timer. Both use the same executor,
    wire/storage, claim policy and publication owners, never alternate UI logic.
    """

    def __init__(
        self,
        installation,
        history,
        schedules,
        worker,
        *,
        settings_directory,
        connected_computers=False,
        shared_targets=False,
        uninitialized_schedules=False,
    ):
        self.loop, self.worker = _Loop(), worker
        self.library = LibraryHost(
            installation,
            self.execute,
            history=history,
            schedules=schedules,
        )
        self.service = self.library.service
        from custom_components.vestahome.attribution_store import AttributionStore

        self.service.attribution_store = AttributionStore(
            installation.database._path.parent / "action-attribution.sqlite3"
        )
        self.target = self
        self.virtual, self.closed, self.sends = True, False, 0
        self.visual_transition = None
        self.capture = PublishHistory(
            self.service,
            "demo-living",
            lambda: "Synthetic Playground",
            "physical" if shared_targets else "playground",
        )
        self.scheduler = ScheduleRuntime(
            self.service, lambda key: self if key == "demo-living" else None, lambda: "UTC"
        )
        self.loop.run_until_complete(self.service.async_start())
        self.loop.run_until_complete(self.library.async_attach_existing_connected(lambda: None))
        self.shared_targets = shared_targets
        self.loop.run_until_complete(self._start_computers(settings_directory.parent))
        if connected_computers or shared_targets:
            from tools.review_computers import seed_review_computers

            self.loop.run_until_complete(
                seed_review_computers(self.service, self.library.connected_library.authority)
            )
        from tools.review_owned_library import ReviewOwnedLibrary

        self.owned_review = ReviewOwnedLibrary(self)
        if shared_targets:
            self.loop.run_until_complete(self.owned_review.start())
        self.board_settings = BoardSettingsHost(
            BoardSettingsStore(installation.database._path.parent)
        )
        from tools.review_boards import ReviewBoards

        self.native_boards = ReviewBoards()
        from tools.review_publish_actions import ActionReview

        self.publish_actions = ActionReview(self.native_boards)
        self.board_settings.management = BoardManagement(
            self.board_settings,
            CombinedBoardSave(
                self.board_settings.store,
                self.execute,
                self.native_boards,
            ),
            self.native_boards,
        )
        self.loop.run_until_complete(self.board_settings.read())
        if shared_targets:
            from tools.review_owned_schedules import start

            self.loop.run_until_complete(
                start(self, settings_directory.parent, uninitialized=uninitialized_schedules)
            )

    async def _start_computers(self, directory):
        from custom_components.vestahome.computer_host import KEY, Computers
        from custom_components.vestahome.gateway_managed import configuration
        from custom_components.vestahome.gateway_runtime import RUNTIME_KEY, GatewayRuntime

        await self.execute(lambda: (directory / "vestahome").mkdir())

        self.hass = SimpleNamespace(
            data={DATA_KEY: self.library},
            is_stopping=False,
            config=SimpleNamespace(
                path=lambda *parts: str(directory.joinpath(*parts)),
                external_url="https://synthetic.invalid",
            ),
            async_add_executor_job=self.execute,
        )
        self.computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await self.computers.load()
        self.gateway = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        if not await self.gateway.configure(configuration(self.hass)):
            raise RuntimeError("Synthetic managed setup did not complete.")

        from tools.review_computers import ReviewBrowser

        self.browser = ReviewBrowser(self.hass)

    async def execute(self, call):
        future = self.worker.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def async_publish(self, message, *, admission=None, **options):
        validate_transition(**options)
        if admission:
            admission()
        if not self.shared_targets:
            current = await self.service.async_get_playground()
            if admission:
                admission()
            await self.capture.async_virtual(
                self.capture.prepare(message), current.revision, admission=admission
            )
        else:
            # The connected fixture fakes only provider I/O. Its Library has no
            # legacy Playground store; rotations retain their own slot evidence.
            from custom_components.vestahome.publication_scope import ROTATION_SLOT

            if admission:
                admission()
            if not ROTATION_SLOT.get():
                task = self.capture.acknowledged(self.capture.prepare(message))
                if task is not None:
                    await task
        self.visual_transition = dict(options)
        self.sends += 1

    async def current(self):
        if self.shared_targets:
            # Owned review exercises Library writes only. There is deliberately
            # no physical/virtual current-board provider behind this data seam.
            return dict(
                current=json.loads(LogicalMessage.blank().to_json()),
                read_success=False,
                stale=True,
                publish_status="idle",
                readback_status="idle",
                simulated_sends=self.sends,
            )
        value = await self.service.async_get_playground()
        return {
            "current": json.loads(value.message.to_json()),
            "read_success": True,
            "stale": False,
            "last_observed_at": value.published_utc,
            "publish_status": str(
                PublishStatus.ACKNOWLEDGED if value.published_utc else PublishStatus.IDLE
            ),
            "readback_status": "idle",
            "history_status": self.capture.status,
            "virtual": True,
            "playground_transition": (
                dict(self.visual_transition) if self.visual_transition is not None else None
            ),
            "simulated_sends": self.sends,
        }

    def request(self, command):
        return self.loop.run_until_complete(self._request(command))

    async def _request(self, command):
        if command.get("type") == "vestahome/source_preview":
            from custom_components.vestahome.source_preview import preview_source

            return preview_source(
                {
                    key: command[key]
                    for key in ("mode", "source", "action", "text_options")
                    if key in command
                }
            )
        # The clock/wake seam is synthetic; all scheduling decisions are product code.
        await self.scheduler.tick()
        kind = command.get("type")
        if kind == "vestahome/publish_actions":
            return self.publish_actions.request(command)
        if kind == "vestahome/library":
            if command.get("action") in ("status", "retry"):
                return dict(
                    state=self.service.state,
                    error=None,
                    catalog=True,
                    connected=True,
                    shared_execution=self.shared_targets,
                )
            return {"payload": await self.owned_review.request(command["payload"])}
        if kind == "vestahome/computers":
            if command.get("action") != "status":
                raise ValueError("The review uses role-bound computer operations.")
            return json.loads(
                await self.owned_review.request('{"version":2,"op":"computer_status"}')
            )
        if kind == "vestahome/gateway/manage":
            # The preview supplies no client pairing requests. The normal host
            # handles its valid status/inspection path with a synthetic browser.
            from custom_components.vestahome.gateway_management_host import async_manage

            return await self.browser.request(async_manage, command)
        if kind == "vestahome/gateway/provision":
            from custom_components.vestahome.gateway_provisioning_control import async_provision

            return await self.browser.request(async_provision, command)
        if kind == "vestahome/profile":
            from custom_components.vestahome.publication_author import ASSISTANT_NAME

            return {"name": ASSISTANT_NAME}
        if kind == "vestahome/board_management":
            reading = command["action"] in ("read", "read_workspace")
            request = None if reading else parse_request(command["settings"])
            management = self.board_settings.management
            return await self.board_settings.run_management(
                lambda: management.dispatch(command["action"], request, lambda: None)
            )
        if kind == "vestahome/review_native_api":
            return self.native_boards.api(command["method"], command["path"], command.get("data"))
        if kind == "vestahome/templates":
            from custom_components.vestahome.connected_mixed_recovery import templates_request

            payload = await templates_request(
                self.hass,
                self.browser.connection,
                self.library,
                SimpleNamespace(active=True),
                command["payload"],
                bind=self.browser.bind,
            )
            return {"payload": payload}
        if kind == "vestahome/history":
            return {"payload": await self.service.async_history_request(command["payload"])}
        if kind == "vestahome/schedules":
            payload = NativeSchedulePayload(command["payload"])
            if payload.target_journal is not None or payload.installation:
                from custom_components.vestahome.note_history_store import open_installed_note
                from custom_components.vestahome.note_schedule_request import execute_note_schedule
                from custom_components.vestahome.schedule_wire import encode

                # Opening the installation-wide list also reads the embedded
                # Playground journal. It shares the disposable publication store.
                if self.shared_targets or payload.value.get("op") not in ("list", "get"):
                    raise ValueError("Only native Note schedule reads are available in review.")
                if getattr(self.library, "note_playground", None) is None:
                    self.library.note_playground = await open_installed_note(self.service)
            if payload.target_journal is not None:
                page = await execute_note_schedule(
                    self.library.note_playground,
                    payload.value,
                    "UTC",
                    lambda: None,
                    actor_id="synthetic-user",
                    scheduler=self.scheduler,
                )
                return {"payload": encode(page)}
            request = payload.schedule
            if request["op"] == "publish_now":
                result = await self.scheduler.manual(payload)
            else:
                result = await self.service.async_schedule_request(
                    payload, "UTC", actor="synthetic-user"
                )
                if request["op"] == "quiet":
                    self.scheduler.invalidate()
                if payload.installation:
                    result = await payload.installation_result(result, self.library.note_playground)
            return {"payload": result}
        original = kind == "vestahome/current" and "operation" in command
        if kind == "vestahome/send" or original:
            options = {
                key: command[key]
                for key in ("strategy", "step_size", "step_interval_ms")
                if key in command
            }
            from custom_components.vestahome.native_publication import native_request

            validate_transition(**options)
            entry = SimpleNamespace(entry_id=command["entry_id"])
            target = SimpleNamespace(
                virtual=True, atomic_schedule_settlement=True, async_publish=self.async_publish
            )
            state = await native_request(
                SimpleNamespace(data={DATA_KEY: SimpleNamespace(service=self.service)}),
                entry.entry_id,
                entry,
                target,
                None if original else LogicalMessage.from_json(command.get("message")),
                product="Flagship",
                lookup=lambda: (entry, target),
                authorize=lambda _execution: None,
                actor="synthetic-user",
                operation=command["operation"],
                options=options,
                browser=True,
            )
            if original:
                return dict(
                    state=state, operation=command["operation"], entry_id=command["entry_id"]
                )
            return {
                "publish_status": "acknowledged",
                "virtual": True,
                "operation": command["operation"],
            }
        return await self.current()

    def close(self):
        self.loop.run_until_complete(self.gateway.async_stop())
        self.loop.run_until_complete(self.board_settings.async_stop())
        self.loop.run_until_complete(self.scheduler.close())
        self.loop.run_until_complete(self.capture.async_close())
        self.loop.run_until_complete(self.service.async_close())
        self.closed = True
        self.loop.close()
