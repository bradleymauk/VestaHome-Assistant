"""Secret-free retained removal receipts, independent of HA registry lifetime."""

import json
import os
import tempfile
from pathlib import Path

from .board_settings_store import _pairs, _plain
from .domain.board_settings import BoardSettingsError, identity
from .library_database import _off_loop
from .native_attribution import SCOPE, validate

FILENAME = "native-removals.json"
MAX_BYTES = 512 * 1024


class NativeRemovals:
    """Retain at most 1024 explicit removals; never evict or reassign an actor."""

    def __init__(self, path):
        self.path = Path(path)

    def snapshot(self):
        _off_loop()
        try:
            for parent in self.path.parents:
                if parent.exists():
                    _plain(parent, directory=True)
            if not self.path.exists() and not self.path.is_symlink():
                return {"version": 1, "entries": {}}
            _plain(self.path)
            with self.path.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise BoardSettingsError()
            value = json.loads(raw, object_pairs_hook=_pairs)
            if (
                type(value) is not dict
                or set(value) != {"version", "entries"}
                or type(value["version"]) is not int
                or value["version"] != 1
                or type(value["entries"]) is not dict
                or len(value["entries"]) > 1024
            ):
                raise BoardSettingsError()
            for entry_id, stamp in value["entries"].items():
                identity(entry_id)
                if validate(stamp) is None or stamp["action"] != "delete_board":
                    raise BoardSettingsError()
            return value
        except OSError, ValueError, TypeError, RecursionError:
            raise BoardSettingsError() from None

    def prepare(self, entry_id, stamp):
        """Persist before projection/cleanup; a failed projection retains the receipt."""
        _off_loop()
        identity(entry_id)
        stamp = validate(stamp)
        if stamp is None or stamp["action"] != "delete_board":
            raise BoardSettingsError()
        value = self.snapshot()
        if entry_id in value["entries"]:
            return value["entries"][entry_id]
        if len(value["entries"]) >= 1024:
            raise BoardSettingsError("board_settings_limit")
        value["entries"][entry_id] = stamp
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
        if len(raw) > MAX_BYTES:
            raise BoardSettingsError("board_settings_limit")
        temporary = None
        try:
            descriptor, temporary = tempfile.mkstemp(
                prefix=".native-removal-", dir=self.path.parent
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            if os.name != "nt":
                descriptor = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        except OSError:
            raise BoardSettingsError() from None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)
        return stamp

    def remove(self, entry_id, stamp, attribution, schedules):
        """Complete target cleanup before the shared worker reports any failure."""
        _off_loop()
        identity(entry_id)
        try:
            if stamp is not None:
                retained = self.prepare(entry_id, stamp)
                attribution.record(
                    SCOPE,
                    (
                        (
                            retained["action"],
                            entry_id + ":" + retained["operation"],
                            retained["actor"],
                        ),
                    ),
                )
        finally:
            # The caller's service gate may close on attribution failure. Keep
            # both effects inside this one admitted worker, not a second call.
            schedules.remove_target(entry_id)

    def recover(self, attribution, schedules):
        """Replay metadata and target cleanup only; never publish or enable a board."""
        entries = self.snapshot()["entries"]
        if not entries:
            return
        failed = False
        try:
            attribution.record(
                SCOPE,
                tuple(
                    (stamp["action"], entry_id + ":" + stamp["operation"], stamp["actor"])
                    for entry_id, stamp in entries.items()
                ),
            )
        except Exception:
            failed = True
        for entry_id in entries:
            try:
                schedules.remove_target(entry_id)
            except Exception:
                failed = True
        if failed:
            raise BoardSettingsError()
