# cliptorx — Installation Profiles, Footprint & Recovery Guide

`cliptorx` installs locally without mandatory cloud accounts, subscriptions, API keys, or Windows administrator rights.

---

## 1. Installation Profiles

Pick only the components you need instead of pulling unnecessary optional packages or downloading every Whisper checkpoint upfront:

| Profile | Command (Windows) | Command (macOS / Linux) | Packages | Measured `.venv` Size | Measured Install Time |
|---|---|---|---:|---:|---:|
| **`core`** *(default)* | `.\install.ps1` | `./install.sh` | `42` | `481.6 MB` | `142.7s` *(cold build)* |
| **`studio`** | `.\install.ps1 -Profile studio` | `./install.sh --profile studio` | `53` | `488.3 MB` | `103.1s` |
| **`agent`** | `.\install.ps1 -Profile agent` | `./install.sh --profile agent` | `59` | `522.1 MB` | `111.1s` |
| **`advanced`** | `.\install.ps1 -Profile advanced` | `./install.sh --profile advanced` | core + `httpx` | ~`485 MB` *(derived)* | — |
| **`full`** | `.\install.ps1 -Profile full` | `./install.sh --profile full` | `68` | `528.0 MB` | `106.6s` |

*Measurements above come from actual isolated fresh virtual environment installs extracted from the release ZIP (`1.02 MB` source tree) on Windows 11, Python 3.14.4, warm wheel cache.*

### What Each Profile Includes
- **`core`:** CLI (`cliptorx`), FFmpeg rendering/effects, Faster-Whisper + CTranslate2, Hinglish captions, OpenCV vision/framing, multimodal highlights, creator profiles, brand kits, QA verification (`[web]` and `[agent]` omitted).
- **`studio`:** `core` + local FastAPI Web Studio (`uvicorn`, `jinja2`, `python-multipart`).
- **`agent`:** `core` + official `mcp` Python SDK (`mcp>=1.2,<3`, `pywin32`, `cryptography`) for local stdio MCP server integration (`cliptorx mcp`).
- **`advanced`:** `core` + optional HTTP client support for explicit external AI endpoints.
- **`full`:** `core` + `studio` + `advanced` + `agent`.

---

## 2. Optional Model & Tool Storage Estimates

By default, `install.ps1` and `install.sh` **do not** download Whisper weights unless you pass `-DownloadModels` / `--download-models` (models otherwise download cleanly on first transcription run):

- **Extracted source tree:** `1.02 MB`
- **Whisper `tiny` cache (observed on disk):** `149.16 MB` (`models--Systran--faster-whisper-tiny`)
- **Whisper `base` / `small` (downloaded on first `base` / `small` run):** ~`150 MB`–`500 MB` depending on quantization cache (`int8` / `float16`)
- **FFmpeg + FFprobe (user-installed binary):** ~`100 MB`–`180 MB` external to `.venv`

---

## 3. Non-Admin One-Command Setup

### Windows (PowerShell, standard user account)
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```
Add Web Studio or local MCP later anytime without re-creating `.venv`:
```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[studio,agent]"
```

### Linux & macOS
```bash
bash ./install.sh
```

---

## 4. Recovery for Common Failures

| Problem | Recovery Command (Non-Admin Compatible) |
|---|---|
| Missing Python 3.10–3.14 | Windows: `winget install Python.Python.3.12` · macOS: `brew install python@3.12` · Ubuntu: `sudo apt install python3 python3-venv` |
| Missing `ffmpeg` / `ffprobe` | Windows: `winget install Gyan.FFmpeg` · macOS: `brew install ffmpeg` · Ubuntu: `sudo apt install ffmpeg` |
| Missing `deno` / `node` (YouTube downloads) | Windows: `winget install DenoLand.Deno` · macOS: `brew install deno` (local `.mp4` files still work without Deno) |
| Pip wheel timeout / slow mirror | `.\.venv\Scripts\python.exe -m pip install --retries 15 --timeout 120 -e .` |
| Whisper download blocked or slow | Run on CPU tiny first (`--scan-model tiny --caption-model tiny`), or point `CLIPTORX_MODELS_DIR` to an offline cached directory |
| Read-only home directory or tight `C:` disk | Set `CLIPTORX_HOME=D:\CliptorxWorkspace` before running `cliptorx` |
