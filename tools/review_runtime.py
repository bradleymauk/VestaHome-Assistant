"""Socket-free fixture driver: production services, fake target boundary only."""

import asyncio
import json
import selectors
import time
from types import SimpleNamespace

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_journal import BoardSaveJournal
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import BoardSettingsHost, settings_snapshot
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.board_settings import parse_request
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_wire import parse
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
        repository,
        history,
        templates,
        schedules,
        worker,
        *,
        settings_directory,
        connected_computers=False,
        owned_library=False,
        uninitialized_schedules=False,
    ):
        self.loop, self.worker = _Loop(), worker
        from custom_components.vestahome.user_profiles import UserProfiles

        self.profiles = UserProfiles(settings_directory.parent / "user-profiles.json")
        self.library = LibraryHost(
            InstallationRepository(repository.database._path),
            self.execute,
            history=history,
            templates=templates,
            schedules=schedules,
        )
        self.service = self.library.service
        from custom_components.vestahome.attribution_store import AttributionStore

        self.service.attribution_store = AttributionStore(
            repository.database._path.parent / "action-attribution.sqlite3"
        )
        self.service.legacy_profiles = self.profiles
        self.target = self
        self.virtual, self.closed, self.sends = True, False, 0
        self.visual_transition = None
        self.capture = PublishHistory(
            self.service,
            "demo-living",
            lambda: "Synthetic Playground",
            "physical" if owned_library else "playground",
        )
        self.scheduler = ScheduleRuntime(
            self.service, lambda key: self if key == "demo-living" else None, lambda: "UTC"
        )
        self.loop.run_until_complete(self.service.async_start())
        if owned_library:
            self.loop.run_until_complete(self.library.async_attach_existing_connected(lambda: None))
        self.loop.run_until_complete(self._start_computers(settings_directory.parent))
        self.role_review = None
        if connected_computers or owned_library:
            from tools.review_computers import ReviewConnectedComputers

            self.role_review = ReviewConnectedComputers(
                self,
                settings_directory.parent,
                authority=self.library.connected_library.authority if owned_library else None,
            )
            self.loop.run_until_complete(self.role_review.start())
        self.owned_review = None
        if owned_library:
            from tools.review_owned_library import ReviewOwnedLibrary

            self.owned_review = ReviewOwnedLibrary(self, settings_directory.parent)
            self.loop.run_until_complete(self.owned_review.start())
        self.board_settings = BoardSettingsHost(
            BoardSettingsStore(settings_directory), self.execute
        )
        self.loop.run_until_complete(self.board_settings.read())
        from tools.review_boards import ReviewBoards

        self.native_boards = ReviewBoards()
        from tools.review_publish_actions import ActionReview

        self.publish_actions = ActionReview(self.native_boards)
        self.board_settings.management = BoardManagement(
            self.board_settings,
            CombinedBoardSave(
                self.board_settings.store,
                BoardSaveJournal(str(settings_directory) + "-transactions"),
                self.execute,
                self.native_boards,
            ),
            self.native_boards,
        )
        if owned_library:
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

        def seed(value):
            for client in ("Synthetic-desktop", "Synthetic-laptop"):
                value["computers"][client] = dict(
                    user="synthetic-user",
                    token=client,
                    approved=True,
                    publishing=True,
                    scheduling=True,
                )

        if not self.computers.role_bound:
            await self.computers.change(0, seed)
            self.computers.tokens = frozenset(("Synthetic-desktop", "Synthetic-laptop"))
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
        if self.owned_review is None:
            current = await self.service.async_get_playground()
            if admission:
                admission()
            await self.capture.async_virtual(self.capture.prepare(message), current.revision)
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
        if self.owned_review is not None:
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
        if self.role_review is not None:
            if kind == "vestahome/computers":
                if command.get("action") != "status":
                    raise ValueError("The role review uses reviewed computer operations.")
                return json.loads(
                    await self.role_review.request('{"version":2,"op":"computer_status"}')
                )
            if kind == "vestahome/library" and command.get("action") == "request":
                payload = command["payload"]
                request = json.loads(payload)
                if request.get("version") == 2 and (
                    str(request.get("op", "")).startswith("computer_")
                    or request.get("op") == "policy_watch"
                ):
                    return {"payload": await self.role_review.request(payload)}
        if kind == "vestahome/library" and self.owned_review is not None:
            if command.get("action") in ("status", "retry"):
                return dict(state="ready", error=None, catalog=True, connected=True)
            return {"payload": await self.owned_review.request(command["payload"])}
        if kind == "vestahome/computers":
            from custom_components.vestahome.computer_commands import dispatch

            reviewer = await self.browser.bind(
                self.hass,
                self.browser.connection,
                self.computers,
                lambda owner: owner is self.computers,
            )
            try:
                return await dispatch(self.computers, reviewer, {"id": 1, **command})
            finally:
                reviewer.close()
        if kind == "vestahome/gateway/manage":
            # The preview supplies no client pairing requests. The normal host
            # handles its valid status/inspection path with a synthetic browser.
            from custom_components.vestahome.gateway_management_host import async_manage

            return await self.browser.request(async_manage, command)
        if kind == "vestahome/gateway/provision":
            from custom_components.vestahome.gateway_provisioning_control import async_provision

            return await self.browser.request(async_provision, command)
        if kind == "vestahome/profile":
            return await self.service._call(
                self.profiles.request, "synthetic-user", command.get("action"), command.get("name")
            )
        if kind == "vestahome/board_management":
            request = None if command["action"] == "read" else parse_request(command["settings"])
            management = self.board_settings.management
            return await self.board_settings.run_management(
                lambda: management.dispatch(command["action"], request, lambda: None)
            )
        if kind == "vestahome/review_native_api":
            return self.native_boards.api(command["method"], command["path"], command.get("data"))
        if kind == "vestahome/board_settings":
            if command["action"] == "read":
                state = await self.board_settings.read()
            else:
                state = await self.board_settings.save(
                    parse_request(command["settings"]), {"demo-living"}
                )
            return settings_snapshot(
                state,
                [
                    {
                        "entry_id": "demo-living",
                        "name": self.board_settings.management.native.capture()[0].name,
                        "virtual": True,
                        "available": True,
                    }
                ],
            )
        if kind == "vestahome/library":
            if command.get("action") in ("status", "retry"):
                return {"state": self.service.state, "error": None, "catalog": True}
            return {
                "payload": await self.service.async_request(
                    command["payload"], actor="synthetic-user"
                )
            }
        if kind == "vestahome/templates":
            return {"payload": await self.service.async_templates_request(command["payload"])}
        if kind == "vestahome/history":
            return {"payload": await self.service.async_history_request(command["payload"])}
        if kind == "vestahome/schedules":
            request = parse(command["payload"])
            if request["op"] == "publish_now":
                result = await self.scheduler.manual(command["payload"])
            else:
                result = await self.service.async_schedule_request(
                    command["payload"], "UTC", actor="synthetic-user"
                )
                if request["op"] == "quiet":
                    self.scheduler.invalidate()
            return {"payload": result}
        if kind == "vestahome/send":
            options = {
                key: command[key]
                for key in ("strategy", "step_size", "step_interval_ms")
                if key in command
            }
            await self.async_publish(LogicalMessage.from_json(command.get("message")), **options)
            return {"publish_status": "acknowledged", "virtual": True}
        return await self.current()

    def close(self):
        self.loop.run_until_complete(self.gateway.async_stop())
        self.loop.run_until_complete(self.board_settings.async_stop())
        self.loop.run_until_complete(self.scheduler.close())
        self.loop.run_until_complete(self.capture.async_close())
        self.loop.run_until_complete(self.service.async_close())
        self.closed = True
        self.loop.close()
