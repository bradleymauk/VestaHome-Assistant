"""Offline provenance and drift controls using synthetic data."""

import hashlib
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import import_contracts


class ContractDeliveryTests(unittest.TestCase):
    def test_pinned_text_regions_match_the_explicit_import_allowlist(self):
        for filename, names in import_contracts.LABEL_NAMES.items():
            path = import_contracts.ROOT / "contracts/src/VestaHome.Wpf/Resources/Text" / filename
            regions = re.findall(
                r"^\s*#region Pinned to HA[ \t]*\n(.*?)^\s*#endregion",
                path.read_text(encoding="utf-8"),
                re.MULTILINE | re.DOTALL,
            )
            exports = re.findall(r"public const string (\w+) =", "\n".join(regions))
            with self.subTest(filename=filename):
                self.assertCountEqual(exports, names)

    def test_text_overrides_are_bounded_to_reviewed_text_sources_and_valid_hashes(self):
        original = import_contracts.load_lock()
        for overrides in (
            None,
            [],
            {"spec/message.schema.json": "a" * 64},
            {"../outside/AppText.cs": "a" * 64},
            {"src/VestaHome.Wpf/Resources/Text/AppText.cs": "invalid"},
            {"src/VestaHome.Wpf/Resources/Text/AppText.cs": 1},
        ):
            with self.subTest(overrides=overrides):
                document = json.dumps(
                    original
                    | {"textResourceOverrides": overrides, "textResourceRevision": "a" * 40}
                )
                with patch.object(Path, "read_text", return_value=document):
                    with self.assertRaises(ValueError):
                        import_contracts.load_lock()

    def test_reviewed_text_hash_does_not_repin_the_git_or_protocol_baseline(self):
        lock = import_contracts.load_lock()
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        path = "src/VestaHome.Wpf/Resources/Text/AppText.Settings.cs"
        changed = contents[path] + b"\n"
        reviewed = lock | {
            "textResourceOverrides": lock.get("textResourceOverrides", {})
            | {path: hashlib.sha256(changed).hexdigest()}
        }
        # Exercise the missing-revision case even after the first label refresh.
        reviewed.pop("textResourceRevision", None)
        with patch.object(Path, "read_text", return_value=json.dumps(reviewed)):
            with self.assertRaises(ValueError):
                import_contracts.load_lock()
        reviewed["textResourceRevision"] = "a" * 40
        with patch.object(Path, "read_text", return_value=json.dumps(reviewed)):
            self.assertEqual(import_contracts.load_lock(), reviewed)
        import_contracts.authenticate(contents | {path: changed}, reviewed)
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents | {path: changed + b" "}, reviewed)
        self.assertEqual(lock["revision"], reviewed["revision"])
        self.assertEqual(lock["files"], reviewed["files"])

    def test_settings_links_and_package_metadata_are_authenticated_bounded_and_exact(self):
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        generated = import_contracts.generated_settings_resources(contents)
        self.assertEqual(generated, import_contracts.UI_RESOURCES.read_bytes())
        self.assertIn(b"https://www.vestaboard.com/", generated)
        self.assertNotIn(b"OpenAiApiKeysUri", generated)
        path = "src/VestaHome.Wpf/Resources/Text/AppLinks.cs"
        for replacement in (
            b"https://example.invalid/",
            b'"prefix" + "https://www.vestaboard.com/',
        ):
            changed = contents[path].replace(b"https://www.vestaboard.com/", replacement)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                import_contracts.generated_settings_resources(contents | {path: changed})
        manifest = json.loads(
            (import_contracts.ROOT / "custom_components/vestahome/manifest.json").read_text()
        )
        for mutation in ({"version": "<script>"}, {"documentation": "https://example.invalid/"}):
            with patch.object(Path, "read_text", return_value=json.dumps(manifest | mutation)):
                with self.assertRaises(ValueError):
                    import_contracts.generated_settings_resources(contents)

    def test_shared_labels_preserve_case_and_reject_missing_duplicate_or_html(self):
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        generated = import_contracts.generated_ui_labels(contents)
        self.assertEqual(generated, import_contracts.UI_LABELS.read_bytes())
        self.assertIn(b'"Playground": "Playground"', generated)
        self.assertIn(b'"NoHistoryMessages": "no board publishes yet"', generated)
        self.assertIn(b'"PublishNow": "Publish"', generated)
        self.assertIn(b'"PublishNowOption": "now"', generated)
        self.assertIn(b'"PublishScheduledOption": "schedule"', generated)
        self.assertIn(b'"DeleteTitleCase": "delete"', generated)
        self.assertIn(b'"LibraryCategoryEdit": "edit"', generated)
        self.assertIn(b'"LibraryPreviewLabel": "preview"', generated)
        path = "src/VestaHome.Wpf/Resources/Text/AppText.Playground.cs"
        original = contents[path]
        for replacement in (
            b"",
            b'"<b>Publish</b>"',
            b'"Publish"; public const string PublishNow = "Publish"',
        ):
            changed = original.replace(b'"Publish";', replacement + b";", 1)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                import_contracts.generated_ui_labels(contents | {path: changed})

    def test_checked_in_baseline_and_generated_values_match(self):
        import_contracts.import_or_check()

    def test_each_admitted_label_rejects_nonliteral_or_ambiguous_source(self):
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        for filename, names in import_contracts.LABEL_NAMES.items():
            path = "src/VestaHome.Wpf/Resources/Text/" + filename
            for name in names:
                declaration = f"public const string {name} =".encode()
                self.assertIn(declaration, contents[path])
                for replacement in (
                    b"private const string Ignored =",
                    declaration + b' "prefix" +',
                ):
                    changed = contents[path].replace(declaration, replacement, 1)
                    with self.subTest(name=name, replacement=replacement):
                        with self.assertRaises(ValueError):
                            import_contracts.generated_ui_labels(contents | {path: changed})

    def test_changed_and_missing_contract_bytes_fail_closed(self):
        lock = import_contracts.load_lock()
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        first = sorted(contents)[0]
        contents[first] += b" "
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents, lock)
        del contents[first]
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents, lock)

    def test_invalid_revision_hash_source_and_path_fail_closed(self):
        original = import_contracts.load_lock()
        for mutation in (
            {"revision": "main"},
            {"repository": "https://example.invalid/repo"},
            {"schemaVersion": 2},
            {"files": {"../outside": "a" * 64}},
            {"files": dict.fromkeys(import_contracts.PATHS, "invalid")},
        ):
            with patch.object(Path, "read_text", return_value=json.dumps(original | mutation)):
                with self.assertRaises(ValueError):
                    import_contracts.load_lock()

    def test_failed_authentication_never_writes(self):
        result = type("Result", (), {"returncode": 0, "stdout": b"synthetic wrong source"})()
        with patch.object(import_contracts.subprocess, "run", return_value=result):
            with patch.object(Path, "write_bytes") as write:
                with self.assertRaises(ValueError):
                    import_contracts.import_or_check(Path("synthetic"))
                write.assert_not_called()

    def test_generation_is_deterministic_and_contains_no_native_mapping(self):
        contents = {
            "spec/message.schema.json": (
                import_contracts.ROOT / "contracts/spec/message.schema.json"
            ).read_bytes()
        }
        generated = import_contracts.generated_values(contents)
        self.assertEqual(generated, import_contracts.generated_values(contents))
        self.assertNotIn(b"nativeCode", generated)
        self.assertEqual(generated, import_contracts.VALUES.read_bytes())

    def test_settings_source_is_authenticated_but_only_reviewed_literal_names_are_generated(self):
        lock = import_contracts.load_lock()
        self.assertEqual(lock["revision"], "d301c14b5067b82d3b9b3b8d6102c1c1ce98d3d9")
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        path = "src/VestaHome.Wpf/Resources/Text/AppText.Settings.cs"
        import_contracts.authenticate(contents, lock)
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents | {path: contents[path] + b" "}, lock)
        labels = json.loads(
            import_contracts.generated_ui_labels(contents)
            .decode()
            .split("Object.freeze(", 1)[1]
            .removesuffix(");\n")
        )
        self.assertEqual(labels["SettingsApplication"], "Application")
        self.assertEqual(labels["SpecialBitLabel"], "Bit")
        self.assertIn("Shift+H", labels["SpecialBitHelp"])
        self.assertEqual(
            labels["SettingsDescription"], "Manage your Vestaboards and application preferences."
        )
        for name in ("SettingsSaveAutomatically", "ApplicationSettingsDescription", "AiApiKeyHelp"):
            self.assertNotIn(name, labels)
