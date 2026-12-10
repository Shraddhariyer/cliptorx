"""Regression tests for unified overlay collision resolution and full effect pipeline wiring."""

from __future__ import annotations

import json
from pathlib import Path

from cliptorx import branding, config, produce, schema
from cliptorx.common import probe, read_json, run


def _make_sample_video(path: Path, dur: float = 4.0) -> None:
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=25:duration={dur}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={dur}",
        "-vf", "drawbox=x=18:y=520:w=220:h=180:color=0x102030@0.9:t=fill",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", str(path),
    ])


def test_unified_overlay_planner_eliminates_pip_title_watermark_and_lower_third_collisions():
    W, H = 1080, 1920
    face_rects = [(670, 96, 368, 220)]  # top-right PiP facecam box
    hud_rects = [(10, 1094, 216, 158)]   # mapped GTA bottom-left minimap inside 656..1264 gameplay
    gameplay_rect = (0, 656, 1080, 608)
    cap_band = branding.caption_safe_rect(W, H, 0.78, True, "hormozi")

    # 1. Title card must NOT overlap PiP box, gameplay strip, HUD, or caption band
    t_plan = branding.resolve_title_placement(
        W, H, tw=760, th=135, look="pip", seam_y=None, cfg={"title_top": 0.07},
        face_rects=face_rects, hud_rects=hud_rects, gameplay_rect=gameplay_rect,
        caption_band=cap_band, has_progress_bar=True,
    )
    t_rect = (t_plan["x"], t_plan["y"], t_plan["w"], t_plan["h"])
    assert t_plan["hard_overlap"] == 0
    assert branding._rect_intersection(t_rect, face_rects[0]) == 0
    assert branding._rect_intersection(t_rect, gameplay_rect) == 0

    placed = [t_rect]

    # 2. Watermark avoids PiP facecam, placed title card, HUD, and captions
    w_plan = branding.resolve_watermark_placement(
        "top-right", W, H, ww=340, wh=56, placed_rects=placed,
        face_rects=face_rects, hud_rects=hud_rects, gameplay_rect=gameplay_rect,
        caption_band=cap_band, seam_y=None, has_progress_bar=True,
    )
    w_rect = (w_plan["x"], w_plan["y"], w_plan["w"], w_plan["h"])
    assert w_plan["hard_overlap"] == 0
    assert branding._rect_intersection(w_rect, face_rects[0]) == 0
    assert branding._rect_intersection(w_rect, t_rect) == 0
    placed.append(w_rect)

    # 3. Lower-third avoids caption band, placed title/watermark, facecam, and HUD
    lt_plan = branding.resolve_lower_third_placement(
        W, H, lw=520, lh=84, placed_rects=placed,
        face_rects=face_rects, hud_rects=hud_rects, gameplay_rect=gameplay_rect,
        caption_band=cap_band, has_progress_bar=True,
    )
    lt_rect = (lt_plan["x"], lt_plan["y"], lt_plan["w"], lt_plan["h"])
    assert lt_plan["hard_overlap"] == 0
    assert branding._rect_intersection(lt_rect, cap_band) == 0
    placed.append(lt_rect)

    # 4. CTA banner honors placement ("top" / "end") without colliding
    cta_top = branding.resolve_cta_placement(
        W, H, cw=360, ch=62, placement="top", placed_rects=placed,
        face_rects=face_rects, hud_rects=hud_rects, gameplay_rect=gameplay_rect,
        caption_band=cap_band, has_progress_bar=True,
    )
    assert cta_top["hard_overlap"] == 0
    assert cta_top["y"] < 656


