"""Phase 4 unit + real FFmpeg integration tests: effects, branding, profanity, BGM ducking, clean & platform exports."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from cliptorx import branding, cli, common, config, effects, exports, produce, transcribe


def _synth_video_and_bgm(tmp: Path) -> tuple[Path, Path, Path]:
    """Generate a tiny 1280x720 source clip, BGM wav, and logo PNG."""
    src = tmp / "input.mp4"
    bgm = tmp / "bgm.wav"
    logo = tmp / "logo.png"

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=duration=5:size=1280x720:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", str(src),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "sine=frequency=220:duration=5",
            str(bgm),
        ],
        check=True,
    )
    Image.new("RGBA", (64, 64), (255, 212, 0, 255)).save(logo)
    return src, bgm, logo


def test_profanity_mask_and_clipping_check():
    words = [
        {"s": 0.2, "e": 0.6, "w": "This"},
        {"s": 0.7, "e": 1.1, "w": "shit"},
        {"s": 1.2, "e": 1.6, "w": "customword"},
    ]
    masked, spans = effects.mask_profanity(words, extra_words=["customword"])
    assert masked[0]["w"] == "This"
    assert masked[1]["w"].startswith("s*")
    assert masked[2]["w"].startswith("c*")
    assert len(spans) == 2

    clean_sig = np.array([0.1, -0.5, 0.4], dtype=np.float32)
    clip_sig = np.array([1.0, -1.0, 0.5], dtype=np.float32)
    assert effects.check_audio_clipping(clean_sig)["clipped_ratio"] == 0.0
    assert effects.check_audio_clipping(clip_sig)["clipped_ratio"] > 0.5
    assert exports.get_platform_profile("tiktok").max_seconds >= 180


def test_branding_multi_handle_watermark_logo_and_collision_avoidance(tmp_path: Path):
    cfg = config.load({"width": 1080, "height": 1920, "watermark_opacity": 0.8})
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (64, 64), (0, 200, 255, 255)).save(logo)

    res = branding.render_brand_watermark(
        cfg,
        tmp_path / "wm.png",
        social_handles={"youtube": "@HeroPlays", "instagram": "@hero.ig", "tiktok": "@herott"},
        logo_path=logo,
    )
    assert res is not None
    wm_path, ww, wh = res
    assert wm_path.exists() and ww > 100 and wh > 30

    # Caption band centered at 0.70 * 1920 = 1344; bottom-right placement avoids collision
    wx, wy = branding.resolve_safe_watermark_xy("bottom-right", 1080, 1920, ww, wh, cap_y=0.70, seam_y=768)
    assert abs((wy + wh / 2) - 1344) >= (wh / 2 + 85)
    assert abs((wy + wh / 2) - 768) >= (wh / 2 + 45)
    assert 0 <= wx <= 1080 - ww

    cta = branding.render_cta_banner("Subscribe & Follow!", cfg, tmp_path / "cta.png")
    assert cta is not None and cta[0].exists()


def test_real_ffmpeg_render_with_effects_ducking_branding_clean_and_platforms(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(branding, "DATA_DIR", tmp_path)
    src, bgm, logo = _synth_video_and_bgm(tmp_path)

    # Save a brand kit and reference it via config
    branding.save_brand_kit(
        "creator_one",
        {
            "enabled": True,
            "creator_name": "Creator One",
            "social_handles": {"youtube": "@CreatorYT", "instagram": "@creator.ig"},
            "logo_path": str(logo),
            "call_to_action": {"enabled": True, "text": "Follow @CreatorYT"},
            "watermark": {"enabled": True, "position": "top_right", "opacity": 0.85},
        },
        data_dir=tmp_path,
    )

    # Stub Whisper so test runs purely against FFmpeg without network/model downloads
    fake_words = [
        {"s": 0.3, "e": 0.8, "w": "This"},
        {"s": 0.9, "e": 1.4, "w": "fucking"},
        {"s": 1.5, "e": 2.2, "w": "worked"},
        {"s": 2.3, "e": 3.5, "w": "amazingly!"},
    ]
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: (fake_words, "en"))

    cfg = config.load(
        {
            "aspect": "9:16",
            "video_height": 720,
            "crf": 28,
            "x264_preset": "ultrafast",
            "layout": "crop",
            "cap_preset": "hormozi",
            "color_preset": "vibrant",
            "fade_io": True,
            "progress_bar": True,
            "profanity_mute": True,
            "audio_denoise": True,
            "audio_compress": True,
            "bgm": str(bgm),
            "bgm_db": -22.0,
            "bgm_ducking": True,
            "loudness": -14,
            "brand_kit": "creator_one",
            "export_clean": True,
            "export_thumbnail": True,
            "export_platforms": ["youtube_shorts", "youtube_landscape"],
        },
        data_dir=tmp_path,
    )
    # Match config resolution down to 540x960 for fast CI render
    cfg["width"], cfg["height"] = 540, 960

    work = tmp_path / "work"
    outdir = tmp_path / "out"
    work.mkdir()
    outdir.mkdir()
    ctx = {
        "work": work,
        "outdir": outdir,
        "url": str(src),
        "args": [],
        "meta": {"is_local": True, "local_path": str(src), "title": "Test Video", "name": "Test", "has_audio": True},
        "audio": None,
        "language": "en",
        "prompt_hint": None,
        "spike_db": None,
        "cam": None,
        "fast": False,
    }
    pick = {
        "start": 0.2,
        "end": 4.2,
        "type": "hype",
        "title": "INSANE TEST CLIP",
        "caption": "What a moment!",
        "hashtags": ["#gaming", "#shorts"],
        "score": 92,
        "why": "audio+speech excitement",
        "score_breakdown": {"audio_spike": 100, "speech_hook": 85},
    }

    rec = produce.make(1, pick, ctx, cfg, {})

    final_mp4 = outdir / rec["file"]
    clean_mp4 = outdir / "clean" / f"{rec['id']}.mp4"
    thumb_jpg = outdir / "thumbnails" / f"{rec['id']}.jpg"
    pkg_json = outdir / "packages" / f"{rec['id']}.json"
    land_mp4 = outdir / "exports" / "youtube_landscape" / f"{rec['id']}.mp4"

    assert final_mp4.is_file() and final_mp4.stat().st_size > 5000
    assert clean_mp4.is_file() and clean_mp4.stat().st_size > 5000
    assert thumb_jpg.is_file() and thumb_jpg.stat().st_size > 500
    assert pkg_json.is_file()
    assert land_mp4.is_file() and land_mp4.stat().st_size > 5000

    p_final = common.probe(final_mp4)
    p_land = common.probe(land_mp4)
    assert p_final["width"] == 540 and p_final["height"] == 960 and p_final["has_audio"]
    assert p_land["width"] == 1920 and p_land["height"] == 1080

    # Verify profanity masking in captions JSON + SRT while raw transcript stays intact
    cap_saved = json.loads((outdir / ".studio" / rec["id"] / "captions.json").read_text(encoding="utf-8"))
    raw_saved = json.loads((outdir / ".studio" / rec["id"] / "transcript_raw.json").read_text(encoding="utf-8"))
    srt_text = (outdir / f"{rec['id']}.srt").read_text(encoding="utf-8")
    words_txt = " ".join(w["w"] for w in cap_saved["words"])
    raw_txt = " ".join(w["w"] for w in raw_saved["words"])
    assert "fucking" not in words_txt.lower()
    assert "fucking" not in srt_text.lower()
    assert "fucking" in raw_txt.lower()

    # Verify metadata package
    pkg_data = json.loads(pkg_json.read_text(encoding="utf-8"))
    assert pkg_data["title"] == "INSANE TEST CLIP"
    assert "#gaming" in pkg_data["hashtags"]


def test_real_ffmpeg_intro_outro_stitch(tmp_path: Path):
    src, _, _ = _synth_video_and_bgm(tmp_path)
    intro = tmp_path / "intro.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1.0",
            str(intro),
        ],
        check=True,
    )
    out = tmp_path / "stitched.mp4"
    effects.stitch_intro_outro(src, out, intro_path=intro, outro_path=None, W=360, H=640, fps=24.0)
    info = common.probe(out)
    assert info["width"] == 360 and info["height"] == 640
    assert info["duration"] >= 5.5


def test_brand_cli_create_with_multi_handles(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(branding, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    rc = cli.main([
        "brand", "create", "mygaming",
        "--creator", "GamerX",
        "--youtube", "@GamerX",
        "--instagram", "@gamerx.ig",
        "--twitch", "gamerxtv",
        "--cta", "Follow @GamerX",
        "--json",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["brand"]["social_handles"]["youtube"] == "@GamerX"
    assert payload["brand"]["call_to_action"]["text"] == "Follow @GamerX"
