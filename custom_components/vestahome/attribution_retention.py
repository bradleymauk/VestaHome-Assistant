"""Explicit offline retention of retired scopes, backed by a sealed full bundle.

No age-based eviction, background cleanup or content deletion. Current stores,
native board receipts and schedule creators remain protected at the budget limit.
"""

import hashlib
import json
import sqlite3
from contextlib import ExitStack, closing
from dataclasses import dataclass

from . import content_backup as bundles
from .native_attribution import SCOPE


@dataclass(frozen=True, slots=True, repr=False)
class RetentionPlan:
    """Exact offline review; private identities must not be printed or logged."""

    token: str
    scopes: tuple[str, ...]
    removable: int
    retained: int


def _inspect(directory):
    files = bundles._presence(directory)
    snapshot = bundles._admit(directory, files)
    protected = {SCOPE, snapshot.library.collection_id}
    if snapshot.history is not None:
        protected.add(snapshot.history.store_id)
    schedules = json.loads(snapshot.schedules)
    if "store_id" in schedules:
        protected.add(schedules["store_id"])
    rows = snapshot.attribution or ()
    candidates = tuple(
        row
        for row in rows
        if row[0] not in protected and row[1] not in ("schedule_creator", "schedule_computer")
    )
    check = bundles._budget(30)
    fingerprint = bundles._seal(directory, files, "00000000-0000-0000-0000-000000000001", check)
    return snapshot, RetentionPlan(
        hashlib.sha256(fingerprint).hexdigest(),
        tuple(sorted({row[0] for row in candidates})),
        len(candidates),
        len(rows) - len(candidates),
    )


def plan_retention(directory):
    """Offline dry run; does not create a store, archive or author."""
    bundles._off_loop()
    directory = bundles._path(directory)
    if (directory / bundles.PENDING).exists():
        raise bundles.BackupError("content_restore_pending")
    return bundles._safe(lambda: _inspect(directory)[1])


def _before_commit():
    """Private fault seam for transactional retention tests."""


def apply_retention(directory, archive, plan, *, confirm=False):
    """Stop HA first. Require an exact fresh plan and verified attribution backup.

    The complete immutable backup is the archive; restoration remains an explicit
    new-directory operation. Names and active historical references are untouched.
    """
    bundles._off_loop()
    if confirm is not True:
        raise bundles.BackupError("attribution_retention_confirmation_required")
    if type(plan) is not RetentionPlan:
        raise bundles.BackupError("invalid_attribution_retention_plan")
    directory, archive = bundles._path(directory), bundles._path(archive)

    def apply():
        if (directory / bundles.PENDING).exists() or (directory / bundles.PENDING).is_symlink():
            raise bundles.BackupError("content_restore_pending")
        current, actual = _inspect(directory)
        if plan != actual or bundles.validate_backup(archive) != current:
            raise bundles.BackupError("attribution_retention_changed")
        if not plan.removable:
            return 0
        with ExitStack() as stack:
            # Keep all content generations stable while the metadata-only write
            # commits. This also refuses concurrent content/actor transactions.
            for name in (*bundles.DATABASES, bundles.ADOPTION_DATABASE):
                if not (directory / name).exists():
                    continue
                lock = stack.enter_context(
                    closing(
                        sqlite3.connect(
                            (directory / name).as_uri() + "?mode=ro",
                            uri=True,
                            timeout=0.25,
                            autocommit=True,
                        )
                    )
                )
                lock.execute("BEGIN")
                lock.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            connection = stack.enter_context(
                closing(
                    sqlite3.connect(
                        (directory / bundles.ATTRIBUTION_DATABASE).as_uri() + "?mode=rw",
                        uri=True,
                        timeout=0.25,
                        autocommit=True,
                    )
                )
            )
            connection.execute("PRAGMA synchronous=EXTRA")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise bundles.BackupError("unsafe_content_backup_journal")
            connection.execute("BEGIN IMMEDIATE")
            if (
                _inspect(directory) != (current, plan)
                or bundles.validate_backup(archive) != current
            ):
                raise bundles.BackupError("attribution_retention_changed")
            removed = 0
            for scope in plan.scopes:
                removed += connection.execute(
                    "DELETE FROM actions WHERE scope=? AND action NOT IN ('schedule_creator','schedule_computer')",
                    (scope,),
                ).rowcount
            if removed != plan.removable:
                raise bundles.BackupError("attribution_retention_changed")
            _before_commit()
            connection.execute("COMMIT")
            return removed

    return bundles._safe(apply)