def test_real_render_all_layouts_freeze_frames_and_slowmo_caption_sync(tmp_path):
    src = tmp_path / "src.mp4"
    _make_sample_video(src, dur=4.0)
    words = [
        {"w": "First", "s": 0.4, "e": 0.9},
        {"w": "clutch", "s": 1.0, "e": 1.5},
        {"w": "second", "s": 2.2, "e": 2.8},
    ]

    # Test real render across pip + stack + stack_bottom + blur with ALL overlays active (zero collisions recorded in EDL)
    for idx, lay in enumerate(("pip", "stack", "stack_bottom", "blur")):
        cfg = config.load({
            "layout": lay,
            "game_preset": "gta",
            "aspect": "9:16",
            "cap_preset": "hormozi",
            "title_style": "pill",
            "lower_third": True,
            "cta_text": "Subscribe Now",
            "cta_placement": "end",
            "progress_bar": True,
            "social_handles": {"youtube": "@TestYT", "instagram": "@TestIG"},
            "watermark_pos": "top-right",
            "watermark_mode": "animated",
            "video_height": 720,
        }, data_dir=tmp_path)
        clips_dir = tmp_path / f"work_{lay}"
        out = tmp_path / f"render_{lay}.mp4"
        forced = (0.72, 0.04, 0.25, 0.28) if lay in ("pip", "stack", "stack_bottom") else None
        look, _, _ = produce._render_from_source(
            src, 0.0, 3.6, words, f"Test {lay.upper()} Hook Title",
            clips_dir, f"0{idx}_{lay}", out, cfg, memory={}, forced_cam=forced, fast=False,
        )
        assert look == lay
        p = probe(out)
        assert p["width"] == 1080 and p["height"] == 1920 and p["duration"] >= 3.2
        edl = read_json(clips_dir / f"0{idx}_{lay}.edl.json")
        # Verify title + watermark geometry in EDL and extracted frame pixels in PiP never overwrite facecam!
        by_act = {d["action"]: d for d in edl["decisions"]}
        if lay == "pip":
            tp = by_act["title_card:pill"]["params"]
            wp = by_act["creator_watermark"]["params"]
            if "x" in tp and "x" in wp:
                assert branding._rect_intersection(
                    (tp["x"], tp["y"], tp["w"], tp["h"]),
                    (wp["x"], wp["y"], wp["w"], wp["h"]),
                ) == 0
            # Extract rendered frame and confirm bright HUD/gameplay band center is untouched by white title pill
            from PIL import Image
            frame_p = tmp_path / "pip_frame.png"
            run(["ffmpeg", "-y", "-v", "error", "-nostdin", "-ss", "1.8", "-i", str(out), "-frames:v", "1", str(frame_p)])
            with Image.open(frame_p) as im:
                assert im.size == (1080, 1920)
                # Top-right PiP zone (inside box around x=860, y=190) must not be solid white title-card fill
                px = im.getpixel((860, 190))
                assert not (px[0] > 240 and px[1] > 240 and px[2] > 240), f"PiP facecam center overwritten: {px}"

    # Verify crop & duo framing plans + real FFmpeg frame extraction as well
    for lay in ("crop", "duo"):
        cfg_c = config.load({"layout": lay, "aspect": "9:16", "cap_preset": "minimal", "video_height": 720}, data_dir=tmp_path)
        wdir_c = tmp_path / f"work_{lay}"
        out_c = tmp_path / f"render_{lay}.mp4"
        forced_c = (0.72, 0.04, 0.25, 0.28) if lay == "duo" else None
        produce._render_from_source(
            src, 0.0, 2.5, words, f"Title {lay}", wdir_c, f"09_{lay}", out_c, cfg_c, memory={}, forced_cam=forced_c, fast=False,
        )
        p_c = probe(out_c)
        assert p_c["width"] == 1080 and p_c["height"] == 1920 and p_c["duration"] >= 2.2

    # Test Freeze Frame + Slow Motion caption rescaling end-to-end through JobSpec -> FFmpeg
    spec = schema.JobSpec.model_validate({
        "editing": {
            "layout": "blur",
            "cap_preset": "minimal",
            "editing_style": "custom",
            "slow_motion": True,
            "freeze_frames": True,
            "freeze_hold_sec": 0.9,
            "audio_denoise": True,
            "audio_compress": True,
        },
        "branding": {
            "enabled": True,
            "call_to_action": {"enabled": True, "text": "Follow!", "placement": "top"},
        },
    })
    cfg_fx = spec.to_cfg(data_dir=tmp_path)
    assert cfg_fx["speed_factor"] == 0.75
    assert cfg_fx["freeze_frames"] is True
    assert cfg_fx["cta_placement"] == "top"
    assert cfg_fx["audio_denoise"] is True
    assert cfg_fx["audio_compress"] is True

    fx_work = tmp_path / "work_fx"
    fx_out = tmp_path / "fx.mp4"
    produce._render_from_source(
        src, 0.0, 2.4, words, "SlowMo Freeze", fx_work, "fx01", fx_out, cfg_fx, memory={}, forced_cam=None, fast=False,
    )
    # 2.4s / 0.75 = 3.2s + 0.9s freeze hold ~= 4.1s
    fx_probe = probe(fx_out)
    assert fx_probe["duration"] >= 3.8
    edl_fx = json.loads((fx_work / "fx01.edl.json").read_text(encoding="utf-8"))
    actions = {d["action"] for d in edl_fx["decisions"]}
    assert "freeze_frame" in actions
    assert "speed_ramp" in actions
    srt_txt = fx_out.with_suffix(".srt").read_text(encoding="utf-8")
    # Third word at 2.2s scaled by /0.75 (~2.93s) and shifted +0.9s after freeze >= 3.5s
    assert "00:00:03," in srt_txt or "00:00:04," in srt_txt
