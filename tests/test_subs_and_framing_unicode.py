"""Regression tests for multilingual Unicode subtitle rendering and script-aware fonts."""

from __future__ import annotations

import sys

from cliptorx.config import load
from cliptorx.subs import select_script_font, write


def test_select_script_font_for_devanagari_tamil_and_hinglish():
    hindi_words = [{"w": "नमस्ते", "s": 0.0, "e": 0.5}, {"w": "दोस्तों", "s": 0.5, "e": 1.0}]
    tamil_words = [{"w": "வணக்கம்", "s": 0.0, "e": 0.6}]
    hinglish_words = [{"w": "bhai", "s": 0.0, "e": 0.3}, {"w": "kya", "s": 0.3, "e": 0.6}]

    expected_hi = "Nirmala UI" if sys.platform == "win32" else "Noto Sans Devanagari"
    expected_ta = "Nirmala UI" if sys.platform == "win32" else "Noto Sans Tamil"

    assert select_script_font(hindi_words, "Montserrat") == expected_hi
    assert select_script_font(tamil_words, "Montserrat") == expected_ta
    assert select_script_font(hinglish_words, "Montserrat") == "Montserrat"


def test_write_ass_preserves_devanagari_conjuncts_and_matras(tmp_path):
    words = [
        {"w": "प्रोटीन", "s": 0.0, "e": 0.6},
        {"w": "पाउडर", "s": 0.6, "e": 1.2},
        {"w": "experiment", "s": 1.2, "e": 1.8},
    ]
    cfg = {
        **load(),
        "width": 1080,
        "height": 1920,
        "cap_font": "Montserrat",
        "cap_size": 72,
        "cap_preset": "pop",
    }
    ass_path = tmp_path / "hindi_mixed.ass"
    write(words, 2.0, ass_path, cfg)
    content = ass_path.read_text(encoding="utf-8")
    assert "प्रोटीन" in content
    assert "पाउडर" in content
    assert "experiment" in content.lower()
    if sys.platform == "win32":
        assert "Nirmala UI" in content
