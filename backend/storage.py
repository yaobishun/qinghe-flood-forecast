"""SQLite unit of work. Timestamps in China Standard Time, scheduling in epoch seconds."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def one(db, sql, *args):
    row = db.execute(sql, args).fetchone()
    if row is None:
        raise HTTPException(404, "记录不存在")
    return dict(row)


def audit(db, actor, action, target, detail=""):
    db.execute(
        "INSERT INTO audits(at,actor,action,target,detail) VALUES(?,?,?,?,?)",
        (now(), actor, action, str(target), detail),
    )


def notify(db, key, kind, msg):
    db.execute("INSERT OR IGNORE INTO alerts VALUES(?,?,?,?)", (key, now(), kind, msg))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.open() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            )

            # Older runs used source for both replay and retry. Treat them as read-only.
            db.execute("BEGIN IMMEDIATE")
            fields = {row["name"] for row in db.execute("PRAGMA table_info(forecasts)")}
            if "purpose" not in fields:
                db.execute("ALTER TABLE forecasts ADD COLUMN purpose TEXT NOT NULL DEFAULT 'forecast' CHECK(purpose IN ('forecast','replay','retry'))")
                db.execute("UPDATE forecasts SET purpose='replay' WHERE source IS NOT NULL")

    @contextmanager
    def open(self, write=False):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def cached(self, user, key, operation, payload):
        with self.open() as db:
            row = db.execute(
                "SELECT * FROM requests WHERE actor=? AND key=?",
                (user["username"], key),
            ).fetchone()
            if row is not None:
                if row["digest"] != digest(dump([operation, payload])):
                    raise HTTPException(409, "请求键已被其他内容使用")
                return json.loads(row["result"])

    def write(self, user, key, operation, payload, func):
        actor = user["username"]
        fingerprint = digest(dump([operation, payload]))
        with self.open(True) as db:
            row = db.execute(
                "SELECT * FROM requests WHERE actor=? AND key=?", (actor, key)
            ).fetchone()
            if row:
                if row["digest"] != fingerprint:
                    raise HTTPException(409, "请求键已被其他内容使用")
                return json.loads(row["result"])
            result = func(db)
            db.execute(
                "INSERT INTO requests VALUES(?,?,?,?)",
                (actor, key, fingerprint, dump(result)),
            )
            return result
