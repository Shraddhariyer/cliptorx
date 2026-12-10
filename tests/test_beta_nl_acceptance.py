"""Section 6 verification: All 6 natural-language acceptance prompts without source edits."""

from __future__ import annotations

import json
from pathlib import Path

from cliptorx import cli, common, creator, highlights, schema, transcribe
from cliptorx.common import probe, run


def _make_gta_hud_clip(path: Path, dur: float = 20.0, with_audio: bool = True) -> None:
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=25:duration={dur}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={dur}"]
    cmd += [
        "-vf", (
            "drawbox=x=16:y=520:w=180:h=160:color=0x102233@0.9:t=fill,"
            "hue=h='if(between(t,4,15),110*sin(4*t),0)'"
        ),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
    ]
    if with_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    cmd.append(str(path))
    run(cmd)


def _setup_creator(tmp_path: Path) -> None:
    prof = creator.CreatorProfile(
        slug="gtacreator",
        creator_name="RohanPlays",
        social_handles={"youtube": "@RohanYT", "instagram": "@RohanIG"},
        preferred_mode="gaming",
        preferred_caption_language="hinglish",
        preferred_editing_style="viral_gaming",
        default_min_len=6,
        default_max_len=18,
        default_platforms=["youtube_shorts"],
    )
    creator.save_profile(prof, set_active=True, data_dir=tmp_path)


def test_six_representative_nl_prompts_compile_cleanly(tmp_path):
    _setup_creator(tmp_path)

    # 1. GTA + animated Hinglish captions + remove boring sections + preserve gameplay + YT & IG handles
    s1 = schema.job_spec_from_prompt(
        "Create five entertaining GTA shorts from this video. Use animated Hinglish captions, "
        "remove boring sections, preserve gameplay, and add my YouTube and Instagram handles.",
        sources=["gta.mp4"],
        data_dir=tmp_path,
    )
    assert s1.clipping.clips == 5
    assert s1.editing.game_preset == "gta"
    assert s1.editing.preserve_hud is True
    assert s1.editing.jump_cuts is True
    assert s1.transcription.language == "hinglish"
    assert s1.transcription.romanize is True
    assert s1.branding.social_handles == {"youtube": "@RohanYT", "instagram": "@RohanIG"}

    # 2. Silent / no speech highlight prompt
    s2 = schema.job_spec_from_prompt("Find interesting moments even when nobody is speaking.", data_dir=tmp_path)
    assert s2.model_dump()["schema_version"] == "1.0"

    # 3. Usual creator profile + more cinematic
    s3 = schema.job_spec_from_prompt("Use my usual creator profile but make the editing more cinematic.", data_dir=tmp_path)
    assert s3.editing.editing_style == "cinematic"
    assert s3.editing.cap_preset == "cinematic"
    assert s3.branding.social_handles == {"youtube": "@RohanYT", "instagram": "@RohanIG"}

    # 4. Remove Instagram + smaller YouTube watermark
    s4 = schema.job_spec_from_prompt("Remove Instagram branding and make the YouTube watermark smaller.", data_dir=tmp_path)
    assert s4.branding.social_handles == {"youtube": "@RohanYT"}
    assert s4.branding.watermark.scale == 0.72

    # 5. Clean version + captioned version
    s5 = schema.job_spec_from_prompt("Generate a clean version and a captioned version for each clip.", data_dir=tmp_path)
    assert s5.export.include_clean is True
    assert s5.editing.cap_preset != "none"

    # 6. Quality-first strict gating
    s6 = schema.job_spec_from_prompt(
        "Find only genuinely interesting moments. Do not generate unnecessary clips to meet a fixed quantity.",
        data_dir=tmp_path,
    )
    assert s6.clipping.quality_mode == "quality_first"
    assert s6.clipping.min_score >= 52

    # 7. Multi-platform YouTube Shorts & Instagram Reels creator profile + natural-language workflow
    prof_gb = creator.CreatorProfile(
        slug="sample_bay",
        creator_name="Example Gaming Hub",
        social_handles={"youtube": "Example Gaming Hub", "instagram": "@example_gaming"},
        preferred_mode="gaming",
        preferred_caption_language="hinglish",
        preferred_editing_style="viral_gaming",
        default_platforms=["youtube_shorts", "instagram_reels"],
    )
    creator.save_profile(prof_gb, set_active=True, data_dir=tmp_path)
    s7 = schema.job_spec_from_prompt(
        "Analyse my gaming video and identify genuinely entertaining moments. Create professional vertical gaming shorts "
        "suitable for YouTube Shorts and Instagram Reels. Preserve important gameplay elements, keep the facecam visible "
        "if present, remove unnecessary silence, add accurate animated Hinglish captions where speech exists, use suitable "
        "editing effects, and add my YouTube and Instagram branding. Generate clean and captioned versions, thumbnails, "
        "titles, descriptions and hashtags. Only generate clips that are worth publishing.",
        sources=["vod.mp4"],
        data_dir=tmp_path,
    )
    assert set(s7.export.platforms) == {"youtube_shorts", "instagram_reels"}
    assert s7.clipping.mode == "gaming"
    assert s7.clipping.quality_mode == "quality_first" and s7.clipping.min_score >= 52
    assert s7.editing.preserve_hud is True
    assert s7.editing.jump_cuts is True
    assert s7.editing.editing_style == "viral_gaming"
    assert s7.transcription.language == "hinglish" and s7.transcription.romanize is True
    assert s7.branding.social_handles == {"youtube": "Example Gaming Hub", "instagram": "@example_gaming"}
    assert s7.export.include_clean is True and s7.export.include_thumbnail is True


