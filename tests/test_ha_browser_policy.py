"""Offline browser admission checks; do not launch or install a browser locally."""

import configparser
import copy
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools import bootstrap_ha_browser, run_ha_browser_tests


class BrowserPolicyTests(unittest.TestCase):
    def test_browser_fail_fast_reports_case_without_relaxing_limits_or_discovery(self):
        configuration = configparser.ConfigParser()
        configuration.read(run_ha_browser_tests.ROOT / "pytest-ha-browser.ini")
        self.assertEqual(
            configuration["pytest"]["addopts"].split(),
            ["-vv", "-x", "--tb=short", "--strict-config", "--strict-markers", "--timeout=90"],
        )

    def test_exact_browser_tool_review_and_shared_graph(self):
        report = bootstrap_ha_browser.check_browser_review()
        self.assertEqual(report["browser"]["version"], "156.0.8078.4")
        self.assertEqual(report["browser"]["revision"], "1248")
        self.assertEqual(len(report["packages"]), 2)
        firefox = report["additionalBrowsers"][0]
        self.assertEqual(firefox["revision"], "1555")
        self.assertEqual(firefox["version"], "157.0")
        self.assertEqual(firefox["engine"], "firefox")

    def test_every_browser_requires_reviewed_origin_hash_size_and_archive_root(self):
        report = bootstrap_ha_browser.check_browser_review()
        for field, invalid in (
            ("engine", "chromium"),
            ("url", "https://synthetic.invalid/browser.zip"),
            ("finalUrl", "https://synthetic.invalid/browser.zip"),
            ("sha256", "not-a-digest"),
            ("size", True),
            ("size", 200_000_001),
            ("executable", "firefox/../outside"),
            ("licenseFile", "firefox/../outside"),
        ):
            changed = copy.deepcopy(report)
            changed["additionalBrowsers"][0][field] = invalid
            with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                bootstrap_ha_browser.validate_browser_entries(changed)
        del report["additionalBrowsers"]
        with self.assertRaises(ValueError):
            bootstrap_ha_browser.validate_browser_entries(report)

    def test_firefox_archive_rejects_traversal_duplicate_and_expansion_before_extraction(self):
        bootstrap_ha_browser.safe_member("firefox/firefox", 0o100755, "firefox/")
        for name in (
            "firefox/../outside",
            "/firefox/file",
            "firefox\\file",
            "chrome-headless-shell-linux64/file",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                bootstrap_ha_browser.safe_member(name, 0o100644, "firefox/")
        item = zipfile.ZipInfo("firefox/file")
        with self.assertRaises(ValueError):
            bootstrap_ha_browser.validate_archive_members([item, item], "firefox/")
        item.file_size = 1_000_000_001
        with self.assertRaises(ValueError):
            bootstrap_ha_browser.validate_archive_members([item], "firefox/")
        with self.assertRaises(ValueError):
            bootstrap_ha_browser.safe_member("firefox/link", 0o120777, "firefox/")

    def test_bad_digest_cannot_create_or_extract_browser_directory(self):
        browser = copy.deepcopy(
            bootstrap_ha_browser.check_browser_review()["additionalBrowsers"][0]
        )
        payload = b"synthetic non-executable archive bytes"
        browser["size"] = len(payload)
        browser["sha256"] = "0" * 64
        response = io.BytesIO(payload)
        response.url = browser["finalUrl"]
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "browser"
            with patch.object(bootstrap_ha_browser, "urlopen", return_value=response):
                with self.assertRaises(ValueError):
                    bootstrap_ha_browser.prepare_browser(browser, destination)
            self.assertFalse(destination.exists())

    def test_archive_cannot_escape_or_create_symlinks(self):
        bootstrap_ha_browser.safe_member("chrome-headless-shell-linux64/file", 0o100644)
        for name, mode in [
            ("../outside", 0),
            ("/root/file", 0),
            ("chrome-headless-shell-linux64/../../outside", 0),
            ("chrome-headless-shell-linux64/link", 0o120777),
            ("chrome-headless-shell-linux64\\outside", 0),
        ]:
            with self.assertRaises(ValueError):
                bootstrap_ha_browser.safe_member(name, mode)

    def test_root_or_nonisolated_network_never_launches_browser(self):
        for uid, interfaces in [(0, [(1, "lo")]), (1000, [(1, "lo"), (2, "eth0")])]:
            with (
                patch.object(run_ha_browser_tests.os, "geteuid", return_value=uid, create=True),
                patch.object(run_ha_browser_tests.socket, "if_nameindex", return_value=interfaces),
            ):
                with self.assertRaises(ValueError):
                    run_ha_browser_tests.check_namespace()
        with (
            patch.object(run_ha_browser_tests.os, "geteuid", return_value=1000, create=True),
            patch.object(run_ha_browser_tests.socket, "if_nameindex", return_value=[(1, "lo")]),
        ):
            run_ha_browser_tests.check_namespace()

    def test_windows_cannot_install_browser(self):
        with patch.object(bootstrap_ha_browser.platform, "system", return_value="Windows"):
            with patch.object(bootstrap_ha_browser, "install_supplement") as install:
                with self.assertRaises(ValueError):
                    bootstrap_ha_browser.main()
                install.assert_not_called()
