"""Local aggregate samples and threshold state shared by all interfaces."""
from contextlib import contextmanager
import math
import os
import sqlite3
import time

from . import storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    provider TEXT, name TEXT, unit TEXT, bucket INTEGER, sampled REAL, value REAL,
    PRIMARY KEY (provider, name, unit, bucket)
);
CREATE TABLE IF NOT EXISTS thresholds (
    provider TEXT, name TEXT, sampled REAL, reset_at REAL, value REAL, seen INTEGER,
    PRIMARY KEY (provider, name)
);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY, provider TEXT, name TEXT, event TEXT, sampled REAL
);
CREATE TABLE IF NOT EXISTS forecast_samples (
    provider TEXT, name TEXT, bucket INTEGER, sampled REAL, value REAL, reset_at REAL,
    PRIMARY KEY (provider, name, bucket)
);
CREATE INDEX IF NOT EXISTS samples_time ON samples(sampled);
"""


def retention(settings):
    value = settings.get("retention_days")
    return value if type(value) is int and 0 <= value <= 365 else 30


def history_path():
    return storage.xdg("XDG_STATE_HOME", "~/.local/state") / "tst-pulse" / "history.sqlite3"


class History:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connection(self, create=False):
        if not create and not self.path.is_file():
            yield None
            return
        storage.private_dir(self.path.parent)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.fchmod(fd, 0o600)
        os.close(fd)
        db = sqlite3.connect(self.path, timeout=2)
        try:
            db.execute("PRAGMA secure_delete = ON")
            if create or not db.execute("SELECT 1 FROM sqlite_master WHERE name='forecast_samples'").fetchone():
                db.executescript(SCHEMA)
            with db:
                yield db
        finally:
            db.close()

    def record(self, key, snapshot, sampled, days, alerts):
        if not (days or alerts):
            return
        with self.connection(create=True) as db:
            for row in snapshot.windows:
                if row.used is None:
                    continue
                if days:
                    self.sample(db, key, row.name, "percent", sampled, row.used)
                    if row.reset_at:
                        db.execute("INSERT OR REPLACE INTO forecast_samples VALUES (?,?,?,?,?,?)",
                                   (key, row.name, int(sampled // 300), sampled, row.used, row.reset_at))
                if alerts:
                    self.observe(db, key, row.name, sampled, row.used, row.reset_at)
            if days:
                for row in snapshot.metrics:
                    if row.value is not None:
                        self.sample(db, key, row.name, row.unit, sampled, row.value)
                db.execute("DELETE FROM samples WHERE sampled < ?", (sampled - days * 86400,))
            db.execute("DELETE FROM forecast_samples WHERE sampled < ?", (sampled - 7200,))
            db.execute("DELETE FROM notices WHERE sampled < ?", (sampled - 86400,))

    @staticmethod
    def sample(db, key, name, unit, sampled, value):
        db.execute(
            """INSERT INTO samples VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(provider, name, unit, bucket) DO UPDATE SET sampled=excluded.sampled, value=excluded.value
               WHERE excluded.sampled >= samples.sampled""",
            (key, name, unit, math.floor(sampled / 300), sampled, value),
        )

    @staticmethod
    def observe(db, key, name, sampled, value, reset):
        previous = db.execute("SELECT sampled, reset_at, value, seen FROM thresholds WHERE provider=? AND name=?",
                              (key, name)).fetchone()
        reached = sum(1 << i for i, level in enumerate((75, 90, 100)) if value >= level)
        seen = reached
        if previous:
            last_sample, last_reset, last_value, seen = previous
            if sampled <= last_sample:
                return
            reset_seen = last_reset is not None and sampled >= last_reset and (
                (reset is not None and reset > sampled) or (reset is None and value < last_value)
            )
            if reset_seen:
                db.execute("INSERT INTO notices(provider,name,event,sampled) VALUES (?,?,?,?)",
                           (key, name, "reset", sampled))
                seen = 0
            for i, level in enumerate((75, 90, 100)):
                if reached & ~seen & (1 << i):
                    db.execute("INSERT INTO notices(provider,name,event,sampled) VALUES (?,?,?,?)",
                               (key, name, str(level), sampled))
            seen |= reached
        db.execute("INSERT OR REPLACE INTO thresholds VALUES (?,?,?,?,?,?)", (key, name, sampled, reset, value, seen))

    def prune(self, days, now=None):
        now = time.time() if now is None else now
        with self.connection() as db:
            if db is not None:
                db.execute("DELETE FROM samples WHERE sampled < ?", (now - days * 86400,))

    def clear(self):
        with self.connection() as db:
            if db is not None:
                db.execute("DELETE FROM samples")
                db.execute("DELETE FROM forecast_samples")

    def take_notices(self, enabled, now=None):
        if not self.path.is_file():
            return []
        now = time.time() if now is None else now
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            records = db.execute("SELECT provider,name,event,sampled FROM notices ORDER BY id").fetchall()
            if records:
                db.execute("DELETE FROM notices")
        return [(key, name, event) for key, name, event, sampled in records if key in enabled and now - sampled < 86400]

    def forecast_points(self, key, now):
        with self.connection() as db:
            if db is None:
                return {}
            rows = db.execute("""SELECT name,sampled,value,reset_at FROM forecast_samples
                               WHERE provider=? AND sampled BETWEEN ? AND ? ORDER BY sampled""",
                              (key, now - 5400, now))
            result = {}
            for name, sampled, value, reset in rows:
                result.setdefault(name, []).append((sampled, value, reset))
            return result

    def series(self, key, days, now=None):
        now = time.time() if now is None else now
        start = now - days * 86400
        with self.connection() as db:
            if db is None:
                return []
            # Return at most one sample per series per chart column.
            rows = db.execute(
                """SELECT name,unit,CAST((sampled-?)*159/? AS INTEGER),MAX(sampled),value
                   FROM samples WHERE provider=? AND sampled BETWEEN ? AND ?
                   GROUP BY 1,2,3 ORDER BY 1,2,3""",
                (start, days * 86400, key, start, now),
            )
            return make_series(rows)


def make_series(rows):
    series = {}
    for name, unit, position, _sampled, value in rows:
        series.setdefault((name, unit), []).append([position / 159, value])
    return [{"name": name, "unit": unit, "points": points, "peak": max(y for _, y in points)}
            for (name, unit), points in series.items()]
