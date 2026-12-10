"""General-purpose highlight selection, adaptive editing, prompt parsing, and onboarding tests."""

from __future__ import annotations

import numpy as np

from myclip import config, highlights, profiles


def _make_words(sentence: str, start_sec: float, wps: float = 2.2) -> list[dict]:
    words = []
    t = start_sec
    step = 1.0 / max(0.5, wps)
    for tok in sentence.split():
        words.append({"w": tok, "s": round(t, 2), "e": round(t + step * 0.85, 2), "p": 0.94})
        t += step
    return words


def test_quiet_podcast_insight_beats_loud_filler():
    podcast_prof = profiles.get_profile("podcast")
    cfg = dict(config.DEFAULTS)
    cfg["mode"] = "podcast"
    cfg["profile_weights"] = dict(podcast_prof.weights)
    cfg["profile_keywords"] = tuple(podcast_prof.keywords_boost)
    cfg["min_len"] = 12
    cfg["max_len"] = 45
    cfg["min_score"] = 40

    # Window 1 (0-28s): loud filler babble (+9 dB spike, repetitive empty tokens)
    filler_txt = "uh um okay so like yeah um okay so like um well uh yeah like okay so um well"
    w_filler = _make_words(filler_txt, 1.0, wps=1.4)

    # Window 2 (45-78s): calm conversational insight (0 dB spike, rich explanation + discourse cues)
    insight_txt = (
        "The important reason most founders miss this lesson is actually simple. "
        "Because customer retention solves the hardest growth problem first, remember to measure weekly habits?"
    )
    w_insight = _make_words(insight_txt, 46.0, wps=1.8)

    words = w_filler + w_insight
    spike_db = np.zeros(90, dtype=np.float32)
    spike_db[5:8] = 9.0  # artificial spike on filler only
    motion = np.full(90, 0.08, dtype=np.float32)
    cuts = np.zeros(90, dtype=np.float32)

    cands = highlights.heuristic_pick(
        words,
        spike_db,
        None,
        0.0,
        85.0,
        cfg,
        {"title": "Founder Deep Dive", "name": "Host", "topic": "business"},
        visual={"motion": motion, "scene_cuts": cuts},
    )
    insight_cands = [c for c in cands if c["start"] >= 40.0]
    filler_cands = [c for c in cands if c["start"] < 30.0]
    assert insight_cands, "calm insightful podcast dialogue must still be picked cleanly"
    top_insight = max(insight_cands, key=lambda c: c["score"])
    assert top_insight["score"] >= 52
    if filler_cands:
        assert top_insight["score"] > max(c["score"] for c in filler_cands)


def test_interview_qa_preserves_question_lead_in_and_tags_qa():
    interview_prof = profiles.get_profile("interview")
    cfg = dict(config.DEFAULTS)
    cfg["mode"] = "interview"
    cfg["profile_weights"] = dict(interview_prof.weights)
    cfg["profile_keywords"] = tuple(interview_prof.keywords_boost)
    cfg["min_len"] = 10
    cfg["max_len"] = 45

    q_words = _make_words("Why did you decide to rebuild the entire engine from scratch?", 10.0, wps=2.0)
    a_words = _make_words(
        "Because the first architecture failed under real load, so the solution meant keeping modularity clear. "
        "That single lesson saved us months of debugging later.",
        16.2,
        wps=2.0,
    )
    words = q_words + a_words

    # Even if an initial pick points at the start of the answer (16.2s), tidy() preserves the setup question
    raw_pick = {"start": 16.5, "end": 30.5, "score": 70, "type": "qa"}
    tidied = highlights.tidy(raw_pick, words, cfg)
    assert tidied is not None
    assert tidied["start"] <= 11.5, f"expected question lead-in preserved, got start={tidied['start']}"

    cands = highlights.heuristic_pick(
        words,
        np.zeros(40, dtype=np.float32),
        None,
        0.0,
        36.0,
        cfg,
        {"title": "Engineering Interview", "name": "Guest", "topic": "software"},
    )
    assert any(c["type"] in {"qa", "insight"} for c in cands)


def test_educational_keywords_and_silent_visual_moments():
    edu_prof = profiles.get_profile("educational")
    cfg = dict(config.DEFAULTS)
    cfg["mode"] = "educational"
    cfg["profile_weights"] = dict(edu_prof.weights)
    cfg["profile_keywords"] = tuple(edu_prof.keywords_boost)
    cfg["min_len"] = 10
    cfg["max_len"] = 35

    edu_words = _make_words(
        "Let us explain this core concept step by step with a practical formula. "
        "Notice the difference between velocity and acceleration in this diagram example.",
        2.0,
        wps=2.0,
    )
    cands = highlights.heuristic_pick(
        edu_words,
        np.zeros(30, dtype=np.float32),
        None,
        0.0,
        24.0,
        cfg,
        {"title": "Physics Lecture", "name": "Prof", "topic": "physics"},
    )
    assert cands
    assert any(c["type"] in {"takeaway", "insight"} for c in cands)

    # Silent dialogue-free window embedded in a spoken fitness/demo timeline -> flagged as "visual"
    fit_words = _make_words("Watch the breathing rhythm carefully here.", 2.0, wps=1.8)
    motion = np.zeros(45, dtype=np.float32)
    motion[20:36] = 0.65
    fit_cfg = dict(config.DEFAULTS)
    fit_cfg["mode"] = "fitness"
    fit_cfg["min_len"] = 10
    fit_cfg["max_len"] = 30
    visual_cands = highlights.heuristic_pick(
        fit_words,
        np.zeros(45, dtype=np.float32),
        None,
        0.0,
        42.0,
        fit_cfg,
        {"title": "Mobility Session", "name": "Coach", "topic": "fitness"},
        visual={"motion": motion, "scene_cuts": np.zeros(45, dtype=np.float32)},
    )
    assert any(c["type"] == "visual" and c["start"] >= 16.0 for c in visual_cands)


def test_uncertain_mixed_content_never_forces_gaming():
    mode = profiles.detect_content_mode(
        "video1.mp4",
        words=_make_words("Welcome everyone, let us take a quick look around today.", 0.0),
        visual={"motion": np.full(20, 0.25, dtype=np.float32), "scene_cuts": np.zeros(20, dtype=np.float32)},
        spike_db=np.zeros(20, dtype=np.float32),
        speakers_detected=1,
    )
    assert mode == "general"
