"""Explicit offline contract import/check; never fetches or executes source."""

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SOURCE = "https://github.com/bradleymauk/VestaHome.git"
PATHS = frozenset(
    {
        "spec/animation.md",
        "spec/test-vectors/animation-v1.json",
        "spec/message.schema.json",
        "spec/bit-values.json",
        "spec/formatting.md",
        "spec/special-bit.md",
        "spec/board-configuration-file.md",
        "spec/playground-editing.md",
        "spec/test-vectors/playground-editing-v1.json",
        "spec/errors.md",
        "spec/vbml.md",
        "spec/templates.md",
        "spec/test-vectors/portable-message-invalid-v1.json",
        "spec/test-vectors/local-api-layout-v1.json",
        "spec/test-vectors/playground-v1.json",
        "spec/test-vectors/composition-invalid-v1.json",
        "spec/library.md",
        "spec/home-assistant-computers.md",
        "spec/user-attribution.md",
        "spec/graphic-catalog.md",
        "spec/graphic-catalog-v1.json",
        "spec/color-pattern.md",
        "spec/test-vectors/color-pattern-v1.json",
        "spec/library-lifecycle.md",
        "spec/library-catalog-lifecycle.md",
        "spec/library-catalog-categories.md",
        "spec/test-vectors/library-catalog-categories-v1.json",
        "spec/test-vectors/library-catalog-lifecycle-v1.json",
        "spec/library-naming-v1.json",
        "spec/library-identities-v1.json",
        "spec/test-vectors/library-naming-v1.json",
        "spec/test-vectors/library-recovery-v1.json",
        "spec/test-vectors/library-categories-v1.json",
        "src/VestaHome.Wpf/Resources/Text/AppText.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Playground.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Rotations.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.LibraryActions.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Refresh.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.QuietHours.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Authors.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Settings.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.SpecialBit.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Setup.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.About.cs",
        "src/VestaHome.Wpf/Resources/Text/AppText.Diagnostics.cs",
        "src/VestaHome.Wpf/Resources/Text/AppLinks.cs",
        "src/VestaHome.Wpf/Services/Messages/PlaygroundAssetCatalog.cs",
    }
)
VALUES = ROOT / "custom_components/vestahome/domain/values.py"
NATIVE_VALUES = ROOT / "custom_components/vestahome/_native_values.py"
LIBRARY_NAMES = ROOT / "custom_components/vestahome/domain/_library_names.py"
UI_LABELS = ROOT / "custom_components/vestahome/frontend/shared-labels.js"
UI_RESOURCES = ROOT / "custom_components/vestahome/frontend/settings-resources.js"
GRAPHIC_CATALOG = ROOT / "contracts/spec/graphic-catalog-v1.json"
# Reviewed for the next authenticated AppText promotion. The current lock
# must still reproduce its exact label set until the Windows source is committed.
QUIET_HOURS_PROMOTION = (
    "QuietHoursHelp",
    "SharedQuietHoursReadOnly",
    "SharedQuietHoursReview",
    "SharedQuietHoursReviewHelp",
    "SharedQuietHoursConfirm",
    "SharedQuietHoursPending",
    "SharedQuietHoursMissing",
    "SharedQuietHoursSession",
    "SharedQuietHoursSaved",
    "SharedQuietHoursDisabled",
    "SharedQuietHoursConflict",
    "SharedQuietHoursConflictApproved",
    "SharedQuietHoursApproved",
    "SharedQuietHoursScheduleTitle",
    "SharedQuietHoursApproveSchedule",
)
LABEL_NAMES = {
    "AppText.Rotations.cs": (
        "RotationEdit",
        "RotationTab",
        "RotationDelete",
        "AllRotations",
        "Rotations",
        "NoSavedRotations",
        "NoRotationsInCategory",
        "RotationRecordEmpty",
        "RotationEmptyCreationHelp",
        "RotationRemove",
        "RotationDraftHeading",
        "RotationDraftHelp",
        "RotationSaveHeading",
        "RotationOverwriteHeading",
        "RotationName",
        "RotationNameExists",
        "RotationLimit",
        "RotationHistoryPrevious",
        "RotationHistoryNext",
        "UseInLibrary",
        "DeletedRotationsPurgeReview",
        "RotationDeleteCategory",
    ),
    "AppText.LibraryActions.cs": ("RotationMinimumBoards", "LibraryAddToRotation"),
    "AppText.Refresh.cs": ("RetryRead", "RefreshNeedsSavedDraft"),
    "AppText.QuietHours.cs": (
        "QuietHoursHeading",
        "QuietHoursEnabled",
        "QuietHoursStart",
        "QuietHoursEnd",
        "QuietHoursInvalid",
    ),
    "AppText.Authors.cs": ("UnknownAuthor",),
    "AppText.SpecialBit.cs": ("SpecialBitLabel", "SpecialBitHelp"),
    "AppText.Setup.cs": (
        "ImportConfiguration",
        "ImportConfigurationFailed",
        "ImportDuplicateName",
        "ImportDuplicateEndpoint",
        "SetupDiscoverHelp",
        "SetupAddressHelp",
        "SetupVerificationFailed",
        "SetupBoardTypeMismatch",
        "SetupExistingKeyChoice",
        "SetupEmailedToken",
        "SetupRequestToken",
        "SetupActivate",
        "SetupValidateAndSave",
        "SetupCopyKey",
        "SetupSaveKey",
        "SetupKeyBackupAvailabilityHelp",
        "SetupActivateHelp",
        "SetupKeyCopied",
        "SetupKeyCopyUnavailable",
        "SetupKeyExportFailed",
        "SetupKeyBackupWarning",
        "SetupCredentialHelp",
        "SetupApiHeading",
        "SetupLocal",
        "SetupCloud",
        "NotYetSupported",
        "SetupDetailsHeading",
        "SetupAuthenticationHeading",
        "SetupNext",
        "SetupBack",
    ),
    "AppText.cs": (
        "ApiKeyLabel",
        "Playground",
        "AlignmentLabel",
        "AlignmentScope",
        "AlignmentBoard",
        "AlignmentRow",
        "TransitionsHeading",
        "TransitionTypeLabel",
        "TransitionStepSizeLabel",
        "TransitionIntervalLabel",
        "PreviewTransition",
        "StopTransitionPreview",
        "ClearPlayground",
        "History",
        "Settings",
        "UseFlapAnimationLabel",
        "FlapAnimationSpeedLabel",
        "Boards",
        "About",
        "Diagnostics",
        "WorkspaceBoardLabel",
        "Save",
        "Cancel",
        "Close",
        "HomeAssistantApplicationName",
        "DeleteTitleCase",
        "CategoryName",
        "Category",
        "Recurrence",
        "AlignLeft",
        "AlignCenter",
        "AlignRight",
        "AlignTop",
        "AlignMiddle",
        "AlignBottom",
        "SelectionPasteOverflow",
        "InvalidClipboardBitValue",
        "UseInPlayground",
        "Solid",
        "Random",
        "PreviewTransitionTooltip",
        "TransitionStepSizeTooltip",
        "TransitionIntervalTooltip",
    ),
    "AppText.Playground.cs": (
        "AdvancedEditorHorizontal",
        "AdvancedEditorVertical",
        "AdvancedEditorUnsupported",
        "AdvancedEditorSourceTooLarge",
        "AdvancedEditorFormat",
        "AdvancedEditorFormatTooltip",
        "AdvancedEditorCompact",
        "AdvancedEditorCompactTooltip",
        "AdvancedEditorRepair",
        "AdvancedEditorRepairTooltip",
        "AdvancedEditorUndo",
        "AdvancedEditorUndoTooltip",
        "AdvancedEditorRedo",
        "AdvancedEditorRedoTooltip",
        "AdvancedEditorValidate",
        "AdvancedEditorValidateTooltip",
        "AdvancedEditorReadyToValidate",
        "AdvancedEditorEmptyVbml",
        "LibraryCategoryNameExists",
        "SavedMessagesHeading",
        "CopyLive",
        "CopyLiveHelp",
        "HistoryLoading",
        "ScheduleLoading",
        "PublishActionTooltip",
        "ScheduleActionTooltip",
        "RecurrenceTooltip",
        "PublishHeading",
        "LiveBoardHeading",
        "PublishNow",
        "PublishNowOption",
        "PublishScheduledOption",
        "OpenLibraryButton",
        "OpenManage",
        "ScheduleHeading",
        "ViewCalendars",
        "SaveBoardHeading",
        "AddLibraryCategoryHeading",
        "AddLibraryCategory",
        "LibraryCategoryAddHelp",
        "LibraryNewCategoryDropHelp",
        "SaveMessageNamePlaceholder",
        "Overwrite",
        "OverwriteRecoveryHelp",
        "DeletedHeading",
        "NoScheduledMessages",
        "NoHistoryMessages",
        "ScheduleReschedule",
        "CancelPublish",
        "KeepPublish",
        "CancelPublishConfirmationTitle",
        "CancelSinglePublishConfirmation",
        "LibraryCategoryEdit",
        "LibraryCategoriesHeading",
        "LibraryCategoryDragHelp",
        "LibraryPreviewLabel",
        "GraphicColorMode",
        "GraphicDensity",
        "GraphicRandomColorsTooltip",
        "GraphicSolidColorsTooltip",
        "ColorBlack",
        "ColorWhite",
        "GraphicDensityTooltip",
        "RestoreAllBundled",
        "RestoreSelectedDeletedItems",
        # Canonical single-row and selected-set lifecycle action caption.
        "RestoreMessage",
        "PermanentlyDeleteItem",
        "PermanentlyDeleteSelectedBoards",
        "DeleteSelectedHistoryEntries",
        "NoSavedBoards",
        "LibraryGraphicsTab",
        "LibraryTemplatesTab",
        "NoTemplatesAvailable",
        "DeleteTemplateTooltip",
        "UseTemplateTooltip",
        "ClearPlaygroundTooltip",
        "OpenLibraryTooltip",
        "ApplyGraphicTooltip",
        "DeleteGraphicTooltip",
        "LoadSavedMessageTooltip",
        "DeleteSavedMessages",
        "PreviousCarouselItem",
        "NextCarouselItem",
        "PlaygroundGuideTitle",
        "PlaygroundGuideKeyboardHeading",
        "PlaygroundGuideSelectionHeading",
        "PlaygroundGuideClipboardHeading",
        "PlaygroundGuideHistoryHeading",
        "PlaygroundGuideBitColumn",
        "PlaygroundGuideKeyColumn",
        "PlaygroundGuideKeyboardBody",
        "PlaygroundGuideClipboardBody",
        "PlaygroundGuideSelectionBody",
        "ScheduleEdit",
        "SharedScheduleTarget",
        "ScheduleDateAndTime",
        "SharedSchedulePrivate",
        "PrivateSchedulePlaceholder",
        "ConnectedScheduleBoard",
        "ConnectedScheduleRedacted",
        "OwnedLibraryPurge",
        "DeleteManageItemsConfirmationTitle",
        "GraphicColorField",
        "GraphicBirthdayCandle",
        "GraphicBirthdayCake",
        "GraphicBirthdayBalloons",
        "GraphicSportsScoreboard",
        "GraphicSportsPennant",
        "GraphicSportsFootballField",
        "GraphicMusicGuitar",
        "GraphicHolidayTree",
        "GraphicHolidayHeart",
        "GraphicHolidayFireworks",
        "GraphicHolidayUnitedStatesFlag",
        "GraphicHolidayTurkey",
        "GraphicHolidayPumpkin",
        "GraphicHolidayWitchHat",
        "GraphicHolidayBlackCat",
        "GraphicHolidayEaster",
        "GraphicHolidayValentinesDay",
        "GraphicWeatherSunny",
        "GraphicWeatherPartlyCloudy",
        "GraphicWeatherCloudy",
        "GraphicWeatherRain",
        "GraphicWeatherThunderstorm",
        "GraphicWeatherSnow",
        "GraphicWeatherWindy",
        "GraphicFoodCoffee",
        "GraphicFoodWine",
        "GraphicFoodBeer",
        "GraphicFoodMargarita",
        "GraphicFoodCheeseburger",
        "GraphicCategoryColor",
        "GraphicCategoryBirthday",
        "GraphicCategorySports",
        "GraphicCategoryMusic",
        "GraphicCategoryHolidays",
        "GraphicCategoryWeather",
        "GraphicCategoryFood",
    ),
    "AppText.Settings.cs": (
        "HomeAssistantRoomPickerNoFloor",
        "SettingsApplication",
        "SettingsDescription",
        "StartupBoard",
        "NoPhysicalVestaboards",
        "NoCategories",
    ),
    "AppText.Diagnostics.cs": ("DiagnosticsHeading", "DiagnosticsRefresh"),
    "AppText.About.cs": (
        "AboutDistributionLabel",
        "AboutDistributionDevelopment",
        "AboutVersionLabel",
        "AboutUpdateSourceLabel",
        "AboutUpdateStatusLabel",
        "AboutUpdateStatusPending",
        "AboutPrivacyLabel",
        "AboutLinkNotPublished",
        "AboutSupportLink",
        "AboutSupportHelp",
        "AboutReadmeLink",
        "AboutReleaseNotesLabel",
        "AboutOfficialWebsiteLink",
        "AboutVestaboardDisclaimer",
    ),
}


