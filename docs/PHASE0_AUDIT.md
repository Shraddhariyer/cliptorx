# Phase 0 — Evidence-Based Implementation Audit

> **Historical record (pre-rename):** this document was written when the project was named `myclip` (releases up to `v0.3.0b3`). The project is now **Cliptorx** (`cliptorx` package/CLI, `v0.3.0b4`+). Command names, paths, and environment variables below reflect the `myclip` era; see [CHANGELOG.md](../CHANGELOG.md) for the rename and the non-destructive migration (`cliptorx migrate`).


**Date:** 2026-12-08  
**Branch:** `feature/agent-first-myclip`  
**Verified Environment:** Windows 11 (`10.0.26300`), Python `3.14.4`, FFmpeg `9.1-full_build-www.gyan.dev`, 8 CPU cores, `12.6 GB` RAM, `104.6 GB` free disk, hardware encoders `h264_qsv` (OK), `h264_mf` (OK), `libx264` (OK), CPU-only (`CUDA 0`).

---

## 1. Dependency & Python 3.14 Compatibility Audit

### Observed Results
- An isolated virtual environment (`./.venv`) was created with **Python 3.14.4**.
- Installed `pip install -e ".[all]" pyyaml ruff` cleanly with **zero wheel build failures**:
  - `faster-whisper==1.2.1`
  - `ctranslate2==4.9.2` (`cp314-win_amd64`)
  - `onnxruntime==1.32.0` (`cp314-win_amd64`)
  - `av==19.0.2` (`cp312-abi3-win_amd64`)
  - `opencv-python-headless==5.1.0.95`
  - `yt-dlp==2026.12.6` + `yt-dlp-ejs==0.9.0`
  - `fastapi==0.165.2`, `uvicorn==0.56.0`, `pydantic==2.14.4`, `pyyaml==6.0.4`
  - `pytest==9.2.0`, `ruff==0.17.6`
- Note: System `py -0p` listed `C:\Python313\python.exe`, which points to a missing binary on disk. Python `3.14.4` is the active interpreter; `requires-python = ">=3.10,<3.15"` is verified against PyPI wheel availability (`3.10–3.14`).
- Live `WhisperModel("tiny", device="cpu", compute_type="int8")` downloaded and transcribed synthesized English speech (`tests/fixtures/speech_en.wav`) accurately word-for-word with word timestamps and probabilities (`lang=en`, 14 words).
- Live `discover.youtube("Valorant", "week", limit=2)` via `yt-dlp` returned valid live search metadata (`2` entries).

---

## 2. Repository & Packaging Defects Found

1. **Case-Insensitive `.gitignore` Exclusion Bug (Fixed):** `MyClip/` in `.gitignore` matched `src/myclip/` and `.agents/skills/myclip/` on Windows (`core.ignorecase=true`), causing `git add -A` to omit the entire package source directory. Fixed by anchoring workspace paths (`/MyClip/`, `/StreamClips/`, `/workspace/`, `/output/`, `/.myclip/`).
2. **Unactivated Venv Tool Discovery (`common.py`, Fixed):** Running `.venv/Scripts/myclip.exe doctor` without activating `.venv` reported `MISSING yt-dlp` because `Path(sys.executable).parent` wasn't added to `PATH`. Fixed in `_add_winget_to_path()`.
3. **Read-Only Home Sandbox Crash (`common.py`):** `MODELS_DIR` hardcoded `Path.home() / ".myclip" / "models"` without `MYCLIP_MODELS_DIR` override or writable fallback (`DATA_DIR / "models"`), failing with `PermissionError` in workspace-restricted sandboxes.
4. **Lint Issues (`ruff check`, Fixed):** 4 minor unused-import / import-order errors in `config.py`, `subs.py`, `web/app.py`.

---

## 3. Security & Reliability Audit Findings

1. **CLI Argument Injection (`media.py`, `discover.py`, `transcribe.py`):** `yt-dlp` invocations passed user-supplied URLs without `--` separator or scheme validation; inputs starting with `-` could be interpreted as `yt-dlp` flags.
2. **SSRF Risk (`media.py`, `web/app.py`):** Remote URL inputs lacked scheme (`http`/`https`) and private/loopback/link-local IP filtering.
3. **Web Studio CSRF & Upload Hardening (`web/app.py`):**
   - No `Origin`/`Host` validation on state-changing endpoints (`POST`, `PUT`, `DELETE`).
   - `/api/upload` accepted unbounded file sizes and arbitrary file extensions.
   - `clip_id` lacked strict character allowlist validation before joining `.studio` paths.
   - Legacy `~/StreamClips` auto-scanning occurred unconditionally even when pointing at an isolated `data_dir`.
4. **Prompt Injection Boundary (`highlights.py`, `brains.py`):** Transcripts were embedded in AI prompts without explicit untrusted-data framing or strict output schema validation.
5. **Silent/Video-Only Clip Rejection (`transcribe.py`):** `scan()` raised `Problem("no speech was found...")` on silent/music/gameplay-only videos instead of returning empty speech + visual/audio signals.
6. **Hardware Encoder Detection (`produce.py`):** `video_encoder(fast=True)` omitted `h264_mf` (verified working on Windows alongside `h264_qsv`).

---

## 4. Capability Matrix (Baseline vs. Target)

| Area | Baseline Status | Gaps to Close |
|---|---|---|
| Installers & Docs | `pyproject.toml`, `setup_env.py`, `README.md`, `SKILL.md` | `install.ps1`, `install.sh`, `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`/`.cursor`/Copilot docs, hardware profile check, `myclip doctor --json` |
| Job Spec & CLI | Argparse CLI (`find`, `clip`, `studio`, `rerender`, `doctor`, `setup`) | Versioned Pydantic `JobSpec` (JSON/YAML), `--json` machine output, `analyze`, `run`, `render`, `validate`, `resume`, `status`, `brand` |
| Ingestion | Local files + `yt-dlp` URLs | Directories, multi-video batch, multi-audio-track selection, fingerprinting, duplicate detection, corruption check |
| Transcription | Faster-Whisper + Hinglish Romanization + token cleanup + glossary | Speaker diarization/labels, confidence metadata, translation/dual-language captions, Indian languages (`mr`,`ta`,`te`,`bn`), real audio tests |
| Highlights | Volume spikes + chat spikes + WPM + LLM/heuristic | Visual motion/scene detector, gaming HUD/event signals, silent-clip support, content profiles (`gaming`,`podcast`,...), explainable scoring, semantic search |
| Video/Audio Editing | `stack`/`crop`/`duo`/`blur`, 5 ASS presets, `punch_zoom`, `jump_cuts`, `loudnorm` | Smooth zooms, speed ramps, freeze frames, color correction, fades, progress bar, sidechain music ducking, profanity muting, intro/outro, dual-language/speaker captions |
| Branding & Exports | Single text watermark + title bar | Full `BrandConfig` kits, YouTube+Instagram multi-handles, logo overlays, CTA, collision avoidance, platform profiles + clean-no-caption export |
| QA & Persistence | None (`clips.json` + in-memory Studio jobs) | SQLite job persistence, checkpointing/resume, automated post-render QA (`quality-report.json`), retry on recoverable failures |
| Web Studio | Library, Discover, Upload, Word Editor, Visual Cam Box, Settings | Timeline/boundary editor, undo/redo, brand kit UI, QA report viewer, CSRF/upload security |
| Live & Distribution | None | Optional OBS/rolling-buffer live mode, static website, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, release ZIP + checksums |
