"""Versioned Pydantic JobSpec (JSON/YAML) and deterministic natural-language prompt planner."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from . import config, creator, profiles
from .common import Problem

CONTENT_MODES = (
    "auto", "general", "podcast", "interview", "educational", "tutorial",
    "vlog", "travel", "comedy", "storytelling", "business", "product_review",
    "fitness", "cooking", "sports", "webinar", "presentation", "news",
    "gaming", "livestream", "reaction", "cinematic",
)

PLATFORM_TARGETS = (
    "youtube_shorts", "instagram_reels", "tiktok", "facebook_reels",
    "youtube_landscape", "vertical_generic", "custom",
)

QUALITY_PROFILES = ("lite", "balanced", "quality")


class SourceInput(BaseModel):
    source: str
    audio_track: int = 0
    section: str | None = None


class ClippingConfig(BaseModel):
    mode: Literal[
        "auto", "general", "podcast", "interview", "educational", "tutorial",
        "vlog", "travel", "comedy", "storytelling", "business", "product_review",
        "fitness", "cooking", "sports", "webinar", "presentation", "news",
        "gaming", "livestream", "reaction", "cinematic",
    ] = "auto"
    topic: str = "clips"
    focus: str | None = None
    prompt: str | None = None
    target_platform: Literal[
        "youtube_shorts", "instagram_reels", "tiktok", "facebook_reels",
        "youtube_landscape", "vertical_generic", "custom",
    ] = "youtube_shorts"
    clips: int = Field(default=3, ge=1, le=50)
    min_len: int = Field(default=15, ge=3, le=600)
    max_len: int = Field(default=59, ge=5, le=1800)
    min_score: int = Field(default=40, ge=1, le=99)
    quality_mode: Literal["quality_first", "quantity_first"] = "quality_first"

    @model_validator(mode="after")
    def _check_len_order(self) -> ClippingConfig:
        if self.min_len >= self.max_len:
            raise ValueError(f"min_len ({self.min_len}) must be less than max_len ({self.max_len})")
        return self


class TranscriptionConfig(BaseModel):
    language: str = "auto"
    caption_language: str | None = None
    romanize: bool = False
    dual_language: bool = False
    scan_model: str = "base"
    caption_model: str = "small"
    diarize: bool = False
    speech_enhance: bool = True
    hallucination_filter: bool = True
    vocabulary: list[str] = Field(default_factory=list)
    glossary: dict[str, str] = Field(default_factory=dict)


class EditingConfig(BaseModel):
    aspect: Literal["9:16", "4:5", "1:1", "16:9"] = "9:16"
    width: int | None = Field(default=None, ge=128, le=4096)
    height: int | None = Field(default=None, ge=128, le=4096)
    layout: Literal["auto", "stack", "stack_bottom", "pip", "crop", "duo", "blur"] = "auto"
    game_preset: str | None = None
    preserve_hud: bool = True
    preserve_full_frame: bool = False
    cam: tuple[float, float, float, float] | None = None
    cap_preset: Literal["hormozi", "karaoke", "pill", "minimal", "mrbeast", "cinematic", "none"] = "hormozi"
    cap_y: float = Field(default=0.70, ge=0.10, le=0.90)
    cap_color: str = "FFFFFF"
    cap_active: str = "FFD400"
    title_style: Literal["pill", "dark", "accent", "none"] = "pill"
    editing_style: Literal[
        "custom", "viral_gaming", "clean_gaming", "cinematic", "podcast",
        "educational", "storytelling", "funny_moments", "minimal", "high_energy",
    ] = "custom"
    punch_zoom: bool = False
    jump_cuts: bool = False
    speed_ramps: bool = False
    slow_motion: bool = False
    speed_factor: float | None = Field(default=None, ge=0.5, le=2.0)
    freeze_frames: bool = False
    freeze_hold_sec: float = Field(default=1.1, ge=0.4, le=3.0)
    fade_io: bool = False
    lower_third: bool = False
    color_preset: Literal["none", "vibrant", "cinematic", "clean"] = "none"
    audio_denoise: bool | None = None
    audio_compress: bool | None = None
    bgm_ducking: bool = True
    loudness: float | None = -14.0
    bgm: str | None = None
    bgm_db: float = -24.0
    profanity_mute: bool = False


class WatermarkConfig(BaseModel):
    enabled: bool = False
    position: Literal["top_left", "top_right", "bottom_left", "bottom_right"] = "top_right"
    opacity: float = Field(default=0.75, ge=0.1, le=1.0)
    mode: Literal["persistent", "animated", "timed"] = "persistent"
    fade_sec: float = Field(default=0.45, ge=0.0, le=3.0)
    duration: float | None = Field(default=None, ge=1.0, le=300.0)
    scale: float = Field(default=1.0, ge=0.5, le=1.6)
    show_platform_icons: bool = True
    text: str | None = None
    image_path: str | None = None


class CallToActionConfig(BaseModel):
    enabled: bool = False
    text: str = "Follow for more"
    placement: Literal["end", "bottom", "top"] = "end"


class BrandingConfig(BaseModel):
    enabled: bool = False
    creator_name: str | None = None
    social_handles: dict[str, str] = Field(default_factory=dict)
    watermark: WatermarkConfig = Field(default_factory=WatermarkConfig)
    logo_path: str | None = None
    brand_colors: list[str] = Field(default_factory=lambda: ["FFD400", "FFFFFF"])
    intro_path: str | None = None
    outro_path: str | None = None
    call_to_action: CallToActionConfig = Field(default_factory=CallToActionConfig)


class ExportConfig(BaseModel):
    platforms: list[str] = Field(default_factory=lambda: ["youtube_shorts"])
    quality_profile: Literal["lite", "balanced", "quality"] = "balanced"
    video_height: int = Field(default=1080, ge=360, le=2160)
    fps: int | None = Field(default=None, ge=15, le=120)
    crf: int = Field(default=21, ge=10, le=35)
    include_clean: bool = True
    include_srt: bool = True
    include_vtt: bool = False
    include_thumbnail: bool = True


class AIConfig(BaseModel):
    provider: Literal[
        "auto", "agent", "heuristic", "ollama", "openai", "claude", "codex", "gemini", "opencode",
    ] = "auto"
    model: str | None = None


class HardwareProfileConfig(BaseModel):
    device: Literal["auto", "cpu", "cuda"] = "auto"
    compute_type: Literal["auto", "int8", "float16", "int8_float16"] = "auto"
    fast_encode: bool = False
    concurrency: int = Field(default=2, ge=1, le=16)


class JobSpec(BaseModel):
    """Versioned, validated processing job specification for CLI and IDE agents."""

    schema_version: Literal["1.0"] = "1.0"
    project_name: str | None = None
    output_dir: str | None = None
    profile: str | None = None
    inputs: list[SourceInput] = Field(default_factory=list)
    clipping: ClippingConfig = Field(default_factory=ClippingConfig)
    transcription: TranscriptionConfig = Field(default_factory=TranscriptionConfig)
    editing: EditingConfig = Field(default_factory=EditingConfig)
    branding: BrandingConfig = Field(default_factory=BrandingConfig)
    export: ExportConfig = Field(default_factory=ExportConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    hardware: HardwareProfileConfig = Field(default_factory=HardwareProfileConfig)

    @field_validator("inputs", mode="before")
    @classmethod
    def _coerce_inputs(cls, v: Any) -> list[dict[str, Any]]:
        if isinstance(v, str):
            return [{"source": v}]
        if isinstance(v, list):
            out = []
            for item in v:
                out.append({"source": item} if isinstance(item, str) else item)
            return out
        return v

    def to_cfg(self, data_dir: Path | None = None) -> dict[str, Any]:
        """Convert validated JobSpec into runtime config dictionary compatible with pipeline."""
        overrides: dict[str, Any] = {
            "mode": self.clipping.mode,
            "scan_model": self.transcription.scan_model,
            "caption_model": self.transcription.caption_model,
            "device": self.hardware.device,
            "compute_type": self.hardware.compute_type,
            "language": self.transcription.language,
            "romanize": self.transcription.romanize,
            "dual_language": self.transcription.dual_language,
            "diarize": self.transcription.diarize,
            "speech_enhance": self.transcription.speech_enhance,
            "hallucination_filter": self.transcription.hallucination_filter,
            "vocabulary": self.transcription.vocabulary,
            "glossary": self.transcription.glossary,
            "clips": self.clipping.clips,
            "min_len": self.clipping.min_len,
            "max_len": self.clipping.max_len,
            "min_score": self.clipping.min_score,
            "quality_mode": self.clipping.quality_mode,
            "aspect": self.editing.aspect,
            "layout": self.editing.layout,
            "game_preset": self.editing.game_preset,
            "preserve_hud": self.editing.preserve_hud,
            "preserve_full_frame": self.editing.preserve_full_frame,
            "editing_style": self.editing.editing_style,
            "punch_zoom": self.editing.punch_zoom,
            "jump_cuts": self.editing.jump_cuts,
            "lower_third": self.editing.lower_third,
            "speed_factor": (
                float(self.editing.speed_factor)
                if self.editing.speed_factor is not None
                else (0.75 if self.editing.slow_motion else (1.12 if self.editing.speed_ramps else 1.0))
            ),
            "freeze_frames": self.editing.freeze_frames,
            "freeze_hold_sec": self.editing.freeze_hold_sec,
            "fade_io": self.editing.fade_io,
            "color_preset": self.editing.color_preset,
            "bgm_ducking": self.editing.bgm_ducking,
            **({"audio_denoise": self.editing.audio_denoise} if self.editing.audio_denoise is not None else {}),
            **({"audio_compress": self.editing.audio_compress} if self.editing.audio_compress is not None else {}),
            "cap_preset": self.editing.cap_preset,
            "cap_y": self.editing.cap_y,
            "cap_color": self.editing.cap_color,
            "cap_active": self.editing.cap_active,
            "title_style": self.editing.title_style,
            "loudness": self.editing.loudness,
            "bgm": self.editing.bgm,
            "bgm_db": self.editing.bgm_db,
            "profanity_mute": self.editing.profanity_mute,
            "video_height": self.export.video_height,
            "crf": self.export.crf,
            "export_clean": self.export.include_clean,
            "export_srt": self.export.include_srt,
            "export_vtt": self.export.include_vtt,
            "export_thumbnail": self.export.include_thumbnail,
            "export_platforms": list(self.export.platforms),
        }
        if self.profile:
            overrides["profile"] = self.profile
        if self.editing.width and self.editing.height:
            overrides["width"] = self.editing.width
            overrides["height"] = self.editing.height

        # Resolve branding handles, watermark, logo, intro/outro, CTA
        if self.branding.enabled:
            if self.branding.social_handles:
                overrides["social_handles"] = dict(self.branding.social_handles)
            if self.branding.logo_path or self.branding.watermark.image_path:
                overrides["logo_path"] = self.branding.logo_path or self.branding.watermark.image_path
            if self.branding.intro_path:
                overrides["intro_path"] = self.branding.intro_path
            if self.branding.outro_path:
                overrides["outro_path"] = self.branding.outro_path
            if self.branding.call_to_action.enabled:
                overrides["cta_text"] = self.branding.call_to_action.text
                overrides["cta_placement"] = self.branding.call_to_action.placement
            if self.branding.watermark.enabled:
                if self.branding.watermark.text:
                    overrides["watermark"] = self.branding.watermark.text
                elif self.branding.social_handles:
                    overrides["watermark"] = "  •  ".join(
                        f"{k.upper()}: {v}" for k, v in self.branding.social_handles.items() if v
                    )
                elif self.branding.creator_name:
                    overrides["watermark"] = self.branding.creator_name
                overrides["watermark_opacity"] = self.branding.watermark.opacity
                overrides["watermark_pos"] = self.branding.watermark.position.replace("_", "-")
                overrides["watermark_mode"] = self.branding.watermark.mode
                overrides["watermark_fade_sec"] = self.branding.watermark.fade_sec
                overrides["watermark_duration"] = self.branding.watermark.duration
                overrides["watermark_scale"] = self.branding.watermark.scale

        return config.load(overrides, data_dir=data_dir)


def load_job_spec(path: str | Path) -> JobSpec:
    """Load and validate a JobSpec from a JSON or YAML file."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise Problem(f"job specification file not found: {p}")
    raw = p.read_text(encoding="utf-8")
    try:
        if p.suffix.lower() in (".yaml", ".yml"):
            data = yaml.safe_load(raw)
        else:
            data = json.loads(raw)
    except Exception as exc:
        raise Problem(f"could not parse job spec '{p.name}': {exc}") from exc
    if not isinstance(data, dict):
        raise Problem(f"job spec '{p.name}' must be a mapping/object")
    try:
        return JobSpec.model_validate(data)
    except Exception as exc:
        raise Problem(f"invalid job spec '{p.name}': {exc}") from exc