def generated_settings_resources(contents):
    """Admit only reviewed WPF links and package-owned public metadata."""
    text = contents["src/VestaHome.Wpf/Resources/Text/AppLinks.cs"].decode("utf-8")
    links = {}
    for name in (
        "VestaboardWebsiteUri",
        "VestaboardVbmlUri",
        "VestaboardCharacterCodesUri",
        "VestaboardMessageEndpointsUri",
    ):
        matches = re.findall(rf'public static Uri {name} => new\("(https://[^"\s<>]+)"\);', text)
        if len(matches) != 1 or not matches[0].startswith(
            ("https://www.vestaboard.com/", "https://docs.vestaboard.com/")
        ):
            raise ValueError("Shared link must have one reviewed HTTPS literal.")
        links[name] = matches[0]
    emails = re.findall(r'public const string SupportEmail = "([^"\s<>]+)";', text)
    if len(emails) != 1 or re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+", emails[0]) is None:
        raise ValueError("Shared support address must be one plain email literal.")
    links["SupportEmail"] = emails[0]
    manifest = json.loads(
        (ROOT / "custom_components/vestahome/manifest.json").read_text(encoding="utf-8")
    )
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[a-z0-9.+-]*)", manifest["version"]):
        raise ValueError("Invalid package version.")
    expected = "https://github.com/bradleymauk/VestaHome-Assistant"
    if manifest["documentation"] != expected or manifest["issue_tracker"] != expected + "/issues":
        raise ValueError("Package links require explicit review before changing.")
    package = {key: manifest[key] for key in ("version", "documentation", "issue_tracker")}
    return (
        "// Generated from authenticated WPF links and package metadata; do not edit manually.\n"
        + "export const SHARED_LINKS = Object.freeze("
        + json.dumps(links, indent=2)
        + ");\n"
        + "export const PACKAGE_INFO = Object.freeze("
        + json.dumps(package, indent=2)
        + ");\n"
    ).encode("utf-8")


