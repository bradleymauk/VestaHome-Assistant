"""Explicit offline maintenance entry point; no HA discovery, keys or live swap.

Run as a module from the reviewed package root. Stopped-host/client flags are
operator declarations, not process detection or permission to stop Home Assistant.
"""

import argparse
import json
import sys

from . import content_backup
from .attribution_retention import apply_retention, plan_retention
from .domain.library import LibraryError
from .library_catalog_upgrade import inspect_catalog, maintain_catalog
from .library_database import LibraryStorageError
from .note_backup import backup_note, restore_note
from .note_library_upgrade import cutover as cutover_note_library
from .note_library_upgrade import stage as stage_note_library
from .schedule_store import ScheduleStore


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        # argparse normally echoes invalid arguments (possibly private paths).
        raise content_backup.BackupError("invalid_content_admin_request")


def _parser():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in (
        "validate",
        "backup",
        "restore",
        "activate",
        "review-schedules",
        "resume-schedules",
    ):
        command = commands.add_parser(name, allow_abbrev=False)
        if name in ("validate", "restore"):
            command.add_argument("--bundle", required=True)
        if name in ("backup", "restore"):
            command.add_argument("--destination", required=True)
        if name == "backup":
            command.add_argument("--require-adoption", action="store_true")
        if name in ("backup", "activate", "review-schedules", "resume-schedules"):
            command.add_argument("--directory", required=True)
        if name != "validate":
            command.add_argument("--host-stopped", action="store_true")
            command.add_argument("--clients-closed", action="store_true")
        if name == "activate":
            command.add_argument("--bundle-id", required=True)
        if name == "resume-schedules":
            command.add_argument("--store-id", required=True)
            command.add_argument("--generation", required=True)
        if name in ("activate", "resume-schedules"):
            command.add_argument("--confirm", action="store_true")
        if name not in ("review-schedules", "resume-schedules"):
            command.add_argument("--timeout", type=int, default=30)
    for name in ("inspect-catalog", "upgrade-catalog", "rollback-catalog"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--database", required=True)
        command.add_argument("--timeout", type=int, default=30)
        if name != "inspect-catalog":
            command.add_argument("--backup", required=True)
            command.add_argument("--collection-id", required=True)
            command.add_argument("--generation", required=True)
            command.add_argument("--host-stopped", action="store_true")
            command.add_argument("--clients-closed", action="store_true")
            command.add_argument("--confirm", action="store_true")
    for name in ("backup-note", "restore-note"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--source", required=True)
        command.add_argument("--destination", required=True)
        command.add_argument("--host-stopped", action="store_true")
        command.add_argument("--clients-closed", action="store_true")
    for name in ("stage-note-library", "upgrade-note-library", "rollback-note-library"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--directory", required=True)
        command.add_argument("--workspace", required=True)
        command.add_argument("--timeout", type=int, default=30)
        command.add_argument("--host-stopped", action="store_true")
        command.add_argument("--clients-closed", action="store_true")
        if name != "stage-note-library":
            command.add_argument("--plan-id", required=True)
            command.add_argument("--confirm", action="store_true")
    for name in ("review-attribution", "retain-attribution"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--directory", required=True)
        command.add_argument("--host-stopped", action="store_true")
        command.add_argument("--clients-closed", action="store_true")
        if name == "retain-attribution":
            command.add_argument("--bundle", required=True)
            command.add_argument("--plan-token", required=True)
            command.add_argument("--confirm", action="store_true")
    return parser


def _schedule_review(directory):
    # Same explicit path/reparse guard as backup; output is metadata only.
    directory = content_backup._path(directory)
    value = ScheduleStore(directory / "schedules.sqlite3").snapshot()
    if value["state"] != "ready":
        return {"state": "uninitialized"}
    hold = directory / content_backup.RESTORE_HOLD
    return {
        "state": "ready",
        "store_id": value["store_id"],
        "generation": str(value["generation"]),
        "execution_held": hold.exists() or hold.is_symlink(),
        **(
            {
                "note_counts": {
                    state: sum(entry["state"] == state for entry in value["note_entries"])
                    for state in ("active", "paused", "missed")
                },
            }
            if "note_entries" in value
            else {}
        ),
        "counts": {
            state: sum(entry["state"] == state for entry in value["entries"])
            for state in ("active", "claimed", "missed", "uncertain")
        },
    }


def _dispatch(args):
    if args.action not in ("validate", "inspect-catalog") and not (
        args.host_stopped and args.clients_closed
    ):
        raise content_backup.BackupError("content_maintenance_stop_required")
    if args.action == "inspect-catalog":
        return inspect_catalog(args.database, timeout=args.timeout)
    if args.action == "backup-note":
        backup_note(args.source, args.destination)
        return {"result": "note_backup_verified"}
    if args.action == "restore-note":
        paused = restore_note(args.source, args.destination)
        return {"result": "note_restore_staged", "newly_paused": paused}
    if args.action == "stage-note-library":
        return stage_note_library(args.directory, args.workspace, timeout=args.timeout)
    if args.action in ("upgrade-note-library", "rollback-note-library"):
        return cutover_note_library(
            args.directory,
            args.workspace,
            args.plan_id,
            rollback=args.action == "rollback-note-library",
            confirm=args.confirm,
            timeout=args.timeout,
        )
    if args.action in ("upgrade-catalog", "rollback-catalog"):
        return _catalog_change(args)
    if args.action in ("review-attribution", "retain-attribution"):
        plan = plan_retention(args.directory)
        if args.action == "review-attribution":
            return {
                "result": "attribution_review",
                "plan_token": plan.token,
                "removable": plan.removable,
                "retained": plan.retained,
                "expired_history": plan.expired_history,
                "purged_library": plan.purged_library,
                "expired_operations": plan.expired_operations,
            }
        if args.plan_token != plan.token:
            raise content_backup.BackupError("attribution_retention_changed")
        removed = apply_retention(args.directory, args.bundle, plan, confirm=args.confirm)
        return {"result": "attribution_retained", "removed": removed}
    if args.action == "validate":
        content_backup.validate_backup(args.bundle, timeout=args.timeout)
        return {"result": "bundle_verified"}
    if args.action == "backup":
        content_backup.backup(
            args.directory,
            args.destination,
            timeout=args.timeout,
            require_adoption=args.require_adoption,
        )
        return {"result": "backup_verified"}
    if args.action == "restore":
        identity = content_backup.restore_backup(
            args.bundle, args.destination, timeout=args.timeout
        )
        return {"result": "restore_staged", "bundle_id": identity, "activation_required": True}
    if args.action == "activate":
        content_backup.activate_restore(
            args.directory, args.bundle_id, confirm=args.confirm, timeout=args.timeout
        )
        return {"result": "restore_activated", "schedules": _schedule_review(args.directory)}
    if args.action == "review-schedules":
        return {"result": "schedule_review", "schedules": _schedule_review(args.directory)}
    value = args.generation
    if not (
        value.isascii() and value.isdecimal() and len(value) <= 19 and str(int(value)) == value
    ):
        raise content_backup.BackupError("invalid_content_admin_request")
    content_backup.resume_restored_schedules(
        args.directory, args.store_id, int(value), confirm=args.confirm
    )
    return {"result": "schedule_hold_released", "schedules": _schedule_review(args.directory)}


def _catalog_change(args):
    value = args.generation
    if not (
        value.isascii() and value.isdecimal() and len(value) <= 19 and str(int(value)) == value
    ):
        raise LibraryError("invalid_catalog_upgrade_request")
    return maintain_catalog(
        args.database,
        args.backup,
        args.collection_id,
        int(value),
        rollback=args.action == "rollback-catalog",
        host_stopped=args.host_stopped,
        clients_closed=args.clients_closed,
        confirm=args.confirm,
        timeout=args.timeout,
    )


def main(arguments=None):
    """Return a process exit status and constant failures, never raw exceptions."""
    try:
        result = {"ok": True, **_dispatch(_parser().parse_args(arguments))}
    except (LibraryError, LibraryStorageError) as error:
        result = {"ok": False, "error": error.code}
    except Exception:
        # The operator boundary also redacts OS/parser/owner failures before any
        # traceback can include private arguments. KeyboardInterrupt stays native.
        result = {"ok": False, "error": "content_maintenance_unavailable"}
    print(json.dumps(result, sort_keys=True, separators=(",", ":")), file=sys.stdout)
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
