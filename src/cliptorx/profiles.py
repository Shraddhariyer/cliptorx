"""Content-specific clipping profiles with tailored signal weights, framing, and pacing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ContentProfile:
    name: str
    weights: dict[str, float]
    layout: str = "auto"
    cap_preset: str = "pill"
    min_len: int = 15
    max_len: int = 59
    punch_zoom: bool = False
    jump_cuts: bool = False
    diarize: bool = False
    speaker_colors: bool = False
    fade_io: bool = True
    color_preset: str = "none"
    preserve_full_frame: bool = False
    keywords_boost: tuple[str, ...] = field(default_factory=tuple)


PROFILES: dict[str, ContentProfile] = {
    "podcast": ContentProfile(
        name="podcast",
        weights={"audio": 0.18, "visual": 0.05, "gaming": 0.0, "speech": 0.72, "chat": 0.05},
        layout="crop",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        punch_zoom=False,
        jump_cuts=True,
        diarize=True,
        speaker_colors=True,
        fade_io=True,
        keywords_boost=("truth", "secret", "mistake", "never", "actually", "problem", "why", "because", "honestly", "realize"),
    ),
    "interview": ContentProfile(
        name="interview",
        weights={"audio": 0.16, "visual": 0.10, "gaming": 0.0, "speech": 0.70, "chat": 0.04},
        layout="duo",
        cap_preset="minimal",
        min_len=20,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        diarize=True,
        speaker_colors=True,
        fade_io=True,
        keywords_boost=("question", "story", "remember", "honestly", "moment", "believe", "why", "experience"),
    ),
    "educational": ContentProfile(
        name="educational",
        weights={"audio": 0.08, "visual": 0.16, "gaming": 0.0, "speech": 0.74, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("tip", "step", "first", "reason", "example", "rule", "trick", "explain", "concept", "important", "means"),
    ),
    "tutorial": ContentProfile(
        name="tutorial",
        weights={"audio": 0.08, "visual": 0.22, "gaming": 0.0, "speech": 0.68, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=18,
        max_len=59,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("click", "install", "step", "command", "fix", "shortcut", "instead", "setup", "demonstrate"),
    ),
    "webinar": ContentProfile(
        name="webinar",
        weights={"audio": 0.10, "visual": 0.15, "gaming": 0.0, "speech": 0.73, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        diarize=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("takeaway", "strategy", "framework", "question", "audience", "data", "result"),
    ),
    "presentation": ContentProfile(
        name="presentation",
        weights={"audio": 0.10, "visual": 0.18, "gaming": 0.0, "speech": 0.70, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("slide", "chart", "number", "percent", "keynote", "diagram", "code", "takeaway"),
    ),
    "business": ContentProfile(
        name="business",
        weights={"audio": 0.14, "visual": 0.12, "gaming": 0.0, "speech": 0.72, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=18,
        max_len=59,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
        keywords_boost=("growth", "revenue", "brand", "customer", "marketing", "product", "mistake", "scale", "profit"),
    ),
    "product_review": ContentProfile(
        name="product_review",
        weights={"audio": 0.14, "visual": 0.30, "gaming": 0.0, "speech": 0.54, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=16,
        max_len=55,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("worth", "price", "battery", "camera", "quality", "pros", "cons", "compare", "verdict"),
    ),
    "fitness": ContentProfile(
        name="fitness",
        weights={"audio": 0.18, "visual": 0.45, "gaming": 0.0, "speech": 0.35, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=12,
        max_len=45,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("form", "posture", "rep", "reps", "set", "stretch", "muscle", "breathing", "avoid"),
    ),
    "cooking": ContentProfile(
        name="cooking",
        weights={"audio": 0.12, "visual": 0.44, "gaming": 0.0, "speech": 0.42, "chat": 0.02},
        layout="blur",
        cap_preset="pill",
        min_len=15,
        max_len=55,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("minute", "heat", "pan", "mix", "chop", "spice", "taste", "secret", "ready"),
    ),
    "vlog": ContentProfile(
        name="vlog",
        weights={"audio": 0.25, "visual": 0.35, "gaming": 0.0, "speech": 0.36, "chat": 0.04},
        layout="auto",
        cap_preset="minimal",
        min_len=15,
        max_len=50,
        punch_zoom=False,
        jump_cuts=True,
        fade_io=True,
    ),
    "travel": ContentProfile(
        name="travel",
        weights={"audio": 0.16, "visual": 0.58, "gaming": 0.0, "speech": 0.22, "chat": 0.04},
        layout="blur",
        cap_preset="cinematic",
        min_len=12,
        max_len=45,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
        color_preset="vibrant",
        preserve_full_frame=True,
        keywords_boost=("view", "morning", "hidden", "place", "city", "mountain", "beach", "worth"),
    ),
    "comedy": ContentProfile(
        name="comedy",
        weights={"audio": 0.34, "visual": 0.16, "gaming": 0.0, "speech": 0.45, "chat": 0.05},
        layout="auto",
        cap_preset="mrbeast",
        min_len=12,
        max_len=50,
        punch_zoom=True,
        jump_cuts=False,
        fade_io=True,
        keywords_boost=("wait", "seriously", "imagine", "never", "actually", "what"),
    ),
    "storytelling": ContentProfile(
        name="storytelling",
        weights={"audio": 0.20, "visual": 0.22, "gaming": 0.0, "speech": 0.54, "chat": 0.04},
        layout="auto",
        cap_preset="minimal",
        min_len=18,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
        keywords_boost=("remember", "suddenly", "happened", "moment", "realized", "finally", "truth"),
    ),
    "news": ContentProfile(
        name="news",
        weights={"audio": 0.14, "visual": 0.14, "gaming": 0.0, "speech": 0.68, "chat": 0.04},
        layout="blur",
        cap_preset="pill",
        min_len=18,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        diarize=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("breaking", "report", "impact", "announced", "debate", "agree", "disagree"),
    ),
    "sports": ContentProfile(
        name="sports",
        weights={"audio": 0.35, "visual": 0.42, "gaming": 0.08, "speech": 0.10, "chat": 0.05},
        layout="blur",
        cap_preset="mrbeast",
        min_len=12,
        max_len=45,
        punch_zoom=True,
        fade_io=True,
        preserve_full_frame=True,
        keywords_boost=("goal", "score", "win", "point", "save", "shot", "foul", "unbelievable"),
    ),
    "gaming": ContentProfile(
        name="gaming",
        weights={"audio": 0.35, "visual": 0.25, "gaming": 0.20, "speech": 0.10, "chat": 0.10},
        layout="stack",
        cap_preset="hormozi",
        min_len=15,
        max_len=55,
        punch_zoom=True,
        fade_io=True,
        keywords_boost=("clutch", "ace", "insane", "what", "no way", "bro", "gg", "dead", "bhai", "kya"),
    ),
    "livestream": ContentProfile(
        name="livestream",
        weights={"audio": 0.32, "visual": 0.20, "gaming": 0.08, "speech": 0.25, "chat": 0.15},
        layout="auto",
        cap_preset="hormozi",
        min_len=15,
        max_len=59,
        fade_io=True,
    ),
    "reaction": ContentProfile(
        name="reaction",
        weights={"audio": 0.42, "visual": 0.18, "gaming": 0.0, "speech": 0.32, "chat": 0.08},
        layout="stack",
        cap_preset="hormozi",
        min_len=15,
        max_len=50,
        punch_zoom=True,
        fade_io=True,
    ),
    "cinematic": ContentProfile(
        name="cinematic",
        weights={"audio": 0.18, "visual": 0.56, "gaming": 0.0, "speech": 0.22, "chat": 0.04},
        layout="blur",
        cap_preset="cinematic",
        min_len=12,
        max_len=45,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
        color_preset="cinematic",
        preserve_full_frame=True,
    ),
    "general": ContentProfile(
        name="general",
        weights={"audio": 0.25, "visual": 0.25, "gaming": 0.0, "speech": 0.45, "chat": 0.05},
        layout="auto",
        cap_preset="pill",
        min_len=15,
        max_len=59,
        punch_zoom=False,
        jump_cuts=False,
        fade_io=True,
    ),
}

CATEGORY_ALIASES: dict[str, str] = {
    "marketing": "business",
    "startup": "business",
    "lecture": "educational",
    "education": "educational",
    "slides": "presentation",
    "discussion": "news",
    "discussions": "news",
    "standup": "comedy",
    "review": "product_review",
    "reviews": "product_review",
    "unboxing": "product_review",
    "workout": "fitness",
    "recipe": "cooking",
    "mixed": "general",
}

_META_PATTERNS: dict[str, tuple[str, ...]] = {
    "gaming": ("valorant", "gta", "minecraft", "fortnite", "cs2", "apex", "bgmi", "free fire", "gameplay", "gaming", "ranked"),
    "podcast": ("podcast", "episode", "talk show", "ep."),
    "interview": ("interview", "q&a", "fireside", "conversation with"),
    "webinar": ("webinar", "workshop", "panel discussion", "virtual summit"),
    "presentation": ("presentation", "keynote", "slide deck", "tech talk", "conference talk"),
    "educational": ("lecture", "explained", "lesson", "course", "educational", "biology", "physics", "history", "math"),
    "tutorial": ("tutorial", "walkthrough", "how to", "setup", "guide", "coding"),
    "business": ("business", "marketing", "startup", "founder", "growth", "sales", "branding"),
    "product_review": ("product review", "unboxing", "hands on", "camera test", "honest review"),
    "fitness": ("fitness", "workout", "gym", "exercise", "yoga", "stretch", "mobility", "training"),
    "cooking": ("cooking", "recipe", "kitchen", "baking", "chef", "meal prep"),
    "travel": ("travel", "trip", "itinerary", "backpacking", "road trip", "city guide"),
    "comedy": ("comedy", "standup", "stand-up", "skit", "prank", "funny", "roast", "bloopers"),
    "storytelling": ("storytime", "documentary", "memoir", "storytelling"),
    "news": ("news", "roundtable", "debate", "current affairs", "panel debate"),
    "sports": ("match highlights", "football", "cricket", "basketball", "tennis", "sports"),
    "reaction": ("reacts", "reaction", "watching"),
    "vlog": ("vlog", "day in my life", "daily vlog"),
    "cinematic": ("cinematic", "montage", "b-roll", "film reel"),
    "livestream": ("livestream", "live vod"),
}

_TRANSCRIPT_CUES: dict[str, tuple[str, ...]] = {
    "educational": ("concept", "reason", "example", "remember", "important", "means", "equation", "formula", "principle"),
    "tutorial": ("click", "install", "step", "command", "setting", "shortcut", "configure", "terminal"),
    "cooking": ("recipe", "ingredients", "tablespoon", "skillet", "simmer", "bake", "chop", "pan", "seasoning"),
    "fitness": ("workout", "reps", "sets", "posture", "squat", "deadlift", "stretch", "warm up", "shoulders"),
    "product_review": ("battery", "display", "camera", "unbox", "price", "build quality", "downside", "upgrade"),
    "business": ("revenue", "customers", "marketing", "acquisition", "conversion", "retention", "strategy", "margin"),
    "travel": ("airport", "hotel", "train", "sunset", "hiking", "local food", "temple", "viewpoint"),
    "gaming": ("minimap", "respawn", "headshot", "teammate", "clutch", "health", "ammo", "lobby", "ranked"),
    "interview": ("tell me", "asked", "question", "what made you", "looking back", "how did you"),
    "comedy": ("hilarious", "kidding", "punchline", "crowd", "Wait what"),
}


def detect_content_mode(
    title: str = "",
    topic: str = "",
    words: list[dict] | None = None,
    duration: float = 0.0,
    visual: dict[str, np.ndarray] | None = None,
    spike_db: np.ndarray | None = None,
    speakers_detected: int = 0,
    faces_detected: int = 0,
) -> str:
    """Infer content category conservatively using metadata, transcript discourse, audio spikes, and visual motion."""
    meta_blob = f"{title} {topic}".lower().strip()
    if meta_blob in ("", "this video", "clips"):
        meta_blob = ""
    scores: dict[str, float] = {}

    for cat, pats in _META_PATTERNS.items():
        for pat in pats:
            if pat in meta_blob:
                scores[cat] = scores.get(cat, 0.0) + 3.5

    w_list = words or []
    speech_text = " ".join(str(w.get("w") or "") for w in w_list[:600]).lower()
    if speech_text:
        for cat, cues in _TRANSCRIPT_CUES.items():
            hits = sum(1 for c in cues if re.search(rf"\b{re.escape(c.lower())}\b", speech_text))
            if hits:
                scores[cat] = scores.get(cat, 0.0) + min(3.2, hits * 0.85)

        q_marks = sum(1 for w in w_list if str(w.get("w") or "").endswith("?"))
        if duration > 10:
            wpm = len(w_list) / (duration / 60.0)
            if speakers_detected >= 2 or faces_detected >= 2:
                if q_marks >= 2:
                    scores["interview"] = scores.get("interview", 0.0) + 2.4
                elif wpm >= 95:
                    scores["podcast"] = scores.get("podcast", 0.0) + 2.3
            elif wpm >= 115:
                # Conversational speech cadence leans podcast/educational rather than gaming
                scores["podcast"] = scores.get("podcast", 0.0) + 1.6
                scores["educational"] = scores.get("educational", 0.0) + 1.2

    if visual:
        hud_arr = visual.get("hud_activity")
        mot_arr = visual.get("motion")
        cuts_arr = visual.get("scene_cuts")
        hud_p90 = float(np.percentile(hud_arr, 90)) if hud_arr is not None and len(hud_arr) else 0.0
        mot_p80 = float(np.percentile(mot_arr, 80)) if mot_arr is not None and len(mot_arr) else 0.0
        cuts_per_min = (float(np.sum(cuts_arr)) / max(0.5, (duration or 30.0) / 60.0)) if cuts_arr is not None and len(cuts_arr) else 0.0
        loud_spikes = int(np.sum(spike_db >= 7.0)) if spike_db is not None and len(spike_db) else 0
        if hud_p90 >= 0.45 and loud_spikes >= 2 and not w_list:
            scores["gaming"] = scores.get("gaming", 0.0) + 2.0
        elif mot_p80 >= 0.45 and cuts_per_min >= 4.0 and len(w_list) <= max(6, int((duration or 20) * 0.6)):
            scores["travel"] = scores.get("travel", 0.0) + 1.4  # below conservative 2.2 threshold unless reinforced

    if not scores:
        return "general"
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    best_cat, best_val = ranked[0]
    second_val = ranked[1][1] if len(ranked) > 1 else 0.0
    # When signals are weak or ambiguous, stay on conservative 'general' editing instead of guessing
    if best_val < 2.2 or (second_val > 0 and best_val - second_val < 0.35 and best_val < 3.4):
        return "general"
    return best_cat


def get_profile(
    mode: str,
    title: str = "",
    topic: str = "",
    words: list[dict] | None = None,
    duration: float = 0.0,
    visual: dict[str, np.ndarray] | None = None,
    spike_db: np.ndarray | None = None,
    speakers_detected: int = 0,
    faces_detected: int = 0,
) -> ContentProfile:
    key = (mode or "auto").lower().strip().replace("-", "_").replace(" ", "_")
    key = CATEGORY_ALIASES.get(key, key)
    if key == "auto":
        key = detect_content_mode(
            title=title,
            topic=topic,
            words=words,
            duration=duration,
            visual=visual,
            spike_db=spike_db,
            speakers_detected=speakers_detected,
            faces_detected=faces_detected,
        )
    return PROFILES.get(key, PROFILES["general"])


def apply_profile_defaults(
    cfg: dict[str, Any],
    profile: ContentProfile,
    explicit_keys: set[str] | None = None,
) -> dict[str, Any]:
    """Apply profile defaults into `cfg` without overwriting explicit user overrides or custom editing_style."""
    explicit = set(explicit_keys or set()) | set(cfg.get("_explicit") or ())
    out = dict(cfg)
    style_override = str(out.get("editing_style") or "custom").lower() != "custom"
    mapping = {
        "layout": profile.layout,
        "cap_preset": profile.cap_preset,
        "min_len": profile.min_len,
        "max_len": profile.max_len,
        "punch_zoom": profile.punch_zoom,
        "jump_cuts": profile.jump_cuts,
        "diarize": profile.diarize,
        "speaker_colors": profile.speaker_colors,
        "fade_io": profile.fade_io,
        "color_preset": profile.color_preset,
        "preserve_full_frame": profile.preserve_full_frame,
    }
    style_owned = {"cap_preset", "punch_zoom", "jump_cuts", "fade_io", "color_preset"}
    for k, val in mapping.items():
        if k in explicit:
            continue
        if style_override and k in style_owned:
            continue
        out[k] = val
    out["profile_weights"] = dict(profile.weights)
    out["profile_mode"] = profile.name
    out["profile_keywords"] = list(profile.keywords_boost)
    return out
