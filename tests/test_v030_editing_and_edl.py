"""Tests for Step 3: coherent editing styles, restraint zoom spacing, lower-thirds, freeze hold, and EDL."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from cliptorx import common, config, editing, effects, produce, schema, transcribe


def _synth_src(dest: Path, dur: float = 12.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"testsrc=size=1280x720:rate=24:duration={dur}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dest),
        ],
        check=True,
    )


def test_editing_styles_respect_explicit_overrides_and_zoom_restraint(tmp_path: Path):
    for name in (
        "viral_gaming", "clean_gaming", "cinematic", "podcast", "educational",
        "storytelling", "funny_moments", "minimal", "high_energy", "custom",
    ):
        assert editing.get_editing_style(name).name == name

    # Explicit user overrides must win over style defaults
    cfg = config.load(
        {"editing_style": "viral_gaming", "cap_preset": "minimal", "punch_zoom": False},
        data_dir=tmp_path,
    )
    resolved = editing.apply_editing_style(cfg)
    assert resolved["cap_preset"] == "minimal"
    assert resolved["punch_zoom"] is False
    assert resolved["color_preset"] == "vibrant"  # inherited from style

    # Restrained zoom spike filter rejects boundary/spam spikes
    spikes = [0.2, 1.5, 2.0, 2.8, 7.2, 8.0, 14.0, 19.6]
    chosen = editing.select_restrained_zoom_spikes(spikes, length=20.0, max_zooms=3, min_gap=5.0)
    assert chosen == [1.5, 7.2, 14.0]
    assert len(chosen) <= 3

    spec = schema.job_spec_from_prompt("Generate 4 viral gaming vertical shorts for my channel")
    assert spec.editing.editing_style == "viral_gaming"


def test_real_render_viral_gaming_lower_third_edl_and_freeze(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    src = tmp_path / "game.mp4"
    _synth_src(src, dur=12.0)

    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: ([
        {"s": 0.4, "e": 1.1, "w": "Insane"},
        {"s": 1.2, "e": 2.0, "w": "clutch"},
        {"s": 2.1, "e": 3.0, "w": "play!"},
    ], "en"))

    cfg = config.load(
        {
            "aspect": "9:16",
            "editing_style": "viral_gaming",
            "crf": 28,
            "x264_preset": "ultrafast",
            "jump_cuts": False,
        },
        data_dir=tmp_path,
    )
    cfg["width"], cfg["height"] = 360, 640

    work = tmp_path / "work"
    outdir = tmp_path / "out"
    work.mkdir()
    outdir.mkdir()

    ctx = {
        "work": work,
        "outdir": outdir,
        "url": str(src),
        "args": [],
        "meta": {"is_local": True, "local_path": str(src), "title": "Game", "name": "Streamer", "has_audio": True},
        "audio": None,
        "language": "en",
        "prompt_hint": None,
        "spike_db": [0.0, 10.0, 10.0, 10.0, 0.0, 0.0, 0.0, 11.0, 0.0, 0.0, 0.0, 0.0],
        "cam": None,
        "fast": False,
    }
    pick = {"start": 0.5, "end": 10.5, "type": "skill", "title": "CLUTCH TIME", "score": 90}
    rec = produce.make(1, pick, ctx, cfg, {})

    edl_path = outdir / "packages" / f"{rec['id']}.edl.json"
    assert edl_path.is_file()
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    assert edl["editing_style"] == "viral_gaming"
    assert edl["source_preserved"] is True
    actions = [d["action"] for d in edl["decisions"]]
    assert "lower_third" in actions
    assert "color_grade:vibrant" in actions
    assert "fade_in_out" in actions
    # Spikes at t=1.0, 2.0, 3.0 should restrain to max 2 spaced zooms
    zoom_events = [d for d in edl["decisions"] if d["action"] == "reaction_punch_zoom"]
    assert 1 <= len(zoom_events) <= 2

    # Verify real FFmpeg freeze-frame hold effect
    frozen = tmp_path / "frozen.mp4"
    effects.freeze_moment_clip(outdir / rec["file"], frozen, at_sec=1.5, hold_sec=1.2)
    f_info = common.probe(frozen)
    o_info = common.probe(outdir / rec["file"])
    assert f_info["has_video"] and f_info["duration"] >= o_info["duration"] + 0.8
