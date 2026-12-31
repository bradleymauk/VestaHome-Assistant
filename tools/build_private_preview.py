"""Package explicit product snapshots and a disconnected demo; never install or connect."""

import argparse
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
from tools.validate import PUBLIC_BINARY_ASSETS  # noqa: E402 - Shared reviewed asset bytes.

MODULES = (
    "index.js",
    "board-view.js",
    "dashboard-card.js",
    "action-icons.js",
    "workspace-link.js",
    "external-link.js",
    "library-saved-drag.js",
    "dashboard-handoff.js",
    "workspace-error.js",
    "workflow-timing.js",
    "reconnect-draft.js",
    "workspace-startup-recovery.js",
    "note-playground.js",
    "note-board-settings.js",
    "editor.js",
    "transition-catalog.js",
    "session.js",
    "board-publication.js",
    "styles.js",
    "shared-labels.js",
    "board-editor-colors.js",
    "board-editor-input.js",
    "board-labels.js",
    "catalog-display-text.js",
    "board-renderer.js",
    "board-finish-styles.js",
    "preview-geometry.js",
    "preview-geometry-profile.js",
    "carousel-hold.js",
    "library-client.js",
    "library-timing.js",
    "live-board-favorite.js",
    "library-move-benchmark.js",
    "library-move-batch.js",
    "library-move-projection.js",
    "library-names.js",
    "category-name-feedback.js",
    "library-panel.js",
    "library-board-presentation.js",
    "library-board-rows.js",
    "recovery-refresh.js",
    "advanced-panel.js",
    "advanced-source.js",
    "official-vbml-sources.js",
    "source-editor.js",
    "bundled-source-identities.js",
    "rotation-commands.js",
    "rotation-editor.js",
    "rotation-publication-receipt.js",
    "rotation-receipt.js",
    "rotation-lifecycle.js",
    "rotation-blank-source.js",
    "rotation-navigation.js",
    "library-record-rotations.js",
    "library-record-rotation-reader.js",
    "saved-delete-delta.js",
    "rotation-draft-review.js",
    "rotation-draft-refresh.js",
    "rotation-browser.js",
    "rotation-browser-menu.js",
    "carousel-mutations.js",
    "category-delta.js",
    "rotation-preview-reader.js",
    "rotation-categories.js",
    "record-row.js",
    "record-identity.js",
    "publication-controls.js",
    "transition-controls.js",
    "integer-stepper.js",
    "rotation-metadata.js",
    "rotation-components.js",
    "rotation-definition.js",
    "mixed-history.js",
    "rotation-history-transfer.js",
    "library-policy-watch.js",
    "library-hover-preview.js",
    "library-context-menu.js",
    "library-inline-editors.js",
    "library-dialog-lifecycle.js",
    "library-navigation.js",
    "library-list-keyboard.js",
    "library-continuous-boards.js",
    "library-drag.js",
    "library-recovery.js",
    "library-category-rail.js",
    "library-selection-continuation.js",
    "library-surface-actions.js",
    "library-record-selection-reads.js",
    "library-bulk-actions.js",
    "library-bulk-diagnostic.js",
    "library-layout.js",
    "library-icons.js",
    "expander.js",
    "dialog-chrome.js",
    "date-display.js",
    "manage-panel.js",
    "settings-panel.js",
    "publish-actions-panel.js",
    "publish-action-cards.js",
    "publish-action-picker.js",
    "profile-panel.js",
    "author-badge.js",
    "special-bit.js",
    "computer-panel.js",
    "connected-computers.js",
    "computer-picker.js",
    "role-guide-data.js",
    "connected-computer-text.js",
    "gateway-management-panel.js",
    "gateway-checkpoint-panel.js",
    "presentation-settings.js",
    "board-settings-client.js",
    "board-settings-panel.js",
    "shared-board-settings-client.js",
    "shared-settings-transport.js",
    "native-board-metadata-sync.js",
    "native-room-refresh.js",
    "shared-quiet-hours-client.js",
    "shared-quiet-hours-panel.js",
    "quiet-time-picker.js",
    "library-startup-read.js",
    "quiet-schedule-review.js",
    "board-native-actions.js",
    "board-setup-fields.js",
    "board-details-editor.js",
    "area-picker.js",
    "board-identity.js",
    "brand-mark.js",
    "themed-tooltip.js",
    "script-picker-details.js",
    "home-assistant-settings.js",
    "home-assistant-settings-text.js",
    "automation-discovery.js",
    "board-feedback.js",
    "button-families.js",
    "tab-theme.js",
    "original-checkpoint.js",
    "sha256.js",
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
    "application-category-settings.js",
    "rotation-category-settings.js",
    "rotation-category-order.js",
    "rotation-category-creation.js",
    "rotation-composer-layout.js",
    "rotation-target-preview.js",
    "rotation-category-sorting.js",
    "category-order-gesture.js",
    "category-delete-review.js",
    "settings-information.js",
    "settings-resources.js",
    "template-client.js",
    "operation-uuid.js",
    "template-panel.js",
    "history-panel.js",
    "quiet-observation.js",
    "refresh-subscription.js",
    "board-hover.js",
    "playground-guide.js",
    "guide-bit-hover.js",
    "schedule-calendar.js",
    "schedule-panel.js",
    "record-navigation.js",
    "record-read-scope.js",
    "color-pattern.js",
    "library-review.js",
)


