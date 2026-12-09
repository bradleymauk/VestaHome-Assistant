"""Explicit hash-pinned Linux browser bootstrap; never starts HA or a browser."""

import hashlib
import json
import os
import platform
import re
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

BROWSER_ROOTS = {"chromium": "chrome-headless-shell-linux64/", "firefox": "firefox/"}


def browser_entries(report):
    return [report["browser"], *report.get("additionalBrowsers", [])]


def validate_browser_entries(report):
    entries = browser_entries(report)
    if len(entries) != 2 or {entry["engine"] for entry in entries} != set(BROWSER_ROOTS):
        raise ValueError("Review exactly one Chromium and one Firefox archive.")
    for browser in entries:
        root = BROWSER_ROOTS[browser["engine"]]
        expected_url = (
            f"https://cdn.playwright.dev/builds/cft/{browser['version']}/linux64/chrome-headless-shell-linux64.zip"
            if browser["engine"] == "chromium"
            else f"https://cdn.playwright.dev/dbazure/download/playwright/builds/firefox/{browser['revision']}/firefox-ubuntu-24.04.zip"
        )
        executable = root + (
            "chrome-headless-shell" if browser["engine"] == "chromium" else "firefox"
        )
        final_url = (
            f"https://storage.googleapis.com/chrome-for-testing-public/{browser['version']}/linux64/chrome-headless-shell-linux64.zip"
            if browser["engine"] == "chromium"
            else f"https://playwright.download.prss.microsoft.com/dbazure/download/playwright/builds/firefox/{browser['revision']}/firefox-ubuntu-24.04.zip"
        )
        if (
            browser["url"] != expected_url
            or browser["finalUrl"] != final_url
            or browser["executable"] != executable
            or type(browser["size"]) is not int
            or not 0 < browser["size"] <= 200_000_000
            or re.fullmatch(r"[0-9a-f]{64}", browser["sha256"]) is None
        ):
            raise ValueError("Re-review browser provenance, executable, size and digest.")
        safe_member(browser["licenseFile"], 0, root)


def validate_archive_members(members, root):
    if len(members) > 2048 or sum(item.file_size for item in members) > 1_000_000_000:
        raise ValueError("Browser archive expands beyond review budgets.")
    seen = set()
    for member in members:
        safe_member(member.filename, member.external_attr >> 16, root)
        if member.filename in seen:
            raise ValueError("Browser archive contains duplicate paths.")
        seen.add(member.filename)


def check_browser_review():
    report = json.loads((ROOT / "docs/ha-browser-dependencies.json").read_text(encoding="utf-8"))
    pins = read_pins(
        (ROOT / "requirements/requirements-ha-browser.lock").read_text(encoding="utf-8")
    )
    expected = {
        p["name"]: {"version": p["version"], "hashes": {p["sha256"]}} for p in report["packages"]
    }
    base = read_pins((ROOT / "requirements/requirements-ha-linux.lock").read_text(encoding="utf-8"))
    if (
        report["schemaVersion"] != 1
        or set(expected) != {"playwright", "pyee"}
        or pins != expected
        or any(p["vulnerabilities"] for p in report["packages"])
        or any(
            base[name]["version"] != version for name, version in report["sharedBasePins"].items()
        )
    ):
        raise ValueError("Re-review browser pins, graph and archive before installation.")
    validate_browser_entries(report)
    return report


def safe_member(name, mode, root="chrome-headless-shell-linux64/"):
    path = Path(name)
    if (
        root not in BROWSER_ROOTS.values()
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or not name.startswith(root)
        or stat.S_ISLNK(mode)
    ):
        raise ValueError("Unsafe browser archive member.")


def prepare_browser(browser, destination):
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
            validate_archive_members(bundle.infolist(), BROWSER_ROOTS[browser["engine"]])
            destination.mkdir(exist_ok=True)
            bundle.extractall(destination)
            for member in bundle.infolist():
                if not member.is_dir():
                    os.chmod(
                        destination / member.filename, (member.external_attr >> 16) & 0o755 or 0o644
                    )
    executable = destination / browser["executable"]
    if not executable.is_file() or not (destination / browser["licenseFile"]).is_file():
        raise ValueError("Browser executable/license missing.")
    if "licenseEntry" in browser:
        with zipfile.ZipFile(destination / browser["licenseFile"]) as notices:
            if browser["licenseEntry"] not in notices.namelist():
                raise ValueError("Reviewed embedded browser notices missing.")
    os.chmod(executable, 0o755)


def main():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Browser installation is disposable Linux x64 only.")
    report = check_browser_review()
    destination = ROOT / "artifacts/browser-bin"
    if destination.exists():
        raise ValueError(
            "Use a fresh browser directory; never overwrite an existing profile/install."
        )
    install_supplement("requirements/requirements-ha-browser.lock")
    for browser in browser_entries(report):
        prepare_browser(browser, destination)
    print("Hash-reviewed browser prepared; no browser/HA started and no Windows installation.")


if __name__ == "__main__":
    main()
