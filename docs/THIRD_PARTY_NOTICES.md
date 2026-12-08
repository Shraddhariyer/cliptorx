# Third-Party Licenses & Attributions

`myclip` itself is licensed under the **MIT License** (see [`../LICENSE`](../LICENSE)).

## Python Dependencies Declared in `pyproject.toml`

Verify exact installed versions and upstream metadata in your environment anytime using `pip show <package>`.

| Package | Upstream Purpose | Typical License | Notes |
|---|---|---|---|
| `faster-whisper` | CTranslate2 Whisper speech-to-text | MIT | Speech recognition & VAD |
| `ctranslate2` | Fast Transformer inference runtime | MIT | Loaded by `faster-whisper` |
| `numpy` | Numerical audio/frame array processing | BSD-3-Clause | Core math |
| `pillow` | Title cards, watermarks, CTA badges | MIT-CMU (HPND) | PNG overlays & thumbnails |
| `opencv-python-headless` | Frame sampling, scene cuts, face detection | Apache-2.0 / MIT | Computer vision |
| `yt-dlp` | Stream & VOD metadata/audio extraction | Unlicense | User-invoked ingestion |
| `pydantic` | `JobSpec` schema validation | MIT | Config & API models |
| `pyyaml` | YAML `JobSpec` loading/saving | MIT | Human-readable configs |
| `fastapi` *(optional `[web]`)* | Local Web Studio ASGI server | MIT | Disabled unless started |
| `uvicorn` *(optional `[web]`)* | ASGI server for Web Studio | BSD-3-Clause | Local loopback by default |
| `jinja2` *(optional `[web]`)* | Template support | BSD-3-Clause | Optional web extra |
| `python-multipart` *(optional `[web]`)* | Local file uploads in Studio | Apache-2.0 | Optional web extra |
| `pytest`, `httpx`, `ruff` *(optional `[dev]`)* | Test runner & linter | MIT / BSD-3 | Development tools |

## External User-Installed Tools & Models

- **FFmpeg & FFprobe:** Invoked as user-installed system executables (`ffmpeg`, `ffprobe`). Depending on your OS distribution or build configuration (`winget`, `brew`, `apt`), FFmpeg builds are distributed under **LGPL v2.1+** or **GPL v2+/v3+**. `myclip` invokes FFmpeg cleanly via CLI subprocesses rather than linking statically.
- **YuNet Face Detection Model (`face_yunet.onnx`):** OpenCV Zoo YuNet weights (MIT License), optionally fetched into `MYCLIP_MODELS_DIR`.
- **Whisper Model Weights:** OpenAI Whisper / Systran CTranslate2 converted weights (MIT License), fetched locally by Faster-Whisper on first use.
