"""Run real local benchmarks across diverse/difficult media scenarios and capture measured telemetry."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from cliptorx import common, config, pipeline


class _MEM_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _peak_ram_mb() -> float:
    if os.name == "nt":
        k32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        proc = k32.GetCurrentProcess()
        c = _MEM_COUNTERS()
        c.cb = ctypes.sizeof(c)
        if psapi.GetProcessMemoryInfo(proc, ctypes.byref(c), c.cb):
            return round(c.PeakWorkingSetSize / (1024 * 1024), 1)
    return 0.0


def _dir_size_mb(p: Path) -> float:
    if not p.exists():
        return 0.0
    return round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / (1024 * 1024), 2)


def _synth_tts(text: str, voice_match: str, out_wav: Path) -> bool:
    ps = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$v = $s.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Name -like '*{voice_match}*' }} | Select-Object -First 1; "
        f"if ($v) {{ $s.SelectVoice($v.VoiceInfo.Name) }}; "
        f"$s.SetOutputToWaveFile('{str(out_wav).replace(chr(39), chr(39)*2)}'); "
        f"$s.Speak('{text.replace(chr(39), chr(39)*2)}'); "
        f"$s.Dispose()"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    return r.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 2000


def _ff(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", *args], check=True)


def run_all() -> dict:
    root = Path(tempfile.mkdtemp(prefix="myclip_bench_"))
    common.DATA_DIR = root / "home"
    common.CACHE_DIR = root / "cache"
    pipeline.DATA_DIR = common.DATA_DIR
    pipeline.CACHE_DIR = common.CACHE_DIR

    scenarios: list[dict] = []
    cfg = config.load({
        "mode": "podcast", "clips": 1, "min_len": 6, "max_len": 16,
        "scan_model": "tiny", "caption_model": "tiny", "diarize": True, "speaker_colors": True,
        "x264_preset": "ultrafast", "crf": 26,
    }, data_dir=common.DATA_DIR)
    cfg["width"], cfg["height"] = 540, 960
    opts = SimpleNamespace(
        topic="podcast", focus=None, cookies=None, brain_resolved="heuristic",
        brain="heuristic", model=None, section=None, new_only=False, fast=False,
        repick=False, keep_audio=False, resume=False, cam_box=None,
        explicit_keys=["min_len", "max_len", "clips"], out=str(root / "out_pod"),
    )
    try:
        # 1. Two-speaker English podcast conversation (Microsoft David + Microsoft Zira) + Whisper tiny
        w1 = root / "david.wav"
        w2 = root / "zira.wav"
        ok1 = _synth_tts("Wait, did you see that insane clutch at the last second? Unbelievable play!", "David", w1)
        ok2 = _synth_tts("No way! Everyone in chat is spamming right now because that shot saved the match!", "Zira", w2)
        if ok1 and ok2:
            pod_vid = root / "two_speaker_podcast.mp4"
            _ff([
                "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=18",
                "-i", str(w1), "-i", str(w2),
                "-filter_complex", "[1:a]aresample=48000[a1];[2:a]aresample=48000[a2];[a1][a2]concat=n=2:v=0:a=1,apad=whole_dur=18[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-t", "18", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(pod_vid),
            ])
            t0 = time.time()
            res = pipeline.process(str(pod_vid), opts, cfg)
            dt = round(time.time() - t0, 2)
            spks = {w.get("spk") for w in common.read_json(res["outdir"] / ".studio" / res["clips"][0]["id"] / "captions.json", {})["words"] if w.get("spk")}
            scenarios.append({
                "name": "two_speaker_english_tts_podcast",
                "duration_sec": 18.0,
                "total_time_sec": dt,
                "timings": res.get("timings"),
                "clips": len(res["clips"]),
                "qa_passed": sum(1 for c in res["qa"]["clips"] if c["passed"]),
                "speakers_detected": sorted(spks),
                "peak_ram_mb": _peak_ram_mb(),
                "disk_mb": _dir_size_mb(root),
                "outdir": str(res["outdir"]),
            })

        # 2. Noisy / SFX + low-volume English clip
        if ok1:
            noisy_vid = root / "noisy_low_vol.mp4"
            _ff([
                "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=18",
                "-i", str(w1),
                "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.06:duration=18",
                "-filter_complex", "[1:a]volume=0.35,aresample=48000,apad=whole_dur=18[s];[2:a]aresample=48000[n];[s][n]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-t", "18", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(noisy_vid),
            ])
            t0 = time.time()
            res_n = pipeline.process(str(noisy_vid), SimpleNamespace(**{**opts.__dict__, "topic": "gaming", "out": str(root / "out_noisy")}), cfg)
            scenarios.append({
                "name": "noisy_low_volume_speech",
                "duration_sec": 18.0,
                "total_time_sec": round(time.time() - t0, 2),
                "timings": res_n.get("timings"),
                "clips": len(res_n["clips"]),
                "qa_passed": sum(1 for c in res_n["qa"]["clips"] if c["passed"]),
                "peak_ram_mb": _peak_ram_mb(),
            })

            # 2b. Multi-audio-track OBS recording (track 0 game tone, track 1 spoken commentary)
            mt_vid = root / "multitrack_obs.mp4"
            _ff([
                "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=18",
                "-f", "lavfi", "-i", "sine=frequency=180:duration=18",
                "-i", str(w1),
                "-filter_complex", "[2:a]aresample=48000,apad=whole_dur=18[mic]",
                "-map", "0:v", "-map", "1:a", "-map", "[mic]",
                "-t", "18", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(mt_vid),
            ])
            cfg_mt = {**cfg, "audio_track": 1}
            t0 = time.time()
            res_mt = pipeline.process(str(mt_vid), SimpleNamespace(**{**opts.__dict__, "topic": "gaming", "out": str(root / "out_mt")}), cfg_mt)
            scenarios.append({
                "name": "multitrack_obs_track1_speech",
                "duration_sec": 18.0,
                "total_time_sec": round(time.time() - t0, 2),
                "timings": res_mt.get("timings"),
                "clips": len(res_mt["clips"]),
                "qa_passed": sum(1 for c in res_mt["qa"]["clips"] if c["passed"]),
                "peak_ram_mb": _peak_ram_mb(),
            })

        # 3. Silent / No-Audio gameplay (real motion burst in 5-13s so visual detector picks genuine action)
        no_aud = root / "silent_gameplay.mp4"
        _ff([
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=24:duration=18",
            "-vf", "hue=h='if(between(t,5,13),120*sin(4*t),0)',drawbox=x='100+400*abs(sin(t*2))':y=240:w=160:h=160:color=yellow@0.9:t=fill",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(no_aud),
        ])
        t0 = time.time()
        res_s = pipeline.process(str(no_aud), SimpleNamespace(**{**opts.__dict__, "topic": "cinematic", "out": str(root / "out_silent")}), cfg)
        scenarios.append({
            "name": "no_audio_gameplay_visual_only",
            "duration_sec": 18.0,
            "total_time_sec": round(time.time() - t0, 2),
            "clips": len(res_s["clips"]),
            "qa_passed": sum(1 for c in res_s["qa"]["clips"] if c["passed"]),
        })

        # 4. 35-minute (2100s) multi-block long-duration benchmark (very fast synthetic 1fps stream)
        long_vid = root / "long_35m_stream.mp4"
        _ff([
            "-f", "lavfi", "-i", "color=c=navy:s=320x180:r=1:d=2100",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=2100",
            "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "24k", str(long_vid),
        ])
        t0 = time.time()
        work_long = root / "work_long"
        work_long.mkdir()
        t_vis0 = time.time()
        from myclip import vision
        vis_long = vision.analyze_video_signals(long_vid, 2100.0, 0.0, 2100.0, mode="gaming")
        t_vis = round(time.time() - t_vis0, 2)
        t_aud0 = time.time()
        # Probe + decode volume curve test across full 35 min
        full_info = common.probe(long_vid)
        samples_35m = common.decode(long_vid, 16000, 0.0, 180.0, enhance=False)
        t_aud = round(time.time() - t_aud0, 2)
        scenarios.append({
            "name": "long_35min_benchmark_stream",
            "duration_sec": full_info["duration"],
            "vision_analysis_sec": t_vis,
            "decode_chunk_sec": t_aud,
            "vision_samples": len(vis_long["motion"]),
            "audio_samples_chunk": len(samples_35m),
            "peak_ram_mb": _peak_ram_mb(),
            "temp_disk_mb": _dir_size_mb(root),
        })

        report = {"ok": True, "scenarios": scenarios, "final_peak_ram_mb": _peak_ram_mb(), "total_temp_disk_mb": _dir_size_mb(root)}
        print(json.dumps(report, indent=2))
        return report
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    run_all()
