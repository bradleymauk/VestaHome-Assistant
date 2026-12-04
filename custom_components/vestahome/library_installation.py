"""Worker-owned fresh catalog creation and conservative existing-store selection."""

from pathlib import Path

from .connected_library_schema import PRODUCT_SCHEMA_VERSION
from .domain.graphic_catalog import MAX_CATALOG_CHARACTERS, CatalogFormatError, parse_catalog
from .library_catalog_repository import CatalogRepository
from .library_catalog_schema import CATALOG_SCHEMA_VERSION, initialize_catalog_candidate
from .library_database import SCHEMA_VERSION, LibraryDatabase, LibraryStorageError, _off_loop
from .library_initialization import prepare_path
from .library_repository import SqliteLibrary


def packaged_catalog():
    """Read only the fixed shipped manifest, bounded before parsing, off-loop."""
    _off_loop()
    try:
        with Path(__file__).with_name("graphic-catalog-v1.json").open(encoding="utf-8") as source:
            text = source.read(MAX_CATALOG_CHARACTERS + 1)
        parse_catalog(text)
        return text
    except OSError, UnicodeError, CatalogFormatError:
        raise LibraryStorageError("invalid_library_store") from None


class InstallationRepository:
    """Select one fully admitted owner without upgrading, merging or resetting.

    Header selection is not admission: the selected owner performs its complete
    semantic validation and guarded native recovery. Every filesystem/SQL call
    remains on the existing serialized worker. Only the capability is read on-loop.
    """

    def __init__(self, path, *, connected_fresh=False):
        self.database = LibraryDatabase(path)
        self._repository = None
        self.connected_fresh = connected_fresh

    @property
    def catalog_supported(self):
        return isinstance(self._repository, CatalogRepository)

    @property
    def repository(self):
        _off_loop()
        if self._repository is None:
            raise LibraryStorageError("library_not_ready")
        return self._repository

    def _create_catalog(self):
        text = packaged_catalog()
        if self.connected_fresh:
            from .connected_library_repository import ConnectedLibraryRepository
            from .connected_library_schema import initialize
            from .connected_role_store import ConnectedRoleStore

            roles = ConnectedRoleStore(self.database._path.with_name("roles.json"))
            if any(path.exists() or path.is_symlink() for path in (roles.path, roles.marker)):
                raise LibraryStorageError("invalid_library_store")
            candidate = ConnectedLibraryRepository(self.database._path, text)

            def create(connection, identity):
                initialize(connection, text, identity)
                roles.change(0, lambda _value: None, lambda: None)

            return self.database._create(create, candidate._validate_connection)
        candidate = CatalogRepository(self.database._path, text)
        return self.database._create(
            lambda connection, identity: initialize_catalog_candidate(connection, text, identity),
            candidate._validate_connection,
        )

    def validate_startup(self):
        _off_loop()
        self._repository = None
        prepare_path(self.database, self._create_catalog)
        version = self.database.header_version()
        if version == SCHEMA_VERSION:
            selected = SqliteLibrary(self.database._path)
        elif version == CATALOG_SCHEMA_VERSION:
            selected = CatalogRepository(self.database._path, packaged_catalog())
        elif version == 7:
            from .connected_library_repository import ConnectedLibraryRepository

            selected = ConnectedLibraryRepository(self.database._path, packaged_catalog())
        elif version == PRODUCT_SCHEMA_VERSION:
            from .connected_library_product_upgrade import ProductConnectedLibraryCandidate

            selected = ProductConnectedLibraryCandidate(self.database._path, packaged_catalog())
        else:
            raise LibraryStorageError("unsupported_library_schema")
        metadata = selected.validate_startup()
        self._repository = selected
        return metadata

    # Explicit service surface, not arbitrary attribute/method forwarding.
    def prepare(self, command, *args, **kwargs):
        return self.repository.prepare(command, *args, **kwargs)

    def execute(self, token, command, *args, **kwargs):
        return self.repository.execute(token, command, *args, **kwargs)

    def reconcile(self, token):
        return self.repository.reconcile(token)

    def get(self, identity):
        return self.repository.get(identity)

    def page_items(self, **options):
        return self.repository.page_items(**options)

    def page_categories(self, **options):
        return self.repository.page_categories(**options)

    def get_playground(self):
        from .connected_library_repository import is_connected_repository

        if is_connected_repository(self.repository):
            from .native_playground_storage import read

            return read(self.repository)
        return self.repository.get_playground()

    def publish_playground(self, message, revision):
        from .connected_library_repository import is_connected_repository

        if is_connected_repository(self.repository):
            from .native_playground_storage import publish

            return publish(self.repository, message, revision)
        return self.repository.publish_playground(message, revision)
