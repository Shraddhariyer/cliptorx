"""End-to-end stream/video processing pipeline."""

from __future__ import annotations

import datetime
import hashlib
from pathlib import Path

from . import common, creator, highlights, media, produce, profiles, qa, review, store, transcribe, vision
from .common import (
    CACHE_DIR,
    DATA_DIR,
    Problem,
    Stopwatch,
    clock,
    emit_event,
    human,
    parse_clock,
    probe,
    read_json,
    say,
    slug,
    tag,
    write_json,
)


def work_dir(source: str, cache_dir: Path | None = None) -> Path:
    key = hashlib.sha1(source.strip().encode()).hexdigest()[:10]
    tail = slug(source.split("://")[-1], 40)
    base_cache = Path(cache_dir) if cache_dir else CACHE_DIR
    path = base_cache / f"{tail}_{key}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def section_bounds(opts, total: float, work: Path) -> tuple[float, float]:
    lo, hi = 0.0, total
    section = getattr(opts, "section", None)
    new_only = getattr(opts, "new_only", False)
    if section:
        a, _, b = section.replace(" ", "").lstrip("*").partition("-")
        lo = parse_clock(a) if a else 0.0
        hi = min(parse_clock(b), total) if b else total
    elif new_only:
        done = (read_json(work / "progress.json") or {}).get("done_until", 0.0)
        lo = max(0.0, done - 60)
    if hi - lo < 15:
        raise Problem(f"nothing new to clip ({clock(lo)}-{clock(hi)} is under 15 seconds)")
    return lo, hi


