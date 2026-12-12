"""Regression tests for multilingual Unicode subtitle rendering, font measurement, and shaping."""

from __future__ import annotations

import subprocess
import sys

import numpy as np

from cliptorx.common import resolve_font_spec
from cliptorx.config import load
from cliptorx.frame import tracks
from cliptorx.subs import has_complex_script, iter_graphemes, phrases, select_script_font, write


def test_select_script_font_for_indic_korean_and_hinglish():
    hindi_words = [{"w": "नमस्ते", "s": 0.0, "e": 0.5}, {"w": "दोस्तों", "s": 0.5, "e": 1.0}]
    tamil_words = [{"w": "வணக்கம்", "s": 0.0, "e": 0.6}]
    telugu_words = [{"w": "నమస్కారం", "s": 0.0, "e": 0.6}]
    korean_words = [{"w": "안녕하세요", "s": 0.0, "e": 0.6}]
    hinglish_words = [{"w": "bhai", "s": 0.0, "e": 0.3}, {"w": "kya", "s": 0.3, "e": 0.6}]

    if sys.platform == "win32":
        assert select_script_font(hindi_words, "Montserrat") == "Nirmala UI"
        assert select_script_font(tamil_words, "Montserrat") == "Nirmala UI"
        assert select_script_font(telugu_words, "Montserrat") == "Nirmala UI"
        assert select_script_font(korean_words, "Montserrat") == "Malgun Gothic"
    assert select_script_font(hinglish_words, "Montserrat") == "Montserrat"


def test_grapheme_clusters_and_danda_phrase_grouping():
    # Conjuncts + matras must stay grouped inside akshara/grapheme clusters
    clusters = iter_graphemes("मॉइस्चराइजेशन")
    assert "".join(clusters) == "मॉइस्चराइजेशन"
    assert len(clusters) < len("मॉइस्चराइजेशन")
    assert any("स्च" in c for c in clusters)
    assert has_complex_script("मॉइस्चराइजेशन") is True
    assert has_complex_script("Bhai college mein late") is False

    # Devanagari danda (।) must break caption phrases cleanly between sentences
    words = [
        {"w": "होगा।", "s": 0.0, "e": 0.4},
        {"w": "मॉइस्चराइजेशन", "s": 0.45, "e": 1.0},
        {"w": "कब", "s": 1.0, "e": 1.3},
    ]
    grps = phrases(words, size=5, max_chars=40)
    assert len(grps) == 2
    assert [w["w"] for w in grps[0]] == ["होगा।"]
    assert [w["w"] for w in grps[1]] == ["मॉइस्चराइजेशन", "कब"]


def test_explicit_nirmala_font_still_forces_zero_spacing_and_consistent_measurement(tmp_path):
    """Even when cap_font is explicitly set to 'Nirmala UI', Spacing MUST be 0 so libass shapes matras."""
    words = [
        {"w": "आई", "s": 0.0, "e": 0.3},
        {"w": "वास", "s": 0.3, "e": 0.6},
        {"w": "गेटिंग", "s": 0.6, "e": 1.0},
        {"w": "मॉइस्चराइजेशन", "s": 1.0, "e": 1.7},
    ]
    cfg = {
        **load(),
        "width": 1080,
        "height": 1920,
        "cap_font": "Nirmala UI",
        "cap_size": 66,
        "cap_preset": "minimal",
    }
    ass_path = tmp_path / "hindi_explicit_font.ass"
    write(words, 2.0, ass_path, cfg)
    content = ass_path.read_text(encoding="utf-8-sig")
    style_line = next(ln for ln in content.splitlines() if ln.startswith("Style: Word,"))
    fields = style_line.split(",")
    # ASS V4+ Style index 13 is Spacing; non-zero spacing causes dotted circles (U+25CC) in libass
    assert fields[13] == "0", f"Expected Spacing=0 for Devanagari, got Style line: {style_line}"
    assert int(fields[2]) >= 58, f"Expected readable minimal font size >=58 at 1920p, got {fields[2]}"

    if sys.platform == "win32":
        fam, fpath, fidx = resolve_font_spec("Nirmala UI", bold=True)
        assert fam == "Nirmala UI"
        assert fpath and "nirmala" in fpath.lower()
        assert fidx == 1


def test_max_two_lines_and_ffmpeg_libass_multilingual_render(tmp_path):
    long_words = [
        {"w": f"मॉइस्चराइजेशन{i}", "s": i * 0.3, "e": (i + 1) * 0.3}
        for i in range(6)
    ]
    cfg = {
        **load(),
        "width": 1080,
        "height": 1920,
        "cap_size": 76,
        "cap_words": 6,
        "cap_max_chars": 80,
        "cap_preset": "pill",
        "cap_upper": False,
    }
    ass_path = tmp_path / "multi.ass"
    write(long_words, 2.5, ass_path, cfg)
    content = ass_path.read_text(encoding="utf-8-sig")
    for ln in content.splitlines():
        if ln.startswith("Dialogue:") and ",Word," in ln:
            assert ln.count("\\N") <= 1, f"Caption exceeded 2 lines: {ln}"

    png_path = tmp_path / "render.png"
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "verbose",
            "-f", "lavfi", "-i", "color=c=0x181820:s=1080x1920:d=1.0",
            "-vf", "ass=multi.ass",
            "-ss", "0.4", "-frames:v", "1", str(png_path),
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0
    assert png_path.is_file() and png_path.stat().st_size > 2000
    assert "fontselect:" in (proc.stderr or "")


def test_temporal_tracks_keep_walking_performer_unified_and_dual_speakers_separate():
    n, h, w = 16, 360, 640
    rng = np.random.default_rng(42)
    frames = rng.integers(20, 180, size=(n, h, w, 3), dtype=np.uint8)

    # Single comedian walking from x=460 (72%) to x=220 (34%) across stage over 16 frames
    walking_dets = [
        (i, float(460 - i * 15), 110.0, 36.0, 42.0, None)
        for i in range(n)
    ]
    tr_walk = tracks(walking_dets, frames)
    assert len(tr_walk) == 1, f"Expected 1 unified stage performer track, got {len(tr_walk)}"
    assert tr_walk[0]["presence"] == 1.0

    # Two simultaneous speakers at x=140 and x=460 must remain 2 distinct tracks
    duo_dets = []
    for i in range(n):
        duo_dets.append((i, 140.0, 110.0, 48.0, 52.0, None))
        duo_dets.append((i, 460.0, 110.0, 48.0, 52.0, None))
    tr_duo = tracks(duo_dets, frames)
    assert len(tr_duo) == 2
    assert tr_duo[0]["presence"] == 1.0 and tr_duo[1]["presence"] == 1.0