def review_module_path(name):
    """Resolve a review module to its source checkout path."""
    if name == "library-review.js":
        return "tests/frontend/library-review.js"
    return "custom_components/vestahome/frontend/" + name


def version_review_imports(text, revision):
    """Keep the private demo's complete module graph on one immutable source ID.

    HA may cache www scripts across HTML updates. Only the demo copies receive
    versioned relative URLs; installed integration assets remain byte-identical.
    """
    for name in MODULES:
        for quote in ("'", '"'):
            text = text.replace(f"{quote}./{name}{quote}", f"{quote}./{name}?v={revision}{quote}")
    return text


def snapshot_identity(sources):
    """Identify captured product/review bytes without pretending they are a commit."""
    digest = hashlib.sha256()
    for name, data in sorted(sources.items()):
        if not name.startswith("custom_components/vestahome/") and name not in (
            "tests/frontend/workspace-review.html",
            "tests/frontend/library-review.js",
            "docs/PRIVATE_PREVIEW.md",
        ):
            continue
        encoded = name.encode("utf-8")
        digest.update(len(encoded).to_bytes(4, "big"))
        digest.update(encoded)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()[:40]


def working_tree_sources(root):
    """Capture only product/review inputs; no app data, credentials or build output."""
    directory = root / "custom_components/vestahome"
    paths = [
        path for path in directory.rglob("*") if "__pycache__" not in path.parts and path.is_file()
    ]
    paths += [
        root / "tests/frontend/workspace-review.html",
        root / "tests/frontend/library-review.js",
        root / "docs/PRIVATE_PREVIEW.md",
    ]
    sources = {}
    for path in sorted(paths):
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Review sources must remain inside the checkout.")
        sources[path.relative_to(root).as_posix()] = path.read_bytes()
    return sources


