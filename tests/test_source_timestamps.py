"""Regression tests for accurate source timestamps across all ingestion, jump-cut, resume, and manual trim modes."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from cliptorx import cli, common, config, media, pipeline, produce, review, transcribe
from cliptorx.common import run


def _make_speech_clip(path: Path, dur: float = 20.0) -> None:
    tail = max(2.0, dur - 10.8)
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=25:duration={dur}",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=4.2",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=44100:duration=6.6",
        "-f", "lavfi", "-i", f"sine=frequency=520:sample_rate=44100:duration={tail}",
        "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-vf", "hue=h='if(between(t,3,15),110*sin(4*t),0)'",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", str(path),
    ])


def _fake_words_for_clip():
    return {
        "language": "en",
        "words": [
            {"s": 1.0, "e": 2.0, "w": "Watch"},
            {"s": 2.1, "e": 3.0, "w": "this"},
            {"s": 3.1, "e": 4.0, "w": "play!"},
            {"s": 10.9, "e": 11.7, "w": "Oh"},
            {"s": 11.8, "e": 12.8, "w": "clutch!"},
        ],
        "volume": [0.2, 8.0, 9.0, 9.0, 0.2, -45.0, -45.0, -45.0, -45.0, -45.0, 0.2, 9.5, 9.5, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2],
        "blocks": [],
    }


def test_source_timestamps_preserved_for_complete_trimmed_jumpcut_review_resume_and_manual(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(transcribe, "scan", lambda *a, **kw: _fake_words_for_clip())
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: (_fake_words_for_clip()["words"], "en"))

    vid_dir = tmp_path / "vods"
    vid_dir.mkdir()
    v1 = vid_dir / "vod_one.mp4"
    v2 = vid_dir / "vod_two.mp4"
    _make_speech_clip(v1, dur=20.0)
    _make_speech_clip(v2, dur=18.0)

    # 1. Complete local video + jump cuts + post-run `myclip review` must NOT reset (0:00:00 -> 0:00:00)
    out1 = tmp_path / "out_complete"
    rc = cli.main([
        "clip", str(v1),
        "--clips", "1", "--min", "8", "--max", "18", "--min-score", "20",
        "--jump-cuts", "--brain", "heuristic", "--out", str(out1), "--json",
    ])
    assert rc == 0
    res1 = json.loads(capsys.readouterr().out)["results"][0]
    pdir1 = Path(res1["outdir"])
    summary1 = (pdir1 / "PROJECT_SUMMARY.md").read_text(encoding="utf-8")
    assert "(0:00:00 -> 0:00:00)" not in summary1
    assert "(0:00:00 -> 0:00:20)" in summary1

    # Calling `myclip review` must keep exact source bounds (0:00:00 -> 0:00:20) and source range != edited duration
    rc_rev = cli.main(["review", str(pdir1), "--json"])
    assert rc_rev == 0
    capsys.readouterr()
    summary_after_rev = (pdir1 / "PROJECT_SUMMARY.md").read_text(encoding="utf-8")
    assert "(0:00:00 -> 0:00:00)" not in summary_after_rev
    assert "(0:00:00 -> 0:00:20)" in summary_after_rev
    clip_rec = res1["clips"][0]
    orig_span = clip_rec["end"] - clip_rec["start"]
    assert orig_span >= 8.0 and clip_rec["seconds"] < orig_span

    # 2. Manually adjusted duration via rerender updates edited `seconds` without altering source `start`/`end`
    produce.rerender_clip(pdir1, clip_rec["id"], {"length": 4.5, "fast": False}, config.load(data_dir=tmp_path))
    updated_cj = json.loads((pdir1 / "clips.json").read_text(encoding="utf-8"))
    assert updated_cj["clips"][0]["start"] == clip_rec["start"]
    assert updated_cj["clips"][0]["end"] == clip_rec["end"]
    assert 4.0 <= updated_cj["clips"][0]["seconds"] <= 5.0
    assert "(0:00:00 -> 0:00:20)" in (pdir1 / "PROJECT_SUMMARY.md").read_text(encoding="utf-8")

    # 3. Trimmed local input (--section 0:02-0:18)
    out_trim = tmp_path / "out_trim"
    rc_t = cli.main([
        "clip", str(v1), "--section", "0:02-0:18",
        "--clips", "1", "--min", "5", "--max", "15", "--min-score", "20",
        "--brain", "heuristic", "--out", str(out_trim), "--json",
    ])
    assert rc_t == 0
    pdir_t = Path(json.loads(capsys.readouterr().out)["results"][0]["outdir"])
    trim_sum = (pdir_t / "PROJECT_SUMMARY.md").read_text(encoding="utf-8")
    assert "(0:00:02 -> 0:00:18 of 0:00:20)" in trim_sum

    # 4. Resumed job preserves exact timestamps
    rc_res = cli.main(["resume", res1["job_id"], "--json"])
    assert rc_res == 0
    res_data = json.loads(capsys.readouterr().out)
    assert "(0:00:00 -> 0:00:20)" in Path(res_data["project_summary"]).read_text(encoding="utf-8")

    # 5. Folder / multi-input expansion yields per-source timestamps in each project summary
    out_dir = tmp_path / "out_folder"
    rc_dir = cli.main([
        "clip", str(vid_dir), "--clips", "1", "--min", "5", "--max", "15", "--min-score", "20",
        "--brain", "heuristic", "--out", str(out_dir), "--json",
    ])
    assert rc_dir == 0
    multi_res = json.loads(capsys.readouterr().out)["results"]
    assert len(multi_res) == 2
    for item in multi_res:
        txt = Path(item["project_summary"]).read_text(encoding="utf-8")
        assert "(0:00:00 -> 0:00:00)" not in txt


def test_source_timestamps_remote_mocked_and_fallback_review(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    src = tmp_path / "remote_proxy.mp4"
    _make_speech_clip(src, dur=18.0)

    monkeypatch.setattr(
        media,
        "metadata",
        lambda url, args, work: {
            "id": "rem01",
            "title": "Remote Boss Fight",
            "name": "Streamer",
            "duration": 18.0,
            "live_status": "not_live",
            "is_local": False,
            "local_path": None,
            "fingerprint": "url:rem01",
        },
    )
    monkeypatch.setattr(media, "audio", lambda *a, **kw: src)
    monkeypatch.setattr(media, "video_slice", lambda url, args, s, e, dest, *a, **kw: (dest.write_bytes(src.read_bytes()), dest)[1])
    monkeypatch.setattr(transcribe, "scan", lambda *a, **kw: _fake_words_for_clip())
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: (_fake_words_for_clip()["words"], "en"))

    cfg = config.load({"clips": 1, "min_len": 5, "max_len": 14, "min_score": 20, "cap_preset": "minimal", "_data_dir": str(tmp_path)}, data_dir=tmp_path)
    opts = SimpleNamespace(
        topic="gaming", focus=None, cookies=None, brain_resolved="heuristic",
        brain="heuristic", model=None, section=None, new_only=False, fast=False,
        repick=False, keep_audio=True, cam_box=None, out=str(tmp_path / "out_remote"),
    )
    res = pipeline.process("https://example.com/watch?v=rem01", opts, cfg)
    summary = Path(res["project_summary"]).read_text(encoding="utf-8")
    assert "(0:00:00 -> 0:00:18)" in summary

    # Direct `write_project_summary` with omitted lo/hi falls back to clips.json / metadata cleanly
    re_sum = review.write_project_summary(Path(res["outdir"]), {"url": "https://example.com/watch?v=rem01"}, res["clips"])
    assert "(0:00:00 -> 0:00:18)" in re_sum.read_text(encoding="utf-8")
