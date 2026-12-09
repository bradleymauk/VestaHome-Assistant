"""Run the pinned Pyright strict domain check without npm or network during validation."""

import argparse
import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from base64 import b64decode
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PYRIGHT = "1.1.408"
ARCHIVE = f"pyright-{PYRIGHT}.tgz"
URL = f"https://registry.npmjs.org/pyright/-/{ARCHIVE}"
INTEGRITY = b64decode(
    "N61pxaLLCsPcUuPPHMNIrGoZgGBgrbjBX5UqkaT5UV8NVZdL7ExsO6N3ectv1DzAUsLOzdlyqoYtX76u8eF4YA=="
)
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024


def verify(data: bytes) -> None:
    if len(data) > MAX_ARCHIVE_BYTES or not hmac.compare_digest(
        hashlib.sha512(data).digest(), INTEGRITY
    ):
        raise ValueError("Pyright archive does not match its reviewed integrity pin.")


def bootstrap(archive: Path) -> None:
    with urlopen(URL, timeout=30) as response:
        data = response.read(MAX_ARCHIVE_BYTES + 1)
    verify(data)
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=archive.parent, delete_on_close=False) as staged:
        staged.write(data)
        staged.close()
        Path(staged.name).replace(archive)


def scratch_root() -> str:
    directory = tempfile.gettempdir()
    if os.name != "nt" or directory.startswith(("\\\\?\\", "\\\\.\\")):
        return directory
    # The stock archive includes deeply nested typeshed paths.
    if directory.startswith("\\\\"):
        return "\\\\?\\UNC\\" + directory[2:]
    return "\\\\?\\" + directory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--bootstrap", action="store_true", help="Fetch the exact reviewed archive."
    )
    args = parser.parse_args()
    if ".".join(map(str, sys.version_info[:3])) != (ROOT / ".python-version").read_text().strip():
        raise ValueError("Use the exact Python release in .python-version.")
    version = (ROOT / ".node-version").read_text().strip()
    bundled = ROOT / "artifacts/tooling" / f"node-v{version}-win-x64" / "node.exe"
    node = str(bundled) if bundled.is_file() else shutil.which("node")
    if node is None:
        raise ValueError("Use the exact Node release in .node-version.")
    installed = subprocess.check_output([node, "--version"], text=True, timeout=10).strip()
    if installed != f"v{version}":
        raise ValueError("Node version does not match .node-version.")
    sources = json.loads((ROOT / "pyrightconfig.json").read_text(encoding="utf-8"))["include"]
    if not sources or not all((ROOT / source).is_file() for source in sources):
        raise ValueError("Strict typing scope contains no sources or includes missing files.")
    archive = ROOT / "artifacts/tooling" / f"pyright-{PYRIGHT}" / ARCHIVE
    if args.bootstrap:
        bootstrap(archive)
    if not archive.is_file():
        parser.error("The pinned archive is missing. Bootstrap it once with --bootstrap.")
    with archive.open("rb") as source:
        data = source.read(MAX_ARCHIVE_BYTES + 1)
    verify(data)
    with tempfile.TemporaryDirectory(prefix="vestahome-types-", dir=scratch_root()) as temporary:
        staged_archive = Path(temporary) / ARCHIVE
        staged_archive.write_bytes(data)
        with tarfile.open(staged_archive) as package:
            package.extractall(temporary, filter="data")
        entrypoint = Path(tempfile.gettempdir()) / Path(temporary).name / "package/index.js"
        return subprocess.run(
            [
                node,
                str(entrypoint),
                "--project",
                "pyrightconfig.json",
                "--pythonpath",
                sys.executable,
                "--warnings",
            ],
            cwd=ROOT,
            check=False,
            timeout=60,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
