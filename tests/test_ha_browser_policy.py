"""Offline browser admission checks; do not launch or install a browser locally."""

import unittest
from unittest.mock import patch

from tools import bootstrap_ha_browser, run_ha_browser_tests


class BrowserPolicyTests(unittest.TestCase):
    def test_exact_browser_tool_review_and_shared_graph(self):
        report = bootstrap_ha_browser.check_browser_review()
        self.assertEqual(report["browser"]["version"], "156.0.8078.4")
        self.assertEqual(report["browser"]["revision"], "1248")
        self.assertEqual(len(report["packages"]), 2)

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
