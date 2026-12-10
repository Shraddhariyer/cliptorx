"""Tests for ASS/SRT/VTT subtitle generation, non-overlapping guarantees, and FFmpeg burn-in."""

import re
import subprocess

import pytest

from cliptorx import config, subs


def _ass_time_to_sec(txt: str) -> float:
    h, m, s = txt.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


@pytest.mark.parametrize("preset", ["hormozi", "karaoke", "pill", "minimal", "mrbeast"])
def test_ass_events_never_overlap_and_wrap_long_lines(tmp_path, preset):
    cfg = config.load({"cap_preset": preset}, data_dir=tmp_path)
    words = [
        {"s": 0.0, "e": 0.25, "w": "CONGRATULATIONS"},
        {"s": 0.25, "e": 0.50, "w": "UNBELIEVABLE"},
        {"s": 0.50, "e": 0.75, "w": "CHAMPIONSHIP"},
        {"s": 0.76, "e": 0.78, "w": "WIN"},  # very short word followed closely
        {"s": 0.79, "e": 1.30, "w": "BRO!"},
    ]
    ass_path = subs.write(words, 3.0, tmp_path / f"{preset}.ass", cfg)
    assert ass_path is not None and ass_path.exists()
    content = ass_path.read_text(encoding="utf-8")

    # Verify wrapping inserted \N on ultra-long phrase
    assert "\\N" in content

    # Verify events on the same layer never overlap
    by_layer: dict[str, list[tuple[float, float]]] = {}
    for line in content.splitlines():
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            layer = parts[0].split(":", 1)[1].strip()
            s = _ass_time_to_sec(parts[1])
            e = _ass_time_to_sec(parts[2])
            assert e > s
            by_layer.setdefault(layer, []).append((s, e))

    for layer, spans in by_layer.items():
        for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
            assert e1 <= s2 + 0.011, f"Overlap on layer {layer} in {preset}: {e1} > {s2}"


def test_none_preset_returns_none(tmp_path):
    cfg = config.load({"cap_preset": "none"}, data_dir=tmp_path)
    assert subs.write([{"s": 0.1, "e": 0.4, "w": "hi"}], 2.0, tmp_path / "x.ass", cfg) is None


def test_srt_and_vtt_exports(tmp_path):
    cfg = config.load(data_dir=tmp_path)
    words = [
        {"s": 0.2, "e": 0.6, "w": "First"},
        {"s": 0.65, "e": 1.1, "w": "line."},
        {"s": 2.0, "e": 2.4, "w": "Second"},
        {"s": 2.45, "e": 2.9, "w": "line!"},
    ]
    srt = subs.write_srt(words, 4.0, tmp_path / "out.srt", cfg).read_text(encoding="utf-8")
    vtt = subs.write_vtt(words, 4.0, tmp_path / "out.vtt", cfg).read_text(encoding="utf-8")

    assert "00:00:00,200 --> " in srt
    assert "First line." in srt
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.200 --> " in vtt
    assert re.search(r"Second line!", vtt)


@pytest.mark.parametrize("preset", ["hormozi", "pill"])
def test_ffmpeg_libass_burns_presets_cleanly(tmp_path, preset):
    cfg = config.load({"cap_preset": preset}, data_dir=tmp_path)
    words = [
        {"s": 0.1, "e": 0.5, "w": "Let's"},
        {"s": 0.5, "e": 0.9, "w": "go!"},
    ]
    ass_path = subs.write(words, 1.5, tmp_path / f"{preset}.ass", cfg)
    out_mp4 = tmp_path / f"{preset}.mp4"
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=1.5",
            "-vf", f"ass={ass_path.name}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            out_mp4.name,
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_mp4.exists() and out_mp4.stat().st_size > 1000
