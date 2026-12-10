"""Step 4 tests: quality-first gating, shortfall reporting, lexical diversity dedup, and setup/payoff snapping."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from cliptorx import common, config, highlights


def test_quality_first_rejects_weak_filler_while_quantity_first_fills(tmp_path: Path):
    # 70s conversation: ONLY 1 strong spike at 10-28s, flat boring chatter at 40-62s
    words = []
    for i in range(65):
        tok = "insane!" if 12 <= i <= 16 else ("yeah" if i % 2 == 0 else "okay")
        words.append({"s": float(i), "e": float(i) + 0.7, "w": tok})
    spike_db = np.zeros(70, dtype=np.float32)
    spike_db[11:18] = 12.0

    video = {"title": "Gaming Session", "name": "Hero", "topic": "valorant"}
    heard = {"words": words, "language": "en", "volume": spike_db, "blocks": []}

    # Request 3 clips with min_score=55 in quality_first -> must emit ONLY 1 strong clip!
    cfg_qf = config.load(
        {"clips": 3, "min_len": 12, "max_len": 25, "min_score": 55, "quality_mode": "quality_first"},
        data_dir=tmp_path / "qf",
    )
    picks_qf = highlights.pick(heard, spike_db, None, 0.0, 66.0, tmp_path / "w1", cfg_qf, video, brain="heuristic")
    assert len(picks_qf) == 1
    assert picks_qf[0]["score"] >= 55
    assert picks_qf[0]["score_breakdown"]["editorial_score"] == picks_qf[0]["score"]
    assert "NOT a guarantee" in picks_qf[0]["score_breakdown"]["note"]

    # High unreasonable threshold -> must fail clearly rather than emitting low-quality clips
    cfg_strict = config.load(
        {"clips": 2, "min_len": 12, "max_len": 25, "min_score": 98, "quality_mode": "quality_first"},
        data_dir=tmp_path / "strict",
    )
    with pytest.raises(common.Problem, match="min_score >= 98"):
        highlights.pick(heard, spike_db, None, 0.0, 66.0, tmp_path / "w2", cfg_strict, video, brain="heuristic")

    # Explicit quantity_first fills remaining slots cleanly
    cfg_qty = config.load(
        {"clips": 2, "min_len": 12, "max_len": 25, "min_score": 55, "quality_mode": "quantity_first"},
        data_dir=tmp_path / "qty",
    )
    picks_qty = highlights.pick(heard, spike_db, None, 0.0, 66.0, tmp_path / "w3", cfg_qty, video, brain="heuristic")
    assert len(picks_qty) == 2


def test_lexical_diversity_deduplicates_identical_repeat_segments():
    words = [
        # Cluster A (0..12s)
        *[
            {"s": float(i), "e": float(i) + 0.6, "w": tok}
            for i, tok in enumerate(["secret", "valorant", "smoke", "lineup", "tutorial", "works", "every", "round"])
        ],
        # Cluster B (30..42s) repeats nearly identical words
        *[
            {"s": 30.0 + i, "e": 30.6 + i, "w": tok}
            for i, tok in enumerate(["secret", "valorant", "smoke", "lineup", "tutorial", "works", "every", "round"])
        ],
        # Cluster C (60..72s) genuinely different story
        *[
            {"s": 60.0 + i, "e": 60.6 + i, "w": tok}
            for i, tok in enumerate(["funny", "chat", "betrayal", "clutch", "moment", "everyone", "laughed", "loud"])
        ],
    ]
    cands = [
        {"start": 0.0, "end": 10.0, "score": 88, "title": "A"},
        {"start": 30.0, "end": 40.0, "score": 84, "title": "B-dup"},
        {"start": 60.0, "end": 70.0, "score": 76, "title": "C-unique"},
    ]
    chosen = highlights.best(cands, n=2, min_score=60, words=words, diversity_threshold=0.65)
    titles = [c["title"] for c in chosen]
    assert titles == ["A", "C-unique"]


def test_tidy_preserves_setup_question_and_completes_payoff_sentence(tmp_path: Path):
    words = [
        {"s": 2.0, "e": 2.5, "w": "Ready"},
        {"s": 2.55, "e": 2.9, "w": "for"},
        {"s": 2.95, "e": 3.6, "w": "why?"},
        {"s": 4.2, "e": 4.8, "w": "Because"},
        {"s": 4.9, "e": 5.6, "w": "this"},
        {"s": 5.7, "e": 6.6, "w": "trick"},
        {"s": 6.7, "e": 7.4, "w": "actually"},
        {"s": 7.5, "e": 8.2, "w": "saves"},
        {"s": 8.3, "e": 9.0, "w": "your"},
        {"s": 9.1, "e": 9.8, "w": "entire"},
        {"s": 9.9, "e": 10.6, "w": "rank!"},
    ]
    cfg = config.load({"min_len": 5, "max_len": 25}, data_dir=tmp_path)
    out = highlights.tidy({"start": 4.2, "end": 8.9, "score": 80, "type": "tip"}, words, cfg)
    assert out is not None
    # Setup lead-in ("Ready for why?") preserved and payoff extended through "rank!"
    assert out["start"] <= 2.1
    assert out["end"] >= 10.6
