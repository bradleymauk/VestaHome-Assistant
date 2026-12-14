"""Conservative first-use admission in an exclusively owned private directory."""

import stat

from .library_database import LibraryStorageError, _off_loop


def prepare_path(database, create=None):
    """Admit an existing file, with optional exclusive startup initialization."""
    _off_loop()
    path = database._path
    try:
        fresh = False
        if create is not None:
            try:
                path.parent.mkdir(mode=0o700)
                fresh = True
            except FileExistsError:
                pass
        if not stat.S_ISDIR(path.parent.lstat().st_mode):
            raise LibraryStorageError("invalid_library_store")
        if fresh and create is not None:
            create()
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            raise LibraryStorageError("library_store_missing") from None
        if not stat.S_ISREG(mode):
            raise LibraryStorageError("invalid_library_store")
    except OSError:
        raise LibraryStorageError("library_unavailable") from None
