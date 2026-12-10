"""Coherent social-video editing styles, restraint rules, and structured Editing Decision Lists (EDL)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EditingStyleSpec:
    name: str
    description: str
    cap_preset: str = "hormozi"
    color_preset: str = "none"
    jump_cuts: bool = False
    punch_zoom: bool = False
    max_zooms: int = 2
    zoom_intensity: float = 0.07
    min_zoom_gap_sec: float = 5.0
    fade_io: bool = True
    progress_bar: bool = False
    speed_factor: float = 1.0
    audio_denoise: bool = False
    audio_compress: bool = False
    bgm_ducking: bool = True
    lower_third: bool = False
    defaults: dict[str, Any] = field(default_factory=dict)


EDITING_STYLES: dict[str, EditingStyleSpec] = {
    "viral_gaming": EditingStyleSpec(
        name="viral_gaming",
        description="High-retention gaming edit with vibrant color, Hormozi captions, progress bar, jump cuts, and restrained peak zooms.",
        cap_preset="hormozi",
        color_preset="vibrant",
        jump_cuts=True,
        punch_zoom=True,
        max_zooms=3,
        zoom_intensity=0.07,
        min_zoom_gap_sec=5.5,
        fade_io=True,
        progress_bar=True,
        lower_third=True,
    ),
    "clean_gaming": EditingStyleSpec(
        name="clean_gaming",
        description="Preserves raw gameplay rhythm with crisp pill captions, light brighten, fade edges, and zero zoom distractions.",
        cap_preset="pill",
        color_preset="clean",
        jump_cuts=False,
        punch_zoom=False,
        max_zooms=0,
        fade_io=True,
        progress_bar=False,
        lower_third=False,
    ),
    "cinematic": EditingStyleSpec(
        name="cinematic",
        description="Measured film-grade pacing with cinematic subtitles, deeper contrast, soft fades, and zero harsh cuts or zooms.",
        cap_preset="cinematic",
        color_preset="cinematic",
        jump_cuts=False,
        punch_zoom=False,
        max_zooms=0,
        fade_io=True,
        progress_bar=False,
        lower_third=False,
    ),
    "podcast": EditingStyleSpec(
        name="podcast",
        description="Dialogue-first podcast edit with vocal denoising/compression, dead-air trimming, speaker-colored pill captions, and lower-third.",
        cap_preset="pill",
        color_preset="clean",
        jump_cuts=True,
        punch_zoom=False,
        max_zooms=0,
        fade_io=True,
        audio_denoise=True,
        audio_compress=True,
        lower_third=True,
    ),
    "educational": EditingStyleSpec(
        name="educational",
        description="Clear instructional pacing: clean vocal mastering, dead-air jump cuts, crisp readable captions, progress bar, and topic lower-third.",
        cap_preset="pill",
        color_preset="clean",
        jump_cuts=True,
        punch_zoom=False,
        max_zooms=0,
        fade_io=True,
        progress_bar=True,
        audio_denoise=True,
        audio_compress=True,
        lower_third=True,
    ),
    "storytelling": EditingStyleSpec(
        name="storytelling",
        description="Preserves natural dramatic pauses while softening transitions and keeping minimal non-intrusive subtitles.",
        cap_preset="minimal",
        color_preset="clean",
        jump_cuts=False,
        punch_zoom=False,
        max_zooms=1,
        zoom_intensity=0.05,
        min_zoom_gap_sec=10.0,
        fade_io=True,
        progress_bar=False,
    ),
    "funny_moments": EditingStyleSpec(
        name="funny_moments",
        description="Tight comedic timing with dead-air removal, MrBeast punchy captions, and restrained zooms only on top audio spikes.",
        cap_preset="mrbeast",
        color_preset="vibrant",
        jump_cuts=True,
        punch_zoom=True,
        max_zooms=2,
        zoom_intensity=0.08,
        min_zoom_gap_sec=6.0,
        fade_io=True,
        progress_bar=False,
    ),
    "minimal": EditingStyleSpec(
        name="minimal",
        description="Unobtrusive lower-third minimal subtitles, neutral color, no zoom bursts or clutter.",
        cap_preset="minimal",
        color_preset="none",
        jump_cuts=False,
        punch_zoom=False,
        max_zooms=0,
        fade_io=True,
        progress_bar=False,
    ),
    "high_energy": EditingStyleSpec(
        name="high_energy",
        description="Fast-paced 1.06x tempo boost with vibrant color, Hormozi captions, progress bar, and capped dynamic reaction zooms.",
        cap_preset="hormozi",
        color_preset="vibrant",
        jump_cuts=True,
        punch_zoom=True,
        max_zooms=4,
        zoom_intensity=0.08,
        min_zoom_gap_sec=4.5,
        fade_io=True,
        progress_bar=True,
        speed_factor=1.06,
    ),
    "custom": EditingStyleSpec(
        name="custom",
        description="Honors caller/user explicit settings without style overrides.",
    ),
}


def get_editing_style(name: str | None) -> EditingStyleSpec:
    key = (name or "custom").lower().strip().replace("-", "_").replace(" ", "_")
    return EDITING_STYLES.get(key, EDITING_STYLES["custom"])


def apply_editing_style(cfg: dict[str, Any], explicit_keys: set[str] | None = None) -> dict[str, Any]:
    """Resolve an editing style onto `cfg` while preserving explicit user overrides."""
    style_name = str(cfg.get("editing_style") or "custom").lower().strip().replace("-", "_").replace(" ", "_")
    if style_name == "custom" or style_name not in EDITING_STYLES:
        return dict(cfg)
    spec = EDITING_STYLES[style_name]
    explicit = explicit_keys if explicit_keys is not None else set(cfg.get("_explicit") or ())
    out = dict(cfg)
    style_map = {
        "cap_preset": spec.cap_preset,
        "color_preset": spec.color_preset,
        "jump_cuts": spec.jump_cuts,
        "punch_zoom": spec.punch_zoom,
        "max_zooms": spec.max_zooms,
        "zoom_intensity": spec.zoom_intensity,
        "fade_io": spec.fade_io,
        "progress_bar": spec.progress_bar,
        "speed_factor": spec.speed_factor,
        "audio_denoise": spec.audio_denoise,
        "audio_compress": spec.audio_compress,
        "bgm_ducking": spec.bgm_ducking,
        "lower_third": spec.lower_third,
    }
    for key, val in style_map.items():
        if key not in explicit:
            out[key] = val
    out["editing_style"] = spec.name
    return out


def select_restrained_zoom_spikes(
    spike_times: list[float] | None,
    length: float,
    max_zooms: int = 3,
    min_gap: float = 5.0,
) -> list[float]:
    """Filter spike timestamps to well-spaced, non-spam reaction zoom triggers."""
    if not spike_times or max_zooms <= 0:
        return []
    chosen: list[float] = []
    for t in sorted(float(x) for x in spike_times):
        if t < 0.4 or t > max(1.0, length - 1.1):
            continue
        if not chosen or (t - chosen[-1]) >= min_gap:
            chosen.append(round(t, 2))
        if len(chosen) >= max_zooms:
            break
    return chosen


def build_edl(
    clip_id: str,
    length: float,
    look: str,
    cfg: dict[str, Any],
    applied_zooms: list[float],
    mute_spans: list[tuple[float, float]],
    jump_cuts_info: dict[str, Any] | None = None,
    has_title: bool = False,
    has_watermark: bool = False,
    has_lower_third: bool = False,
    has_cta: bool = False,
    overlay_notes: dict[str, Any] | None = None,
    freeze_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an explainable Editing Decision List documenting what was applied, when, and why."""
    style = str(cfg.get("editing_style") or "custom")
    decisions: list[dict[str, Any]] = [
        {
            "category": "framing",
            "action": f"layout:{look}",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"aspect": cfg.get("aspect"), "width": cfg.get("width"), "height": cfg.get("height")},
            "why": f"Selected '{look}' framing for {cfg.get('aspect')} output without distorting subjects.",
        }
    ]
    if jump_cuts_info and jump_cuts_info.get("cuts", 0) > 0:
        decisions.append({
            "category": "pacing",
            "action": "silence_jump_cuts",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": jump_cuts_info,
            "why": f"Trimmed {jump_cuts_info.get('trimmed_sec', 0.0)}s of dead air while protecting speech padding.",
        })
    spd = float(cfg.get("speed_factor", 1.0) or 1.0)
    if abs(spd - 1.0) > 0.01:
        decisions.append({
            "category": "pacing",
            "action": "speed_ramp",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"factor": spd},
            "why": f"Applied subtle {spd:.2f}x playback pacing from style '{style}'.",
        })
    if str(cfg.get("color_preset") or "none") != "none":
        decisions.append({
            "category": "color",
            "action": f"color_grade:{cfg['color_preset']}",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"preset": cfg["color_preset"]},
            "why": f"Applied '{cfg['color_preset']}' tone balance matching editing style '{style}'.",
        })
    zoom_amt = float(cfg.get("zoom_intensity", 0.08) or 0.08)
    for zt in applied_zooms:
        decisions.append({
            "category": "zoom",
            "action": "reaction_punch_zoom",
            "start_sec": zt,
            "end_sec": round(min(length, zt + 0.85), 2),
            "params": {"scale_boost": round(1.0 + zoom_amt, 3)},
            "why": "Coordinated gentle zoom pulse aligned to verified audio reaction spike.",
        })
    if cfg.get("cap_preset") and cfg.get("cap_preset") != "none":
        decisions.append({
            "category": "caption",
            "action": f"captions:{cfg['cap_preset']}",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"cap_y": cfg.get("cap_y"), "dual_language": bool(cfg.get("dual_language"))},
            "why": f"Burned non-overlapping '{cfg['cap_preset']}' captions inside vertical safe margins.",
        })
    if freeze_info and freeze_info.get("applied"):
        decisions.append({
            "category": "effect",
            "action": "freeze_frame",
            "start_sec": round(float(freeze_info.get("at_sec", 0.0)), 2),
            "end_sec": round(float(freeze_info.get("at_sec", 0.0)) + float(freeze_info.get("hold_sec", 1.0)), 2),
            "params": freeze_info,
            "why": f"Inserted {freeze_info.get('hold_sec', 1.0)}s freeze-moment highlight hold.",
        })
    ov = overlay_notes or {}
    if has_title or "title" in ov:
        t_info = ov.get("title") or {}
        decisions.append({
            "category": "overlay",
            "action": f"title_card:{cfg.get('title_style', 'pill')}",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": t_info,
            "why": str(t_info.get("why") or "Top hook title bar placed clear of facecam seam and mobile UI."),
        })
    if has_lower_third or "lower_third" in ov:
        lt_info = ov.get("lower_third") or {}
        decisions.append({
            "category": "overlay",
            "action": "lower_third",
            "start_sec": 0.4,
            "end_sec": round(min(length, 4.0), 2),
            "params": lt_info,
            "why": str(lt_info.get("why") or "Brief opening lower-third identifies topic/creator without permanent clutter."),
        })
    if has_watermark or "watermark" in ov:
        wm_info = ov.get("watermark") or {}
        decisions.append({
            "category": "branding",
            "action": "creator_watermark",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"position": cfg.get("watermark_pos"), "opacity": cfg.get("watermark_opacity"), **wm_info},
            "why": str(wm_info.get("why") or "Placed user-configured social badge/logo in collision-free safe corner."),
        })
    if has_cta or "cta" in ov:
        cta_info = ov.get("cta") or {}
        decisions.append({
            "category": "branding",
            "action": "end_cta_banner",
            "start_sec": round(max(0.0, length - 3.5), 2),
            "end_sec": round(length, 2),
            "params": {"text": cfg.get("cta_text"), **cta_info},
            "why": str(cta_info.get("why") or "Timed CTA pill placed cleanly inside mobile safe zones."),
        })
    if cfg.get("fade_io"):
        decisions.append({
            "category": "transition",
            "action": "fade_in_out",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {"fade_sec": 0.35},
            "why": "Soft video/audio fades eliminate harsh loop/cut clicks.",
        })
    if cfg.get("loudness") is not None or cfg.get("bgm") or mute_spans:
        decisions.append({
            "category": "audio",
            "action": "audio_mastering",
            "start_sec": 0.0,
            "end_sec": round(length, 2),
            "params": {
                "target_lufs": cfg.get("loudness"),
                "denoise": bool(cfg.get("audio_denoise")),
                "compress": bool(cfg.get("audio_compress")),
                "bgm_ducking": bool(cfg.get("bgm") and cfg.get("bgm_ducking", True)),
                "profanity_mutes": len(mute_spans),
            },
            "why": "Balanced speech intelligibility, loudness normalization, and ducked BGM.",
        })

    return {
        "clip_id": clip_id,
        "editing_style": style,
        "duration_sec": round(length, 2),
        "source_preserved": True,
        "decision_count": len(decisions),
        "decisions": decisions,
    }
