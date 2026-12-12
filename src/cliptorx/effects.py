"""Non-destructive FFmpeg video effects, profanity muting, audio mastering, ducking, and intro/outro stitching."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .common import probe, run

DEFAULT_PROFANITY = {
    "fuck", "fucking", "fucker", "shit", "shitting", "bitch", "asshole",
    "bastard", "dick", "cunt", "motherfucker", "bullshit",
}


def color_filter(in_label: str, out_label: str, preset: str) -> str | None:
    """Return FFmpeg eq color-correction stage for `preset` (vibrant/cinematic/clean/none)."""
    p = (preset or "none").lower()
    if p == "vibrant":
        return f"[{in_label}]eq=contrast=1.06:saturation=1.18:brightness=0.01[{out_label}]"
    if p == "cinematic":
        return f"[{in_label}]eq=contrast=1.08:saturation=0.92:gamma=0.96[{out_label}]"
    if p == "clean":
        return f"[{in_label}]eq=contrast=1.03:brightness=0.02:saturation=1.04[{out_label}]"
    return None


def fade_video_filter(in_label: str, out_label: str, length: float, d: float = 0.35) -> str:
    fade_out_t = max(0.2, length - d)
    return f"[{in_label}]fade=t=in:st=0:d={d:.2f},fade=t=out:st={fade_out_t:.2f}:d={d:.2f}[{out_label}]"


def speed_ramp_filter(in_label: str, out_label: str, factor: float = 1.15) -> str:
    """Gentle speed adjustment filter for energetic pacing (factor in [0.5, 2.0])."""
    f = min(2.0, max(0.5, float(factor)))
    return f"[{in_label}]setpts=PTS/{f:.3f}[{out_label}]"


def progress_bar_filter(
    in_label: str,
    out_label: str,
    W: int,
    H: int,
    length: float,
    color_hex: str = "FFD400",
    bar_h: int = 8,
) -> tuple[str, str]:
    """Build filtergraph stages generating and sweeping a thin progress bar along the bottom edge."""
    clean_hex = re.sub(r"[^0-9A-Fa-f]", "", str(color_hex or "FFD400"))[:6] or "FFD400"
    dur = max(0.2, float(length))
    h = max(4, min(16, int(bar_h)))
    src_stage = f"color=c=0x{clean_hex}:s={W}x{h}:d={dur:.3f}[_pbar_src]"
    ov_stage = (
        f"[{in_label}][_pbar_src]overlay=x='-w*(1-min(1,t/{dur:.3f}))':y={max(0, H - h)}:shortest=1[{out_label}]"
    )
    return src_stage, ov_stage


def render_lower_third(
    title: str,
    subtitle: str | None,
    cfg: dict,
    path: Path,
) -> tuple[Path, int, int] | None:
    """Render a clean accent lower-third PNG overlay for educational/podcast/gaming intros."""
    label = str(title or "").strip()
    if not label:
        return None
    from PIL import Image, ImageDraw, ImageFont

    from .common import font_file

    W = int(cfg.get("width", 1080))
    f_main = max(24, int(W * 0.032))
    f_sub = max(18, int(W * 0.022))
    fp_b = font_file("bold") or font_file("sans")
    fp_r = font_file("sans") or fp_b
    font_m = ImageFont.truetype(fp_b, f_main) if fp_b else ImageFont.load_default(f_main)
    font_s = ImageFont.truetype(fp_r, f_sub) if fp_r else ImageFont.load_default(f_sub)

    sub_txt = str(subtitle or "").strip()
    tw = max(int(font_m.getlength(label[:36])), int(font_s.getlength(sub_txt[:42])) if sub_txt else 0)
    bw = min(int(W * 0.78), tw + 44)
    bh = int(f_main * (2.35 if sub_txt else 1.65))
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=12, fill=(14, 18, 28, 220))
    draw.rounded_rectangle((0, 0, 8, bh - 1), radius=4, fill=(255, 212, 0, 255))
    draw.text((22, 10 if sub_txt else bh // 2), label[:36], font=font_m, fill=(255, 255, 255, 255), anchor="lt" if sub_txt else "lm")
    if sub_txt:
        draw.text((22, int(f_main * 1.25)), sub_txt[:42], font=font_s, fill=(185, 198, 224, 240), anchor="lt")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path, img.width, img.height


def freeze_moment_clip(src: Path, dest: Path, at_sec: float = 1.0, hold_sec: float = 1.2) -> Path:
    """Create a real FFmpeg freeze-frame hold effect cleanly around `at_sec`."""
    info = probe(src)
    dur = float(info.get("duration") or 3.0)
    t_split = max(0.3, min(dur - 0.3, float(at_sec)))
    h = max(0.4, min(3.0, float(hold_sec)))
    dest.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"[0:v]split=3[v0][vf][v1];"
        f"[v0]trim=0:{t_split:.2f},setpts=PTS-STARTPTS[a];"
        f"[vf]trim={t_split:.2f}:{t_split + 0.05:.2f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={h:.2f},trim=0:{h:.2f}[hold];"
        f"[v1]trim={t_split:.2f}:{dur:.2f},setpts=PTS-STARTPTS[b];"
        f"[a][hold][b]concat=n=3:v=1:a=0,format=yuv420p[vout]"
    )
    af = (
        f"[0:a]asplit=2[a0][a1];"
        f"[a0]atrim=0:{t_split:.2f},asetpts=PTS-STARTPTS[aa];"
        f"anullsrc=channel_layout=stereo:sample_rate=48000:d={h:.2f}[asil];"
        f"[a1]atrim={t_split:.2f}:{dur:.2f},asetpts=PTS-STARTPTS[ab];"
        f"[aa][asil][ab]concat=n=3:v=0:a=1[aout]"
    )
    has_aud = bool(info.get("has_audio", True))
    cmd = ["ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(src), "-filter_complex", vf + (";" + af if has_aud else "")]
    cmd += ["-map", "[vout]"] + (["-map", "[aout]"] if has_aud else [])
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p"]
    if has_aud:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += [str(dest)]
    run(cmd, timeout=300)
    return dest


def mask_profanity(words: list[dict], extra_words: list[str] | None = None) -> tuple[list[dict], list[tuple[float, float]]]:
    """Return (masked_words, mute_spans) for profanity muting without altering timing."""
    banned = set(DEFAULT_PROFANITY)
    if extra_words:
        banned |= {str(w).strip().lower() for w in extra_words if str(w).strip()}
    out: list[dict] = []
    spans: list[tuple[float, float]] = []
    for w in words:
        raw = str(w["w"])
        bare = re.sub(r"[^\w']", "", raw.lower())
        if bare in banned:
            masked = raw[0] + "*" * max(2, len(bare) - 1) if raw else "***"
            out.append({**w, "w": masked})
            spans.append((max(0.0, float(w["s"]) - 0.04), float(w["e"]) + 0.04))
        else:
            out.append(dict(w))
    return out, spans


def check_audio_clipping(samples: np.ndarray) -> dict[str, float]:
    """Measure peak amplitude and clipped sample ratio in normalized [-1, 1] audio."""
    if not len(samples):
        return {"peak": 0.0, "clipped_ratio": 0.0}
    abs_s = np.abs(samples)
    peak = float(np.max(abs_s))
    clipped = float(np.mean(abs_s >= 0.99))
    return {"peak": round(peak, 4), "clipped_ratio": round(clipped, 6)}


def build_audio_chain(
    length: float,
    cfg: dict,
    mute_spans: list[tuple[float, float]] | None = None,
    bgm_input_idx: int | None = None,
    has_source_audio: bool = True,
    speed_factor: float = 1.0,
) -> tuple[str, str]:
    """Build FFmpeg audio processing chain: denoise, compress, profanity mute, ducked BGM, loudnorm."""
    f = min(2.0, max(0.5, float(speed_factor or 1.0)))
    if has_source_audio:
        filters: list[str] = ["aresample=48000"]
        if cfg.get("audio_denoise"):
            filters.append("afftdn=nf=-24")
        if cfg.get("audio_compress"):
            filters.append("acompressor=threshold=-18dB:ratio=3:attack=10:release=120")
        for ms, me in (mute_spans or [])[:25]:
            filters.append(f"volume=enable='between(t,{ms:.2f},{me:.2f})':volume=0")
        if abs(f - 1.0) > 0.01:
            filters.append(f"atempo={f:.3f}")
        eff_len = max(0.2, float(length) / f)
        if cfg.get("fade_io"):
            fade_t = max(0.2, eff_len - 0.30)
            filters.append(f"afade=t=in:st=0:d=0.20,afade=t=out:st={fade_t:.2f}:d=0.30")
        stages: list[str] = [f"[0:a]{','.join(filters)}[main_a]"]
    else:
        eff_len = max(0.2, float(length) / f)
        stages = [f"anullsrc=channel_layout=stereo:sample_rate=48000:d={eff_len:.3f}[main_a]"]
    cur_label = "main_a"

    if bgm_input_idx is not None:
        bgm_db = float(cfg.get("bgm_db", -22.0))
        stages.append(f"[{bgm_input_idx}:a]volume={bgm_db:.1f}dB,aresample=48000[bgm_raw]")
        if has_source_audio and cfg.get("bgm_ducking", True):
            # Split main voice so sidechaincompress ducks BGM whenever voice is present
            stages.append(f"[{cur_label}]asplit=2[voice_mix][voice_sc]")
            stages.append(
                "[bgm_raw][voice_sc]sidechaincompress=threshold=0.03:ratio=5:attack=80:release=350[bgm_ducked]"
            )
            stages.append("[voice_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2[mixed_a]")
        else:
            stages.append(f"[{cur_label}][bgm_raw]amix=inputs=2:duration=first:dropout_transition=2[mixed_a]")
        cur_label = "mixed_a"

    if has_source_audio and cfg.get("loudness") is not None:
        stages.append(f"[{cur_label}]loudnorm=I={cfg['loudness']}:TP=-1.5:LRA=11,aresample=48000[aud]")
        cur_label = "aud"
    elif cfg.get("loudness") is not None and bgm_input_idx is not None:
        stages.append(f"[{cur_label}]loudnorm=I={cfg['loudness']}:TP=-1.5:LRA=11,aresample=48000[aud]")
        cur_label = "aud"
    else:
        stages.append(f"[{cur_label}]alimiter=limit=0.95,aresample=48000[aud]")
        cur_label = "aud"

    return ";".join(stages), cur_label


def stitch_intro_outro(
    main_clip: Path,
    dest: Path,
    intro_path: str | Path | None,
    outro_path: str | Path | None,
    W: int,
    H: int,
    fps: float = 30.0,
) -> Path:
    """Concatenate optional intro and/or outro video onto `main_clip`, normalizing resolution and audio."""
    parts: list[Path] = []
    if intro_path and Path(intro_path).expanduser().is_file():
        parts.append(Path(intro_path).expanduser())
    parts.append(main_clip)
    if outro_path and Path(outro_path).expanduser().is_file():
        parts.append(Path(outro_path).expanduser())
    if len(parts) == 1:
        if main_clip != dest:
            dest.write_bytes(main_clip.read_bytes())
        return dest

    inputs: list[str] = []
    filter_parts: list[str] = []
    concat_in: list[str] = []
    for idx, p in enumerate(parts):
        inputs += ["-i", str(p)]
        pinfo = probe(p)
        filter_parts.append(
            f"[{idx}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,"
            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps:.2f},format=yuv420p[v{idx}]"
        )
        if pinfo.get("has_audio"):
            filter_parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo[a{idx}]")
        else:
            dur = max(0.5, float(pinfo.get("duration") or 1.0))
            filter_parts.append(
                f"anullsrc=channel_layout=stereo:sample_rate=48000:d={dur:.2f}[a{idx}]"
            )
        concat_in.append(f"[v{idx}][a{idx}]")

    filter_parts.append("".join(concat_in) + f"concat=n={len(parts)}:v=1:a=1[vout][aout]")
    run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dest),
        ],
        timeout=600,
    )
    return dest
