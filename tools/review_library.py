"""Production Library wire/storage over one disposable, loopback-review store.

No HA imports, configuration discovery, credentials, physical provider or
alternate Library model. All storage admission/commands use product owners.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_wire import fields
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from tools.review_runtime import ReviewRuntime


class ReviewLibrary:
    """Own exactly one temporary store for this explicitly started review server."""

    def __init__(
        self,
        *,
        physical_board=False,
        connected_computers=False,
        owned_library=False,
        uninitialized_schedules=False,
    ):
        self._physical_board = physical_board
        self._connected_computers = connected_computers
        self._owned_library = owned_library
        self._uninitialized_schedules = uninitialized_schedules
        self.token = token_urlsafe(32)
        self._directory = None
        self._worker = None
        self._repository = None
        self._slots = BoundedSemaphore(1)
        self._runtime = None

    def __enter__(self):
        if self._worker is not None:
            raise LibraryError("library_busy")
        self._directory = TemporaryDirectory(prefix="vestahome-product-ui-review-")
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="review-library")
        try:
            self._worker.submit(self._initialize).result()
            self._runtime = ReviewRuntime(
                self._repository,
                self._history,
                self._templates,
                self._schedules,
                self._worker,
                settings_directory=Path(self._directory.name) / "board-settings",
                connected_computers=self._connected_computers,
                owned_library=self._owned_library,
                uninitialized_schedules=self._uninitialized_schedules,
            )
            if self._physical_board:
                self._runtime.native_boards.add_physical()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def _initialize(self):
        path = Path(self._directory.name) / "synthetic" / "library.sqlite3"
        installation = InstallationRepository(path, connected_fresh=self._owned_library)
        installation.validate_startup()
        self._repository = installation.repository
        self._templates = TemplateStore(path.parent / "templates.sqlite3")
        self._history = HistoryInstallation(path.parent / "history.sqlite3")
        self._history.initialize()
        self._schedules = ScheduleStore(path.parent / "schedules.sqlite3")

    def __exit__(self, _kind, _value, _traceback):
        worker, self._worker = self._worker, None
        try:
            if self._runtime is not None:
                self._runtime.close()
                self._runtime = None
            if worker is not None:
                worker.shutdown(wait=True, cancel_futures=True)
        finally:
            self._repository = None
            directory, self._directory = self._directory, None
            if directory is not None:
                directory.cleanup()

    def authorizes(self, supplied):
        return isinstance(supplied, str) and compare_digest(supplied, self.token)

    def request(self, value):
        """Use the unchanged production wire, including receipts and validation."""
        if self._worker is None:
            raise LibraryError("library_closed")
        if type(value) is dict and value.get("type") in (
            "vestahome/library",
            "vestahome/source_preview",
            "vestahome/profile",
            "vestahome/computers",
            "vestahome/gateway/manage",
            "vestahome/gateway/provision",
            "vestahome/templates",
            "vestahome/history",
            "vestahome/schedules",
            "vestahome/send",
            "vestahome/current",
            "vestahome/refresh",
            "vestahome/board_settings",
            "vestahome/publish_actions",
            "vestahome/board_management",
            "vestahome/review_native_api",
        ):
            if value["type"] in (
                "vestahome/computers",
                "vestahome/gateway/manage",
                "vestahome/gateway/provision",
            ):
                if "id" in value:
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/source_preview":
                fields(value, {"type", "mode", "source", "action"}, {"text_options"})
            elif value["type"] == "vestahome/profile":
                fields(value, {"type", "action"})
                if value["action"] != "read":
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/review_native_api":
                fields(value, {"type", "method", "path"}, {"data"})
                if (
                    value["method"] not in ("POST", "DELETE")
                    or type(value["path"]) is not str
                    or len(value["path"]) > 256
                ):
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/board_management":
                action = value.get("action")
                fields(value, {"type", "action"} | ({"settings"} if action != "read" else set()))
                if action not in ("read", "save", "finish", "keep_current"):
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/publish_actions":
                action = value.get("action")
                fields(
                    value,
                    {"type", "action"}
                    | ({"entry_id", "baseline", "selection"} if action == "save" else set()),
                )
                if action not in ("read", "save"):
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/board_settings":
                action = value.get("action")
                fields(value, {"type", "action"} | ({"settings"} if action == "save" else set()))
                if action not in ("read", "save"):
                    raise LibraryError("invalid_library_request")
            elif value["type"] in (
                "vestahome/templates",
                "vestahome/history",
                "vestahome/schedules",
            ):
                fields(value, {"type", "payload"})
            elif value["type"] == "vestahome/library":
                fields(value, {"type", "action"}, {"payload"})
                if value["action"] not in ("request", "status", "retry"):
                    raise LibraryError("invalid_library_request")
                if value["action"] == "request" and "payload" not in value:
                    raise LibraryError("invalid_library_request")
                if value["action"] != "request" and "payload" in value:
                    raise LibraryError("invalid_library_request")
            elif value["type"] == "vestahome/send":
                fields(
                    value,
                    {"type", "entry_id", "message"},
                    {"strategy", "step_size", "step_interval_ms", "quiet_override"},
                )
                if value["entry_id"] != "demo-living":
                    raise LibraryError("invalid_library_request")
            else:
                fields(value, {"type", "entry_id"})
                if value["entry_id"] != "demo-living":
                    raise LibraryError("invalid_library_request")
            if not self._slots.acquire(blocking=False):
                raise LibraryError("library_busy")
            try:
                return self._runtime.request(value)
            finally:
                self._slots.release()
        raise LibraryError("invalid_library_request")
