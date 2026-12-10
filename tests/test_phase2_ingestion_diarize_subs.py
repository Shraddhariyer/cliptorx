"""Tests for Phase 2: directory/multi-track ingestion, silent videos, diarization, and expanded captions."""

import subprocess

import numpy as np

from cliptorx import common, config, media, subs, transcribe


def test_expand_inputs_directory_and_dedup(tmp_path):
    sub = tmp_path / "clips_in"
    sub.mkdir()
    v1 = sub / "a.mp4"
    v2 = sub / "b.mp4"
    dup = tmp_path / "copy_a.mp4"
    v1.write_bytes(b"unique-video-1" * 100)
    v2.write_bytes(b"unique-video-2" * 100)
    dup.write_bytes(v1.read_bytes())

    found = media.expand_inputs([str(sub), str(dup)])
    assert len(found) == 2
    assert str(v1.resolve()) in found and str(v2.resolve()) in found


def test_multitrack_probe_decode_and_silent_video_slice(tmp_path):
    # Create video with 2 distinct audio tracks (330Hz on track 0, 880Hz on track 1)
    multi = tmp_path / "obs_multitrack.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=2.0",
            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=2.0",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=2.0",
            "-map", "0:v", "-map", "1:a", "-map", "2:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(multi),
        ],
        check=True,
    )
    info = common.probe(multi)
    assert len(info["audio_tracks"]) == 2
    s0 = common.decode(multi, 16000, audio_track=0)
    s1 = common.decode(multi, 16000, audio_track=1)
    # Track 1 (880Hz) has higher zero-crossing rate than Track 0 (330Hz)
    z0 = float(np.mean(np.abs(np.diff(np.signbit(s0)))))
    z1 = float(np.mean(np.abs(np.diff(np.signbit(s1)))))
    assert z1 > z0 * 1.8

    # Silent video (no audio stream) slices cleanly with synthesized silent track
    silent = tmp_path / "silent_game.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=2.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(silent),
        ],
        check=True,
    )
    smeta = media.metadata(str(silent), [], tmp_path)
    assert smeta["has_audio"] is False and smeta["has_video"] is True
    sliced = media.video_slice(str(silent), [], 0.2, 1.5, tmp_path / "sil_slice.mp4", 720, meta=smeta)
    assert common.probe(sliced)["has_audio"] is True


def test_diarization_separates_distinct_speakers():
    rate = transcribe.RATE
    t = np.linspace(0, 1.0, rate, endpoint=False)
    # Turn 1: low-pitched speaker (~220Hz), Turn 2: high-pitched speaker (~1800Hz + harmonics)
    spk_a = (0.4 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    gap = np.zeros(int(rate * 0.8), dtype=np.float32)
    spk_b = (0.3 * np.sin(2 * np.pi * 1800 * t) + 0.2 * np.sin(2 * np.pi * 2600 * t)).astype(np.float32)
    samples = np.concatenate([spk_a, gap, spk_b, gap, spk_a])

    words = [
        {"s": 0.1, "e": 0.9, "w": "Hello"},
        {"s": 1.9, "e": 2.7, "w": "Hey"},
        {"s": 3.7, "e": 4.5, "w": "Cool"},
    ]
    labeled = transcribe.diarize_words(samples, words, rate=rate)
    assert labeled[0]["spk"] == labeled[2]["spk"]
    assert labeled[0]["spk"] != labeled[1]["spk"]


def test_cinematic_speaker_colors_keywords_and_dual_language_subs(tmp_path):
    cfg = config.load(
        {
            "cap_preset": "cinematic",
            "speaker_colors": True,
            "dual_language": True,
            "highlight_keywords": ["clutch"],
        },
        data_dir=tmp_path,
    )
    words = [
        {"s": 0.1, "e": 0.5, "w": "Kya", "spk": "Speaker 1", "tr": "What a clutch!"},
        {"s": 0.55, "e": 1.0, "w": "clutch", "spk": "Speaker 1"},
        {"s": 1.4, "e": 1.9, "w": "Insane!", "spk": "Speaker 2", "tr": "Insane!"},
    ]
    ass_path = subs.write(words, 2.5, tmp_path / "dual.ass", cfg)
    text = ass_path.read_text(encoding="utf-8")
    assert "What a clutch!" in text
    assert "&H00FFEB00" not in text  # valid ASS BGR colours
    assert "&H0000D4FF" in text or "&H00FFE500" in text

    # Verify FFmpeg libass renders dual-language + speaker-colored ASS cleanly
    out_mp4 = tmp_path / "dual.mp4"
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=2.2",
            "-vf", f"ass={ass_path.name}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            out_mp4.name,
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_mp4.exists()
