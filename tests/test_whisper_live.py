"""Real Faster-Whisper inference test on synthesized English speech fixture."""

import subprocess
from pathlib import Path

import pytest

from cliptorx import common, transcribe

FIXTURE_WAV = Path(__file__).resolve().parent / "fixtures" / "speech_en.wav"


def _has_cached_tiny() -> bool:
    whisper_dir = common.model_path("whisper")
    try:
        if not whisper_dir.exists():
            return False
        for p in whisper_dir.rglob("model.bin"):
            if "tiny" in str(p):
                with open(p, "rb") as fh:
                    fh.read(16)
                return True
        return False
    except OSError:
        return False


@pytest.mark.skipif(not FIXTURE_WAV.exists(), reason="spoken WAV fixture not present")
@pytest.mark.skipif(not _has_cached_tiny(), reason="tiny Whisper model not readable in current sandbox/cache")
def test_live_faster_whisper_transcribes_spoken_fixture(tmp_path):
    # Mux spoken audio into a real 1280x720 synthetic clip and transcribe via transcribe()
    vid = tmp_path / "spoken_clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=6.0",
            "-i", str(FIXTURE_WAV),
            "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", str(vid),
        ],
        check=True,
    )
    samples = common.decode(vid, transcribe.RATE, enhance=True)
    words, lang = transcribe.transcribe("tiny", samples, language="en")
    assert lang == "en"
    joined = " ".join(w["w"].lower() for w in words)
    assert "wait" in joined
    assert "don't" in joined
    assert "clutch" in joined
    for a, b in zip(words, words[1:]):
        assert a["s"] < a["e"] <= b["s"] < b["e"]