def canonical_label_source(filename, text):
    """Map the older pinned AppText declaration to the runtime label name."""
    if filename == "AppText.Playground.cs":
        return text.replace(
            "public const string GraphicButton =", "public const string OpenLibraryButton ="
        )
    return text


def pinned_label_names(contents):
    """Keep the authenticated working pin reproducible until the next promotion."""
    data = contents["src/VestaHome.Wpf/Resources/Text/AppText.QuietHours.cs"]
    if hashlib.sha256(data).hexdigest() == (
        "5c47a0570314587f5755230a8cf868f0759afbe555b2c4a5a4e92f288ee4c353"
    ):
        return LABEL_NAMES
    return promotion_label_names()


def promotion_label_names():
    allowlist = LABEL_NAMES.copy()
    allowlist["AppText.QuietHours.cs"] += QUIET_HOURS_PROMOTION
    return allowlist


def generated_ui_labels(contents):
    """Reuse a reviewed literal-only WPF label subset; never execute C# source."""
    labels = {}
    for filename, names in pinned_label_names(contents).items():
        text = contents["src/VestaHome.Wpf/Resources/Text/" + filename].decode("utf-8")
        text = canonical_label_source(filename, text)
        for name in names:
            matches = re.findall(
                rf'public const string {name} =\s*("(?:[^"\\\r\n]|\\[nrt"\\])*");', text
            )
            if len(matches) != 1:
                raise ValueError("Shared label must have exactly one plain string literal.")
            value = json.loads(matches[0])
            if not value or any(char in value for char in '<>&"'):
                raise ValueError("Shared labels must be nonempty plain text.")
            labels[name] = value
    return (
        "// Generated from pinned WPF AppText labels; do not edit manually.\n"
        "export const UI_LABELS = Object.freeze("
        + json.dumps(labels, indent=2, ensure_ascii=True)
        + ");\n"
    ).encode("utf-8")


