"""Socket/dependency admission without HA, credentials or network access."""

import socket
import unittest
from unittest.mock import patch

from tools import bootstrap_ha_frontend
from tools.ha_loopback_policy import LoopbackPolicy


class Listener:
    family = socket.AF_INET

    def getsockname(self):
        return ("127.0.0.1", 49321)


class FrontendPolicyTests(unittest.TestCase):
    def test_exact_asset_lock_matches_review_and_base_release(self):
        report = bootstrap_ha_frontend.check_frontend_review()
        self.assertEqual(report["version"], "20260930.3")
        self.assertEqual(report["requirements"], [])

    def test_windows_never_installs_frontend_assets(self):
        with patch.object(bootstrap_ha_frontend.platform, "system", return_value="Windows"):
            with patch.object(bootstrap_ha_frontend.subprocess, "run") as command:
                with self.assertRaises(ValueError):
                    bootstrap_ha_frontend.main()
                command.assert_not_called()

    def test_changed_asset_lock_fails_before_install(self):
        with patch("pathlib.Path.read_text", wraps=bootstrap_ha_frontend.ROOT.read_text) as read:
            # Supply real metadata but a different exact lock via the read seam.
            report = bootstrap_ha_frontend.ROOT / "docs/ha-frontend-dependency.json"
            toolchain = bootstrap_ha_frontend.ROOT / "toolchain.json"
            # Avoid recursion through the mocked method when materializing inputs.
            read.side_effect = [
                report.read_bytes().decode(),
                toolchain.read_bytes().decode(),
                "home-assistant-frontend==0 \\\n    --hash=sha256:" + "a" * 64 + "\n",
            ]
            with self.assertRaises(ValueError):
                bootstrap_ha_frontend.check_frontend_review()

    def test_only_owned_numeric_loopback_ports_are_admitted(self):
        policy = LoopbackPolicy()
        listener = Listener()
        with self.assertRaises(PermissionError):
            policy("socket.connect", (None, ("127.0.0.1", 49321)))
        policy("socket.bind", (listener, ("127.0.0.1", 0)))
        policy("socket.connect", (None, ("127.0.0.1", 49321)))
        policy("socket.getaddrinfo", ("127.0.0.1", 49321, 0, 0, 0))
        for address in [
            ("127.0.0.1", 8123),
            ("127.0.0.2", 49321),
            ("localhost", 49321),
            ("192.0.2.1", 49321),
            "/tmp/service",
        ]:
            with self.assertRaises(PermissionError):
                policy("socket.connect", (None, address))
        for address in [("0.0.0.0", 0), ("127.0.0.1", 8123), ("::1", 0)]:
            with self.assertRaises(PermissionError):
                policy("socket.bind", (listener, address))
        del listener
        with self.assertRaises(PermissionError):
            policy("socket.connect", (None, ("127.0.0.1", 49321)))

    def test_dns_datagrams_and_ipv6_remain_forbidden(self):
        policy = LoopbackPolicy()
        policy("socket.__new__", (None, socket.AF_INET, socket.SOCK_STREAM, 0))
        for family, kind in [
            (socket.AF_INET6, socket.SOCK_STREAM),
            (socket.AF_INET, socket.SOCK_DGRAM),
        ]:
            with self.assertRaises(PermissionError):
                policy("socket.__new__", (None, family, kind, 0))
        for event, arguments in [
            ("socket.getaddrinfo", ("synthetic.invalid", 80)),
            ("socket.gethostbyname", ("localhost",)),
            ("socket.sendto", ()),
            ("socket.sendmsg", ()),
        ]:
            with self.assertRaises(PermissionError):
                policy(event, arguments)
