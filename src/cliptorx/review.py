"""Agent-powered visual QA review bundles, bounded auto-fixes, and publish-ready project summaries."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw

from . import creator, produce, qa, security
from .common import Problem, clock, probe, read_json, run, write_json

REVIEW_FIXES = (
    "move_captions_up",
    "smaller_captions",
    "shrink_watermark",
    "preserve_hud",
    "reduce_zooms",
    "professional_style",
    "duo_speakers",
    "preserve_slides",
    "remove_bgm",
    "generate_clean",
    "extend_end",
    "bgm_db_adjust",
)

_SENSITIVE_CFG_KEYS = ("openai_api_key", "api_key", "token", "cookies")


def _grab_frame(clip: Path, at_sec: float, dest: Path, scale_w: int = 420) -> Path | None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        run([
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-ss", f"{max(0.05, at_sec):.2f}", "-i", str(clip),
            "-frames:v", "1", "-vf", f"scale={scale_w}:-2", str(dest),
        ])
        return dest if dest.is_file() else None
    except Problem:
        return None


def _build_frames_grid(clip: Path, length: float, dest: Path) -> Path | None:
    ratios = (0.10, 0.35, 0.65, 0.90)
    tiles: list[Image.Image] = []
    for i, r in enumerate(ratios):
        ts = max(0.05, min(max(0.1, length - 0.1), length * r))
        tmp = dest.with_name(f"_tile_{i}.jpg")
        got = _grab_frame(clip, ts, tmp, scale_w=320)
        if got:
            with Image.open(got) as im:
                rgb = im.convert("RGB")
                draw = ImageDraw.Draw(rgb)
                label = f"{int(ts // 60):02d}:{ts % 60:05.2f}"
                draw.rectangle((8, 8, 96, 30), fill=(15, 18, 26))
                draw.text((14, 12), label, fill=(255, 220, 60))
                tiles.append(rgb)
            tmp.unlink(missing_ok=True)
    if not tiles:
        return None
    tw, th = tiles[0].width, tiles[0].height
    cols = 2
    rows = (len(tiles) + 1) // 2
    pad = 8
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (18, 20, 26))
    for idx, tile in enumerate(tiles):
        r, c = divmod(idx, cols)
        sheet.paste(tile, (pad + c * (tw + pad), pad + r * (th + pad)))
    sheet.save(dest, quality=88)
    return dest


def _build_caption_preview(clip: Path, words: list[dict], length: float, dest: Path) -> Path | None:
    if words:
        mid_word = words[len(words) // 2]
        ts = max(0.08, min(max(0.1, length - 0.1), float(mid_word.get("s", length * 0.5)) + 0.08))
    else:
        ts = max(0.1, length * 0.5)
    tmp = dest.with_name("_cap_raw.jpg")
    got = _grab_frame(clip, ts, tmp, scale_w=540)
    if not got:
        return None
    with Image.open(got) as im:
        rgb = im.convert("RGB")
        # Crop lower 55% where burned-in captions reside, preserving context
        crop_y = int(rgb.height * 0.42)
        cropped = rgb.crop((0, crop_y, rgb.width, rgb.height))
        cropped.save(dest, quality=90)
    tmp.unlink(missing_ok=True)
    return dest


def _build_framing_preview(clip: Path, length: float, look: str, seam_hint: int | None, dest: Path) -> Path | None:
    tmp = dest.with_name("_frame_raw.jpg")
    got = _grab_frame(clip, max(0.1, length * 0.5), tmp, scale_w=540)
    if not got:
        return None
    with Image.open(got) as im:
        rgb = im.convert("RGB")
        draw = ImageDraw.Draw(rgb)
        W, H = rgb.width, rgb.height
        # Subtle rule-of-thirds and safe-zone inspection box (review preview only)
        for frac in (0.333, 0.666):
            draw.line([(int(W * frac), 0), (int(W * frac), H)], fill=(90, 220, 255), width=1)
            draw.line([(0, int(H * frac)), (W, int(H * frac))], fill=(90, 220, 255), width=1)
        draw.rectangle((int(W * 0.04), int(H * 0.04), int(W * 0.96), int(H * 0.87)), outline=(255, 212, 0), width=2)
        if seam_hint:
            draw.line([(0, H // 2), (W, H // 2)], fill=(255, 110, 90), width=1)
        draw.rectangle((10, 10, 200, 34), fill=(15, 18, 26))
        draw.text((16, 15), f"LAYOUT: {look}", fill=(255, 255, 255))
        rgb.save(dest, quality=90)
    tmp.unlink(missing_ok=True)
    return dest


def _build_watermark_preview(clip: Path, length: float, dest: Path) -> Path | None:
    ts = max(0.2, min(max(0.25, length - 0.35), min(1.5, length * 0.35)))
    got = _grab_frame(clip, ts, dest, scale_w=540)
    return got


def diagnose_review_packet(packet: dict[str, Any]) -> list[str]:
    """Deterministic & heuristic visual/audio QA fallback recommending bounded fixes."""
    fixes: list[str] = []
    qa_data = packet.get("qa") or {}
    metrics = qa_data.get("metrics") or {}
    edl = packet.get("edl") or {}
    meta = packet.get("clip_meta") or {}

    lufs = metrics.get("integrated_lufs")
    peak = metrics.get("peak_dbfs")
    if (peak is not None and float(peak) >= -0.2) or (lufs is not None and float(lufs) > -10.5):
        fixes.append("bgm_db_adjust")

    if int(metrics.get("caption_overlaps") or 0) > 0 or int(metrics.get("ass_overlaps") or 0) > 0:
        fixes.append("move_captions_up")

    decisions = edl.get("decisions") or []
    zoom_count = sum(
        len((d.get("params") or {}).get("timestamps") or [])
        for d in decisions
        if d.get("action") == "punch_zoom"
    )
    if zoom_count > 4:
        fixes.append("reduce_zooms")

    if str(meta.get("look") or "") == "crop" and str(meta.get("type") or "") in ("gaming", "gameplay", "action"):
        fixes.append("preserve_hud")

    # Preserve deterministic order, deduplicated
    seen: list[str] = []
    for f in fixes:
        if f not in seen:
            seen.append(f)
    return seen


def generate_clip_review(
    project_dir: Path,
    clip_meta: dict[str, Any],
    cfg: dict[str, Any] | None = None,
    qa_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate visual preview sheets, transcript, EDL, and diagnostic summary for a clip."""
    cid = str(clip_meta.get("id") or Path(str(clip_meta.get("file") or "")).stem)
    mp4 = project_dir / str(clip_meta.get("file") or f"{cid}.mp4")
    if not mp4.is_file():
        raise Problem(f"rendered clip missing for review: {mp4}")

    rev_dir = project_dir / "review" / cid
    rev_dir.mkdir(parents=True, exist_ok=True)

    studio_dir = project_dir / ".studio" / cid
    cap_data = read_json(studio_dir / "captions.json", {}) or {}
    words = cap_data.get("words") or []
    cap_meta = cap_data.get("meta") or {}
    edl = read_json(studio_dir / "edl.json") or (
        read_json(project_dir / str(clip_meta.get("edl") or "")) if clip_meta.get("edl") else {}
    )
    lc_rev = read_json(studio_dir / "low_confidence_review.json", {}) or {}
    rev_state = read_json(studio_dir / "review_state.json", {"attempts": 0, "history": []}) or {"attempts": 0, "history": []}

    info = probe(mp4)
    length = float(info.get("duration") or clip_meta.get("seconds") or 1.0)
    look = str(clip_meta.get("look") or cap_meta.get("look") or "unknown")

    qrep = qa_report or qa.verify_clip(mp4, clip_meta=clip_meta, project_dir=project_dir, cfg=cfg, check_signals=True)

    grid_p = _build_frames_grid(mp4, length, rev_dir / "frames_grid.jpg")
    cap_p = _build_caption_preview(mp4, words, length, rev_dir / "caption_preview.jpg")
    frame_p = _build_framing_preview(mp4, length, look, None, rev_dir / "framing_preview.jpg")
    wm_p = _build_watermark_preview(mp4, length, rev_dir / "watermark_preview.jpg")

    transcript_text = " ".join(str(w.get("w", "")) for w in words).strip()
    packet: dict[str, Any] = {
        "clip_id": cid,
        "file": mp4.name,
        "look": look,
        "duration": round(length, 2),
        "resolution": f"{info.get('width', 0)}x{info.get('height', 0)}",
        "source_timestamps": {"start": clip_meta.get("start"), "end": clip_meta.get("end")},
        "transcript": transcript_text,
        "word_count": len(words),
        "low_confidence_words": lc_rev.get("low_confidence_count", 0),
        "audio_summary": {
            "has_audio": info.get("has_audio", False),
            "integrated_lufs": (qrep.get("metrics") or {}).get("integrated_lufs"),
            "peak_dbfs": (qrep.get("metrics") or {}).get("peak_dbfs"),
            "long_silences": (qrep.get("metrics") or {}).get("long_silences"),
        },
        "clip_meta": clip_meta,
        "edl": edl,
        "qa": qrep,
        "attempts": int(rev_state.get("attempts", 0)),
        "max_attempts": 2,
        "preview_images": {
            "frames_grid": f"review/{cid}/{grid_p.name}" if grid_p else None,
            "caption_preview": f"review/{cid}/{cap_p.name}" if cap_p else None,
            "framing_preview": f"review/{cid}/{frame_p.name}" if frame_p else None,
            "watermark_preview": f"review/{cid}/{wm_p.name}" if wm_p else None,
        },
    }
    packet["recommended_fixes"] = diagnose_review_packet(packet)
    write_json(rev_dir / "review.json", packet)
    return packet


