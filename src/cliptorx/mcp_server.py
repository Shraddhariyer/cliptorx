"""Optional local Model Context Protocol (MCP) server (`cliptorx-mcp`) exposing Cliptorx tools over stdio."""

from __future__ import annotations

import contextlib
import functools
import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import (
    __version__,
    brains,
    branding,
    common,
    config,
    creator,
    exports,
    hardware,
    highlights,
    media,
    pipeline,
    produce,
    qa,
    review,
    schema,
    security,
    store,
    transcribe,
    vision,
)
from .common import Problem, model_path, probe, read_json, write_json


def _load_mcp_server_cls():
    """Import installed official MCP SDK lazily so core CLI stays dependency-free."""
    try:
        from mcp.server.mcpserver import MCPServer  # mcp >= 2.0
        return MCPServer
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP  # mcp 1.x fallback
            return FastMCP
        except ImportError as exc:
            raise Problem(
                "Local MCP server requires optional `[agent]` dependencies. "
                "Install with: pip install 'cliptorx[agent]'"
            ) from exc


def _load_tool_error_cls() -> type[Exception]:
    try:
        from mcp.server.mcpserver.exceptions import ToolError
        return ToolError
    except ImportError:
        try:
            from mcp.server.fastmcp.exceptions import ToolError
            return ToolError
        except ImportError:
            return ValueError


class MCPRuntime:
    """Authorized workspace boundary and non-blocking job tracker for local MCP tools."""

    def __init__(
        self,
        allowed_roots: list[str | Path] | None = None,
        data_dir: str | Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir or common.DATA_DIR).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        roots: list[Path] = [Path.cwd().resolve(), self.data_dir]
        for extra in allowed_roots or []:
            if str(extra).strip():
                roots.append(Path(extra).expanduser().resolve())
        env_extra = os.environ.get("CLIPTORX_MCP_ALLOWED_DIRS") or os.environ.get("MYCLIP_MCP_ALLOWED_DIRS", "")
        for part in env_extra.split(os.pathsep):
            if part.strip():
                roots.append(Path(part).expanduser().resolve())
        # Deduplicate while preserving order
        seen: set[Path] = set()
        self.allowed_roots: list[Path] = []
        for r in roots:
            if r not in seen:
                seen.add(r)
                self.allowed_roots.append(r)
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cliptorx-mcp")
        self._jobs_lock = threading.Lock()
        self._active_futures: dict[str, dict[str, Any]] = {}

    def validate_path(self, raw: str, *, must_exist: bool = False) -> Path:
        """Confine filesystem access strictly within authorized workspace roots and data_dir."""
        val = str(raw or "").strip()
        if not val or "\x00" in val:
            raise Problem("invalid path argument")
        resolved = Path(val).expanduser().resolve()
        for root in self.allowed_roots:
            try:
                resolved.relative_to(root)
                break
            except ValueError:
                continue
        else:
            allowed_disp = ", ".join(str(r) for r in self.allowed_roots)
            raise Problem(
                f"access denied: path '{resolved}' is outside authorized MCP roots ({allowed_disp})"
            )
        if must_exist and not resolved.exists():
            raise Problem(f"path not found: {resolved}")
        return resolved

    def validate_source(self, raw: str) -> str:
        """Validate either a safe public HTTP(S) URL or an authorized local media path."""
        src = str(raw or "").strip()
        if media.is_local_source(src):
            return str(self.validate_path(src, must_exist=True))
        return security.validate_remote_url(src)

    def run_background_job(
        self,
        *,
        source: str,
        opts: SimpleNamespace,
        cfg: dict[str, Any],
        job_id: str | None = None,
    ) -> str:
        jid = job_id or uuid.uuid4().hex[:12]
        opts.job_id = jid
        cfg_copy = dict(cfg)
        cfg_copy["_data_dir"] = str(self.data_dir)
        db = store.JobStore(data_dir=self.data_dir)
        try:
            db.create_job(
                source=source,
                mode=str(cfg_copy.get("mode", "auto")),
                cfg={k: v for k, v in cfg_copy.items() if not str(k).startswith("_")},
                job_id=jid,
            )
        finally:
            db.close()

        def _worker() -> dict[str, Any]:
            # Protect stdio JSON-RPC pipe from incidental prints inside background threads
            with contextlib.redirect_stdout(sys.stderr):
                return pipeline.process(source, opts, cfg_copy)

        fut = self._executor.submit(_worker)
        with self._jobs_lock:
            self._active_futures[jid] = {"future": fut, "source": source}
        return jid

    def doctor_hardware(self) -> dict[str, Any]:
        import shutil

        tools = {t: bool(shutil.which(t)) for t in ("ffmpeg", "ffprobe", "yt-dlp")}
        js = bool(shutil.which("deno") or shutil.which("node") or shutil.which("bun"))
        py_mods = {}
        for mod in ("faster_whisper", "cv2", "PIL", "fastapi", "uvicorn", "pydantic", "yaml", "mcp"):
            try:
                __import__(mod)
                py_mods[mod] = True
            except ImportError:
                py_mods[mod] = False
        hw = hardware.detect_hardware(data_dir=self.data_dir, check_encoders=tools["ffmpeg"])
        face = model_path("face_yunet.onnx")
        return {
            "ok": bool(tools["ffmpeg"] and tools["ffprobe"] and py_mods["cv2"] and py_mods["PIL"]),
            "version": __version__,
            "tools": {**tools, "js_runtime": js},
            "python_modules": py_mods,
            "hardware": hw,
            "ai_backends": {
                "cli": {b: bool(shutil.which(b)) for b in brains.CLI_ORDER},
                "ollama": brains.ollama_available(),
                "auto_choice": brains.choose("auto"),
            },
            "models": {"face_yunet": face.exists()},
            "allowed_roots": [str(r) for r in self.allowed_roots],
            "data_dir": str(self.data_dir),
        }


