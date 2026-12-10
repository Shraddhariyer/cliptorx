"""Creator onboarding profiles, reusable preferences, and natural-language profile overrides."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from . import common, migration
from .common import DATA_DIR, Problem, read_json, slug, write_json

_DEFAULT_DATA_DIR = DATA_DIR
_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

_LAST_STYLE_KEYS = (
    "cap_preset",
    "cap_size",
    "cap_y",
    "cap_color",
    "cap_active",
    "cap_secondary",
    "cap_outline",
    "cap_upper",
    "speaker_colors",
    "dual_language",
    "editing_style",
)


class CreatorProfile(BaseModel):
    """Saved creator onboarding profile stored locally outside the public git repository."""

    slug: str = "default"
    creator_name: str = ""
    social_handles: dict[str, str] = Field(default_factory=dict)
    logo_path: str | None = None
    preferred_mode: str = "auto"
    preferred_caption_language: str = "auto"
    preferred_editing_style: str = "custom"
    cap_preset: str = "pill"
    default_min_len: int = Field(default=20, ge=3, le=300)
    default_max_len: int = Field(default=59, ge=5, le=600)
    default_platforms: list[str] = Field(default_factory=lambda: ["youtube_shorts"])
    default_aspect: str = "9:16"
    default_bgm: str | None = None
    default_bgm_db: float = -24.0
    min_score: int = Field(default=40, ge=1, le=99)
    watermark_pos: str = "top-right"
    watermark_opacity: float = Field(default=0.75, ge=0.1, le=1.0)
    cta_text: str | None = None
    brand_kit: str | None = None

    @field_validator("default_aspect", mode="before")
    @classmethod
    def _clean_aspect(cls, value: Any) -> str:
        norm = str(value or "9:16").strip()
        if norm not in ("9:16", "4:5", "1:1", "16:9"):
            raise ValueError(f"unsupported aspect ratio: {value!r}")
        return norm

    @field_validator("slug", mode="before")
    @classmethod
    def _clean_slug(cls, value: Any) -> str:
        raw = str(value or "").strip().lower()
        cleaned = slug(raw, 48) if raw else "default"
        if not _SAFE_SLUG_RE.match(cleaned):
            raise ValueError(f"invalid profile slug: {value!r}")
        return cleaned

    @field_validator("watermark_pos", mode="before")
    @classmethod
    def _clean_pos(cls, value: Any) -> str:
        norm = str(value or "top-right").strip().lower().replace("_", "-")
        if norm not in ("top-left", "top-right", "bottom-left", "bottom-right"):
            raise ValueError(f"unsupported watermark position: {value!r}")
        return norm

    def to_cfg_defaults(self) -> dict[str, Any]:
        """Convert creator profile into `config.DEFAULTS`-compatible overrides."""
        out: dict[str, Any] = {
            "mode": self.preferred_mode,
            "language": self.preferred_caption_language,
            "romanize": str(self.preferred_caption_language).lower() == "hinglish",
            "editing_style": self.preferred_editing_style,
            "cap_preset": self.cap_preset,
            "min_len": int(self.default_min_len),
            "max_len": int(self.default_max_len),
            "export_platforms": list(self.default_platforms),
            "aspect": self.default_aspect,
            "bgm_db": float(self.default_bgm_db),
            "min_score": int(self.min_score),
            "watermark_pos": self.watermark_pos,
            "watermark_opacity": float(self.watermark_opacity),
        }
        if self.default_bgm:
            out["bgm"] = self.default_bgm
        handles = {k: str(v).strip() for k, v in self.social_handles.items() if str(v).strip()}
        if handles:
            out["social_handles"] = handles
            out["watermark"] = "  •  ".join(f"{k.upper()}: {v}" for k, v in handles.items())
        elif self.creator_name.strip():
            out["watermark"] = self.creator_name.strip()
        if self.logo_path:
            out["logo_path"] = self.logo_path
        if self.cta_text:
            out["cta_text"] = self.cta_text
        if self.brand_kit:
            out["brand_kit"] = self.brand_kit
        return out


def profiles_dir(data_dir: Path | None = None, *, create: bool = True) -> Path:
    base = data_dir or (DATA_DIR if DATA_DIR != _DEFAULT_DATA_DIR else common.DATA_DIR)
    migration.auto_migrate_if_needed(base)
    d = base / "profiles"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def _validate_slug(name: str) -> str:
    raw = str(name or "").strip().lower()
    if "/" in raw or "\\" in raw or ".." in raw:
        raise Problem(f"invalid creator profile name: {name}")
    cleaned = slug(raw, 48)
    if not cleaned or not _SAFE_SLUG_RE.match(cleaned):
        raise Problem(f"invalid creator profile name: {name}")
    return cleaned


def get_active_profile_name(data_dir: Path | None = None) -> str | None:
    try:
        ptr = profiles_dir(data_dir, create=False) / "_active.txt"
        if not ptr.is_file():
            return None
        name = ptr.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not name or not _SAFE_SLUG_RE.match(name):
        return None
    return name


def set_active_profile(name: str, data_dir: Path | None = None) -> CreatorProfile:
    safe_name = _validate_slug(name)
    prof = load_profile(safe_name, data_dir=data_dir)
    if prof is None:
        raise Problem(f"creator profile '{safe_name}' not found")
    (profiles_dir(data_dir, create=True) / "_active.txt").write_text(safe_name, encoding="utf-8")
    return prof


def save_profile(
    profile: CreatorProfile,
    set_active: bool = True,
    data_dir: Path | None = None,
) -> Path:
    pdir = profiles_dir(data_dir, create=True)
    dest = pdir / f"{profile.slug}.json"
    write_json(dest, profile.model_dump(mode="json"))
    if set_active:
        (pdir / "_active.txt").write_text(profile.slug, encoding="utf-8")
    return dest


def load_profile(name: str | None = None, data_dir: Path | None = None) -> CreatorProfile | None:
    try:
        pdir = profiles_dir(data_dir, create=False)
        target = _validate_slug(name) if name else get_active_profile_name(data_dir)
        if not target:
            return None
        path = pdir / f"{target}.json"
        if not path.is_file():
            return None
        raw = read_json(path)
    except OSError:
        return None
    if not isinstance(raw, dict):
        return None
    return CreatorProfile.model_validate(raw)


def list_profiles(data_dir: Path | None = None) -> list[dict[str, Any]]:
    try:
        pdir = profiles_dir(data_dir, create=False)
        if not pdir.is_dir():
            return []
        entries = sorted(pdir.glob("*.json"))
    except OSError:
        return []
    active = get_active_profile_name(data_dir)
    out: list[dict[str, Any]] = []
    for p in entries:
        if p.name.startswith("_"):
            continue
        raw = read_json(p)
        if isinstance(raw, dict):
            out.append({
                "slug": raw.get("slug", p.stem),
                "creator_name": raw.get("creator_name", ""),
                "preferred_mode": raw.get("preferred_mode", "auto"),
                "preferred_editing_style": raw.get("preferred_editing_style", "custom"),
                "social_handles": raw.get("social_handles", {}),
                "active": (raw.get("slug", p.stem) == active),
            })
    return out


def missing_onboarding_fields(profile: CreatorProfile | None) -> list[str]:
    """Return only missing preferences so agents avoid re-asking saved onboarding data."""
    if profile is None:
        return [
            "creator_name",
            "social_handles",
            "preferred_mode",
            "preferred_caption_language",
            "preferred_editing_style",
            "default_min_len",
            "default_max_len",
            "default_platforms",
            "watermark_pos",
        ]
    missing: list[str] = []
    if not profile.creator_name.strip():
        missing.append("creator_name")
    if not profile.social_handles:
        missing.append("social_handles")
    if not profile.preferred_mode:
        missing.append("preferred_mode")
    if not profile.preferred_caption_language:
        missing.append("preferred_caption_language")
    if not profile.preferred_editing_style:
        missing.append("preferred_editing_style")
    if not profile.default_platforms:
        missing.append("default_platforms")
    return missing


def record_last_project_style(cfg: dict[str, Any], data_dir: Path | None = None) -> Path:
    """Persist caption and editing look from the latest project for fast NL recall."""
    pdir = profiles_dir(data_dir, create=True)
    payload = {k: cfg[k] for k in _LAST_STYLE_KEYS if k in cfg and cfg[k] is not None}
    return write_json(pdir / "_last_style.json", payload)


def load_last_project_style(data_dir: Path | None = None) -> dict[str, Any] | None:
    try:
        p = profiles_dir(data_dir, create=False) / "_last_style.json"
        if not p.is_file():
            return None
        raw = read_json(p)
    except OSError:
        return None
    return raw if isinstance(raw, dict) else None


def resolve_profile_defaults(
    cfg: dict[str, Any],
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Merge selected `cfg['profile']` defaults without clobbering explicit user overrides."""
    prof_name = cfg.get("profile")
    if not prof_name:
        return cfg
    dd = data_dir or (Path(cfg["_data_dir"]) if cfg.get("_data_dir") else None)
    prof = load_profile(str(prof_name), data_dir=dd)
    if prof is None:
        raise Problem(f"creator profile '{prof_name}' not found")
    explicit = set(cfg.get("_explicit") or ())
    merged = dict(cfg)
    for k, v in prof.to_cfg_defaults().items():
        if k not in explicit or merged.get(k) in (None, "", []):
            merged[k] = v
    return merged


