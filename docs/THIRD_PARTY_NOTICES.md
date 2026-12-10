# Third-Party Licenses, Assets & Provenance Notices

`cliptorx` core source code is original MIT-licensed work written cleanly for the `cliptorx` project (see [`../LICENSE`](../LICENSE)).

## 1. Upstream Provenance & Exclusions
- `cliptorx` originated from an internal prototype (`stream-clips` / `StreamClips`) and was completely rewritten into a modular open-source package under `src/cliptorx/`.
- Unmigrated scratch directories (such as any local `StreamClips/` workspace folder, downloaded media, private transcripts, `.venv`, `profiles/`, and `brand-kits/`) are explicitly excluded by `.gitignore` and `scripts/package_release.py` so release archives remain clean and redistributable.

## 2. Fonts & Brand Icons Audit
- **Fonts:** `cliptorx` redistributes **zero third-party font files** in this repository or release ZIPs. At runtime, `common.font_file()` resolves existing system-installed fonts on the user's machine (e.g., Segoe UI / Arial on Windows, Liberation Sans / DejaVu Sans / Noto Sans on Linux, Helvetica Neue / SF Pro on macOS) or an explicit `--font` path provided by the user.
- **Platform Badges & Watermark Graphics:** `branding.py` (`_draw_platform_badge`) renders geometric vector-style shapes (rounded rectangles, play triangles, circles) directly via `Pillow` at runtime. Zero third-party logo SVGs/PNGs or trademarked brand asset files are bundled in the repository. Users supply their own channel logo files locally (`--logo`) when desired.
- **Subtitle Burn-In:** Captions are compiled locally into `.ass`, `.srt`, and `.vtt` text files (`subs.py`) and burned in at render time by user-installed `ffmpeg` / `libass`.

## 3. Python Dependencies Declared in `pyproject.toml`

Verify exact installed versions and upstream metadata anytime using `pip show <package>`.

| Package | Upstream Purpose | Typical License | Notes |
|---|---|---|---|
| `faster-whisper` | CTranslate2 Whisper speech-to-text | MIT | Local speech recognition & VAD |
| `ctranslate2` | Fast Transformer inference runtime | MIT | Loaded by `faster-whisper` |
| `numpy` | Numerical audio/frame array processing | BSD-3-Clause | Core math |
| `pillow` | Title cards, watermarks, CTA badges, review grids | MIT-CMU (HPND) | PNG overlays & JPG sheets |
| `opencv-python-headless` | Frame sampling, scene cuts, HUD/face detection | Apache-2.0 / MIT | Computer vision |
| `yt-dlp` | User-invoked stream & VOD ingestion | Unlicense | Optional remote ingestion |
| `pydantic` | `JobSpec` & `CreatorProfile` validation | MIT | Schema validation |
| `pyyaml` | YAML config loading/saving | MIT | Human-readable configs |
| `fastapi` *(optional `[web]`)* | Local Web Studio ASGI server | MIT | Disabled unless started |
| `uvicorn` *(optional `[web]`)* | ASGI server for Web Studio | BSD-3-Clause | Loopback `127.0.0.1` by default |
| `jinja2` *(optional `[web]`)* | Template support | BSD-3-Clause | Optional web extra |
| `python-multipart` *(optional `[web]`)* | Local uploads inside Web Studio | Apache-2.0 | Optional web extra |
| `pytest`, `httpx`, `ruff` *(optional `[dev]`)* | Test runner & linter | MIT / BSD-3 | Development tools |

## 4. External User-Installed Tools & Models
- **FFmpeg & FFprobe:** Invoked only as external user-installed CLI executables (`ffmpeg`, `ffprobe`) with argument-list subprocesses (never `shell=True`, never statically linked). Depending on your OS distribution or build source (`winget`, `brew`, `apt`), FFmpeg binary builds carry **LGPL v2.1+** or **GPL v2+/v3+**. When distributing only the `cliptorx` source ZIP, FFmpeg binaries are not bundled inside the archive.
- **YuNet Face Detection Model (`face_yunet.onnx`):** OpenCV Zoo YuNet weights (MIT License), optionally downloaded by the user into local cache (`CLIPTORX_MODELS_DIR`) when `cliptorx setup` runs.
- **Whisper Weights:** OpenAI Whisper / Systran CTranslate2 weights (MIT License), fetched locally into user cache on first transcription or during `cliptorx setup`.
