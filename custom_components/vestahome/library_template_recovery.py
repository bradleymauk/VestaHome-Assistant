"""Explicit-path mixed recovery on the retained Library worker.

One rollback-journal transaction owns both lifecycle changes and the original
Library receipt. Callers must serialize this owner on the retained SQL worker.
No creation, migration, automatic retry, board send or global path discovery.
"""

import hashlib
import json
import sqlite3
import stat
from contextlib import closing

from . import attribution_store, library_catalog_receipts, library_receipts
from .domain.catalog_mutations import CatalogMutations
from .domain.library import LibraryError
from .domain.library_mutations import LibraryMutations
from .library_catalog_records import CatalogRecords
from .library_catalog_repository import CatalogRepository
from .library_catalog_schema import CATALOG_SCHEMA_VERSION
from .library_database import SCHEMA_VERSION, LibraryStorageError, _off_loop
from .library_records import LibraryRecords
from .library_repository import SqliteLibrary
from .template_store import TemplateStore, mutation_fingerprint


class MixedRecovery:
    """Bounded board/template batches using existing owners and receipt format."""

    def __init__(self, library, templates, *, attribution=None):
        if (
            type(library) not in (SqliteLibrary, CatalogRepository)
            or type(templates) is not TemplateStore
        ):
            raise LibraryError("invalid_mixed_recovery")
        self.library, self.templates = library, templates
        self.attribution = attribution

    def _admit(self):
        _off_loop()
        library, templates = self.library.database._path, self.templates.path
        try:
            if (
                library.parent != templates.parent
                or library.parent.is_symlink()
                or not stat.S_ISREG(library.lstat().st_mode)
                or not stat.S_ISREG(templates.lstat().st_mode)
                or library.samefile(templates)
            ):
                raise LibraryError("invalid_mixed_recovery")
            metadata = self.library.validate_startup()
            with closing(self.library.database._connect(readonly=True)) as connection:
                if connection.execute("PRAGMA main.journal_mode").fetchone() != ("delete",):
                    raise LibraryError("unsafe_mixed_recovery_journal")
            if self.templates.snapshot()["state"] != "ready":
                raise LibraryError("mixed_recovery_not_ready")
            return metadata
        except OSError, sqlite3.Error:
            raise LibraryStorageError("mixed_recovery_unavailable") from None

    def _request(
        self, command, board_ids, generation, store_id, template_generation, template_ids, confirm
    ):
        if type(command) is not str or command not in ("restore", "purge"):
            raise LibraryError("invalid_mixed_recovery")
        if type(confirm) is not bool or confirm != (command == "purge"):
            raise LibraryError("mixed_recovery_confirmation_required")
        board_request = (
            library_catalog_receipts.request
            if type(self.library) is CatalogRepository
            else library_receipts.request
        )
        arguments, board_fingerprint = board_request(
            command + "_selected", (board_ids, generation), {}
        )
        template_fingerprint = mutation_fingerprint(
            command, store_id, template_generation, template_ids
        )
        if not 1 <= len(arguments["identities"]) <= 64 - len(template_ids):
            raise LibraryError("invalid_mixed_recovery")
        # The ordered exact sets, both generations/identities, owner kind and
        # destructive confirmation are bound before reserving any receipt.
        fingerprint = hashlib.sha256(
            b"mixed-recovery-v1\0"
            + board_fingerprint
            + template_fingerprint.encode()
            + bytes([confirm])
        ).digest()
        return arguments, tuple(template_ids), fingerprint

    def prepare(
        self,
        command,
        board_ids,
        generation,
        store_id,
        template_generation,
        template_ids,
        *,
        confirm=False,
    ):
        """Reserve one original token; no lifecycle/content is changed."""
        _off_loop()
        _, _, fingerprint = self._request(
            command, board_ids, generation, store_id, template_generation, template_ids, confirm
        )
        self._admit()
        return self.library._transaction(
            lambda owner: library_receipts.reserve(
                owner.records if type(self.library) is CatalogRepository else owner, fingerprint
            ),
            write=True,
        )

    def execute(
        self,
        token,
        command,
        board_ids,
        generation,
        store_id,
        template_generation,
        template_ids,
        *,
        confirm=False,
    ):
        """Commit both sets or neither, replaying only the bound original result."""
        _off_loop()
        arguments, template_ids, fingerprint = self._request(
            command, board_ids, generation, store_id, template_generation, template_ids, confirm
        )
        metadata = self._admit()
        try:
            with closing(self.library.database._connect(readonly=False)) as connection:
                connection.execute(
                    "ATTACH DATABASE ? AS recovery_templates",
                    (self.templates.path.as_uri() + "?mode=rw",),
                )
                for schema in ("main", "recovery_templates"):
                    if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != (
                        "delete",
                    ):
                        raise LibraryError("unsafe_mixed_recovery_journal")
                    connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
                    if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                        raise LibraryError("unsafe_mixed_recovery_journal")
                if command == "purge":
                    attribution_store.prepare(connection, self.attribution)
                connection.execute("BEGIN IMMEDIATE")
                try:
                    result = self._execute(
                        connection,
                        metadata,
                        token,
                        command,
                        arguments,
                        store_id,
                        template_generation,
                        template_ids,
                        fingerprint,
                    )
                    self.library._before_commit(connection)
                    connection.execute("COMMIT")
                    self.library._after_commit()
                    return result
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
        except OSError, sqlite3.Error:
            raise LibraryStorageError("mixed_recovery_unavailable") from None

    def reconcile(
        self,
        token,
        command,
        board_ids,
        generation,
        store_id,
        template_generation,
        template_ids,
        *,
        confirm=False,
    ):
        """Read only the bound original outcome, even if the sidecar is unavailable."""
        _off_loop()
        _, _, fingerprint = self._request(
            command, board_ids, generation, store_id, template_generation, template_ids, confirm
        )

        def read(owner):
            records = owner.records if type(self.library) is CatalogRepository else owner
            original, payload = library_receipts.lookup(records, token)
            if original != fingerprint:
                raise LibraryError("operation_mismatch")
            return library_receipts.decode_result(payload) if payload is not None else None

        return self.library._transaction(read, write=False)

    def _execute(
        self,
        connection,
        metadata,
        token,
        command,
        arguments,
        store_id,
        template_generation,
        template_ids,
        fingerprint,
    ):
        version = (
            CATALOG_SCHEMA_VERSION if type(self.library) is CatalogRepository else SCHEMA_VERSION
        )
        current = self.library.database._metadata(
            connection, integrity=False, expected_version=version
        )
        if current != metadata:
            raise LibraryError("stale_generation")
        records = LibraryRecords(connection, current.generation)
        template_store_id, template_current, states = self.templates._validate(
            connection, schema="recovery_templates"
        )
        if template_store_id != store_id:
            raise LibraryError("template_store_changed")
        original, payload = library_receipts.lookup(records, token)
        if original != fingerprint:
            raise LibraryError("operation_mismatch")
        if payload is not None:
            return library_receipts.decode_result(payload)
        if current.generation >= 2**63 - 1:
            raise LibraryError("invalid_mixed_recovery")
        owner = (
            CatalogMutations(
                CatalogRecords(records, self.library.text),
                new_id=self.library.new_id,
                now=self.library.now,
            )
            if type(self.library) is CatalogRepository
            else LibraryMutations(records, new_id=self.library.new_id, now=self.library.now)
        )
        affected = getattr(owner, command + "_selected")(**arguments)
        self.templates._apply(
            connection,
            command,
            template_generation,
            template_ids,
            template_current,
            states,
            schema="recovery_templates",
        )
        connection.execute("UPDATE main.collection SET generation=generation+1 WHERE singleton=1")
        payload = json.dumps(
            [current.generation + 1, [], affected + len(template_ids)], separators=(",", ":")
        )
        connection.execute(
            "UPDATE main.receipts SET result=? WHERE sequence=?", (payload, token.sequence)
        )
        return library_receipts.decode_result(payload)