def apply_creator_profile_nl(
    prompt: str,
    cfg: dict[str, Any],
    profile: CreatorProfile | None = None,
    explicit_keys: set[str] | None = None,
    data_dir: Path | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Apply saved profile preferences + natural-language deltas (`remove instagram`, `more cinematic`, ...)."""
    low = str(prompt or "").lower()
    explicit = set(explicit_keys if explicit_keys is not None else (cfg.get("_explicit") or ()))
    dd = data_dir or (Path(cfg["_data_dir"]) if cfg.get("_data_dir") else None)
    prof = profile
    if prof is None:
        m_prof = re.search(r"(?:use\s+)?profile\s+(?:named|called\s+)?([a-z0-9_-]{2,40})", low)
        cand_slug = m_prof.group(1) if m_prof else None
        if cand_slug in {"but", "and", "with", "for", "in", "on", "to", "that", "without", "more", "less", "as", "from", "while"}:
            cand_slug = None
        prof = load_profile(cand_slug, data_dir=dd)

    out = dict(cfg)
    notes: list[str] = []

    wants_usual = bool(
        re.search(
            r"\b(?:my|usual)\b[^.\n]{0,48}\b(?:branding|handles?|style|gaming|podcast|profile|default|preset|settings|youtube|instagram|tiktok|twitch|kick)\b"
            r"|\b(?:use|with|keep)\s+my\b"
            r"|\b(?:as|than)\s+usual\b"
            r"|\b(?:remove|without|drop|exclude)\s+(?:youtube|instagram|tiktok|twitch|kick)\b"
            r"|\bmake\b[^.\n]{0,36}\bwatermark\s+(?:smaller|bigger|larger)\b",
            low,
        )
    )
    branding_only_req = bool(
        re.search(r"\b(?:my|usual)\s+(?:creator\s+)?branding\b", low)
        and not re.search(
            r"\b(?:usual|creator)\s+(?:profile|style|mode|settings|preset)\b|\b(?:use|with|keep)\s+my\s+(?:profile|style|preset)\b",
            low,
        )
    )
    branding_keys = {
        "social_handles", "watermark", "watermark_pos", "watermark_opacity",
        "logo_path", "cta_text", "brand_kit",
    }
    if prof is not None and (wants_usual or out.get("profile")):
        for k, v in prof.to_cfg_defaults().items():
            if branding_only_req and k not in branding_keys:
                continue
            if k not in explicit:
                out[k] = v
        out["profile"] = prof.slug
        notes.append(
            f"Applied creator branding '{prof.slug}'"
            if branding_only_req
            else f"Applied creator profile '{prof.slug}'"
        )

    # Historical style recall: "same caption style as my previous/last project"
    if re.search(r"same\s+caption\s+style\s+as\s+(?:my\s+)?(?:previous|last)\s+project", low) or (
        "same caption style" in low and ("previous" in low or "last" in low)
    ):
        prev_style = load_last_project_style(data_dir=dd)
        if prev_style:
            for k, v in prev_style.items():
                if k not in explicit:
                    out[k] = v
            notes.append("Copied caption style from previous project")

    # Handle removal / scoping e.g. "remove instagram from this clip", "without tiktok", "youtube only"
    handles = dict(out.get("social_handles") or {})
    removed_plats: list[str] = []
    for plat in ("youtube", "instagram", "tiktok", "twitch", "kick"):
        if re.search(rf"(?:remove|without|no|drop|exclude|skip)\s+{plat}\b", low):
            if plat in handles:
                handles.pop(plat, None)
                removed_plats.append(plat)
    only_match = re.search(r"\b(youtube|instagram|tiktok|twitch|kick)\s+only\b", low)
    if only_match:
        keep = only_match.group(1)
        if handles:
            removed_plats.extend(p for p in list(handles) if p != keep)
            handles = {keep: handles[keep]} if keep in handles else {}
    if removed_plats:
        out["social_handles"] = handles
        if handles:
            out["watermark"] = "  •  ".join(f"{k.upper()}: {v}" for k, v in handles.items())
        elif "watermark" not in explicit:
            out["watermark"] = None
        notes.append(f"Removed {', '.join(sorted(set(removed_plats)))} handle(s) for this job")

    # Comparative style adjustments: "more cinematic than usual", "cleaner than usual", "more energetic"
    if "more cinematic" in low and "editing_style" not in explicit:
        out["editing_style"] = "cinematic"
        if "cap_preset" not in explicit:
            out["cap_preset"] = "cinematic"
        notes.append("Shifted editing_style to 'cinematic'")
    elif any(k in low for k in ("more minimal", "professional and minimal", "cleaner than usual", "less flashy")) and "editing_style" not in explicit:
        cur_mode = str(out.get("mode") or "")
        out["editing_style"] = "clean_gaming" if cur_mode == "gaming" else "minimal"
        if "cap_preset" not in explicit:
            out["cap_preset"] = "minimal"
        out["punch_zoom"] = False
        notes.append(f"Shifted editing_style to '{out['editing_style']}'")
    elif any(k in low for k in ("more energetic", "more hype", "more fast-paced")) and "editing_style" not in explicit:
        out["editing_style"] = "high_energy"
        notes.append("Shifted editing_style to 'high_energy'")

    if re.search(r"(?:watermark|logo)[^.\n]{0,20}\b(?:smaller|shrink|tiny|subtle)\b|\b(?:smaller|shrink)\s+(?:youtube|instagram|tiktok|twitch|kick\s+)?watermark\b", low):
        out["watermark_scale"] = 0.72
        notes.append("Reduced watermark_scale to 0.72")
    elif re.search(r"(?:watermark|logo)[^.\n]{0,20}\b(?:bigger|larger)\b|\b(?:bigger|larger)\s+(?:youtube|instagram|tiktok|twitch|kick\s+)?watermark\b", low):
        out["watermark_scale"] = 1.25
        notes.append("Increased watermark_scale to 1.25")

    return out, notes
