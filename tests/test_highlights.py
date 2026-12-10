"""Tests for highlight reply parsing, boundary snapping, and offline heuristic picking."""

import numpy as np

from cliptorx import config, highlights


def test_parse_reply_handles_fences_prose_and_trailing_commas():
    raw = """Here are the top clips:
    ```json
    [
      {"start": 10.0, "end": 30.0, "type": "reaction", "title": "INSANE clutch", "score": 88,},
    ]
    ```"""
    parsed = highlights.parse_reply(raw)
    assert isinstance(parsed, list) and len(parsed) == 1
    assert parsed[0]["score"] == 88


def test_tidy_snaps_to_word_boundaries_and_bounds_length(tmp_path):
    cfg = config.load({"min_len": 15, "max_len": 30}, data_dir=tmp_path)
    words = [{"s": float(i), "e": float(i) + 0.6, "w": f"word{i}."} for i in range(40)]
    pick = {"start": 4.2, "end": 22.1, "title": "Test", "score": 75}
    tidied = highlights.tidy(pick, words, cfg)
    assert tidied is not None
    dur = tidied["end"] - tidied["start"]
    assert 15 <= dur <= 30


def test_heuristic_pick_prefers_audio_and_chat_spikes(tmp_path):
    cfg = config.load({"min_len": 15, "max_len": 40, "clips": 1}, data_dir=tmp_path)
    words = []
    for sec in range(90):
        words.append({"s": float(sec), "e": float(sec) + 0.5, "w": "clutch!" if 50 <= sec <= 60 else "talking"})
    spike_db = np.zeros(95, dtype=np.float32)
    spike_db[52:60] = 14.0
    chat = [2] * 10
    chat[5] = 30
    video = {"name": "Gamer", "title": "Ranked Stream", "topic": "Valorant"}
    chosen = highlights.pick(
        {"words": words, "language": "en", "volume": spike_db},
        spike_db,
        chat,
        0.0,
        90.0,
        tmp_path,
        cfg,
        video,
        brain="heuristic",
    )
    assert len(chosen) == 1
    assert chosen[0]["start"] <= 55.0 <= chosen[0]["end"]