def dump_job_spec(spec: JobSpec, path: str | Path) -> Path:
    """Serialize a JobSpec cleanly to YAML or JSON."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = spec.model_dump(mode="json")
    if p.suffix.lower() in (".yaml", ".yml"):
        p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    else:
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15,
}


def job_spec_from_prompt(
    prompt: str,
    sources: list[str] | None = None,
    youtube_handle: str | None = None,
    instagram_handle: str | None = None,
    profile: str | None = None,
    data_dir: Path | None = None,
) -> JobSpec:
    """Deterministically compile natural-language instructions into a validated JobSpec."""
    text = str(prompt or "").strip()
    low = text.lower()
    explicit: set[str] = set()

    # Mode detection (respect explicit auto-analysis prompts; avoid assuming gaming)
    wants_auto_mode = any(
        k in low
        for k in (
            "decide which editing style",
            "choose the best editing style",
            "auto detect",
            "auto-detect",
            "automatically detect",
            "suit it best",
        )
    )
    mode = "auto"
    if not wants_auto_mode:
        mode_patterns: tuple[tuple[str, str], ...] = (
            ("product_review", r"\b(?:product reviews?|product_review|unboxing|tech reviews?)\b"),
            ("webinar", r"\b(?:webinars?|workshops?|townhalls?)\b"),
            ("presentation", r"\b(?:presentations?|keynotes?|slides?)\b"),
            ("tutorial", r"\b(?:tutorials?|walkthroughs?|how[- ]to)\b"),
            ("educational", r"\b(?:educational|lectures?|lessons?|courses?|curriculum)\b"),
            ("podcast", r"\b(?:podcasts?|podcasting)\b"),
            ("interview", r"\b(?:interviews?|q\s*&\s*a)\b"),
            ("fitness", r"\b(?:fitness|workouts?|gym|exercises?|yoga)\b"),
            ("cooking", r"\b(?:cooking|recipes?|kitchen|baking)\b"),
            ("travel", r"\b(?:travel|trips?|vacations?|destinations?)\b"),
            ("comedy", r"\b(?:comedy|stand[- ]?up|sketches?|roasts?)\b"),
            ("storytelling", r"\b(?:storytelling|storytime|narratives?)\b"),
            ("business", r"\b(?:business|marketing|startups?|founders?)\b"),
            ("news", r"\b(?:news|debates?|panel discussions?)\b"),
            ("sports", r"\b(?:sports?|matches?|tournaments?)\b"),
            ("vlog", r"\b(?:vlogs?|vlogging|daily life)\b"),
            ("livestream", r"\b(?:livestreams?|live streams?)\b"),
            ("reaction", r"\b(?:reactions?|reacting)\b"),
            ("gaming", r"\b(?:gaming|gameplay|streams?|gta|valorant|cs2|bgmi|minecraft)\b"),
            ("comedy", r"\b(?:funniest|funny moments?)\b"),
            ("cinematic", r"\b(?:short films?|cinematic films?)\b"),
        )
        for candidate, pat in mode_patterns:
            if re.search(pat, low):
                mode = candidate
                explicit.add("mode")
                break

    # Clip count detection: e.g. "10 vertical shorts", "five entertaining GTA shorts", "5 clips"
    clips = 3
    m_num = re.search(
        r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen)\s+"
        r"(?:\w+\s+){0,3}(?:short|shorts|clip|clips|reel|reels|tiktok|tiktoks)\b",
        low,
    )
    if m_num:
        raw_n = m_num.group(1)
        clips = int(raw_n) if raw_n.isdigit() else _WORD_NUMBERS.get(raw_n, 3)

    # Duration detection: e.g. "30-60 seconds", "30 to 60s", "1 minute"
    min_len, max_len = 15, 59
    m_dur = re.search(r"\b(\d{1,3})\s*(?:-|–|to)\s*(\d{1,3})\s*(?:s|sec|secs|seconds)\b", low)
    if m_dur:
        a, b = int(m_dur.group(1)), int(m_dur.group(2))
        if 3 <= a < b <= 600:
            min_len, max_len = a, b
            explicit.update(("min_len", "max_len"))
    elif re.search(r"\bone[- ]minute\b|\b60[- ]?s(?:econds)?\b", low):
        min_len, max_len = 45, 60
        explicit.update(("min_len", "max_len"))

    # Aspect ratio & platforms
    aspect = "9:16"
    platforms: list[str] = []
    if "landscape" in low or "16:9" in low:
        aspect = "16:9"
        platforms.append("youtube_landscape")
        explicit.add("aspect")
    elif "square" in low or "1:1" in low:
        aspect = "1:1"
        platforms.append("custom")
        explicit.add("aspect")
    elif "4:5" in low:
        aspect = "4:5"
        platforms.append("instagram_reels")
        explicit.add("aspect")
    else:
        if "youtube" in low or "short" in low:
            platforms.append("youtube_shorts")
        if "instagram" in low or "reel" in low:
            platforms.append("instagram_reels")
        if "tiktok" in low:
            platforms.append("tiktok")
        if "facebook" in low:
            platforms.append("facebook_reels")
    if not platforms:
        platforms = ["youtube_shorts"]
    # Keep deterministic primary platform order without duplicates
    platforms = list(dict.fromkeys(platforms))
    platform = platforms[0]

    # Language & captions
    language = "auto"
    romanize = False
    for lang_name, code in (
        ("hinglish", "hinglish"), ("hindi", "hi"), ("marathi", "mr"),
        ("tamil", "ta"), ("telugu", "te"), ("bengali", "bn"),
        ("spanish", "es"), ("english", "en"),
    ):
        if lang_name in low:
            language = code
            explicit.add("language")
            if code == "hinglish":
                romanize = True
                explicit.add("romanize")
            break

    if "without caption" in low or "no caption" in low or "no subtitle" in low or "remove caption" in low:
        cap_preset = "none"
        explicit.add("cap_preset")
    elif "minimal caption" in low or "minimal subtitle" in low:
        cap_preset = "minimal"
        explicit.add("cap_preset")
    elif "karaoke" in low:
        cap_preset = "karaoke"
        explicit.add("cap_preset")
    elif "mrbeast" in low or "mr beast" in low:
        cap_preset = "mrbeast"
        explicit.add("cap_preset")
    elif "pill" in low:
        cap_preset = "pill"
        explicit.add("cap_preset")
    elif "cinematic caption" in low or "cinematic subtitle" in low:
        cap_preset = "cinematic"
        explicit.add("cap_preset")
    elif "minimal" in low:
        cap_preset = "minimal"
        explicit.add("cap_preset")
    elif "cinematic" in low:
        cap_preset = "cinematic"
        explicit.add("cap_preset")
    elif any(k in low for k in ("energetic caption", "animated", "hormozi")):
        cap_preset = "hormozi"
        explicit.add("cap_preset")
    else:
        cap_preset = profiles.get_profile(mode).cap_preset if mode != "auto" else "pill"

    editing_style = "custom"
    for phrase, st_key in (
        ("viral gaming", "viral_gaming"),
        ("clean gaming", "clean_gaming"),
        ("high energy", "high_energy"),
        ("funny moments", "funny_moments"),
        ("storytelling", "storytelling"),
        ("educational", "educational"),
        ("cinematic", "cinematic"),
        ("podcast", "podcast"),
        ("minimal", "minimal"),
    ):
        if phrase in low:
            editing_style = st_key
            explicit.add("editing_style")
            break

    # Framing, HUD, and full-frame preservation preferences
    preserve_full_frame = any(
        k in low
        for k in (
            "entire body",
            "full body",
            "whole body",
            "preserve the product",
            "keep hands",
            "slides visible",
            "keep slides",
            "diagrams",
            "without cropping",
            "no crop",
        )
    )
    layout = "auto"
    if "bottom facecam" in low or "facecam on bottom" in low or "facecam below" in low:
        layout = "stack_bottom"
        explicit.add("layout")
    elif "picture in picture" in low or "picture-in-picture" in low or re.search(r"\bpip\b", low):
        layout = "pip"
        explicit.add("layout")
    elif "gameplay" in low and ("facecam" in low or "webcam" in low or "face cam" in low):
        layout = "stack"
        explicit.add("layout")
    elif "side by side" in low or "split" in low or "two speaker" in low:
        layout = "duo"
        explicit.add("layout")
    elif "blur" in low or preserve_full_frame:
        layout = "blur"
        explicit.add("layout")

    game_preset = None
    for gp in ("valorant", "cs2", "bgmi", "gta", "minecraft"):
        if re.search(rf"\b{gp}\b", low):
            game_preset = gp
            break

    wm_mode = "persistent"
    if "animated watermark" in low or "fade watermark" in low:
        wm_mode = "animated"
    elif "timed watermark" in low:
        wm_mode = "timed"

    no_cuts = any(
        k in low
        for k in (
            "without cutting",
            "don't cut",
            "do not cut",
            "keep complete",
            "complete explanations",
            "complete answers",
            "without removing",
        )
    )
    if no_cuts:
        jump_cuts = False
        explicit.add("jump_cuts")
    else:
        jump_cuts = any(
            k in low for k in ("silence", "dead air", "boring", "jump cut", "jump-cut", "pause")
        )
        if jump_cuts:
            explicit.add("jump_cuts")
    no_zoom = any(k in low for k in ("no zoom", "without zoom", "minimal", "cinematic"))
    punch_zoom = (not no_zoom) and any(k in low for k in ("punch zoom", "zoom", "energetic", "hype"))
    freeze_frames = "freeze frame" in low or "freeze moment" in low
    slow_motion = "slow motion" in low or "slow-mo" in low or "slowmo" in low
    speed_ramps = "speed ramp" in low or "speed up" in low
    fade_io = (
        any(k in low for k in ("subtle transition", "fade", "smooth transition", "cinematic"))
        or mode in ("travel", "cinematic", "vlog", "storytelling")
    )
    color_preset: Literal["none", "vibrant", "cinematic", "clean"] = (
        "cinematic"
        if (editing_style == "cinematic" or mode in ("travel", "cinematic"))
        else ("clean" if mode in ("educational", "tutorial", "presentation", "product_review", "cooking") else "none")
    )
    audio_denoise = True if ("noise reduction" in low or "denoise" in low or "clean audio" in low) else None
    audio_compress = True if ("compress" in low or "vocal level" in low) else None
    if editing_style == "custom" and "suitable editing effects" in low and mode == "gaming":
        editing_style = "viral_gaming"
        explicit.add("editing_style")

    include_clean = True if ("clean version" in low or "clean and captioned" in low or "without caption" not in low) else False
    if "no clean" in low or "skip clean" in low:
        include_clean = False
    quality_mode: Literal["quality_first", "quantity_first"] = "quality_first"
    min_score = 40
    if any(
        k in low
        for k in (
            "only genuinely interesting",
            "only generate clips that are worth publishing",
            "worth publishing",
            "do not generate unnecessary",
            "don't generate unnecessary",
            "quality over quantity",
            "strict quality",
            "no filler",
        )
    ):
        quality_mode = "quality_first"
        min_score = 52
    elif "exact count" in low or "quantity first" in low:
        quality_mode = "quantity_first"

    # Watermark / social handles
    handles: dict[str, str] = {}
    if youtube_handle:
        handles["youtube"] = youtube_handle
    if instagram_handle:
        handles["instagram"] = instagram_handle
    for plat in ("youtube", "instagram", "tiktok", "twitch", "kick"):
        m_h = re.search(rf"{plat}[^@\n]{{0,24}}(@[A-Za-z0-9_.-]+)", text, re.I)
        if m_h:
            handles[plat] = m_h.group(1)
    if handles:
        explicit.add("social_handles")

    seed_cfg: dict[str, Any] = {
        "mode": mode,
        "min_len": min_len,
        "max_len": max_len,
        "language": language,
        "romanize": romanize,
        "cap_preset": cap_preset,
        "editing_style": editing_style,
        "social_handles": handles,
        "watermark": None,
        "watermark_pos": "top-right",
        "watermark_opacity": 0.75,
        "profile": profile,
        "export_platforms": platforms,
        "aspect": aspect,
        "min_score": min_score,
    }
    loaded_prof = creator.load_profile(profile, data_dir=data_dir) if profile else None
    merged_cfg, _ = creator.apply_creator_profile_nl(
        text,
        seed_cfg,
        profile=loaded_prof,
        explicit_keys=explicit,
        data_dir=data_dir,
    )
    resolved_handles = dict(merged_cfg.get("social_handles") or {})
    final_mode = str(merged_cfg.get("mode", mode))
    final_style = str(merged_cfg.get("editing_style", editing_style))
    final_cap = str(merged_cfg.get("cap_preset", cap_preset))
    mode_style_map = {
        "podcast": "podcast",
        "interview": "podcast",
        "news": "podcast",
        "business": "podcast",
        "educational": "educational",
        "tutorial": "educational",
        "webinar": "educational",
        "presentation": "educational",
        "product_review": "educational",
        "comedy": "funny_moments",
        "storytelling": "storytelling",
        "travel": "cinematic",
        "cinematic": "cinematic",
        "vlog": "storytelling",
        "fitness": "minimal",
        "cooking": "minimal",
        "sports": "high_energy",
        "reaction": "high_energy",
        "gaming": "viral_gaming",
        "livestream": "viral_gaming",
    }
    if final_style == "custom" and final_mode not in ("auto", "general") and not wants_auto_mode:
        final_style = mode_style_map.get(final_mode, "custom")
    if "cap_preset" not in explicit and final_cap == "pill" and final_mode not in ("auto", "general") and not merged_cfg.get("profile"):
        final_cap = profiles.get_profile(final_mode).cap_preset
    if not preserve_full_frame and final_mode not in ("auto", "general"):
        preserve_full_frame = bool(profiles.get_profile(final_mode).preserve_full_frame)
        if preserve_full_frame and layout == "auto":
            layout = "blur"
    final_punch_zoom = bool(merged_cfg.get("punch_zoom", punch_zoom))
    if final_style in ("minimal", "cinematic", "podcast", "educational"):
        final_punch_zoom = False
    preserve_hud = (
        bool(re.search(r"(?:preserve|keep)\b.{0,28}\b(?:gameplay|hud|ui|minimap)", low))
        or bool(game_preset)
        or final_mode in ("gaming", "sports")
    )
    resolved_wm_pos = str(merged_cfg.get("watermark_pos") or "top-right").replace("-", "_")
    branding_enabled = (
        bool(resolved_handles)
        or bool(merged_cfg.get("watermark"))
        or "watermark" in low
        or "branding" in low
        or "handle" in low
    )

    return JobSpec(
        profile=merged_cfg.get("profile") or profile,
        inputs=[{"source": s} for s in (sources or [])],
        clipping=ClippingConfig(
            mode=final_mode,
            topic=final_mode if final_mode != "auto" else "clips",
            focus=text,
            prompt=text,
            target_platform=platform,
            clips=clips,
            min_len=int(merged_cfg.get("min_len", min_len)),
            max_len=int(merged_cfg.get("max_len", max_len)),
            min_score=int(min_score if min_score > 40 else merged_cfg.get("min_score", min_score)),
            quality_mode=quality_mode,
        ),
        transcription=TranscriptionConfig(
            language=str(merged_cfg.get("language", language)),
            romanize=bool(merged_cfg.get("romanize", romanize)),
        ),
        editing=EditingConfig(
            aspect=str(merged_cfg.get("aspect", aspect)),
            layout=layout,
            game_preset=game_preset,
            preserve_hud=preserve_hud,
            preserve_full_frame=preserve_full_frame,
            cap_preset=final_cap,
            editing_style=final_style,
            jump_cuts=bool(merged_cfg.get("jump_cuts", jump_cuts)),
            punch_zoom=final_punch_zoom,
            freeze_frames=freeze_frames,
            slow_motion=slow_motion,
            speed_ramps=speed_ramps,
            fade_io=fade_io,
            color_preset=color_preset,
            audio_denoise=audio_denoise,
            audio_compress=audio_compress,
            bgm=merged_cfg.get("bgm"),
            bgm_db=float(merged_cfg.get("bgm_db", -24.0)),
        ),
        branding=BrandingConfig(
            enabled=branding_enabled,
            social_handles=resolved_handles,
            logo_path=merged_cfg.get("logo_path"),
            call_to_action=CallToActionConfig(
                enabled=bool(merged_cfg.get("cta_text")),
                text=str(merged_cfg.get("cta_text") or "Follow for more"),
            ),
            watermark=WatermarkConfig(
                enabled=branding_enabled,
                text=merged_cfg.get("watermark"),
                position=resolved_wm_pos if resolved_wm_pos in ("top_left", "top_right", "bottom_left", "bottom_right") else "top_right",
                opacity=float(merged_cfg.get("watermark_opacity", 0.75)),
                mode=wm_mode,
                scale=float(merged_cfg.get("watermark_scale", 1.0)),
            ),
        ),
        export=ExportConfig(
            platforms=list(merged_cfg.get("export_platforms") or [platform]),
            include_clean=include_clean,
        ),
    )
