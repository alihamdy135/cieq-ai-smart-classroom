"""SQLite WAL event ledger and durable transactional outbox."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .contracts import validate_event


class EventConflict(ValueError):
    pass


class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if self.path.parent != Path("."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Open and always close a read connection (sqlite's context manager does not close it)."""
        db = self.connect()
        try:
            yield db
        finally:
            db.close()

    def _initialize(self) -> None:
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL);
                INSERT INTO schema_version(version) SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);
                CREATE TABLE IF NOT EXISTS events(
                    device_id TEXT NOT NULL, event_id TEXT NOT NULL, event_type TEXT NOT NULL,
                    observed_at TEXT NOT NULL, source TEXT NOT NULL, payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL, acknowledged_at TEXT,
                    PRIMARY KEY(device_id, event_id));
                CREATE INDEX IF NOT EXISTS events_pending_idx ON events(acknowledged_at, observed_at);
                CREATE TABLE IF NOT EXISTS outbox(
                    device_id TEXT NOT NULL, event_id TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT, last_error TEXT, quarantined INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(device_id, event_id),
                    FOREIGN KEY(device_id,event_id) REFERENCES events(device_id,event_id) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS telemetry(device_id TEXT NOT NULL, event_id TEXT NOT NULL, observation_json TEXT NOT NULL, PRIMARY KEY(device_id,event_id));
                CREATE TABLE IF NOT EXISTS decisions(device_id TEXT NOT NULL, event_id TEXT NOT NULL, decision_json TEXT NOT NULL, PRIMARY KEY(device_id,event_id));
                CREATE TABLE IF NOT EXISTS feedback_cache(room_id TEXT NOT NULL, feedback_id TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY(room_id,feedback_id));
                CREATE TABLE IF NOT EXISTS settings(room_id TEXT PRIMARY KEY, version INTEGER NOT NULL, payload_json TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS commands(command_id TEXT PRIMARY KEY, room_id TEXT NOT NULL, expires_at TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL, ack_json TEXT);
                CREATE TABLE IF NOT EXISTS sync_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS model_registry(model_version TEXT PRIMARY KEY, approved INTEGER NOT NULL, sha256 TEXT NOT NULL, installed_at TEXT NOT NULL, path TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS device_health(device_id TEXT NOT NULL, event_id TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY(device_id,event_id));
            """)
            outbox_columns = {row[1] for row in db.execute("PRAGMA table_info(outbox)")}
            if "next_attempt_at" not in outbox_columns:
                db.execute("ALTER TABLE outbox ADD COLUMN next_attempt_at TEXT")
            command_columns = {row[1] for row in db.execute("PRAGMA table_info(commands)")}
            if "ack_json" not in command_columns:
                db.execute("ALTER TABLE commands ADD COLUMN ack_json TEXT")
            db.execute("UPDATE schema_version SET version=2")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def enqueue_event(self, event: dict[str, Any]) -> bool:
        validate_event(event)
        payload = json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self.transaction() as db:
            prior = db.execute("SELECT payload_sha256 FROM events WHERE device_id=? AND event_id=?", (event["device_id"], event["event_id"])).fetchone()
            if prior:
                if prior["payload_sha256"] != digest:
                    raise EventConflict("event_id already exists with a different payload")
                return False
            db.execute("INSERT INTO events(device_id,event_id,event_type,observed_at,source,payload_json,payload_sha256) VALUES(?,?,?,?,?,?,?)", (event["device_id"], event["event_id"], event["event_type"], event["observed_at"], event["source"], payload, digest))
            db.execute("INSERT INTO outbox(device_id,event_id) VALUES(?,?)", (event["device_id"], event["event_id"]))
            if event["event_type"] == "telemetry":
                db.execute("INSERT INTO telemetry(device_id,event_id,observation_json) VALUES(?,?,?)", (event["device_id"], event["event_id"], json.dumps(event["payload"]["observation"], allow_nan=False)))
            elif event["event_type"] == "decision":
                db.execute("INSERT INTO decisions(device_id,event_id,decision_json) VALUES(?,?,?)", (event["device_id"], event["event_id"], json.dumps(event["payload"], allow_nan=False)))
            elif event["event_type"] == "health":
                db.execute("INSERT INTO device_health(device_id,event_id,payload_json) VALUES(?,?,?)", (event["device_id"], event["event_id"], json.dumps(event["payload"], allow_nan=False)))
            return True

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("batch limit must be from 1 to 100")
        with self.connection() as db:
            now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            rows = db.execute("SELECT e.payload_json FROM events e JOIN outbox o USING(device_id,event_id) WHERE e.acknowledged_at IS NULL AND o.quarantined=0 AND (o.next_attempt_at IS NULL OR o.next_attempt_at<=?) ORDER BY e.observed_at LIMIT ?", (now, limit)).fetchall()
            return [json.loads(row["payload_json"]) for row in rows]

    def pending_count(self) -> int:
        with self.connection() as db:
            return int(db.execute("SELECT COUNT(*) FROM outbox o JOIN events e USING(device_id,event_id) WHERE e.acknowledged_at IS NULL AND o.quarantined=0").fetchone()[0])

    def acknowledge(self, accepted_ids: list[str], duplicate_ids: list[str]) -> None:
        ids = set(accepted_ids) | set(duplicate_ids)
        if not ids:
            return
        from datetime import datetime, timezone
        stamp = datetime.now(timezone.utc).isoformat()
        with self.transaction() as db:
            for event_id in ids:
                db.execute("UPDATE events SET acknowledged_at=? WHERE event_id=?", (stamp, event_id))
                db.execute("DELETE FROM outbox WHERE event_id=?", (event_id,))

    def record_attempt(self, event_ids: list[str], error: str | None = None, *, quarantine: bool = False) -> None:
        with self.transaction() as db:
            for event_id in event_ids:
                row = db.execute("SELECT attempts FROM outbox WHERE event_id=?", (event_id,)).fetchone()
                if row is None:
                    continue
                attempt = int(row["attempts"]) + 1
                delay = min(300.0, 2.0 ** min(attempt, 8)) * random.uniform(0.8, 1.2)
                next_attempt = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat().replace("+00:00", "Z")
                db.execute("UPDATE outbox SET attempts=?,next_attempt_at=?,last_error=?,quarantined=? WHERE event_id=?", (attempt, None if quarantine else next_attempt, error[:240] if error else None, int(quarantine), event_id))

    def integrity_check(self) -> str:
        with self.connection() as db:
            return str(db.execute("PRAGMA integrity_check").fetchone()[0])

    def remember_command(self, command: dict[str, Any], room_id: str) -> str:
        command_id = command["command_id"]
        payload = json.dumps(command, sort_keys=True, separators=(",", ":"), allow_nan=False)
        with self.transaction() as db:
            prior = db.execute("SELECT status,payload_json FROM commands WHERE command_id=?", (command_id,)).fetchone()
            if prior:
                if prior["payload_json"] != payload:
                    raise EventConflict("command_id already exists with a different payload")
                return str(prior["status"])
            db.execute("INSERT INTO commands(command_id,room_id,expires_at,status,payload_json) VALUES(?,?,?,?,?)", (command_id, room_id, command["expires_at"], "received", payload))
            return "received"

    def set_command_status(self, command_id: str, status: str, ack: dict[str, Any] | None = None) -> None:
        encoded = json.dumps(ack, sort_keys=True, separators=(",", ":"), allow_nan=False) if ack is not None else None
        with self.transaction() as db:
            db.execute("UPDATE commands SET status=?,ack_json=COALESCE(?,ack_json) WHERE command_id=?", (status, encoded, command_id))

    def pending_command_acks(self, limit: int = 25) -> list[tuple[str, dict[str, Any]]]:
        with self.connection() as db:
            rows = db.execute("SELECT command_id,ack_json FROM commands WHERE status='ack_pending' AND ack_json IS NOT NULL ORDER BY rowid LIMIT ?", (limit,)).fetchall()
        return [(str(row["command_id"]), json.loads(row["ack_json"])) for row in rows]

    def store_settings(self, room_id: str, version: int, payload: dict[str, Any]) -> bool:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        with self.transaction() as db:
            row = db.execute("SELECT version FROM settings WHERE room_id=?", (room_id,)).fetchone()
            if row is not None and int(row["version"]) > version:
                return False
            db.execute("INSERT INTO settings(room_id,version,payload_json,updated_at) VALUES(?,?,?,?) ON CONFLICT(room_id) DO UPDATE SET version=excluded.version,payload_json=excluded.payload_json,updated_at=excluded.updated_at", (room_id, version, encoded, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")))
            return True

    def get_settings(self, room_id: str) -> tuple[int, dict[str, Any]]:
        with self.connection() as db:
            row = db.execute("SELECT version,payload_json FROM settings WHERE room_id=?", (room_id,)).fetchone()
        return (int(row["version"]), json.loads(row["payload_json"])) if row else (0, {})

    def set_sync_state(self, key: str, value: str) -> None:
        with self.transaction() as db:
            db.execute("INSERT INTO sync_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_sync_state(self, key: str, default: str | None = None) -> str | None:
        with self.connection() as db:
            row = db.execute("SELECT value FROM sync_state WHERE key=?", (key,)).fetchone()
        return str(row["value"]) if row else default
