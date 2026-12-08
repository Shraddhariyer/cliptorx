"""Optional live stream & OBS rolling-buffer clipping engine.

Kept strictly isolated from offline workflows; supports:
- Bounded FFmpeg rolling segment buffers (`-f segment -segment_wrap N`)
- OBS recording / replay directory watching
- Rolling audio spike detection + hotkey/trigger-file capture
- Incremental live transcription and instant short rendering
"""

from __future__ import annotations

import math
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from . import common, config, media, produce, qa, transcribe
from .common import Problem, decode, probe, read_json, run, say, slug, write_json

_LIVE_EXTS = {".mp4", ".mkv", ".ts", ".flv", ".mov", ".m4v"}


class RollingRingBuffer:
    """Manage a bounded directory of sequential stream segments for instant retroactive clipping."""

    def __init__(self, buffer_dir: Path, segment_sec: int = 5, max_slots: int = 36) -> None:
        self.buffer_dir = Path(buffer_dir)
        self.buffer_dir.mkdir(parents=True, exist_ok=True)
        self.segment_sec = max(2, int(segment_sec))
        self.max_slots = max(3, int(max_slots))

    def list_segments(self) -> list[Path]:
        segs = [
            p for p in self.buffer_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".ts", ".mp4", ".mkv") and p.stat().st_size > 2048
        ]
        segs.sort(key=lambda p: p.stat().st_mtime)
        return segs

    def tail_segments(self, seconds: float = 35.0) -> list[Path]:
        segs = self.list_segments()
        if not segs:
            return []
        needed = max(1, int(math.ceil(seconds / self.segment_sec)) + 1)
        return segs[-needed:]

    def start_capture(self, source: str, extra_args: list[str] | None = None) -> subprocess.Popen[bytes]:
        """Launch background FFmpeg process writing bounded ring segments into `buffer_dir`."""
        is_local = media.is_local_source(source)
        in_src = str(media.resolve_local_path(source)) if is_local else source
        if not is_local:
            from .security import validate_remote_url
            validate_remote_url(source, resolve_dns=True)
        pattern = str(self.buffer_dir / "seg_%04d.ts")
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            *(["-re"] if is_local else []),
            *(extra_args or []),
            "-i", in_src,
            "-c:v", "libx264", "-preset", "ultrafast", "-g", str(self.segment_sec * 24),
            "-c:a", "aac", "-b:a", "128k",
            "-f", "segment",
            "-segment_time", str(self.segment_sec),
            "-segment_wrap", str(self.max_slots),
            "-reset_timestamps", "1",
            pattern,
        ]
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def watch_obs_directory(watch_dir: Path, seen: dict[Path, int] | None = None) -> list[Path]:
    """Return newly completed / updated media files in an OBS recording or replay folder."""
    d = Path(watch_dir).expanduser()
    if not d.is_dir():
        raise Problem(f"OBS watch directory not found: {d}")
    known = seen if seen is not None else {}
    ready: list[Path] = []
    for p in sorted(d.iterdir()):
        if not p.is_file() or p.suffix.lower() not in _LIVE_EXTS:
            continue
        try:
            sz = p.stat().st_size
        except OSError:
            continue
        if sz < 10_000:
            continue
        if p not in known or sz > known[p]:
            known[p] = sz
            ready.append(p)
    return ready


def detect_live_spike(
    media_path: Path,
    baseline_rms: float | None = None,
    jump_db: float = 7.0,
) -> tuple[bool, float, float]:
    """Compute segment RMS and check whether audio jumped by >= `jump_db` over baseline."""
    info = probe(media_path)
    if not info.get("has_audio"):
        return False, baseline_rms or 0.0, 0.0
    dur = min(15.0, float(info.get("duration") or 5.0))
    samples = decode(media_path, 8000, 0.0, dur, enhance=False)
    if not len(samples):
        return False, baseline_rms or 0.0, 0.0
    rms = float(np.sqrt(np.mean(samples ** 2))) + 1e-6
    base = baseline_rms if (baseline_rms and baseline_rms > 1e-6) else rms
    db_above = 20.0 * math.log10(rms / base)
    # Slow exponential smoothing of baseline
    new_base = 0.8 * base + 0.2 * rms
    return db_above >= jump_db, new_base, round(db_above, 2)


