"""Step 5 tests: Hinglish/Tanglish dictionaries, punctuation restoration, low-confidence review, and caption collision/sheets."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from cliptorx import common, config, produce, subs, transcribe


def test_expanded_hinglish_domain_vocab_and_punctuation_restore():
    raw = "हाँ अबे गज़ब clutch मतलब पक्का ज़बरदस्त!"
    rom = transcribe.devanagari_to_hinglish(raw)
    assert "haan" in rom and "abe" in rom and "gazab" in rom
    assert "clutch" in rom and "matlab" in rom and "pakka" in rom and "zabardast" in rom

    prompt_t = transcribe.build_initial_prompt(topic="BGMI ranked", language="hinglish")
    assert prompt_t and "Erangel" in prompt_t and "pakka" in prompt_t

    words = [
        {"s": 0.1, "e": 0.4, "w": "kya", "p": 0.9},
        {"s": 0.45, "e": 0.8, "w": "shot", "p": 0.45, "low_conf": True},
        {"s": 0.85, "e": 1.2, "w": "tha", "p": 0.9},
        {"s": 2.1, "e": 2.5, "w": "nice", "p": 0.85},
    ]
    punc = transcribe.restore_punctuation_and_casing(words)
    assert punc[0]["w"] == "Kya"
    assert punc[2]["w"] == "tha?"
    assert punc[3]["w"] == "Nice."

    rev = transcribe.build_low_confidence_report(punc, threshold=0.62)
    assert rev["needs_review"] is True
    assert rev["flagged_count"] == 1
    assert rev["items"][0]["word"] == "shot"


def test_caption_collision_avoidance_and_contact_sheet_generation(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    # Face/HUD box squarely occupying band around 0.70 * 1920 = 1344
    avoid = [(100.0, 1220.0, 880.0, 260.0)]
    safe_y = subs.resolve_safe_cap_y(0.70, 1080, 1920, avoid_rects=avoid)
    assert abs(safe_y * 1920 - 1344) > 120

    # Real render generating both checks/<stem>.jpg and checks/<stem>_captions.jpg + low_confidence_review.json
    src = tmp_path / "src.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=6.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src),
        ],
        check=True,
    )
    fake_words = [
        {"s": 0.3, "e": 0.9, "w": "Haan", "p": 0.95},
        {"s": 1.0, "e": 1.7, "w": "bhai", "p": 0.41, "low_conf": True},
        {"s": 1.8, "e": 2.8, "w": "clutch!", "p": 0.92},
    ]
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: (fake_words, "hi"))
    cfg = config.load({"aspect": "9:16", "cap_preset": "hormozi", "x264_preset": "ultrafast", "crf": 28}, data_dir=tmp_path)
    cfg["width"], cfg["height"] = 360, 640

    work = tmp_path / "w"
    outdir = tmp_path / "out"
    work.mkdir()
    outdir.mkdir()
    ctx = {
        "work": work,
        "outdir": outdir,
        "url": str(src),
        "args": [],
        "meta": {"is_local": True, "local_path": str(src), "title": "Caption Sheet Test", "name": "Dev", "has_audio": True},
        "audio": None,
        "language": "hinglish",
        "prompt_hint": None,
        "spike_db": None,
        "cam": None,
        "fast": False,
    }
    rec = produce.make(1, {"start": 0.2, "end": 4.2, "title": "TEST CAP", "score": 82}, ctx, cfg, {})

    cap_sheet = outdir / "checks" / f"{rec['id']}_captions.jpg"
    lc_json = outdir / ".studio" / rec["id"] / "low_confidence_review.json"
    assert cap_sheet.is_file() and cap_sheet.stat().st_size > 1000
    assert lc_json.is_file()
    lc_data = json.loads(lc_json.read_text(encoding="utf-8"))
    assert lc_data["flagged_count"] == 1 and lc_data["items"][0]["word"] == "bhai"
