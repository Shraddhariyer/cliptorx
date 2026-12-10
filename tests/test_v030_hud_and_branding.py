"""Step 7 tests: Animated/timed watermarks, face/HUD collision avoidance, and gaming layouts."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from cliptorx import branding, config, frame, produce
from cliptorx.common import probe, run


def _make_gameplay_with_hud(path, duration: float = 4.0) -> None:
    # 1280x720 source with moving pattern + crisp static corner minimap box + cam border
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
        "-vf", (
            "drawbox=x=18:y=18:w=180:h=160:color=0x102030@0.9:t=fill,"
            "drawbox=x=18:y=18:w=180:h=160:color=yellow:t=3,"
            "drawbox=x=920:y=460:w=330:h=230:color=0x301520@0.95:t=fill,"
            "drawbox=x=920:y=460:w=330:h=230:color=white:t=3"
        ),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", str(path),
    ])


def test_detect_hud_zones_static_vs_moving():
    rng = np.random.default_rng(7)
    # 6 frames with dynamic background + static textured minimap in top-left & top-center scoreboard
    frames = rng.integers(30, 180, size=(6, 360, 640, 3), dtype=np.uint8)
    for f in frames:
        # Static grid lines in top-left minimap box
        f[10:90, 10:120] = 20
        f[20:80:10, 20:110] = 235
        f[20:80, 20:110:15] = 235
        # Static top-center scoreboard strip
        f[6:32, 220:420] = 30
        f[14:24, 240:400:20] = 240

    hud = frame.detect_hud_zones(frames, game_preset="valorant")
    names = {r[0] for r in hud["hud_rects"]}
    assert hud["preset"] == "valorant"
    assert hud["minimap_corner"] == "top-left"
    assert "minimap" in names
    assert "scoreboard" in names


def test_watermark_avoids_pip_face_and_caption_band():
    avoid = [(660, 80, 380, 280)]  # Occupied top-right region (e.g. PiP facecam)
    wx, wy = branding.resolve_safe_watermark_xy(
        "top-right", W=1080, H=1920, ww=260, wh=64, cap_y=0.70, avoid_rects=avoid
    )
    # Should automatically pick top-left away from occupied top-right rect & caption band
    assert wx < 400
    assert wy < 200
    assert branding._rect_intersection((wx, wy, 260, 64), avoid[0]) == 0


def test_logo_only_and_text_only_watermarks(tmp_path):
    logo_path = tmp_path / "logo.png"
    im = Image.new("RGBA", (64, 64), (255, 190, 0, 255))
    ImageDraw.Draw(im).ellipse((10, 10, 54, 54), fill=(15, 25, 45, 255))
    im.save(logo_path)

    cfg = config.load({"watermark": None})
    logo_only = branding.render_brand_watermark(cfg, tmp_path / "wm_logo.png", social_handles=None, logo_path=logo_path)
    assert logo_only is not None and logo_only[0].is_file()

    cfg_text = config.load({"watermark": "@SoloCreator"})
    text_only = branding.render_brand_watermark(cfg_text, tmp_path / "wm_txt.png")
    assert text_only is not None and text_only[0].is_file()


def test_real_ffmpeg_pip_stack_bottom_and_animated_watermarks(tmp_path):
    src = tmp_path / "gameplay.mp4"
    _make_gameplay_with_hud(src, duration=4.0)

    logo_path = tmp_path / "creator_logo.png"
    Image.new("RGBA", (64, 64), (0, 210, 255, 255)).save(logo_path)

    words = [
        {"w": "clutch", "s": 0.4, "e": 0.9},
        {"w": "moment", "s": 1.0, "e": 1.6},
        {"w": "bro", "s": 1.8, "e": 2.3},
    ]

    # 1. PiP + animated entrance/exit watermark + logo + multi-handle + BGMI game preset
    cfg_pip = config.load({
        "layout": "pip",
        "game_preset": "bgmi",
        "aspect": "9:16",
        "cap_preset": "minimal",
        "watermark_mode": "animated",
        "watermark_fade_sec": 0.35,
        "watermark_pos": "top-right",
        "social_handles": {"youtube": "@ClutchYT", "instagram": "@ClutchIG"},
        "logo_path": str(logo_path),
        "video_height": 720,
    }, data_dir=tmp_path)
    out_pip = tmp_path / "clip_pip.mp4"
    look1, ass1, _ = produce._render_from_source(
        src,
        0.0,
        3.5,
        words,
        "BGMI CLUTCH",
        tmp_path / "work1",
        "01_pip",
        out_pip,
        cfg_pip,
        memory={},
        forced_cam=(0.72, 0.64, 0.25, 0.32),
        fast=False,
    )
    assert look1 == "pip"
    assert ass1 and ass1.is_file()
    p1 = probe(out_pip)
    assert p1["width"] == 1080 and p1["height"] == 1920 and p1["duration"] >= 3.0

    # 2. stack_bottom + timed watermark
    cfg_bot = config.load({
        "layout": "stack_bottom",
        "aspect": "9:16",
        "cap_preset": "hormozi",
        "watermark": "@StackCreator",
        "watermark_mode": "timed",
        "watermark_duration": 2.5,
        "watermark_pos": "top-left",
        "video_height": 720,
    }, data_dir=tmp_path)
    out_bot = tmp_path / "clip_bottom.mp4"
    look2, _, _ = produce._render_from_source(
        src,
        0.0,
        3.5,
        words,
        "BOTTOM CAM",
        tmp_path / "work2",
        "02_bottom",
        out_bot,
        cfg_bot,
        memory={},
        forced_cam=(0.72, 0.64, 0.25, 0.32),
        fast=False,
    )
    assert look2 == "stack_bottom"
    p2 = probe(out_bot)
    assert p2["width"] == 1080 and p2["height"] == 1920 and p2["duration"] >= 3.0
