"""Phase 7 tests: optional live stream rolling buffer, OBS directory watch, spike/hotkey trigger, and instant render."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from cliptorx import cli, common, config, live, transcribe


def _make_ts_segment(path: Path, freq: int = 440, dur: float = 2.5, amp: float = 0.05) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=24:duration={dur}",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=48000:duration={dur}",
            "-af", f"volume={amp}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-f", "mpegts", str(path),
        ],
        check=True,
    )


def test_rolling_ring_buffer_and_instant_hotkey_clip(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(common, "CACHE_DIR", tmp_path / ".cache")
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: ([
        {"s": 0.2, "e": 0.9, "w": "Live"},
        {"s": 1.0, "e": 1.8, "w": "clutch!"},
    ], "en"))

    buf_dir = tmp_path / "ring"
    buf_dir.mkdir()
    _make_ts_segment(buf_dir / "seg_0001.ts", dur=2.5, amp=0.05)
    _make_ts_segment(buf_dir / "seg_0002.ts", dur=2.5, amp=0.80)

    ring = live.RollingRingBuffer(buf_dir, segment_sec=3, max_slots=12)
    segs = ring.tail_segments(seconds=5.0)
    assert len(segs) == 2

    spiked, base, db = live.detect_live_spike(buf_dir / "seg_0002.ts", baseline_rms=0.03, jump_db=7.0)
    assert spiked is True and db >= 7.0 and base > 0

    cfg = config.load({"aspect": "9:16", "cap_preset": "hormozi", "x264_preset": "ultrafast"}, data_dir=tmp_path)
    cfg["width"], cfg["height"] = 360, 640

    outdir = tmp_path / "live_out"
    rec = live.extract_instant_live_clip(ring, outdir, cfg=cfg, pre_sec=4.0, title="LIVE CLUTCH")
    assert (outdir / rec["file"]).is_file()
    assert rec["qa_passed"] is True
    assert (outdir / "clips.json").is_file()


def test_obs_directory_watch_and_trigger_file_cli(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(common, "CACHE_DIR", tmp_path / ".cache")
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: ([
        {"s": 0.2, "e": 1.1, "w": "Instant"},
        {"s": 1.2, "e": 2.0, "w": "replay!"},
    ], "en"))

    # Populate OBS watch directory cleanly
    obs_dir = tmp_path / "obs_recordings"
    obs_dir.mkdir()
    obs_clip = obs_dir / "replay_01.ts"
    _make_ts_segment(obs_clip, dur=3.0, amp=0.5)
    seen = {}
    ready = live.watch_obs_directory(obs_dir, seen=seen)
    assert len(ready) == 1
    assert live.watch_obs_directory(obs_dir, seen=seen) == []

    # Prepare live buffer + trigger file for bounded single-iteration CLI watcher run
    outdir = tmp_path / "live_session"
    buf_dir = outdir / ".live_buffer"
    buf_dir.mkdir(parents=True)
    _make_ts_segment(buf_dir / "seg_0001.ts", dur=3.0, amp=0.4)
    trig = outdir / "CLIP_NOW.txt"
    trig.write_text("HOTKEY MOMENT", encoding="utf-8")

    # Configure lightweight settings so live CLI uses fast ultrafast render
    cfg = config.load({"cap_preset": "minimal", "x264_preset": "ultrafast"}, data_dir=tmp_path)
    config.save_user_settings(cfg, data_dir=tmp_path)

    rc = cli.main([
        "live",
        "--watch-dir", str(obs_dir),
        "--trigger-file", str(trig),
        "--out", str(outdir),
        "--pre", "2.5",
        "--iterations", "1",
        "--json",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert len(payload["clips"]) == 1
    assert payload["clips"][0]["title"] == "HOTKEY MOMENT"
    assert not trig.exists()  # trigger marker consumed cleanly