def extract_instant_live_clip(
    ring: RollingRingBuffer | Path,
    outdir: Path,
    cfg: dict[str, Any] | None = None,
    pre_sec: float = 30.0,
    title: str = "LIVE HIGHLIGHT",
    fast: bool = False,
    clip_idx: int = 1,
) -> dict[str, Any]:
    """Concatenate trailing ring-buffer segments, run incremental transcription, and render short clip."""
    cfg = cfg or config.load()
    buf = ring if isinstance(ring, RollingRingBuffer) else RollingRingBuffer(ring)
    segs = buf.tail_segments(pre_sec)
    if not segs:
        raise Problem(f"no ring-buffer video segments available yet in {buf.buffer_dir}")

    outdir.mkdir(parents=True, exist_ok=True)
    work = common.CACHE_DIR / f"live_{slug(outdir.name, 20)}"
    work.mkdir(parents=True, exist_ok=True)
    clips_dir = work / "clips"
    clips_dir.mkdir(exist_ok=True)

    concat_list = clips_dir / f"live_{clip_idx:03d}.txt"
    lines = ["file '" + str(s.resolve()).replace("'", "'\\''") + "'" for s in segs]
    concat_list.write_text("\n".join(lines), encoding="utf-8")

    raw_join = clips_dir / f"live_{clip_idx:03d}_join.mp4"
    run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", str(raw_join),
        ],
        timeout=300,
    )

    info = probe(raw_join)
    full_dur = float(info.get("duration") or 0.0)
    if full_dur < 1.0:
        raise Problem("joined live segments contain less than 1 second of video")
    offset = max(0.0, full_dur - pre_sec)
    length = min(full_dur - offset, pre_sec)

    stem = f"{clip_idx:02d}_{slug(title, 40)}"
    words: list[dict[str, Any]] = []
    cap_lang = str(cfg.get("language") or "auto")
    if info.get("has_audio"):
        samples = decode(raw_join, transcribe.RATE, offset, length, enhance=bool(cfg.get("speech_enhance", True)))
        try:
            words, cap_lang = transcribe.transcribe(
                cfg.get("caption_model", "base"),
                samples,
                language=cfg.get("language", "auto"),
                cfg=cfg,
            )
        except Exception:
            words = []

    dest = outdir / f"{stem}.mp4"
    look, _, export_files = produce._render_from_source(
        raw_join,
        offset,
        length,
        words,
        title,
        clips_dir,
        stem,
        dest,
        cfg,
        {},
        None,
        fast=fast,
        render_overlays=True,
    )
    qrep = qa.verify_clip(dest, project_dir=outdir, cfg=cfg, check_signals=False)
    rec = {
        "id": stem,
        "file": dest.name,
        "type": "live",
        "title": title,
        "look": look,
        "seconds": round(length, 1),
        "language": cap_lang,
        "words": len(words),
        "qa_passed": qrep["passed"],
        "exports": [p.name for p in export_files],
    }
    clips_doc_path = outdir / "clips.json"
    existing = read_json(clips_doc_path, {"source": {"name": "Live", "title": title}, "clips": []})
    existing["clips"].append(rec)
    write_json(clips_doc_path, existing)
    say(f"live clip saved: {dest.name} ({length:.1f}s, {len(words)} words)", "good")
    return rec


def run_live_watcher(
    outdir: Path,
    cfg: dict[str, Any] | None = None,
    source: str | None = None,
    watch_dir: Path | None = None,
    trigger_file: Path | None = None,
    pre_sec: float = 30.0,
    segment_sec: int = 5,
    max_slots: int = 36,
    auto_spike: bool = False,
    poll_interval: float = 1.5,
    max_iterations: int | None = None,
    stop_fn: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Watch a live source or OBS folder and emit instant clips on triggers or audio spikes."""
    cfg = cfg or config.load()
    buf = RollingRingBuffer(outdir / ".live_buffer", segment_sec=segment_sec, max_slots=max_slots)
    proc = buf.start_capture(source) if source else None
    seen_obs: dict[Path, int] = {}
    seen_segs: set[Path] = set()
    baseline: float | None = None
    last_trigger_ts = 0.0
    clips: list[dict[str, Any]] = []
    iters = 0

    try:
        while True:
            iters += 1
            if stop_fn and stop_fn():
                break

            triggered_title: str | None = None
            if trigger_file and trigger_file.is_file():
                txt = trigger_file.read_text(encoding="utf-8", errors="ignore").strip()
                trigger_file.unlink(missing_ok=True)
                triggered_title = txt or "LIVE HOTKEY CLIP"

            if watch_dir is not None:
                for fpath in watch_obs_directory(watch_dir, seen=seen_obs):
                    if auto_spike:
                        spiked, baseline, db = detect_live_spike(fpath, baseline, float(cfg.get("volume_jump_db", 7.0)))
                        if spiked:
                            triggered_title = f"LIVE SPIKE +{db:.1f}dB"

            if source is not None and auto_spike and not triggered_title:
                segs = buf.list_segments()
                if len(segs) >= 2:
                    newest_closed = segs[-2]
                    if newest_closed not in seen_segs:
                        seen_segs.add(newest_closed)
                        spiked, baseline, db = detect_live_spike(
                            newest_closed, baseline, float(cfg.get("volume_jump_db", 7.0))
                        )
                        if spiked and (time.time() - last_trigger_ts > max(10.0, pre_sec * 0.5)):
                            triggered_title = f"LIVE SPIKE +{db:.1f}dB"

            if triggered_title:
                try:
                    rec = extract_instant_live_clip(
                        buf,
                        outdir,
                        cfg,
                        pre_sec=pre_sec,
                        title=triggered_title,
                        clip_idx=len(clips) + 1,
                    )
                    clips.append(rec)
                    last_trigger_ts = time.time()
                except Exception as exc:  # noqa: BLE001
                    say(f"live trigger skipped: {exc}", "warn")

            if max_iterations is not None and iters >= max_iterations:
                break
            time.sleep(poll_interval)
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    return clips


def live_default_outdir(data_dir: Path | None = None) -> Path:
    return (data_dir or common.DATA_DIR) / "live"
