"""Regression tests for meaningful, non-repetitive offline clip titles and duplicate title detection."""

from __future__ import annotations

import json

import numpy as np

from cliptorx import config, highlights, review


def test_offline_clip_titles_use_real_dialogue_signals_and_avoid_generic_repeats(tmp_path):
    words = [
        {"s": 1.0, "e": 1.5, "w": "Wait"},
        {"s": 1.6, "e": 2.1, "w": "no"},
        {"s": 2.2, "e": 2.7, "w": "way"},
        {"s": 2.8, "e": 3.5, "w": "he"},
        {"s": 3.6, "e": 4.2, "w": "clutch!"},
        {"s": 22.0, "e": 22.5, "w": "Check"},
        {"s": 22.6, "e": 23.0, "w": "the"},
        {"s": 23.1, "e": 23.7, "w": "minimap"},
        {"s": 23.8, "e": 24.4, "w": "right"},
        {"s": 24.5, "e": 25.0, "w": "now!"},
    ]
    spike_db = np.zeros(36, dtype=np.float32)
    spike_db[2:5] = 12.0
    spike_db[22:26] = 11.5
    cfg = config.load({"clips": 2, "min_len": 5, "max_len": 16, "min_score": 25, "game_preset": "gta"}, data_dir=tmp_path)
    video = {"name": "beta_eval", "topic": "gaming", "title": "GTA Mission", "is_local": True}

    cands = highlights.heuristic_pick(words, spike_db, None, 0.0, 34.0, cfg, video)
    chosen = highlights.best(cands, 2, 25, words=words)
    highlights.dedupe_clip_titles(chosen, words=words, cfg=cfg)

    assert len(chosen) == 2
    titles = [c["title"] for c in chosen]
    assert all("INSANE" not in t for t in titles)
    assert len({t.lower() for t in titles}) == 2
    assert "clutch" in titles[0].lower() or "wait" in titles[0].lower()
    assert "minimap" in titles[1].lower() or "check" in titles[1].lower()


def test_silent_clips_and_publish_exports_dedupe_titles_honestly(tmp_path):
    spike_db = np.zeros(45, dtype=np.float32)
    motion = np.zeros(45, dtype=np.float32)
    hud = np.zeros(45, dtype=np.float32)
    motion[4:12] = 0.82
    hud[4:12] = 0.60
    motion[28:36] = 0.55

    cfg = config.load({"clips": 2, "min_len": 6, "max_len": 14, "min_score": 25, "game_preset": "bgmi"}, data_dir=tmp_path)
    video = {"name": "tmp1234", "topic": "this video", "title": "BGMI Ranked", "is_local": True}
    cands = highlights.heuristic_pick([], spike_db, None, 0.0, 44.0, cfg, video, visual={"motion": motion, "hud_activity": hud})
    chosen = highlights.best(cands, 2, 25)
    highlights.dedupe_clip_titles(chosen, cfg=cfg)

    assert len(chosen) == 2
    assert len({c["title"].lower() for c in chosen}) == 2
    assert all("tmp1234" not in c["title"].lower() and "insane" not in c["title"].lower() for c in chosen)
    assert all("BGMI" in c["title"] for c in chosen)

    # Also verify duplicate titles forced in metadata get deduplicated during publish generation
    pdir = tmp_path / "proj"
    pdir.mkdir()
    clips_meta = [
        {"id": "01_c", "file": "01_c.mp4", "title": "Same Hook", "start": 2.0, "end": 12.0, "seconds": 10.0},
        {"id": "02_c", "file": "02_c.mp4", "title": "Same Hook", "start": 18.0, "end": 28.0, "seconds": 10.0},
    ]
    pub = review.populate_publish_folder(pdir, clips_meta)
    m1 = json.loads((pub / "01_c" / "metadata.json").read_text(encoding="utf-8"))
    m2 = json.loads((pub / "02_c" / "metadata.json").read_text(encoding="utf-8"))
    assert m1["title"] != m2["title"]
