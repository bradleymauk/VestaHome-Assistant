"""Safe diagnostics retain a discriminator without private error payloads."""

import asyncio
import errno
import sqlite3
import unittest
from contextlib import closing

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_service import LibraryService, _unexpected_failure
from tests.test_animation_player import SocketFreeTestLoop


class LibraryFailureDiagnosticsTests(unittest.TestCase):
    def test_categories_never_log_private_payload_or_traceback(self):
        private = "PRIVATE SQL / user name / path / credential"
        cases = (
            (sqlite3.OperationalError(private), "sqlite", 0),
            (OSError(errno.EACCES, private), "os", errno.EACCES),
            (ValueError(private), "value", 0),
            (TypeError(private), "type", 0),
            (KeyError(private), "lookup", 0),
            (RuntimeError(private), "runtime", 0),
            (AssertionError(private), "assertion", 0),
            (MemoryError(private), "memory", 0),
            (Exception(private), "unexpected", 0),
            (TimeoutError(private), "timeout", 0),
        )
        for error, category, code in cases:
            with (
                self.subTest(category=category),
                self.assertLogs(
                    "custom_components.vestahome.library_service", level="ERROR"
                ) as logs,
            ):
                _unexpected_failure(error)
            self.assertNotIn(private, "".join(logs.output))
            self.assertIn(f"category={category} code={code}", logs.output[0])
            self.assertIsNone(logs.records[0].exc_info)

    def test_sqlite_extended_code_survives_without_statement(self):
        with closing(sqlite3.connect(":memory:")) as database:
            try:
                database.execute("SELECT * FROM private_table_name")
            except sqlite3.Error as error:
                with self.assertLogs(
                    "custom_components.vestahome.library_service", level="ERROR"
                ) as logs:
                    _unexpected_failure(error)
        self.assertIn("category=sqlite code=1", logs.output[0])
        self.assertNotIn("private_table_name", logs.output[0])


class LibraryFailureOutcomeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_unexpected_worker_failure_keeps_safe_outcome(self):
        async def executor(_call):
            raise OSError(13, "private path")

        service = LibraryService(None, executor)
        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as logs:
            outcome = await service._perform(lambda: None)
        self.assertEqual(outcome.failure, "library_unavailable")
        self.assertTrue(outcome.storage)
        self.assertNotIn("private path", repr(outcome))
        self.assertIn("category=os code=13", logs.output[0])

    async def test_unexpected_retained_worker_fault_retires_admission_and_is_observed(self):
        async def executor(_call):
            raise KeyError("private computer identity")

        service = LibraryService(None, executor)
        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as logs:
            service._state = "ready"  # Synthetic executor admission; no database is opened.
            task = service._launch(lambda: None)
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                await service._wait(task)
            await asyncio.sleep(0)
        self.assertEqual(service._state, "failed")
        self.assertIsNone(service._worker)
        self.assertEqual(task.result().failure, "library_unavailable")
        self.assertIn("category=lookup code=0", logs.output[0])
        self.assertNotIn("private computer identity", "".join(logs.output))
        self.assertIsNone(logs.records[0].exc_info)
