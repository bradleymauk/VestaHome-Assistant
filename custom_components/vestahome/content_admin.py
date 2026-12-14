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
from .library_database import LibraryStorageError


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        # argparse normally echoes invalid arguments (possibly private paths).
        raise content_backup.BackupError("invalid_content_admin_request")


def _parser():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    validate = commands.add_parser("validate", allow_abbrev=False)
    validate.add_argument("--bundle", required=True)
    validate.add_argument("--timeout", type=int, default=30)
    backup = commands.add_parser("backup", allow_abbrev=False)
    backup.add_argument("--destination", required=True)
    backup.add_argument("--timeout", type=int, default=30)
    for name in ("backup", "review-attribution", "retain-attribution"):
        command = backup if name == "backup" else commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--directory", required=True)
        command.add_argument("--host-stopped", action="store_true")
        command.add_argument("--clients-closed", action="store_true")
        if name == "retain-attribution":
            command.add_argument("--bundle", required=True)
            command.add_argument("--plan-token", required=True)
            command.add_argument("--confirm", action="store_true")
    return parser


def _dispatch(args):
    if args.action != "validate" and not (args.host_stopped and args.clients_closed):
        raise content_backup.BackupError("content_maintenance_stop_required")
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
    content_backup.backup(
        args.directory,
        args.destination,
        timeout=args.timeout,
    )
    return {"result": "backup_verified"}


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