def apply_review_adjustments(
    project_dir: Path,
    clip_id: str,
    adjustments: list[str],
    base_cfg: dict[str, Any],
    max_attempts: int = 2,
) -> dict[str, Any]:
    """Apply targeted bounded review fixes cleanly without risking infinite re-render loops."""
    if not adjustments:
        return {"ok": True, "clip_id": clip_id, "applied": [], "skipped": "no adjustments requested"}

    bad = [a for a in adjustments if a not in REVIEW_FIXES]
    if bad:
        raise Problem(f"unknown review fix(es): {', '.join(bad)}. Supported: {', '.join(REVIEW_FIXES)}")

    studio_dir = project_dir / ".studio" / clip_id
    if not studio_dir.is_dir():
        raise Problem(f"clip '{clip_id}' has no cached .studio state in {project_dir}")

    state_file = studio_dir / "review_state.json"
    state = read_json(state_file, {"attempts": 0, "history": []}) or {"attempts": 0, "history": []}
    attempts = int(state.get("attempts", 0))
    if attempts >= max_attempts:
        return {
            "ok": False,
            "limit_reached": True,
            "clip_id": clip_id,
            "attempts": attempts,
            "max_attempts": max_attempts,
            "message": f"Stopped auto-correction on '{clip_id}' after {attempts}/{max_attempts} bounded attempt(s).",
        }

    cap_data = read_json(studio_dir / "captions.json", {}) or {}
    meta = dict(cap_data.get("meta") or {})
    overrides: dict[str, Any] = {}

    for fix in adjustments:
        if fix == "move_captions_up":
            cur_y = float(meta.get("cap_y") or base_cfg.get("cap_y") or 0.70)
            overrides["cap_y"] = round(max(0.45, cur_y - 0.08), 2)
        elif fix == "smaller_captions":
            cur_sz = int(meta.get("cap_size") or base_cfg.get("cap_size") or 82)
            overrides["cap_size"] = max(44, int(round(cur_sz * 0.82)))
        elif fix == "shrink_watermark":
            cur_s = float(meta.get("watermark_scale") or base_cfg.get("watermark_scale") or 1.0)
            overrides["watermark_scale"] = round(max(0.55, cur_s * 0.78), 2)
        elif fix == "preserve_hud":
            overrides["layout"] = "pip"
            overrides["preserve_hud"] = True
        elif fix == "reduce_zooms":
            overrides["punch_zoom"] = False
            overrides["max_zooms"] = 0
        elif fix == "professional_style":
            overrides["editing_style"] = "minimal"
            overrides["cap_preset"] = "pill"
            overrides["punch_zoom"] = False
            overrides["max_zooms"] = 0
        elif fix == "duo_speakers":
            overrides["layout"] = "duo"
        elif fix == "preserve_slides":
            overrides["layout"] = "blur"
            overrides["preserve_full_frame"] = True
        elif fix == "remove_bgm":
            overrides["bgm"] = ""
        elif fix == "generate_clean":
            overrides["export_clean"] = True
        elif fix == "extend_end":
            cur_len = float(meta.get("length") or 0.0)
            if cur_len > 0:
                overrides["length"] = round(cur_len + 3.0, 2)
        elif fix == "bgm_db_adjust":
            cur_db = float(meta.get("bgm_db") or base_cfg.get("bgm_db") or -24.0)
            overrides["bgm_db"] = max(-36.0, cur_db - 4.0)
            overrides["loudness"] = -14.0

    rerender_res = produce.rerender_clip(project_dir, clip_id, overrides, base_cfg)

    attempts += 1
    history = list(state.get("history") or [])
    history.append({"attempt": attempts, "adjustments": list(adjustments), "overrides": overrides})
    write_json(state_file, {"attempts": attempts, "history": history})

    clips_data = read_json(project_dir / "clips.json", {}) or {}
    clip_meta = next((c for c in clips_data.get("clips") or [] if c.get("id") == clip_id), None) or {
        "id": clip_id,
        "file": rerender_res["file"],
        "look": rerender_res["look"],
    }
    qrep = qa.verify_clip(
        project_dir / rerender_res["file"],
        clip_meta=clip_meta,
        project_dir=project_dir,
        cfg=base_cfg,
        check_signals=True,
    )
    clip_meta["technical_qa_score"] = qrep["score"]
    clip_meta["qa"] = {"passed": qrep["passed"], "score": qrep["score"]}
    if isinstance(clips_data, dict):
        write_json(project_dir / "clips.json", clips_data)

    packet = generate_clip_review(project_dir, clip_meta, cfg=base_cfg, qa_report=qrep)
    populate_publish_folder(project_dir, clips_data.get("clips") or [clip_meta], qa_report=None)
    qa_rep = qa.verify_project(project_dir, cfg=base_cfg, check_signals=True)
    cov = (clips_data.get("source") or {}).get("covered") or clips_data.get("covered") or [0.0, 0.0]
    write_project_summary(
        project_dir,
        clips_data.get("source") or {"name": project_dir.name, "url": ""},
        clips_data.get("clips") or [clip_meta],
        qa_report=qa_rep,
        cfg=base_cfg,
        lo=float(cov[0] or 0.0) if len(cov) == 2 else 0.0,
        hi=float(cov[1] or 0.0) if len(cov) == 2 else 0.0,
    )
    return {
        "ok": True,
        "limit_reached": False,
        "clip_id": clip_id,
        "attempt": attempts,
        "max_attempts": max_attempts,
        "applied": list(adjustments),
        "overrides": overrides,
        "qa": qrep,
        "review_json": f"review/{clip_id}/review.json",
        "review": packet,
    }


