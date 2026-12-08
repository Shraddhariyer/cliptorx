"""Interactive / automated environment setup for myclip (standard library only)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    winget_links = Path.home() / "AppData/Local/Microsoft/WinGet/Links"
    if winget_links.exists() and str(winget_links) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(winget_links) + os.pathsep + os.environ.get("PATH", "")

ENV_DIR = Path.home() / ".myclip"
VENV = ENV_DIR / "venv"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
MODELS = ENV_DIR / "models"
DATA = Path(os.environ.get("MYCLIP_HOME", Path.home() / "MyClip"))

PACKAGES = [
    "faster-whisper",
    "opencv-python-headless",
    "pillow",
    "numpy",
    "yt-dlp[default]",
    "fastapi",
    "uvicorn[standard]",
    "jinja2",
    "python-multipart",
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
    if sys.version_info < (3, 9):
        bad(
            f"Python {sys.version.split()[0]} is too old (need 3.9+)",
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
        bad(
            "no deno/node runtime (YouTube downloads require one)",
            hint("brew install deno", "winget install DenoLand.Deno", "curl -fsSL https://deno.land/install.sh | sh"),
        )
        missing = True

    free = shutil.disk_usage(Path.home()).free / 1e9
    if free < 3:
        bad(f"only {free:.1f} GB free", "free at least 3 GB of disk space")
        missing = True
    else:
        good(f"disk: {free:.0f} GB free")
    return not missing


def make_venv() -> None:
    ENV_DIR.mkdir(parents=True, exist_ok=True)
    if VENV_PY.exists():
        good("private Python env exists")
        return
    print("Creating private Python env in ~/.myclip ...")
    uv = shutil.which("uv")
    if uv:
        for version in ("3.12", "3.11", None):
            cmd = [uv, "venv", "-q", str(VENV)] + (["--python", version] if version else [])
            if subprocess.run(cmd).returncode == 0 and VENV_PY.exists():
                break
    if not VENV_PY.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    good("private Python env created")


def install_packages(py_exe: str) -> None:
    print("Installing Python packages (faster-whisper, OpenCV, Pillow, yt-dlp, FastAPI)...")
    uv = shutil.which("uv")
    if uv:
        cmd = [uv, "pip", "install", "-q", "--python", py_exe, "-U", *PACKAGES]
    else:
        subprocess.run([py_exe, "-m", "pip", "install", "-q", "-U", "pip"], check=True)
        cmd = [py_exe, "-m", "pip", "install", "-q", "-U", *PACKAGES]
    subprocess.run(cmd, check=True)
    good("Python packages")


def download_models(py_exe: str) -> None:
    print("Downloading Whisper speech models (base + small) and YuNet face detector...")
    code = (
        "import sys\n"
        "from faster_whisper import WhisperModel\n"
        "for n in ('base', 'small'):\n"
        "    WhisperModel(n, device='cpu', compute_type='int8', download_root=sys.argv[1])\n"
    )
    (MODELS / "whisper").mkdir(parents=True, exist_ok=True)
    subprocess.run([py_exe, "-c", code, str(MODELS / "whisper")], check=True)
    good("Whisper models (base = stream scan, small = clip captions)")

    face = MODELS / "face_yunet.onnx"
    if not face.exists() or face.stat().st_size < 10_000:
        try:
            urllib.request.urlretrieve(FACE_MODEL_URL, face)
        except Exception as exc:  # noqa: BLE001
            print(f"  [note] YuNet download skipped ({exc}); Haar fallback will be used")
    if face.exists() and face.stat().st_size > 10_000:
        good("face detector (OpenCV YuNet)")


def make_data_dir() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    watch = DATA / "watchlist.txt"
    repo_example = Path(__file__).resolve().parents[2] / "watchlist.example.txt"
    if not watch.exists() and repo_example.exists():
        shutil.copy(repo_example, watch)
    good(f"output folder: {DATA}")


def main(args: list[str] | None = None) -> int:
    print("myclip setup\n")
    if not check_tools():
        print("\nInstall the MISSING items above, open a new terminal, and run setup again.")
        return 1
    use_current = "--current-env" in (args or [])
    if use_current:
        py_exe = sys.executable
    else:
        make_venv()
        py_exe = str(VENV_PY)
    install_packages(py_exe)
    download_models(py_exe)
    make_data_dir()
    print("\nREADY. Run `myclip doctor` or `myclip studio` to get started.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