def package_bytes(
    sources, revision, metadata, *, working_tree=False, base_revision=None, label_revision=None
):
    """Create deterministic committed preview or explicitly labelled working-tree review bytes."""
    if re.fullmatch(r"[0-9a-f]{40}", revision) is None:
        raise ValueError("Use a complete source commit identity.")
    if working_tree and (
        type(base_revision) is not str
        or re.fullmatch(r"[0-9a-f]{40}", base_revision) is None
        or revision != snapshot_identity(sources)
    ):
        raise ValueError("Working-tree review requires its actual snapshot and base identity.")
    files = {}
    for name, data in sources.items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise ValueError("Invalid source path.")
        if name.startswith("custom_components/vestahome/"):
            if name in PUBLIC_BINARY_ASSETS:
                if hashlib.sha256(data).hexdigest() != PUBLIC_BINARY_ASSETS[name]:
                    raise ValueError("Public asset differs from reviewed bytes.")
                files[name] = data
                continue
            if (
                path.suffix not in {".py", ".json", ".js"}
                and name != "custom_components/vestahome/services.yaml"
                and name != "custom_components/vestahome/UNICODE-LICENSE.txt"
            ):
                raise ValueError("Unexpected runtime package content.")
            files[name] = data
    manifest_path = "custom_components/vestahome/manifest.json"
    integration_version = json.loads(files[manifest_path])["version"]
    for name in MODULES:
        path = review_module_path(name)
        source = sources[path].decode("utf-8")
        files["www/vestahome-preview/" + name] = version_review_imports(source, revision).encode(
            "utf-8"
        )
    icon = "custom_components/vestahome/frontend/icon.png"
    if icon in files:
        files["www/vestahome-preview/icon.png"] = files[icon]
    review = sources["tests/frontend/workspace-review.html"].decode("utf-8")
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
    if working_tree:
        evidence.update(
            sourceCommit=None,
            baseCommit=base_revision,
            sourceSnapshot=revision,
            workingTree=True,
            purpose="working-tree-review-candidate-not-a-release",
            installAcceptance=False,
        )
    if label_revision:
        evidence["appTextSourceCommit"] = label_revision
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help="Build a labelled offline review candidate; never a committed/release artifact.",
    )
    parser.add_argument("--vestahome-source", type=Path)
    parser.add_argument("--label-revision", help="Approved full VestaHome commit SHA for AppText.")
    arguments = parser.parse_args(argv)
    if platform.python_version() != (ROOT / ".python-version").read_text().strip():
        raise ValueError("Use the repository-pinned Python to build this preview.")
    if arguments.vestahome_source is not None or arguments.label_revision is not None:
        if not (arguments.working_tree and arguments.vestahome_source and arguments.label_revision):
            parser.error(
                "Label refresh requires --working-tree, --vestahome-source and --label-revision."
            )
        from tools.import_contracts import refresh_ui_labels

        refresh_ui_labels(arguments.vestahome_source, arguments.label_revision)
        for script in ("validate.py", "validate_frontend.py"):
            subprocess.run(
                [sys.executable, "-B", "-W", "error", str(ROOT / "tools" / script)],
                cwd=ROOT,
                check=True,
            )
    if (
        not arguments.working_tree
        and git_output("status", "--porcelain", "--untracked-files=no").strip()
    ):
        raise ValueError("Commit reviewed tracked changes before building a known preview.")
    revision = git_output("rev-parse", "HEAD").decode().strip()
    if arguments.working_tree:
        sources = working_tree_sources(ROOT)
        snapshot = snapshot_identity(sources)
        payload = package_bytes(
            sources,
            snapshot,
            typing_metadata(),
            working_tree=True,
            base_revision=revision,
            label_revision=arguments.label_revision,
        )
        if sources != working_tree_sources(ROOT):
            raise ValueError("Source changed while preparing the candidate.")
        write_package(payload, snapshot, "VestaHome-Assistant-working-tree-review.zip")
        return
    source_archive = git_output(
        "archive",
        "--format=zip",
        revision,
        "custom_components/vestahome",
        "tests/frontend/workspace-review.html",
        "tests/frontend/library-review.js",
        "docs/PRIVATE_PREVIEW.md",
    )
    with zipfile.ZipFile(io.BytesIO(source_archive)) as archive:
        sources = {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
            if not entry.is_dir()
        }
    payload = package_bytes(sources, revision, typing_metadata())
    write_package(payload, revision, "VestaHome-Assistant-private-preview.zip")


def write_package(payload, revision, name):
    directory = ROOT / "artifacts/private-preview" / revision[:12]
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / name
    # Refuse overwrite: an existing artifact may already have been shared/reviewed.
    with destination.open("xb") as output:
        output.write(payload)
    print(destination)
    print("SHA256 " + hashlib.sha256(payload).hexdigest())
    print("Prepared only; no HA/device access, installation, upload or publication.")


if __name__ == "__main__":
    main()