def load_lock():
    lock = json.loads((ROOT / "contracts/locks/contracts.lock.json").read_text(encoding="utf-8"))
    overrides = lock.get("textResourceOverrides", {})
    text_revision = lock.get("textResourceRevision")
    if (
        lock["schemaVersion"] != 1
        or lock["repository"] != SOURCE
        or not re.fullmatch(r"[a-f0-9]{40}", lock["revision"])
        or set(lock["files"]) != PATHS
        or any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in lock["files"].values())
        or not isinstance(overrides, dict)
        or (
            text_revision is not None
            and (
                not isinstance(text_revision, str)
                or not re.fullmatch(r"[a-f0-9]{40}", text_revision)
            )
        )
        or any(
            path not in PATHS
            or not path.startswith("src/VestaHome.Wpf/Resources/Text/AppText")
            or not path.endswith(".cs")
            or not isinstance(digest, str)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)
            for path, digest in overrides.items()
        )
    ):
        raise ValueError("Invalid contract lock.")
    return lock


def authenticate(contents, lock):
    if set(contents) != PATHS:
        raise ValueError("Incomplete contract baseline.")
    expected = lock["files"] | lock.get("textResourceOverrides", {})
    for path, data in contents.items():
        if hashlib.sha256(data).hexdigest() != expected[path]:
            raise ValueError("Contract hash mismatch; baseline is not updated automatically.")


