"""Tests for transcription cleanup, Hinglish romanization, glossary, alignment, and silence detection."""

import numpy as np

from cliptorx import transcribe


def test_merge_word_tokens_fixes_contractions_and_punctuation():
    raw = [
        {"s": 0.1, "e": 0.3, "w": "I", "raw": " I", "p": 0.9},
        {"s": 0.3, "e": 0.45, "w": "'m", "raw": "'m", "p": 0.85},
        {"s": 0.5, "e": 0.7, "w": "don", "raw": " don", "p": 0.92},
        {"s": 0.7, "e": 0.85, "w": "'t", "raw": " 't", "p": 0.88},
        {"s": 0.9, "e": 1.2, "w": "know", "raw": " know", "p": 0.95},
        {"s": 1.2, "e": 1.25, "w": ",", "raw": ",", "p": 0.99},
        {"s": 1.4, "e": 1.6, "w": "one", "raw": " one", "p": 0.9},
        {"s": 1.6, "e": 1.65, "w": "-", "raw": "-", "p": 0.9},
        {"s": 1.65, "e": 1.9, "w": "tap", "raw": "tap", "p": 0.9},
        {"s": 1.9, "e": 1.95, "w": "!", "raw": " !", "p": 0.99},
    ]
    merged = transcribe.merge_word_tokens(raw)
    assert [w["w"] for w in merged] == ["I'm", "don't", "know,", "one-tap!"]
    assert merged[0]["s"] == 0.1 and merged[0]["e"] == 0.45
    assert merged[1]["s"] == 0.5 and merged[1]["e"] == 0.85


def test_clean_words_collapses_stutters_and_fixes_overlaps():
    words = [
        {"s": 0.0, "e": 0.5, "w": "what"},
        {"s": 0.4, "e": 0.8, "w": "what"},
        {"s": 0.8, "e": 1.0, "w": "what"},
        {"s": 1.0, "e": 1.2, "w": "what"},
        {"s": 1.2, "e": 1.4, "w": "what"},
        {"s": 1.35, "e": 1.8, "w": "happened"},
    ]
    cleaned = transcribe.clean_words(words, hallucination_filter=True)
    # 5 consecutive "what" tokens capped to 3
    assert [w["w"] for w in cleaned] == ["what", "what", "what", "happened"]
    # Strictly non-overlapping monotonic timestamps
    for a, b in zip(cleaned, cleaned[1:]):
        assert a["s"] < a["e"] <= b["s"] < b["e"]


def test_devanagari_to_hinglish_keeps_english_and_romanizes_hindi():
    mixed = "क्या भाई clutch कर दिया बहुत सही!"
    out = transcribe.devanagari_to_hinglish(mixed)
    assert "kya" in out.lower()
    assert "bhai" in out.lower()
    assert "clutch" in out
    assert "kar" in out.lower()
    assert "diya" in out.lower()
    assert "bahut" in out.lower()
    assert "sahi" in out.lower()

    # Unknown multi-syllable Devanagari words use medial schwa deletion cleanly
    assert transcribe.devanagari_to_hinglish("करना समझो") == "karna samjho"


def test_apply_glossary_multiword_and_punctuation():
    words = [
        {"s": 1.0, "e": 1.3, "w": "Wait"},
        {"s": 1.4, "e": 1.7, "w": "miss"},
        {"s": 1.7, "e": 2.0, "w": "pat,"},
        {"s": 2.1, "e": 2.5, "w": "look!"},
    ]
    fixed = transcribe.apply_glossary(words, {"miss pat": "Mythpat"})
    assert [w["w"] for w in fixed] == ["Wait", "Mythpat,", "look!"]
    assert fixed[1]["s"] == 1.4 and fixed[1]["e"] == 2.0


def test_align_corrected_text_preserves_timing():
    orig = [
        {"s": 0.2, "e": 0.6, "w": "hello"},
        {"s": 0.7, "e": 1.1, "w": "miss"},
        {"s": 1.1, "e": 1.5, "w": "pat"},
        {"s": 1.6, "e": 2.0, "w": "bro"},
    ]
    aligned = transcribe.align_corrected_text(orig, "hello Mythpat bro!")
    assert [w["w"] for w in aligned] == ["hello", "Mythpat", "bro!"]
    assert aligned[0]["s"] == 0.2
    assert aligned[1]["s"] == 0.7 and aligned[1]["e"] == 1.5
    assert aligned[2]["e"] == 2.0


def test_detect_silences_finds_quiet_gap():
    rate = transcribe.RATE
    t = np.linspace(0, 1.0, rate, endpoint=False)
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    silence = np.zeros(rate * 2, dtype=np.float32)
    samples = np.concatenate([tone, silence, tone])
    words = [
        {"s": 0.1, "e": 0.9, "w": "Start"},
        {"s": 3.1, "e": 3.9, "w": "End"},
    ]
    gaps = transcribe.detect_silences(samples, words, min_silence=0.8, pad=0.1, rate=rate)
    assert len(gaps) == 1
    assert gaps[0][0] >= 0.95 and gaps[0][1] <= 3.05
