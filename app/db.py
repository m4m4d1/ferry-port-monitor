"""SQLite storage for port status snapshots and departures (standard library only)."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

STATUS_COLUMNS = ["port_id", "timestamp", "queue_car", "queue_truck", "queue_motorcycle", "arrived", "boarded",
                  "wave", "wind", "suspended", "source"]
DEPARTURE_COLUMNS = ["id", "route_id", "from_port", "to_port", "vessel", "scheduled", "arrival", "status",
                     "load_car", "load_truck", "load_motorcycle", "load_units", "capacity"]
TIME_COLUMNS = {"timestamp", "scheduled", "arrival"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS port_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    port_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    queue_car INTEGER NOT NULL,
    queue_truck INTEGER NOT NULL,
    queue_motorcycle INTEGER NOT NULL,
    arrived INTEGER,
    boarded INTEGER,
    wave REAL,
    wind REAL,
    suspended INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'sim'
);
CREATE INDEX IF NOT EXISTS idx_status_port_time ON port_status (port_id, timestamp);
CREATE TABLE IF NOT EXISTS departures (
    id TEXT PRIMARY KEY,
    route_id TEXT NOT NULL,
    from_port TEXT NOT NULL,
    to_port TEXT NOT NULL,
    vessel TEXT NOT NULL,
    scheduled TEXT NOT NULL,
    arrival TEXT NOT NULL,
    status TEXT NOT NULL,
    load_car INTEGER NOT NULL DEFAULT 0,
    load_truck INTEGER NOT NULL DEFAULT 0,
    load_motorcycle INTEGER NOT NULL DEFAULT 0,
    load_units REAL NOT NULL DEFAULT 0,
    capacity REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_departures_time ON departures (scheduled);
"""


def db_path() -> Path:
    return config.DB_PATH


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def to_iso(ts: datetime | str | None) -> str | None:
    if ts is None or isinstance(ts, str):
        return ts
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat(timespec="seconds")


def since(hours: float) -> str:
    return to_iso(datetime.now(timezone.utc) - timedelta(hours=hours))


def _write(table: str, columns: list[str], rows: list[dict], verb: str = "INSERT") -> int:
    data = []
    for r in rows:
        values = []
        for c in columns:
            v = r.get(c)
            if c in TIME_COLUMNS:
                v = to_iso(v)
            elif c == "suspended":
                v = int(bool(v))
            elif c == "source":
                v = v or "sim"
            values.append(v)
        data.append(tuple(values))
    with connect() as conn:
        conn.executemany(
            f"{verb} INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", data)
    return len(data)


def insert_status(rows: list[dict]) -> int:
    return _write("port_status", STATUS_COLUMNS, rows)


def upsert_departures(rows: list[dict]) -> int:
    return _write("departures", DEPARTURE_COLUMNS, rows, "INSERT OR REPLACE")


def _status(row: sqlite3.Row) -> dict:
    r = dict(row)
    r["suspended"] = bool(r["suspended"])
    return r


def count() -> int:
    """Number of port status snapshots."""
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM port_status").fetchone()[0]


def latest_by_port() -> dict[str, dict]:
    sql = """
        SELECT s.* FROM port_status s
        JOIN (SELECT port_id, MAX(timestamp) AS ts FROM port_status GROUP BY port_id) m
          ON s.port_id = m.port_id AND s.timestamp = m.ts
        ORDER BY s.id
    """
    with connect() as conn:
        return {row["port_id"]: _status(row) for row in conn.execute(sql)}


def history(port_id: str | None = None, hours: float = 72) -> list[dict]:
    sql = "SELECT * FROM port_status WHERE timestamp >= ?"
    args: list = [since(hours)]
    if port_id:
        sql += " AND port_id = ?"
        args.append(port_id)
    with connect() as conn:
        return [_status(r) for r in conn.execute(sql + " ORDER BY timestamp, id", args)]


def departures(hours: float = 24, port_id: str | None = None, route_id: str | None = None) -> list[dict]:
    """Departures scheduled in the last `hours` (up to now), newest first."""
    now = to_iso(datetime.now(timezone.utc))
    sql = "SELECT * FROM departures WHERE scheduled >= ? AND scheduled <= ?"
    args: list = [since(hours), now]
    if port_id:
        sql += " AND (from_port = ? OR to_port = ?)"
        args += [port_id, port_id]
    if route_id:
        sql += " AND route_id = ?"
        args.append(route_id)
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY scheduled DESC", args)]


def last_departure_by_vessel() -> dict[str, dict]:
    now = to_iso(datetime.now(timezone.utc))
    sql = """
        SELECT d.* FROM departures d
        JOIN (SELECT vessel, MAX(scheduled) AS ts FROM departures WHERE scheduled <= ? GROUP BY vessel) m
          ON d.vessel = m.vessel AND d.scheduled = m.ts
    """
    with connect() as conn:
        return {row["vessel"]: dict(row) for row in conn.execute(sql, (now,))}
