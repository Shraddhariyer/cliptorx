"""Content-specific clipping profiles with tailored signal weights, framing, and pacing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ContentProfile:
    name: str
    weights: dict[str, float]
    layout: str = "auto"
    cap_preset: str = "hormozi"
    min_len: int = 15
    max_len: int = 59
    punch_zoom: bool = False
    jump_cuts: bool = False
    diarize: bool = False
    speaker_colors: bool = False
    keywords_boost: tuple[str, ...] = field(default_factory=tuple)


PROFILES: dict[str, ContentProfile] = {
    "gaming": ContentProfile(
        name="gaming",
        weights={"audio": 0.35, "visual": 0.25, "gaming": 0.20, "speech": 0.10, "chat": 0.10},
        layout="stack",
        cap_preset="hormozi",
        min_len=15,
        max_len=55,
        punch_zoom=True,
        keywords_boost=("clutch", "ace", "insane", "what", "no way", "bro", "gg", "dead", "bhai", "kya"),
    ),
    "podcast": ContentProfile(
        name="podcast",
        weights={"audio": 0.20, "visual": 0.05, "gaming": 0.0, "speech": 0.65, "chat": 0.10},
        layout="crop",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        jump_cuts=True,
        diarize=True,
        speaker_colors=True,
        keywords_boost=("truth", "secret", "mistake", "never", "actually", "problem", "why", "because"),
    ),
    "interview": ContentProfile(
        name="interview",
        weights={"audio": 0.20, "visual": 0.10, "gaming": 0.0, "speech": 0.65, "chat": 0.05},
        layout="duo",
        cap_preset="minimal",
        min_len=20,
        max_len=59,
        diarize=True,
        speaker_colors=True,
        keywords_boost=("question", "story", "remember", "honestly", "moment", "believe"),
    ),
    "educational": ContentProfile(
        name="educational",
        weights={"audio": 0.10, "visual": 0.15, "gaming": 0.0, "speech": 0.70, "chat": 0.05},
        layout="blur",
        cap_preset="pill",
        min_len=20,
        max_len=59,
        jump_cuts=True,
        keywords_boost=("tip", "step", "first", "secret", "how", "reason", "example", "rule", "trick"),
    ),
    "tutorial": ContentProfile(
        name="tutorial",
        weights={"audio": 0.10, "visual": 0.20, "gaming": 0.0, "speech": 0.65, "chat": 0.05},
        layout="blur",
        cap_preset="pill",
        min_len=18,
        max_len=59,
        jump_cuts=True,
        keywords_boost=("click", "install", "step", "command", "fix", "shortcut", "instead"),
    ),
    "vlog": ContentProfile(
        name="vlog",
        weights={"audio": 0.30, "visual": 0.30, "gaming": 0.0, "speech": 0.35, "chat": 0.05},
        layout="crop",
        cap_preset="hormozi",
        min_len=15,
        max_len=50,
        jump_cuts=True,
    ),
    "cinematic": ContentProfile(
        name="cinematic",
        weights={"audio": 0.20, "visual": 0.55, "gaming": 0.0, "speech": 0.20, "chat": 0.05},
        layout="blur",
        cap_preset="cinematic",
        min_len=12,
        max_len=45,
        punch_zoom=False,
        jump_cuts=False,
    ),
    "sports": ContentProfile(
        name="sports",
        weights={"audio": 0.35, "visual": 0.40, "gaming": 0.10, "speech": 0.10, "chat": 0.05},
        layout="blur",
        cap_preset="mrbeast",
        min_len=12,
        max_len=45,
        punch_zoom=True,
        keywords_boost=("goal", "score", "win", "point", "save", "shot", "foul", "unbelievable"),
    ),
    "reaction": ContentProfile(
        name="reaction",
        weights={"audio": 0.45, "visual": 0.15, "gaming": 0.0, "speech": 0.30, "chat": 0.10},
        layout="stack",
        cap_preset="hormozi",
        min_len=15,
        max_len=50,
        punch_zoom=True,
    ),
    "livestream": ContentProfile(
        name="livestream",
        weights={"audio": 0.35, "visual": 0.20, "gaming": 0.10, "speech": 0.20, "chat": 0.15},
        layout="auto",
        cap_preset="hormozi",
        min_len=15,
        max_len=59,
    ),
    "general": ContentProfile(
        name="general",
        weights={"audio": 0.30, "visual": 0.25, "gaming": 0.0, "speech": 0.40, "chat": 0.05},
        layout="auto",
        cap_preset="hormozi",
        min_len=15,
        max_len=59,
    ),
}


def detect_content_mode(title: str = "", topic: str = "", words: list[dict] | None = None, duration: float = 0.0) -> str:
    """Automatically classify media into the most fitting content profile."""
    blob = f"{title} {topic}".lower()
    if any(k in blob for k in ("valorant", "gta", "minecraft", "fortnite", "cs2", "apex", "gameplay", "gaming", "ranked")):
        return "gaming"
    if any(k in blob for k in ("podcast", "episode", "talk show", "ep.")):
        return "podcast"
    if any(k in blob for k in ("interview", "q&a", "fireside")):
        return "interview"
    if any(k in blob for k in ("tutorial", "walkthrough", "how to", "setup", "guide")):
        return "tutorial"
    if any(k in blob for k in ("lecture", "explained", "lesson", "course", "tips")):
        return "educational"
    if any(k in blob for k in ("match", "highlights", "goal", "football", "cricket", "nba", "sports")):
        return "sports"
    if any(k in blob for k in ("reacts", "reaction", "watching")):
        return "reaction"
    if any(k in blob for k in ("cinematic", "montage", "b-roll", "travel")):
        return "cinematic"
    if any(k in blob for k in ("vlog", "day in")):
        return "vlog"
    if words and duration > 10:
        wpm = len(words) / (duration / 60.0)
        if wpm > 125:
            return "podcast"
    elif not words:
        return "cinematic"
    return "general"


def get_profile(mode: str, title: str = "", topic: str = "", words: list[dict] | None = None, duration: float = 0.0) -> ContentProfile:
    key = (mode or "auto").lower().strip()
    if key == "auto":
        key = detect_content_mode(title=title, topic=topic, words=words, duration=duration)
    return PROFILES.get(key, PROFILES["general"])


def apply_profile_defaults(cfg: dict, profile: ContentProfile, explicit_keys: set[str] | None = None) -> dict:
    """Apply profile defaults into `cfg` without overwriting explicit user overrides."""
    explicit = explicit_keys or set()
    out = dict(cfg)
    mapping = {
        "layout": profile.layout,
        "cap_preset": profile.cap_preset,
        "min_len": profile.min_len,
        "max_len": profile.max_len,
        "punch_zoom": profile.punch_zoom,
        "jump_cuts": profile.jump_cuts,
        "diarize": profile.diarize,
        "speaker_colors": profile.speaker_colors,
    }
    for k, val in mapping.items():
        if k not in explicit:
            out[k] = val
    out["profile_weights"] = dict(profile.weights)
    out["profile_mode"] = profile.name
    return out
