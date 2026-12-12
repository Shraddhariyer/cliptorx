"""Configuration defaults, validation, and user settings management."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import migration
from .common import DATA_DIR, Problem, read_json, write_json

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}

CAPTION_PRESETS = ("hormozi", "karaoke", "pill", "minimal", "mrbeast", "cinematic", "none")
TITLE_STYLES = ("pill", "dark", "accent", "none")
LAYOUT_MODES = ("auto", "stack", "stack_bottom", "pip", "crop", "duo", "blur")
WATERMARK_POSITIONS = ("bottom-right", "bottom-left", "top-right", "top-left")
WATERMARK_MODES = ("persistent", "animated", "timed")
GAME_PRESETS = ("valorant", "cs2", "bgmi", "gta", "minecraft")
TX_STRATEGIES = ("auto", "captions_assist", "audio")
PROCESSING_MODES = ("fast", "balanced", "quality_first")

DEFAULTS: dict[str, Any] = {
    # Stream discovery
    "search_suffix": "stream",       # YouTube search = "<topic> <suffix>"; "" for any long video
    "search_when": "today",          # hour | today | week | month
    "max_age_hours": 48,             # watchlist videos older than this are skipped

    # Performance & processing profile
    "processing_mode": "balanced",   # fast | balanced | quality_first

    # Transcription & audio signals
    "tx_strategy": "auto",           # auto | captions_assist | audio
    "scan_model": "base",            # Whisper model for whole-stream scanning (tiny/base/small/...)
    "caption_model": "small",        # Whisper model for final clip captions (small/medium/large-v3-turbo)
    "device": "auto",                # auto | cpu | cuda
    "compute_type": "auto",          # auto | int8 | float16 | int8_float16
    "language": "auto",              # auto | hinglish | en | hi | mr | ta | te | bn | es | ...
    "caption_language": None,        # optional override/translation target (e.g. "en")
    "romanize": False,               # transliterate Devanagari to Roman script (auto-True for hinglish)
    "dual_language": False,          # show primary + translated English caption line together
    "diarize": False,                # label acoustic speaker turns (Speaker 1, Speaker 2, ...)
    "audio_track": 0,                # audio stream index for multi-track OBS recordings
    "speech_enhance": True,          # gentle speech bandpass + dynamic norm before Whisper
    "hallucination_filter": True,    # remove Whisper silence hallucinations & n-gram loops
    "vocabulary": [],                # extra names/terms passed in Whisper initial_prompt
    "glossary": {},                  # post-transcription corrections: {"wrong": "Right"}
    "block_minutes": 10,             # block size for stream scanning cache
    "volume_jump_db": 7.0,           # dB above local baseline counted as a reaction spike
    "chat_jump": 3.0,                # chat rate multiplier counted as a spike
    "chat_replay": True,             # parse YouTube live-chat replays when present
    "chat_timeout": 360,

    # Moment picking & content profile
    "mode": "auto",                  # auto | gaming | podcast | interview | educational | ...
    "profile_mode": "general",       # resolved profile name
    "profile_weights": None,         # optional override dict for multimodal signal weights
    "clips": 3,                      # clips per stream/video
    "min_len": 15,
    "max_len": 59,                   # under 60s for Shorts/Reels compatibility
    "part_minutes": 10,
    "part_overlap": 20,
    "picks_per_part": 3,
    "brain_parallel": 3,
    "min_score": 40,
    "quality_mode": "quality_first", # quality_first | quantity_first (quality_first never pads weak filler clips)
    "ollama_model": "qwen2.5:7b",    # default local model for --brain ollama
    "openai_model": "gpt-4o-mini",   # default model for --brain openai (or OPENAI_BASE_URL)

    # Framing & smart editing
    "aspect": "9:16",                # 9:16 | 4:5 | 1:1 | 16:9
    "width": 1080,
    "height": 1920,
    "layout": "auto",                # auto | stack | stack_bottom | pip | crop | duo | blur
    "game_preset": None,             # None | valorant | cs2 | bgmi | gta | minecraft
    "preserve_hud": True,            # prefer keeping gaming minimap/scoreboard HUD unobstructed
    "preserve_full_frame": False,    # keep full body/slides/product/cooking station uncropped in auto layout
    "cam_share": 0.40,               # stack layout: top fraction allocated to facecam
    "big_face": 0.13,                # face width fraction classifying talking-head vs small cam
    "speaker_switch": True,          # switch between active speakers in multi-face crop mode
    "editing_style": "custom",       # viral_gaming|clean_gaming|cinematic|podcast|educational|storytelling|funny_moments|minimal|high_energy|custom
    "punch_zoom": False,             # subtle reaction zoom bursts on audio spikes
    "max_zooms": 3,                  # max reaction zooms allowed per clip
    "zoom_intensity": 0.08,          # scale boost fraction (0.04 - 0.12)
    "jump_cuts": False,              # trim long silent pauses inside clips
    "lower_third": False,            # brief opening lower-third card
    "lower_third_text": None,        # optional lower-third subtitle text
    "silence_min_sec": 0.85,         # minimum silence duration to cut when jump_cuts=True
    "silence_pad_sec": 0.12,         # breathing room preserved around speech on jump cuts
    "color_preset": "none",          # none | vibrant | cinematic | clean
    "fade_io": False,                # subtle fade-in/fade-out on clip boundaries
    "progress_bar": False,           # animated progress bar along bottom edge
    "speed_factor": 1.0,             # 1.0 = normal speed; <1.0 = slow motion; >1.0 = speed ramp
    "freeze_frames": False,          # apply brief dramatic freeze-frame hold when enabled
    "freeze_at": None,               # optional timestamp (sec) for freeze frame (defaults near peak)
    "freeze_hold_sec": 1.1,          # freeze-frame duration in seconds
    "allow_overlay_omit": True,      # omit optional overlapping overlays if zero collision-free slot exists

    # Title bar & branding
    "title_style": "pill",           # pill | dark | accent | none
    "title_font_file": None,         # None = auto-pick bold system font
    "title_size": 56,
    "title_bg": "FFFFFF",
    "title_fg": "111111",
    "title_accent": "FFD400",
    "title_top": 0.07,
    "watermark": None,               # e.g. "@mychannel"
    "watermark_opacity": 0.65,
    "watermark_pos": "bottom-right",
    "watermark_mode": "persistent",  # persistent | animated | timed
    "watermark_fade_sec": 0.45,
    "watermark_duration": None,      # seconds visible when watermark_mode='timed'
    "watermark_scale": 1.0,          # relative size multiplier (e.g. 0.75 on shrink_watermark review fix)
    "profile": None,                 # optional creator onboarding profile slug under DATA_DIR/profiles/
    "brand_kit": None,               # saved brand kit name under DATA_DIR/brand-kits/
    "social_handles": {},            # e.g. {"youtube": "@ch", "instagram": "@ig"}
    "logo_path": None,               # optional PNG/JPG logo badge for watermark
    "intro_path": None,              # optional intro clip stitched before main clip
    "outro_path": None,              # optional outro clip stitched after main clip
    "cta_text": None,                # optional end-card CTA banner overlay
    "cta_placement": "end",          # end | bottom | top

    # Captions
    "cap_preset": "hormozi",         # hormozi | karaoke | pill | minimal | mrbeast | none
    "cap_font": None,                # None = best installed bold sans font
    "cap_size": 82,
    "cap_words": 3,                  # max words per caption group
    "cap_max_chars": 24,             # max characters per line before wrapping/splitting
    "cap_color": "FFFFFF",
    "cap_active": "FFD400",
    "cap_secondary": "00E5FF",
    "cap_box_color": "111111",
    "cap_outline": 7,
    "cap_upper": True,
    "cap_y": 0.70,                   # vertical anchor (0 top, 1 bottom)
    "speaker_colors": False,         # color active captions by speaker label when diarized
    "highlight_keywords": [],        # words emphasized in accent color regardless of active word
    "export_srt": True,
    "export_vtt": False,

    # Output & audio mastering
    "video_height": 1080,
    "crf": 21,
    "x264_preset": "fast",
    "loudness": -14,                 # target LUFS; None disables loudnorm
    "audio_kbps": 192,
    "bgm": None,                     # path to optional background music audio file
    "bgm_db": -24.0,                 # background music gain in dB relative to source
    "bgm_ducking": True,             # sidechain-duck background music under speech
    "audio_denoise": False,          # gentle FFmpeg afftdn background noise reduction
    "audio_compress": False,         # vocal acompressor leveling
    "profanity_mute": False,         # mute audio + mask captions on profanity words
    "profanity_words": [],           # extra profanity terms to mute/mask
    "export_clean": False,           # also export clean.mp4 without captions/title/watermark
    "export_thumbnail": True,        # extract thumbnail.jpg from each clip
    "export_platforms": [],          # optional platform profile exports (tiktok, youtube_shorts, ...)
    "keep_src": True,                # retain trimmed src.mp4 so Studio can re-render fast
}


def settings_path(data_dir: Path | None = None) -> Path:
    d = data_dir or DATA_DIR
    migration.auto_migrate_if_needed(d)
    return d / "settings.json"


def _apply_derived(cfg: dict[str, Any], explicit: set[str]) -> dict[str, Any]:
    aspect = cfg.get("aspect", "9:16")
    if aspect not in ASPECT_DIMENSIONS:
        raise Problem(f"invalid aspect '{aspect}'. Choose from {', '.join(ASPECT_DIMENSIONS)}")
    if "width" not in explicit and "height" not in explicit:
        cfg["width"], cfg["height"] = ASPECT_DIMENSIONS[aspect]

    if str(cfg.get("language") or "").lower() == "hinglish":
        cfg["romanize"] = True

    if cfg.get("cap_preset") not in CAPTION_PRESETS:
        raise Problem(f"invalid cap_preset '{cfg.get('cap_preset')}'. Choose from {', '.join(CAPTION_PRESETS)}")
    if cfg.get("title_style") not in TITLE_STYLES:
        raise Problem(f"invalid title_style '{cfg.get('title_style')}'. Choose from {', '.join(TITLE_STYLES)}")
    if cfg.get("layout") not in LAYOUT_MODES:
        raise Problem(f"invalid layout '{cfg.get('layout')}'. Choose from {', '.join(LAYOUT_MODES)}")
    if cfg.get("watermark_pos") not in WATERMARK_POSITIONS:
        raise Problem(
            f"invalid watermark_pos '{cfg.get('watermark_pos')}'. "
            f"Choose from {', '.join(WATERMARK_POSITIONS)}"
        )
    if cfg.get("watermark_mode", "persistent") not in WATERMARK_MODES:
        raise Problem(
            f"invalid watermark_mode '{cfg.get('watermark_mode')}'. "
            f"Choose from {', '.join(WATERMARK_MODES)}"
        )
    if cfg.get("tx_strategy", "auto") not in TX_STRATEGIES:
        raise Problem(
            f"invalid tx_strategy '{cfg.get('tx_strategy')}'. "
            f"Choose from {', '.join(TX_STRATEGIES)}"
        )
    if cfg.get("processing_mode", "balanced") not in PROCESSING_MODES:
        raise Problem(
            f"invalid processing_mode '{cfg.get('processing_mode')}'. "
            f"Choose from {', '.join(PROCESSING_MODES)}"
        )
    if cfg["min_len"] >= cfg["max_len"]:
        raise Problem(f"min_len ({cfg['min_len']}) must be less than max_len ({cfg['max_len']})")
    return cfg


def load(cli: dict[str, Any] | None = None, data_dir: Path | None = None) -> dict[str, Any]:
    """Load merged defaults -> user settings.json -> CLI overrides."""
    cfg = dict(DEFAULTS)
    explicit: set[str] = set()
    user = settings_path(data_dir)
    if user.exists():
        data = read_json(user)
        if not isinstance(data, dict):
            raise Problem(f"{user} is not valid JSON")
        unknown = set(data) - set(DEFAULTS)
        if unknown:
            raise Problem(f"{user}: unknown setting(s) {', '.join(sorted(unknown))}")
        cfg.update(data)
        explicit.update(data.keys())
    for key, value in (cli or {}).items():
        if str(key).startswith("_"):
            continue
        if value is not None:
            if key not in DEFAULTS:
                raise Problem(f"unknown setting '{key}'")
            cfg[key] = value
            explicit.add(key)
    if data_dir is not None:
        cfg["_data_dir"] = str(data_dir)
    cfg["_explicit"] = sorted(explicit)
    return _apply_derived(cfg, explicit)


def save_user_settings(updates: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
    """Validate and persist updates into settings.json."""
    clean_updates = {k: v for k, v in updates.items() if not str(k).startswith("_")}
    user = settings_path(data_dir)
    user.parent.mkdir(parents=True, exist_ok=True)
    current = read_json(user, {}) if user.exists() else {}
    if not isinstance(current, dict):
        current = {}
    unknown = set(clean_updates) - set(DEFAULTS)
    if unknown:
        raise Problem(f"unknown setting(s): {', '.join(sorted(unknown))}")
    merged = {**current, **clean_updates}
    # Validate full config before persisting
    load(merged, data_dir=data_dir)
    write_json(user, merged)
    return load(data_dir=data_dir)
