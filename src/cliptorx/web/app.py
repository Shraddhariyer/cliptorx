"""FastAPI backend for the Cliptorx Local Web Studio."""

from __future__ import annotations

import base64
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

from .. import (
    brains,
    branding,
    config,
    discover,
    media,
    pipeline,
    produce,
    qa,
    schema,
    store,
    subs,
    transcribe,
)
from ..common import (
    DATA_DIR,
    Problem,
    keywords_for,
    model_path,
    read_json,
    run,
    set_log_hook,
)
from ..security import (
    is_allowed_origin,
    safe_child,
    sanitize_upload_filename,
    validate_remote_url,
    validate_safe_id,
)

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB safety limit


class ClipRequest(BaseModel):
    source: str
    topic: str = "clips"
    focus: str | None = None
    clips: int | None = 3
    brain: str = "auto"
    model: str | None = None
    language: str | None = "auto"
    scan_model: str | None = None
    caption_model: str | None = None
    cap_preset: str | None = "hormozi"
    title_style: str | None = "pill"
    layout: str | None = "auto"
    aspect: str | None = "9:16"
    section: str | None = None
    cam: str | None = None
    cookies: str | None = None
    watermark: str | None = None
    brand_kit: str | None = None
    color_preset: str | None = None
    mode: str = "auto"
    punch_zoom: bool = False
    jump_cuts: bool = False
    fast: bool = False
    repick: bool = False


class DiscoverRequest(BaseModel):
    topic: str
    keywords: str | None = None
    when: str = "today"
    count: int = 8
    search: str | None = None
    cookies: str | None = None


class CaptionsUpdate(BaseModel):
    words: list[dict[str, Any]] | None = None
    corrected_text: str | None = None
    find_text: str | None = None
    replace_text: str | None = None


class RerenderRequest(BaseModel):
    title: str | None = None
    caption: str | None = None
    hashtags: list[str] | None = None
    cap_preset: str | None = None
    cap_y: float | None = None
    cap_color: str | None = None
    cap_active: str | None = None
    cap_size: int | None = None
    cap_words: int | None = None
    cap_upper: bool | None = None
    title_style: str | None = None
    layout: str | None = None
    cam: list[float] | None = None
    watermark: str | None = None
    brand_kit: str | None = None
    color_preset: str | None = None
    cta_text: str | None = None
    progress_bar: bool | None = None
    fade_io: bool | None = None
    punch_zoom: bool | None = None
    fast: bool = False


class TrimBoundariesRequest(BaseModel):
    start_sec: float = 0.0
    end_sec: float | None = None
    reset: bool = False
    fast: bool = False


class BatchRerenderRequest(BaseModel):
    clip_ids: list[str] | None = None
    cap_preset: str | None = None
    layout: str | None = None
    brand_kit: str | None = None
    color_preset: str | None = None
    progress_bar: bool | None = None
    fast: bool = False


class BrandKitRequest(BaseModel):
    name: str
    creator_name: str | None = None
    social_handles: dict[str, str] = {}
    position: str = "top_right"
    opacity: float = 0.75
    cta_text: str | None = None


def _encode_id(path: Path) -> str:
    return base64.urlsafe_b64encode(str(path.resolve()).encode("utf-8")).decode("ascii").rstrip("=")


