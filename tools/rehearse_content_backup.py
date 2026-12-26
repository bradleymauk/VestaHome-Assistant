"""Review a NON-INSTALLABLE working-tree snapshot and rehearse offline maintenance."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = (
    "import sys; sys.path.insert(0,sys.argv.pop(1)); "
    "sys.addaudithook(lambda event,args: (_ for _ in ()).throw(PermissionError('No sockets')) "
    "if event.startswith('socket.') else None); "
    "from custom_components.vestahome.content_admin import main; raise SystemExit(main())"
)


def rehearse():
    """Copy only package code/data, operate on temporary synthetic stores, discard."""
    if platform.python_version() != (ROOT / ".python-version").read_text().strip():
        raise ValueError("Use the repository-pinned Python.")
    source = ROOT / "custom_components/vestahome"
    inventory = {}
    with TemporaryDirectory(prefix="vestahome-content-rehearsal-") as temporary:
        root = Path(temporary)
        package = root / "package"
        for path in sorted(source.rglob("*")):
            if "__pycache__" in path.parts or not path.is_file():
                continue
            if path.is_symlink() or (
                path.suffix not in (".py", ".js", ".json")
                and path.relative_to(source).as_posix()
                not in (
                    "UNICODE-LICENSE.txt",
                    "services.yaml",
                    "brand/icon.png",
                    "frontend/icon.png",
                )
            ):
                raise ValueError("Unexpected product snapshot input.")
            relative = path.relative_to(ROOT)
            target = package / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            inventory[relative.as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(root), TMP=str(root), TMPDIR=str(root))

        def run(arguments, *, failure=False):
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-W", "error", *arguments],
                cwd=package,
                env=environment,
                capture_output=True,
                timeout=60,
            )
            if result.returncode != (2 if failure else 0) or result.stderr:
                # Do not echo child output: even unexpected traceback content is private.
                raise ValueError("Isolated content rehearsal child failed.")
            response = json.loads(result.stdout)
            if response["ok"] is failure:
                raise ValueError("Isolated content rehearsal outcome mismatch.")
            return response

        flags = ["--host-stopped", "--clients-closed"]
        original, bundle = root / "original", root / "bundle"
        fixture = str(ROOT / "tools/content_rehearsal_fixture.py")
        results = [run([fixture, str(package), str(original), "create"])]

        def admin(*arguments, failure=False):
            return run(["-c", BOOTSTRAP, str(package), *arguments], failure=failure)

        results.append(
            admin("backup", "--directory", str(original), "--destination", str(bundle), *flags)
        )
        results.append(admin("validate", "--bundle", str(bundle)))
        # Advance each original content scope and verify that the bundle stays unchanged.
        results.append(run([fixture, str(package), str(original), "mutate"]))
        results.append(run([fixture, str(package), str(bundle), "verify"]))
        results.append(run([fixture, str(package), str(original), "verify-original"]))
        results.append(admin("validate", "--bundle", str(bundle)))
        for relative, digest in inventory.items():
            if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != digest:
                raise ValueError("Product source changed during rehearsal.")
    identity = hashlib.sha256(
        json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "schemaVersion": 1,
        "purpose": "working-tree-rehearsal-not-installable",
        "sourceSnapshotSha256": identity,
        "sourceFiles": inventory,
        "python": platform.python_version(),
        "checks": results,
        "liveHA": False,
        "physicalBoard": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.output.is_absolute() or not args.output.parent.is_dir():
        raise ValueError("Use a new report file in an existing absolute directory.")
    report = rehearse()
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print("Isolated working-tree rehearsal passed; no installable package or live changes.")


if __name__ == "__main__":
    main()
