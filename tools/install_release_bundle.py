"""Plan or install a verified development bundle with local rollback copies."""

import argparse
import hashlib
import json
import ntpath
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from tools.build_release_bundle import PREFIX

CHUNK_SIZE = 1024 * 1024


def file_hash(path):
    try:
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    except FileNotFoundError:
        return None


def checked_path(root, relative):
    parts = PurePosixPath(relative).parts
    if (
        not parts
        or "/".join(parts) != relative
        or any(re.fullmatch(r"[A-Za-z0-9_.-]+", part) is None for part in parts)
        or any(part.endswith(".") or ntpath.isreserved(part) for part in parts)
        or any(part in {".storage", "__pycache__"} for part in parts)
        or relative.endswith((".pyc", ".pyo"))
    ):
        raise ValueError("Invalid runtime path in bundle.")
    path = root.joinpath(*parts)
    if path.resolve() != path:
        raise ValueError("Runtime paths must not use links or redirections.")
    return path


def replace_file(target, source, expected, previous, *, before_rename=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.NamedTemporaryFile(
        dir=target.parent, prefix=".vestahome-install-", suffix=".tmp", delete=False
    )
    staged = Path(temporary.name)
    try:
        with temporary:
            shutil.copyfileobj(source, temporary, CHUNK_SIZE)
            temporary.flush()
            os.fsync(temporary.fileno())
        if file_hash(staged) != expected:
            raise ValueError(f"Staged hash mismatch for {target.name}.")
        if file_hash(target) != previous:
            raise ValueError(f"Installed file changed after planning: {target.name}.")
        if before_rename is not None:
            # A share can lose both the rename reply and the first readback.
            before_rename()
        try:
            os.replace(staged, target)
        except OSError:
            if file_hash(target) != expected:
                raise
    finally:
        staged.unlink(missing_ok=True)


def check_inventory(root, directory, records):
    """Reject unreviewed files. Never remove stale or interrupted transfers."""
    for path in directory.iterdir():
        if path.is_symlink() or path.is_junction():
            raise ValueError("Unreviewed runtime redirection.")
        if path.name == "__pycache__" and path.is_dir():
            continue
        if path.name == ".storage":
            raise ValueError("Unexpected storage in the runtime directory.")
        if path.is_dir():
            check_inventory(root, path, records)
        elif path.relative_to(root).as_posix() not in records:
            raise ValueError("Unexpected runtime file or unfinished transfer.")


def deployment(manifest_path, target_root, evidence, *, apply=False, reviewed=None):
    target_root = target_root.absolute()
    evidence = evidence.absolute()
    if (
        target_root.parts[-2:] != ("custom_components", "vestahome")
        or target_root.resolve() != target_root
        or not target_root.is_dir()
    ):
        raise ValueError("Target must be the installed custom_components/vestahome directory.")
    if (
        evidence.resolve() != evidence
        or evidence.is_relative_to(target_root)
        or target_root.is_relative_to(evidence)
        or str(evidence).startswith(("//", "\\\\"))
    ):
        raise ValueError("Use a fresh local evidence directory outside the installation.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    name = manifest["archive"]
    if (
        manifest["channel"] != "development-code-only"
        or re.fullmatch(r"[0-9a-f]{40}", manifest["sourceCommit"]) is None
        or type(manifest["validationRun"]) is not int
        or manifest["validationRun"] <= 0
        or name != f"vestahome-{manifest['sourceCommit']}.zip"
    ):
        raise ValueError("Require the manifest from a verified development bundle.")
    archive_path = manifest_path.with_name(name)
    if file_hash(archive_path) != manifest["sha256"]:
        raise ValueError("Bundle archive hash mismatch.")
    inventory = manifest["files"]
    with zipfile.ZipFile(archive_path) as bundle:
        members = bundle.namelist()
        if len(members) != len(inventory) or set(members) != set(inventory):
            raise ValueError("Bundle inventory mismatch.")
        if PREFIX + "manifest.json" not in inventory:
            raise ValueError("Integration manifest is required.")
        records = {}
        seen = set()
        for member in sorted(members):
            if not member.startswith(PREFIX):
                raise ValueError("Bundle includes a non-runtime path.")
            relative = member[len(PREFIX) :]
            target = checked_path(target_root, relative)
            if relative.casefold() in seen:
                raise ValueError("Bundle includes paths that collide on Windows.")
            seen.add(relative.casefold())
            with bundle.open(member) as source:
                expected = hashlib.file_digest(source, "sha256").hexdigest()
            if expected != inventory[member]:
                raise ValueError("Bundle file hash mismatch.")
            records[relative] = {
                "previous": file_hash(target),
                "sha256": expected,
                "bytes": bundle.getinfo(member).file_size,
            }
        changes = {path: row for path, row in records.items() if row["previous"] != row["sha256"]}
        report = {
            "sourceCommit": manifest["sourceCommit"],
            "validationRun": manifest["validationRun"],
            "archiveSha256": manifest["sha256"],
            "runtimeFiles": len(records),
            "transferBytes": sum(row["bytes"] for row in changes.values()),
            "largestTemporaryBytes": max((row["bytes"] for row in changes.values()), default=0),
            "shareAvailableBytesAtPlan": shutil.disk_usage(target_root).free,
            "changes": changes,
        }
        if reviewed is not None:
            # Free space may fluctuate. Pin provenance, candidate and the installed baseline.
            if not isinstance(reviewed, dict) or any(
                reviewed.get(key) != report[key]
                for key in ("sourceCommit", "validationRun", "archiveSha256", "changes")
            ):
                raise ValueError("The reviewed bundle or installation has changed.")
            check_inventory(target_root, target_root, records)
        if apply:
            install(bundle, target_root, evidence, report, records, strict=reviewed is not None)
        return report


def install(bundle, root, evidence, report, records, *, strict):
    changes = report["changes"]
    evidence.mkdir(parents=True, exist_ok=False)
    (evidence / "plan.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for relative, row in changes.items():
        target = checked_path(root, relative)
        if row["previous"] is not None:
            backup = evidence / "backup" / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, backup)
            if file_hash(backup) != row["previous"]:
                raise ValueError(f"Local backup hash mismatch: {relative}.")
    attempted = {}
    try:
        for relative, row in changes.items():
            target = checked_path(root, relative)
            with bundle.open(PREFIX + relative) as source:
                replace_file(
                    target,
                    source,
                    row["sha256"],
                    row["previous"],
                    before_rename=lambda key=relative, value=row: attempted.update({key: value}),
                )
        for relative, row in records.items():
            if file_hash(checked_path(root, relative)) != row["sha256"]:
                raise ValueError(f"Installed hash mismatch: {relative}.")
        if strict:
            check_inventory(root, root, records)
    except (OSError, ValueError, zipfile.BadZipFile) as failure:
        rollback_failures = restore_files(root, evidence, attempted)
        raise RuntimeError(
            f"Install failed ({failure}). "
            f"Rollback failures: {rollback_failures}. See {evidence / 'plan.json'} before restart."
        ) from failure


def restore_files(root, evidence, changes):
    """Restore only our own changes. Leave conflicts for review before restart."""
    failures = []
    for relative, row in reversed(changes.items()):
        try:
            target = checked_path(root, relative)
            current = file_hash(target)
            if current == row["previous"]:
                continue
            if current != row["sha256"]:
                raise ValueError("Installed file changed before rollback.")
            if row["previous"] is None:
                target.unlink()
            else:
                with checked_path(evidence / "backup", relative).open("rb") as source:
                    replace_file(target, source, row["previous"], current)
            if file_hash(target) != row["previous"]:
                raise ValueError("Restored hash mismatch.")
        except OSError, ValueError:
            failures.append(relative)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("local_evidence", type=Path)
    parser.add_argument(
        "--reviewed-plan", type=Path, help="Require this dry-run JSON and no extras."
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    reviewed = None
    if args.reviewed_plan:
        reviewed = json.loads(args.reviewed_plan.read_text(encoding="utf-8-sig"))
        if not isinstance(reviewed, dict):
            parser.error("Expected a reviewed dry-run report.")
    report = deployment(
        args.manifest, args.target, args.local_evidence, apply=args.apply, reviewed=reviewed
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
