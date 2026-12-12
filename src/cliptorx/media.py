"""Media ingestion for both remote stream URLs (yt-dlp) and local video/audio files."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from .common import Problem, probe, read_json, run, say, write_json
from .security import validate_remote_url

META_KEYS = (
    "id",
    "title",
    "channel",
    "uploader",
    "duration",
    "view_count",
    "live_status",
    "is_live",
    "was_live",
    "webpage_url",
    "extractor_key",
    "timestamp",
    "release_timestamp",
    "upload_date",
)

LOCAL_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".flv", ".ts", ".m4v",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac",
}


def is_local_source(source: str | Path) -> bool:
    """Return True if `source` points to an existing local file (or looks like a file path)."""
    text = str(source).strip()
    if text.startswith(("http://", "https://")):
        return False
    p = Path(text).expanduser()
    if p.exists():
        return True
    return p.suffix.lower() in LOCAL_EXTENSIONS and "://" not in text


def resolve_local_path(source: str | Path) -> Path:
    p = Path(str(source).strip()).expanduser().resolve()
    if not p.exists():
        raise Problem(f"local file not found: {p}")
    if not p.is_file():
        raise Problem(f"not a file: {p}")
    return p


def source_fingerprint(source: str) -> str:
    """Compute stable fingerprint for deduplicating local media files or remote URLs."""
    if is_local_source(source):
        p = resolve_local_path(source)
        st = p.stat()
        h = hashlib.sha256()
        h.update(str(st.st_size).encode())
        with open(p, "rb") as fh:
            h.update(fh.read(65536))
            if st.st_size > 65536:
                fh.seek(max(0, st.st_size - 65536))
                h.update(fh.read(65536))
        return f"file:{h.hexdigest()[:16]}"
    return f"url:{hashlib.sha256(source.strip().encode()).hexdigest()[:16]}"


def expand_inputs(sources: list[str]) -> list[str]:
    """Expand directories into sorted media files and deduplicate by source fingerprint."""
    expanded: list[str] = []
    for raw in sources:
        s = str(raw or "").strip()
        if not s:
            continue
        if s.startswith(("http://", "https://")):
            expanded.append(s)
            continue
        p = Path(s).expanduser()
        if p.is_dir():
            files = sorted(
                (f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in LOCAL_EXTENSIONS),
                key=lambda f: str(f).lower(),
            )
            if not files:
                raise Problem(f"no supported video/audio files found in directory: {p}")
            expanded.extend(str(f.resolve()) for f in files)
        else:
            expanded.append(s)

    unique: list[str] = []
    seen_fps: set[str] = set()
    for item in expanded:
        try:
            fp = source_fingerprint(item)
        except Problem:
            fp = item
        if fp not in seen_fps:
            seen_fps.add(fp)
            unique.append(item)
    return unique


def validate_media_integrity(path: Path) -> dict:
    """Confirm media file has valid playable streams and non-zero duration."""
    info = probe(path)
    if info["duration"] <= 0.1 or (not info["has_video"] and not info["has_audio"]):
        raise Problem(f"corrupted or empty media file: {path.name}")
    return info


def ytdlp_args(url: str, cookies: str | None = None) -> list[str]:
    """Options needed by yt-dlp calls for this URL."""
    args = ["--no-playlist", "--no-warnings"]
    if "youtu" in url and not shutil.which("deno"):
        for runtime in ("node", "bun"):
            path = shutil.which(runtime)
            if path:
                args += ["--js-runtimes", f"{runtime}:{path}"]
                break
    if cookies:
        args += ["--cookies-from-browser", cookies]
    return args


def friendly(exc: Exception, url: str) -> Problem:
    """Translate common yt-dlp failures into actionable messages."""
    text = str(exc)
    low = text.lower()
    if "confirm your age" in low or "sign in to confirm" in low or "age-restricted" in low:
        return Problem(
            "YouTube requires sign-in for this video (age-restricted). "
            "Run again with --cookies chrome (or your signed-in browser)."
        )
    if "kick" in url and ("403" in text or "forbidden" in low):
        return Problem("Kick blocked the download. Run again with --cookies chrome.")
    if "subscriber" in low or "sub-only" in low or "only available to" in low:
        return Problem(
            "This VOD is subscriber-only. Run again with --cookies <browser> "
            "from an account with access."
        )
    if "not a bot" in low:
        return Problem(
            "YouTube requested bot verification. Run again with --cookies chrome, or try later."
        )
    return exc if isinstance(exc, Problem) else Problem(text)


def metadata(source: str, args: list[str], work: Path, refresh: bool = False) -> dict:
    """Fetch metadata for either a local file or a remote stream URL."""
    if is_local_source(source):
        local = resolve_local_path(source)
        info = validate_media_integrity(local)
        if not info["has_audio"] and not info["has_video"]:
            raise Problem(f"local media '{local.name}' has no valid streams")
        title = local.stem.replace("_", " ").replace("-", " ").strip() or local.name
        meta = {
            "id": local.stem,
            "title": title,
            "channel": "Local",
            "uploader": "Local",
            "name": local.parent.name or "Local",
            "duration": info["duration"],
            "has_video": info["has_video"],
            "has_audio": info["has_audio"],
            "audio_tracks": info["audio_tracks"],
            "fingerprint": source_fingerprint(str(local)),
            "view_count": 0,
            "live_status": "not_live",
            "is_live": False,
            "was_live": False,
            "webpage_url": str(local),
            "extractor_key": "local",
            "is_local": True,
            "local_path": str(local),
            "_at": time.time(),
        }
        write_json(work / "meta.json", meta)
        return meta

    safe_url = validate_remote_url(source, resolve_dns=True)
    cached = work / "meta.json"
    meta = read_json(cached)
    stale = meta and meta.get("live_status") == "is_live" and time.time() - meta.get("_at", 0) > 300
    if meta and not refresh and not stale:
        return meta
    try:
        full = json.loads(run(["yt-dlp", "-J", *args, "--", safe_url], timeout=240) or "{}")
    except Problem as exc:
        raise friendly(exc, source) from None
    meta = {k: full.get(k) for k in META_KEYS}
    meta["name"] = meta.get("channel") or meta.get("uploader") or "creator"
    meta["source_language"] = full.get("language")
    subs_dict = full.get("subtitles") if isinstance(full.get("subtitles"), dict) else {}
    auto_dict = full.get("automatic_captions") if isinstance(full.get("automatic_captions"), dict) else {}
    meta["available_subtitles"] = sorted(k for k in subs_dict if k != "live_chat")
    meta["available_auto_captions"] = sorted(k for k in auto_dict if k != "live_chat")
    meta["is_local"] = False
    meta["fingerprint"] = source_fingerprint(safe_url)
    meta["_at"] = time.time()
    write_json(cached, meta)
    return meta


def _finished(folder: Path, stem: str) -> list[Path]:
    return [
        p
        for p in folder.glob(stem + ".*")
        if not p.name.endswith((".part", ".ytdl", ".json", ".tmp")) and ".part-" not in p.name
    ]


def audio(source: str, args: list[str], work: Path, live: bool = False, meta: dict | None = None) -> Path:
    """Return path to audio source (local file directly, or full audio track via yt-dlp)."""
    if meta and meta.get("is_local"):
        local = Path(meta["local_path"])
        say(f"using local media audio ({local.stat().st_size / 1e6:.1f} MB)", "good")
        return local

    have = _finished(work, "audio")
    if have and not live:
        say(f"reusing downloaded audio ({have[0].stat().st_size / 1e6:.0f} MB)", "good")
        return have[0]
    for old in work.glob("audio.*"):
        old.unlink(missing_ok=True)
    say("downloading stream audio (video downloaded later only for selected clips)...", "step")
    extra = ["--live-from-start"] if live and "youtu" in source else []
    safe_url = validate_remote_url(source, resolve_dns=True)
    try:
        run(
            [
                "yt-dlp",
                *args,
                *extra,
                "-f",
                "ba/b",
                "-N",
                "4",
                "-o",
                str(work / "audio.%(ext)s"),
                "--",
                safe_url,
            ],
            timeout=4 * 3600,
        )
    except Problem as exc:
        raise friendly(exc, source) from None
    have = _finished(work, "audio")
    if not have:
        raise Problem("download finished but no audio file appeared")
    say(f"audio ready ({have[0].stat().st_size / 1e6:.0f} MB)", "good")
    return have[0]


def video_slice(
    source: str,
    args: list[str],
    start: float,
    end: float,
    dest: Path,
    max_height: int,
    meta: dict | None = None,
    audio_track: int = 0,
) -> Path:
    """Slice [start, end] seconds of video into `dest` (.mp4)."""
    if dest.exists() and dest.stat().st_size > 20_000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    for old in dest.parent.glob(dest.stem + ".*"):
        old.unlink(missing_ok=True)

    s = max(0.0, float(start))
    dur = max(0.5, float(end) - s)

    if meta and meta.get("is_local"):
        local = Path(meta["local_path"])
        info = probe(local)
        if not info["has_video"]:
            raise Problem(f"local file '{local.name}' has no video stream (audio-only files cannot be clipped yet)")
        scale_filter = (
            f"scale=-2:'min({max_height},ih)'" if info["height"] > max_height else "null"
        )
        cmd: list[str | Path] = ["ffmpeg", "-y", "-v", "error", "-nostdin"]
        if s > 4.0:
            cmd += ["-ss", f"{s - 2.0:.3f}", "-i", local, "-ss", "2.000"]
        elif s > 0.0:
            cmd += ["-i", local, "-ss", f"{s:.3f}"]
        else:
            cmd += ["-i", local]
        cmd += ["-t", f"{dur:.3f}", "-map", "0:v:0"]
        if info["has_audio"]:
            idx = max(0, min(int(audio_track), max(0, len(info.get("audio_tracks", [])) - 1)))
            cmd += ["-map", f"0:a:{idx}"]
        else:
            # Synthesize silent audio stream for silent video clips so downstream mux/loudnorm works cleanly
            cmd = [
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                *(["-ss", f"{s - 2.0:.3f}", "-i", local, "-ss", "2.000"] if s > 4.0 else (["-i", local, "-ss", f"{s:.3f}"] if s > 0.0 else ["-i", local])),
                "-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=48000:d={dur:.3f}",
                "-t", f"{dur:.3f}", "-map", "0:v:0", "-map", "1:a:0",
            ]
        if scale_filter != "null":
            cmd += ["-vf", scale_filter]
        cmd += [
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", dest,
        ]
        run(cmd, timeout=600)
        if not dest.exists():
            raise Problem(f"failed to slice local video {s:.1f}-{end:.1f}s")
        return dest

    fmt = (
        f"bv*[height<={max_height}][vcodec^=avc1]+ba/bv*[height<={max_height}]+ba/"
        f"b[height<={max_height}]/bv*+ba/b"
    )
    safe_url = validate_remote_url(source, resolve_dns=True)
    try:
        run(
            [
                "yt-dlp",
                *args,
                "-f",
                fmt,
                "--merge-output-format",
                "mp4",
                "--download-sections",
                f"*{s:.2f}-{end:.2f}",
                "-o",
                str(dest.with_suffix(".%(ext)s")),
                "--",
                safe_url,
            ],
            timeout=1800,
        )
    except Problem as exc:
        raise friendly(exc, source) from None
    got = _finished(dest.parent, dest.stem)
    if not got:
        raise Problem(f"no video came back for {s:.0f}-{end:.0f}s")
    if got[0] != dest:
        got[0].replace(dest)
    return dest


def _pick_caption_lang(available: list[str], preferred: str | None, source_lang: str | None) -> str | None:
    """Choose the best matching track code from `available` (preferring `*-orig` spoken tracks)."""
    if not available:
        return None
    avail_map = {code.lower(): code for code in available}
    candidates: list[str] = []
    pref = (preferred or "").strip().lower()
    src = (source_lang or "").strip().lower()
    if pref in ("hinglish", "hi"):
        candidates.extend(["hi-orig", "hi", "hi-in", "en-orig", "en"])
    elif pref and pref != "auto":
        base = pref.split("-")[0]
        candidates.extend([f"{pref}-orig", pref, f"{base}-orig", base])
    if src:
        base_src = src.split("-")[0]
        candidates.extend([f"{src}-orig", src, f"{base_src}-orig", base_src])
    for orig_code in available:
        if orig_code.lower().endswith("-orig"):
            candidates.append(orig_code.lower())
    candidates.extend(["en-orig", "en", "hi-orig", "hi"])
    for cand in candidates:
        if cand in avail_map:
            return avail_map[cand]
        for low_k, real_k in avail_map.items():
            if low_k.startswith(cand + "-"):
                return real_k
    return available[0]


def fetch_remote_captions(
    source: str,
    args: list[str],
    work: Path,
    meta: dict,
    preferred_lang: str | None = None,
) -> tuple[Path | None, bool, str]:
    """Download available remote subtitle track without downloading audio/video.

    Returns `(caption_file_path, is_auto_generated, note)`.
    """
    if meta.get("is_local"):
        return None, False, "local source has no remote caption tracks"
    cap_dir = work / "source_captions"
    cap_dir.mkdir(parents=True, exist_ok=True)
    cached_files = sorted(
        (
            p for p in cap_dir.glob("track.*")
            if p.suffix.lower() in (".json3", ".vtt", ".srt") and p.stat().st_size > 32
        ),
        key=lambda p: (0 if p.suffix.lower() == ".json3" else 1),
    )
    manifest = read_json(cap_dir / "manifest.json", {}) or {}
    if cached_files and manifest.get("pref") == (preferred_lang or "auto"):
        return cached_files[0], bool(manifest.get("is_auto", True)), str(manifest.get("note") or "reused cached source captions")

    manual_langs = list(meta.get("available_subtitles") or [])
    auto_langs = list(meta.get("available_auto_captions") or [])
    src_lang = meta.get("source_language")

    chosen_manual = _pick_caption_lang(manual_langs, preferred_lang, src_lang)
    chosen_auto = _pick_caption_lang(auto_langs, preferred_lang, src_lang) if not chosen_manual else None

    if not chosen_manual and not chosen_auto:
        # Older cached meta.json might predate available_subtitles inspection; refresh once if keys absent
        if "available_subtitles" not in meta and "available_auto_captions" not in meta:
            try:
                meta = metadata(source, args, work, refresh=True)
            except Exception as exc:  # noqa: BLE001 - caption inspection is best-effort
                return None, False, f"caption track listing unavailable ({str(exc)[:120]})"
            manual_langs = list(meta.get("available_subtitles") or [])
            auto_langs = list(meta.get("available_auto_captions") or [])
            src_lang = meta.get("source_language")
            chosen_manual = _pick_caption_lang(manual_langs, preferred_lang, src_lang)
            chosen_auto = _pick_caption_lang(auto_langs, preferred_lang, src_lang) if not chosen_manual else None
        if not chosen_manual and not chosen_auto:
            return None, False, "no remote manual or automatic caption tracks listed in source metadata"

    is_auto = chosen_manual is None
    lang_code = chosen_manual or chosen_auto or "en"
    for old in cap_dir.glob("track.*"):
        old.unlink(missing_ok=True)

    safe_url = validate_remote_url(source, resolve_dns=True)
    sub_flag = "--write-auto-subs" if is_auto else "--write-subs"
    say(f"inspecting remote {'auto' if is_auto else 'manual'} captions ({lang_code})...", "step")
    try:
        run(
            [
                "yt-dlp",
                *args,
                "--skip-download",
                sub_flag,
                "--sub-langs",
                lang_code,
                "--sub-format",
                "json3/vtt/srt/best",
                "-o",
                str(cap_dir / "track"),
                "--",
                safe_url,
            ],
            timeout=180,
        )
    except Problem as exc:
        return None, is_auto, f"remote caption download failed: {str(exc)[:140]}"

    downloaded = sorted(
        (
            p for p in cap_dir.glob("track.*")
            if p.suffix.lower() in (".json3", ".vtt", ".srt") and p.stat().st_size > 32
        ),
        key=lambda p: (0 if p.suffix.lower() == ".json3" else 1),
    )
    if not downloaded:
        return None, is_auto, f"yt-dlp produced no usable caption file for '{lang_code}'"
    note = f"loaded {'automatic' if is_auto else 'manual'} remote captions ({lang_code}, {downloaded[0].suffix})"
    write_json(
        cap_dir / "manifest.json",
        {"pref": preferred_lang or "auto", "lang": lang_code, "is_auto": is_auto, "file": downloaded[0].name, "note": note},
    )
    return downloaded[0], is_auto, note
