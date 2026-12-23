"""SQLite storage: one row per minute, plus a small key/value table."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
  ts INTEGER PRIMARY KEY,
  temp REAL NOT NULL,
  humidity REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def add(self, rows):
        """Minutes already stored are left alone, so overlapping syncs are harmless."""
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO samples VALUES (?, ?, ?)", rows)

    def last_ts(self):
        return self.db.execute("SELECT MAX(ts) FROM samples").fetchone()[0]

    def count(self, start=0, end=1 << 40):
        return self.db.execute("SELECT COUNT(*) FROM samples WHERE ts >= ? AND ts < ?", (start, end)).fetchone()[0]

    def summary(self, start, end):
        row = self.db.execute(
            "SELECT COUNT(*), AVG(temp), MIN(temp), MAX(temp), AVG(humidity), MIN(humidity), MAX(humidity)"
            " FROM samples WHERE ts >= ? AND ts < ?", (start, end)).fetchone()
        if not row[0]:
            return None
        return dict(zip(("count", "tAvg", "tMin", "tMax", "hAvg", "hMin", "hMax"), row))

    def minutes_outside(self, start, end, column, low, high):
        if column not in ("temp", "humidity"):
            raise ValueError(column)
        return self.db.execute(
            f"SELECT COUNT(*) FROM samples WHERE ts >= ? AND ts < ? AND ({column} < ? OR {column} > ?)",
            (start, end, low, high)).fetchone()[0]

    def series(self, start, end, bucket):
        """[[ts, tAvg, tMin, tMax, hAvg, hMin, hMax]], one row per non-empty bucket."""
        rows = self.db.execute(
            "SELECT ts / ? * ?, AVG(temp), MIN(temp), MAX(temp), AVG(humidity), MIN(humidity), MAX(humidity)"
            " FROM samples WHERE ts >= ? AND ts < ? GROUP BY ts / ? ORDER BY 1",
            (bucket, bucket, start, end, bucket))
        return [[row[0]] + [round(v, 2) for v in row[1:]] for row in rows]

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return default if row is None else json.loads(row[0])

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(value)))
