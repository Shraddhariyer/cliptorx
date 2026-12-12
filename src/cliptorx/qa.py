"""Automated post-render quality assurance verifier producing `quality-report.json`."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from .common import probe, read_json, write_json


def _run_ffmpeg_log(args: list[str], timeout: int = 120) -> str:
    """Run an inspection FFmpeg command (`-f null -`) and return stderr+stdout text."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout)
        return (proc.stderr or "") + "\n" + (proc.stdout or "")
    except (subprocess.TimeoutExpired, OSError):
        return ""


def _parse_ass_overlaps(ass_path: Path | None) -> int:
    if not ass_path or not ass_path.is_file():
        return 0
    times: list[tuple[float, float]] = []
    pat = re.compile(r"^Dialogue:\s*\d+,(\d+:\d+:\d+\.\d+),(\d+:\d+:\d+\.\d+),")
    def _sec(ts: str) -> float:
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    for line in ass_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = pat.match(line)
        if m:
            times.append((_sec(m.group(1)), _sec(m.group(2))))
    times.sort()
    overlaps = 0
    for i in range(1, len(times)):
        if times[i][0] < times[i - 1][1] - 0.02:
            overlaps += 1
    return overlaps


def verify_clip(
    mp4: Path,
    clip_meta: dict[str, Any] | None = None,
    project_dir: Path | None = None,
    cfg: dict[str, Any] | None = None,
    check_signals: bool = True,
) -> dict[str, Any]:
    """Run deterministic and FFmpeg signal QA checks on a single rendered clip."""
    failures: list[str] = []
    warnings: list[str] = []
    meta = clip_meta or {}
    cid = str(meta.get("id") or mp4.stem)

    exists = mp4.is_file() and mp4.stat().st_size > 1000
    if not exists:
        return {
            "id": cid,
            "file": mp4.name,
            "exists": False,
            "valid_streams": False,
            "resolution": None,
            "duration": 0.0,
            "passed": False,
            "score": 0,
            "failures": ["rendered video missing or empty"],
            "warnings": [],
            "metrics": {},
            "retry_suggestions": {"re_render": True},
        }

    info = probe(mp4)
    has_video = bool(info.get("has_video") and info.get("width", 0) > 0 and info.get("height", 0) > 0)
    has_audio = bool(info.get("has_audio"))
    dur = float(info.get("duration") or 0.0)
    if not has_video or dur < 0.5:
        failures.append("invalid video stream or duration < 0.5s")

    # A/V sync offset
    av_skew = abs(float(info.get("audio_start", 0.0)) - float(info.get("video_start", 0.0)))
    if has_audio and av_skew > 0.25:
        warnings.append(f"A/V stream start offset is {av_skew:.2f}s (> 0.25s)")

    # Expected resolution / aspect check if specified
    if cfg:
        ew, eh = int(cfg.get("width") or 0), int(cfg.get("height") or 0)
        if ew and eh and (int(info["width"]) != ew or int(info["height"]) != eh):
            warnings.append(f"resolution {info['width']}x{info['height']} differs from configured {ew}x{eh}")

    # Caption integrity & safe-zone check
    cap_overlaps = 0
    ass_overlaps = 0
    if project_dir is not None:
        studio_dir = project_dir / ".studio" / cid
        cap_json = read_json(studio_dir / "captions.json")
        if isinstance(cap_json, dict):
            words = cap_json.get("words") or []
            for i in range(1, len(words)):
                if float(words[i]["s"]) < float(words[i - 1]["e"]) - 0.05:
                    cap_overlaps += 1
            cap_y = float((cap_json.get("meta") or {}).get("cap_y", 0.70))
            if not (0.10 <= cap_y <= 0.90):
                warnings.append(f"caption anchor cap_y={cap_y} is outside safe [0.10, 0.90] zone")
        for ass_cand in (
            project_dir / f"{cid}.ass",
            studio_dir / "render_tmp" / f"{cid}.ass",
        ):
            if ass_cand.is_file():
                ass_overlaps = _parse_ass_overlaps(ass_cand)
                break
    if cap_overlaps > 0 or ass_overlaps > 0:
        warnings.append(f"detected overlapping subtitle timings (words={cap_overlaps}, events={ass_overlaps})")

    # Watermark / clean output existence check
    if meta.get("clean_file") and project_dir is not None:
        if not (project_dir / meta["clean_file"]).is_file():
            warnings.append(f"expected clean export missing: {meta['clean_file']}")

    # FFmpeg signal checks: ebur128 loudness, blackdetect, silencedetect
    lufs: float | None = None
    peak_db: float | None = None
    black_spans = 0
    long_silences = 0

    if check_signals and has_video:
        if has_audio:
            sig_log = _run_ffmpeg_log([
                "ffmpeg", "-v", "info", "-nostdin", "-i", str(mp4),
                "-vf", "blackdetect=d=0.8:pix_th=0.10",
                "-af", "ebur128=framelog=verbose,silencedetect=noise=-48dB:d=2.5",
                "-f", "null", "-",
            ])
        else:
            sig_log = _run_ffmpeg_log([
                "ffmpeg", "-v", "info", "-nostdin", "-i", str(mp4),
                "-vf", "blackdetect=d=0.8:pix_th=0.10", "-an", "-f", "null", "-",
            ])
        black_spans = len(re.findall(r"black_start:", sig_log))
        if black_spans > 0:
            warnings.append(f"{black_spans} black-frame segment(s) >= 0.8s detected")

        if has_audio:
            expect_silent = meta.get("type") == "visual"
            m_lufs = re.findall(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS", sig_log)
            if m_lufs:
                lufs = float(m_lufs[-1])
                if lufs < -55.0 and not expect_silent:
                    warnings.append(f"near-silent audio track (integrated loudness {lufs:.1f} LUFS)")
            m_peak = re.findall(r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", sig_log)
            if m_peak:
                peak_db = float(m_peak[-1])
                if peak_db >= -0.05:
                    warnings.append(f"audio peak hits {peak_db:.2f} dBFS (possible clipping)")
            long_silences = len(re.findall(r"silence_end:", sig_log))
            if long_silences > 0 and not expect_silent:
                warnings.append(f"{long_silences} prolonged silent pause(s) >= 2.5s detected")

    # Compute overall QA score
    score = 100
    score -= len(failures) * 50
    score -= len(warnings) * 8
    score = max(0, min(100, score))
    passed = len(failures) == 0

    retry: dict[str, Any] = {}
    if peak_db is not None and peak_db >= -0.05:
        retry["loudness"] = -14
    if long_silences > 0 and meta.get("type") != "visual":
        retry["jump_cuts"] = True

    return {
        "id": cid,
        "file": mp4.name,
        "exists": True,
        "valid_streams": len(failures) == 0,
        "resolution": f"{info['width']}x{info['height']}",
        "duration": round(dur, 2),
        "passed": passed,
        "score": score,
        "failures": failures,
        "warnings": warnings,
        "metrics": {
            "bytes": mp4.stat().st_size,
            "resolution": f"{info['width']}x{info['height']}",
            "duration": round(dur, 2),
            "fps": round(float(info.get("fps") or 0.0), 2),
            "has_audio": has_audio,
            "av_skew_sec": round(av_skew, 3),
            "integrated_lufs": lufs,
            "peak_dbfs": peak_db,
            "black_spans": black_spans,
            "long_silences": long_silences,
            "caption_overlaps": cap_overlaps,
            "ass_overlaps": ass_overlaps,
        },
        "retry_suggestions": retry,
    }


def verify_project(
    project_dir: Path,
    cfg: dict[str, Any] | None = None,
    check_signals: bool = True,
    precomputed: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify every clip in a rendered project directory and write `quality-report.json`."""
    clips_file = project_dir / "clips.json"
    data = read_json(clips_file, {}) or {}
    clips_meta = data.get("clips") if isinstance(data, dict) else None
    if not isinstance(clips_meta, list):
        report = {
            "type": "project",
            "valid": False,
            "passed": False,
            "folder": str(project_dir),
            "error": "missing or invalid clips.json",
            "clips": [],
        }
        return report

    reports: list[dict[str, Any]] = []
    cached = precomputed or {}
    for c in clips_meta:
        cid = str(c.get("id") or "")
        fname = str(c.get("file") or "")
        if cid and cid in cached:
            reports.append(cached[cid])
            continue
        rep = verify_clip(
            project_dir / fname,
            clip_meta=c,
            project_dir=project_dir,
            cfg=cfg,
            check_signals=check_signals,
        )
        reports.append(rep)

    # Source non-destructive integrity verification
    source_ok = True
    src_info = data.get("source") if isinstance(data, dict) else None
    if isinstance(src_info, dict) and src_info.get("is_local") and src_info.get("local_path"):
        lp = Path(str(src_info["local_path"]))
        if lp.is_file() and src_info.get("fingerprint"):
            from .media import source_fingerprint
            source_ok = source_fingerprint(lp) == src_info["fingerprint"]

    all_passed = bool(reports) and all(r["passed"] for r in reports) and source_ok
    avg_score = round(sum(r["score"] for r in reports) / len(reports), 1) if reports else 0.0
    full_report = {
        "type": "project",
        "valid": all_passed,
        "passed": all_passed,
        "average_score": avg_score,
        "source_unmodified": source_ok,
        "folder": str(project_dir),
        "clips": reports,
    }
    write_json(project_dir / "quality-report.json", full_report)
    return full_report
