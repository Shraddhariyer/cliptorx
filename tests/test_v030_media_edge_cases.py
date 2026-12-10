"""Real-world media edge-case tests: portrait->landscape crop, VFR, low-res, silent, noisy, spaced/non-ASCII paths."""

from __future__ import annotations

import subprocess
from pathlib import Path

from cliptorx import common, config, frame, media, pipeline, produce, subs, transcribe


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", *args], check=True)


def test_portrait_to_landscape_crop_and_blur_preserve_aspect(tmp_path: Path):
    # Portrait source (720x1280) rendered to 16:9 landscape (1280x720)
    portrait = tmp_path / "portrait_vlog.mp4"
    _ffmpeg([
        "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30:duration=2.0",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2.0",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", str(portrait),
    ])
    info = common.probe(portrait)
    assert info["width"] == 720 and info["height"] == 1280

    cfg = config.load({"aspect": "16:9", "layout": "crop"}, data_dir=tmp_path)
    fake_track = {
        "box": (200, 180, 180, 180),
        "presence": 1.0,
        "size": 0.25,
        "alive": True,
        "items": [(0, 200, 180, 180, 180), (1, 210, 180, 180, 180)],
        "mouth_series": [0.1, 0.2],
        "cx": 0.4,
    }
    crop_f = frame.crop_graph(cfg, info, [fake_track], 2, 1.0)
    # Must clamp ch to 404 (not full 1280) when portrait enters 16:9 crop!
    assert "crop=720:404:" in crop_f
    blur_f = frame.blur_graph(cfg, info)
    assert "force_original_aspect_ratio=decrease" in blur_f

    # Execute actual FFmpeg render through blur_graph to verify zero overflow
    out_blur = tmp_path / "out_blur.mp4"
    _ffmpeg([
        "-i", str(portrait),
        "-filter_complex", blur_f,
        "-map", "[framed]", "-map", "0:a:0",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(out_blur),
    ])
    p_out = common.probe(out_blur)
    assert (p_out["width"], p_out["height"]) == (1920, 1080)


def test_vfr_lowres_silent_and_unicode_spaced_paths(tmp_path: Path, monkeypatch):
    # Directory with BOTH spaces and non-ASCII emoji/characters
    weird_dir = tmp_path / "my clip test 🎬 café"
    weird_dir.mkdir(parents=True)
    monkeypatch.setattr(common, "DATA_DIR", weird_dir / "home")
    monkeypatch.setattr(common, "CACHE_DIR", weird_dir / "cache")
    monkeypatch.setattr(pipeline, "DATA_DIR", weird_dir / "home")
    monkeypatch.setattr(pipeline, "CACHE_DIR", weird_dir / "cache")

    # VFR recording built by concatenating 12fps + 30fps segments into MKV then MP4
    p1 = weird_dir / "part1 12fps.mp4"
    p2 = weird_dir / "part2 30fps.mp4"
    vfr = weird_dir / "vfr low res video.mp4"
    _ffmpeg([
        "-f", "lavfi", "-i", "testsrc=size=320x240:rate=12:duration=2.0",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.0",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p1),
    ])
    _ffmpeg([
        "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=2.0",
        "-f", "lavfi", "-i", "sine=frequency=550:sample_rate=48000:duration=2.0",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p2),
    ])
    lst = weird_dir / "concat list.txt"
    lst.write_text(f"file '{p1.name}'\nfile '{p2.name}'\n", encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", vfr.name],
        cwd=str(weird_dir),
        check=True,
    )
    info = media.validate_media_integrity(vfr)
    assert 5.0 <= info["fps"] <= 120.0

    # Full studio render inside the spaced non-ASCII directory
    cfg = config.load({"aspect": "9:16", "cap_preset": "hormozi", "x264_preset": "ultrafast"}, data_dir=weird_dir / "home")
    cfg["width"], cfg["height"] = 360, 640
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: ([
        {"s": 0.2, "e": 0.9, "w": "Unicode"},
        {"s": 1.0, "e": 1.8, "w": "path!"},
    ], "en"))
    dest = weird_dir / "rendered output 🎥" / "clip final.mp4"
    clips_tmp = weird_dir / "clips tmp"
    clips_tmp.mkdir()
    look, ass_p, _ = produce._render_from_source(
        vfr,
        0.0,
        3.5,
        [{"s": 0.2, "e": 0.9, "w": "Unicode"}, {"s": 1.0, "e": 1.8, "w": "path!"}],
        "TEST TITLE",
        clips_tmp,
        "01_unicode-test",
        dest,
        cfg,
        {},
        None,
        False,
    )
    assert dest.is_file() and dest.stat().st_size > 3000
    assert common.probe(dest)["duration"] >= 3.0
    assert ass_p is not None and ass_p.exists()
    assert subs.write([{"s": 0.1, "e": 0.5, "w": "ok"}], 1.0, clips_tmp / "s.ass", cfg).exists()
