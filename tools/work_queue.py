#!/usr/bin/env python3
"""Atomic SQLite-backed work queue for the 24/7 autonomous literature-audit worker.

Design:
  - Pure Python 3.10+ standard library only (`sqlite3`, WAL mode, zero external deps).
  - Idempotent on `key` (e.g. `doi:10.1001/...` or `slice:<slug>:<date>`) so parallel
    workers never duplicate work.
  - Atomic lease / heartbeat / complete / fail / expired-lease reclamation using
    `BEGIN IMMEDIATE` transactions.
  - Default database path: `~/.local/state/audit-worker/work_queue.sqlite`
    (overridable via `AUDIT_WORKER_STATE_DIR` or `--db`).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

DEFAULT_STATE_DIR = Path(
    os.environ.get(
        "AUDIT_WORKER_STATE_DIR",
        str(Path.home() / ".local" / "state" / "audit-worker"),
    )
)
DEFAULT_DB_PATH = DEFAULT_STATE_DIR / "work_queue.sqlite"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS work_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_type TEXT NOT NULL,
    key TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 50,
    status TEXT NOT NULL DEFAULT 'queued',
    worker_id TEXT,
    lease_expires_at REAL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    result_json TEXT,
    last_error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_work_items_status_prio
    ON work_items (status, priority DESC, created_at ASC, id ASC);

CREATE INDEX IF NOT EXISTS idx_work_items_lease
    ON work_items (status, lease_expires_at);
"""


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    payload_raw = d.pop("payload_json", "{}")
    result_raw = d.pop("result_json", None)
    try:
        d["payload"] = json.loads(payload_raw) if payload_raw else {}
    except json.JSONDecodeError:
        d["payload"] = {"raw": payload_raw}
    if result_raw is not None:
        try:
            d["result"] = json.loads(result_raw)
        except json.JSONDecodeError:
            d["result"] = {"raw": result_raw}
    else:
        d["result"] = None
    return d


