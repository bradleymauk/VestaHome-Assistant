"""Native entry cleanup and original actor recovery over SQLite attribution."""

from .domain.board_settings import BoardSettingsError, identity
from .library_database import LibraryStorageError, _off_loop
from .native_attribution import SCOPE, validate


class NativeRemovals:
    def __init__(self, attribution):
        self.attribution = attribution

    def snapshot(self):
        try:
            return self.attribution.native_removal_rows()
        except LibraryStorageError:
            raise BoardSettingsError() from None

    def prepare(self, entry_id, stamp):
        """Persist before projection and cleanup so failures retain the original."""
        stamp = validate(stamp)
        if stamp is None or stamp["action"] != "delete_board":
            raise BoardSettingsError()
        try:
            return self.attribution.retain_native_removal(
                entry_id, stamp["operation"], stamp["actor"]
            )
        except LibraryStorageError as error:
            if error.code == "board_settings_limit":
                raise BoardSettingsError(error.code) from None
            raise BoardSettingsError() from None

    def remove(self, entry_id, stamp, schedules):
        """Complete target cleanup before the shared worker reports failure."""
        _off_loop()
        identity(entry_id)
        try:
            if stamp is not None:
                operation, actor = self.prepare(entry_id, stamp)
                self.attribution.record(
                    SCOPE,
                    (("delete_board", entry_id + ":" + operation, actor),),
                )
        finally:
            # A projection failure can retire the owner, so cleanup stays in
            # this admitted worker.
            schedules.remove_target(entry_id)

    def recover(self, schedules):
        """Replay only attribution and cleanup, with no board delivery."""
        entries = self.snapshot()
        if not entries:
            return
        failed = False
        try:
            self.attribution.record(
                SCOPE,
                tuple(
                    ("delete_board", entry_id + ":" + operation, actor)
                    for entry_id, operation, actor in entries
                ),
            )
        except Exception:
            failed = True
        for entry_id, _, _ in entries:
            try:
                schedules.remove_target(entry_id)
            except Exception:
                failed = True
        if failed:
            raise BoardSettingsError()
