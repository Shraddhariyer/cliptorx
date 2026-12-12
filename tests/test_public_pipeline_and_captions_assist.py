"""Tests for Tasks 2 & 3: public --captions / --highlights pipeline interfaces and caption-assisted remote processing."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from cliptorx import config, highlights, media, pipeline, transcribe
from cliptorx.common import Problem, probe


def _make_local_video(dest, duration: float = 14.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=25:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(dest),
        ],
        check=True,
    )


def test_parse_and_validate_json3_vtt_srt_and_auto_detection(tmp_path):
    json3_doc = {
        "wireMagic": "pb3",
        "events": [
            {
                "tStartMs": 500,
                "dDurationMs": 3000,
                "segs": [
                    {"utf8": "आई एम", "acAsrConf": 0},
                    {"utf8": " गोइंग", "tOffsetMs": 400, "acAsrConf": 0},
                    {"utf8": " टू", "tOffsetMs": 800, "acAsrConf": 0},
                    {"utf8": " कॉलेज।", "tOffsetMs": 1200, "acAsrConf": 0},
                ],
            },
            {"tStartMs": 2200, "dDurationMs": 800, "aAppend": 1, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 2300, "dDurationMs": 1200, "segs": [{"utf8": "[हंसी]"}]},
            {
                "tStartMs": 3600,
                "dDurationMs": 2400,
                "segs": [
                    {"utf8": "क्लास", "acAsrConf": 0},
                    {"utf8": " के", "tOffsetMs": 400, "acAsrConf": 0},
                    {"utf8": " अंदर", "tOffsetMs": 800, "acAsrConf": 0},
                    {"utf8": " आराम", "tOffsetMs": 1200, "acAsrConf": 0},
                    {"utf8": " से", "tOffsetMs": 1600, "acAsrConf": 0},
                ],
            },
        ],
    }
    j3_path = tmp_path / "sample.hi-orig.json3"
    j3_path.write_text(json.dumps(json3_doc, ensure_ascii=False), encoding="utf-8")

    parsed = transcribe.parse_external_captions(j3_path)
    assert parsed["is_auto"] is True
    assert parsed["language"] == "hi"
    assert parsed["word_timing_source"] == "json3_token_offsets"
    assert len(parsed["non_speech_cues"]) == 1
    assert all("[" not in w["w"] for w in parsed["words"])

    vrep = transcribe.validate_caption_track(parsed, total=10.0, lo=0.0, hi=10.0)
    assert vrep["valid"] is True
    assert vrep["usable_for_discovery"] is True
    assert vrep["trusted_for_final"] is False  # automatic ASR captions are never blindly trusted as final

    # Sparse / corrupted caption track must fail validation cleanly
    sparse_vtt = tmp_path / "sparse.en.vtt"
    sparse_vtt.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n[Music]\n\n00:00:03.000 --> 00:00:04.000\nhello\n", encoding="utf-8")
    p_sparse = transcribe.parse_external_captions(sparse_vtt)
    v_sparse = transcribe.validate_caption_track(p_sparse, total=120.0, lo=0.0, hi=120.0)
    assert v_sparse["valid"] is False
    assert v_sparse["usable_for_discovery"] is False


def test_parse_and_validate_supplied_highlights():
    raw = highlights.parse_highlights_spec("2.50-8.75:Opening Setup,9.00-13.50:The Punchline")
    assert len(raw) == 2
    assert raw[0]["start"] == 2.50 and raw[0]["end"] == 8.75 and raw[0]["title"] == "Opening Setup"

    validated = highlights.validate_supplied_picks(
        raw,
        total=15.0,
        lo=0.0,
        hi=15.0,
        words=[{"s": 2.6, "e": 3.0, "w": "setup"}, {"s": 9.2, "e": 9.8, "w": "punchline."}],
        spike_db=np.zeros(16, dtype=np.float32),
        chat=None,
        cfg=config.load(),
        snap_to_words=False,
    )
    assert validated[0]["start"] == 2.50 and validated[0]["end"] == 8.75
    assert validated[0]["supplied"] is True

    with pytest.raises(Problem):
        highlights.validate_supplied_picks(
            [{"start": 10.0, "end": 10.5, "title": "Too short"}],
            total=15.0,
            lo=0.0,
            hi=15.0,
            words=[],
            spike_db=np.zeros(16, dtype=np.float32),
            chat=None,
            cfg=config.load(),
        )


def test_official_pipeline_with_supplied_captions_and_highlights_and_48khz_audio(tmp_path, monkeypatch):
    src_mp4 = tmp_path / "source.mp4"
    _make_local_video(src_mp4, duration=16.0)

    srt_path = tmp_path / "external.srt"
    srt_path.write_text(
        "1\n00:00:01,000 --> 00:00:05,000\nThis is the complete joke setup right here.\n\n"
        "2\n00:00:05,200 --> 00:00:11,500\nAnd here comes the unexpected punchline for everyone!\n",
        encoding="utf-8",
    )
    picks_path = tmp_path / "picks.json"
    picks_path.write_text(
        json.dumps([
            {
                "start": 1.0,
                "end": 11.5,
                "title": "The Complete Setup And Punchline",
                "caption": "Wait for the ending",
                "hashtags": ["comedy", "shorts"],
                "why": "Preserves setup and punchline.",
                "type": "funny",
                "score": 93,
            }
        ]),
        encoding="utf-8",
    )

    # Stub clip-level Whisper refinement so test verifies pipeline integration deterministically and fast
    def _fake_transcribe(model_name, samples, language=None, offset=0.0, cfg=None, initial_prompt=None, task="transcribe", is_scan=False):
        assert not is_scan, "Full-stream scan must not run when validated --captions and --highlights are supplied"
        return (
            [
                {"s": 0.2, "e": 0.8, "w": "This", "p": 0.96},
                {"s": 0.8, "e": 1.5, "w": "works!", "p": 0.95},
            ],
            "en",
        )

    monkeypatch.setattr(transcribe, "transcribe", _fake_transcribe)

    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    cfg = config.load({"_data_dir": str(data_dir), "clips": 1}, data_dir=data_dir)
    opts = SimpleNamespace(
        topic="standup comedy",
        focus=None,
        cookies=None,
        brain_resolved="heuristic",
        model=None,
        section=None,
        new_only=False,
        fast=False,
        repick=False,
        keep_audio=False,
        resume=False,
        cam_box=None,
        out=str(out_dir),
        captions=str(srt_path),
        highlights=str(picks_path),
        tx_strategy="auto",
        snap_highlights=False,
        explicit_keys=[],
    )
    res = pipeline.process(str(src_mp4), opts, cfg)
    proj = res["outdir"]
    assert res["tx_strategy_used"] == "external_captions"
    assert len(res["clips"]) == 1
    clip_rec = res["clips"][0]
    # Stubbed local refinement returns only 2 words, far sparser than the 16-word supplied captions,
    # so the pipeline must fall back to the validated source captions for this clip.
    assert clip_rec["caption_source"] == "source_captions_fallback"
    assert clip_rec["start"] == 1.0 and clip_rec["end"] == 11.5

    rendered_mp4 = proj / clip_rec["file"]
    assert rendered_mp4.is_file()
    assert (proj / "POSTING.md").is_file()
    assert (proj / "PROJECT_SUMMARY.md").is_file()
    assert (proj / "clips.json").is_file()
    assert (proj / clip_rec["edl"]).is_file()
    # Verify 48 kHz social-media audio output (regression check for 96 kHz loudnorm upsample bug)
    mp4_info = probe(rendered_mp4)
    assert mp4_info["audio_tracks"][0]["sample_rate"] == 48000


def test_remote_caption_assist_falls_back_to_audio_scan_when_captions_invalid(tmp_path, monkeypatch):
    bad_vtt = tmp_path / "bad.vtt"
    bad_vtt.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n[Music]\n", encoding="utf-8")
    monkeypatch.setattr(
        media,
        "metadata",
        lambda source, args, work, refresh=False: {
            "id": "vid123",
            "title": "Remote Test",
            "name": "Creator",
            "duration": 90.0,
            "is_local": False,
            "live_status": "not_live",
            "fingerprint": "url:vid123",
            "available_subtitles": [],
            "available_auto_captions": ["en"],
        },
    )
    monkeypatch.setattr(
        media,
        "fetch_remote_captions",
        lambda source, args, work, meta, preferred_lang=None: (bad_vtt, True, "downloaded auto vtt"),
    )
    dummy_aud = tmp_path / "aud.mp4"
    _make_local_video(dummy_aud, duration=16.0)
    audio_called = {"count": 0}

    def _fake_audio(source, args, work, live=False, meta=None):
        audio_called["count"] += 1
        return dummy_aud

    monkeypatch.setattr(media, "audio", _fake_audio)
    monkeypatch.setattr(
        transcribe,
        "scan",
        lambda audio_path, total, lo, hi, work, cfg, live=False, prompt_hint=None, on_block_done=None: {
            "words": [{"s": float(i), "e": float(i) + 0.6, "w": f"word{i}", "p": 0.9} for i in range(1, 30)],
            "language": "en",
            "volume": np.full(90, -30.0, dtype=np.float32),
            "silent": False,
        },
    )
    monkeypatch.setattr(media, "video_slice", lambda *a, **kw: dummy_aud)
    monkeypatch.setattr(
        transcribe,
        "transcribe",
        lambda *a, **kw: ([{"s": 0.2, "e": 0.8, "w": "hello", "p": 0.95}], "en"),
    )

    data_dir = tmp_path / "data"
    cfg = config.load({"_data_dir": str(data_dir), "clips": 1, "min_len": 4, "max_len": 20, "min_score": 10}, data_dir=data_dir)
    opts = SimpleNamespace(
        topic="test",
        focus=None,
        cookies=None,
        brain_resolved="heuristic",
        model=None,
        section=None,
        new_only=False,
        fast=False,
        repick=False,
        keep_audio=True,
        resume=False,
        cam_box=None,
        out=str(tmp_path / "out"),
        captions=None,
        highlights="1.0-5.5:Fallback Clip",
        tx_strategy="captions_assist",
        snap_highlights=False,
        explicit_keys=[],
    )
    # Remove highlights to force full discovery fallback to audio_whisper_scan
    opts.highlights = None
    res = pipeline.process("https://www.youtube.com/watch?v=dQw4w9WgXcQ", opts, cfg)
    assert audio_called["count"] == 1
    assert res["tx_strategy_used"] == "audio_whisper_scan"
    assert res["tx_fallback_reason"] and "remote captions rejected" in res["tx_fallback_reason"]
