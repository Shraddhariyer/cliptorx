"""Regression tests for restored creator delivery, scene-aware framing, performance, and packaging."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

from cliptorx import config, exports, frame, pipeline


def test_punch_zoom_filter_clamps_minimum_dimensions():
    flt = frame.punch_zoom_filter("framed", "zoomed", [1.5, 6.0], 1080, 1920, intensity=0.08)
    assert flt is not None
    assert "max(1080," in flt
    assert "max(1920," in flt
    assert "h='-2'" not in flt


def test_detect_shot_boundaries_and_dynamic_scene_graph():
    # Build 12 synthetic frames: shot 1 (0..5) dark, shot 2 (6..11) bright
    frames = np.zeros((12, 180, 320, 3), dtype=np.uint8)
    frames[6:] = 200
    shots = frame.detect_shot_boundaries(frames, fps=2.0, min_shot_sec=2.0)
    assert len(shots) == 2
    assert shots[0] == (0, 6)
    assert shots[1] == (6, 12)

    # Track 1 in shot 1 (left), Track 2 & 3 in shot 2 (far apart left + right both active -> non-overlapping duo)
    t1 = {
        "track_id": 0,
        "box": (30.0, 20.0, 60.0, 70.0),
        "presence": 0.5,
        "size": 0.18,
        "alive": True,
        "cx": 0.19,
        "mouth_series": np.array([2.0] * 6 + [0.0] * 6, dtype=np.float32),
        "items": [(i, 30.0, 20.0, 60.0, 70.0, None) for i in range(6)],
    }
    t2 = {
        "track_id": 1,
        "box": (15.0, 20.0, 50.0, 60.0),
        "presence": 0.5,
        "size": 0.15,
        "alive": True,
        "cx": 0.12,
        "mouth_series": np.array([0.0] * 6 + [1.8] * 6, dtype=np.float32),
        "items": [(i, 15.0, 20.0, 50.0, 60.0, None) for i in range(6, 12)],
    }
    t3 = {
        "track_id": 2,
        "box": (250.0, 20.0, 50.0, 60.0),
        "presence": 0.5,
        "size": 0.15,
        "alive": True,
        "cx": 0.86,
        "mouth_series": np.array([0.0] * 6 + [1.7] * 6, dtype=np.float32),
        "items": [(i, 250.0, 20.0, 50.0, 60.0, None) for i in range(6, 12)],
    }
    cfg = config.load({"aspect": "9:16", "mode": "comedy"})
    info = {"width": 1920, "height": 1080}
    res = frame._build_dynamic_scene_graph(cfg, info, shots, [t1, t2, t3], 12, 12.0, 6.0, "comedy")
    assert res is not None
    graph, look, shot_plan = res
    assert look == "dynamic_split"
    assert [s["kind"] for s in shot_plan] == ["crop", "duo"]
    assert "concat=n=2" in graph


def test_duplicate_panel_rejection_and_background_filtering():
    # Two subjects close together (e.g. cx=0.38 and cx=0.58) would duplicate in duo -> must reject duo
    t_left = {"track_id": 0, "box": (100.0, 30.0, 40.0, 50.0), "cx": 0.375}
    t_mid = {"track_id": 1, "box": (165.0, 30.0, 40.0, 50.0), "cx": 0.578}
    _, _, dcw, dch = frame._duo_pane_dims(1920, 1080, 1080, 1920)
    valid, diag = frame._duo_panels_valid(t_left, t_mid, 1920, 1080, dcw, dch, 6.0)
    assert valid is False
    assert diag["overlap_ratio"] >= 0.20 or diag["mutual_inclusion"] is True

    # Background person (smaller, static mouth) vs foreground speaker
    fg = {
        "track_id": 0,
        "box": (200.0, 20.0, 50.0, 60.0),
        "size": 0.15,
        "mouth_series": np.array([1.6] * 6, dtype=np.float32),
        "items": [(i, 200.0, 20.0, 50.0, 60.0, None) for i in range(6)],
    }
    bg = {
        "track_id": 1,
        "box": (40.0, 25.0, 18.0, 22.0),
        "size": 0.055,
        "mouth_series": np.array([0.05] * 6, dtype=np.float32),
        "items": [(i, 40.0, 25.0, 18.0, 22.0, None) for i in range(6)],
    }
    ranked = frame._shot_tracks([bg, fg], 0, 6, 6)
    assert ranked[0]["track_id"] == 0
    assert ranked[0]["is_background"] is False
    assert ranked[1]["track_id"] == 1
    assert ranked[1]["is_background"] is True


def test_caption_phrase_grouping_avoids_isolated_trailing_word():
    from cliptorx import subs

    words = [
        {"s": 0.0, "e": 0.3, "w": "I"},
        {"s": 0.35, "e": 0.6, "w": "am"},
        {"s": 0.65, "e": 0.9, "w": "here"},
        {"s": 1.1, "e": 1.5, "w": "today"},
    ]
    groups = subs.phrases(words, size=3, max_chars=24)
    # Trailing "today" should merge cleanly rather than flashing as a 1-word孤立 group
    assert all(len(g) >= 2 for g in groups)


def test_creator_posting_sheet_and_social_metadata(tmp_path):
    cfg = config.load({"aspect": "9:16", "cap_preset": "hormozi"})
    video = {
        "name": "Samay Raina",
        "title": "Talent Show Ep 2",
        "url": "https://youtu.be/otawyZaOxvs",
        "topic": "comedy",
        "duration": 2396.0,
    }
    pick = {
        "start": 931.0,
        "end": 978.0,
        "type": "reveal",
        "title": "The Haryana Plot Twist",
        "caption": "One hometown question turns into a hilarious twist!",
        "hashtags": ["#Comedy", "#SamayRaina", "#Shorts"],
        "score": 91,
        "why": "Clear setup and unexpected punchline.",
    }
    rec = {
        "id": "02_the-haryana-plot-twist",
        "file": "02_the-haryana-plot-twist.mp4",
        "type": "reveal",
        "title": pick["title"],
        "caption": pick["caption"],
        "hashtags": pick["hashtags"],
        "score": 91,
        "editorial_score": 91,
        "why": pick["why"],
        "look": "dynamic_split",
        "framing_reason": "scene-aware dynamic switching across 2 shots (crop -> duo)",
        "resolution": "1080x1920",
        "aspect": "9:16",
        "cap_preset": "hormozi",
        "start": 931.0,
        "end": 978.0,
        "seconds": 47.0,
        "language": "hi",
        "quality_notes": ["Approximate boundary sync (~1s tolerance)."],
        "thumbnail": "thumbnails/02_the-haryana-plot-twist.jpg",
        "check_sheet": "checks/02_the-haryana-plot-twist.jpg",
    }
    words = [{"s": 0.2, "e": 0.6, "w": "Kahan"}, {"s": 0.7, "e": 1.1, "w": "se"}, {"s": 1.2, "e": 1.6, "w": "ho?"}]
    pkg = exports.build_social_metadata(pick, rec, words, video=video, cfg=cfg)
    assert pkg["youtube_description"]
    assert pkg["instagram_caption"]
    assert pkg["tiktok_caption"]
    assert pkg["keywords"]
    assert "not a guarantee" in pkg["editorial_score_note"]

    rec["keywords"] = pkg["keywords"]
    rec["youtube_description"] = pkg["youtube_description"]
    rec["instagram_caption"] = pkg["instagram_caption"]
    rec["tiktok_caption"] = pkg["tiktok_caption"]

    pipeline.posting_sheet(tmp_path, video, [rec], "39m -> 1 clip in 2m", 0.0, 2396.0, cfg=cfg)
    posting_txt = (tmp_path / "POSTING.md").read_text(encoding="utf-8")
    assert "Social media caption:" in posting_txt
    assert "YouTube Shorts description:" in posting_txt
    assert "Instagram Reels caption:" in posting_txt
    assert "TikTok caption:" in posting_txt
    assert "Suggested keywords:" in posting_txt
    assert "not a virality guarantee" in posting_txt
    assert "Follow-up Editing Options" in posting_txt


def test_package_version_consistency():
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("package_release", root / "scripts" / "package_release.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ver = mod.validate_version_consistency(root)
    assert ver == "0.3.0b7"


def test_dynamic_split_blur_setsar_consistency():
    from cliptorx import frame

    cfg = {"width": 1080, "height": 1920, "big_face": 0.04, "profile_mode": "vlog"}
    info = {"width": 1280, "height": 720}
    bg = frame.blur_graph(cfg, info)
    assert bg.count("setsar=1") >= 3

    # Shot 0 (frames 0..5): face present -> crop; Shot 1 (frames 6..11): no face -> blur
    shots = [(0, 6), (6, 12)]
    tracks = [
        {
            "track_id": 1,
            "alive": True,
            "presence": 0.5,
            "size": 0.08,
            "box": (280.0, 80.0, 90.0, 90.0),
            "items": [(i, 280.0, 80.0, 90.0, 90.0) for i in range(6)],
            "mouth": 0.5,
            "mouth_series": [0.5] * 12,
        }
    ]
    res = frame._build_dynamic_scene_graph(cfg, info, shots, tracks, n_frames=12, length=6.0, scale=2.0, mode_tag="vlog")
    assert res is not None
    graph, look, shot_plan = res
    assert look == "dynamic_split"
    assert any(s["kind"] == "blur" for s in shot_plan)
    assert "overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p" in graph


def test_saliency_crop_graph_concentrated_vs_spread():
    import numpy as np

    from cliptorx import frame

    cfg = {"width": 1080, "height": 1920}
    info = {"width": 1920, "height": 1080}

    # Concentrated motion/object on right side (x=440..540 in 640x360)
    frames_conc = []
    for i in range(6):
        arr = np.zeros((360, 640, 3), dtype=np.float32)
        shift = (i % 2) * 20
        arr[80:280, 440 + shift : 520 + shift, :] = 220.0
        frames_conc.append(arr.astype(np.uint8))
    res = frame._saliency_crop_graph(frames_conc, cfg, info)
    assert res is not None
    graph, ratio = res
    assert ratio >= 0.54
    assert "crop=606:1080:" in graph

    # Uniformly spread activity across the whole frame -> None (fallback to blur)
    rng = np.random.default_rng(42)
    frames_wide = [rng.integers(0, 255, size=(360, 640, 3), dtype=np.uint8) for _ in range(6)]
    assert frame._saliency_crop_graph(frames_wide, cfg, info) is None


def test_zero_clip_project_summary_written(tmp_path):
    from cliptorx import review

    out = review.write_project_summary(
        tmp_path,
        {"title": "Quiet Vlog"},
        [],
        qa_report=None,
        cfg={"clips": 1, "min_score": 40},
        timing_summary="0 clips generated",
        shortfall_notice="No clips met threshold.",
        lo=0.0,
        hi=25.0,
    )
    assert out.exists()
    txt = out.read_text(encoding="utf-8")
    assert "No clips met threshold." in txt
