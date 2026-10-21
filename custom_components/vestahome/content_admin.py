"""Explicit offline maintenance entry point; no HA discovery, keys or live swap.

Run as a module from the reviewed package root. Stopped-host/client flags are
operator declarations, not process detection or permission to stop Home Assistant.
"""

import argparse
import json
import sys

from . import content_backup
from .domain.library import LibraryError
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
        "counts": {
            state: sum(entry["state"] == state for entry in value["entries"])
            for state in ("active", "claimed", "missed", "uncertain")
        },
    }


def _dispatch(args):
    if args.action != "validate" and not (args.host_stopped and args.clients_closed):
        raise content_backup.BackupError("content_maintenance_stop_required")
    if args.action == "validate":
        content_backup.validate_backup(args.bundle, timeout=args.timeout)
        return {"result": "bundle_verified"}
    if args.action == "backup":
        content_backup.backup(args.directory, args.destination, timeout=args.timeout)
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


def main(arguments=None):
    """Return a process exit status and constant failures, never raw exceptions."""
    try:
        result = {"ok": True, **_dispatch(_parser().parse_args(arguments))}
    except LibraryError as error:
        result = {"ok": False, "error": error.code}
    except Exception:
        # The operator boundary also redacts OS/parser/owner failures before any
        # traceback can include private arguments. KeyboardInterrupt stays native.
        result = {"ok": False, "error": "content_maintenance_unavailable"}
    print(json.dumps(result, sort_keys=True, separators=(",", ":")), file=sys.stdout)
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