def git_blob(source, revision, path):
    result = subprocess.run(
        ["git", "-C", str(source), "show", f"{revision}:{path}"],
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode:
        raise ValueError("Pinned source blob unavailable; Git output omitted.")
    return result.stdout


def refresh_ui_labels(source, revision):
    """Refresh only the AppText export snapshot from an explicitly approved commit."""
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Pass the full approved VestaHome commit SHA.")
    subprocess.run(
        ["git", "-C", str(source), "cat-file", "-e", revision + "^{commit}"],
        capture_output=True,
        timeout=15,
        check=True,
    )
    lock = load_lock()
    contents = {path: (ROOT / "contracts" / path).read_bytes() for path in PATHS}
    authenticate(contents, lock)
    previous = UI_LABELS.read_bytes()

    overrides = {}
    changed = {}
    for filename, names in promotion_label_names().items():
        path = "src/VestaHome.Wpf/Resources/Text/" + filename
        data = git_blob(source, revision, path)
        regions = re.findall(
            r"^\s*#region Pinned to HA[ \t]*\n(.*?)^\s*#endregion",
            data.decode("utf-8"),
            re.MULTILINE | re.DOTALL,
        )
        exports = re.findall(r"public const string (\w+) =", "\n".join(regions))
        if sorted(exports) != sorted(names):
            raise ValueError(f"{filename} Pinned to HA region differs from the importer allowlist.")
        overrides[path] = hashlib.sha256(data).hexdigest()
        if data != contents[path]:
            changed[path] = data
    labels = generated_ui_labels(contents | changed)
    print(
        "".join(
            difflib.unified_diff(
                previous.decode().splitlines(keepends=True),
                labels.decode().splitlines(keepends=True),
                fromfile="previous shared labels",
                tofile=f"VestaHome {revision}",
            )
        )
        or f"Shared label wording matches VestaHome {revision}.",
        flush=True,
    )
    updated = lock | {"textResourceRevision": revision, "textResourceOverrides": overrides}
    if updated == lock and not changed and labels == previous:
        return
    authenticate(contents | changed, updated)
    for path, data in changed.items():
        (ROOT / "contracts" / path).write_bytes(data)
    if labels != previous:
        UI_LABELS.write_bytes(labels)
    (ROOT / "contracts/locks/contracts.lock.json").write_bytes(
        (json.dumps(updated, indent=2) + "\n").encode()
    )


def generated_values(contents):
    schema = json.loads(contents["spec/message.schema.json"])
    properties = schema["properties"]
    names = properties["bits"]["items"]["items"]["enum"]
    if (
        len(names) != len(set(names))
        or "Blank" not in names
        or any(type(name) is not str or not name.isidentifier() for name in names)
    ):
        raise ValueError("Invalid logical vocabulary.")
    lines = [
        '"""Generated from the pinned logical schema; do not edit manually."""',
        "",
        f"VERSION = {properties['version']['const']}",
        f"ROWS = {properties['rows']['const']}",
        f"COLUMNS = {properties['columns']['const']}",
        "LOGICAL_VALUES = frozenset((",
    ]
    lines.extend(f"    {name!r}," for name in names)
    return ("\n".join(lines) + "))\n").encode("utf-8")


def import_or_check(source=None):
    lock = load_lock()
    contents = {}
    for path in sorted(PATHS):
        if source is None:
            data = (ROOT / "contracts" / path).read_bytes()
        elif path in lock.get("textResourceOverrides", {}) and lock.get("textResourceRevision"):
            data = git_blob(source, lock["textResourceRevision"], path)
        elif path in lock.get("textResourceOverrides", {}):
            # Reviewed uncommitted text is pinned by hash, independently of the
            # unchanged Git baseline. Never accept an automatic source refresh.
            candidate = (source / path).resolve()
            if not candidate.is_relative_to(source.resolve()):
                raise ValueError("Text resource source escaped the checkout.")
            try:
                data = candidate.read_bytes().replace(b"\r\n", b"\n")
            except OSError:
                raise ValueError("Reviewed text resource is unavailable.") from None
        else:
            data = git_blob(source, lock["revision"], path)
        contents[path] = data
    authenticate(contents, lock)
    values = generated_values(contents)
    native_values = generated_native_values(contents)
    library_names = generated_library_names(contents)
    ui_labels = generated_ui_labels(contents)
    ui_resources = generated_settings_resources(contents)
    catalog = contents["spec/graphic-catalog-v1.json"]
    # Import only authenticated complete logical data, never executable generators.
    from custom_components.vestahome.domain.graphic_catalog import parse_catalog

    parse_catalog(catalog.decode("utf-8"))
    if source is None:
        if (
            VALUES.read_bytes() != values
            or NATIVE_VALUES.read_bytes() != native_values
            or LIBRARY_NAMES.read_bytes() != library_names
            or UI_LABELS.read_bytes() != ui_labels
            or UI_RESOURCES.read_bytes() != ui_resources
            or GRAPHIC_CATALOG.read_bytes() != catalog
        ):
            raise ValueError("Generated logical vocabulary drifted.")
    else:
        # Validate the complete batch before changing any destination. Partial
        # filesystem writes are detected on the next check, never accepted.
        for path, data in contents.items():
            destination = ROOT / "contracts" / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        VALUES.parent.mkdir(parents=True, exist_ok=True)
        VALUES.write_bytes(values)
        NATIVE_VALUES.write_bytes(native_values)
        LIBRARY_NAMES.write_bytes(library_names)
        UI_LABELS.write_bytes(ui_labels)
        UI_RESOURCES.write_bytes(ui_resources)
    # Adoption advances independently so ordinary label/resource pins stay fixed.
    from tools.import_adoption_contracts import import_or_check as adoption_contracts

    adoption_contracts(source)
    from tools.import_transition_catalog import import_or_check as transition_catalog

    transition_catalog(source)
    from tools.import_preview_geometry import import_or_check as preview_geometry

    preview_geometry(source)


def generated_library_names(contents):
    """Freeze reviewed portable name rules, never platform locale behavior."""
    document = json.loads(contents["spec/library-naming-v1.json"])
    identities = json.loads(contents["spec/library-identities-v1.json"])
    pairs, spaces = document["ordinalUpperPairs"], document["trimCodePoints"]

    def scalar(value):
        return type(value) is int and 0 <= value <= 0x10FFFF and not 0xD800 <= value <= 0xDFFF

    if (
        document["schemaVersion"] != 1
        or document["maximumUtf16Units"] != 80
        or spaces != sorted(set(spaces))
        or any(not scalar(value) for value in spaces)
        or pairs != sorted(pairs)
        or any(len(pair) != 2 or not all(scalar(value) for value in pair) for pair in pairs)
        or len({pair[0] for pair in pairs}) != len(pairs)
        or identities
        != {"schemaVersion": 1, "savedCategoryId": "b34fa6e0-4d76-4fcb-9f82-51dad74a0001"}
    ):
        raise ValueError("Invalid Library naming baseline.")
    lines = [
        '"""Generated from pinned Library naming contracts; do not edit manually."""',
        "",
        "from types import MappingProxyType",
        "",
        "MAXIMUM_UTF16_UNITS = 80",
        f"SAVED_CATEGORY_ID = {identities['savedCategoryId']!r}",
        f"TRIM_CODE_POINTS = frozenset({tuple(spaces)!r})",
        "ORDINAL_UPPER = MappingProxyType({",
        *(f"    {source}: {target}," for source, target in pairs),
        "})",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def generated_native_values(contents):
    """Derive the private Flagship decoder, never a public/native input API."""
    document = json.loads(contents["spec/bit-values.json"])
    mapping = {}
    vbml_mapping = {}
    for value in document["values"]:
        if "Flagship" not in value.get("devices", ["Flagship"]):
            continue
        code, name = value["nativeCode"], value["name"]
        if value.get("canonicalAlias") is not None:
            if (
                name != "Heart"
                or value["canonicalAlias"] != "Degree"
                or code != 62
                or vbml_mapping.get(code) != "Degree"
                or value["localApiSupported"] is not True
            ):
                raise ValueError("Invalid physical symbol alias.")
            continue
        if type(code) is not int or code in vbml_mapping or not name.isidentifier():
            raise ValueError("Invalid private native mapping.")
        vbml_mapping[code] = name
        if value["localApiSupported"]:
            mapping[code] = name
    lines = [
        '"""Generated private Flagship protocol mappings; do not edit manually."""',
        "",
        "from types import MappingProxyType",
        "",
        "NATIVE_VALUES = MappingProxyType({",
    ]
    lines.extend(f"    {code}: {name!r}," for code, name in sorted(mapping.items()))
    lines.extend(["})", "", "VBML_VALUES = MappingProxyType({"])
    lines.extend(f"    {code}: {name!r}," for code, name in sorted(vbml_mapping.items()))
    return ("\n".join(lines) + "})\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--source", type=Path)
    parser.add_argument("--label-revision", help="Refresh AppText from this full commit SHA.")
    arguments = parser.parse_args()
    if arguments.label_revision:
        if arguments.source is None:
            parser.error("--label-revision requires --source.")
        refresh_ui_labels(arguments.source, arguments.label_revision)
        return
    import_or_check(arguments.source)
    print("Pinned contracts and generated logical vocabulary verified (offline).")


if __name__ == "__main__":
    main()
