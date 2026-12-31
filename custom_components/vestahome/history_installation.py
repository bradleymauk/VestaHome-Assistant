"""Explicit first-use registration; no default path or implicit empty replacement."""

import os
import stat

from .domain.history import HistoryError, identity
from .domain.library import LibraryError
from .history_repository import HistoryRepository, _off_loop
from .publication_originals import claim_permit, fingerprint, read_permit, settle_permit

PUBLICATION_DATABASE = "publication.sqlite3"
PUBLICATION_REGISTRATION = PUBLICATION_DATABASE + ".registered"
REGISTRATION_PREFIX = b"VestaHome Publication 1\n"
REGISTRATION_BYTES = len(REGISTRATION_PREFIX) + 37


class HistoryInstallation:
    """Bind the publication store to a bounded private marker.

    Initialization must be explicitly requested on the serialized worker. Normal
    startup never creates directories, markers or databases. Interrupted or lost
    registration requires explicit recovery, not a new empty History collection.
    """

    def __init__(self, path, *, attribution=None):
        self._store = HistoryRepository(path, attribution=attribution)
        self._marker = self._store._path.with_name(self._store._path.name + ".registered")
        self._ready = False

    @property
    def repository(self):
        _off_loop()
        if not self._ready:
            raise HistoryError("history_not_admitted")
        return self._store

    def initialize(self, *, before_create=None):
        """Reserve a marker and database exclusively, never replace either file."""
        _off_loop()
        try:
            if not stat.S_ISDIR(self._store._path.parent.lstat().st_mode):
                raise HistoryError("invalid_history_path")
            if self._store._path.exists() or self._store._path.is_symlink():
                raise HistoryError("history_already_exists")
            if before_create is not None:
                before_create()
            descriptor = os.open(self._marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as marker:
                self._ready = False
                self._before_initialize()
                state = self._store.create()
                self._before_registration()
                marker.write(REGISTRATION_PREFIX + state.store_id.encode("ascii") + b"\n")
                marker.flush()
                os.fsync(marker.fileno())
                if os.name != "nt":
                    parent = os.open(self._store._path.parent, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fsync(parent)
                    finally:
                        os.close(parent)
                self._after_registration()
            return self.validate_startup()
        except FileExistsError:
            raise HistoryError("history_registration_exists") from None
        except OSError:
            raise HistoryError("history_unavailable") from None

    def prepare_capture(self):
        """An explicit publication may reserve wholly absent first-use storage.

        Reads/startup never call this. An admitted owner never recreates missing
        files, and any existing/partial registration still requires validation.
        """
        _off_loop()
        if not self._admit_existing():
            return self.initialize()
        return None

    def _admit_existing(self):
        if self._ready:
            return True
        try:
            for path in (self._store._path, self._marker):
                try:
                    path.lstat()
                except FileNotFoundError:
                    continue
                self.validate_startup()
                return True
            return False
        except OSError:
            raise HistoryError("history_unavailable") from None

    def validate_startup(self):
        """Validate marker binding and store; missing/partial/foreign never resets."""
        _off_loop()
        self._ready = False
        try:
            if not stat.S_ISREG(self._store._path.lstat().st_mode):
                raise HistoryError("invalid_history_registration")
            expected = self._read_registration()
            state = self._store.validate_startup()
            if state.store_id != expected:
                raise HistoryError("history_store_changed")
            self._ready = True
            return state
        except OSError:
            raise HistoryError("history_unavailable") from None

    def _read_registration(self):
        if not stat.S_ISREG(self._marker.lstat().st_mode):
            raise HistoryError("invalid_history_registration")
        with self._marker.open("rb") as source:
            value = source.read(REGISTRATION_BYTES + 1)
        if (
            len(value) != REGISTRATION_BYTES
            or not value.startswith(REGISTRATION_PREFIX)
            or not value.endswith(b"\n")
        ):
            raise HistoryError("invalid_history_registration")
        try:
            return identity(value[len(REGISTRATION_PREFIX) : -1].decode("ascii"))
        except UnicodeError, HistoryError:
            raise HistoryError("invalid_history_registration") from None

    def list_metadata(self):
        return self.repository.list_metadata()

    def read_projection(self, point=None, *, visible_only=False):
        return self.repository.read_projection(point, visible_only=visible_only)

    def get_playground(self):
        """A wholly fresh installation has blank Current before its first write."""
        from .virtual_board_current import blank_flagship, read_flagship

        _off_loop()
        if not self._admit_existing():
            return blank_flagship()
        return self.repository._run(read_flagship)

    def read_publication_original(self, operation):
        """Admit and read one exact permit. A wholly absent store stays absent."""
        _off_loop()
        try:
            if not self._admit_existing():
                return None
            return self.repository._run(
                lambda connection, _: read_permit(connection, operation), original_only=True
            )
        except ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def retain_publication_original(self, actor, receipt, *, first, before_commit=None):
        """Commit a first claim before delivery, or settle an existing reservation."""
        _off_loop()
        try:
            if first:
                self.prepare_capture()
            retain = claim_permit if first else settle_permit
            return self.repository._run(
                lambda connection, _: retain(connection, actor, receipt),
                write=True,
                before_commit=before_commit,
                original_only=True,
            )
        except LibraryError:
            raise
        except ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def publication_original_fingerprint(self, check):
        """Compare retained receipt changes even when History metadata is unchanged."""
        return self.repository._run(
            lambda connection, _: fingerprint(connection, check), original_only=True
        )

    def get(self, record_id, revision):
        return self.repository.get(record_id, revision)

    def append(
        self,
        record,
        status,
        revision=None,
        *,
        original=None,
        attribution=None,
        schedule=None,
        activity=(),
    ):
        return self.repository.append(
            record,
            status,
            revision,
            original=original,
            attribution=attribution,
            schedule=schedule,
            activity=activity,
        )

    def observe(self, record, revision):
        return self.repository.observe(record, revision)

    def delete(
        self,
        store_id,
        revision,
        operation_id,
        identities,
        *,
        original_only=False,
        before_commit=None,
    ):
        return self.repository.delete(
            store_id,
            revision,
            operation_id,
            identities,
            original_only=original_only,
            before_commit=before_commit,
        )

    def _before_initialize(self):
        """Private abrupt-exit seam after marker reservation."""

    def _before_registration(self):
        """Private abrupt-exit seam after database commit, before registration."""

    def _after_registration(self):
        """Private abrupt-exit seam after flushed registration."""