class WorkQueue:
    """Atomic, WAL-backed SQLite work queue with idempotent keys and leases."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            isolation_level=None,  # explicit BEGIN IMMEDIATE control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=15000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(SCHEMA_SQL)
        finally:
            conn.close()

    def enqueue(
        self,
        item_type: str,
        key: str,
        payload: dict[str, Any] | None = None,
        priority: int = 50,
        max_attempts: int = 3,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Idempotently enqueue a work item keyed by `key`."""
        ts = time.time() if now is None else float(now)
        payload_json = json.dumps(payload or {}, sort_keys=True, ensure_ascii=False)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO work_items
                    (item_type, key, payload_json, priority, status, max_attempts, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
                """,
                (item_type, key, payload_json, int(priority), int(max_attempts), ts, ts),
            )
            inserted = cur.rowcount == 1
            row = conn.execute(
                "SELECT id, key, item_type, status, priority FROM work_items WHERE key = ?",
                (key,),
            ).fetchone()
            conn.execute("COMMIT;")
            return {
                "inserted": inserted,
                "id": int(row["id"]),
                "key": str(row["key"]),
                "item_type": str(row["item_type"]),
                "status": str(row["status"]),
                "priority": int(row["priority"]),
            }
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def _requeue_expired_in_tx(self, conn: sqlite3.Connection, ts: float) -> int:
        cur1 = conn.execute(
            """
            UPDATE work_items
            SET status = 'queued',
                worker_id = NULL,
                lease_expires_at = NULL,
                last_error = COALESCE(last_error, 'lease_expired'),
                updated_at = ?
            WHERE status = 'leased'
              AND lease_expires_at IS NOT NULL
              AND lease_expires_at <= ?
              AND attempts < max_attempts
            """,
            (ts, ts),
        )
        cur2 = conn.execute(
            """
            UPDATE work_items
            SET status = 'failed',
                worker_id = NULL,
                lease_expires_at = NULL,
                last_error = 'max_attempts_exceeded_after_lease_expiry',
                updated_at = ?
            WHERE status = 'leased'
              AND lease_expires_at IS NOT NULL
              AND lease_expires_at <= ?
              AND attempts >= max_attempts
            """,
            (ts, ts),
        )
        return cur1.rowcount + cur2.rowcount

    def requeue_expired(self, now: float | None = None) -> int:
        """Reclaim all expired leases, returning count of requeued/failed items."""
        ts = time.time() if now is None else float(now)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            count = self._requeue_expired_in_tx(conn, ts)
            conn.execute("COMMIT;")
            return count
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def lease(
        self,
        worker_id: str,
        lease_seconds: int = 1800,
        item_types: list[str] | tuple[str, ...] | None = None,
        now: float | None = None,
    ) -> dict[str, Any] | None:
        """Atomically reclaim expired leases and lease the highest-priority queued item."""
        ts = time.time() if now is None else float(now)
        expires_at = ts + float(lease_seconds)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            self._requeue_expired_in_tx(conn, ts)
            if item_types:
                placeholders = ",".join("?" for _ in item_types)
                row = conn.execute(
                    f"""
                    SELECT * FROM work_items
                    WHERE status = 'queued' AND item_type IN ({placeholders})
                    ORDER BY priority DESC, created_at ASC, id ASC
                    LIMIT 1
                    """,
                    tuple(item_types),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM work_items
                    WHERE status = 'queued'
                    ORDER BY priority DESC, created_at ASC, id ASC
                    LIMIT 1
                    """
                ).fetchone()
            if row is None:
                conn.execute("COMMIT;")
                return None

            item_id = int(row["id"])
            conn.execute(
                """
                UPDATE work_items
                SET status = 'leased',
                    worker_id = ?,
                    lease_expires_at = ?,
                    attempts = attempts + 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (worker_id, expires_at, ts, item_id),
            )
            updated = conn.execute(
                "SELECT * FROM work_items WHERE id = ?", (item_id,)
            ).fetchone()
            conn.execute("COMMIT;")
            return _row_to_dict(updated)
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def heartbeat(
        self,
        item_id: int,
        worker_id: str,
        lease_seconds: int = 1800,
        now: float | None = None,
    ) -> bool:
        """Extend the lease for an item currently held by `worker_id`."""
        ts = time.time() if now is None else float(now)
        expires_at = ts + float(lease_seconds)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                UPDATE work_items
                SET lease_expires_at = ?, updated_at = ?
                WHERE id = ? AND status = 'leased' AND worker_id = ?
                """,
                (expires_at, ts, int(item_id), worker_id),
            )
            conn.execute("COMMIT;")
            return cur.rowcount == 1
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def complete(
        self,
        item_id: int,
        result: dict[str, Any] | None = None,
        worker_id: str | None = None,
        now: float | None = None,
    ) -> bool:
        """Mark a leased item as completed and persist its JSON result."""
        ts = time.time() if now is None else float(now)
        result_json = json.dumps(result or {}, sort_keys=True, ensure_ascii=False)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            if worker_id is not None:
                cur = conn.execute(
                    """
                    UPDATE work_items
                    SET status = 'completed',
                        result_json = ?,
                        lease_expires_at = NULL,
                        updated_at = ?
                    WHERE id = ? AND status = 'leased' AND worker_id = ?
                    """,
                    (result_json, ts, int(item_id), worker_id),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE work_items
                    SET status = 'completed',
                        result_json = ?,
                        lease_expires_at = NULL,
                        updated_at = ?
                    WHERE id = ? AND status IN ('leased', 'queued')
                    """,
                    (result_json, ts, int(item_id)),
                )
            conn.execute("COMMIT;")
            return cur.rowcount == 1
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def fail(
        self,
        item_id: int,
        error: str,
        retry: bool = True,
        worker_id: str | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Record failure on a leased item; requeue if `retry` and attempts remain."""
        ts = time.time() if now is None else float(now)
        err_str = str(error)[:4000]
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT id, status, worker_id, attempts, max_attempts FROM work_items WHERE id = ?",
                (int(item_id),),
            ).fetchone()
            if row is None:
                conn.execute("COMMIT;")
                return {"updated": False, "status": "missing"}
            if worker_id is not None and row["worker_id"] != worker_id:
                conn.execute("COMMIT;")
                return {"updated": False, "status": str(row["status"])}

            next_status = (
                "queued"
                if retry and int(row["attempts"]) < int(row["max_attempts"])
                else "failed"
            )
            conn.execute(
                """
                UPDATE work_items
                SET status = ?,
                    worker_id = NULL,
                    lease_expires_at = NULL,
                    last_error = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (next_status, err_str, ts, int(item_id)),
            )
            conn.execute("COMMIT;")
            return {
                "updated": True,
                "id": int(item_id),
                "status": next_status,
                "attempts": int(row["attempts"]),
                "max_attempts": int(row["max_attempts"]),
            }
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def get(self, item_id: int) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM work_items WHERE id = ?", (int(item_id),)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None
        finally:
            conn.close()

    def get_by_key(self, key: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM work_items WHERE key = ?", (key,)
            ).fetchone()
            return _row_to_dict(row) if row is not None else None
        finally:
            conn.close()

    def stats(self, now: float | None = None) -> dict[str, Any]:
        """Return queue counts by status, item_type, and expired lease count."""
        ts = time.time() if now is None else float(now)
        conn = self._connect()
        try:
            by_status = {
                "queued": 0,
                "leased": 0,
                "completed": 0,
                "failed": 0,
            }
            for row in conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM work_items GROUP BY status"
            ):
                by_status[str(row["status"])] = int(row["cnt"])

            by_type: dict[str, int] = {}
            for row in conn.execute(
                "SELECT item_type, COUNT(*) AS cnt FROM work_items GROUP BY item_type"
            ):
                by_type[str(row["item_type"])] = int(row["cnt"])

            exp_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM work_items
                WHERE status = 'leased'
                  AND lease_expires_at IS NOT NULL
                  AND lease_expires_at <= ?
                """,
                (ts,),
            ).fetchone()
            expired_leases = int(exp_row["cnt"]) if exp_row else 0
            total = sum(by_status.values())
            return {
                "db_path": str(self.db_path),
                "total": total,
                "by_status": by_status,
                "by_type": by_type,
                "expired_leases": expired_leases,
            }
        finally:
            conn.close()