def process(source: str, opts, cfg: dict) -> dict:
    watch = Stopwatch()
    is_local = media.is_local_source(source)
    args = [] if is_local else media.ytdlp_args(source, getattr(opts, "cookies", None))
    cfg_data_dir = Path(cfg["_data_dir"]) if cfg.get("_data_dir") else None
    runtime_data_dir = cfg_data_dir or (DATA_DIR if DATA_DIR != common.DATA_DIR else common.DATA_DIR)
    work = work_dir(source, cache_dir=runtime_data_dir / ".cache")

    sec_tag = str(getattr(opts, "section", None) or "")
    job_id = getattr(opts, "job_id", None) or hashlib.sha1(f"{source.strip()}|{sec_tag}".encode()).hexdigest()[:12]
    try:
        target_db_dir = cfg_data_dir or (DATA_DIR if str(DATA_DIR) != str(common.DATA_DIR) else common.DATA_DIR)
        db = store.JobStore(data_dir=target_db_dir)
    except PermissionError:
        db = store.JobStore(db_path=work / "cliptorx.db")
    try:
        db.create_job(
            source=source,
            mode=str(cfg.get("mode", "auto")),
            cfg=cfg,
            job_id=job_id,
        )

        def _check_cancel() -> None:
            if db.is_cancelled(job_id):
                db.update_status(job_id, "cancelled")
                raise Problem(f"job '{job_id}' cancelled")

        _check_cancel()
        with watch.lap("look up"):
            db.update_status(job_id, "running", stage="ingest")
            say("inspecting the source...", "step")
            meta = media.metadata(source, args, work)
        tag(meta["name"][:18])
        live = meta.get("live_status") == "is_live"
        if live:
            say("this stream is live: clipping what has been streamed so far", "warn")

        tx_strategy = str(getattr(opts, "tx_strategy", None) or cfg.get("tx_strategy") or "auto").lower()
        captions_opt = getattr(opts, "captions", None) or cfg.get("_captions_file")
        highlights_opt = getattr(opts, "highlights", None) or cfg.get("_highlights_input")
        snap_supplied = bool(getattr(opts, "snap_highlights", False))
        lang_pref = cfg.get("language")
        romanize_scan = bool(cfg.get("romanize")) or (str(lang_pref or "").lower() == "hinglish")

        topic = getattr(opts, "topic", None) or "this video"
        focus = getattr(opts, "focus", None)
        prompt_hint = transcribe.build_initial_prompt(
            topic=topic,
            creator=meta["name"],
            title=meta["title"],
            vocabulary=cfg.get("vocabulary"),
            language=cfg.get("language"),
        )

        # Inspect supplied or remote source captions before downloading full stream audio
        parsed_caps: dict | None = None
        cap_validation: dict | None = None
        cap_fallback_reason: str | None = None
        if captions_opt:
            parsed_caps = transcribe.parse_external_captions(
                captions_opt,
                language_hint=lang_pref,
                romanize=romanize_scan,
            )
        elif not meta.get("is_local") and not live and tx_strategy in ("auto", "captions_assist"):
            with watch.lap("captions"):
                say("finding available captions...", "step")
                try:
                    cap_path, cap_is_auto, cap_note = media.fetch_remote_captions(
                        source,
                        args,
                        work,
                        meta,
                        preferred_lang=lang_pref,
                    )
                except Exception as exc:  # noqa: BLE001 - never abort the job over optional captions
                    cap_path, cap_is_auto, cap_note = None, False, f"caption inspection failed ({str(exc)[:120]})"
            if cap_path:
                try:
                    parsed_caps = transcribe.parse_external_captions(
                        cap_path,
                        language_hint=lang_pref,
                        romanize=romanize_scan,
                        is_auto_hint=cap_is_auto,
                    )
                except Problem as exc:
                    cap_fallback_reason = str(exc)
            else:
                cap_fallback_reason = cap_note

        audio: Path | None = None
        total = float(meta.get("duration") or 0.0)
        if meta.get("is_local"):
            with watch.lap("audio"):
                audio = media.audio(source, args, work, live=live, meta=meta)
            total = probe(audio)["duration"] or total
        elif total <= 0.0:
            # Duration missing from remote metadata; fetch audio to probe exact length
            with watch.lap("audio"):
                audio = media.audio(source, args, work, live=live, meta=meta)
            total = probe(audio)["duration"] or total

        lo, hi = section_bounds(opts, total, work)
        if parsed_caps is not None:
            cap_validation = transcribe.validate_caption_track(parsed_caps, total, lo, hi)
            if not cap_validation["usable_for_discovery"]:
                if captions_opt:
                    raise Problem(f"supplied --captions failed validation: {cap_validation['reason']}")
                cap_fallback_reason = f"remote captions rejected ({cap_validation['reason']})"
                parsed_caps = None

        need_full_audio = (
            audio is None
            and not meta.get("is_local")
            and parsed_caps is None
            and highlights_opt is None
        )
        if need_full_audio:
            if cap_fallback_reason and tx_strategy in ("auto", "captions_assist"):
                say(f"falling back to audio-first Whisper scan ({cap_fallback_reason})", "info")
            with watch.lap("audio"):
                audio = media.audio(source, args, work, live=live, meta=meta)
            total = probe(audio)["duration"] or total
            lo, hi = section_bounds(opts, total, work)
        elif audio is None and not meta.get("is_local"):
            cached_aud = [
                p for p in work.glob("audio.*")
                if not p.name.endswith((".part", ".ytdl", ".json", ".tmp")) and ".part-" not in p.name
            ]
            if cached_aud:
                audio = cached_aud[0]

        db.save_checkpoint(job_id, "ingested", {"lo": lo, "hi": hi, "total": total, "fingerprint": meta.get("fingerprint")})
        say(
            f"{meta['title'][:70]}  ({human(total)}"
            + (f", clipping {clock(lo)}-{clock(hi)})" if (lo, hi) != (0.0, total) else ")"),
            "good",
        )

        _check_cancel()
        tx_strategy_used = "audio_whisper_scan"
        with watch.lap("transcribe"):
            emit_event("stage", stage="transcribe", source=source)
            db.update_status(job_id, "running", stage="transcribe", title=meta["title"])
            if parsed_caps is not None and cap_validation is not None:
                tx_strategy_used = "external_captions" if captions_opt else "captions_assist"
                kind_note = (
                    "auto-ASR; selected clips will be refined with local Whisper"
                    if cap_validation["is_auto"]
                    else "validated captions; selected clips refined with local Whisper"
                )
                say(
                    f"using {tx_strategy_used} for discovery ({cap_validation['word_count']} words, "
                    f"{cap_validation['wpm']:.0f} WPM — {kind_note})",
                    "good",
                )
                heard = transcribe.heard_from_captions(
                    parsed_caps,
                    total,
                    lo,
                    hi,
                    audio_path=audio,
                    audio_track=int(cfg.get("audio_track", 0) or 0),
                )
            elif highlights_opt is not None and not getattr(opts, "repick", False):
                tx_strategy_used = "supplied_highlights_direct"
                # Reuse any already-cached scan blocks without scanning the full video unnecessarily
                cached_words: list[dict] = []
                blk_dir = work / "blocks"
                if blk_dir.is_dir():
                    for bp in sorted(blk_dir.glob("*.json")):
                        bdoc = read_json(bp, {}) or {}
                        cached_words.extend(w for w in (bdoc.get("words") or []) if lo <= float(w.get("s", -1)) < hi)
                heard = transcribe.heard_from_captions(
                    {"words": cached_words, "language": lang_pref if (lang_pref and lang_pref != "auto") else "auto"},
                    total,
                    lo,
                    hi,
                    audio_path=audio,
                    audio_track=int(cfg.get("audio_track", 0) or 0),
                )
                if heard["language"] == "auto":
                    heard["language"] = None
            else:
                assert audio is not None

                def _on_block(done_n: int, total_n: int, blk_idx: int) -> None:
                    _check_cancel()
                    db.save_checkpoint(
                        job_id,
                        "transcribing",
                        {"completed_blocks": done_n, "total_blocks": total_n, "last_block": blk_idx},
                    )

                heard = transcribe.scan(
                    audio,
                    total,
                    lo,
                    hi,
                    work,
                    cfg,
                    live=live,
                    prompt_hint=prompt_hint,
                    on_block_done=_on_block,
                )
            spike_db = transcribe.spikes(heard["volume"])
            chat = transcribe.chat_speed(source, args, work, meta, cfg)
        db.save_checkpoint(
            job_id,
            "transcribed",
            {
                "language": heard["language"],
                "word_count": len(heard["words"]),
                "tx_strategy_used": tx_strategy_used,
                "fallback_reason": cap_fallback_reason,
            },
        )

        _check_cancel()
        with watch.lap("vision"):
            db.update_status(job_id, "running", stage="vision")
            say("analyzing the content...", "step")
            vis_src = meta["local_path"] if meta.get("is_local") else audio
            visual = vision.analyze_video_signals(vis_src, total, lo, hi, mode=str(cfg.get("mode", "auto")))
        spk_set = {w.get("spk") for w in (heard.get("words") or []) if w.get("spk")}
        profile = profiles.get_profile(
            cfg.get("mode", "auto"),
            title=meta["title"],
            topic=topic,
            words=heard["words"],
            duration=hi - lo,
            visual=visual,
            spike_db=spike_db,
            speakers_detected=len(spk_set),
        )
        cfg = profiles.apply_profile_defaults(cfg, profile, explicit_keys=set(getattr(opts, "explicit_keys", []) or []))
        emit_event("stage", stage="vision", mode=profile.name)
        db.save_checkpoint(job_id, "analyzed", {"profile": profile.name})

        video = {
            "title": meta["title"],
            "name": meta["name"],
            "url": source,
            "topic": topic,
            "focus": focus,
            "is_local": bool(meta.get("is_local")),
            "local_path": meta.get("local_path"),
            "fingerprint": meta.get("fingerprint"),
            "duration": round(float(total), 2),
            "covered": [round(float(lo), 2), round(float(hi), 2)],
            "lo": round(float(lo), 2),
            "hi": round(float(hi), 2),
        }
        _check_cancel()
        with watch.lap("pick"):
            emit_event("stage", stage="pick", source=source, mode=profile.name)
            db.update_status(job_id, "running", stage="pick")
            say("selecting the strongest moments...", "step")
            if highlights_opt is not None:
                raw_supplied = highlights.parse_highlights_spec(highlights_opt)
                picks = highlights.validate_supplied_picks(
                    raw_supplied,
                    total=total,
                    lo=lo,
                    hi=hi,
                    words=heard["words"],
                    spike_db=spike_db,
                    chat=chat,
                    cfg=cfg,
                    visual=visual,
                    snap_to_words=snap_supplied,
                )
                say(f"validated {len(picks)} supplied highlight selection(s)", "good")
            else:
                picks = highlights.pick(
                    heard,
                    spike_db,
                    chat,
                    lo,
                    hi,
                    work,
                    cfg,
                    video,
                    opts.brain_resolved,
                    getattr(opts, "model", None),
                    redo=getattr(opts, "repick", False),
                    visual=visual,
                )
        db.save_checkpoint(job_id, "picked", {"count": len(picks), "supplied": bool(highlights_opt is not None)})
        if picks:
            say(f"selected {len(picks)} highlight(s):", "good")
            for idx_p, p_item in enumerate(picks, 1):
                p_dur = max(0.0, float(p_item.get("end", 0)) - float(p_item.get("start", 0)))
                say(f"  {idx_p:02d}. {p_item.get('title') or p_item.get('type') or 'Highlight'} ({p_dur:.0f}s)", "info")

        day = datetime.date.today().isoformat()
        resume_dir = getattr(opts, "_resume_outdir", None)
        if resume_dir:
            outdir = Path(str(resume_dir))
        else:
            out_root = Path(opts.out).expanduser() if getattr(opts, "out", None) else runtime_data_dir
            outdir = (
                out_root
                / day
                / slug(topic, 30)
                / f"{slug(meta['name'], 24)}__{slug(meta['title'], 40)}"
            )
        db.update_status(job_id, "running", stage="render", project_dir=outdir)
        memory = read_json(work / "cam.json", {}) or {}
        cap_lang = cfg.get("language")
        if not cap_lang or str(cap_lang).lower() == "auto":
            cap_lang = heard.get("language")

        ctx = {
            "url": source,
            "args": args,
            "audio": audio,
            "work": work,
            "outdir": outdir,
            "language": cap_lang,
            "fast": getattr(opts, "fast", False),
            "cam": getattr(opts, "cam_box", None),
            "meta": meta,
            "prompt_hint": prompt_hint,
            "spike_db": spike_db,
            "tx_strategy_used": tx_strategy_used,
            "source_caption_words": (parsed_caps or {}).get("words") if parsed_caps is not None else None,
        }

        prior_clips = {c["clip_id"]: c for c in db.list_clips(job_id)}
        resume_mode = bool(getattr(opts, "resume", False) and not getattr(opts, "repick", False))

        made = []
        qa_by_clip_id: dict[str, dict] = {}
        with watch.lap("render"):
            emit_event("stage", stage="render", count=len(picks))
            say("preparing selected clips...", "step")
            for i, pick in enumerate(picks, 1):
                _check_cancel()
                stem_guess = f"{i:02d}_{slug(pick.get('title') or pick.get('type'), 48)}"
                prior = prior_clips.get(stem_guess)
                if (
                    resume_mode
                    and prior
                    and prior.get("status") == "rendered"
                    and prior.get("file")
                    and (outdir / prior["file"]).is_file()
                    and (outdir / prior["file"]).stat().st_size > 1000
                ):
                    say(f"clip {i}: resuming cached {prior['file']}", "info")
                    if prior.get("meta"):
                        made.append(prior["meta"])
                        continue
                try:
                    rec = produce.make(i, pick, ctx, cfg, memory)
                    qrep = qa.verify_clip(
                        outdir / rec["file"],
                        clip_meta=rec,
                        project_dir=outdir,
                        cfg=cfg,
                        check_signals=True,
                    )
                    peak_dbfs = qrep["metrics"].get("peak_dbfs")
                    is_clipping = peak_dbfs is not None and peak_dbfs >= -0.05
                    if qrep["retry_suggestions"] and (not qrep["passed"] or is_clipping):
                        say(f"  QA auto-retry on {rec['id']} with {qrep['retry_suggestions']}", "warn")
                        produce.rerender_clip(outdir, rec["id"], {**qrep["retry_suggestions"], "fast": ctx["fast"]}, cfg)
                        qrep = qa.verify_clip(
                            outdir / rec["file"],
                            clip_meta=rec,
                            project_dir=outdir,
                            cfg=cfg,
                            check_signals=True,
                        )
                    rec["technical_qa_score"] = qrep["score"]
                    rec["qa"] = {"passed": qrep["passed"], "score": qrep["score"]}
                    if qrep.get("warnings"):
                        q_notes = list(rec.get("quality_notes") or [])
                        q_notes.extend(str(w) for w in qrep["warnings"])
                        rec["quality_notes"] = q_notes
                    qa_by_clip_id[rec["id"]] = qrep
                    db.upsert_clip(
                        job_id,
                        rec["id"],
                        "rendered",
                        file=rec["file"],
                        qa_passed=qrep["passed"],
                        qa_score=qrep["score"],
                        meta=rec,
                    )
                    made.append(rec)
                except Exception as exc:  # noqa: BLE001
                    db.upsert_clip(job_id, stem_guess, "failed", meta={"error": str(exc)[:300]})
                    say(f"clip {i} failed: {str(exc)[:300]}", "bad")
        write_json(work / "cam.json", memory)

        summary = (
            f"{human(hi - lo)} of media -> {len(made)} clip(s) in {human(watch.total())} ("
            + ", ".join(f"{k} {human(v)}" for k, v in watch.parts.items())
            + ")"
        )
        qa_report = None
        summary_md = None
        shortfall = None
        if len(picks) < int(cfg.get("clips", 3)) or len(made) < int(cfg.get("clips", 3)):
            shortfall = (
                f"Generated {len(made)} of {cfg['clips']} requested clip(s) "
                f"(quality_mode={cfg.get('quality_mode', 'quality_first')}, min_score={cfg.get('min_score', 40)})."
            )
        if made:
            say("verifying finished videos and preparing posting information...", "step")
            posting_sheet(outdir, video, made, summary, lo, hi, cfg=cfg)
            dd = Path(cfg["_data_dir"]) if cfg.get("_data_dir") else None
            try:
                creator.record_last_project_style(cfg, data_dir=dd)
            except OSError:
                pass
            qa_report = qa.verify_project(outdir, cfg=cfg, check_signals=True, precomputed=qa_by_clip_id)
            qa_by_id = {c.get("id"): c for c in qa_report.get("clips", [])}
            for rec in made:
                try:
                    review.generate_clip_review(outdir, rec, cfg=cfg, qa_report=qa_by_id.get(rec["id"]))
                except Problem:
                    pass
            review.populate_publish_folder(outdir, made, qa_report=qa_report)
            summary_md = review.write_project_summary(
                outdir,
                video,
                made,
                qa_report=qa_report,
                cfg=cfg,
                timing_summary=summary,
                shortfall_notice=shortfall,
                lo=lo,
                hi=hi,
            )
            db.save_checkpoint(job_id, "validated", {"passed": qa_report["passed"], "average_score": qa_report["average_score"]})
            write_json(work / "progress.json", {"done_until": hi, "at": datetime.datetime.now().isoformat()})
            if audio is not None and not getattr(opts, "keep_audio", False) and not live and not meta.get("is_local"):
                audio.unlink(missing_ok=True)
        else:
            zero_notice = shortfall or (
                f"No clips met the quality threshold (min_score={cfg.get('min_score', 40)}). "
                "You can lower min_score, try another time range, or clip the full video directly."
            )
            summary_md = review.write_project_summary(
                outdir,
                video,
                [],
                qa_report=None,
                cfg=cfg,
                timing_summary=summary,
                shortfall_notice=zero_notice,
                lo=lo,
                hi=hi,
            )
        db.update_status(job_id, "completed", stage="done", project_dir=outdir)
        say(summary, "good")
        tag("")
        return {
            "job_id": job_id,
            "name": meta["name"],
            "title": meta["title"],
            "outdir": outdir,
            "publish_dir": (outdir / "publish") if made else None,
            "project_summary": summary_md,
            "requested_clips": int(cfg.get("clips", 3)),
            "clips": made,
            "shortfall_notice": shortfall,
            "qa": qa_report,
            "tx_strategy_used": tx_strategy_used,
            "tx_fallback_reason": cap_fallback_reason,
            "timings": {k: round(v, 2) for k, v in watch.parts.items()},
            "summary": summary,
        }
    except BaseException as exc:
        if type(exc).__name__ == "NeedAgent":
            db.update_status(job_id, "waiting_agent", stage="pick")
        elif db.is_cancelled(job_id):
            db.update_status(job_id, "cancelled", error="Cancelled by user")
        elif isinstance(exc, (KeyboardInterrupt, SystemExit)):
            db.update_status(job_id, "interrupted", error="Interrupted by signal before completion (resumable)")
        else:
            db.update_status(job_id, "failed", error=str(exc)[:400])
        raise
    finally:
        db.close()


