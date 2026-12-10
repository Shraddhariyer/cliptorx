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


def build_social_metadata(pick: dict[str, Any], clip_record: dict[str, Any], words: list[dict[str, Any]]) -> dict[str, Any]:
    """Assemble honest, publish-ready social metadata package for a rendered clip."""
    title = str(pick.get("title") or clip_record.get("file") or "Highlight").strip()
    caption = str(pick.get("caption") or "").strip()
    hashtags = list(pick.get("hashtags") or [])
    why = str(pick.get("why") or "").strip()
    transcript_text = " ".join(str(w.get("w", "")) for w in words).strip()
    pinned_comment = (
        f"Clipped from {clock(float(pick.get('start', 0)))}-{clock(float(pick.get('end', 0)))}. "
        "Which part was your favorite?"
    )
    return {
        "title": title,
        "description": f"{caption}\n\n{' '.join(hashtags)}".strip(),
        "hashtags": hashtags,
        "suggested_pinned_comment": pinned_comment,
        "source_timestamps": {"start": pick.get("start"), "end": pick.get("end")},
        "selection_explanation": why,
        "score_breakdown": pick.get("score_breakdown"),
        "transcript_excerpt": transcript_text[:500],
    }


def write_clip_package_files(out_dir: Path, metadata: dict[str, Any]) -> Path:
    return write_json(out_dir / "metadata.json", metadata)
