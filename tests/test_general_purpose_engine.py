"""General-purpose highlight selection, adaptive editing, prompt parsing, and onboarding tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from cliptorx import cli, common, config, creator, frame, highlights, mcp_server, profiles, schema, transcribe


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


def test_ten_general_purpose_nl_prompts_across_schema_cli_and_mcp(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"stub")

    prof = creator.CreatorProfile(
        slug="multi_creator",
        creator_name="Alex Talks",
        social_handles={"youtube": "@AlexTalks", "instagram": "@alextalks"},
        preferred_mode="gaming",
        preferred_editing_style="viral_gaming",
        cap_preset="hormozi",
    )
    creator.save_profile(prof, set_active=True, data_dir=tmp_path)

    srv = mcp_server.build_mcp_server(allowed_roots=[tmp_path], data_dir=tmp_path)
    create_job_tool = srv._tool_manager.get_tool("create_job_spec").fn

    # 1. Podcast -> podcast style, pill captions, no gaming HUD/zooms
    s1 = schema.job_spec_from_prompt(
        "Find the most insightful moments from this two-hour podcast and create professional short videos.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s1.clipping.mode == "podcast"
    assert s1.editing.editing_style == "podcast"
    assert s1.editing.cap_preset == "pill"
    assert s1.editing.punch_zoom is False
    assert s1.editing.preserve_hud is False

    # 2. Interview -> preserves complete Q&A without cutting answers
    s2 = schema.job_spec_from_prompt(
        "Turn this interview into clips while preserving the questions and complete answers.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s2.clipping.mode == "interview"
    assert s2.editing.jump_cuts is False

    # 3. Educational lecture -> full-frame blur preservation, no cutting explanations
    s3 = schema.job_spec_from_prompt(
        "Create educational shorts from this lecture without cutting important explanations.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s3.clipping.mode == "educational"
    assert s3.editing.jump_cuts is False
    assert s3.editing.preserve_full_frame is True
    assert s3.editing.layout == "blur"

    # 4. Cinematic travel reels -> travel mode + cinematic style + minimal captions + fade_io
    s4 = schema.job_spec_from_prompt(
        "Create cinematic travel reels with subtle transitions and minimal captions.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s4.clipping.mode == "travel"
    assert s4.editing.editing_style == "cinematic"
    assert s4.editing.cap_preset == "minimal"
    assert s4.editing.fade_io is True
    assert s4.editing.color_preset == "cinematic"
    assert "instagram_reels" in s4.export.platforms

    # 5. Comedy -> setup & punchline preserved without cutting
    s5 = schema.job_spec_from_prompt(
        "Find the funniest moments from this video without cutting the setup or punchline.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s5.clipping.mode == "comedy"
    assert s5.editing.jump_cuts is False
    assert s5.editing.editing_style == "funny_moments"

    # 6. Fitness reels -> full body kept visible via blur framing
    s6 = schema.job_spec_from_prompt(
        "Create fitness reels while keeping the person's entire body visible.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s6.clipping.mode == "fitness"
    assert s6.editing.preserve_full_frame is True
    assert s6.editing.layout == "blur"
    assert "instagram_reels" in s6.export.platforms

    # 7. Gaming shorts -> energetic captions & HUD preserved
    s7 = schema.job_spec_from_prompt(
        "Create gaming shorts with energetic captions and preserve important gameplay elements.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s7.clipping.mode == "gaming"
    assert s7.editing.cap_preset == "hormozi"
    assert s7.editing.preserve_hud is True

    # 8. Auto-analysis -> leaves mode='auto', does not force gaming
    s8 = schema.job_spec_from_prompt(
        "Analyse this video and decide which editing style would suit it best.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s8.clipping.mode == "auto"
    assert s8.editing.editing_style == "custom"

    # 9. Usual branding + more professional and minimal -> applies branding only, minimal style
    s9 = schema.job_spec_from_prompt(
        "Use my usual branding but make the editing more professional and minimal.",
        sources=[str(video)],
        data_dir=tmp_path,
    )
    assert s9.branding.social_handles == {"youtube": "@AlexTalks", "instagram": "@alextalks"}
    assert s9.clipping.mode == "auto"
    assert s9.editing.editing_style == "minimal"
    assert s9.editing.cap_preset == "minimal"
    assert s9.editing.punch_zoom is False

    # 10. Publish-worthy strict quality gate via CLI --dry-run AND MCP create_job_spec
    prompt_10 = "Generate only clips that are genuinely worth publishing."
    capsys.readouterr()
    rc = cli.main(["clip", str(video), "--prompt", prompt_10, "--dry-run", "--json"])
    assert rc == 0
    cli_job = json.loads(capsys.readouterr().out)["job"]
    assert cli_job["clipping"]["quality_mode"] == "quality_first"
    assert cli_job["clipping"]["min_score"] >= 52

    mcp_res = create_job_tool(prompt=prompt_10, sources=[str(video)])
    assert mcp_res["ok"] is True
    assert mcp_res["job"]["clipping"]["quality_mode"] == cli_job["clipping"]["quality_mode"]
    assert mcp_res["job"]["clipping"]["min_score"] == cli_job["clipping"]["min_score"]
    # Also verify MCP compiles podcast prompt identically to CLI/schema
    mcp_pod = create_job_tool(
        prompt="Find the most insightful moments from this two-hour podcast and create professional short videos.",
        sources=[str(video)],
    )
    assert mcp_pod["job"]["clipping"]["mode"] == "podcast"
    assert mcp_pod["job"]["editing"]["cap_preset"] == "pill"
    # Verify to_cfg() preserves preserve_full_frame through config.load
    cfg3 = s3.to_cfg(data_dir=tmp_path)
    assert cfg3["preserve_full_frame"] is True
    assert Path(cfg3["_data_dir"]) == tmp_path


def test_neutral_general_purpose_onboarding_defaults_and_local_media_exclusion(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)

    # Neutral CreatorProfile never forces gaming/hinglish/hormozi defaults
    neutral = creator.CreatorProfile(creator_name="Clara Study")
    assert neutral.preferred_mode == "auto"
    assert neutral.preferred_caption_language == "auto"
    assert neutral.preferred_editing_style == "custom"
    assert neutral.cap_preset == "pill"
    assert neutral.default_aspect == "9:16"
    assert neutral.min_score == 40

    bgm = tmp_path / "lofi.mp3"
    bgm.write_bytes(b"stub")

    # CLI onboarding works non-interactively with neutral defaults + new audio/aspect/quality options
    capsys.readouterr()
    rc = cli.main([
        "onboard", "--non-interactive", "--name", "Clara Study", "--youtube", "@ClaraStudy",
        "--mode", "educational", "--language", "en", "--style", "educational",
        "--aspect", "4:5", "--bgm", str(bgm), "--bgm-db", "-22.0", "--min-score", "50",
        "--json",
    ])
    assert rc == 0
    cli_ob = json.loads(capsys.readouterr().out)["profile"]
    assert cli_ob["default_aspect"] == "4:5"
    assert cli_ob["default_bgm_db"] == -22.0
    assert cli_ob["min_score"] == 50

    # MCP onboard_creator also defaults to neutral auto/custom/pill when mode/style omitted
    srv = mcp_server.build_mcp_server(allowed_roots=[tmp_path], data_dir=tmp_path)
    ob_tool = srv._tool_manager.get_tool("onboard_creator").fn
    res = ob_tool(creator_name="Dr Patel", youtube="@DrPatel")
    assert res["ok"] is True
    assert res["profile"]["preferred_mode"] == "auto"
    assert res["profile"]["preferred_editing_style"] == "custom"
    assert res["profile"]["cap_preset"] == "pill"

    # Verify per-project aspect override via NL overrides profile's default_aspect cleanly
    spec_landscape = schema.job_spec_from_prompt(
        "Use my usual style and export 16:9 landscape educational clips.",
        profile="clara-study",
        data_dir=tmp_path,
    )
    assert spec_landscape.editing.aspect == "16:9"
    assert spec_landscape.clipping.min_score == 50

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import package_release
    assert package_release.should_include(Path("local_test_media/podcasts/ep1.mp4")) is False
    assert package_release.should_include(Path("local_test_media/education/lec1.mp4")) is False


def test_real_media_defect_regressions(tmp_path, monkeypatch):
    # 1. Silent intro/outro fade windows NEVER outrank real speech in interview/general modes
    cfg_int = dict(config.DEFAULTS)
    cfg_int["mode"] = "interview"
    cfg_int["profile_mode"] = "interview"
    cfg_int["min_len"] = 10
    cfg_int["max_len"] = 35
    spoken = _make_words(
        "Why did the committee change their methodology? Because longitudinal evidence proved our earlier model incomplete.",
        42.0,
        wps=1.9,
    )
    motion = np.zeros(80, dtype=np.float32)
    motion[0:20] = 0.90  # bright title fade card at start with 0 words
    cands = highlights.heuristic_pick(
        spoken,
        np.zeros(80, dtype=np.float32),
        None,
        0.0,
        75.0,
        cfg_int,
        {"title": "Research Interview", "name": "Guest", "topic": "interview"},
        visual={"motion": motion, "scene_cuts": np.zeros(80, dtype=np.float32)},
    )
    assert cands and all(c["start"] >= 35.0 for c in cands), "silent fade intro must not beat spoken interview"

    # 2. Topic label underscores + non-gaming HUD wording + acronym preservation
    title_pr = highlights.generate_clip_title(
        win_words=[], kind="visual", start_sec=0.0, end_sec=20.0, peak_db=0.0, vis_sig=0.85, hud_sig=0.60,
        cuts_count=0.0, video={"title": "Demo", "topic": "product_review"}, cfg={"mode": "product_review"},
    )
    assert "_" not in title_pr and "HUD" not in title_pr
    title_fbi = highlights.generate_clip_title(
        win_words=[{"s": 1.0, "e": 1.4, "w": "How"}, {"s": 1.4, "e": 1.8, "w": "the"}, {"s": 1.8, "e": 2.2, "w": "fbi"}, {"s": 2.2, "e": 2.8, "w": "works"}],
        kind="insight", start_sec=0.0, end_sec=20.0, peak_db=0.0, vis_sig=0.2, hud_sig=0.0,
        cuts_count=0.0, video={"title": "Talk", "topic": "podcast"}, cfg={"mode": "podcast"},
    )
    assert "FBI" in title_fbi

    # 3. Bare punctuation-only Whisper tokens dropped cleanly
    cleaned = transcribe.clean_words([
        {"s": 0.5, "e": 0.7, "w": ".", "p": 0.2},
        {"s": 0.8, "e": 1.2, "w": "Hello", "p": 0.95},
        {"s": 1.25, "e": 1.4, "w": ",", "p": 0.3},
    ])
    assert [w["w"] for w in cleaned] == ["Hello"]

    # 4. Medium-shot human speaker in interview mode uses crop/blur, never gaming stack split
    vid = tmp_path / "interview_wide.mp4"
    common.run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24:duration=4",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(vid),
    ])
    monkeypatch.setattr(
        frame,
        "faces",
        lambda frames: [(i, 110.0, 60.0, 26.0, 26.0, (115.0, 76.0, 16.0, 7.0)) for i in range(len(frames))],
    )
    cfg_f = config.load({"aspect": "9:16", "mode": "interview", "profile_mode": "interview", "layout": "auto"}, data_dir=tmp_path)
    _, look, _ = frame.plan(vid, 0.0, 3.0, common.probe(vid), cfg_f, {}, None)
    assert look in ("crop", "blur"), f"interview must never split into gaming stack (got {look})"


