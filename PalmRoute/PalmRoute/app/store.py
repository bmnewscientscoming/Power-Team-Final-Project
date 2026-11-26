"""Permanent workspace records. Sample data is always read from its original CSV."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from uuid import uuid4
from datetime import datetime, timezone
from src.config import ROOT
from src.audit import LOG
from src.engine import Batch

DB = ROOT / "outputs" / "workspace.sqlite3"


@contextmanager
def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=15)
    try:
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS costs (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE,
                  payload TEXT NOT NULL, confirmed_by TEXT, confirmed_at TEXT);
            """)
            yield db
    finally:
        db.close()


def batches():
    with connection() as db:
        return {
            key: Batch(**json.loads(payload))
            for key, payload in db.execute(
                "SELECT id,payload FROM batches ORDER BY rowid"
            )
        }


def save_batch(batch):
    with connection() as db:
        db.execute(
            "INSERT INTO batches VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
            (batch.batch_id, json.dumps(asdict(batch))),
        )


def all_costs():
    with connection() as db:
        return {
            key: json.loads(value)
            for key, value in db.execute("SELECT id,payload FROM costs")
        }


def costs(key):
    with connection() as db:
        row = db.execute("SELECT payload FROM costs WHERE id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {}


def apply_costs(key, values):
    with connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO costs VALUES (?,?)", (key, json.dumps(values))
        )


def snapshot(batch, cfg, result, hashes, operator):
    return dict(
        inputs=asdict(batch),
        config=cfg.as_dict(),
        result=result,
        data_hashes=hashes,
        operator=operator,
    )


def fingerprint(snapshot):
    return sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def save(snapshot):
    stamp = fingerprint(snapshot)
    with connection() as db:
        data = dict(snapshot, ts=datetime.now(timezone.utc).isoformat())
        db.execute(
            "INSERT OR IGNORE INTO history(id,fingerprint,payload) VALUES (?,?,?)",
            (uuid4().hex[:12], stamp, json.dumps(data)),
        )
        return db.execute(
            "SELECT id FROM history WHERE fingerprint=?", (stamp,)
        ).fetchone()[0]


def confirm(record_id, operator):
    with connection() as db:
        row = db.execute(
            "SELECT payload FROM history WHERE id=?", (record_id,)
        ).fetchone()
        if row and json.loads(row[0])["result"]["outcome"] == "SHIP":
            db.execute(
                "UPDATE history SET confirmed_by=?,confirmed_at=? WHERE id=? AND confirmed_at IS NULL",
                (operator, datetime.now(timezone.utc).isoformat(), record_id),
            )


def history():
    with connection() as db:
        rows = [
            dict(json.loads(p), id=k, fingerprint=f, confirmed_by=c, confirmed_at=t)
            for k, f, p, c, t in db.execute(
                "SELECT id,fingerprint,payload,confirmed_by,confirmed_at FROM history"
            )
        ]
    # Older dashboard or CLI saves remain visible when an existing audit file is present.
    legacy = {}
    if LOG.exists():
        for line in LOG.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            key = event["record_id"]
            if event["event"] == "decision":
                legacy[key] = dict(
                    event,
                    id=key,
                    result=event,
                    operator="Legacy audit",
                    confirmed_by=None,
                )
            elif key in legacy and event["event"] == "operator_confirmation":
                legacy[key].update(
                    confirmed_by=event["operator"], confirmed_at=event["ts"]
                )
    return sorted(rows + list(legacy.values()), key=lambda r: r["ts"], reverse=True)