# Module-level convenience wrappers backed by the default DB path
def enqueue(
    item_type: str,
    key: str,
    payload: dict[str, Any] | None = None,
    priority: int = 50,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    return WorkQueue(db_path).enqueue(item_type, key, payload, priority=priority)


def lease(
    worker_id: str,
    lease_seconds: int = 1800,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    return WorkQueue(db_path).lease(worker_id, lease_seconds=lease_seconds)


def heartbeat(
    item_id: int,
    worker_id: str,
    lease_seconds: int = 1800,
    db_path: str | Path | None = None,
) -> bool:
    return WorkQueue(db_path).heartbeat(item_id, worker_id, lease_seconds=lease_seconds)


def complete(
    item_id: int,
    result: dict[str, Any] | None = None,
    db_path: str | Path | None = None,
) -> bool:
    return WorkQueue(db_path).complete(item_id, result=result)


def fail(
    item_id: int,
    error: str,
    retry: bool = True,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    return WorkQueue(db_path).fail(item_id, error, retry=retry)


def requeue_expired(db_path: str | Path | None = None) -> int:
    return WorkQueue(db_path).requeue_expired()


def stats(db_path: str | Path | None = None) -> dict[str, Any]:
    return WorkQueue(db_path).stats()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Atomic SQLite work queue CLI")
    ap.add_argument("--db", default=None, help="Path to work_queue.sqlite")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Show queue statistics")
    sub.add_parser("requeue-expired", help="Reclaim expired leases")

    p_enq = sub.add_parser("enqueue", help="Enqueue a single item")
    p_enq.add_argument("--type", required=True, dest="item_type")
    p_enq.add_argument("--key", required=True)
    p_enq.add_argument("--payload", default="{}")
    p_enq.add_argument("--priority", type=int, default=50)

    args = ap.parse_args(argv)
    wq = WorkQueue(args.db)
    if args.cmd == "stats":
        print(json.dumps(wq.stats(), indent=2))
        return 0
    if args.cmd == "requeue-expired":
        n = wq.requeue_expired()
        print(json.dumps({"reclaimed": n}))
        return 0
    if args.cmd == "enqueue":
        res = wq.enqueue(
            args.item_type,
            args.key,
            json.loads(args.payload),
            priority=args.priority,
        )
        print(json.dumps(res, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
