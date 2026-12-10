"""Step 8 tests: Visual QA review bundles, bounded auto-fixes, publish folder, and PROJECT_SUMMARY."""

from __future__ import annotations

import json

from PIL import Image

from cliptorx import cli, common, config, produce, qa, review, subs
from cliptorx.common import probe, run, write_json


def _make_source_clip(path, duration: float = 4.0) -> None:
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=25:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", str(path),
    ])


def test_review_bundle_publish_folder_and_bounded_fixes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    src = tmp_path / "src.mp4"
    _make_source_clip(src, duration=3.5)

    pdir = tmp_path / "project_out"
    pdir.mkdir()
    cid = "01_clutch_moment"
    studio_dir = pdir / ".studio" / cid
    studio_dir.mkdir(parents=True)
    studio_src = studio_dir / "src.mp4"
    studio_src.write_bytes(src.read_bytes())

    words = [
        {"w": "Bhai", "s": 0.3, "e": 0.7},
        {"w": "kya", "s": 0.8, "e": 1.2},
        {"w": "clutch", "s": 1.3, "e": 1.8},
        {"w": "tha", "s": 1.9, "e": 2.3},
    ]
    cfg = config.load({
        "aspect": "9:16",
        "cap_preset": "hormozi",
        "watermark": "@TestChannel",
        "video_height": 720,
    }, data_dir=tmp_path)

    dest = pdir / f"{cid}.mp4"
    look, _, _ = produce._render_from_source(
        studio_src, 0.0, 3.0, words, "INSANE CLUTCH", tmp_path / "work", cid, dest, cfg, {}, None, fast=False
    )
    subs.save_captions_json(
        words,
        studio_dir / "captions.json",
        meta={"id": cid, "file": dest.name, "length": 3.0, "look": look, "cap_y": 0.70, "watermark": "@TestChannel"},
    )
    write_json(studio_dir / "edl.json", {"style": "viral_gaming", "decisions": [], "decision_count": 0})
    pkg_dir = pdir / "packages"
    pkg_dir.mkdir()
    write_json(pkg_dir / f"{cid}.json", {"title": "Insane Clutch", "hashtags": ["#gaming", "#shorts"]})

    rec = {
        "id": cid,
        "file": dest.name,
        "title": "Insane Clutch",
        "caption": "Bhai kya clutch tha!",
        "hashtags": ["#gaming", "#shorts"],
        "score": 82,
        "editorial_score": 82,
        "look": look,
        "start": 10.0,
        "end": 13.0,
        "seconds": 3.0,
        "package": f"packages/{cid}.json",
    }
    write_json(pdir / "clips.json", {"source": {"name": "Stream", "title": "Game", "url": str(src)}, "clips": [rec]})

    qrep = qa.verify_project(pdir, cfg=cfg, check_signals=True)
    pkt = review.generate_clip_review(pdir, rec, cfg=cfg, qa_report=qrep["clips"][0])
    assert pkt["clip_id"] == cid
    for img_key in ("frames_grid", "caption_preview", "framing_preview", "watermark_preview"):
        img_p = pdir / pkt["preview_images"][img_key]
        assert img_p.is_file()
        with Image.open(img_p) as im:
            assert im.width > 100 and im.height > 100

    pub = review.populate_publish_folder(pdir, [rec], qa_report=qrep)
    assert (pub / cid / "final.mp4").is_file()
    assert (pub / cid / "metadata.json").is_file()
    assert (pub / cid / "caption.txt").is_file()

    cfg["openai_api_key"] = "secret-do-not-write"
    sum_md = review.write_project_summary(
        pdir, {"name": "Stream", "title": "Game", "url": str(src)}, [rec], qa_report=qrep, cfg=cfg
    )
    assert sum_md.is_file()
    summary_text = sum_md.read_text(encoding="utf-8")
    assert "READY" in summary_text and f"publish/{cid}" in summary_text
    resolved_yaml = (pdir / "job_resolved.yaml").read_text(encoding="utf-8")
    assert "secret-do-not-write" not in resolved_yaml

    # Bounded CLI review fix: Attempt 1
    capsys.readouterr()
    rc1 = cli.main(["review", str(pdir), "--fix", "move_captions_up,shrink_watermark", "--json"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["fixes"][0]["ok"] is True
    assert out1["fixes"][0]["attempt"] == 1
    assert out1["fixes"][0]["overrides"]["cap_y"] == 0.62
    assert out1["fixes"][0]["overrides"]["watermark_scale"] == 0.78
    assert probe(dest)["duration"] >= 2.5

    # Attempt 2
    res2 = review.apply_review_adjustments(pdir, cid, ["reduce_zooms"], cfg, max_attempts=2)
    assert res2["ok"] is True and res2["attempt"] == 2

    # Attempt 3 must stop cleanly (no infinite re-render loop)
    res3 = review.apply_review_adjustments(pdir, cid, ["shrink_watermark"], cfg, max_attempts=2)
    assert res3["ok"] is False and res3["limit_reached"] is True


def test_deterministic_review_diagnose_fallback():
    fixes = review.diagnose_review_packet({
        "clip_meta": {"look": "crop", "type": "gaming"},
        "qa": {
            "metrics": {
                "integrated_lufs": -8.5,
                "peak_dbfs": -0.1,
                "caption_overlaps": 2,
                "ass_overlaps": 0,
            }
        },
        "edl": {
            "decisions": [
                {"action": "punch_zoom", "params": {"timestamps": [1.0, 2.0, 3.0, 4.0, 5.0]}},
            ]
        },
    })
    assert "bgm_db_adjust" in fixes
    assert "move_captions_up" in fixes
    assert "reduce_zooms" in fixes
    assert "preserve_hud" in fixes
