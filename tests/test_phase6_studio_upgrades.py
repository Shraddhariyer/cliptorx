"""Phase 6 Web Studio tests: brand kits CRUD, non-destructive trim/reset, batch rerender, QA report, and job cancel."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi import HTTPException

from cliptorx import common, config, store, subs
from cliptorx.web.app import (
    BatchRerenderRequest,
    BrandKitRequest,
    TrimBoundariesRequest,
    _encode_id,
    create_app,
)


def _route_map(app):
    return {(tuple(r.methods)[0], r.path): r.endpoint for r in app.routes if hasattr(r, "endpoint") and getattr(r, "methods", None)}


def _synth_project(workspace: Path) -> tuple[str, Path, str]:
    proj = workspace / "2026-12-08" / "gaming" / "hero__test"
    cid = "01_test-clip"
    sdir = proj / ".studio" / cid
    sdir.mkdir(parents=True)

    src_mp4 = sdir / "src.mp4"
    final_mp4 = proj / f"{cid}.mp4"
    for target in (src_mp4, final_mp4):
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-f", "lavfi", "-i", "testsrc=size=360x640:rate=24:duration=4.0",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4.0",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", str(target),
            ],
            check=True,
        )
    words = [
        {"s": 0.2, "e": 0.9, "w": "Intro"},
        {"s": 1.0, "e": 1.8, "w": "Middle"},
        {"s": 2.0, "e": 2.8, "w": "Punch"},
        {"s": 3.2, "e": 3.8, "w": "End"},
    ]
    subs.save_captions_json(
        words,
        sdir / "captions.json",
        meta={"id": cid, "file": f"{cid}.mp4", "length": 4.0, "layout": "crop", "cap_preset": "hormozi", "title": "TEST"},
    )
    common.write_json(proj / "clips.json", {"source": {"name": "Hero", "title": "Test"}, "clips": [{"id": cid, "file": f"{cid}.mp4"}]})
    return _encode_id(proj), proj, cid


def test_studio_phase6_brands_trim_qa_batch_and_cancel(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    cfg = config.load({"video_height": 640, "crf": 28, "x264_preset": "ultrafast"}, data_dir=tmp_path)
    cfg["width"], cfg["height"] = 360, 640
    config.save_user_settings(cfg, data_dir=tmp_path)

    pid, proj, cid = _synth_project(tmp_path)
    app = create_app(data_dir=tmp_path)
    routes = _route_map(app)

    # 1. HTML dashboard renders new UI features cleanly
    html = routes[("GET", "/")]()
    body = html.body.decode("utf-8") if hasattr(html, "body") else str(html)
    for token in ("edUndo()", "edRedo()", "applyTrimBoundaries", "renderProjectQA", "saveBrandKit", "batchRerenderProject", "cancelActiveJob"):
        assert token in body

    # 2. Brand kit create, list, delete + path traversal guard
    created = routes[("POST", "/api/brands")](
        BrandKitRequest(name="hero_kit", creator_name="Hero", social_handles={"youtube": "@Hero", "instagram": "@hero.ig"}, cta_text="Subscribe")
    )
    assert created["name"] == "hero_kit"
    listed = routes[("GET", "/api/brands")]()
    assert any(b["name"] == "hero_kit" for b in listed["brands"])

    try:
        routes[("POST", "/api/brands")](BrandKitRequest(name="../evil"))
        raise AssertionError("unsafe brand name should be rejected")
    except HTTPException as exc:
        assert exc.status_code == 400

    # 3. Non-destructive clip boundary trim + subtitle shift + reset restore
    trim_res = routes[("POST", "/api/clips/{project_id}/{clip_id}/trim")](
        pid, cid, TrimBoundariesRequest(start_sec=0.8, end_sec=3.1)
    )
    assert abs(trim_res["length"] - 2.3) < 0.05
    assert (proj / ".studio" / cid / "src.orig.mp4").is_file()
    reset_res = routes[("POST", "/api/clips/{project_id}/{clip_id}/trim")](
        pid, cid, TrimBoundariesRequest(reset=True)
    )
    assert abs(reset_res["length"] - 4.0) < 0.2

    # 4. Batch re-render + live QA verification report
    batch_res = routes[("POST", "/api/projects/{project_id}/batch-rerender")](
        pid, BatchRerenderRequest(cap_preset="pill", brand_kit="hero_kit")
    )
    assert len(batch_res["rendered"]) == 1
    assert batch_res["qa_report"]["passed"] is True
    assert (proj / "quality-report.json").is_file()

    qa_res = routes[("GET", "/api/projects/{project_id}/qa")](pid, refresh=False)
    assert qa_res["qa_report"]["passed"] is True

    # 5. Job cancel via SQLite store + list merge
    db = store.JobStore(data_dir=tmp_path)
    try:
        jid = db.create_job("video.mp4", mode="gaming")
    finally:
        db.close()
    assert any(j["id"] == jid for j in routes[("GET", "/api/jobs")]()["jobs"])
    cnl = routes[("POST", "/api/jobs/{job_id}/cancel")](jid)
    assert cnl["status"] == "cancelling"

    deleted = routes[("DELETE", "/api/brands/{name}")]("hero_kit")
    assert deleted["deleted"] == "hero_kit"
