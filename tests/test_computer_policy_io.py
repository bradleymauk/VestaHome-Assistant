"""Owned temporary policy files; no HA, credentials or permission relaxation."""

import asyncio
import errno
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.computer_policy import ComputerPolicyStore, _replacement_attributes
from custom_components.vestahome.gateway_approvals import ApprovalError


class ComputerPolicyIoTests(unittest.TestCase):
    def test_two_real_readers_require_both_to_release_before_replace(self):
        self.change(0)
        readers = [self.store.path.open("rb"), self.store.path.open("rb")]
        for reader in readers:
            self.addCleanup(reader.close)
        releases = []
        claims = []

        def release(_delay):
            readers[len(releases)].close()
            releases.append(True)

        with patch("custom_components.vestahome.computer_policy.time.sleep", side_effect=release):
            result = self.store.change(
                1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
            )
        self.assertEqual(len(releases), 2 if os.name == "nt" else 0)
        self.assertEqual(claims, [True])
        for reader in readers:
            reader.close()
        self.assertEqual(result, self.store.read())
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_cancellation_during_replacement_backoff_keeps_original_and_cleans_stage(self):
        self.change(0)
        before = self.store.path.read_bytes()
        claims = []
        with (
            patch(
                "custom_components.vestahome.computer_policy.os.replace",
                side_effect=PermissionError(),
            ),
            patch(
                "custom_components.vestahome.computer_policy._retryable_replace", return_value=True
            ),
            patch(
                "custom_components.vestahome.computer_policy.time.sleep",
                side_effect=asyncio.CancelledError,
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            self.store.change(
                1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
            )
        self.assertEqual(claims, [True])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_unreleased_real_reader_is_bounded_and_never_replaces_the_original(self):
        self.change(0)
        before = self.store.path.read_bytes()
        reader = self.store.path.open("rb")
        self.addCleanup(reader.close)
        claims = []
        with patch("custom_components.vestahome.computer_policy.time.sleep") as sleep:
            if os.name == "nt":
                with (
                    self.assertLogs(
                        "custom_components.vestahome.computer_policy", level="ERROR"
                    ) as logs,
                    self.assertRaises(PermissionError),
                ):
                    self.store.change(
                        1,
                        lambda value: value.update(auto_approve=False),
                        lambda: claims.append(True),
                    )
                self.assertEqual(self.store.path.read_bytes(), before)
                self.assertEqual(sleep.call_count, 5)
                self.assertNotIn(str(self.store.path), "".join(logs.output))
                self.assertIsNone(logs.records[0].exc_info)
            else:
                self.store.change(
                    1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
                )
                self.assertEqual(sleep.call_count, 0)
        reader.close()
        self.assertEqual(claims, [True])
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_cancellation_after_replace_retains_committed_policy_without_reclaim(self):
        self.change(0)
        claims = []
        with (
            patch.object(self.store, "_after_replace", side_effect=asyncio.CancelledError),
            self.assertRaises(asyncio.CancelledError),
        ):
            self.store.change(
                1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
            )
        self.assertEqual(claims, [True])
        self.assertEqual(self.store.read()["revision"], 2)
        self.assertFalse(self.store.read()["auto_approve"])
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_failure_discriminators_distinguish_sharing_from_readonly_without_payloads(self):
        from custom_components.vestahome.computer_policy import _io_failure

        error = PermissionError(errno.EACCES, "PRIVATE failure")
        error.winerror = 32
        with (
            patch(
                "custom_components.vestahome.computer_policy._replacement_attributes",
                return_value=(32, 32),
            ),
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR") as logs,
        ):
            _io_failure("replace", error, ("PRIVATE source", "PRIVATE destination"))
        self.assertIn("sharing_violation=1 read_only=0", logs.output[0])
        self.assertNotIn("PRIVATE", logs.output[0])
        error.winerror = 5
        with (
            patch(
                "custom_components.vestahome.computer_policy._replacement_attributes",
                return_value=(32, 1),
            ),
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR") as logs,
        ):
            _io_failure("replace", error, ("PRIVATE source", "PRIVATE destination"))
        self.assertIn("sharing_violation=0 read_only=1", logs.output[0])
        self.assertNotIn("PRIVATE", logs.output[0])

    def test_real_open_reader_reproduces_windows_replace_denial_without_reclaiming_authority(self):
        self.change(0)
        reader = self.store.path.open("rb")
        self.addCleanup(reader.close)
        native_replace = os.replace
        failures = []
        claims = []

        def replace(source, destination):
            try:
                return native_replace(source, destination)
            except PermissionError as error:
                failures.append((error.errno, getattr(error, "winerror", 0)))
                raise

        def release(_delay):
            reader.close()

        with (
            patch("custom_components.vestahome.computer_policy.os.replace", side_effect=replace),
            patch(
                "custom_components.vestahome.computer_policy.time.sleep", side_effect=release
            ) as sleep,
        ):
            result = self.store.change(
                1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
            )
        reader.close()
        self.assertEqual(result, self.store.read())
        self.assertEqual(claims, [True])
        if os.name == "nt":
            self.assertEqual(len(failures), 1)
            self.assertIn(failures[0][1], (5, 32, 33))
            self.assertEqual(sleep.call_count, 1)
        else:
            self.assertEqual(failures, [])
            self.assertEqual(sleep.call_count, 0)
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = ComputerPolicyStore(Path(self.directory.name) / "policy.json")

    def change(self, revision):
        return self.store.change(revision, lambda value: value.update(auto_approve=True))

    def test_transient_denied_replace_commits_prepared_bytes_with_one_authority_claim(self):
        self.change(0)
        original_replace = os.replace
        failures = []
        claims = []

        def replace(source, destination):
            failures.append((source, destination))
            if len(failures) < 3:
                raise PermissionError(errno.EACCES, "synthetic denial")
            original_replace(source, destination)

        with (
            patch("custom_components.vestahome.computer_policy.os.replace", side_effect=replace),
            patch(
                "custom_components.vestahome.computer_policy._retryable_replace", return_value=True
            ),
            patch("custom_components.vestahome.computer_policy.time.sleep") as sleep,
        ):
            result = self.store.change(
                1, lambda value: value.update(auto_approve=False), lambda: claims.append(True)
            )
        self.assertEqual(result["revision"], 2)
        self.assertEqual(self.store.read(), result)
        self.assertEqual(claims, [True])
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(len(set(failures)), 1)
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_denied_replace_never_overwrites_a_policy_changed_during_backoff(self):
        self.change(0)
        original_replace = os.replace
        claims = []

        def changed(_seconds):
            with patch("custom_components.vestahome.computer_policy.os.replace", original_replace):
                self.store.change(1, lambda value: value.update(auto_approve=False))

        with (
            patch(
                "custom_components.vestahome.computer_policy.os.replace",
                side_effect=PermissionError(),
            ) as replace,
            patch(
                "custom_components.vestahome.computer_policy._retryable_replace", return_value=True
            ),
            patch("custom_components.vestahome.computer_policy.time.sleep", side_effect=changed),
            self.assertRaises(ApprovalError),
        ):
            self.store.change(
                1, lambda value: value.update(auto_approve=True), lambda: claims.append(True)
            )
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(claims, [True])
        self.assertFalse(self.store.read()["auto_approve"])

    def test_permanent_denial_is_bounded_and_preserves_original(self):
        self.change(0)
        before = self.store.path.read_bytes()
        with (
            patch(
                "custom_components.vestahome.computer_policy.os.replace",
                side_effect=PermissionError(),
            ) as replace,
            patch(
                "custom_components.vestahome.computer_policy._retryable_replace", return_value=True
            ),
            patch("custom_components.vestahome.computer_policy.time.sleep") as sleep,
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR"),
            self.assertRaises(PermissionError),
        ):
            self.change(1)
        self.assertEqual(replace.call_count, 6)
        self.assertEqual(sleep.call_count, 5)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_replacement_diagnostics_use_only_bounded_numeric_attributes(self):
        with (
            patch("custom_components.vestahome.computer_policy.os.name", "nt"),
            patch(
                "custom_components.vestahome.computer_policy.os.stat",
                side_effect=[
                    SimpleNamespace(st_file_attributes=32),
                    SimpleNamespace(st_file_attributes=1),
                ],
            ),
        ):
            self.assertEqual(
                _replacement_attributes("PRIVATE-source", "PRIVATE-destination"), (32, 1)
            )
        with (
            patch("custom_components.vestahome.computer_policy.os.name", "nt"),
            patch(
                "custom_components.vestahome.computer_policy.os.stat",
                side_effect=[
                    PermissionError("PRIVATE metadata"),
                    SimpleNamespace(st_file_attributes=True),
                ],
            ),
        ):
            self.assertEqual(
                _replacement_attributes("PRIVATE-source", "PRIVATE-destination"), (-1, -1)
            )

    def test_failed_replace_reports_attributes_without_retry_or_payload(self):
        self.change(0)
        before = self.store.path.read_bytes()
        failure = PermissionError(errno.EACCES, "PRIVATE denied file")
        failure.winerror = 5
        with (
            patch(
                "custom_components.vestahome.computer_policy.os.replace", side_effect=failure
            ) as replace,
            patch(
                "custom_components.vestahome.computer_policy._replacement_attributes",
                return_value=(32, 1),
            ),
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR") as logs,
        ):
            with self.assertRaises(PermissionError):
                self.change(1)
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("native=5 source_attributes=32 destination_attributes=1", logs.output[0])
        self.assertNotIn("PRIVATE", logs.output[0])
        self.assertIsNone(logs.records[0].exc_info)

    def test_descriptor_is_closed_when_stream_construction_fails(self):
        original = tempfile.mkstemp
        descriptors = []

        def capture(*args, **kwargs):
            result = original(*args, **kwargs)
            descriptors.append(result[0])
            return result

        closed = False
        try:
            with patch(
                "custom_components.vestahome.computer_policy.tempfile.mkstemp", side_effect=capture
            ):
                with patch(
                    "custom_components.vestahome.computer_policy.os.fdopen",
                    side_effect=OSError(errno.EIO, "private"),
                ):
                    with self.assertLogs(
                        "custom_components.vestahome.computer_policy", level="ERROR"
                    ):
                        with self.assertRaises(OSError):
                            self.change(0)
            try:
                os.fstat(descriptors[0])
            except OSError as error:
                closed = error.errno == errno.EBADF
        finally:
            if descriptors and not closed:
                os.close(descriptors[0])
        self.assertTrue(closed, "Stream construction failure must release its native descriptor.")

    def test_failed_replacement_preserves_original_and_reports_only_fixed_metadata(self):
        self.change(0)
        before = self.store.path.read_bytes()
        failure = PermissionError(errno.EACCES, "PRIVATE path/identity/content")
        failure.winerror = 32
        with patch(
            "custom_components.vestahome.computer_policy.os.replace", side_effect=failure
        ) as replace:
            with self.assertLogs(
                "custom_components.vestahome.computer_policy", level="ERROR"
            ) as logs:
                with self.assertRaises(PermissionError) as raised:
                    self.change(1)
        self.assertIs(raised.exception, failure)
        self.assertEqual(replace.call_count, 6 if os.name == "nt" else 1)
        self.assertEqual(before, self.store.path.read_bytes())
        self.assertEqual(self.store.read()["revision"], 1)
        self.assertIn("stage=replace code=13 native=32", logs.output[0])
        self.assertNotIn("PRIVATE", "".join(logs.output))
        self.assertIsNone(logs.records[0].exc_info)
        self.assertEqual(list(Path(self.directory.name).glob(".computers-*")), [])

    def test_cleanup_failure_cannot_mask_primary_replacement_failure(self):
        self.change(0)
        primary = PermissionError(errno.EACCES, "PRIVATE original")
        with patch("custom_components.vestahome.computer_policy.os.replace", side_effect=primary):
            with patch(
                "custom_components.vestahome.computer_policy.Path.unlink",
                side_effect=OSError(errno.EBUSY, "PRIVATE cleanup"),
            ):
                with self.assertLogs(
                    "custom_components.vestahome.computer_policy", level="ERROR"
                ) as logs:
                    with self.assertRaises(PermissionError) as raised:
                        self.change(1)
        self.assertIs(raised.exception, primary)
        self.assertIn("stage=replace", logs.output[0])
        self.assertIn("stage=cleanup", logs.output[1])
        self.assertNotIn("PRIVATE", "".join(logs.output))

    def test_partial_first_write_never_resets_to_unregistered_defaults(self):
        with patch(
            "custom_components.vestahome.computer_policy.os.replace",
            side_effect=PermissionError(errno.EACCES, "private"),
        ):
            with self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR"):
                with self.assertRaises(PermissionError):
                    self.change(0)
        self.assertFalse(self.store.path.exists())
        self.assertTrue(self.store.marker.exists())
        with self.assertRaises(ApprovalError):
            ComputerPolicyStore(self.store.path).read()

    def test_failed_sync_never_calls_replace_or_reserves_registration(self):
        with patch(
            "custom_components.vestahome.computer_policy.os.fsync",
            side_effect=OSError(errno.EIO, "private"),
        ):
            with patch("custom_components.vestahome.computer_policy.os.replace") as replace:
                with self.assertLogs(
                    "custom_components.vestahome.computer_policy", level="ERROR"
                ) as logs:
                    with self.assertRaises(OSError):
                        self.change(0)
        replace.assert_not_called()
        self.assertFalse(self.store.marker.exists())
        self.assertIn("stage=write", logs.output[0])

    def test_policy_read_failure_has_a_safe_discriminator_and_never_creates_files(self):
        with patch(
            "custom_components.vestahome.computer_policy._plain",
            side_effect=PermissionError(errno.EACCES, "private"),
        ):
            with self.assertLogs(
                "custom_components.vestahome.computer_policy", level="ERROR"
            ) as logs:
                with self.assertRaises(PermissionError):
                    self.store.read()
        self.assertIn("stage=read code=13", logs.output[0])
        self.assertFalse(self.store.path.exists())