def _pub_folder_name(rec: dict[str, Any]) -> str:
    cid = str(rec.get("id") or Path(str(rec.get("file") or "")).stem or "clip")
    short = cid[:28].rstrip("-_")
    return short or "clip"


def _safe_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt" and len(str(dst.resolve())) >= 240:
        s_abs = "\\\\?\\" + str(src.resolve())
        d_abs = "\\\\?\\" + str(dst.resolve())
        with open(s_abs, "rb") as rf, open(d_abs, "wb") as wf:
            shutil.copyfileobj(rf, wf)
        return
    shutil.copy2(src, dst)


def populate_publish_folder(
    project_dir: Path,
    clips_meta: list[dict[str, Any]],
    qa_report: dict[str, Any] | None = None,
) -> Path:
    """Create a clean user-facing `publish/<clip_id>/` tree holding deliverables without cache clutter."""
    pub_root = project_dir / "publish"
    pub_root.mkdir(parents=True, exist_ok=True)
    qa_by_id = {c["id"]: c for c in (qa_report or {}).get("clips", []) if "id" in c}
    seen_titles: set[str] = set()

    for idx_rec, rec in enumerate(clips_meta, 1):
        cid = str(rec.get("id") or Path(str(rec.get("file") or "")).stem)
        pub_name = _pub_folder_name(rec)
        cdir = pub_root / pub_name
        cdir.mkdir(parents=True, exist_ok=True)

        mp4 = project_dir / str(rec.get("file") or f"{cid}.mp4")
        if mp4.is_file():
            _safe_copy(mp4, cdir / "final.mp4")

        if rec.get("clean_file"):
            clean_p = project_dir / str(rec["clean_file"])
            if clean_p.is_file():
                _safe_copy(clean_p, cdir / "clean.mp4")

        if rec.get("thumbnail"):
            thumb_p = project_dir / str(rec["thumbnail"])
            if thumb_p.is_file():
                _safe_copy(thumb_p, cdir / "thumbnail.jpg")

        for ext in (".srt", ".vtt"):
            sub_p = mp4.with_suffix(ext)
            if sub_p.is_file():
                _safe_copy(sub_p, cdir / f"captions{ext}")

        plat_copied: list[str] = []
        for plat_rel in rec.get("platform_exports") or []:
            pp = project_dir / str(plat_rel)
            if pp.is_file():
                plat_name = pp.parent.name
                dst_plat = cdir / "platforms" / f"{plat_name}{pp.suffix}"
                _safe_copy(pp, dst_plat)
                plat_copied.append(f"platforms/{plat_name}{pp.suffix}")

        pkg_p = project_dir / str(rec.get("package") or f"packages/{cid}.json")
        pkg_data = read_json(pkg_p, {}) if pkg_p.is_file() else {}
        if not isinstance(pkg_data, dict):
            pkg_data = {}
        clip_qa = qa_by_id.get(cid) or rec.get("qa") or {}
        raw_title = str(rec.get("title") or pkg_data.get("title") or cid).strip()
        norm_title = raw_title.lower()
        if norm_title in seen_titles:
            ts_tag = clock(float(rec.get("start") or 0.0))
            raw_title = f"{raw_title} ({ts_tag})" if ts_tag not in raw_title else f"{raw_title} #{idx_rec}"
            rec["title"] = raw_title
            norm_title = raw_title.lower()
        seen_titles.add(norm_title)
        pkg_out = {
            **pkg_data,
            "clip_id": cid,
            "title": raw_title,
            "description": pkg_data.get("description") or rec.get("caption") or "",
            "social_caption": pkg_data.get("social_caption") or rec.get("caption") or "",
            "youtube_description": pkg_data.get("youtube_description") or rec.get("youtube_description") or "",
            "instagram_caption": pkg_data.get("instagram_caption") or rec.get("instagram_caption") or "",
            "tiktok_caption": pkg_data.get("tiktok_caption") or rec.get("tiktok_caption") or "",
            "hashtags": rec.get("hashtags") or pkg_data.get("hashtags") or [],
            "keywords": pkg_data.get("keywords") or rec.get("keywords") or [],
            "platform_exports": plat_copied,
            "source_timestamps": {"start": rec.get("start"), "end": rec.get("end")},
            "duration_seconds": rec.get("seconds"),
            "resolution": pkg_data.get("resolution") or rec.get("resolution"),
            "aspect": pkg_data.get("aspect") or rec.get("aspect"),
            "layout": rec.get("look"),
            "framing_reason": rec.get("framing_reason") or pkg_data.get("framing_reason"),
            "caption_language": rec.get("language") or pkg_data.get("caption_language"),
            "caption_style": rec.get("cap_preset") or pkg_data.get("caption_style"),
            "editorial_score": rec.get("editorial_score") or rec.get("score"),
            "quality_notes": rec.get("quality_notes") or pkg_data.get("quality_notes") or [],
            "technical_qa": clip_qa,
        }
        write_json(cdir / "metadata.json", pkg_out)

        caption_lines = [
            str(pkg_out.get("title") or ""),
            "",
            str(pkg_out.get("social_caption") or rec.get("caption") or pkg_out.get("description") or ""),
            "",
            " ".join(str(t) for t in (pkg_out.get("hashtags") or [])),
        ]
        if pkg_out.get("youtube_description"):
            caption_lines += ["", "--- YouTube Shorts Description ---", str(pkg_out["youtube_description"])]
        if pkg_out.get("keywords"):
            caption_lines += ["", "Keywords: " + ", ".join(str(k) for k in pkg_out["keywords"])]
        (cdir / "caption.txt").write_text("\n".join(caption_lines).strip() + "\n", encoding="utf-8")

    return pub_root


