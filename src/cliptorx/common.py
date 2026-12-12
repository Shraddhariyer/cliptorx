"""Shared paths, logging, subprocess wrappers, media probing, and audio decoding."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"


def _add_winget_to_path() -> None:
    venv_bin = str(Path(sys.executable).resolve().parent)
    if venv_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = venv_bin + os.pathsep + os.environ.get("PATH", "")
    if IS_WIN:
        winget_links = Path.home() / "AppData/Local/Microsoft/WinGet/Links"
        if winget_links.exists() and str(winget_links) not in os.environ.get("PATH", ""):
            os.environ["PATH"] = str(winget_links) + os.pathsep + os.environ.get("PATH", "")


_add_winget_to_path()

_HOME_ENV = os.environ.get("CLIPTORX_HOME") or os.environ.get("MYCLIP_HOME")
DATA_DIR = Path(_HOME_ENV) if _HOME_ENV else (Path.home() / "Cliptorx")
LEGACY_MYCLIP_DATA_DIR = Path.home() / "MyClip"
CACHE_DIR = DATA_DIR / ".cache"
ENV_DIR = Path.home() / ".cliptorx"
_MODELS_ENV = os.environ.get("CLIPTORX_MODELS_DIR") or os.environ.get("MYCLIP_MODELS_DIR")
MODELS_DIR = Path(_MODELS_ENV) if _MODELS_ENV else (ENV_DIR / "models")
LEGACY_MYCLIP_MODELS_DIR = Path.home() / ".myclip" / "models"
LEGACY_MODELS_DIR = Path.home() / ".streamclips" / "models"

_print_lock = threading.Lock()
_thread = threading.local()
_t0 = time.time()
_log_hook: Callable[[str, str], None] | None = None
_jsonl_mode = False
_quiet_console = False

ICONS = {"info": " ", "step": ">", "good": "+", "warn": "!", "bad": "x"}


class Problem(RuntimeError):
    """User-facing operational error with an actionable message."""


def set_output_mode(*, jsonl: bool = False, quiet: bool = False) -> None:
    """Configure machine-readable JSONL event output or quiet stdout (for --json commands)."""
    global _jsonl_mode, _quiet_console
    _jsonl_mode = jsonl
    _quiet_console = quiet


def emit_event(event: str, **fields) -> None:
    """Emit a structured JSONL progress event when jsonl mode is active."""
    if not _jsonl_mode:
        return
    payload = {"event": event, "elapsed_s": round(time.time() - _t0, 2), **fields}
    with _print_lock:
        print(json.dumps(payload, ensure_ascii=False), flush=True)


def set_log_hook(hook: Callable[[str, str], None] | None) -> None:
    """Attach a per-thread or global callback for structured UI logging."""
    _thread.log_hook = hook


def tag(name: str) -> None:
    """Label log lines printed by the current thread."""
    _thread.tag = name


def say(msg: str, kind: str = "info") -> None:
    elapsed = int(time.time() - _t0)
    label = getattr(_thread, "tag", "")
    prefix = f"[{elapsed // 60:02d}:{elapsed % 60:02d}] {ICONS.get(kind, ' ')} "
    line = prefix + (f"{label}: " if label else "") + msg
    hook = getattr(_thread, "log_hook", None) or _log_hook
    if hook is not None:
        try:
            hook(line, kind)
        except Exception:
            pass
    if _jsonl_mode:
        emit_event("log", kind=kind, label=label, message=msg)
        return
    if _quiet_console:
        return
    with _print_lock:
        print(line, flush=True)


def run(
    cmd: list[str | Path],
    timeout: int | None = None,
    cwd: str | Path | None = None,
    stdin: str | None = None,
    env: dict[str, str] | None = None,
    quiet_fail: bool = False,
) -> str | None:
    """Run an external command and return stdout text; raise Problem on failure."""
    try:
        proc = subprocess.run(
            [str(c) for c in cmd],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise Problem(f"{Path(str(cmd[0])).name} took longer than {timeout}s") from exc
    except FileNotFoundError as exc:
        raise Problem(f"'{cmd[0]}' is not installed or not on PATH") from exc
    if proc.returncode != 0:
        if quiet_fail:
            return None
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise Problem(f"{Path(str(cmd[0])).name} failed: " + " | ".join(detail[-6:])[:900])
    return proc.stdout


def need(binary: str, fix: str) -> str:
    found = shutil.which(binary)
    if not found:
        raise Problem(f"'{binary}' was not found. {fix}")
    return found


def _win_long(path: Path) -> str:
    """Return an extended-length Windows path string when nearing MAX_PATH."""
    if os.name == "nt":
        s = str(path.resolve())
        if len(s) >= 240 and not s.startswith("\\\\?\\"):
            if s.startswith("\\\\"):
                return "\\\\?\\UNC\\" + s[2:]
            return "\\\\?\\" + s
        return s
    return str(path)


def read_json(path: str | Path, default=None):
    try:
        with open(_win_long(Path(path)), encoding="utf-8") as fh:
            return json.loads(fh.read())
    except (OSError, ValueError):
        return default


def write_json(path: str | Path, data) -> Path:
    p = Path(path)
    os.makedirs(_win_long(p.parent), exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(_win_long(tmp), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2, ensure_ascii=False))
    os.replace(_win_long(tmp), _win_long(p))
    return p


def _is_readable_file(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size <= 0:
            return False
        with open(path, "rb") as fh:
            fh.read(16)
        return True
    except OSError:
        return False


def writable_models_dir(subdir: str = "") -> Path:
    """Return a writable models directory, falling back to DATA_DIR/models in read-only home sandboxes."""
    candidates = [MODELS_DIR, DATA_DIR / "models"]
    for base in candidates:
        target = base / subdir if subdir else base
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe_file = target / ".write_test"
            probe_file.write_text("ok", encoding="utf-8")
            probe_file.unlink(missing_ok=True)
            return target
        except OSError:
            continue
    return (DATA_DIR / "models" / subdir) if subdir else (DATA_DIR / "models")


def _is_readable_dir(path: Path) -> bool:
    try:
        if not path.is_dir():
            return False
        for child in path.rglob("*"):
            if child.is_file():
                with open(child, "rb") as fh:
                    fh.read(16)
                return True
        # Empty readable dir: verify listable & writable
        list(path.iterdir())
        return True
    except OSError:
        return False


def model_path(relative: str) -> Path:
    """Return preferred readable model path across CLIPTORX_MODELS_DIR, DATA_DIR/models, or legacy myclip/streamclips caches."""
    for base in (MODELS_DIR, DATA_DIR / "models", LEGACY_MYCLIP_MODELS_DIR, LEGACY_MODELS_DIR):
        cand = base / relative
        if _is_readable_file(cand) or _is_readable_dir(cand):
            return cand
    return writable_models_dir() / relative


def decode(
    path: str | Path,
    rate: int = 16000,
    start: float | None = None,
    length: float | None = None,
    enhance: bool = False,
    audio_track: int = 0,
) -> np.ndarray:
    """Decode audio stream `audio_track` to mono float32 samples with two-stage seeking."""
    cmd: list[str] = ["ffmpeg", "-nostdin", "-v", "error"]
    start_val = max(0.0, float(start)) if start else 0.0
    if start_val > 4.0:
        pre = start_val - 2.0
        fine = 2.0
        cmd += ["-ss", f"{pre:.3f}", "-i", str(path), "-ss", f"{fine:.3f}"]
    elif start_val > 0.0:
        cmd += ["-i", str(path), "-ss", f"{start_val:.3f}"]
    else:
        cmd += ["-i", str(path)]

    if length is not None and length > 0:
        cmd += ["-t", f"{length:.3f}"]

    if enhance:
        cmd += ["-af", "highpass=f=85,lowpass=f=7800,dynaudnorm=f=150:g=13:p=0.9:m=10"]

    track_idx = max(0, int(audio_track))
    cmd += ["-map", f"0:a:{track_idx}", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 and track_idx > 0:
        # Fallback cleanly to default primary audio stream if requested track index is absent
        cmd_fb = [("-map" if x == "-map" else ("0:a:0" if x == f"0:a:{track_idx}" else x)) for x in cmd]
        proc = subprocess.run(cmd_fb, capture_output=True)
    if proc.returncode != 0:
        raise Problem(
            "ffmpeg could not read the audio: "
            + proc.stderr.decode("utf-8", "replace").strip()[-300:]
        )
    return np.frombuffer(proc.stdout, dtype="<i2").astype(np.float32) / 32768.0


def probe(path: str | Path) -> dict:
    """Inspect media streams and container timing via ffprobe."""
    out = run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ])
    data = json.loads(out or "{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    audio = audios[0] if audios else None
    fps = 30.0
    if video:
        for rate_key in ("avg_frame_rate", "r_frame_rate"):
            num, _, den = (video.get(rate_key) or "").partition("/")
            try:
                val = float(num) / float(den or 1)
                if 5.0 <= val <= 120.0:
                    fps = val
                    break
            except (ValueError, ZeroDivisionError):
                continue
    audio_tracks = [
        {
            "track": idx,
            "codec": s.get("codec_name"),
            "channels": int(s.get("channels") or 0),
            "sample_rate": int(s.get("sample_rate") or 0),
            "language": (s.get("tags") or {}).get("language"),
            "title": (s.get("tags") or {}).get("title"),
        }
        for idx, s in enumerate(audios)
    ]
    return {
        "width": int(video["width"]) if video else 0,
        "height": int(video["height"]) if video else 0,
        "fps": fps,
        "duration": float(data.get("format", {}).get("duration") or 0),
        "has_video": video is not None,
        "has_audio": audio is not None,
        "audio_tracks": audio_tracks,
        "video_start": float(video.get("start_time") or 0) if video else 0.0,
        "audio_start": float(audio.get("start_time") or 0) if audio else 0.0,
    }


def clock(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def parse_clock(text: str) -> float:
    total = 0.0
    for piece in text.strip().split(":"):
        total = total * 60 + float(piece or 0)
    return total


def human(seconds: float) -> str:
    s = int(round(seconds))
    if s < 90:
        return f"{s}s"
    h, m = divmod(s // 60, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def slug(text: str | None, limit: int = 40) -> str:
    text = re.sub(r"[^\w\s-]", "", (text or "").lower(), flags=re.UNICODE)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    text = text.encode("ascii", "ignore").decode() or "clip"
    return text[:limit].strip("-") or "clip"


def even(x: float) -> int:
    v = int(round(x))
    return max(2, v - (v % 2))


def keywords_for(topic: str | None, extra: str | None = None) -> list[str]:
    words: set[str] = set()
    if extra:
        words |= {w.strip().lower() for w in extra.split(",") if w.strip()}
    if topic:
        t = topic.lower().strip()
        words |= {t, t.replace(" ", "")}
    return sorted(words)


FONT_FILES: dict[str, list[str]] = {
    "bold": [
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:/Windows/Fonts/ariblk.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
    "sans": [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "emoji": [
        "/System/Library/Fonts/Apple Color Emoji.ttc",
        "C:/Windows/Fonts/seguiemj.ttf",
        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    ],
}


def font_file(kind: str, override: str | None = None) -> str | None:
    for candidate in ([override] if override else []) + FONT_FILES.get(kind, []):
        if candidate and Path(candidate).exists():
            return candidate
    return None


FONT_FAMILY_CANDIDATES: dict[str, list[tuple[str, str, int]]] = {
    "indic_bold": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 1),
        ("C:/Windows/Fonts/NirmalaB.ttf", "Nirmala UI", 0),
        ("C:/Windows/Fonts/mangalb.ttf", "Mangal", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf", "Noto Sans Devanagari", 0),
        ("/usr/share/fonts/noto/NotoSansDevanagari-Bold.ttf", "Noto Sans Devanagari", 0),
        ("/System/Library/Fonts/Kohinoor.ttc", "Kohinoor Devanagari", 1),
    ],
    "indic_regular": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 0),
        ("C:/Windows/Fonts/mangal.ttf", "Mangal", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", "Noto Sans Devanagari", 0),
        ("/usr/share/fonts/noto/NotoSansDevanagari-Regular.ttf", "Noto Sans Devanagari", 0),
        ("/System/Library/Fonts/Kohinoor.ttc", "Kohinoor Devanagari", 0),
    ],
    "tamil_bold": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 1),
        ("/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf", "Noto Sans Tamil", 0),
        ("/usr/share/fonts/noto/NotoSansTamil-Bold.ttf", "Noto Sans Tamil", 0),
        ("/System/Library/Fonts/Supplemental/Tamil Sangam MN.ttc", "Tamil Sangam MN", 1),
    ],
    "tamil_regular": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf", "Noto Sans Tamil", 0),
        ("/usr/share/fonts/noto/NotoSansTamil-Regular.ttf", "Noto Sans Tamil", 0),
        ("/System/Library/Fonts/Supplemental/Tamil Sangam MN.ttc", "Tamil Sangam MN", 0),
    ],
    "telugu_bold": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 1),
        ("/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf", "Noto Sans Telugu", 0),
        ("/usr/share/fonts/noto/NotoSansTelugu-Bold.ttf", "Noto Sans Telugu", 0),
        ("/System/Library/Fonts/KohinoorTelugu.ttc", "Kohinoor Telugu", 1),
    ],
    "telugu_regular": [
        ("C:/Windows/Fonts/Nirmala.ttc", "Nirmala UI", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf", "Noto Sans Telugu", 0),
        ("/usr/share/fonts/noto/NotoSansTelugu-Regular.ttf", "Noto Sans Telugu", 0),
        ("/System/Library/Fonts/KohinoorTelugu.ttc", "Kohinoor Telugu", 0),
    ],
    "korean_bold": [
        ("C:/Windows/Fonts/malgunbd.ttf", "Malgun Gothic", 0),
        ("C:/Windows/Fonts/malgun.ttf", "Malgun Gothic", 0),
        ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "Apple SD Gothic Neo", 2),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "Noto Sans CJK KR", 1),
        ("/usr/share/fonts/truetype/noto/NotoSansKR-Bold.ttf", "Noto Sans KR", 0),
    ],
    "korean_regular": [
        ("C:/Windows/Fonts/malgun.ttf", "Malgun Gothic", 0),
        ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "Apple SD Gothic Neo", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "Noto Sans CJK KR", 1),
        ("/usr/share/fonts/truetype/noto/NotoSansKR-Regular.ttf", "Noto Sans KR", 0),
    ],
    "latin_bold": [
        ("C:/Windows/Fonts/ariblk.ttf", "Arial Black", 0),
        ("C:/Windows/Fonts/segoeuib.ttf", "Segoe UI", 0),
        ("C:/Windows/Fonts/arialbd.ttf", "Arial", 0),
        ("/System/Library/Fonts/Supplemental/Arial Black.ttf", "Arial Black", 0),
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "Arial", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVu Sans", 0),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "Liberation Sans", 0),
    ],
    "latin_regular": [
        ("C:/Windows/Fonts/segoeui.ttf", "Segoe UI", 0),
        ("C:/Windows/Fonts/arial.ttf", "Arial", 0),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "Arial", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVu Sans", 0),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "Liberation Sans", 0),
    ],
}

NAMED_FONT_MAP: dict[str, tuple[list[tuple[str, int]], list[tuple[str, int]]]] = {
    "nirmala ui": ([("C:/Windows/Fonts/Nirmala.ttc", 1), ("C:/Windows/Fonts/NirmalaB.ttf", 0)], [("C:/Windows/Fonts/Nirmala.ttc", 0)]),
    "mangal": ([("C:/Windows/Fonts/mangalb.ttf", 0)], [("C:/Windows/Fonts/mangal.ttf", 0)]),
    "malgun gothic": ([("C:/Windows/Fonts/malgunbd.ttf", 0)], [("C:/Windows/Fonts/malgun.ttf", 0)]),
    "segoe ui": ([("C:/Windows/Fonts/segoeuib.ttf", 0)], [("C:/Windows/Fonts/segoeui.ttf", 0)]),
    "arial": ([("C:/Windows/Fonts/arialbd.ttf", 0), ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0)], [("C:/Windows/Fonts/arial.ttf", 0), ("/System/Library/Fonts/Supplemental/Arial.ttf", 0)]),
    "arial black": ([("C:/Windows/Fonts/ariblk.ttf", 0), ("/System/Library/Fonts/Supplemental/Arial Black.ttf", 0)], [("C:/Windows/Fonts/ariblk.ttf", 0)]),
    "impact": ([("C:/Windows/Fonts/impact.ttf", 0), ("/System/Library/Fonts/Supplemental/Impact.ttf", 0)], [("C:/Windows/Fonts/impact.ttf", 0)]),
    "dejavu sans": ([("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)], [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0)]),
    "noto sans devanagari": ([("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf", 0)], [("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", 0)]),
    "noto sans tamil": ([("/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf", 0)], [("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf", 0)]),
    "noto sans telugu": ([("/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf", 0)], [("/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf", 0)]),
}


def resolve_font_spec(family: str, *, bold: bool = True) -> tuple[str, str | None, int]:
    """Return `(family_name, font_file_path, face_index)` so Pillow measurement matches libass."""
    key = (family or "").strip().lower()
    if key in NAMED_FONT_MAP:
        bold_list, reg_list = NAMED_FONT_MAP[key]
        for path, idx in (bold_list + reg_list if bold else reg_list + bold_list):
            if Path(path).exists():
                return family, path, idx
    for group in FONT_FAMILY_CANDIDATES.values():
        for path, cand_fam, idx in group:
            if cand_fam.lower() == key and Path(path).exists():
                return family, path, idx
    return family, font_file("bold" if bold else "sans"), 0


def font_family_for_ass(override: str | None = None) -> str:
    """Resolve a reliable installed font family name for libass subtitles."""
    if override:
        return override
    for path, family, _ in FONT_FAMILY_CANDIDATES["latin_bold"]:
        if Path(path).exists():
            return family
    return "Arial"


class Stopwatch:
    def __init__(self) -> None:
        self.t0 = time.time()
        self.parts: dict[str, float] = {}

    def lap(self, name: str):
        watch = self

        class _Lap:
            def __enter__(self_inner):
                self_inner.t = time.time()

            def __exit__(self_inner, *_):
                watch.parts[name] = watch.parts.get(name, 0.0) + time.time() - self_inner.t

        return _Lap()

    def total(self) -> float:
        return time.time() - self.t0