def posting_sheet(
    outdir: Path,
    video: dict,
    clips: list[dict],
    summary: str,
    lo: float,
    hi: float,
    cfg: dict | None = None,
) -> None:
    src_ref = str(video.get("url") or video.get("local_path") or "").strip()
    creator_name = str(video.get("name") or "").strip()
    lines = [
        f"# {creator_name}: {video['title']}",
        "",
        f"- **Source:** {src_ref}",
        f"- **Covered:** {clock(lo)} to {clock(hi)}",
        f"- **Project folder:** `{outdir}`",
        f"- **Publish-ready folder:** `{outdir / 'publish'}`",
        f"- **Run summary:** {summary}",
        "",
        "> **Creator Note:** Review every clip before publishing. Only clip and repost creators who permit it, and credit the original creator where appropriate.",
        "",
    ]
    for idx, c in enumerate(clips, 1):
        cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
        pub_sub = cid[:28].rstrip("-_") or "clip"
        title = str(c.get("title") or cid).strip()
        start_s = float(c.get("start") or 0.0)
        end_s = float(c.get("end") or 0.0)
        src_range = f"{clock(start_s)} -> {clock(end_s)}"
        res = str(c.get("resolution") or (f"{cfg['width']}x{cfg['height']}" if cfg else "1080x1920"))
        aspect = str(c.get("aspect") or (cfg.get("aspect") if cfg else "9:16") or "9:16")
        look = str(c.get("look") or "auto")
        framing_reason = str(c.get("framing_reason") or "").strip()
        look_desc = f"{look} ({framing_reason})" if framing_reason else look
        cap_lang = str(c.get("language") or "auto")
        cap_style = str(c.get("cap_preset") or (cfg.get("cap_preset") if cfg else "hormozi") or "hormozi")
        ed_score = c.get("editorial_score") or c.get("score") or "-"
        social_caption = str(c.get("caption") or "").strip()
        tags_list = [str(t).strip() for t in (c.get("hashtags") or []) if str(t).strip()]
        tags_str = " ".join(tags_list)
        yt_desc = str(c.get("youtube_description") or f"{social_caption}\n\n{tags_str}".strip()).strip()
        ig_cap = str(c.get("instagram_caption") or f"{social_caption}\n\n{tags_str}".strip()).strip()
        tt_cap = str(c.get("tiktok_caption") or f"{social_caption} {' '.join(tags_list[:5])}".strip()).strip()
        keywords = [str(k).strip() for k in (c.get("keywords") or []) if str(k).strip()]
        thumb_rel = c.get("thumbnail") or f"thumbnails/{cid}.jpg"
        check_rel = c.get("check_sheet") or f"checks/{cid}.jpg"
        q_notes = [str(n).strip() for n in (c.get("quality_notes") or []) if str(n).strip()]

        lines += [
            f"## {idx:02d}. {title}",
            "",
            f"- **Video file:** `{outdir / c['file']}` (publish copy: `{outdir / 'publish' / pub_sub / 'final.mp4'}`)",
            f"- **Duration:** {c['seconds']:.0f}s · **Format:** {res} ({aspect})",
            f"- **Source timestamp:** from {clock(start_s)} ({src_range})",
            f"- **Layout:** {look_desc}",
            f"- **Captions:** {cap_lang} ({cap_style})",
            f"- **Editorial highlight score:** {ed_score}/100 _(estimate based on hook, context, engagement, and payoff — not a virality guarantee)_",
            f"- **Thumbnail preview:** `{outdir / thumb_rel}` · **Contact sheet:** `{outdir / check_rel}`",
            f"- **Why it works:** {c.get('why') or 'Self-contained moment with clear setup and payoff.'}",
        ]
        if q_notes:
            lines.append(f"- **Quality notes:** {'; '.join(q_notes)}")
        lines += [
            "",
            "**Social media caption:**",
            "",
            "```text",
            social_caption,
            "```",
            "",
            "**YouTube Shorts description:**",
            "",
            "```text",
            yt_desc,
            "```",
            "",
            "**Instagram Reels caption:**",
            "",
            "```text",
            ig_cap,
            "```",
            "",
            "**TikTok caption:**",
            "",
            "```text",
            tt_cap,
            "```",
            "",
            f"**Hashtags:** `{tags_str}`" if tags_str else "**Hashtags:** _None_",
            f"**Suggested keywords:** {', '.join(keywords)}" if keywords else "",
            "",
            "---",
            "",
        ]
    lines += [
        "## Follow-up Editing Options",
        "",
        "- Ask to adjust caption size/position/language, switch framing layout (`crop`, `duo`, `stack`, `blur`), trim or extend a clip's ending, remove watermarks/BGM, or cut additional moments from another part of the video.",
        "",
    ]
    (outdir / "POSTING.md").write_text("\n".join(line for line in lines if line is not None), encoding="utf-8")
    write_json(
        outdir / "clips.json",
        {
            "source": video,
            "duration": round(float(video.get("duration") or hi), 2),
            "covered": [round(float(lo), 2), round(float(hi), 2)],
            "clips": clips,
        },
    )