def test_real_cli_execution_of_nl_prompts_silent_clean_and_watermark_delta(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    _setup_creator(tmp_path)

    silent_gta = tmp_path / "gta_silent.mp4"
    _make_gta_hud_clip(silent_gta, dur=18.0, with_audio=False)

    # Prompt #2 + #5 + #4 combined in a real end-to-end silent video execution
    out1 = tmp_path / "out_silent_clean"
    capsys.readouterr()
    rc1 = cli.main([
        "clip", str(silent_gta),
        "--prompt",
        "Find interesting moments even when nobody is speaking. Generate a clean version and a captioned version for each clip. "
        "Remove Instagram branding and make the YouTube watermark smaller.",
        "--clips", "1", "--min", "5", "--max", "14",
        "--min-score", "30", "--brain", "heuristic",
        "--out", str(out1), "--json",
    ])
    assert rc1 == 0
    raw_out = capsys.readouterr().out
    res1 = json.loads(raw_out)
    if not res1["results"][0]["clips"]:
        from cliptorx import store
        db = store.JobStore(data_dir=tmp_path)
        try:
            jid = res1["results"][0]["job_id"]
            raise AssertionError(f"res1={res1}, db_clips={db.list_clips(jid)}")
        finally:
            db.close()
    pdir = Path(res1["results"][0]["outdir"])
    pub_sub = next((pdir / "publish").iterdir())
    assert (pub_sub / "final.mp4").is_file()
    assert (pub_sub / "clean.mp4").is_file()
    assert probe(pub_sub / "final.mp4")["width"] == 1080
    assert (pdir / "PROJECT_SUMMARY.md").is_file()
    job_yaml = (pdir / "job_resolved.yaml").read_text(encoding="utf-8")
    assert "watermark_scale: 0.72" in job_yaml
    assert "instagram" not in (pdir / "job_resolved.yaml").read_text(encoding="utf-8").split("social_handles:")[1].split("\n\n")[0].lower()

    # Prompt #6: strict quality_first rejects weak filler instead of padding low-score slots
    monkeypatch.setattr(
        transcribe,
        "scan",
        lambda *a, **kw: {
            "language": "en",
            "words": [{"s": 1.0, "e": 1.6, "w": "meh"}],
            "volume": [1.0] * 18,
            "blocks": [],
        },
    )
    weak_vid = tmp_path / "weak.mp4"
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", "color=c=black:s=640x360:r=10:d=18",
        "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=18",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(weak_vid),
    ])
    out_weak = tmp_path / "out_weak"
    rc_weak = cli.main([
        "clip", str(weak_vid),
        "--prompt", "Find only genuinely interesting moments. Do not generate unnecessary clips to meet a fixed quantity.",
        "--clips", "5", "--brain", "heuristic", "--out", str(out_weak), "--json",
    ])
    # Must refuse padding weak filler cleanly!
    assert rc_weak == 1
    # Verify unit heuristic pick similarly limits returned clips when fewer meet threshold
    cands = [
        {"start": 0.0, "end": 10.0, "score": 68, "type": "moment"},
        {"start": 12.0, "end": 22.0, "score": 25, "type": "moment"},
    ]
    kept = highlights.best(cands, n=5, min_score=52)
    assert len(kept) == 1 and kept[0]["score"] == 68
