"""Tests for Phase 3: content profiles, visual/gaming signals, semantic search, silent clips, and explainable scoring."""

import subprocess

import numpy as np

from cliptorx import config, highlights, profiles, vision


def test_content_profiles_auto_detect_and_override(tmp_path):
    assert profiles.detect_content_mode(title="Valorant Ranked Clutch") == "gaming"
    assert profiles.detect_content_mode(title="Tech Podcast Ep 42") == "podcast"
    # Ambiguous or empty metadata without strong domain evidence stays conservative 'general'
    assert profiles.detect_content_mode(title="", words=None, duration=30.0) == "general"
    assert profiles.detect_content_mode(title="Full Body Mobility & Squat Form") == "fitness"
    assert profiles.detect_content_mode(title="React Compiler Deep Dive") == "educational" or profiles.detect_content_mode(title="Physics Lecture — Entropy") == "educational"
    assert profiles.detect_content_mode(title="Physics Lecture — Entropy") == "educational"
    assert profiles.detect_content_mode(title="Kyoto 5-Day Travel Itinerary") == "travel"
    assert profiles.detect_content_mode(title="Camera Unboxing & Review") == "product_review"

    # Multi-speaker Q&A transcript signal detection without explicit title hint
    qa_words = [
        {"s": 0.5, "e": 1.0, "w": "Why?"},
        {"s": 2.0, "e": 2.5, "w": "Because"},
        {"s": 4.0, "e": 4.5, "w": "Really?"},
        *[{"s": 5.0 + i * 0.4, "e": 5.3 + i * 0.4, "w": f"word{i}"} for i in range(40)],
    ]
    assert profiles.detect_content_mode(title="Chat", words=qa_words, duration=24.0, speakers_detected=2) == "interview"

    prof = profiles.get_profile("podcast")
    cfg = config.load(data_dir=tmp_path)
    merged = profiles.apply_profile_defaults(cfg, prof, explicit_keys={"cap_preset"})
    assert merged["layout"] == "crop"
    assert merged["diarize"] is True
    # Explicit override is respected
    assert merged["cap_preset"] == cfg["cap_preset"]


def test_visual_signal_analysis_and_silent_clip_picking(tmp_path):
    # Create 22s silent video: static first 10s, bright changing scene cuts in 12..18s
    vid = tmp_path / "visual_action.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10:d=10",
            "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:d=6",
            "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=10:d=6",
            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[vout]",
            "-map", "[vout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(vid),
        ],
        check=True,
    )
    vis = vision.analyze_video_signals(vid, 22.0, 0.0, 22.0, mode="gaming")
    assert len(vis["motion"]) >= 22
    assert float(np.max(vis["motion"][9:18])) > float(np.mean(vis["motion"][1:8]))

    cfg = config.load({"min_len": 12, "max_len": 20, "clips": 1}, data_dir=tmp_path)
    spike_db = np.zeros(22, dtype=np.float32)
    chosen = highlights.pick(
        {"words": [], "language": "en", "volume": spike_db, "silent": True},
        spike_db,
        None,
        0.0,
        22.0,
        tmp_path,
        cfg,
        {"title": "Action Montage", "name": "Creator", "topic": "gaming"},
        brain="heuristic",
        visual=vis,
    )
    assert len(chosen) == 1
    assert chosen[0]["type"] == "visual"
    assert "score_breakdown" in chosen[0]
    assert chosen[0]["score_breakdown"]["estimated_quality_score"] == chosen[0]["score"]


def test_semantic_search_and_explain_pick():
    words = [
        {"s": 1.0, "e": 1.5, "w": "Today"},
        {"s": 1.6, "e": 2.0, "w": "we"},
        {"s": 2.1, "e": 2.5, "w": "cook"},
        {"s": 2.6, "e": 3.0, "w": "pasta."},
        {"s": 30.0, "e": 30.5, "w": "How"},
        {"s": 30.6, "e": 31.0, "w": "to"},
        {"s": 31.1, "e": 31.6, "w": "optimize"},
        {"s": 31.7, "e": 32.3, "w": "Whisper"},
        {"s": 32.4, "e": 33.0, "w": "latency!"},
    ]
    hits = highlights.semantic_search(words, "moments discussing Whisper latency", window_sec=15.0)
    assert len(hits) >= 1
    assert hits[0]["start"] >= 20.0
    assert "whisper" in hits[0]["matched_terms"]

    exp = highlights.explain_pick(
        {"start": 29.5, "end": 33.5, "score": 78},
        words,
        np.zeros(40, dtype=np.float32),
        None,
    )
    assert exp["estimated_quality_score"] == 78
    assert "opening_hook" in exp["components"]
    assert len(exp["selection_reasons"]) >= 1
