from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    cik INTEGER,
    ticker TEXT,
    company_name TEXT,
    currency TEXT NOT NULL DEFAULT 'USD',
    forms_json TEXT NOT NULL DEFAULT '["10-K","10-Q","8-K"]',
    run_python_forensics INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'queued',
    verdict TEXT,
    executive_summary TEXT,
    headline_revenue REAL,
    headline_yoy_pct REAL,
    headline_op_margin_pct REAL,
    headline_net_margin_pct REAL,
    red_flag_count INTEGER NOT NULL DEFAULT 0,
    payload_json TEXT NOT NULL DEFAULT '{}',
    render_card_json TEXT,
    error_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_analyses_ticker ON analyses (ticker);

CREATE TABLE IF NOT EXISTS analysis_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (analysis_id) REFERENCES analyses (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_analysis_events_aid ON analysis_events (analysis_id, seq);
"""


class AnalysisStore:
    """Thread-safe SQLite WAL store for SEC tear sheets and SSE trace events."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.executescript(SCHEMA_SQL)
        conn.commit()
        self._conn = conn
        self.recover_interrupted_analyses()

    def recover_interrupted_analyses(self) -> int:
        """Mark any leftover queued/running analyses from a crashed process as failed."""
        now = utc_now_iso()
        err_obj = {
            "status": 503,
            "code": "server_restart",
            "detail": "Interrupted by server restart",
            "message": "Interrupted by server restart",
        }
        err_json = json.dumps(err_obj)
        event_data_json = json.dumps({"error": err_obj})
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                "SELECT id FROM analyses WHERE status IN ('queued', 'running')"
            ).fetchall()
            if not rows:
                return 0
            cursor = conn.execute(
                """
                UPDATE analyses
                SET status = 'failed',
                    error_json = ?,
                    updated_at = ?,
                    completed_at = COALESCE(completed_at, ?)
                WHERE status IN ('queued', 'running')
                """,
                (err_json, now, now),
            )
            for row in rows:
                conn.execute(
                    """
                    INSERT INTO analysis_events (
                        analysis_id, event_type, stage, message, data_json, created_at
                    ) VALUES (?, 'failed', 'error', ?, ?, ?)
                    """,
                    (row["id"], "Interrupted by server restart", event_data_json, now),
                )
            conn.commit()
            return cursor.rowcount

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("SQLite database connection is closed")
        return self._conn

    def health_check(self) -> bool:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def checkpoint_and_fsync(self) -> None:
        """Flush WAL frames so durable B3IQ volumes survive container restarts cleanly."""
        with self._lock:
            if self._conn is None:
                return
            try:
                self._conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
            except sqlite3.Error:
                pass
            try:
                fd = os.open(str(self.db_path), os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError:
                pass

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                except sqlite3.Error:
                    pass
                self._conn.close()
                self._conn = None

    def create_analysis(
        self,
        *,
        analysis_id: str,
        query: str,
        forms: list[str],
        currency: str,
        run_python_forensics: bool,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                INSERT INTO analyses (
                    id, query, currency, forms_json, run_python_forensics,
                    status, payload_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'queued', '{}', ?, ?)
                """,
                (
                    analysis_id,
                    query,
                    currency,
                    json.dumps(forms),
                    1 if run_python_forensics else 0,
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_analysis(analysis_id) or {}

    def update_status(
        self,
        analysis_id: str,
        *,
        status: str,
        cik: int | None = None,
        ticker: str | None = None,
        company_name: str | None = None,
        error: dict[str, Any] | None = None,
    ) -> None:
        now = utc_now_iso()
        completed_at = now if status in {"completed", "failed"} else None
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                UPDATE analyses
                SET status = ?,
                    cik = COALESCE(?, cik),
                    ticker = COALESCE(?, ticker),
                    company_name = COALESCE(?, company_name),
                    error_json = COALESCE(?, error_json),
                    updated_at = ?,
                    completed_at = COALESCE(?, completed_at)
                WHERE id = ?
                """,
                (
                    status,
                    cik,
                    ticker,
                    company_name,
                    json.dumps(error) if error is not None else None,
                    now,
                    completed_at,
                    analysis_id,
                ),
            )
            conn.commit()

    def save_completed_analysis(
        self,
        analysis_id: str,
        *,
        cik: int,
        ticker: str,
        company_name: str,
        verdict: str,
        executive_summary: str,
        kpis: dict[str, Any],
        red_flag_count: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                UPDATE analyses
                SET status = 'completed',
                    cik = ?,
                    ticker = ?,
                    company_name = ?,
                    verdict = ?,
                    executive_summary = ?,
                    headline_revenue = ?,
                    headline_yoy_pct = ?,
                    headline_op_margin_pct = ?,
                    headline_net_margin_pct = ?,
                    red_flag_count = ?,
                    payload_json = ?,
                    error_json = NULL,
                    updated_at = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
                    cik,
                    ticker,
                    company_name,
                    verdict,
                    executive_summary,
                    kpis.get("revenue_display"),
                    kpis.get("yoy_revenue_growth_pct"),
                    kpis.get("operating_margin_pct"),
                    kpis.get("net_margin_pct"),
                    red_flag_count,
                    json.dumps(payload),
                    now,
                    now,
                    analysis_id,
                ),
            )
            conn.commit()
        self.checkpoint_and_fsync()
        return self.get_analysis(analysis_id) or {}

    def save_render_card(self, analysis_id: str, render_card: dict[str, Any]) -> None:
        now = utc_now_iso()
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                UPDATE analyses
                SET render_card_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(render_card), now, analysis_id),
            )
            conn.commit()
        self.checkpoint_and_fsync()

    def append_event(
        self,
        analysis_id: str,
        *,
        event_type: str,
        stage: str,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        payload = data or {}
        with self._lock:
            conn = self._require_conn()
            cursor = conn.execute(
                """
                INSERT INTO analysis_events (
                    analysis_id, event_type, stage, message, data_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (analysis_id, event_type, stage, message, json.dumps(payload), now),
            )
            seq = int(cursor.lastrowid)
            conn.commit()
        return {
            "seq": seq,
            "analysis_id": analysis_id,
            "event_type": event_type,
            "stage": stage,
            "message": message,
            "data": payload,
            "created_at": now,
        }

    def list_events(self, analysis_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT seq, analysis_id, event_type, stage, message, data_json, created_at
                FROM analysis_events
                WHERE analysis_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (analysis_id, after_seq),
            ).fetchall()
        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                data = json.loads(row["data_json"])
            except ValueError:
                data = {}
            events.append(
                {
                    "seq": row["seq"],
                    "analysis_id": row["analysis_id"],
                    "event_type": row["event_type"],
                    "stage": row["stage"],
                    "message": row["message"],
                    "data": data,
                    "created_at": row["created_at"],
                }
            )
        return events

    def list_analyses(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT id, query, cik, ticker, company_name, currency, forms_json,
                       run_python_forensics, status, verdict, executive_summary,
                       headline_revenue, headline_yoy_pct, headline_op_margin_pct,
                       headline_net_margin_pct, red_flag_count, render_card_json,
                       error_json, created_at, updated_at, completed_at
                FROM analyses
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, min(200, limit)),),
            ).fetchall()
        return [self._row_to_summary(row) for row in rows]

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT * FROM analyses WHERE id = ?",
                (analysis_id,),
            ).fetchone()
        if row is None:
            return None
        summary = self._row_to_summary(row)
        try:
            payload = json.loads(row["payload_json"]) if row["payload_json"] else {}
        except ValueError:
            payload = {}
        summary["payload"] = payload
        summary["events"] = self.list_events(analysis_id)
        return summary

    def delete_analysis(self, analysis_id: str) -> bool:
        with self._lock:
            conn = self._require_conn()
            cursor = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
            conn.commit()
            return cursor.rowcount > 0

    def _row_to_summary(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            forms = json.loads(row["forms_json"]) if row["forms_json"] else []
        except ValueError:
            forms = []
        try:
            render_card = json.loads(row["render_card_json"]) if row["render_card_json"] else None
        except ValueError:
            render_card = None
        try:
            error = json.loads(row["error_json"]) if row["error_json"] else None
        except ValueError:
            error = None
        return {
            "id": row["id"],
            "query": row["query"],
            "cik": row["cik"],
            "ticker": row["ticker"],
            "company_name": row["company_name"],
            "currency": row["currency"],
            "forms": forms,
            "run_python_forensics": bool(row["run_python_forensics"]),
            "status": row["status"],
            "verdict": row["verdict"],
            "executive_summary": row["executive_summary"],
            "headline_revenue": row["headline_revenue"],
            "headline_yoy_pct": row["headline_yoy_pct"],
            "headline_op_margin_pct": row["headline_op_margin_pct"],
            "headline_net_margin_pct": row["headline_net_margin_pct"],
            "red_flag_count": row["red_flag_count"],
            "render_card": render_card,
            "error": error,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }
