"""Run registered Library migrations before the retained worker admits clients."""

import hashlib
import logging
import os
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from . import content_backup, note_library_upgrade
from .connected_library_schema import (
    OPERATION_PRODUCT_VERSION,
    PRODUCT_SCHEMA_VERSION,
    SCHEMA_VERSION,
)
from .library_database import LibraryStorageError

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = 60

# Each step owns the affected files, candidate validation, atomic cutover and
# exact rollback. The runner owns backup, durable preparation and sequencing.
_STEPS = {
    SCHEMA_VERSION: (PRODUCT_SCHEMA_VERSION, note_library_upgrade),
    PRODUCT_SCHEMA_VERSION: (OPERATION_PRODUCT_VERSION, note_library_upgrade),
}


def upgrade_before_admission(database, version):
    """Advance registered versions in order, with no reset or implicit downgrade."""
    while version in _STEPS:
        target, step = _STEPS[version]
        if target <= version:
            raise LibraryStorageError("library_upgrade_failed")
        try:
            content_backup._safe(partial(_apply_step, database._path.parent, version, target, step))
        except content_backup.BackupError as error:
            _LOGGER.error(
                "Library schema upgrade %s to %s stopped: %s", version, target, error.code
            )
            raise LibraryStorageError("library_upgrade_failed") from None
        if database.header_version() != target:
            raise LibraryStorageError("library_upgrade_failed")
        _LOGGER.info(
            "Library schema upgraded from %s to %s after verified backup.", version, target
        )
        version = target
    return version


def _source_digest(directory, step):
    check = content_backup._budget(_TIMEOUT)
    files = {name: content_backup._digest(directory / name, check) for name in step.MEMBERS}
    return hashlib.sha256(content_backup._encode(files)).hexdigest()


def _apply_step(directory, version, target, step):
    directory = content_backup._path(directory)
    root = content_backup._path(directory.parent / f".{directory.name}-library-upgrades")
    root.mkdir(mode=0o700, exist_ok=True)
    content_backup._sync(root.parent)
    source = _source_digest(directory, step)
    # The compact directory name locates a plan. Cutover still compares the
    # complete sealed database and role hashes against the live files.
    prepared = content_backup._path(root / f"{version}-to-{target}-{source[:32]}")
    if not prepared.exists():
        # A process can die before publication. Only a fully prepared directory
        # is discoverable on restart, and the original database is still intact.
        with TemporaryDirectory(prefix=".preparing-", dir=root) as work:
            attempt = Path(work) / "prepared"
            attempt.mkdir(mode=0o700)
            step.stage(directory, attempt / "plan", timeout=_TIMEOUT)
            content_backup.backup(directory, attempt / "backup", timeout=_TIMEOUT)
            if _source_digest(directory, step) != source:
                raise content_backup.BackupError("content_store_changed")
            content_backup._sync(attempt)
            os.rename(attempt, prepared)
            content_backup._sync(root)
    content_backup.validate_backup(prepared / "backup", timeout=_TIMEOUT)
    plan = prepared / "plan"
    step.cutover(directory, plan, step.sealed_plan_id(plan), confirm=True, timeout=_TIMEOUT)
