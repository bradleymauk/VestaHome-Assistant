"""Private display names and actor references, never authentication identities."""

import json
import os
import tempfile
import unicodedata
from pathlib import Path


class ProfileError(ValueError):
    """Fixed failure without submitted names or storage paths."""

    def __init__(self):
        super().__init__("profile_unavailable")


def normalize_name(value):
    """Trim a bounded display name without changing its spelling."""
    if type(value) is not str:
        raise ProfileError()
    name = value.strip()
    if not 1 <= len(name) <= 100 or any(unicodedata.category(c) == "Cc" for c in name):
        raise ProfileError()
    return name


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProfileError()
        result[key] = value
    return result


class UserProfiles:
    """Atomic bounded sidecar owned by the retained Library worker.

    Historical references resolve current names. Legacy authors stay unknown.
    Content receipts and attribution metadata have separate commit boundaries.
    """

    def __init__(self, path):
        self.path = Path(path)

    def _read(self):
        try:
            if self.path.is_symlink():
                raise ProfileError()
            if not self.path.exists():
                return {"version": 1, "names": {}, "actions": {}}
            if not self.path.is_file() or self.path.stat().st_size > 2_000_000:
                raise ProfileError()
            value = json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
            self._validate(value)
            return value
        except OSError, ValueError, TypeError, KeyError:
            raise ProfileError() from None

    @staticmethod
    def _validate(value):
        if type(value) is not dict or set(value) != {"version", "names", "actions"}:
            raise ProfileError()
        if type(value["version"]) is not int or value["version"] != 1:
            raise ProfileError()
        names, actions = value["names"], value["actions"]
        if (
            type(names) is not dict
            or len(names) > 100
            or type(actions) is not dict
            or len(actions) > 10000
        ):
            raise ProfileError()
        for actor, name in names.items():
            if type(actor) is not str or not 1 <= len(actor) <= 128 or normalize_name(name) != name:
                raise ProfileError()
        for key, actor in actions.items():
            if (
                type(key) is not str
                or not 1 <= len(key) <= 320
                or type(actor) is not str
                or actor not in names
            ):
                raise ProfileError()

    def _write(self, value):
        self._validate(value)
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        if len(data) > 2_000_000:
            raise ProfileError()
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.is_symlink():
                raise ProfileError()
            descriptor, temporary = tempfile.mkstemp(prefix=".profile-", dir=self.path.parent)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except OSError:
            raise ProfileError() from None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)

    def request(self, actor, action, name=None):
        """Read/save only the authenticated actor's own profile."""
        if type(actor) is not str or not 1 <= len(actor) <= 128 or action not in ("read", "save"):
            raise ProfileError()
        value = self._read()
        if action == "save":
            value["names"][actor] = normalize_name(name)
            self._write(value)
        return {"name": value["names"].get(actor, "")}

    def record(self, actor, action, subject):
        """First attribution wins; replay cannot transfer authorship."""
        value = self._read()
        if actor not in value["names"]:
            return
        key = action + ":" + subject
        if key not in value["actions"]:
            value["actions"][key] = actor
            self._write(value)

    def resolve(self, action, subject):
        """Resolve a historical reference against the current name."""
        value = self._read()
        return value["names"].get(value["actions"].get(action + ":" + subject), "")

    def schedule_actor(self, identity):
        """Preserve an unambiguous previously recorded schedule creator on upgrade."""
        actors = {
            actor
            for key, actor in self._read()["actions"].items()
            if key.startswith("schedule_create:" + identity + ":")
        }
        return next(iter(actors)) if len(actors) == 1 else None

    def resolve_actor(self, actor):
        """Resolve committed SQL actor references after a display-name change."""
        return self._read()["names"].get(actor, "")
