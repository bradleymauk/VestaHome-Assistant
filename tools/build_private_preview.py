"""Package committed product files and a disconnected demo; never install or connect."""

import hashlib
import io
import json
import platform
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.presentation import review_metadata as typing_metadata  # noqa: E402

MODULES = (
    "index.js",
    "editor.js",
    "session.js",
    "styles.js",
    "shared-labels.js",
    "board-labels.js",
    "library-client.js",
    "library-names.js",
    "library-panel.js",
    "rotation-editor.js",
    "rotation-navigation.js",
    "rotation-management.js",
    "publication-controls.js",
    "transition-controls.js",
    "integer-stepper.js",
    "rotation-metadata.js",
    "rotation-components.js",
    "rotation-history.js",
    "library-policy-watch.js",
    "library-hover-preview.js",
    "library-context-menu.js",
    "library-inline-editors.js",
    "library-dialog-lifecycle.js",
    "library-navigation.js",
    "library-drag.js",
    "library-recovery.js",
    "library-category-rail.js",
    "library-selection-continuation.js",
    "library-layout.js",
    "library-icons.js",
    "dialog-chrome.js",
    "date-display.js",
    "manage-panel.js",
    "settings-panel.js",
    "publish-actions-panel.js",
    "profile-panel.js",
    "author-badge.js",
    "special-bit.js",
    "computer-panel.js",
    "connected-computers.js",
    "connected-computer-text.js",
    "gateway-management-panel.js",
    "gateway-checkpoint-panel.js",
    "presentation-settings.js",
    "board-settings-client.js",
    "board-settings-panel.js",
    "shared-board-settings-client.js",
    "shared-board-settings-panel.js",
    "shared-quiet-hours-client.js",
    "shared-quiet-hours-panel.js",
    "quiet-schedule-review.js",
    "board-native-actions.js",
    "board-setup-fields.js",
    "board-details-editor.js",
    "board-feedback.js",
    "button-families.js",
    "tab-theme.js",
    "owned-library-writer.js",
    "owned-library-ui.js",
    "connected-schedule-reader.js",
    "connected-schedule-writer.js",
    "field-validation.js",
    "text-theme.js",
    "settings-text.js",
    "board-management-text.js",
    "board-configuration-file.js",
    "category-settings-panel.js",
    "settings-information.js",
    "settings-resources.js",
    "template-client.js",
    "template-panel.js",
    "history-panel.js",
    "board-hover.js",
    "playground-guide.js",
    "guide-bit-hover.js",
    "schedule-panel.js",
    "color-pattern.js",
    "library-review.js",
)


def version_review_imports(text, revision):
    """Keep the private demo's complete module graph on one immutable source ID.

    HA may cache www scripts across HTML updates. Only the demo copies receive
    versioned relative URLs; installed integration assets remain byte-identical.
    """
    for name in MODULES:
        for quote in ("'", '"'):
            text = text.replace(f"{quote}./{name}{quote}", f"{quote}./{name}?v={revision}{quote}")
    return text


def package_bytes(sources, revision, metadata):
    """Create deterministic bytes from an explicit committed-source snapshot."""
    if re.fullmatch(r"[0-9a-f]{40}", revision) is None:
        raise ValueError("Use a complete source commit identity.")
    files = {}
    for name, data in sources.items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise ValueError("Invalid source path.")
        if name.startswith("custom_components/vestahome/"):
            if (
                path.suffix not in {".py", ".json", ".js"}
                and name != "custom_components/vestahome/services.yaml"
            ):
                raise ValueError("Unexpected runtime package content.")
            files[name] = data
    manifest_path = "custom_components/vestahome/manifest.json"
    integration_version = json.loads(files[manifest_path])["version"]
    for name in MODULES:
        source = sources["custom_components/vestahome/frontend/" + name].decode("utf-8")
        files["www/vestahome-preview/" + name] = version_review_imports(source, revision).encode(
            "utf-8"
        )
    review = sources["tests_frontend/review.html"].decode("utf-8")
    if review.count("__TYPING_METADATA__") != 1 or review.count("__PREVIEW_VERSION__") != 1:
        raise ValueError("Review template must declare metadata and version placeholders once.")
    review = version_review_imports(review, revision)
    files["www/vestahome-preview/index.html"] = (
        review.replace("__TYPING_METADATA__", json.dumps(metadata).replace("<", "\\u003c"))
        .replace("__PREVIEW_VERSION__", revision[:12])
        .encode("utf-8")
    )
    files["PRIVATE_PREVIEW.md"] = sources["docs/PRIVATE_PREVIEW.md"]
    evidence = {
        "schemaVersion": 1,
        "sourceCommit": revision,
        "integrationVersion": integration_version,
        "purpose": "private-preview-not-a-release",
        "demoUsesRealHA": False,
        "reviewUsesProductUI": True,
        "staticLibraryBackend": False,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())},
    }
    files["PRIVATE_PREVIEW.json"] = (json.dumps(evidence, indent=2) + "\n").encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return output.getvalue()


def git_output(*arguments):
    return subprocess.run(
        ["git", "-C", str(ROOT), *arguments],
        check=True,
        capture_output=True,
        timeout=30,
    ).stdout


def main():
    if platform.python_version() != (ROOT / ".python-version").read_text().strip():
        raise ValueError("Use the repository-pinned Python to build this preview.")
    if git_output("status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("Commit reviewed tracked changes before building a known preview.")
    revision = git_output("rev-parse", "HEAD").decode().strip()
    source_archive = git_output(
        "archive",
        "--format=zip",
        revision,
        "custom_components/vestahome",
        "tests_frontend/review.html",
        "docs/PRIVATE_PREVIEW.md",
    )
    with zipfile.ZipFile(io.BytesIO(source_archive)) as archive:
        sources = {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
            if not entry.is_dir()
        }
    payload = package_bytes(sources, revision, typing_metadata())
    directory = ROOT / "artifacts/private-preview" / revision[:12]
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "VestaHome-Assistant-private-preview.zip"
    # Refuse overwrite: an existing artifact may already have been shared/reviewed.
    with destination.open("xb") as output:
        output.write(payload)
    print(destination)
    print("SHA256 " + hashlib.sha256(payload).hexdigest())
    print("Prepared only; no HA/device access, installation, upload or publication.")


if __name__ == "__main__":
    main()
