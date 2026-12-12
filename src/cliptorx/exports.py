"""Platform export profiles, clean-version output, thumbnail generation, and social content packages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .common import clock, probe, run, write_json


@dataclass(frozen=True)
class PlatformProfile:
    name: str
    aspect: str
    width: int
    height: int
    max_seconds: int
    audio_kbps: int = 192
    crf: int = 20


PLATFORM_PROFILES: dict[str, PlatformProfile] = {
    "youtube_shorts": PlatformProfile("youtube_shorts", "9:16", 1080, 1920, max_seconds=60),
    "instagram_reels": PlatformProfile("instagram_reels", "9:16", 1080, 1920, max_seconds=90),
    "tiktok": PlatformProfile("tiktok", "9:16", 1080, 1920, max_seconds=180),
    "facebook_reels": PlatformProfile("facebook_reels", "9:16", 1080, 1920, max_seconds=90),
    "youtube_landscape": PlatformProfile("youtube_landscape", "16:9", 1920, 1080, max_seconds=3600),
    "vertical_generic": PlatformProfile("vertical_generic", "9:16", 1080, 1920, max_seconds=180),
    "custom": PlatformProfile("custom", "9:16", 1080, 1920, max_seconds=600),
}


def get_platform_profile(name: str) -> PlatformProfile:
    return PLATFORM_PROFILES.get((name or "youtube_shorts").lower(), PLATFORM_PROFILES["youtube_shorts"])


def export_thumbnail(video_path: Path, dest: Path, ratio: float = 0.35) -> Path:
    """Extract a sharp representative JPG thumbnail from `video_path`."""
    info = probe(video_path)
    dur = max(0.2, float(info.get("duration") or 1.0))
    ts = max(0.05, min(dur - 0.05, dur * ratio))
    dest.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-ss", f"{ts:.2f}", "-i", str(video_path),
        "-frames:v", "1", "-q:v", "2", str(dest),
    ])
    return dest


def export_platform_variant(src_video: Path, dest: Path, profile: PlatformProfile, fast_encoder: str = "libx264") -> Path:
    """Create a platform-formatted export without upscaling past target resolution unnecessarily."""
    info = probe(src_video)
    sw, sh = int(info["width"]), int(info["height"])
    tw, th = profile.width, profile.height
    dest.parent.mkdir(parents=True, exist_ok=True)

    # If source already matches target aspect & dimensions closely, copy cleanly
    if sw == tw and sh == th:
        dest.write_bytes(src_video.read_bytes())
        return dest

    vf = (
        f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
        f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p"
    )
    v_args = (
        ["-c:v", "libx264", "-preset", "fast", "-crf", str(profile.crf), "-pix_fmt", "yuv420p"]
        if fast_encoder == "libx264"
        else ["-c:v", fast_encoder, "-b:v", "10M", "-pix_fmt", "yuv420p"]
    )
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(src_video),
        "-vf", vf, *v_args,
        "-c:a", "aac", "-b:a", f"{profile.audio_kbps}k", "-movflags", "+faststart", str(dest),
    ], timeout=600)
    return dest


def _suggest_keywords(
    title: str,
    caption: str,
    hashtags: list[str],
    clip_record: dict[str, Any],
    video: dict[str, Any] | None = None,
) -> list[str]:
    """Derive clean, non-repetitive search keywords from actual clip and source metadata."""
    seen: set[str] = set()
    keywords: list[str] = []

    def _add(term: str) -> None:
        cleaned = " ".join(str(term or "").lstrip("#").strip().split())
        low = cleaned.lower()
        if not cleaned or len(cleaned) < 2 or low in seen:
            return
        seen.add(low)
        keywords.append(cleaned)

    creator_name = str((video or {}).get("name") or "").strip()
    topic = str((video or {}).get("topic") or "").strip()
    if creator_name and creator_name.lower() not in ("source", "video", "local"):
        _add(creator_name)
    if topic and topic.lower() not in ("this video", "clips", "general", "auto"):
        _add(topic)
    for tag in hashtags:
        _add(tag)
    for token in title.replace("!", " ").replace("?", " ").replace(":", " ").split():
        bare = token.strip(".,\"'()[]{}")
        if len(bare) >= 4 and bare.lower() not in {"this", "that", "with", "from", "when", "what", "your", "into"}:
            _add(bare)
        if len(keywords) >= 10:
            break
    if not keywords and caption:
        for token in caption.split()[:5]:
            _add(token.strip(".,!?"))
    return keywords[:10]


def build_social_metadata(
    pick: dict[str, Any],
    clip_record: dict[str, Any],
    words: list[dict[str, Any]],
    video: dict[str, Any] | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble honest, publish-ready social metadata package for a rendered clip."""
    title = str(pick.get("title") or clip_record.get("file") or "Highlight").strip()
    caption = str(pick.get("caption") or "").strip()
    hashtags = [str(t).strip() for t in (pick.get("hashtags") or []) if str(t).strip()]
    why = str(pick.get("why") or "").strip()
    transcript_text = " ".join(str(w.get("w", "")) for w in words).strip()
    start_s = float(pick.get("start") or clip_record.get("start") or 0.0)
    end_s = float(pick.get("end") or clip_record.get("end") or 0.0)
    src_range = f"{clock(start_s)} -> {clock(end_s)}"

    creator_name = str((video or {}).get("name") or "").strip()
    src_url = str((video or {}).get("url") or (video or {}).get("local_path") or "").strip()
    social_caption = caption or title
    tags_line = " ".join(hashtags)
    yt_desc_parts = [social_caption]
    if why:
        yt_desc_parts.append(why)
    if creator_name and src_url:
        yt_desc_parts.append(f"Source: {creator_name} ({src_url}) [{src_range}]")
    elif src_url:
        yt_desc_parts.append(f"Source: {src_url} [{src_range}]")
    if tags_line:
        yt_desc_parts.append(tags_line)
    youtube_description = "\n\n".join(p for p in yt_desc_parts if p).strip()

    ig_caption = f"{social_caption}\n\n{tags_line}".strip() if tags_line else social_caption
    tiktok_tags = " ".join(hashtags[:5])
    tiktok_caption = f"{social_caption} {tiktok_tags}".strip() if tiktok_tags else social_caption
    keywords = _suggest_keywords(title, social_caption, hashtags, clip_record, video=video)

    w_px = int((cfg or {}).get("width") or 1080)
    h_px = int((cfg or {}).get("height") or 1920)
    aspect = str((cfg or {}).get("aspect") or ("9:16" if h_px > w_px else "16:9"))
    cap_lang = str(clip_record.get("language") or (cfg or {}).get("language") or "auto")
    cap_style = str((cfg or {}).get("cap_preset") or "hormozi")
    quality_notes = list(clip_record.get("quality_notes") or [])

    pinned_comment = (
        f"Clipped from {clock(start_s)}-{clock(end_s)}. "
        "Which moment stood out most to you?"
    )
    return {
        "title": title,
        "description": f"{social_caption}\n\n{tags_line}".strip(),
        "social_caption": social_caption,
        "youtube_description": youtube_description,
        "instagram_caption": ig_caption,
        "tiktok_caption": tiktok_caption,
        "hashtags": hashtags,
        "keywords": keywords,
        "suggested_pinned_comment": pinned_comment,
        "source_timestamps": {"start": round(start_s, 2), "end": round(end_s, 2), "range": src_range},
        "duration_seconds": clip_record.get("seconds"),
        "resolution": f"{w_px}x{h_px}",
        "aspect": aspect,
        "layout": clip_record.get("look"),
        "framing_reason": clip_record.get("framing_reason"),
        "caption_language": cap_lang,
        "caption_style": cap_style,
        "editorial_score": clip_record.get("editorial_score") or pick.get("score"),
        "editorial_score_note": (
            "Editorial estimate from audio, visual, speech, and context signals; "
            "not a guarantee of views or virality."
        ),
        "selection_explanation": why,
        "score_breakdown": pick.get("score_breakdown"),
        "quality_notes": quality_notes,
        "source_attribution": {
            "creator": creator_name,
            "source": src_url,
            "reuse_note": "Verify creator permission or fair-use rights before publishing.",
        },
        "transcript_excerpt": transcript_text[:500],
    }


def write_clip_package_files(out_dir: Path, metadata: dict[str, Any]) -> Path:
    return write_json(out_dir / "metadata.json", metadata)
