"""Conservative first-use admission in an exclusively owned private directory."""

import stat

from .library_database import LibraryStorageError, _off_loop
from .library_repository import SqliteLibrary


def prepare_path(database, create):
    """Only an exclusively created directory permits the supplied initializer."""
    _off_loop()
    path = database._path
    try:
        try:
            path.parent.mkdir(mode=0o700)
        except FileExistsError:
            fresh = False
        else:
            fresh = True
        if not stat.S_ISDIR(path.parent.lstat().st_mode):
            raise LibraryStorageError("invalid_library_store")
        if fresh:
            create()
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            raise LibraryStorageError("library_store_missing") from None
        if not stat.S_ISREG(mode):
            raise LibraryStorageError("invalid_library_store")
    except OSError:
        raise LibraryStorageError("library_unavailable") from None


class InstallationLibrary(SqliteLibrary):
    """Create only when this invocation exclusively creates the data directory.

    An existing directory is evidence of prior use, even if empty. Missing,
    partial or invalid stores require explicit recovery, never an automatic reset.
    The host supplies its private path; filesystem work stays on the SQL worker.
    """

    def validate_startup(self):
        prepare_path(self.database, self.database.create)
        return super().validate_startup()