def build_mcp_server(
    allowed_roots: list[str | Path] | None = None,
    data_dir: str | Path | None = None,
):
    """Build a local stdio MCPServer (`cliptorx-mcp`) exposing all Cliptorx creator & QA tools."""
    ServerCls = _load_mcp_server_cls()
    ToolErrorCls = _load_tool_error_cls()
    rt = MCPRuntime(allowed_roots=allowed_roots, data_dir=data_dir)
    common.set_output_mode(quiet=True, jsonl=False)

    mcp = ServerCls(
        name="cliptorx-mcp",
        instructions=(
            "Local-first open-source video clipping engine. Inspect hardware first, reuse creator "
            "profiles, launch long clips non-blockingly via start_clip_job + get_job_status, and "
            "verify outputs with validate_project."
        ),
    )

    def _safe_tool(fn):
        @functools.wraps(fn)
        def _wrapped(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Problem as exc:
                raise ToolErrorCls(str(exc)) from exc

        return mcp.tool()(_wrapped)

    @_safe_tool
    def doctor_hardware() -> dict[str, Any]:
        """Inspect local CPU, RAM, GPU, FFmpeg hardware encoders, cached Whisper/face models, and allowed roots."""
        return rt.doctor_hardware()

    @_safe_tool
    def onboard_creator(
        creator_name: str,
        youtube: str | None = None,
        instagram: str | None = None,
        tiktok: str | None = None,
        twitch: str | None = None,
        kick: str | None = None,
        logo_path: str | None = None,
        preferred_mode: str = "auto",
        caption_language: str = "auto",
        editing_style: str = "custom",
        cap_preset: str = "pill",
        min_len: int = 20,
        max_len: int = 59,
        platforms: list[str] | None = None,
        aspect: str = "9:16",
        bgm: str | None = None,
        bgm_db: float = -24.0,
        min_score: int = 40,
        watermark_pos: str = "top-right",
        set_default: bool = True,
    ) -> dict[str, Any]:
        """Save or update a reusable local creator profile without modifying repo source files."""
        resolved_logo = str(rt.validate_path(logo_path, must_exist=True)) if logo_path else None
        resolved_bgm = str(rt.validate_path(bgm, must_exist=True)) if bgm else None
        handles = {
            k: v
            for k, v in (
                ("youtube", youtube),
                ("instagram", instagram),
                ("tiktok", tiktok),
                ("twitch", twitch),
                ("kick", kick),
            )
            if v
        }
        prof = creator.CreatorProfile(
            slug=creator_name,
            creator_name=creator_name,
            social_handles=handles,
            logo_path=resolved_logo,
            preferred_mode=preferred_mode,
            preferred_caption_language=caption_language,
            preferred_editing_style=editing_style,
            cap_preset=cap_preset,
            default_min_len=min_len,
            default_max_len=max_len,
            default_platforms=platforms or ["youtube_shorts"],
            default_aspect=aspect,
            default_bgm=resolved_bgm,
            default_bgm_db=bgm_db,
            min_score=min_score,
            watermark_pos=watermark_pos,
        )
        dest = creator.save_profile(prof, set_active=set_default, data_dir=rt.data_dir)
        return {
            "ok": True,
            "saved": str(dest),
            "profile": prof.model_dump(mode="json"),
            "missing": creator.missing_onboarding_fields(prof),
        }

    @_safe_tool
    def manage_creator_profile(
        action: str = "show",
        profile_slug: str | None = None,
    ) -> dict[str, Any]:
        """Manage saved creator profiles locally: action in ('list', 'show', 'use', 'missing')."""
        act = action.strip().lower()
        if act == "list":
            return {
                "ok": True,
                "active": creator.get_active_profile_name(data_dir=rt.data_dir),
                "profiles": creator.list_profiles(data_dir=rt.data_dir),
            }
        if act == "use":
            if not profile_slug:
                raise Problem("profile_slug is required for action='use'")
            prof = creator.set_active_profile(profile_slug, data_dir=rt.data_dir)
            return {"ok": True, "active": prof.slug, "profile": prof.model_dump(mode="json")}
        if act == "show":
            prof = creator.load_profile(profile_slug, data_dir=rt.data_dir)
            if not prof:
                return {"ok": False, "error": "no matching creator profile found"}
            return {"ok": True, "profile": prof.model_dump(mode="json")}
        if act == "missing":
            prof = creator.load_profile(profile_slug, data_dir=rt.data_dir)
            return {
                "ok": True,
                "profile": prof.slug if prof else None,
                "missing": creator.missing_onboarding_fields(prof),
            }
        raise Problem("invalid action; choose from 'list', 'show', 'use', 'missing'")

    @_safe_tool
    def inspect_video_metadata(source: str) -> dict[str, Any]:
        """Inspect media stream metadata, resolution, fps, audio tracks, and source fingerprint without editing."""
        src = rt.validate_source(source)
        work = rt.data_dir / ".mcp_work"
        work.mkdir(parents=True, exist_ok=True)
        args = [] if media.is_local_source(src) else media.ytdlp_args(src, None)
        meta = media.metadata(src, args, work)
        info = probe(src) if media.is_local_source(src) else {}
        return {"ok": True, "source": src, "metadata": meta, "probe": info}

    @_safe_tool
    def transcribe_video(
        source: str,
        language: str = "auto",
        scan_model: str | None = None,
        diarize: bool = False,
        topic: str | None = None,
    ) -> dict[str, Any]:
        """Extract audio and transcribe spoken dialogue locally with Faster-Whisper."""
        src = rt.validate_source(source)
        with contextlib.redirect_stdout(sys.stderr):
            cfg = config.load(
                {
                    "language": language,
                    "scan_model": scan_model,
                    "diarize": diarize,
                },
                data_dir=rt.data_dir,
            )
            work = pipeline.work_dir(src, cache_dir=rt.data_dir / ".cache")
            args = [] if media.is_local_source(src) else media.ytdlp_args(src, None)
            meta = media.metadata(src, args, work)
            audio = media.audio(src, args, work, live=meta.get("live_status") == "is_live", meta=meta)
            total = probe(audio)["duration"] or float(meta.get("duration") or 0)
            hint = transcribe.build_initial_prompt(topic, meta["name"], meta["title"], cfg.get("vocabulary"), language)
            heard = transcribe.scan(audio, total, 0.0, total, work, cfg, prompt_hint=hint)
        text = " ".join(str(w.get("w", "")) for w in heard["words"]).strip()
        return {
            "ok": True,
            "detected_language": heard.get("language"),
            "word_count": len(heard.get("words") or []),
            "transcript": text,
            "words": heard.get("words", [])[:400],
        }

    @_safe_tool
    def analyze_highlights(
        source: str,
        mode: str = "auto",
        clips: int = 3,
        topic: str | None = None,
        focus: str | None = None,
        language: str = "auto",
        brain: str = "heuristic",
        quality_mode: str = "quality_first",
        min_score: int = 40,
    ) -> dict[str, Any]:
        """Run multimodal highlight detection (audio, visual, speech) without rendering final MP4 files."""
        src = rt.validate_source(source)
        with contextlib.redirect_stdout(sys.stderr):
            cfg = config.load(
                {
                    "mode": mode,
                    "clips": clips,
                    "language": language,
                    "quality_mode": quality_mode,
                    "min_score": min_score,
                },
                data_dir=rt.data_dir,
            )
            work = pipeline.work_dir(src, cache_dir=rt.data_dir / ".cache")
            args = [] if media.is_local_source(src) else media.ytdlp_args(src, None)
            meta = media.metadata(src, args, work)
            audio = media.audio(src, args, work, live=meta.get("live_status") == "is_live", meta=meta)
            total = probe(audio)["duration"] or float(meta.get("duration") or 0)
            hint = transcribe.build_initial_prompt(topic, meta["name"], meta["title"], cfg.get("vocabulary"), language)
            heard = transcribe.scan(audio, total, 0.0, total, work, cfg, prompt_hint=hint)
            spike_db = transcribe.spikes(heard["volume"])
            chat = transcribe.chat_speed(src, args, work, meta, cfg)
            vis_src = meta["local_path"] if meta.get("is_local") else audio
            visual = vision.analyze_video_signals(vis_src, total, 0.0, total, mode=mode)
            video = {"title": meta["title"], "name": meta["name"], "url": src, "topic": topic or mode, "focus": focus}
            picks = highlights.pick(
                heard, spike_db, chat, 0.0, total, work, cfg, video, brains.choose(brain), None, visual=visual
            )
        return {
            "ok": True,
            "title": meta["title"],
            "duration": total,
            "detected_language": heard.get("language"),
            "picks": picks,
        }

    @_safe_tool
    def create_job_spec(
        prompt: str,
        sources: list[str] | None = None,
        profile: str | None = None,
        save_path: str | None = None,
    ) -> dict[str, Any]:
        """Compile natural-language instructions into a validated JobSpec v1.0 schema without running FFmpeg."""
        validated_sources = [rt.validate_source(s) for s in (sources or [])]
        spec = schema.job_spec_from_prompt(
            prompt,
            sources=validated_sources,
            profile=profile,
            data_dir=rt.data_dir,
        )
        written: str | None = None
        if save_path:
            dest = rt.validate_path(save_path)
            schema.dump_job_spec(spec, dest)
            written = str(dest)
        return {"ok": True, "saved_to": written, "job": spec.model_dump(mode="json")}

    @_safe_tool
    def start_clip_job(
        source: str | None = None,
        prompt: str | None = None,
        job_file: str | None = None,
        mode: str | None = None,
        clips: int | None = None,
        layout: str | None = None,
        cap_preset: str | None = None,
        editing_style: str | None = None,
        language: str | None = None,
        brain: str = "heuristic",
        profile: str | None = None,
        output_dir: str | None = None,
        export_clean: bool | None = None,
        platforms: list[str] | None = None,
        fast: bool = False,
    ) -> dict[str, Any]:
        """Start clipping asynchronously and immediately return `job_id` for `get_job_status` polling."""
        if job_file:
            jpath = rt.validate_path(job_file, must_exist=True)
            spec = schema.load_job_spec(jpath)
            if not spec.inputs:
                raise Problem("job_file has no inputs")
            src = rt.validate_source(spec.inputs[0].source)
            cfg = spec.to_cfg(data_dir=rt.data_dir)
            topic = spec.clipping.topic
            focus = spec.clipping.focus
            resolved_brain = brains.choose(spec.ai.provider)
            section = spec.inputs[0].section
            cam_box = spec.editing.cam
            out_dir = spec.output_dir
        else:
            if not source:
                raise Problem("provide either 'source' or 'job_file'")
            src = rt.validate_source(source)
            spec = (
                schema.job_spec_from_prompt(prompt, sources=[src], profile=profile, data_dir=rt.data_dir)
                if prompt
                else None
            )
            base_cfg = spec.to_cfg(data_dir=rt.data_dir) if spec else {}
            spec_explicit = (
                {
                    k: base_cfg[k]
                    for k in (base_cfg.get("_explicit") or [])
                    if k in base_cfg and not str(k).startswith("_")
                }
                if spec
                else {}
            )
            overrides = {
                k: v
                for k, v in {
                    "mode": mode,
                    "clips": clips,
                    "layout": layout,
                    "cap_preset": cap_preset,
                    "editing_style": editing_style,
                    "language": language,
                    "profile": profile,
                    "export_clean": export_clean,
                    "export_platforms": platforms,
                }.items()
                if v is not None
            }
            cfg = config.load({**spec_explicit, **overrides}, data_dir=rt.data_dir)
            if profile:
                cfg = creator.resolve_profile_defaults(cfg, data_dir=rt.data_dir)
            topic = (spec.clipping.topic if spec else None) or mode or "clips"
            focus = (spec.clipping.focus if spec else None) or prompt
            resolved_brain = brains.choose(brain)
            section = None
            cam_box = None
            out_dir = output_dir

        validated_out = str(rt.validate_path(out_dir)) if out_dir else str(rt.data_dir)
        opts = SimpleNamespace(
            topic=topic,
            focus=focus,
            cookies=None,
            brain_resolved=resolved_brain,
            brain=brain,
            model=None,
            section=section,
            new_only=False,
            fast=fast,
            repick=False,
            keep_audio=False,
            resume=False,
            cam_box=cam_box,
            out=validated_out,
            explicit_keys=list(cfg.get("_explicit") or []),
        )
        jid = rt.run_background_job(source=src, opts=opts, cfg=cfg)
        return {"ok": True, "job_id": jid, "status": "queued", "source": src, "output_root": validated_out}

    @_safe_tool
    def get_job_status(job_id: str | None = None, limit: int = 20) -> dict[str, Any]:
        """Get SQLite status, current stage, checkpoints, clip outcomes, or recent jobs."""
        db = store.JobStore(data_dir=rt.data_dir)
        try:
            if job_id:
                security.validate_safe_id(job_id, "job_id")
                job = db.get_job(job_id)
                if not job:
                    return {"ok": False, "error": f"job '{job_id}' not found"}
                with rt._jobs_lock:
                    fut_info = rt._active_futures.get(job_id)
                if fut_info and fut_info["future"].done() and fut_info["future"].exception() and not job.get("error"):
                    job["error"] = str(fut_info["future"].exception())
                return {"ok": True, "job": job}
            return {"ok": True, "jobs": db.list_jobs(limit=min(100, max(1, limit)))}
        finally:
            db.close()

    @_safe_tool
    def cancel_job(job_id: str) -> dict[str, Any]:
        """Request graceful cancellation of a queued or running job."""
        security.validate_safe_id(job_id, "job_id")
        db = store.JobStore(data_dir=rt.data_dir)
        try:
            ok = db.request_cancel(job_id)
        finally:
            db.close()
        if not ok:
            return {"ok": False, "error": f"job '{job_id}' not found"}
        return {"ok": True, "job_id": job_id, "status": "cancelling"}

    @_safe_tool
    def resume_job(job_id: str) -> dict[str, Any]:
        """Resume an interrupted or previously recorded job asynchronously using checkpoints."""
        security.validate_safe_id(job_id, "job_id")
        db = store.JobStore(data_dir=rt.data_dir)
        try:
            job = db.get_job(job_id)
        finally:
            db.close()
        if not job:
            return {"ok": False, "error": f"job '{job_id}' not found"}
        src = rt.validate_source(job["source"])
        cfg = config.load(job.get("config") or {}, data_dir=rt.data_dir)
        opts = SimpleNamespace(
            topic=job.get("title") or job.get("mode") or "clips",
            focus=None,
            cookies=None,
            brain_resolved=brains.choose("heuristic"),
            brain="heuristic",
            model=None,
            section=None,
            new_only=False,
            fast=False,
            repick=False,
            keep_audio=False,
            resume=True,
            cam_box=None,
            out=job.get("project_dir"),
        )
        jid = rt.run_background_job(source=src, opts=opts, cfg=cfg, job_id=job_id)
        return {"ok": True, "resumed": True, "job_id": jid, "status": "queued"}

    @_safe_tool
    def edit_and_rerender_clip(
        project_dir: str,
        clip_id: str | None = None,
        prompt: str | None = None,
        cap_preset: str | None = None,
        cap_size: int | None = None,
        layout: str | None = None,
        editing_style: str | None = None,
        punch_zoom: bool | None = None,
        title: str | None = None,
        watermark: str | None = None,
        watermark_pos: str | None = None,
        social_handles: dict[str, str] | None = None,
        remove_bgm: bool = False,
        export_clean: bool | None = None,
        extend_sec: float | None = None,
        review_fixes: list[str] | None = None,
        fast: bool = False,
    ) -> dict[str, Any]:
        """Re-render clip(s) from cached Studio state, apply NL refinements/pruning, or run bounded review fixes."""
        pdir = rt.validate_path(project_dir, must_exist=True)
        cid = security.validate_safe_id(clip_id, "clip_id") if clip_id else None
        cfg = config.load(data_dir=rt.data_dir)
        with contextlib.redirect_stdout(sys.stderr):
            if prompt:
                ref = review.apply_refinement_instruction(pdir, prompt, clip_id=cid, base_cfg=cfg, data_dir=rt.data_dir)
                return {"ok": True, "mode": "nl_refine", "refined": ref}
            if review_fixes:
                if not cid:
                    raise Problem("clip_id is required when applying review_fixes")
                res = review.apply_review_adjustments(pdir, cid, review_fixes, cfg)
                return {"ok": bool(res.get("ok", True)), "mode": "review_fixes", "result": res}
            if not cid:
                raise Problem("provide either clip_id or prompt")
            overrides: dict[str, Any] = {"fast": fast}
            if cap_preset:
                overrides["cap_preset"] = cap_preset
            if cap_size is not None:
                overrides["cap_size"] = cap_size
            if layout:
                overrides["layout"] = layout
            if editing_style:
                overrides["editing_style"] = editing_style
            if punch_zoom is not None:
                overrides["punch_zoom"] = punch_zoom
                if not punch_zoom:
                    overrides["max_zooms"] = 0
            if title is not None:
                overrides["title"] = title
            if watermark is not None:
                overrides["watermark"] = watermark
            if watermark_pos:
                overrides["watermark_pos"] = watermark_pos
            if social_handles is not None:
                overrides["social_handles"] = social_handles
            if remove_bgm:
                overrides["bgm"] = ""
            if export_clean is not None:
                overrides["export_clean"] = export_clean
            if extend_sec is not None:
                cap_meta = (read_json(pdir / ".studio" / cid / "captions.json", {}) or {}).get("meta") or {}
                cur_len = float(cap_meta.get("length") or 0.0)
                if cur_len > 0:
                    overrides["length"] = round(cur_len + float(extend_sec), 2)
            res = produce.rerender_clip(pdir, cid, overrides, cfg)
        return {"ok": True, "mode": "rerender", "clip": res}

    @_safe_tool
    def manage_branding(
        action: str = "list",
        name: str | None = None,
        creator_name: str | None = None,
        youtube: str | None = None,
        instagram: str | None = None,
        tiktok: str | None = None,
        logo_path: str | None = None,
        cta_text: str | None = None,
        position: str = "top_right",
        opacity: float = 0.75,
    ) -> dict[str, Any]:
        """List, show, or create local reusable creator brand kits."""
        act = action.strip().lower()
        bdir = branding.brand_kits_dir(data_dir=rt.data_dir)
        if act == "list":
            return {"ok": True, "dir": str(bdir), "brand_kits": [p.stem for p in sorted(bdir.glob("*.json"))]}
        if not name:
            raise Problem("name is required for brand action 'show' or 'create'")
        safe_name = security.validate_safe_id(name, "brand_kit")
        if act == "show":
            kit = branding.load_brand_kit(safe_name, data_dir=rt.data_dir)
            if not kit:
                return {"ok": False, "error": f"brand kit '{safe_name}' not found"}
            return {"ok": True, "brand": kit}
        if act == "create":
            resolved_logo = str(rt.validate_path(logo_path, must_exist=True)) if logo_path else None
            handles = {k: v for k, v in (("youtube", youtube), ("instagram", instagram), ("tiktok", tiktok)) if v}
            kit_obj = schema.BrandingConfig(
                enabled=True,
                creator_name=creator_name,
                social_handles=handles,
                logo_path=resolved_logo,
                call_to_action=schema.CallToActionConfig(enabled=bool(cta_text), text=cta_text or "Follow for more"),
                watermark=schema.WatermarkConfig(enabled=True, position=position, opacity=opacity),
            )
            dest = branding.save_brand_kit(safe_name, kit_obj.model_dump(mode="json"), data_dir=rt.data_dir)
            return {"ok": True, "saved": str(dest), "brand": kit_obj.model_dump(mode="json")}
        raise Problem("invalid branding action; choose from 'list', 'show', 'create'")

    @_safe_tool
    def validate_project(target_path: str) -> dict[str, Any]:
        """Validate a JobSpec YAML/JSON file or verify rendered clip quality in a project directory."""
        target = rt.validate_path(target_path, must_exist=True)
        if target.is_dir():
            if not (target / "clips.json").is_file():
                raise Problem(f"missing clips.json in {target}")
            return qa.verify_project(target, check_signals=True)
        spec = schema.load_job_spec(target)
        return {"type": "job_spec", "valid": True, "file": str(target), "spec": spec.model_dump(mode="json")}

    @_safe_tool
    def manage_exports(
        project_dir: str,
        platform: str | None = None,
        clip_id: str | None = None,
    ) -> dict[str, Any]:
        """Inspect publish/ outputs & PROJECT_SUMMARY.md or render an additional platform export variant."""
        pdir = rt.validate_path(project_dir, must_exist=True)
        clips_data = read_json(pdir / "clips.json")
        if not isinstance(clips_data, dict):
            raise Problem(f"missing clips.json in {pdir}")
        created: list[str] = []
        if platform:
            prof = exports.get_platform_profile(platform)
            with contextlib.redirect_stdout(sys.stderr):
                for c in clips_data.get("clips") or []:
                    cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
                    if clip_id and cid != clip_id:
                        continue
                    src_mp4 = pdir / str(c.get("file") or f"{cid}.mp4")
                    if src_mp4.is_file():
                        out_p = pdir / "exports" / prof.name / f"{cid}.mp4"
                        exports.export_platform_variant(src_mp4, out_p, prof)
                        created.append(f"exports/{prof.name}/{cid}.mp4")
                        c.setdefault("platform_exports", [])
                        if f"exports/{prof.name}/{cid}.mp4" not in c["platform_exports"]:
                            c["platform_exports"].append(f"exports/{prof.name}/{cid}.mp4")
                write_json(pdir / "clips.json", clips_data)
                review.populate_publish_folder(pdir, clips_data.get("clips") or [])
        pub_dir = pdir / "publish"
        publish_tree = (
            {d.name: sorted(f.name for f in d.iterdir() if f.is_file()) for d in sorted(pub_dir.iterdir()) if d.is_dir()}
            if pub_dir.is_dir()
            else {}
        )
        return {
            "ok": True,
            "project_dir": str(pdir),
            "summary_exists": (pdir / "PROJECT_SUMMARY.md").is_file(),
            "publish_tree": publish_tree,
            "created_platform_exports": created,
        }

    cli_parser_end = 0
    _ = cli_parser_end
    return mcp


def serve_stdio(
    allowed_roots: list[str | Path] | None = None,
    data_dir: str | Path | None = None,
) -> None:
    """Start local stdio MCP server cleanly (never binds public network sockets)."""
    server = build_mcp_server(allowed_roots=allowed_roots, data_dir=data_dir)
    server.run(transport="stdio")


def cli_main(argv: list[str] | None = None) -> int:
    """Console entry point for `cliptorx-mcp`."""
    import argparse

    ap = argparse.ArgumentParser(prog="cliptorx-mcp", description="Run local Cliptorx MCP server over stdio.")
    ap.add_argument("--allow-dir", action="append", default=[])
    ap.add_argument("--data-dir", default=None)
    ns = ap.parse_args(argv)
    serve_stdio(allowed_roots=ns.allow_dir or None, data_dir=ns.data_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
