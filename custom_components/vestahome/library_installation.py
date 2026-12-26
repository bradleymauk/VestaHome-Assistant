"""Worker-owned fresh catalog creation and conservative existing-store selection."""

from pathlib import Path

from .connected_library_schema import OPERATION_PRODUCT_VERSION
from .domain.graphic_catalog import MAX_CATALOG_CHARACTERS, CatalogFormatError
from .library_catalog_repository import CatalogRepository
from .library_catalog_schema import baseline
from .library_database import LibraryDatabase, LibraryStorageError, _off_loop
from .library_initialization import prepare_path
from .setup_work import validation_section


def packaged_catalog(*, release=False):
    """Read the installed Color Field manifest or the development fixture."""
    _off_loop()
    try:
        with validation_section("manifest"):
            module = Path(__file__).resolve()
            fixture = module.parents[2] / "contracts/spec/graphic-catalog-v1.json"
            path = (
                module.with_name("color-field-catalog-v1.json")
                if release or not fixture.is_file()
                else fixture
            )
            with path.open(encoding="utf-8") as source:
                text = source.read(MAX_CATALOG_CHARACTERS + 1)
            baseline(text)
        return text
    except OSError, UnicodeError, CatalogFormatError:
        raise LibraryStorageError("invalid_library_store") from None


class InstallationRepository:
    """Open the current Library for normal installs and operational backups.

    Header selection is not admission: the selected owner performs its complete
    semantic validation and guarded native recovery. Every filesystem/SQL call
    remains on the existing serialized worker. Only the capability is read on-loop.
    """

    _schema_version = OPERATION_PRODUCT_VERSION

    def __init__(self, path):
        self.database = LibraryDatabase(path)
        self._repository = None
        self._bound_repository = None
        self._collection_id = None
        self._release_catalog = True
        self._rotation_history_resolver = lambda: None

    @classmethod
    def for_catalog_fixture(cls, path):
        """Select a synthetic catalog explicitly for disposable development fixtures."""
        owner = cls(path)
        owner._release_catalog = False
        return owner

    def _read_catalog(self):
        return packaged_catalog(release=self._release_catalog)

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
        candidate = self._repository_for_catalog()
        from .connected_library_schema import initialize
        from .connected_role_store import ConnectedRoleStore

        roles = ConnectedRoleStore(self.database._path.with_name(ConnectedRoleStore.filename))
        if any(path.exists() or path.is_symlink() for path in (roles.path, roles.marker)):
            raise LibraryStorageError("invalid_library_store")

        def create(connection, identity):
            initialize(connection, candidate.text, identity)
            roles.change(0, lambda _value: None, lambda: None)

        return self.database._create(create, candidate._validate_connection)

    def validate_startup(self):
        """Admit the Library and allow exclusive initialization on first startup."""
        return self._validate(self._create_catalog)

    def validate_existing(self):
        """Admit the Library without creating a directory, database or role store."""
        return self._validate(None)

    def _validate(self, create):
        _off_loop()
        self._repository = None
        with validation_section("library_path"):
            prepare_path(self.database, create)
            version = self.database.header_version()
        if version != self._schema_version:
            raise LibraryStorageError("unsupported_library_schema")
        with validation_section("repository_selection"):
            selected = self._bound_repository or self._repository_for_catalog()
        with validation_section("library_snapshot"):
            metadata = selected.validate_startup()
        if self._collection_id is not None and metadata.collection_id != self._collection_id:
            selected._admitted = False
            raise LibraryStorageError("invalid_library_store")
        if self._bound_repository is not None:
            # A revalidated generation can require a full refresh. Do not serve
            # deltas captured before the failed admission or external repair.
            with selected.peer_changes_lock:
                selected.peer_changes.clear()
        self._bound_repository = selected
        self._collection_id = metadata.collection_id
        self._repository = selected
        return metadata

    def _repository_for_catalog(self):
        text = self._read_catalog()
        from .connected_library_repository import ConnectedLibraryRepository

        repository = ConnectedLibraryRepository(self.database._path, text)
        repository._rotation_history_resolver = self._rotation_history_resolver
        return repository
