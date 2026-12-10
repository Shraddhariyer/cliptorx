"""Step 6 tests: Creator onboarding, multi-profile management, NL overrides, and release exclusion."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import package_release  # noqa: E402

from cliptorx import cli, common, config, creator, schema  # noqa: E402
from cliptorx.common import Problem  # noqa: E402


def test_creator_profile_crud_missing_fields_and_security(tmp_path):
    pdir = creator.profiles_dir(tmp_path)
    assert pdir == tmp_path / "profiles"
    assert len(creator.missing_onboarding_fields(None)) >= 6

    prof1 = creator.CreatorProfile(
        slug="gaming-main",
        creator_name="Arjun Plays",
        social_handles={"youtube": "@ArjunPlays", "instagram": "@arjun.ig"},
        preferred_mode="gaming",
        preferred_caption_language="hinglish",
        preferred_editing_style="viral_gaming",
        default_min_len=25,
        default_max_len=55,
        default_platforms=["youtube_shorts", "instagram_reels"],
        watermark_pos="top-right",
    )
    creator.save_profile(prof1, set_active=True, data_dir=tmp_path)

    prof2 = creator.CreatorProfile(
        slug="podcast-cast",
        creator_name="Tech Adda",
        social_handles={"youtube": "@TechAdda"},
        preferred_mode="podcast",
        preferred_caption_language="en",
        preferred_editing_style="podcast",
        default_min_len=35,
        default_max_len=59,
        default_platforms=["youtube_shorts"],
    )
    creator.save_profile(prof2, set_active=False, data_dir=tmp_path)

    listed = creator.list_profiles(data_dir=tmp_path)
    assert {p["slug"] for p in listed} == {"gaming-main", "podcast-cast"}
    assert creator.get_active_profile_name(data_dir=tmp_path) == "gaming-main"
    assert creator.missing_onboarding_fields(prof1) == []

    creator.set_active_profile("podcast-cast", data_dir=tmp_path)
    assert creator.load_profile(data_dir=tmp_path).slug == "podcast-cast"

    with pytest.raises(Problem):
        creator.load_profile("../outside", data_dir=tmp_path)


def test_nl_profile_overrides_and_last_project_style(tmp_path):
    prof = creator.CreatorProfile(
        slug="mygaming",
        creator_name="Alex",
        social_handles={"youtube": "@AlexYT", "instagram": "@alex.reels"},
        preferred_mode="gaming",
        preferred_caption_language="hinglish",
        preferred_editing_style="viral_gaming",
        default_min_len=24,
        default_max_len=52,
        default_platforms=["youtube_shorts", "instagram_reels"],
    )
    creator.save_profile(prof, set_active=True, data_dir=tmp_path)

    # 1. "Use my usual gaming style."
    spec1 = schema.job_spec_from_prompt(
        "Use my usual gaming style on stream.mp4",
        sources=["stream.mp4"],
        data_dir=tmp_path,
    )
    assert spec1.clipping.mode == "gaming"
    assert spec1.editing.editing_style == "viral_gaming"
    assert spec1.transcription.language == "hinglish"
    assert spec1.transcription.romanize is True
    assert spec1.clipping.min_len == 24 and spec1.clipping.max_len == 52
    assert spec1.branding.social_handles == {"youtube": "@AlexYT", "instagram": "@alex.reels"}

    # 2. "Use my YouTube branding but remove Instagram from this clip."
    spec2 = schema.job_spec_from_prompt(
        "Use my YouTube branding but remove Instagram from this clip.",
        sources=["stream.mp4"],
        data_dir=tmp_path,
    )
    assert spec2.branding.social_handles == {"youtube": "@AlexYT"}
    assert "instagram" not in (spec2.branding.watermark.text or "").lower()

    # 3. "Make these clips more cinematic than usual."
    spec3 = schema.job_spec_from_prompt(
        "Make these clips more cinematic than usual.",
        sources=["stream.mp4"],
        data_dir=tmp_path,
    )
    assert spec3.editing.editing_style == "cinematic"
    assert spec3.editing.cap_preset == "cinematic"
    assert spec3.branding.social_handles == {"youtube": "@AlexYT", "instagram": "@alex.reels"}

    # 4. "Keep the same caption style as my previous project."
    creator.record_last_project_style(
        {"cap_preset": "karaoke", "cap_color": "00FFAA", "cap_active": "FF0088", "speaker_colors": True},
        data_dir=tmp_path,
    )
    cfg_prev, notes = creator.apply_creator_profile_nl(
        "Keep the same caption style as my previous project.",
        config.load(data_dir=tmp_path),
        data_dir=tmp_path,
    )
    assert cfg_prev["cap_preset"] == "karaoke"
    assert cfg_prev["cap_color"] == "00FFAA"
    assert cfg_prev["speaker_colors"] is True
    assert any("previous project" in n.lower() for n in notes)


def test_cli_onboard_profile_and_dry_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)

    rc = cli.main([
        "onboard", "--name", "DeskTester", "--slug", "desktester",
        "--youtube", "@DeskYT", "--instagram", "@DeskIG",
        "--mode", "gaming", "--language", "hinglish", "--style", "viral_gaming",
        "--platforms", "youtube_shorts,instagram_reels", "--set-default", "--json",
    ])
    assert rc == 0
    out_ob = json.loads(capsys.readouterr().out)
    assert out_ob["ok"] is True
    assert out_ob["profile"]["slug"] == "desktester"
    assert out_ob["missing"] == []

    rc2 = cli.main(["profile", "list", "--json"])
    assert rc2 == 0
    out_list = json.loads(capsys.readouterr().out)
    assert out_list["active"] == "desktester"

    rc3 = cli.main([
        "clip", "vid.mp4", "--prompt", "Use my YouTube branding but remove Instagram from this clip.",
        "--dry-run", "--json",
    ])
    assert rc3 == 0
    out_dry = json.loads(capsys.readouterr().out)
    assert out_dry["job"]["branding"]["social_handles"] == {"youtube": "@DeskYT"}


def test_user_profiles_excluded_from_release_zip():
    assert package_release.should_include(Path("src/cliptorx/creator.py")) is True
    assert package_release.should_include(Path("profiles/mygaming.json")) is False
    assert package_release.should_include(Path("brand-kits/default.json")) is False
    assert package_release.should_include(Path("settings.json")) is False
    assert package_release.should_include(Path("active_profile.txt")) is False
