"""Socket/dependency admission without HA, credentials or network access."""

import json
import os
import socket
import subprocess
import sys
import unittest
import warnings
from unittest.mock import patch

from tools import bootstrap_ha_frontend
from tools.ha_loopback_policy import LoopbackPolicy
from tools.run_ha_frontend_tests import configure_frontend_warning_filter


class Listener:
    family = socket.AF_INET

    def getsockname(self):
        return ("127.0.0.1", 49321)


class FrontendPolicyTests(unittest.TestCase):
    def test_upstream_compatibility_warning_exception_is_exact(self):
        class SyntheticAppKeyWarning(UserWarning):
            pass

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            configure_frontend_warning_filter(SyntheticAppKeyWarning)
            message = (
                "It is recommended to use web.AppKey instances for keys.\n"
                "https://docs.aiohttp.org/en/stable/web_advanced.html#application-s-config"
            )
            warnings.warn_explicit(
                message,
                SyntheticAppKeyWarning,
                "synthetic.py",
                273,
                module="homeassistant.components.http.server",
            )
            request_message = message.replace("AppKey", "RequestKey").replace(
                "application-s-config", "request-s-storage"
            )
            for module in (
                "homeassistant.components.http.auth",
                "homeassistant.components.http.const",
            ):
                warnings.warn_explicit(
                    request_message, SyntheticAppKeyWarning, "synthetic.py", 1, module=module
                )
            with self.assertRaises(SyntheticAppKeyWarning):
                warnings.warn_explicit(
                    request_message,
                    SyntheticAppKeyWarning,
                    "synthetic.py",
                    1,
                    module="custom_components.vestahome",
                )
            for text, module in [
                ("Unrelated", "homeassistant.components.http.server"),
                (message, "custom_components.vestahome"),
            ]:
                with self.assertRaises(SyntheticAppKeyWarning):
                    warnings.warn_explicit(
                        text, SyntheticAppKeyWarning, "synthetic.py", 1, module=module
                    )

    def test_actual_child_socket_guard_allows_only_its_fresh_listener(self):
        code = """
import json, socket, sys
sys.path.insert(0, sys.argv[1])
from tools.ha_loopback_policy import LoopbackPolicy
sys.addaudithook(LoopbackPolicy())
blocked = []
def wildcard():
    with socket.socket() as listener:
        listener.bind(('0.0.0.0', 0))
for label, action in [
    ('unowned', lambda: socket.create_connection(('127.0.0.1', 8123), timeout=1)),
    ('dns', lambda: socket.getaddrinfo('synthetic.invalid', 80)),
    ('wildcard', wildcard),
]:
    try:
        action()
    except PermissionError:
        blocked.append(label)
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    listener.settimeout(1)
    with socket.create_connection(listener.getsockname(), timeout=1) as client:
        server, address = listener.accept()
        with server:
            client.sendall(b'x')
            assert server.recv(1) == b'x'
            if hasattr(client, 'sendmsg'):
                client.sendmsg([b'y', b'z'])
                assert server.recv(2) == b'yz'
                server.sendmsg([b'q', b'r'])
                assert client.recv(2) == b'qr'
print(json.dumps(blocked))
"""
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                "-c",
                code,
                str(bootstrap_ha_frontend.ROOT),
            ],
            env={key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ},
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        self.assertEqual(json.loads(child.stdout), ["unowned", "dns", "wildcard"])
        self.assertEqual(child.stderr, "")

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
