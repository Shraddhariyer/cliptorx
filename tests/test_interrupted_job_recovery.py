"""Tests for Task 4: interrupted-job detection, legacy DB migration, and cached block reuse on resume."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import time
from types import SimpleNamespace

import pytest

from cliptorx import config, pipeline, store, transcribe


def _make_audio_video(dest, duration: float = 24.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=15:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=16000:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(dest),
        ],
        check=True,
    )


def test_legacy_db_without_pid_and_dead_pid_reconcile_to_interrupted(tmp_path):
    # 1. Build a legacy schema DB (no `pid` column) matching preserved job e58e4bcc52c1
    db_path = tmp_path / "cliptorx.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE jobs (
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
            config_json TEXT,
            spec_json TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    stale_ts = time.time() - 3600.0
    conn.execute(
        "INSERT INTO jobs VALUES (?, ?, ?, NULL, 'running', 'transcribe', 'auto', 'video', NULL, 0, '{}', NULL, ?, ?)",
        ("e58e4bcc52c1", "C:/work/video.mp4", "file:5a588e475c09bc74", stale_ts, stale_ts),
    )
    conn.commit()
    conn.close()

    js = store.JobStore(db_path=db_path)
    try:
        legacy_job = js.get_job("e58e4bcc52c1")
        assert legacy_job is not None
        assert legacy_job["status"] == "interrupted"
        assert "resumable" in (legacy_job["error"] or "").lower()

        # 2. Active PID must stay 'running'; dead PID must reconcile immediately
        live_id = js.create_job("C:/work/live.mp4", job_id="livejob00001")
        js.update_status(live_id, "running", stage="transcribe")
        assert js.get_job(live_id)["status"] == "running"

        dead_id = js.create_job("C:/work/dead.mp4", job_id="deadjob00001")
        with js._lock:
            js._conn.execute("UPDATE jobs SET status='running', pid=? WHERE job_id=?", (999_999_991, dead_id))
            js._conn.commit()
        reconciled_dead = js.get_job(dead_id)
        assert reconciled_dead is not None
        assert reconciled_dead["status"] == "interrupted"
        assert reconciled_dead["pid"] is None
    finally:
        js.close()


def test_keyboard_interrupt_marks_job_interrupted_and_resume_reuses_completed_blocks(tmp_path, monkeypatch):
    src_mp4 = tmp_path / "talk.mp4"
    _make_audio_video(src_mp4, duration=24.0)

    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    # block_minutes=0.2 => 12s per block => 2 blocks (block 0: 0-12s, block 1: 12-24s)
    cfg = config.load(
        {
            "_data_dir": str(data_dir),
            "block_minutes": 0.2,
            "clips": 1,
            "min_len": 4,
            "max_len": 15,
            "min_score": 5,
            "quality_mode": "quantity_first",
        },
        data_dir=data_dir,
    )

    tx_calls: list[float] = []
    should_interrupt = {"active": True}

    def _mock_transcribe(model_name, samples, language=None, offset=0.0, cfg=None, initial_prompt=None, task="transcribe", is_scan=False):
        if is_scan:
            tx_calls.append(round(float(offset), 1))
            if should_interrupt["active"] and offset >= 10.0:
                raise KeyboardInterrupt("simulated mid-scan process interruption")
            return (
                [
                    {"s": offset + float(k), "e": offset + float(k) + 0.8, "w": f"joke{k}.", "p": 0.95}
                    for k in range(1, 9)
                ],
                "en",
            )
        return (
            [
                {"s": 0.3, "e": 1.0, "w": "Important", "p": 0.95},
                {"s": 1.1, "e": 2.2, "w": "punchline!", "p": 0.96},
            ],
            "en",
        )

    monkeypatch.setattr(transcribe, "transcribe", _mock_transcribe)

    opts = SimpleNamespace(
        job_id="intjob123456",
        topic="comedy",
        focus=None,
        cookies=None,
        brain_resolved="heuristic",
        model=None,
        section=None,
        new_only=False,
        fast=False,
        repick=False,
        keep_audio=False,
        resume=False,
        cam_box=None,
        out=str(out_dir),
        captions=None,
        highlights=None,
        tx_strategy="audio",
        snap_highlights=False,
        explicit_keys=["min_len", "max_len", "min_score"],
    )

    with pytest.raises(KeyboardInterrupt):
        pipeline.process(str(src_mp4), opts, cfg)

    # Block 0 finished and was cached; Block 1 raised KeyboardInterrupt
    assert tx_calls == [0.0, 12.0]
    js = store.JobStore(data_dir=data_dir)
    try:
        j_mid = js.get_job("intjob123456")
        assert j_mid is not None
        assert j_mid["status"] == "interrupted"
        assert "transcribing" in j_mid["checkpoints"]
    finally:
        js.close()

    # Now resume: block 0 (offset 0.0) MUST be reused from disk cache without re-running transcribe!
    should_interrupt["active"] = False
    tx_calls.clear()
    opts.resume = True
    res = pipeline.process(str(src_mp4), opts, cfg)
    assert tx_calls == [12.0], f"Expected cached block 0.0 to be reused, got scan calls: {tx_calls}"
    assert len(res["clips"]) == 1

    js2 = store.JobStore(data_dir=data_dir)
    try:
        j_done = js2.get_job("intjob123456")
        assert j_done is not None
        assert j_done["status"] == "completed"
        assert j_done["pid"] is None
        assert os.path.isdir(j_done["project_dir"])
    finally:
        js2.close()