def write_project_summary(
    project_dir: Path,
    video: dict[str, Any],
    clips_meta: list[dict[str, Any]],
    qa_report: dict[str, Any] | None = None,
    cfg: dict[str, Any] | None = None,
    timing_summary: str = "",
    shortfall_notice: str | None = None,
    lo: float = 0.0,
    hi: float = 0.0,
) -> Path:
    """Write `job_resolved.yaml` and a readable `PROJECT_SUMMARY.md` showing Ready vs Needs Review clips."""
    if cfg:
        clean_cfg = {
            k: v
            for k, v in cfg.items()
            if not str(k).startswith("_") and not any(s in str(k).lower() for s in _SENSITIVE_CFG_KEYS)
        }
        (project_dir / "job_resolved.yaml").write_text(
            yaml.safe_dump(clean_cfg, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    clips_json = read_json(project_dir / "clips.json", {}) or {}
    if not isinstance(clips_json, dict):
        clips_json = {}
    src_meta = dict(video or {})
    cov = src_meta.get("covered") or clips_json.get("covered")
    src_dur = float(src_meta.get("duration") or clips_json.get("duration") or 0.0)
    if (lo <= 0.0 and hi <= 0.0):
        if isinstance(cov, (list, tuple)) and len(cov) == 2 and float(cov[1] or 0.0) > float(cov[0] or 0.0):
            lo, hi = float(cov[0] or 0.0), float(cov[1] or 0.0)
        elif src_meta.get("lo") is not None and float(src_meta.get("hi") or 0.0) > float(src_meta.get("lo") or 0.0):
            lo, hi = float(src_meta["lo"]), float(src_meta["hi"])
        elif src_dur > 0.0:
            lo, hi = 0.0, src_dur
        elif src_meta.get("local_path") and Path(str(src_meta["local_path"])).is_file():
            try:
                p_dur = float(probe(Path(str(src_meta["local_path"]))).get("duration") or 0.0)
                if p_dur > 0.0:
                    lo, hi = 0.0, p_dur
                    src_dur = p_dur
            except Problem:
                pass
        elif clips_meta:
            max_end = max(float(c.get("end") or 0.0) for c in clips_meta)
            if max_end > 0.0:
                lo, hi = 0.0, max_end

    qa_by_id = {c["id"]: c for c in (qa_report or {}).get("clips", []) if "id" in c}
    ready_clips: list[str] = []
    review_clips: list[str] = []

    range_note = f"{clock(lo)} -> {clock(hi)}"
    if src_dur > 0.0 and (lo > 0.1 or abs(src_dur - hi) > 0.5):
        range_note += f" of {clock(src_dur)}"

    lines = [
        f"# Cliptorx Project Summary — {src_meta.get('title') or src_meta.get('name') or project_dir.name}",
        "",
        f"- **Output folder:** `{project_dir}`",
        f"- **Publish-ready folder:** `{project_dir / 'publish'}`",
        f"- **Posting guide:** `{project_dir / 'POSTING.md'}`",
        f"- **Source:** `{src_meta.get('url') or src_meta.get('local_path') or ''}` ({range_note})",
    ]
    if timing_summary:
        lines.append(f"- **Run stats:** {timing_summary}")
    if shortfall_notice:
        lines.append(f"- **Selection note:** {shortfall_notice}")
    lines += [
        "",
        "## Clip Status",
        "",
        "| Clip | Status | Look | Source Range | Edited | Editorial | Tech QA | Publish Folder |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]

    for rec in clips_meta:
        cid = str(rec.get("id") or Path(str(rec.get("file") or "")).stem)
        pub_name = _pub_folder_name(rec)
        q = qa_by_id.get(cid) or rec.get("qa") or {}
        passed = bool(q.get("passed", True))
        status = "READY" if passed else "NEEDS REVIEW"
        if passed:
            ready_clips.append(cid)
        else:
            review_clips.append(cid)
        tqa = q.get("score") if q.get("score") is not None else rec.get("technical_qa_score", "-")
        src_range = (
            f"{clock(float(rec['start']))} -> {clock(float(rec['end']))}"
            if rec.get("start") is not None and rec.get("end") is not None
            else "-"
        )
        lines.append(
            f"| `{cid}` | **{status}** | `{rec.get('look', '-')}` | {src_range} | {rec.get('seconds', 0):.1f}s | "
            f"{rec.get('editorial_score') or rec.get('score', '-')} | {tqa} | `publish/{pub_name}/` |"
        )

    lines += ["", "## Deliverables per Clip", ""]
    for rec in clips_meta:
        cid = str(rec.get("id") or Path(str(rec.get("file") or "")).stem)
        pub_name = _pub_folder_name(rec)
        src_span = (
            f" (source `{clock(float(rec['start']))} -> {clock(float(rec['end']))}`, edited `{rec.get('seconds', 0):.1f}s`)"
            if rec.get("start") is not None and rec.get("end") is not None
            else ""
        )
        lines += [
            f"### {cid} — {rec.get('title') or cid}{src_span}",
            f"- Final video: `publish/{pub_name}/final.mp4`",
            f"- Metadata & hashtags: `publish/{pub_name}/metadata.json` (`publish/{pub_name}/caption.txt`)",
            f"- Visual review sheet: `review/{cid}/frames_grid.jpg` (`review/{cid}/review.json`)",
        ]
        if rec.get("thumbnail"):
            lines.append(f"- Thumbnail: `publish/{pub_name}/thumbnail.jpg`")
        if rec.get("clean_file"):
            lines.append(f"- Clean video (no overlays): `publish/{pub_name}/clean.mp4`")
        if rec.get("platform_exports"):
            plats = ", ".join(f"`publish/{pub_name}/platforms/{Path(p).parent.name}.mp4`" for p in rec["platform_exports"])
            lines.append(f"- Platform exports: {plats}")
        lines.append("")

    if review_clips:
        lines += [
            "## Review Needed",
            "",
            f"Run `cliptorx review \"{project_dir}\" --auto-fix` or specify `--fix move_captions_up,shrink_watermark` for: {', '.join(review_clips)}.",
            "",
        ]
    else:
        lines += [
            "## Summary",
            "",
            f"All {len(ready_clips)} clip(s) passed automated QA checks and are ready in `publish/`.",
            "",
        ]

    summary_path = project_dir / "PROJECT_SUMMARY.md"
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    return summary_path


def parse_refinement_instruction(
    prompt: str,
    cur_meta: dict[str, Any] | None = None,
    base_cfg: dict[str, Any] | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Compile natural-language post-render refinement instructions into `rerender_clip` & prune actions."""
    text = str(prompt or "").strip()
    low = text.lower()
    meta = cur_meta or {}
    cfg = base_cfg or {}
    overrides: dict[str, Any] = {}
    notes: list[str] = []
    extend_delta = 0.0
    prune_weak = False
    prune_min_score: int | None = None

    if re.search(r"\b(?:captions?|subtitles?|text)\b[^.\n]{0,28}\b(?:smaller|tinier|reduce|shrink|smaller size)\b|\bsmaller\s+(?:captions?|subtitles?)\b", low):
        cur_sz = int(meta.get("cap_size") or cfg.get("cap_size") or 82)
        overrides["cap_size"] = max(44, int(round(cur_sz * 0.82)))
        notes.append(f"Reduced cap_size to {overrides['cap_size']}")
    elif re.search(r"\b(?:captions?|subtitles?|text)\b[^.\n]{0,28}\b(?:bigger|larger|increase)\b|\b(?:bigger|larger)\s+(?:captions?|subtitles?)\b", low):
        cur_sz = int(meta.get("cap_size") or cfg.get("cap_size") or 82)
        overrides["cap_size"] = min(120, int(round(cur_sz * 1.18)))
        notes.append(f"Increased cap_size to {overrides['cap_size']}")

    if re.search(r"\b(?:remove|disable|no|without|stop|drop)\b[^.\n]{0,28}\bzooms?\b", low):
        overrides["punch_zoom"] = False
        overrides["max_zooms"] = 0
        notes.append("Disabled punch zoom effects")

    if any(k in low for k in ("more professional", "make the editing professional", "less flashy", "calm editing", "cleaner edit")):
        overrides["editing_style"] = "minimal"
        overrides["cap_preset"] = "pill"
        overrides["punch_zoom"] = False
        overrides["max_zooms"] = 0
        notes.append("Switched to restrained professional look (editing_style='minimal', cap_preset='pill', zero zoom bursts)")

    if any(k in low for k in ("both speakers", "keep both", "side by side", "two speakers visible")):
        overrides["layout"] = "duo"
        notes.append("Switched layout to 'duo' to keep both speakers visible")
    elif any(k in low for k in ("slides", "presentation", "diagrams", "entire body", "full body", "keep hands", "without cropping")):
        overrides["layout"] = "blur"
        overrides["preserve_full_frame"] = True
        notes.append("Switched layout to 'blur' with preserve_full_frame=True")

    if re.search(r"\b(?:remove|drop|disable|no|without|strip|mute)\b[^.\n]{0,28}\b(?:background\s+music|bgm|music)\b", low):
        overrides["bgm"] = ""
        notes.append("Removed background music track")

    for raw_pos, norm_pos in (
        ("top-left", "top-left"), ("top left", "top-left"),
        ("top-right", "top-right"), ("top right", "top-right"),
        ("bottom-left", "bottom-left"), ("bottom left", "bottom-left"),
        ("bottom-right", "bottom-right"), ("bottom right", "bottom-right"),
    ):
        if raw_pos in low and any(k in low for k in ("watermark", "position", "handle", "logo", "move")):
            overrides["watermark_pos"] = norm_pos
            notes.append(f"Moved watermark_pos to '{norm_pos}'")
            break

    if re.search(r"(?:watermark|logo)[^.\n]{0,20}\b(?:smaller|shrink|subtle)\b|\bsmaller\s+watermark\b", low):
        cur_s = float(meta.get("watermark_scale") or cfg.get("watermark_scale") or 1.0)
        overrides["watermark_scale"] = round(max(0.55, cur_s * 0.78), 2)
        notes.append(f"Scaled watermark to {overrides['watermark_scale']}")

    new_handles: dict[str, str] = {}
    for plat in ("youtube", "instagram", "tiktok", "twitch", "kick"):
        m_h = re.search(rf"{plat}[^@\n]{{0,24}}(@[A-Za-z0-9_.-]+)", text, re.I)
        if m_h:
            new_handles[plat] = m_h.group(1)
    if not new_handles and any(k in low for k in ("handles", "youtube", "instagram")) and any(k in low for k in ("add", "include", "show", "use")):
        dd = data_dir or (Path(cfg["_data_dir"]) if cfg.get("_data_dir") else None)
        prof = creator.load_profile(data_dir=dd)
        if prof and prof.social_handles:
            for plat in ("youtube", "instagram", "tiktok", "twitch", "kick"):
                if plat in prof.social_handles and (plat in low or "handle" in low):
                    new_handles[plat] = prof.social_handles[plat]
    if new_handles:
        merged_sh = dict(meta.get("social_handles") or cfg.get("social_handles") or {})
        merged_sh.update(new_handles)
        overrides["social_handles"] = merged_sh
        notes.append(f"Added social handles: {', '.join(f'{k}={v}' for k, v in merged_sh.items())}")

    if any(k in low for k in ("clean version", "without captions", "without caption", "no-caption version")):
        overrides["export_clean"] = True
        notes.append("Enabled clean.mp4 export without burned-in captions/overlays")

    if any(k in low for k in ("extend", "complete explanation", "finish the sentence", "longer ending", "preserve the punchline")):
        m_sec = re.search(r"\bby\s+(\d+(?:\.\d+)?)\s*(?:s|sec|seconds)\b", low)
        extend_delta = min(8.0, max(1.0, float(m_sec.group(1)))) if m_sec else 4.0
        notes.append(f"Extending clip duration by up to +{extend_delta:.1f}s")

    if any(
        k in low
        for k in (
            "not interesting enough",
            "remove weak",
            "drop weak",
            "remove clips below",
            "remove low",
            "remove boring",
        )
    ):
        prune_weak = True
        m_sc = re.search(r"\b(?:below|under|<)\s*(\d{1,2})\b", low)
        prune_min_score = int(m_sc.group(1)) if m_sc else None
        notes.append(
            f"Pruning clips below score {prune_min_score}"
            if prune_min_score is not None
            else "Pruning weak or lowest-scoring clip(s)"
        )

    return {
        "overrides": overrides,
        "extend_delta": extend_delta,
        "prune_weak": prune_weak,
        "prune_min_score": prune_min_score,
        "notes": notes,
    }


def prune_clips(
    project_dir: Path,
    min_score: int | None = None,
    drop_weakest: bool = False,
    clip_ids: list[str] | None = None,
    base_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Remove weak or unwanted clips cleanly from `clips.json`, `publish/`, and `PROJECT_SUMMARY.md`."""
    cj_path = project_dir / "clips.json"
    clips_json = read_json(cj_path)
    if not isinstance(clips_json, dict) or not isinstance(clips_json.get("clips"), list):
        raise Problem(f"missing or invalid clips.json in {project_dir}")

    clips = list(clips_json["clips"])
    if not clips:
        return {"ok": True, "removed": [], "kept": []}

    explicit_drop = {str(x).strip() for x in (clip_ids or []) if str(x).strip()}
    kept: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []

    if explicit_drop:
        for c in clips:
            cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
            (removed if cid in explicit_drop else kept).append(c)
    else:
        if min_score is not None:
            thresh = int(min_score)
            below = [c for c in clips if int(c.get("editorial_score") or c.get("score") or 0) < thresh]
            for c in clips:
                (removed if c in below else kept).append(c)
        else:
            below = [c for c in clips if int(c.get("editorial_score") or c.get("score") or 0) < 50]
            if below and len(below) < len(clips):
                for c in clips:
                    (removed if c in below else kept).append(c)
            elif drop_weakest and len(clips) > 1:
                weakest = min(clips, key=lambda c: int(c.get("editorial_score") or c.get("score") or 0))
                for c in clips:
                    (removed if c is weakest else kept).append(c)
            else:
                kept = clips

    pub_root = project_dir / "publish"
    removed_ids: list[str] = []
    for c in removed:
        cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
        removed_ids.append(cid)
        if pub_root.is_dir():
            pub_sub = security.safe_child(pub_root, _pub_folder_name(c))
            if pub_sub.is_dir():
                shutil.rmtree(pub_sub, ignore_errors=True)

    clips_json["clips"] = kept
    write_json(cj_path, clips_json)
    qa_rep = qa.verify_project(project_dir, cfg=base_cfg, check_signals=True) if kept else {"passed": True, "clips": []}
    populate_publish_folder(project_dir, kept, qa_report=qa_rep if kept else None)
    cov = (clips_json.get("source") or {}).get("covered") or clips_json.get("covered") or [0.0, 0.0]
    write_project_summary(
        project_dir,
        clips_json.get("source") or {"name": project_dir.name, "url": ""},
        kept,
        qa_report=qa_rep if kept else None,
        cfg=base_cfg,
        lo=float(cov[0] or 0.0) if len(cov) == 2 else 0.0,
        hi=float(cov[1] or 0.0) if len(cov) == 2 else 0.0,
    )
    return {
        "ok": True,
        "removed": removed_ids,
        "kept": [str(c.get("id") or "") for c in kept],
    }


def apply_refinement_instruction(
    project_dir: Path,
    prompt: str,
    clip_id: str | None = None,
    base_cfg: dict[str, Any] | None = None,
    data_dir: Path | None = None,
    extra_overrides: dict[str, Any] | None = None,
    extend_sec: float | None = None,
) -> dict[str, Any]:
    """Execute natural-language post-render edits or pruning without source modifications."""
    cj_path = project_dir / "clips.json"
    clips_json = read_json(cj_path)
    if not isinstance(clips_json, dict) or not isinstance(clips_json.get("clips"), list):
        raise Problem(f"missing or invalid clips.json in {project_dir}")

    cfg = dict(base_cfg or {})
    first_meta: dict[str, Any] = {}
    if clips_json["clips"]:
        first_cid = clip_id or str(clips_json["clips"][0].get("id") or "")
        cap_f = project_dir / ".studio" / first_cid / "captions.json"
        if cap_f.is_file():
            first_meta = (read_json(cap_f, {}) or {}).get("meta") or {}

    parsed = parse_refinement_instruction(prompt, cur_meta=first_meta, base_cfg=cfg, data_dir=data_dir)
    merged_overrides = dict(parsed["overrides"])
    if extra_overrides:
        merged_overrides.update(extra_overrides)
    effective_extend = float(extend_sec) if (extend_sec is not None and float(extend_sec) > 0.0) else float(parsed["extend_delta"] or 0.0)
    if extend_sec is not None and float(extend_sec) > 0.0 and float(extend_sec) != float(parsed["extend_delta"] or 0.0):
        parsed["notes"].append(f"Extended clip ending by +{float(extend_sec):.1f}s")

    pruned: dict[str, Any] | None = None
    if parsed["prune_weak"]:
        pruned = prune_clips(
            project_dir,
            min_score=parsed["prune_min_score"],
            drop_weakest=True,
            base_cfg=cfg,
        )
        clips_json = read_json(cj_path, {}) or clips_json

    updated: list[dict[str, Any]] = []
    # Only skip re-render when only non-rendering fast flags were provided without actual changes
    meaningful_ov = {k: v for k, v in merged_overrides.items() if k != "fast"}
    if meaningful_ov or effective_extend > 0.0:
        for c in clips_json.get("clips") or []:
            cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
            if clip_id and cid != clip_id:
                continue
            ov = dict(merged_overrides)
            if effective_extend > 0.0:
                cap_data = read_json(project_dir / ".studio" / cid / "captions.json", {}) or {}
                c_meta = cap_data.get("meta") or {}
                cur_len = float(c_meta.get("length") or c.get("seconds") or 0.0)
                if cur_len > 0:
                    ov["length"] = round(cur_len + effective_extend, 2)
            updated.append(produce.rerender_clip(project_dir, cid, ov, cfg))
        refreshed = read_json(cj_path, {}) or clips_json
        qa_rep = qa.verify_project(project_dir, cfg=cfg, check_signals=True)
        qa_by_id = {str(item.get("id") or ""): item for item in qa_rep.get("clips") or [] if isinstance(item, dict)}
        for u in updated:
            uid = str(u.get("id") or "")
            cm = next((c for c in refreshed.get("clips") or [] if str(c.get("id") or "") == uid), None)
            if cm is not None:
                q_item = qa_by_id.get(uid)
                if q_item:
                    cm["technical_qa_score"] = q_item.get("score")
                    cm["qa"] = {"passed": bool(q_item.get("passed")), "score": q_item.get("score")}
                generate_clip_review(project_dir, cm, cfg=cfg, qa_report=q_item)
        write_json(cj_path, refreshed)
        populate_publish_folder(project_dir, refreshed.get("clips") or [], qa_report=qa_rep)
        cov = (refreshed.get("source") or {}).get("covered") or refreshed.get("covered") or [0.0, 0.0]
        write_project_summary(
            project_dir,
            refreshed.get("source") or {"name": project_dir.name, "url": ""},
            refreshed.get("clips") or [],
            qa_report=qa_rep,
            cfg=cfg,
            lo=float(cov[0] or 0.0) if len(cov) == 2 else 0.0,
            hi=float(cov[1] or 0.0) if len(cov) == 2 else 0.0,
        )

    return {
        "ok": True,
        "notes": parsed["notes"],
        "pruned": pruned,
        "rerendered": [u["id"] for u in updated],
        "overrides": merged_overrides,
    }
