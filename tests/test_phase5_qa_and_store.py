"""Phase 5 tests: automated post-render QA verifier (`quality-report.json`), SQLite job store, cancellation, and resume."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

from cliptorx import cli, common, config, pipeline, produce, qa, store, subs, transcribe


def _make_clip(mp4: Path, dur: float = 3.0, silent: bool = False, size: str = "360x640") -> None:
    if silent:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-f", "lavfi", "-i", f"color=c=black:s={size}:rate=24:d={dur}",
                "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={dur}",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", str(mp4),
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-f", "lavfi", "-i", f"testsrc=size={size}:rate=24:duration={dur}",
                "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur}",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", str(mp4),
            ],
            check=True,
        )


def test_job_store_lifecycle_checkpoints_and_cancel(tmp_path: Path):
    db = store.JobStore(data_dir=tmp_path)
    try:
        jid = db.create_job("video.mp4", fingerprint="sha1:abc", mode="gaming", cfg={"clips": 3})
        assert db.is_cancelled(jid) is False

        db.save_checkpoint(jid, "ingested", {"total": 120.0})
        db.save_checkpoint(jid, "picked", {"count": 2})
        assert db.load_checkpoint(jid, "picked")["count"] == 2

        db.upsert_clip(jid, "01_clutch", "rendered", file="01_clutch.mp4", qa_passed=True, qa_score=96)
        job = db.get_job(jid)
        assert job is not None
        assert "ingested" in job["checkpoints"] and "picked" in job["checkpoints"]
        assert len(job["clips"]) == 1 and job["clips"][0]["qa_score"] == 96

        assert db.request_cancel(jid) is True
        assert db.is_cancelled(jid) is True
        assert len(db.list_jobs()) == 1
    finally:
        db.close()


def test_qa_verifier_measures_signals_black_frames_silences_and_source_integrity(tmp_path: Path):
    proj = tmp_path / "proj"
    proj.mkdir()
    src = tmp_path / "source.mp4"
    _make_clip(src, dur=2.0)
    good = proj / "01_good.mp4"
    _make_clip(good, dur=3.0)

    # Bad silent+black clip to verify signal detection warnings
    bad_sig = proj / "02_black_silent.mp4"
    _make_clip(bad_sig, dur=3.0, silent=True)

    # Good captions in .studio
    sdir = proj / ".studio" / "01_good"
    sdir.mkdir(parents=True)
    subs.save_captions_json(
        [{"s": 0.2, "e": 0.8, "w": "Hello"}, {"s": 0.9, "e": 1.6, "w": "world"}],
        sdir / "captions.json",
        meta={"cap_y": 0.70},
    )

    from cliptorx import media
    fp = media.source_fingerprint(src)
    common.write_json(
        proj / "clips.json",
        {
            "source": {"is_local": True, "local_path": str(src), "fingerprint": fp},
            "clips": [
                {"id": "01_good", "file": "01_good.mp4"},
                {"id": "02_black_silent", "file": "02_black_silent.mp4"},
            ],
        },
    )

    rep = qa.verify_project(proj, cfg={"width": 360, "height": 640}, check_signals=True)
    assert rep["passed"] is True
    assert rep["source_unmodified"] is True
    assert (proj / "quality-report.json").is_file()
    assert rep["clips"][0]["metrics"]["integrated_lufs"] is not None
    assert rep["clips"][1]["metrics"]["black_spans"] >= 1
    assert any("black-frame" in w for w in rep["clips"][1]["warnings"])

    # Corrupt expected fingerprint to prove source tampering detection triggers failure
    clips_doc = json.loads((proj / "clips.json").read_text(encoding="utf-8"))
    clips_doc["source"]["fingerprint"] = "tampered-hash"
    common.write_json(proj / "clips.json", clips_doc)
    rep_tampered = qa.verify_project(proj, check_signals=False)
    assert rep_tampered["source_unmodified"] is False
    assert rep_tampered["valid"] is False


def test_pipeline_persists_checkpoints_writes_qa_and_resumes_cleanly(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(common, "CACHE_DIR", tmp_path / ".cache")
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "CACHE_DIR", tmp_path / ".cache")
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)

    src = tmp_path / "gameplay.mp4"
    _make_clip(src, dur=18.0)

    monkeypatch.setattr(
        transcribe,
        "scan",
        lambda *a, **kw: {
            "language": "en",
            "words": [
                {"s": 0.5 + i * 0.8, "e": 1.1 + i * 0.8, "w": tok}
                for i, tok in enumerate(["Here", "is", "an", "insane", "clutch", "moment", "watch", "this", "final", "shot", "wow", "amazing!"])
            ],
            "volume": [1.0] * 4 + [12.0] * 4 + [1.0] * 10,
            "blocks": [],
        },
    )
    monkeypatch.setattr(transcribe, "transcribe", lambda *a, **kw: ([
        {"s": 0.5, "e": 1.5, "w": "Insane"},
        {"s": 1.6, "e": 2.8, "w": "play!"},
    ], "en"))

    cfg = config.load(
        {"aspect": "9:16", "clips": 1, "min_len": 4, "max_len": 12, "cap_preset": "hormozi", "x264_preset": "ultrafast"},
        data_dir=tmp_path,
    )
    cfg["width"], cfg["height"] = 360, 640
    opts = SimpleNamespace(
        topic="Valorant",
        focus=None,
        cookies=None,
        brain_resolved="heuristic",
        brain="heuristic",
        model=None,
        section=None,
        new_only=False,
        fast=False,
        repick=False,
        keep_audio=True,
        resume=False,
        explicit_keys=["clips", "min_len", "max_len"],
        cam_box=None,
        out=str(tmp_path / "out"),
    )

    make_calls = 0
    orig_make = produce.make

    def counted_make(*args, **kwargs):
        nonlocal make_calls
        make_calls += 1
        return orig_make(*args, **kwargs)

    monkeypatch.setattr(produce, "make", counted_make)
    res1 = pipeline.process(str(src), opts, cfg)
    assert make_calls == 1
    assert res1["qa"]["passed"] is True
    assert (res1["outdir"] / "quality-report.json").is_file()

    # Check status CLI includes the stored job
    capsys.readouterr()
    assert cli.main(["status", "--json"]) == 0
    st = json.loads(capsys.readouterr().out)
    assert any(j["job_id"] == res1["job_id"] and j["status"] == "completed" for j in st["jobs"])

    # Now re-run with resume=True -> must skip produce.make cleanly!
    opts.resume = True
    res2 = pipeline.process(str(src), opts, cfg)
    assert make_calls == 1
    assert len(res2["clips"]) == 1

    # Verify cancel CLI works cleanly
    assert cli.main(["cancel", res1["job_id"], "--json"]) == 0
    cnl = json.loads(capsys.readouterr().out)
    assert cnl["status"] == "cancelling"
