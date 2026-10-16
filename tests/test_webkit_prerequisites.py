"""Synthetic inventory tests; no browser, package installer or real dpkg query."""

import unittest
from unittest.mock import patch

from tools import inspect_webkit_prerequisites as inventory


class WebkitPrerequisiteTests(unittest.TestCase):
    def test_missing_wrong_architecture_and_removed_packages_are_not_installed(self):
        result = inventory.classify_packages(
            "libicu74:amd64\tinstalled\t74.2-1\n"
            "libwoff1:arm64\tinstalled\t1.0\n"
            "libgtk-4-1:amd64\tconfig-files\t4.14\n"
            "unrelated\tinstalled\t1.0\n",
            ["libicu74", "libwoff1", "libgtk-4-1"],
        )
        self.assertEqual(result["installed"], {"libicu74": "74.2-1"})
        self.assertEqual(result["missing"], ["libgtk-4-1", "libwoff1"])
        self.assertFalse(result["browserAdmitted"])

    def test_malformed_or_ambiguous_evidence_fails(self):
        for output in (
            "not tab separated",
            "libicu74\tinstalled\t",
            "libicu74\tinstalled\t1\n" * 2,
        ):
            with self.subTest(output=output), self.assertRaises(ValueError):
                inventory.classify_packages(output, ["libicu74"])
        for required in ([], ["libicu74", "libicu74"], ["--install"], ["bad/package"]):
            with self.subTest(required=required), self.assertRaises(ValueError):
                inventory.classify_packages("", required)

    def test_windows_or_non_ci_cannot_query_packages(self):
        for system, environment in (
            ("Windows", {"GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux"}),
            ("Linux", {}),
        ):
            with (
                patch.object(inventory.platform, "system", return_value=system),
                patch.object(inventory.platform, "machine", return_value="x86_64"),
                patch.dict(inventory.os.environ, environment, clear=True),
                patch.object(inventory.subprocess, "run") as query,
            ):
                with self.assertRaises(ValueError):
                    inventory.main()
                query.assert_not_called()
