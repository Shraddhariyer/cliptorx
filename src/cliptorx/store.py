"""Local SQLite job, clip, and stage-checkpoint persistence for resume, status, and Web Studio."""

from __future__ import annotations

import ctypes
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import migration
from .common import DATA_DIR

STALE_LEGACY_JOB_SEC = 900.0  # 15 min fallback window for legacy rows without a recorded PID


def _is_pid_alive(pid: int) -> bool:
    """Return True if OS process `pid` is currently running."""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED => process exists
        try:
            exit_code = ctypes.c_ulong(0)
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return bool(ok and exit_code.value == 259)  # STILL_ACTIVE == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def default_db_path(data_dir: Path | None = None) -> Path:
    d = data_dir or DATA_DIR
    d.mkdir(parents=True, exist_ok=True)
    migration.auto_migrate_if_needed(d)
    return d / "cliptorx.db"


class JobStore:
    """Thread-safe SQLite store tracking jobs, checkpoints, cancellations, and clip outcomes."""

    def __init__(self, db_path: Path | None = None, data_dir: Path | None = None) -> None:
        self.path = Path(db_path) if db_path else default_db_path(data_dir)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    fingerprint TEXT,
                    project_dir TEXT,
                    status TEXT NOT NULL,
                    stage TEXT,
                    mode TEXT,
                    title TEXT,
                    error TEXT,
                    cancelled INTEGER NOT NULL DEFAULT 0,
                    pid INTEGER,
                    config_json TEXT,
                    spec_json TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoints (
                    job_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (job_id, stage)
                );
                CREATE TABLE IF NOT EXISTS clips (
                    job_id TEXT NOT NULL,
                    clip_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    file TEXT,
                    qa_passed INTEGER,
                    qa_score INTEGER,
                    meta_json TEXT,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (job_id, clip_id)
                );
                """
            )
            cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(jobs)").fetchall()}
            if "pid" not in cols:
                self._conn.execute("ALTER TABLE jobs ADD COLUMN pid INTEGER")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_job(
        self,
        source: str,
        project_dir: str | Path | None = None,
        fingerprint: str | None = None,
        mode: str = "auto",
        title: str | None = None,
        cfg: dict[str, Any] | None = None,
        spec: dict[str, Any] | None = None,
        job_id: str | None = None,
    ) -> str:
        jid = job_id or uuid.uuid4().hex[:12]
        now = time.time()
        cur_pid = os.getpid()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (
                    job_id, source, fingerprint, project_dir, status, stage, mode, title,
                    error, cancelled, pid, config_json, spec_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'queued', 'init', ?, ?, NULL, 0, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    project_dir=COALESCE(excluded.project_dir, jobs.project_dir),
                    status='running',
                    error=NULL,
                    cancelled=0,
                    pid=excluded.pid,
                    updated_at=excluded.updated_at
                """,
                (
                    jid,
                    source,
                    fingerprint,
                    str(project_dir) if project_dir else None,
                    mode,
                    title,
                    cur_pid,
                    json.dumps(cfg or {}, default=str),
                    json.dumps(spec, default=str) if spec else None,
                    now,
                    now,
                ),
            )
            self._conn.commit()
        return jid

    def update_status(
        self,
        job_id: str,
        status: str,
        stage: str | None = None,
        project_dir: str | Path | None = None,
        title: str | None = None,
        error: str | None = None,
    ) -> None:
        now = time.time()
        active_pid = os.getpid() if status in ("running", "queued", "cancelling") else None
        with self._lock:
            cur = self._conn.execute("SELECT stage, project_dir, title FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not cur:
                return
            self._conn.execute(
                """
                UPDATE jobs SET status=?, stage=?, project_dir=?, title=?, error=?, pid=?, updated_at=?
                WHERE job_id=?
                """,
                (
                    status,
                    stage if stage is not None else cur["stage"],
                    str(project_dir) if project_dir is not None else cur["project_dir"],
                    title if title is not None else cur["title"],
                    error,
                    active_pid,
                    now,
                    job_id,
                ),
            )
            self._conn.commit()

    def request_cancel(self, job_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE jobs SET cancelled=1, status='cancelling', updated_at=? WHERE job_id=?",
                (time.time(), job_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT cancelled FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            return bool(row and row["cancelled"])

    def save_checkpoint(self, job_id: str, stage: str, payload: dict[str, Any]) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO checkpoints (job_id, stage, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(job_id, stage) DO UPDATE SET
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (job_id, stage, json.dumps(payload, default=str), now),
            )
            self._conn.execute("UPDATE jobs SET stage=?, updated_at=? WHERE job_id=?", (stage, now, job_id))
            self._conn.commit()

    def load_checkpoint(self, job_id: str, stage: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM checkpoints WHERE job_id=? AND stage=?",
                (job_id, stage),
            ).fetchone()
            if not row:
                return None
            return json.loads(row["payload_json"])

    def upsert_clip(
        self,
        job_id: str,
        clip_id: str,
        status: str,
        file: str | None = None,
        qa_passed: bool | None = None,
        qa_score: int | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO clips (job_id, clip_id, status, file, qa_passed, qa_score, meta_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id, clip_id) DO UPDATE SET
                    status=excluded.status,
                    file=COALESCE(excluded.file, clips.file),
                    qa_passed=COALESCE(excluded.qa_passed, clips.qa_passed),
                    qa_score=COALESCE(excluded.qa_score, clips.qa_score),
                    meta_json=COALESCE(excluded.meta_json, clips.meta_json),
                    updated_at=excluded.updated_at
                """,
                (
                    job_id,
                    clip_id,
                    status,
                    file,
                    None if qa_passed is None else int(qa_passed),
                    qa_score,
                    json.dumps(meta, default=str) if meta else None,
                    now,
                ),
            )
            self._conn.commit()

    def reconcile_stale_jobs(self, stale_after_sec: float = STALE_LEGACY_JOB_SEC) -> list[str]:
        """Detect orphaned/killed running jobs and transition them to 'interrupted' or 'cancelled'."""
        now = time.time()
        reconciled: list[str] = []
        with self._lock:
            rows = self._conn.execute(
                "SELECT job_id, status, cancelled, pid, error, updated_at FROM jobs "
                "WHERE status IN ('running', 'queued', 'cancelling')"
            ).fetchall()
            for r in rows:
                pid_val = r["pid"]
                if pid_val is not None:
                    worker_dead = not _is_pid_alive(int(pid_val))
                else:
                    worker_dead = (now - float(r["updated_at"] or 0.0)) >= float(stale_after_sec)
                if not worker_dead:
                    continue
                is_canc = bool(r["cancelled"])
                new_status = "cancelled" if is_canc else "interrupted"
                default_err = (
                    "Job cancelled"
                    if is_canc
                    else (
                        f"Worker process {pid_val} exited before completion (resumable)"
                        if pid_val is not None
                        else "Stale running job marked interrupted (resumable)"
                    )
                )
                self._conn.execute(
                    "UPDATE jobs SET status=?, pid=NULL, error=COALESCE(error, ?), updated_at=? WHERE job_id=?",
                    (new_status, default_err, now, r["job_id"]),
                )
                reconciled.append(str(r["job_id"]))
            if reconciled:
                self._conn.commit()
        return reconciled

    def get_job(self, job_id: str, *, reconcile: bool = True) -> dict[str, Any] | None:
        with self._lock:
            if reconcile:
                self.reconcile_stale_jobs()
            row = self._conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["cancelled"] = bool(d["cancelled"])
            d["config"] = json.loads(d.pop("config_json") or "{}")
            d["spec"] = json.loads(d["spec_json"]) if d.get("spec_json") else None
            d.pop("spec_json", None)
            ck_rows = self._conn.execute("SELECT stage, updated_at FROM checkpoints WHERE job_id=?", (job_id,)).fetchall()
            d["checkpoints"] = {r["stage"]: r["updated_at"] for r in ck_rows}
            d["clips"] = self.list_clips(job_id)
            return d

    def list_jobs(self, limit: int = 30, *, reconcile: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            if reconcile:
                self.reconcile_stale_jobs()
            rows = self._conn.execute(
                "SELECT job_id, source, project_dir, status, stage, mode, title, error, cancelled, pid, created_at, updated_at "
                "FROM jobs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["cancelled"] = bool(d["cancelled"])
                out.append(d)
            return out

    def list_clips(self, job_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT clip_id, status, file, qa_passed, qa_score, meta_json, updated_at "
                "FROM clips WHERE job_id=? ORDER BY clip_id",
                (job_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["qa_passed"] = None if d["qa_passed"] is None else bool(d["qa_passed"])
                d["meta"] = json.loads(d.pop("meta_json") or "{}")
                out.append(d)
            return out
