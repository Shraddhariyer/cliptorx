"""Tests for Phase 1 hardware detection and Pydantic JobSpec schema + NL planner."""

from cliptorx import hardware, schema


def test_detect_hardware_returns_complete_profile(tmp_path):
    hw = hardware.detect_hardware(data_dir=tmp_path, check_encoders=False)
    assert hw["cpu_cores"] >= 1
    assert hw["disk_free_gb"] > 0
    assert hw["recommended"]["profile"] in ("lite", "balanced", "quality")
    assert hw["recommended"]["device"] in ("cpu", "cuda")


def test_job_spec_yaml_roundtrip_and_to_cfg(tmp_path):
    spec = schema.JobSpec(
        project_name="gta6-session",
        inputs=["stream.mp4"],
        clipping={"mode": "gaming", "topic": "GTA 6", "clips": 5, "min_len": 20, "max_len": 55},
        transcription={"language": "hinglish", "vocabulary": ["Mythpat", "Lucia"]},
        editing={"aspect": "9:16", "layout": "stack", "cap_preset": "pill", "jump_cuts": True},
        branding={
            "enabled": True,
            "social_handles": {"youtube": "@myyt", "instagram": "@myig"},
            "watermark": {"enabled": True, "position": "top_right", "opacity": 0.75},
        },
    )
    yaml_path = schema.dump_job_spec(spec, tmp_path / "job.yaml")
    loaded = schema.load_job_spec(yaml_path)
    assert loaded.clipping.mode == "gaming"
    assert loaded.clipping.clips == 5
    cfg = loaded.to_cfg(data_dir=tmp_path)
    assert cfg["romanize"] is True
    assert cfg["cap_preset"] == "pill"
    assert cfg["jump_cuts"] is True
    assert "YOUTUBE: @myyt" in cfg["watermark"]
    assert cfg["watermark_pos"] == "top-right"


def test_natural_language_prompt_compiles_to_job_spec():
    prompt = (
        "Take this three-hour gaming stream, identify the funniest moments, generate ten vertical "
        "shorts of 30-60 seconds, add animated Hinglish captions, keep the gameplay and facecam "
        "visible, remove unnecessary silence and add my YouTube @GamerYT and Instagram @GamerIG "
        "channel names as watermarks."
    )
    spec = schema.job_spec_from_prompt(prompt, sources=["vod.mp4"])
    assert spec.clipping.mode == "gaming"
    assert spec.clipping.clips == 10
    assert (spec.clipping.min_len, spec.clipping.max_len) == (30, 60)
    assert spec.transcription.language == "hinglish"
    assert spec.transcription.romanize is True
    assert spec.editing.aspect == "9:16"
    assert spec.editing.layout == "stack"
    assert spec.editing.jump_cuts is True
    assert spec.branding.enabled is True
    assert spec.branding.social_handles["youtube"] == "@GamerYT"
    assert spec.branding.social_handles["instagram"] == "@GamerIG"
