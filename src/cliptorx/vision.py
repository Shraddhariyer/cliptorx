"""Lightweight multimodal visual & gaming signal analysis via FFmpeg raw frame sampling."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .common import probe

VIS_W = 160
VIS_H = 90


def analyze_video_signals(
    media_path: str | Path | None,
    total_duration: float,
    lo: float = 0.0,
    hi: float | None = None,
    mode: str = "general",
    fps: float = 1.0,
) -> dict[str, np.ndarray]:
    """Compute per-second `motion`, `scene_cuts`, and `hud_activity` curves in [0, 1]."""
    secs = max(1, int(np.ceil(total_duration or 1.0)))
    zeros = np.zeros(secs, dtype=np.float32)
    if not media_path:
        return {"motion": zeros, "scene_cuts": zeros.copy(), "hud_activity": zeros.copy()}
    path = Path(media_path)
    if not path.exists():
        return {"motion": zeros, "scene_cuts": zeros.copy(), "hud_activity": zeros.copy()}

    info = probe(path)
    if not info.get("has_video"):
        return {"motion": zeros, "scene_cuts": zeros.copy(), "hud_activity": zeros.copy()}

    hi_val = min(float(total_duration or info["duration"]), float(hi)) if hi is not None else float(total_duration or info["duration"])
    span = max(1.0, hi_val - max(0.0, lo))
    # Cap analyzed frame count to keep very long streams responsive (~2400 samples max)
    sample_fps = min(fps, max(0.2, 2400.0 / span))

    cmd = [
        "ffmpeg", "-nostdin", "-v", "error",
        "-ss", f"{max(0.0, lo):.2f}", "-t", f"{span:.2f}",
        "-i", str(path), "-an",
        "-vf", f"fps={sample_fps:.4f},scale={VIS_W}:{VIS_H},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=180).stdout
    except Exception:
        return {"motion": zeros, "scene_cuts": zeros.copy(), "hud_activity": zeros.copy()}

    frame_size = VIS_W * VIS_H
    n = len(raw) // frame_size
    if n < 2:
        return {"motion": zeros, "scene_cuts": zeros.copy(), "hud_activity": zeros.copy()}

    frames = np.frombuffer(raw[: n * frame_size], dtype=np.uint8).reshape(n, VIS_H, VIS_W).astype(np.float32) / 255.0
    diffs = np.abs(np.diff(frames, axis=0))
    frame_motion = diffs.mean(axis=(1, 2))
    # Scene cuts: strong global luminance/structure jump relative to typical motion
    med_m = float(np.median(frame_motion)) + 0.04
    frame_cuts = (frame_motion > max(0.16, med_m * 3.0)).astype(np.float32)

    # Configurable corner HUD zone detector: top 18% + bottom 18% strips
    if mode in ("gaming", "sports", "auto"):
        band_h = max(4, int(VIS_H * 0.18))
        top_diff = diffs[:, :band_h, :].mean(axis=(1, 2))
        bot_diff = diffs[:, VIS_H - band_h:, :].mean(axis=(1, 2))
        frame_hud = np.clip((top_diff + bot_diff) * 2.5, 0.0, 1.0)
    else:
        frame_hud = np.zeros_like(frame_motion)

    motion_curve = np.zeros(secs, dtype=np.float32)
    cuts_curve = np.zeros(secs, dtype=np.float32)
    hud_curve = np.zeros(secs, dtype=np.float32)

    for idx in range(len(frame_motion)):
        t0 = int(lo + idx / sample_fps)
        t1 = min(secs, max(t0 + 1, int(np.ceil(lo + (idx + 1) / sample_fps))))
        m_val = float(np.clip(frame_motion[idx] * 4.5, 0.0, 1.0))
        motion_curve[t0:t1] = np.maximum(motion_curve[t0:t1], m_val)
        cuts_curve[t0:t1] = np.maximum(cuts_curve[t0:t1], float(frame_cuts[idx]))
        hud_curve[t0:t1] = np.maximum(hud_curve[t0:t1], float(frame_hud[idx]))

    return {"motion": motion_curve, "scene_cuts": cuts_curve, "hud_activity": hud_curve}
