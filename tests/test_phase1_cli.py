"""Tests for Phase 1 machine-readable CLI commands: doctor --json, validate, run, brand, dry-run, and smoke."""

import json
import subprocess

from cliptorx import cli, common
from cliptorx.common import write_json


def test_doctor_json_and_smoke_verify(capsys):
    rc = cli.main(["doctor", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["tools"]["ffmpeg"] is True
    assert out["hardware"]["cpu_cores"] >= 1
    assert out["hardware"]["recommended"]["profile"] in ("lite", "balanced", "quality")

    assert cli.main(["setup", "--verify-smoke"]) == 0


def test_clip_prompt_dry_run_save_job_and_validate(tmp_path, capsys):
    job_yaml = tmp_path / "job.yaml"
    rc = cli.main([
        "clip", "stream.mp4",
        "--prompt", "Find the funniest moments, 4 vertical shorts of 20-50 seconds in Hinglish with silence removed",
        "--save-job", str(job_yaml),
        "--dry-run", "--json",
    ])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["dry_run"] is True
    assert job_yaml.exists()

    assert cli.main(["validate", str(job_yaml), "--json"]) == 0
    val_out = json.loads(capsys.readouterr().out)
    assert val_out["valid"] is True and val_out["type"] == "job_spec"

    assert cli.main(["run", str(job_yaml), "--dry-run", "--json"]) == 0
    run_out = json.loads(capsys.readouterr().out)
    assert run_out["ok"] is True


def test_validate_project_dir_detects_valid_and_missing_clips(tmp_path, capsys):
    proj = tmp_path / "proj"
    proj.mkdir()
    mp4 = proj / "01_good.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=360x640:rate=30:duration=1.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(mp4),
        ],
        check=True,
    )
    write_json(proj / "clips.json", {"clips": [{"file": "01_good.mp4"}]})
    assert cli.main(["validate", str(proj), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["valid"] is True and rep["clips"][0]["resolution"] == "360x640"

    # Now point to missing clip -> must fail validation
    write_json(proj / "clips.json", {"clips": [{"file": "missing.mp4"}]})
    assert cli.main(["validate", str(proj), "--json"]) == 1
    bad_rep = json.loads(capsys.readouterr().out)
    assert bad_rep["valid"] is False


def test_brand_kit_cli_lifecycle(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    assert cli.main([
        "brand", "create", "gamingkit",
        "--creator", "Gamer", "--youtube", "@GamerYT", "--instagram", "@GamerIG", "--json",
    ]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["brand"]["social_handles"]["youtube"] == "@GamerYT"

    assert cli.main(["brand", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert "gamingkit" in listed["brand_kits"]

    assert cli.main(["brand", "show", "gamingkit"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["creator_name"] == "Gamer"


def test_clip_prompt_real_cfg_merge_without_unknown_explicit(tmp_path, monkeypatch, capsys):
    src = tmp_path / "dummy.mp4"
    src.write_bytes(b"")
    seen_cfg = {}

    def _fake_process(source, opts, cfg):
        seen_cfg.update(cfg)
        return {"name": "Clip", "title": "Game", "outdir": tmp_path, "clips": [], "summary": "ok"}

    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli.pipeline, "process", _fake_process)
    rc = cli.main([
        "clip", str(src),
        "--prompt", "Make 4 vertical shorts of 20-50s in Hinglish with YouTube @TestYT",
        "--clips", "2", "--json",
    ])
    assert rc == 0
    assert seen_cfg["clips"] == 2
    assert seen_cfg["language"] == "hinglish"
    assert seen_cfg["romanize"] is True
    assert seen_cfg["social_handles"] == {"youtube": "@TestYT"}

