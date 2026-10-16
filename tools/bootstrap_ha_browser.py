"""Explicit hash-pinned Linux browser bootstrap; never starts HA or a browser."""

import hashlib
import json
import os
import platform
import stat
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.bootstrap_ha_frontend import install_supplement  # noqa: E402
from tools.review_ha_lock import read_pins  # noqa: E402


def check_browser_review():
    report = json.loads((ROOT / "docs/ha-browser-dependencies.json").read_text(encoding="utf-8"))
    pins = read_pins((ROOT / "requirements-ha-browser.lock").read_text(encoding="utf-8"))
    expected = {
        p["name"]: {"version": p["version"], "hashes": {p["sha256"]}} for p in report["packages"]
    }
    base = read_pins((ROOT / "requirements-ha-linux.lock").read_text(encoding="utf-8"))
    browser = report["browser"]
    if (
        report["schemaVersion"] != 1
        or set(expected) != {"playwright", "pyee"}
        or pins != expected
        or any(p["vulnerabilities"] for p in report["packages"])
        or any(
            base[name]["version"] != version for name, version in report["sharedBasePins"].items()
        )
        or browser["url"]
        != f"https://cdn.playwright.dev/builds/cft/{browser['version']}/linux64/chrome-headless-shell-linux64.zip"
        or browser["executable"] != "chrome-headless-shell-linux64/chrome-headless-shell"
        or browser["size"] > 200_000_000
    ):
        raise ValueError("Re-review browser pins, graph and archive before installation.")
    return report


def safe_member(name, mode):
    path = Path(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or not name.startswith("chrome-headless-shell-linux64/")
        or stat.S_ISLNK(mode)
    ):
        raise ValueError("Unsafe browser archive member.")


def main():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Browser installation is disposable Linux x64 only.")
    report = check_browser_review()
    destination = ROOT / "artifacts/browser-bin"
    if destination.exists():
        raise ValueError(
            "Use a fresh browser directory; never overwrite an existing profile/install."
        )
    install_supplement("requirements-ha-browser.lock")
    browser = report["browser"]
    with tempfile.TemporaryFile() as archive:
        digest, size = hashlib.sha256(), 0
        with urlopen(browser["url"], timeout=60) as response:
            if response.url != browser["finalUrl"]:
                raise ValueError("Browser download redirect changed; re-review provenance.")
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > browser["size"]:
                    raise ValueError("Browser archive exceeds reviewed size.")
                digest.update(chunk)
                archive.write(chunk)
        if size != browser["size"] or digest.hexdigest() != browser["sha256"]:
            raise ValueError("Browser archive hash/size mismatch; nothing may execute.")
        archive.seek(0)
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                safe_member(member.filename, member.external_attr >> 16)
            destination.mkdir()
            bundle.extractall(destination)
            for member in bundle.infolist():
                if not member.is_dir():
                    os.chmod(
                        destination / member.filename, (member.external_attr >> 16) & 0o755 or 0o644
                    )
    executable = destination / browser["executable"]
    if not executable.is_file() or not (destination / browser["licenseFile"]).is_file():
        raise ValueError("Browser executable/license missing.")
    os.chmod(executable, 0o755)
    print("Hash-reviewed browser prepared; no browser/HA started and no Windows installation.")


if __name__ == "__main__":
    main()
