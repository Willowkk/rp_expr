import io
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from examples.nsys.compare import encode_pair, main
from examples.nsys.timeline import extract_python_main_timeline as extract


def global_tid(pid, tid, host=1):
    return (host << 56) | (pid << 24) | tid


class TestNsysTimeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trace #1.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE PROCESSES(globalPid INTEGER, name TEXT);
            CREATE TABLE NVTX_EVENTS(start INTEGER, end INTEGER, eventType INTEGER,
                                     globalTid INTEGER, text TEXT, textId INTEGER);
            CREATE TABLE StringIds(id INTEGER PRIMARY KEY, value TEXT);
            INSERT INTO StringIds VALUES (1, 'read chunk'), (2, 'python3');
        """)
        self.db.executemany(
            "INSERT INTO PROCESSES VALUES (?, ?)",
            [
                (global_tid(42, 0), "env/bin/python3.11"),
                (global_tid(73, 0), "other"),
            ],
        )
        self.leader = global_tid(42, 42)
        # Deliberately out of order. Two nested ranges have identical bounds.
        self.db.executemany(
            "INSERT INTO NVTX_EVENTS VALUES (?, ?, ?, ?, ?, ?)",
            [
                (20, 22, 59, self.leader, None, 1),
                (10, 30, 59, self.leader, "first", None),
                (10, 30, 59, self.leader, "second", None),
                (10, 40, 60, self.leader, "outer", None),
                (15, 16, 59, global_tid(42, 43), "worker", None),
                (16, 17, 59, global_tid(73, 73), "other", None),
                (22, 25, 59, self.leader, "", 1),
                (25, None, 75, self.leader, "domain", None),
                (40, None, 34, self.leader, "done", None),
            ],
        )
        self.db.commit()
        self.report = str(self.path)

    def test_main_only_nested_ranges_ties_and_repeats(self):
        expected = ["outer", "first", "second", "read chunk", "read chunk", "done"]
        before = self.path.read_bytes()
        self.assertEqual(extract(self.report), expected)
        self.assertEqual(extract(self.report, python_pid=42), expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_window_selects_starts_only(self):
        self.assertEqual(extract(self.report, window_ns=(20, 22)), ["read chunk"])
        self.assertEqual(extract(self.report, window_ns=(40, 41)), ["done"])
        with self.assertRaisesRegex(ValueError, "window_ns"):
            extract(self.report, window_ns=(26, 30))

    def test_invalid_selection(self):
        for window in [(0, 0), (10, 1), (1,), (0, 2.5), (0, 2**63)]:
            with (
                self.subTest(window=window),
                self.assertRaisesRegex(ValueError, "window_ns"),
            ):
                extract(self.report, window_ns=window)
        for pid in [True, 0, 1 << 24, 73, 99]:
            with self.subTest(pid=pid), self.assertRaises(ValueError):
                extract(self.report, python_pid=pid)

    def test_multiple_python_processes(self):
        self.db.execute("UPDATE PROCESSES SET name='python' WHERE name='other'")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "python_pid"):
            extract(self.report)
        self.assertEqual(extract(self.report, python_pid=73), ["other"])

    def test_pid_collision_across_hosts(self):
        self.db.execute(
            "INSERT INTO NVTX_EVENTS VALUES (1,2,59,?,'remote',NULL)",
            (global_tid(42, 42, host=2),),
        )
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "host"):
            extract(self.report, python_pid=42)

    def test_thread_name_fallback(self):
        self.db.executescript("DROP TABLE PROCESSES; CREATE TABLE ThreadNames(globalTid, nameId);")
        self.db.execute("INSERT INTO ThreadNames VALUES (?, 2)", (self.leader,))
        self.db.commit()
        self.assertEqual(extract(self.report, window_ns=(40, 41)), ["done"])

    def test_worker_only(self):
        self.db.execute("DELETE FROM NVTX_EVENTS WHERE globalTid=?", (self.leader,))
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "worker"):
            extract(self.report)

    def test_missing_nvtx(self):
        self.db.execute("DROP TABLE NVTX_EVENTS")
        with self.assertRaisesRegex(ValueError, "NVTX_EVENTS"):
            extract(self.report)

    def test_missing_registered_name(self):
        self.db.execute("DELETE FROM StringIds")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "StringIds"):
            extract(self.report)

    def test_interval_only_export_needs_pid(self):
        self.db.executescript("""
            DROP TABLE PROCESSES;
            ALTER TABLE NVTX_EVENTS RENAME TO original;
            CREATE TABLE NVTX_EVENTS AS SELECT start,end,globalTid,text,textId
                FROM original WHERE eventType IN (59,60);
        """)
        with self.assertRaisesRegex(ValueError, "python_pid"):
            extract(self.report)
        self.assertEqual(extract(self.report, 42, (20, 30)), ["read chunk"] * 2)
        self.db.execute("UPDATE NVTX_EVENTS SET end=NULL")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "eventType"):
            extract(self.report, 42)

    def test_raw_report_cleanup(self):
        raw = self.path.with_suffix(".nsys-rep")
        raw.touch()
        exports = []

        def export(cmd, **kwargs):
            self.assertEqual(cmd[:3], ["nsys", "export", "--type=sqlite"])
            self.assertEqual(cmd[-1], str(raw.resolve()))
            self.assertTrue(kwargs["check"])
            target = Path(cmd[3].removeprefix("--output="))
            shutil.copyfile(self.path, target)
            exports.append(target)

        with mock.patch("subprocess.run", side_effect=export):
            self.assertEqual(extract(str(raw)), extract(self.report))
        self.assertFalse(exports[0].parent.exists())

    def test_export_errors(self):
        raw = self.path.with_suffix(".nsys-rep")
        raw.touch()
        for failure in [FileNotFoundError(), subprocess.CalledProcessError(1, "nsys")]:
            with (
                mock.patch("subprocess.run", side_effect=failure),
                self.assertRaisesRegex(RuntimeError, "nsys"),
            ):
                extract(str(raw))

    def test_one_sided_storage_event(self):
        left = extract(self.report)
        self.db.execute(
            "INSERT INTO NVTX_EVENTS VALUES (35,NULL,34,?,'storage.write',NULL)",
            (self.leader,),
        )
        self.db.commit()
        right = extract(self.report)
        self.assertNotIn("storage.write", left)
        self.assertEqual(right, left[:-1] + ["storage.write", "done"])

    def test_shared_vocabulary(self):
        self.assertEqual(
            encode_pair(["read chunk", "write", "write"], ["write", "flush"]),
            ([0, 1, 1], [1, 2]),
        )

    def test_compare_reports(self):
        other = self.path.with_name("second.sqlite")
        shutil.copyfile(self.path, other)
        options = "--left-window 20 22 --right-window 40 41 --right-pid 42"
        with redirect_stdout(io.StringIO()) as output:
            main([self.report, str(other), *options.split()])
        # Different singleton labels must get different IDs.
        self.assertEqual(float(output.getvalue()), 1.0)


if __name__ == "__main__":
    unittest.main()