def _decode_id(project_id: str) -> Path:
    padded = project_id + "=" * (-len(project_id) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        return Path(raw).resolve()
    except Exception as exc:
        raise Problem("invalid project id") from exc


def _allowed_roots(data_dir: Path) -> list[Path]:
    roots = [data_dir.resolve()]
    inc_legacy = os.environ.get("CLIPTORX_INCLUDE_LEGACY") == "1" or os.environ.get("MYCLIP_INCLUDE_LEGACY") == "1"
    is_default_home = data_dir.resolve() == (Path.home() / "Cliptorx").resolve()
    for legacy_name, always_on_default in (("MyClip", True), ("StreamClips", False)):
        if inc_legacy or (always_on_default and is_default_home):
            legacy = (Path.home() / legacy_name).resolve()
            try:
                if legacy.exists() and legacy not in roots:
                    roots.append(legacy)
            except OSError:
                pass
    return roots


def _resolve_project_dir(project_id: str, data_dir: Path) -> Path:
    target = _decode_id(project_id)
    roots = _allowed_roots(data_dir)
    if not any(target == r or target.is_relative_to(r) for r in roots):
        raise Problem("access denied: project outside allowed workspace")
    if not (target / "clips.json").exists():
        raise Problem("project not found")
    return target


def _safe_child(base: Path, *parts: str) -> Path:
    return safe_child(base, *parts)


def _list_projects(data_dir: Path) -> list[dict]:
    items: list[dict] = []
    seen: set[Path] = set()
    for root in _allowed_roots(data_dir):
        if not root.exists():
            continue
        for clips_file in root.rglob("clips.json"):
            if ".cache" in clips_file.parts:
                continue
            folder = clips_file.parent.resolve()
            if folder in seen:
                continue
            seen.add(folder)
            data = read_json(clips_file)
            if not isinstance(data, dict):
                continue
            clips = data.get("clips") or []
            source = data.get("source") or {}
            items.append({
                "id": _encode_id(folder),
                "folder": str(folder),
                "mtime": clips_file.stat().st_mtime,
                "source": source,
                "clip_count": len(clips),
                "clips": clips,
                "legacy": root != data_dir.resolve(),
            })
    items.sort(key=lambda p: -p["mtime"])
    return items


class JobManager:
    """In-memory background job runner for clipping tasks inside Studio."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(j) for j in sorted(self._jobs.values(), key=lambda x: -x["created_at"])]

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j) if j else None

    def start(self, req: dict[str, Any]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:10]
        job = {
            "id": job_id,
            "status": "running",
            "created_at": time.time(),
            "source": req.get("source"),
            "topic": req.get("topic") or "clips",
            "logs": [],
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        def append_log(line: str, kind: str) -> None:
            with self._lock:
                job["logs"].append({"line": line, "kind": kind})
                if len(job["logs"]) > 400:
                    job["logs"] = job["logs"][-400:]

        def worker() -> None:
            set_log_hook(append_log)
            try:
                cfg = config.load(
                    {
                        "mode": req.get("mode") or "auto",
                        "clips": req.get("clips"),
                        "cap_preset": req.get("cap_preset"),
                        "title_style": req.get("title_style"),
                        "layout": req.get("layout"),
                        "aspect": req.get("aspect"),
                        "language": req.get("language"),
                        "scan_model": req.get("scan_model"),
                        "caption_model": req.get("caption_model"),
                        "punch_zoom": req.get("punch_zoom"),
                        "jump_cuts": req.get("jump_cuts"),
                        "watermark": req.get("watermark") or None,
                        "brand_kit": req.get("brand_kit") or None,
                        "color_preset": req.get("color_preset") or "none",
                    },
                    data_dir=self.data_dir,
                )
                cam_box = None
                if req.get("cam"):
                    cam_box = tuple(float(v) for v in str(req["cam"]).split(","))
                opts = SimpleNamespace(
                    job_id=job_id,
                    topic=req.get("topic") or "clips",
                    focus=req.get("focus") or None,
                    cookies=req.get("cookies") or None,
                    brain_resolved=brains.choose(req.get("brain") or "auto"),
                    model=req.get("model") or None,
                    section=req.get("section") or None,
                    new_only=bool(req.get("new_only")),
                    fast=bool(req.get("fast")),
                    repick=bool(req.get("repick")),
                    keep_audio=bool(req.get("keep_audio")),
                    cam_box=cam_box,
                    out=str(self.data_dir),
                )
                res = pipeline.process(str(req["source"]), opts, cfg)
                with self._lock:
                    job["status"] = "done"
                    job["result"] = {
                        "name": res["name"],
                        "title": res["title"],
                        "project_id": _encode_id(res["outdir"]),
                        "summary": res["summary"],
                        "clips": res["clips"],
                    }
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    job["status"] = "error"
                    job["error"] = str(exc)
                    job["logs"].append({"line": f"ERROR: {exc}", "kind": "bad"})
            finally:
                set_log_hook(None)

        threading.Thread(target=worker, daemon=True).start()
        return self.get(job_id) or job


def create_app(data_dir: Path | None = None):
    """Build and configure the FastAPI Studio application."""
    workspace = (data_dir or DATA_DIR).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    jobs = JobManager(workspace)
    template_path = Path(__file__).resolve().parent / "templates" / "index.html"

    app = FastAPI(title="Cliptorx Studio", version="0.3.0b4")

    @app.middleware("http")
    async def origin_csrf_guard(request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not is_allowed_origin(request.headers.get("origin"), request.headers.get("host")):
                return JSONResponse(status_code=403, content={"detail": "forbidden cross-origin request"})
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    def home():
        return HTMLResponse(template_path.read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health():
        cuda_count = 0
        try:
            import ctranslate2
            cuda_count = ctranslate2.get_cuda_device_count()
        except Exception:
            pass
        return {
            "status": "ok",
            "data_dir": str(workspace),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "yt_dlp": bool(shutil.which("yt-dlp")),
            "js_runtime": bool(shutil.which("deno") or shutil.which("node") or shutil.which("bun")),
            "cuda_devices": cuda_count,
            "ollama": brains.ollama_available(),
            "auto_brain": brains.choose("auto"),
            "face_model": model_path("face_yunet.onnx").exists(),
            "presets": list(config.CAPTION_PRESETS),
            "layouts": list(config.LAYOUT_MODES),
            "aspects": list(config.ASPECT_DIMENSIONS),
            "title_styles": list(config.TITLE_STYLES),
        }

    @app.get("/api/settings")
    def get_settings():
        return {
            "settings": config.load(data_dir=workspace),
            "defaults": config.DEFAULTS,
        }

    @app.put("/api/settings")
    def update_settings(payload: dict[str, Any]):
        try:
            updated = config.save_user_settings(payload, data_dir=workspace)
            return {"settings": updated}
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/projects")
    def projects():
        return {"projects": _list_projects(workspace)}

    @app.get("/api/projects/{project_id}")
    def project_detail(project_id: str):
        try:
            folder = _resolve_project_dir(project_id, workspace)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        data = read_json(folder / "clips.json", {}) or {}
        qa_rep = read_json(folder / "quality-report.json")
        posting = (folder / "POSTING.md").read_text(encoding="utf-8") if (folder / "POSTING.md").exists() else ""
        clips = []
        for c in data.get("clips") or []:
            cid = c.get("id") or Path(c.get("file", "")).stem
            studio_dir = folder / ".studio" / cid
            clips.append({
                **c,
                "id": cid,
                "has_source": (studio_dir / "src.mp4").exists(),
                "has_captions": (studio_dir / "captions.json").exists(),
                "has_check": (folder / "checks" / f"{cid}.jpg").exists(),
                "has_srt": (folder / f"{cid}.srt").exists(),
                "has_vtt": (folder / f"{cid}.vtt").exists(),
            })
        return {
            "id": project_id,
            "folder": str(folder),
            "source": data.get("source") or {},
            "covered": data.get("covered") or [0, 0],
            "clips": clips,
            "qa_report": qa_rep,
            "posting_md": posting,
        }

    @app.get("/api/projects/{project_id}/qa")
    def project_qa(project_id: str, refresh: bool = False):
        try:
            folder = _resolve_project_dir(project_id, workspace)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        rep_path = folder / "quality-report.json"
        if refresh or not rep_path.is_file():
            cfg = config.load(data_dir=workspace)
            rep = qa.verify_project(folder, cfg=cfg, check_signals=True)
            return {"qa_report": rep}
        return {"qa_report": read_json(rep_path, {})}

    @app.post("/api/projects/{project_id}/batch-rerender")
    def batch_rerender(project_id: str, req: BatchRerenderRequest):
        try:
            folder = _resolve_project_dir(project_id, workspace)
            data = read_json(folder / "clips.json", {}) or {}
            cfg = config.load(data_dir=workspace)
            overrides = req.model_dump(exclude_unset=True)
            wanted = set(overrides.pop("clip_ids", None) or [])
            results = []
            for c in data.get("clips") or []:
                cid = str(c.get("id") or Path(c.get("file", "")).stem)
                if wanted and cid not in wanted:
                    continue
                if (folder / ".studio" / cid / "src.mp4").exists():
                    results.append(produce.rerender_clip(folder, cid, overrides, cfg))
            qa_rep = qa.verify_project(folder, cfg=cfg, check_signals=True)
            return {"rendered": results, "qa_report": qa_rep}
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.get("/api/media/{project_id}/{subpath:path}")
    def media_file(project_id: str, subpath: str):
        try:
            folder = _resolve_project_dir(project_id, workspace)
            target = _safe_child(folder, subpath)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        if not target.is_file():
            raise HTTPException(status_code=404, detail="file not found")
        return FileResponse(target)

    @app.post("/api/discover")
    def api_discover(req: DiscoverRequest):
        try:
            cfg = config.load({"search_when": req.when}, data_dir=workspace)
            words = keywords_for(req.topic, req.keywords)
            items = discover.find(req.topic, words, cfg, req.count, req.search, req.cookies)
            return {"streams": items}
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.post("/api/upload")
    async def upload_video(file: UploadFile = File(...)):
        uploads = workspace / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        try:
            safe_name = sanitize_upload_filename(file.filename)
            dest = _safe_child(uploads, f"{int(time.time())}_{safe_name}")
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        written = 0
        try:
            with open(dest, "wb") as out:
                while chunk := await file.read(1024 * 1024):
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise Problem("uploaded file exceeds 2 GiB maximum size")
                    out.write(chunk)
        except Problem as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=413, detail=str(exc)) from None
        return {"path": str(dest), "filename": safe_name, "bytes": written}

    @app.post("/api/jobs")
    def create_job(req: ClipRequest):
        src = str(req.source or "").strip()
        try:
            if media.is_local_source(src):
                media.resolve_local_path(src)
            else:
                validate_remote_url(src, resolve_dns=True)
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return {"job": jobs.start(req.model_dump())}

    @app.get("/api/jobs")
    def list_jobs():
        mem = jobs.list()
        seen = {j["id"] for j in mem}
        try:
            db = store.JobStore(data_dir=workspace)
            try:
                for dj in db.list_jobs(limit=25):
                    if dj["job_id"] not in seen:
                        mem.append({**dj, "id": dj["job_id"]})
            finally:
                db.close()
        except Exception:
            pass
        return {"jobs": mem}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        j = jobs.get(job_id)
        if not j:
            try:
                db = store.JobStore(data_dir=workspace)
                try:
                    dj = db.get_job(job_id)
                    if dj:
                        j = {**dj, "id": dj["job_id"]}
                finally:
                    db.close()
            except Exception:
                j = None
        if not j:
            raise HTTPException(status_code=404, detail="job not found")
        return {"job": j}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        found = False
        j = jobs.get(job_id)
        if j:
            with jobs._lock:
                if job_id in jobs._jobs:
                    jobs._jobs[job_id]["status"] = "cancelled"
                    found = True
        try:
            db = store.JobStore(data_dir=workspace)
            try:
                if db.request_cancel(job_id):
                    found = True
            finally:
                db.close()
        except Exception:
            pass
        if not found:
            raise HTTPException(status_code=404, detail="job not found")
        return {"ok": True, "job_id": job_id, "status": "cancelling"}

    @app.get("/api/brands")
    def list_brands():
        bdir = branding.brand_kits_dir(workspace)
        kits = []
        for p in sorted(bdir.glob("*.json")):
            kits.append({"name": p.stem, **(read_json(p, {}) or {})})
        return {"brands": kits}

    @app.post("/api/brands")
    def save_brand(req: BrandKitRequest):
        try:
            safe_name = validate_safe_id(req.name, "brand_name")
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        kit = schema.BrandingConfig(
            enabled=True,
            creator_name=req.creator_name,
            social_handles={k: v for k, v in req.social_handles.items() if str(v).strip()},
            call_to_action=schema.CallToActionConfig(
                enabled=bool(req.cta_text),
                text=req.cta_text or "Follow for more",
            ),
            watermark=schema.WatermarkConfig(
                enabled=True,
                position=req.position if req.position in ("top_left", "top_right", "bottom_left", "bottom_right") else "top_right",
                opacity=max(0.1, min(1.0, float(req.opacity))),
            ),
        )
        payload = kit.model_dump(mode="json")
        branding.save_brand_kit(safe_name, payload, data_dir=workspace)
        return {"name": safe_name, "brand": payload}

    @app.delete("/api/brands/{name}")
    def delete_brand(name: str):
        try:
            safe_name = validate_safe_id(name, "brand_name")
            target = safe_child(branding.brand_kits_dir(workspace), f"{safe_name}.json")
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        if not target.is_file():
            raise HTTPException(status_code=404, detail="brand kit not found")
        target.unlink()
        return {"deleted": safe_name}

    @app.get("/api/clips/{project_id}/{clip_id}/state")
    def clip_state(project_id: str, clip_id: str):
        try:
            safe_cid = validate_safe_id(clip_id, "clip_id")
            folder = _resolve_project_dir(project_id, workspace)
            studio_dir = _safe_child(folder, ".studio", safe_cid)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        cap_file = studio_dir / "captions.json"
        cap_data = read_json(cap_file, {"words": [], "meta": {}})
        return {
            "id": safe_cid,
            "has_source": (studio_dir / "src.mp4").exists(),
            "words": cap_data.get("words") or [],
            "meta": cap_data.get("meta") or {},
        }

    @app.put("/api/clips/{project_id}/{clip_id}/captions")
    def update_captions(project_id: str, clip_id: str, body: CaptionsUpdate):
        try:
            safe_cid = validate_safe_id(clip_id, "clip_id")
            folder = _resolve_project_dir(project_id, workspace)
            studio_dir = _safe_child(folder, ".studio", safe_cid)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        cap_file = studio_dir / "captions.json"
        if not cap_file.exists():
            raise HTTPException(status_code=404, detail="captions.json not found for this clip")
        cap_data = read_json(cap_file, {"words": [], "meta": {}})
        words = cap_data.get("words") or []
        meta = cap_data.get("meta") or {}

        if body.words is not None:
            words = transcribe.clean_words(body.words, hallucination_filter=False)
        elif body.corrected_text is not None:
            words = transcribe.align_corrected_text(words, body.corrected_text)
        elif body.find_text:
            rep = body.replace_text if body.replace_text is not None else ""
            words = transcribe.apply_glossary(words, {body.find_text: rep})

        subs.save_captions_json(words, cap_file, meta=meta)
        cfg = config.load(data_dir=workspace)
        length = float(meta.get("length") or (words[-1]["e"] if words else 30.0))
        clip_stem = Path(meta.get("file") or f"{safe_cid}.mp4").stem
        if cfg.get("export_srt", True):
            subs.write_srt(words, length, folder / f"{clip_stem}.srt", cfg)
        if cfg.get("export_vtt", False):
            subs.write_vtt(words, length, folder / f"{clip_stem}.vtt", cfg)
        return {"words": words, "meta": meta}

    @app.get("/api/clips/{project_id}/{clip_id}/source-frame")
    def source_frame(project_id: str, clip_id: str):
        try:
            safe_cid = validate_safe_id(clip_id, "clip_id")
            folder = _resolve_project_dir(project_id, workspace)
            studio_dir = _safe_child(folder, ".studio", safe_cid)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        src = studio_dir / "src.mp4"
        if not src.exists():
            raise HTTPException(status_code=404, detail="cached source video not available")
        frame_jpg = studio_dir / "source_frame.jpg"
        if not frame_jpg.exists():
            run([
                "ffmpeg", "-y", "-v", "error", "-nostdin", "-ss", "1.0",
                "-i", str(src), "-frames:v", "1", str(frame_jpg),
            ])
        return FileResponse(frame_jpg)

    @app.post("/api/clips/{project_id}/{clip_id}/rerender")
    def api_rerender(project_id: str, clip_id: str, req: RerenderRequest):
        try:
            safe_cid = validate_safe_id(clip_id, "clip_id")
            folder = _resolve_project_dir(project_id, workspace)
            cfg = config.load(data_dir=workspace)
            overrides = req.model_dump(exclude_unset=True)
            res = produce.rerender_clip(folder, safe_cid, overrides, cfg)
            return {"clip": res}
        except Problem as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    @app.post("/api/clips/{project_id}/{clip_id}/trim")
    def trim_clip_boundaries(project_id: str, clip_id: str, req: TrimBoundariesRequest):
        try:
            safe_cid = validate_safe_id(clip_id, "clip_id")
            folder = _resolve_project_dir(project_id, workspace)
            studio_dir = _safe_child(folder, ".studio", safe_cid)
        except Problem as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

        src = studio_dir / "src.mp4"
        orig = studio_dir / "src.orig.mp4"
        cap_file = studio_dir / "captions.json"
        orig_cap = studio_dir / "captions.orig.json"
        if not src.exists() or not cap_file.exists():
            raise HTTPException(status_code=404, detail="clip source not available for trimming")

        if not orig.exists():
            shutil.copy2(src, orig)
        if not orig_cap.exists():
            shutil.copy2(cap_file, orig_cap)

        cap_data = read_json(orig_cap, {}) or {}
        words = cap_data.get("words") or []
        meta = dict(cap_data.get("meta") or {})
        from ..common import probe
        full_dur = float(probe(orig).get("duration") or meta.get("length") or 5.0)

        if req.reset:
            shutil.copy2(orig, src)
            new_words = words
            new_len = full_dur
        else:
            s = max(0.0, float(req.start_sec or 0.0))
            e = min(full_dur, float(req.end_sec if req.end_sec is not None else full_dur))
            if e - s < 1.5:
                raise HTTPException(status_code=400, detail="trimmed duration must be at least 1.5 seconds")
            tmp_src = studio_dir / "src.trim.tmp.mp4"
            run([
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", "-i", str(orig),
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", str(tmp_src),
            ], timeout=600)
            tmp_src.replace(src)
            new_len = round(e - s, 3)
            new_words = []
            for w in words:
                ws, we = float(w["s"]), float(w["e"])
                if we <= s or ws >= e:
                    continue
                new_words.append({
                    **w,
                    "s": round(max(0.0, ws - s), 3),
                    "e": round(min(new_len, we - s), 3),
                })

        meta["length"] = round(new_len, 3)
        subs.save_captions_json(new_words, cap_file, meta=meta)
        cfg = config.load(data_dir=workspace)
        res = produce.rerender_clip(folder, safe_cid, {"fast": req.fast}, cfg)
        return {"clip": res, "length": new_len, "word_count": len(new_words)}

    return app


def run_studio(host: str = "127.0.0.1", port: int = 8765, data_dir: Path | None = None) -> None:
    import uvicorn

    app = create_app(data_dir=data_dir)
    print(f"\n  Cliptorx Studio running at http://{host}:{port}\n", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")
