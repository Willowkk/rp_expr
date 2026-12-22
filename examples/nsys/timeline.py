"""Extract NVTX annotations from a Python main thread in a Linux Nsight trace."""

import re
import sqlite3
import subprocess
import tempfile
import typing as t
from contextlib import closing, contextmanager
from pathlib import Path

# globalTid packs host/VM, PID (24 bits), and TID (24 bits), in that order.
_MASK = (1 << 24) - 1
_PYTHON = re.compile(r"^(?:\S*/)?(?:python|pypy)(?:\d+(?:\.\d+)*)?[td]?(?:\s|$)", re.IGNORECASE)


def _pid(global_id):
    return (global_id >> 24) & _MASK


@contextmanager
def _sqlite_path(report: str):
    path = Path(report).expanduser().resolve(strict=True)
    if path.suffix.lower() != ".nsys-rep":
        yield path
        return

    with tempfile.TemporaryDirectory() as tmp:
        export = Path(tmp) / "trace.sqlite"
        try:
            subprocess.run(
                ["nsys", "export", "--type=sqlite", f"--output={export}", str(path)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("Install nsys on PATH or pass a SQLite export.") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("nsys export failed. Check the report and CLI version.") from exc
        yield export


def _columns(db, table):
    rows = db.execute("SELECT name FROM pragma_table_info(?)", (table,))
    return {name.lower() for (name,) in rows}


def _event_filter(db, columns):
    if not {"start", "end", "globaltid"} <= columns:
        raise ValueError("Missing NVTX_EVENTS or required columns. Capture with --trace=nvtx.")
    if "eventtype" in columns:
        # Marks, push/pop ranges and start/end ranges. Skip domain and category metadata.
        return "eventType IN (34, 59, 60)"

    # Also accept interval-only exports stripped of event types and process names.
    if columns == {"start", "end", "globaltid", "text", "textid"}:
        invalid = db.execute(
            "SELECT 1 FROM NVTX_EVENTS WHERE typeof(start) != 'integer' "
            "OR typeof(end) != 'integer' OR end < start OR typeof(globalTid) != 'integer' LIMIT 1"
        ).fetchone()
        if not invalid:
            return "1"
    raise ValueError("Missing eventType. Provide a full export or complete NVTX intervals.")


def _process_names(db):
    names = {}
    if {"globalpid", "name"} <= _columns(db, "PROCESSES"):
        for gp, name in db.execute("SELECT globalPid, name FROM PROCESSES"):
            if gp is not None and name:
                names[gp & ~_MASK] = name

    # Fall back to interpreter names on leader threads when process names are absent.
    thread_names = _columns(db, "ThreadNames")
    if {"globaltid", "nameid"} <= thread_names and {"id", "value"} <= _columns(db, "StringIds"):
        rows = db.execute(
            "SELECT t.globalTid, s.value FROM ThreadNames t JOIN StringIds s ON t.nameId = s.id"
        )
        for gt, name in rows:
            if gt is not None and (gt & _MASK) == _pid(gt) and _PYTHON.match(name or ""):
                names.setdefault(gt & ~_MASK, name)
    return names


def _main_thread(db, event_filter, python_pid):
    # Keep the host/VM bits so identical PIDs from two machines cannot be merged.
    threads = {
        row[0]
        for row in db.execute(
            f"SELECT DISTINCT globalTid FROM NVTX_EVENTS WHERE {event_filter} "
            "AND globalTid IS NOT NULL"
        )
    }
    if not threads:
        raise ValueError("No NVTX marks or ranges with thread IDs. Check the capture.")
    processes = {tid & ~_MASK for tid in threads}
    names = _process_names(db)
    if python_pid is None:
        processes = {gp for gp in processes if _PYTHON.match(names.get(gp, ""))}
    else:
        processes = {gp for gp in processes if _pid(gp) == python_pid}

    if not processes:
        raise ValueError("No matching Python process with NVTX events. Check or set python_pid.")
    if len(processes) > 1:
        pids = sorted(_pid(gp) for gp in processes)
        raise ValueError(f"Ambiguous Python PIDs {pids}. Set python_pid and use a single host.")
    gp = processes.pop()
    pid = _pid(gp)
    if gp in names and not _PYTHON.match(names[gp]):
        raise ValueError(f"PID {pid} is named {names[gp]!r}. Check the Python process.")
    leader = gp | pid
    if leader not in threads:
        raise ValueError(f"No main-thread NVTX for PID {pid}. Check for worker-only activity.")
    return leader


def extract_python_main_timeline(
    report: str,
    python_pid: t.Optional[int] = None,
    window_ns: t.Optional[tuple[int, int]] = None,
) -> list[str]:
    """Return ordered NVTX names on the Linux process leader (TID == PID).

    Pass a .nsys-rep file (requires nsys) or its SQLite export. Specify the
    Python PID for ambiguous or unnamed processes. Each mark or range starting
    in [start_ns, end_ns) contributes its original name once, including repeats.
    Ties use later end first, then SQLite rowid. Worker events are excluded.
    Raises ValueError if the selection is ambiguous, empty or missing names.
    """
    if python_pid is not None and (type(python_pid) is not int or not 0 < python_pid <= _MASK):
        raise ValueError("python_pid must be a positive 24-bit Linux PID.")
    if window_ns is not None and (
        not isinstance(window_ns, tuple)
        or len(window_ns) != 2
        or any(type(n) is not int or not -(2**63) <= n < 2**63 for n in window_ns)
        or window_ns[0] >= window_ns[1]
    ):
        raise ValueError("Use window_ns=(start_ns, end_ns) with increasing integer bounds.")

    with (
        _sqlite_path(report) as path,
        closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db,
    ):
        columns = _columns(db, "NVTX_EVENTS")
        event_filter = _event_filter(db, columns)
        leader = _main_thread(db, event_filter, python_pid)
        label = "NULLIF(e.text, '')" if "text" in columns else "NULL"
        join = ""
        if "textid" in columns and {"id", "value"} <= _columns(db, "StringIds"):
            join = "LEFT JOIN StringIds s ON e.textId = s.id"
            label = f"COALESCE({label}, s.value)"

        bounds = "AND e.start >= ? AND e.start < ?" if window_ns else ""
        rows = db.execute(
            f"SELECT {label} FROM NVTX_EVENTS e {join} "
            f"WHERE {event_filter} AND e.globalTid = ? {bounds} "
            "ORDER BY e.start, e.end DESC, e.rowid",
            (leader, *(window_ns or ())),
        )
        names = []
        for (name,) in rows:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Missing NVTX name. Check text, textId and StringIds.")
            names.append(name)
        if not names:
            raise ValueError("No main-thread NVTX events in the requested window. Check window_ns.")
        return names
