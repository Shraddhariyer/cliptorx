"""Assemble, style, master, and re-render finished vertical clips."""

from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import frame, media, subs, titlecard, transcribe
from .common import Problem, decode, probe, read_json, run, say, slug, write_json

PAD = 5.0
ENV_RATE = 100


def _envelope(samples: np.ndarray, rate: int = 8000) -> np.ndarray:
    hop = rate // ENV_RATE
    n = len(samples) // hop
    if not n:
        return np.zeros(0, np.float32)
    e = np.log(np.sqrt(np.mean(samples[: n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-4)
    k = ENV_RATE
    trend = np.convolve(np.pad(e, k // 2, mode="edge"), np.ones(k) / k, mode="valid")[: len(e)]
    return (e - trend).astype(np.float32)


def sync(part: Path, audio_path: Path | None, guess: float, reach: float = 25.0) -> tuple[float, float]:
    """Align sliced video `part` with stream `audio_path` via envelope cross-correlation."""
    if not audio_path or not Path(audio_path).exists():
        return guess, 0.0
    probe_len = 20.0
    a = _envelope(decode(part, 8000, 0.5, probe_len))
    lo = max(0.0, guess + 0.5 - reach)
    b = _envelope(decode(audio_path, 8000, lo, probe_len + 2 * reach))
    if len(a) < ENV_RATE * 5 or len(b) <= len(a):
        return guess, 0.0
    a = (a - a.mean()) / (a.std() + 1e-6)
    win = np.lib.stride_tricks.sliding_window_view(b, len(a))
    mu, sd = win.mean(axis=1), win.std(axis=1) + 1e-6
    score = (win @ a - mu * a.sum()) / (len(a) * sd)
    k = int(np.argmax(score))
    return lo + k / ENV_RATE - 0.5, float(score[k])


@lru_cache(maxsize=1)
def video_encoder(fast: bool) -> str:
    """Return libx264, or a verified hardware H.264 encoder when fast=True."""
    if not fast:
        return "libx264"
    for enc in ("h264_videotoolbox", "h264_nvenc", "h264_qsv", "h264_amf", "h264_mf"):
        test = [
            "ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            "color=c=black:s=256x256:d=0.2", "-c:v", enc, "-f", "null", "-",
        ]
        try:
            if subprocess.run(test, capture_output=True, timeout=15).returncode == 0:
                return enc
        except subprocess.TimeoutExpired:
            continue
    return "libx264"


def _encode_args(enc: str, cfg: dict) -> list[str]:
    if enc == "libx264":
        return [
            "-c:v", "libx264", "-crf", str(cfg["crf"]),
            "-preset", cfg["x264_preset"], "-profile:v", "high", "-pix_fmt", "yuv420p",
        ]
    return ["-c:v", enc, "-b:v", "10M", "-maxrate", "14M", "-bufsize", "20M", "-pix_fmt", "yuv420p"]


def check_image(clip: Path, length: float, dest: Path) -> Path:
    """Create a 3-panel contact sheet at 20%, 50%, 80% of clip duration for quick visual QA."""
    from PIL import Image

    shots = []
    for i, f in enumerate((0.2, 0.5, 0.8)):
        tmp = dest.with_name(dest.stem + f"_{i}.jpg")
        run([
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-ss", f"{max(0.05, length * f):.2f}", "-i", str(clip),
            "-frames:v", "1", "-vf", "scale=360:-2", str(tmp),
        ])
        with Image.open(tmp) as im:
            shots.append(im.convert("RGB"))
        tmp.unlink(missing_ok=True)
    sheet = Image.new("RGB", (sum(s.width for s in shots) + 20, shots[0].height), (20, 20, 20))
    x = 0
    for s in shots:
        sheet.paste(s, (x, 0))
        x += s.width + 10
    sheet.save(dest, quality=85)
    return dest


def _apply_jump_cuts(
    src: Path,
    dest: Path,
    offset: float,
    length: float,
    words: list[dict],
    cfg: dict,
) -> tuple[Path, float, float, list[dict]]:
    """Trim silent dead-air pauses and remap word timestamps onto the tighter timeline."""
    raw_samples = decode(src, transcribe.RATE, offset, length, enhance=False)
    silences = transcribe.detect_silences(
        raw_samples,
        words,
        min_silence=float(cfg.get("silence_min_sec", 0.85)),
        pad=float(cfg.get("silence_pad_sec", 0.12)),
    )
    if not silences:
        return src, offset, length, words

    # Build complementary keep intervals [a, b]
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for s0, s1 in silences:
        if s0 - cursor >= 0.3:
            keep.append((cursor, s0))
        cursor = max(cursor, s1)
    if length - cursor >= 0.3:
        keep.append((cursor, length))
    if len(keep) <= 1 and sum(b - a for a, b in keep) >= length - 0.35:
        return src, offset, length, words

    # Remap words onto kept segments
    remapped: list[dict] = []
    out_cursor = 0.0
    seg_offsets: list[tuple[float, float, float]] = []  # (orig_a, orig_b, out_start)
    for a, b in keep:
        seg_offsets.append((a, b, out_cursor))
        for w in words:
            ws, we = float(w["s"]), float(w["e"])
            if we <= a or ws >= b:
                continue
            ns = max(a, ws) - a + out_cursor
            ne = min(b, we) - a + out_cursor
            if ne > ns + 0.02:
                remapped.append({"s": round(ns, 3), "e": round(ne, 3), "w": w["w"]})
        out_cursor += b - a

    new_length = round(out_cursor, 3)
    if new_length < 3.0 or not remapped:
        return src, offset, length, words

    # Concatenate video+audio cleanly with FFmpeg trim/atrim
    parts_filter: list[str] = []
    concat_in: list[str] = []
    for idx, (a, b, _) in enumerate(seg_offsets):
        sa, sb = offset + a, offset + b
        parts_filter.append(f"[0:v]trim=start={sa:.3f}:end={sb:.3f},setpts=PTS-STARTPTS[v{idx}]")
        parts_filter.append(f"[0:a]atrim=start={sa:.3f}:end={sb:.3f},asetpts=PTS-STARTPTS[a{idx}]")
        concat_in.append(f"[v{idx}][a{idx}]")
    parts_filter.append("".join(concat_in) + f"concat=n={len(seg_offsets)}:v=1:a=1[vcat][acat]")
    run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(src),
            "-filter_complex", ";".join(parts_filter),
            "-map", "[vcat]", "-map", "[acat]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", str(dest),
        ],
        timeout=600,
    )
    say(f"  jump cuts: trimmed {length - new_length:.1f}s of dead air ({len(silences)} cut(s))", "info")
    return dest, 0.0, new_length, remapped


def _watermark_xy(pos: str, W: int, H: int, ww: int, wh: int) -> tuple[int, int]:
    mx = int(W * 0.04)
    my_top = int(H * 0.04)
    my_bot = int(H * 0.14)  # Clear of TikTok/Reels bottom UI
    if pos == "top-left":
        return mx, my_top
    if pos == "top-right":
        return W - ww - mx, my_top
    if pos == "bottom-left":
        return mx, H - wh - my_bot
    return W - ww - mx, H - wh - my_bot


def _render_from_source(
    part: Path,
    offset: float,
    length: float,
    words: list[dict],
    title: str | None,
    clips_dir: Path,
    stem: str,
    dest: Path,
    cfg: dict,
    memory: dict,
    forced_cam: tuple[float, float, float, float] | None,
    fast: bool,
    spike_times: list[float] | None = None,
) -> tuple[str, Path | None, list[Path]]:
    """Build filtergraph, subtitles, titlecard, watermark, and encode `dest`. Returns (look, ass_path, exports)."""
    info = probe(part)
    if not info["width"]:
        raise Problem("source video has no picture")

    # Apply audio/video stream start offset correction if any
    av_skew = info["audio_start"] - info["video_start"]
    if abs(av_skew) > 0.03 and abs(av_skew) < 1.5:
        words = [
            {**w, "s": max(0.0, w["s"] + av_skew), "e": max(0.04, w["e"] + av_skew)}
            for w in words
        ]

    ass_path = subs.write(words, length, clips_dir / f"{stem}.ass", cfg)
    exports: list[Path] = []
    if cfg.get("export_srt", True):
        exports.append(subs.write_srt(words, length, dest.with_suffix(".srt"), cfg))
    if cfg.get("export_vtt", False):
        exports.append(subs.write_vtt(words, length, dest.with_suffix(".vtt"), cfg))

    graph, look, seam = frame.plan(part, offset, length, info, cfg, memory, forced_cam)
    W, H = int(cfg["width"]), int(cfg["height"])
    chain = graph
    v_label = "framed"

    if cfg.get("punch_zoom") and spike_times:
        pz = frame.punch_zoom_filter(v_label, "zoomed", spike_times, W, H)
        if pz:
            chain += ";" + pz
            v_label = "zoomed"

    if ass_path is not None:
        chain += f";[{v_label}]ass={ass_path.name}[subbed]"
        v_label = "subbed"

    inputs: list[str] = ["-ss", f"{offset:.3f}", "-t", f"{length:.3f}", "-i", str(part)]
    next_in = 1

    if title and str(cfg.get("title_style") or "pill").lower() != "none":
        try:
            rendered = titlecard.render(title, cfg, clips_dir / f"{stem}.title.png")
            if rendered:
                png, _, th = rendered
                y = int(seam - th / 2) if seam else int(H * cfg["title_top"])
                inputs += ["-i", str(png)]
                chain += f";[{v_label}][{next_in}:v]overlay=(W-w)/2:{max(0, y)}[titled]"
                v_label = "titled"
                next_in += 1
        except (OSError, ValueError) as exc:
            say(f"  title bar skipped ({exc})", "warn")

    wm_text = cfg.get("watermark")
    if wm_text:
        try:
            wm = titlecard.render_watermark(wm_text, cfg, clips_dir / f"{stem}.wm.png")
            if wm:
                wm_png, ww, wh = wm
                wx, wy = _watermark_xy(str(cfg.get("watermark_pos", "bottom-right")), W, H, ww, wh)
                inputs += ["-i", str(wm_png)]
                chain += f";[{v_label}][{next_in}:v]overlay={max(0, wx)}:{max(0, wy)}[wmarked]"
                v_label = "wmarked"
                next_in += 1
        except (OSError, ValueError) as exc:
            say(f"  watermark skipped ({exc})", "warn")

    # Audio chain (+ optional background music bed + loudness mastering)
    bgm_path = cfg.get("bgm")
    if bgm_path and Path(str(bgm_path)).expanduser().exists():
        bgm_resolved = str(Path(str(bgm_path)).expanduser())
        bgm_db = float(cfg.get("bgm_db", -24.0))
        inputs += ["-stream_loop", "-1", "-t", f"{length:.3f}", "-i", bgm_resolved]
        bgm_idx = next_in
        next_in += 1
        chain += (
            f";[{bgm_idx}:a]volume={bgm_db:.1f}dB,aresample=48000[bgm_a];"
            f"[0:a]aresample=48000[main_a];"
            f"[main_a][bgm_a]amix=inputs=2:duration=first:dropout_transition=2[mixed_a]"
        )
        a_label = "mixed_a"
    else:
        chain += ";[0:a]aresample=48000[main_a]"
        a_label = "main_a"

    if cfg.get("loudness") is not None:
        chain += f";[{a_label}]loudnorm=I={cfg['loudness']}:TP=-1.5:LRA=11[aud]"
        a_label = "aud"

    dest.parent.mkdir(parents=True, exist_ok=True)
    enc = video_encoder(fast)
    run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            *inputs,
            "-filter_complex", chain,
            "-map", f"[{v_label}]", "-map", f"[{a_label}]",
            *_encode_args(enc, cfg),
            "-r", f"{min(60.0, info['fps']):.3f}",
            "-c:a", "aac", "-b:a", f"{cfg['audio_kbps']}k",
            "-movflags", "+faststart", dest.name,
        ],
        timeout=3600,
        cwd=str(clips_dir),
    )
    produced = clips_dir / dest.name
    produced.replace(dest)
    return look, ass_path, exports


def make(index: int, pick: dict, ctx: dict, cfg: dict, memory: dict) -> dict:
    """Download/slice clip, sync, transcribe captions, render vertical clip, and save Studio state."""
    start, end = float(pick["start"]), float(pick["end"])
    length = end - start
    stem = f"{index:02d}_{slug(pick.get('title') or pick.get('type'), 48)}"
    say(
        f"clip {index}: {pick.get('title') or pick.get('type')}  ({length:.0f}s at "
        f"{int(start // 3600)}:{int(start // 60 % 60):02d}:{int(start % 60):02d})",
        "step",
    )

    clips_dir = ctx["work"] / "clips"
    clips_dir.mkdir(exist_ok=True)
    src_part = media.video_slice(
        ctx["url"],
        ctx["args"],
        start - PAD,
        end + PAD,
        clips_dir / f"{stem}.src.mp4",
        cfg["video_height"],
        meta=ctx.get("meta"),
        audio_track=int(cfg.get("audio_track", 0) or 0),
    )
    info = probe(src_part)
    if not info["width"]:
        raise Problem("the source video has no picture")

    if ctx.get("meta", {}).get("is_local"):
        offset = min(PAD, max(0.0, start))
        conf = 1.0
    else:
        at, conf = sync(src_part, ctx["audio"], start - PAD)
        offset = start - at if conf >= 0.45 else min(PAD, max(0.0, start))
        offset = min(max(0.0, offset), max(0.0, info["duration"] - length))
        if conf < 0.45:
            say(f"  weak sound match ({conf:.2f}); using requested times (~1s tolerance)", "warn")

    enhance = bool(cfg.get("speech_enhance", True))
    if not info.get("has_audio", True) or (ctx.get("meta") and not ctx["meta"].get("has_audio", True)):
        words, cap_lang = [], str(ctx.get("language") or "en")
    else:
        samples = decode(src_part, transcribe.RATE, offset, length, enhance=enhance)
        req_cap_lang = cfg.get("caption_language")
        tx_task = "translate" if (req_cap_lang == "en" and ctx["language"] not in ("en", None)) else "transcribe"
        words, cap_lang = transcribe.transcribe(
            cfg["caption_model"],
            samples,
            language=ctx["language"],
            cfg=cfg,
            initial_prompt=ctx.get("prompt_hint"),
            task=tx_task,
        )
    raw_words_snapshot = [dict(w) for w in words]

    active_part = src_part
    active_offset = offset
    active_length = length
    if cfg.get("jump_cuts"):
        jc_part = clips_dir / f"{stem}.jc.mp4"
        active_part, active_offset, active_length, words = _apply_jump_cuts(
            src_part, jc_part, offset, length, words, cfg
        )

    # Spike timestamps inside the clip for optional punch_zoom
    spike_times: list[float] = []
    if cfg.get("punch_zoom") and ctx.get("spike_db") is not None:
        sdb = ctx["spike_db"]
        s0, s1 = max(0, int(start)), min(len(sdb), int(np.ceil(end)))
        for t_sec in range(s0, s1):
            if float(sdb[t_sec]) >= cfg["volume_jump_db"]:
                rel = t_sec - start
                if not spike_times or rel - spike_times[-1] > 3.5:
                    spike_times.append(round(rel, 2))

    # Persist editable studio state next to output folder so re-render works anytime
    studio_dir = ctx["outdir"] / ".studio" / stem
    studio_dir.mkdir(parents=True, exist_ok=True)
    studio_src = studio_dir / "src.mp4"
    if cfg.get("keep_src", True):
        # Store trimmed source slice starting at active_offset for instant Studio re-renders
        if active_part == src_part and active_offset > 0.05:
            run(
                [
                    "ffmpeg", "-y", "-v", "error", "-nostdin",
                    "-ss", f"{active_offset:.3f}", "-t", f"{active_length:.3f}", "-i", str(active_part),
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", str(studio_src),
                ],
                timeout=600,
            )
            render_src = studio_src
            render_offset = 0.0
        else:
            shutil.copy2(active_part, studio_src)
            render_src = studio_src
            render_offset = active_offset
    else:
        render_src = active_part
        render_offset = active_offset

    dest = ctx["outdir"] / f"{stem}.mp4"
    look, _, exports = _render_from_source(
        render_src,
        render_offset,
        active_length,
        words,
        pick.get("title"),
        clips_dir,
        stem,
        dest,
        cfg,
        memory,
        ctx.get("cam"),
        ctx.get("fast", False),
        spike_times=spike_times,
    )

    # Save original raw transcript + editable caption JSON for Studio
    write_json(studio_dir / "transcript_raw.json", {"words": raw_words_snapshot, "language": cap_lang})
    subs.save_captions_json(
        words,
        studio_dir / "captions.json",
        meta={
            "id": stem,
            "file": dest.name,
            "length": round(active_length, 3),
            "language": cap_lang,
            "title": pick.get("title") or "",
            "caption": pick.get("caption") or "",
            "hashtags": pick.get("hashtags", []),
            "look": look,
            "cap_preset": cfg.get("cap_preset", "hormozi"),
            "cap_y": cfg.get("cap_y", 0.70),
            "cap_color": cfg.get("cap_color", "FFFFFF"),
            "cap_active": cfg.get("cap_active", "FFD400"),
            "title_style": cfg.get("title_style", "pill"),
            "layout": cfg.get("layout", "auto"),
            "cam": list(ctx["cam"]) if ctx.get("cam") else None,
            "watermark": cfg.get("watermark"),
            "spike_times": spike_times,
        },
    )

    checks = ctx["outdir"] / "checks"
    checks.mkdir(exist_ok=True)
    try:
        check_image(dest, active_length, checks / f"{stem}.jpg")
    except Problem:
        pass

    if src_part.exists():
        src_part.unlink(missing_ok=True)
    jc_tmp = clips_dir / f"{stem}.jc.mp4"
    if jc_tmp.exists():
        jc_tmp.unlink(missing_ok=True)

    say(f"  saved {dest.name} ({look}, {len(words)} words)", "good")
    return {
        "id": stem,
        "file": dest.name,
        "type": pick.get("type"),
        "title": pick.get("title"),
        "caption": pick.get("caption"),
        "hashtags": pick.get("hashtags", []),
        "score": pick.get("score"),
        "why": pick.get("why"),
        "look": look,
        "start": round(start, 1),
        "end": round(end, 1),
        "seconds": round(active_length, 1),
        "sync": round(conf, 2),
        "language": cap_lang,
        "exports": [p.name for p in exports],
    }


def rerender_clip(outdir: Path, clip_id: str, overrides: dict, base_cfg: dict) -> dict:
    """Re-render a clip in seconds from `.studio/<clip_id>/src.mp4` and updated captions/settings."""
    studio_dir = outdir / ".studio" / clip_id
    src = studio_dir / "src.mp4"
    cap_file = studio_dir / "captions.json"
    if not src.exists() or not cap_file.exists():
        raise Problem(f"clip '{clip_id}' does not have cached Studio source media to re-render")

    cap_data = read_json(cap_file, {}) or {}
    words = cap_data.get("words") or []
    meta = dict(cap_data.get("meta") or {})
    length = float(meta.get("length") or probe(src)["duration"])

    cfg = dict(base_cfg)
    for k in (
        "cap_preset", "cap_y", "cap_color", "cap_active", "cap_size", "cap_words",
        "cap_upper", "title_style", "layout", "watermark", "punch_zoom",
    ):
        if k in overrides and overrides[k] is not None:
            cfg[k] = overrides[k]
        elif k in meta and meta[k] is not None:
            cfg[k] = meta[k]

    title = overrides["title"] if "title" in overrides else meta.get("title")
    cam_override = overrides.get("cam", meta.get("cam"))
    forced_cam = tuple(float(v) for v in cam_override) if cam_override else None

    work_tmp = studio_dir / "render_tmp"
    work_tmp.mkdir(exist_ok=True)
    dest = outdir / (meta.get("file") or f"{clip_id}.mp4")
    memory: dict = {}
    look, _, exports = _render_from_source(
        src,
        0.0,
        length,
        words,
        title,
        work_tmp,
        clip_id,
        dest,
        cfg,
        memory,
        forced_cam,
        fast=bool(overrides.get("fast", False)),
        spike_times=meta.get("spike_times"),
    )

    checks = outdir / "checks"
    checks.mkdir(exist_ok=True)
    try:
        check_image(dest, length, checks / f"{clip_id}.jpg")
    except Problem:
        pass

    meta.update({
        "title": title or "",
        "look": look,
        "cap_preset": cfg.get("cap_preset"),
        "cap_y": cfg.get("cap_y"),
        "cap_color": cfg.get("cap_color"),
        "cap_active": cfg.get("cap_active"),
        "title_style": cfg.get("title_style"),
        "layout": cfg.get("layout"),
        "cam": list(forced_cam) if forced_cam else None,
        "watermark": cfg.get("watermark"),
    })
    subs.save_captions_json(words, cap_file, meta=meta)

    clips_meta_path = outdir / "clips.json"
    clips_json = read_json(clips_meta_path)
    if isinstance(clips_json, dict):
        for c in clips_json.get("clips", []):
            if c.get("id") == clip_id or c.get("file") == dest.name:
                c["title"] = title
                c["look"] = look
                if "caption" in overrides:
                    c["caption"] = overrides["caption"]
                if "hashtags" in overrides:
                    c["hashtags"] = overrides["hashtags"]
        write_json(clips_meta_path, clips_json)

    return {"id": clip_id, "file": dest.name, "look": look, "meta": meta, "exports": [p.name for p in exports]}
