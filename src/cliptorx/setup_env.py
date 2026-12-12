"""Interactive / automated environment setup & smoke verification for Cliptorx (stdlib-only)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    winget_links = Path.home() / "AppData/Local/Microsoft/WinGet/Links"
    if winget_links.exists() and str(winget_links) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(winget_links) + os.pathsep + os.environ.get("PATH", "")

ENV_DIR = Path.home() / ".cliptorx"
VENV = ENV_DIR / "venv"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
MODELS = ENV_DIR / "models"
_HOME_ENV = os.environ.get("CLIPTORX_HOME") or os.environ.get("MYCLIP_HOME")
DATA = Path(_HOME_ENV) if _HOME_ENV else (Path.home() / "Cliptorx")

PACKAGES = [
    "faster-whisper>=1.0",
    "opencv-python-headless>=4.8",
    "pillow>=10.0",
    "numpy>=1.24",
    "yt-dlp[default]",
    "pydantic>=2.0",
    "pyyaml>=6.0",
    "fastapi>=0.110",
    "uvicorn[standard]>=0.27",
    "jinja2>=3.1",
    "python-multipart>=0.0.9",
]
FACE_MODEL_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)


def good(msg: str) -> None:
    print(f"  [ok]      {msg}", flush=True)


def bad(msg: str, fix: str) -> None:
    print(f"  [MISSING] {msg}\n            fix: {fix}", flush=True)


def hint(mac: str, win: str, linux: str) -> str:
    return mac if IS_MAC else win if IS_WIN else linux


def check_tools() -> bool:
    missing = False
    print("Checking prerequisites")
    if not ((3, 10) <= sys.version_info[:2] < (3, 15)):
        bad(
            f"Python {sys.version.split()[0]} is outside verified range (3.10-3.14)",
            hint("brew install python@3.12", "winget install Python.Python.3.12", "install python3.12"),
        )
        missing = True
    else:
        good(f"Python {sys.version.split()[0]}")

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool):
            good(tool)
        else:
            bad(
                f"{tool} not found",
                hint("brew install ffmpeg", "winget install Gyan.FFmpeg", "sudo apt install ffmpeg"),
            )
            missing = True

    if shutil.which("deno") or shutil.which("node") or shutil.which("bun"):
        good("JavaScript runtime (deno/node/bun)")
    else:
        print("  [note]    no deno/node runtime found (needed for YouTube URLs; local files still work)")

    free = shutil.disk_usage(Path.cwd()).free / 1e9
    if free < 2:
        bad(f"only {free:.1f} GB free", "free at least 2 GB of disk space")
        missing = True
    else:
        good(f"disk: {free:.0f} GB free")
    return not missing


def make_venv() -> None:
    ENV_DIR.mkdir(parents=True, exist_ok=True)
    if VENV_PY.exists():
        good("private Python env exists")
        return
    print("Creating private Python env in ~/.cliptorx ...")
    uv = shutil.which("uv")
    if uv:
        for version in ("3.14", "3.12", "3.11", None):
            cmd = [uv, "venv", "-q", str(VENV)] + (["--python", version] if version else [])
            if subprocess.run(cmd).returncode == 0 and VENV_PY.exists():
                break
    if not VENV_PY.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    good("private Python env created")


PROFILE_EXTRAS: dict[str, str] = {
    "core": "",
    "studio": "[studio]",
    "advanced": "[advanced]",
    "agent": "[agent]",
    "full": "[full]",
}


def install_packages(py_exe: str, profile: str = "core") -> None:
    prof = profile if profile in PROFILE_EXTRAS else "core"
    extras = PROFILE_EXTRAS[prof]
    print(f"Installing Python packages (profile={prof})...")
    repo_root = Path(__file__).resolve().parents[2]
    uv = shutil.which("uv")
    if (repo_root / "pyproject.toml").exists():
        target = f"{repo_root}{extras}"
        if uv:
            cmd = [uv, "pip", "install", "-q", "--python", py_exe, "-e", target]
        else:
            subprocess.run([py_exe, "-m", "pip", "install", "-q", "-U", "pip"], check=True)
            cmd = [py_exe, "-m", "pip", "install", "--retries", "8", "--timeout", "60", "-q", "-e", target]
    else:
        cmd = (
            [uv, "pip", "install", "-q", "--python", py_exe, "-U", *PACKAGES]
            if uv
            else [py_exe, "-m", "pip", "install", "--retries", "8", "--timeout", "60", "-q", "-U", *PACKAGES]
        )
    subprocess.run(cmd, check=True)
    good(f"Python packages ({prof})")


def download_models(py_exe: str, model_names: tuple[str, ...] = ("base",)) -> None:
    print(f"Downloading Whisper model(s) ({', '.join(model_names)}) and YuNet face detector...")
    models_str = repr(list(model_names))
    code = (
        "import sys\n"
        "from faster_whisper import WhisperModel\n"
        f"for n in {models_str}:\n"
        "    WhisperModel(n, device='cpu', compute_type='int8', download_root=sys.argv[1])\n"
    )
    (MODELS / "whisper").mkdir(parents=True, exist_ok=True)
    subprocess.run([py_exe, "-c", code, str(MODELS / "whisper")], check=True)
    good(f"Whisper model(s): {', '.join(model_names)}")

    face = MODELS / "face_yunet.onnx"
    if not face.exists() or face.stat().st_size < 10_000:
        try:
            urllib.request.urlretrieve(FACE_MODEL_URL, face)
        except Exception as exc:  # noqa: BLE001
            print(f"  [note] YuNet download skipped ({exc}); Haar fallback will be used")
    if face.exists() and face.stat().st_size > 10_000:
        good("face detector (OpenCV YuNet)")


def verify_smoke() -> bool:
    """Run a quick real FFmpeg + subtitle burn-in smoke test in a temp directory."""
    if not shutil.which("ffmpeg"):
        print("  [skip]    smoke render skipped (ffmpeg missing)")
        return False
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        ass = tmp / "smoke.ass"
        out = tmp / "smoke.mp4"
        from . import config, subs

        cfg = config.load({"cap_preset": "hormozi", "x264_preset": "ultrafast"}, data_dir=tmp)
        subs.write([{"s": 0.1, "e": 0.7, "w": "CLIPTORX"}, {"s": 0.7, "e": 1.2, "w": "OK"}], 1.4, ass, cfg)
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-nostdin",
                "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=1.2",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.2",
                "-vf", f"ass={ass.name}",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", out.name,
            ],
            cwd=str(tmp),
            capture_output=True,
            text=True,
        )
        ok = proc.returncode == 0 and out.exists() and out.stat().st_size > 1000
        if ok:
            good("synthetic render smoke check")
        else:
            bad("synthetic render smoke check failed", proc.stderr[-200:])
        return ok


def make_data_dir() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    watch = DATA / "watchlist.txt"
    repo_example = Path(__file__).resolve().parents[2] / "watchlist.example.txt"
    if not watch.exists() and repo_example.exists():
        shutil.copy(repo_example, watch)
    good(f"output folder: {DATA}")


def format_creator_readiness_summary(
    *,
    profile: str,
    py_exe: str,
    models_downloaded: bool,
    smoke_ok: bool,
    discovery_ok: bool | None = None,
    ai_backend: str = "auto (active AI agent)",
    output_dir: Path | None = None,
) -> str:
    """Build a human-readable creator readiness summary from actual verification results."""
    out_path = output_dir or DATA
    model_status = "Downloaded & cached" if models_downloaded else "Deferred (downloads automatically on first clip)"
    smoke_status = "Passed (FFmpeg render verified)" if smoke_ok else "Failed — check FFmpeg installation"
    if discovery_ok is True:
        disc_status = "Passed (trending video search verified)"
    elif discovery_ok is False:
        disc_status = "Failed — check internet connection or yt-dlp"
    else:
        disc_status = "Ready (run a topic search to verify live network)"
    text = "\n".join([
        "",
        "### Cliptorx is ready!",
        "",
        "### What has been set up",
        "- AI-powered video clipping.",
        "- Trending video discovery.",
        "- Multilingual transcription.",
        "- Animated captions.",
        "- Smart framing.",
        "- Personalized branding.",
        "- Video editing and rendering.",
        "",
        "### Verification",
        f"- Processing engine status: Ready ({profile}, {py_exe})",
        "- FFmpeg and FFprobe status: Ready",
        f"- Speech recognition model status: {model_status}",
        f"- AI backend status: {ai_backend}",
        f"- Content discovery test results: {disc_status}",
        f"- Rendering test results: {smoke_status}",
        f"- Actual output directory: {out_path}",
        "",
        "### What would you like to create?",
        "- Share a video link.",
        "- Share a local video.",
        "- Tell me a topic and I will discover suitable videos.",
        "- Ask me to demonstrate Cliptorx.",
        "",
        "### Example requests",
        '- "Find today\'s biggest GTA 6 streams."',
        '- "Find trending podcasts and create three Shorts."',
        '- "Create Reels with animated Hinglish captions."',
        '- "Add my channel branding to a video."',
        '- "Find interesting travel videos and create cinematic Shorts."',
        "",
        "Just share a video link, local file, or topic — Cliptorx handles the rest.",
    ])
    try:
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "CREATOR_READY.md").write_text(text.lstrip(), encoding="utf-8")
    except OSError:
        pass
    return text


def main(args: list[str] | None = None) -> int:
    argv = list(args or [])
    if "--verify-smoke" in argv:
        return 0 if verify_smoke() else 1

    profile = "core"
    for i, a in enumerate(argv):
        if a == "--profile" and i + 1 < len(argv) and argv[i + 1] in PROFILE_EXTRAS:
            profile = argv[i + 1]
        elif a.startswith("--profile="):
            cand = a.split("=", 1)[1]
            if cand in PROFILE_EXTRAS:
                profile = cand

    want_models = "--download-models" in argv
    print(f"cliptorx setup (profile={profile})\n")
    if not check_tools():
        print("\nInstall the MISSING items above, open a new terminal, and run setup again.")
        return 1
    use_current = "--current-env" in argv
    if use_current:
        py_exe = sys.executable
    else:
        make_venv()
        py_exe = str(VENV_PY)
    install_packages(py_exe, profile=profile)
    if want_models:
        download_models(py_exe)
    else:
        print("  [skip]    Whisper pre-download skipped (downloads automatically on first clip)")
        face = MODELS / "face_yunet.onnx"
        if not face.exists() or face.stat().st_size < 10_000:
            try:
                MODELS.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(FACE_MODEL_URL, face)
            except Exception as exc:  # noqa: BLE001
                print(f"  [note] face detector download deferred ({exc}); it will retry on first clip")
        if face.exists() and face.stat().st_size > 10_000:
            good("face detector for smart framing (OpenCV YuNet, ~230 KB)")
    make_data_dir()
    smoke_ok = verify_smoke()
    print(format_creator_readiness_summary(
        profile=profile,
        py_exe=py_exe,
        models_downloaded=want_models,
        smoke_ok=smoke_ok,
    ))
    return 0 if smoke_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
