"""Crash/uncertainty proof on marked disposable files, with no native HA or I/O."""

import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tools.isolation_probe_worker import MARKER, ROOT, disposable_database

WORKER = Path(__file__).parents[1] / "tools/isolation_probe_worker.py"


class IsolationProbeWorkerTests(unittest.TestCase):
    def test_unmarked_database_inside_the_fixture_root_is_rejected(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="worker-unmarked-", dir=ROOT) as directory:
            path = Path(directory) / "claims.sqlite3"
            path.touch()
            with self.assertRaises(ValueError):
                disposable_database(str(path))
            self.assertEqual(path.stat().st_size, 0)

    def test_unowned_database_is_rejected_before_open(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-rejected-probe-") as directory:
            path = Path(directory) / "claims.sqlite3"
            path.touch()
            with self.assertRaises(ValueError):
                disposable_database(str(path))
            self.assertEqual(path.stat().st_size, 0)

    def test_lost_reply_retains_one_original_and_pre_admission_exit_changes_nothing(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="worker-proof-", dir=ROOT) as directory:
            path = Path(directory) / "claims.sqlite3"
            (path.parent / MARKER).write_bytes(b"synthetic-only")
            with closing(sqlite3.connect(path)) as connection:
                connection.execute("CREATE TABLE claims(id INTEGER PRIMARY KEY,state TEXT)")
                connection.commit()
                for fault, code, output, count in (
                    ("before_admission", 17, "", 0),
                    ("after_claim", 18, "", 1),
                    ("after_claim", 0, "original:uncertain", 1),
                ):
                    result = subprocess.run(
                        [sys.executable, "-I", "-B", "-W", "error", str(WORKER), str(path), fault],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        check=False,
                    )
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(result.stdout.strip(), output)
                    self.assertEqual(
                        connection.execute("SELECT count(*) FROM claims").fetchone(), (count,)
                    )
                self.assertEqual(
                    connection.execute("SELECT state FROM claims").fetchall(), [("uncertain",)]
                )
