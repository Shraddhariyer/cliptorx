# myclip Feature & Phase Tracker

> **Historical record (pre-rename):** this document was written when the project was named `myclip` (releases up to `v0.3.0b3`). The project is now **Cliptorx** (`cliptorx` package/CLI, `v0.3.0b4`+). Command names, paths, and environment variables below reflect the `myclip` era; see [CHANGELOG.md](../CHANGELOG.md) for the rename and the non-destructive migration (`cliptorx migrate`).


Legend: `[x]` Done & Verified · `[-]` In Progress · `[ ]` Planned

## Phase 0 — Existing Foundation Audit & Verification Gaps
- [x] Inspect complete repository (`src/myclip`, `tests`, `.github`, `.agents`, docs)
- [x] Fix case-insensitive `.gitignore` bug (`MyClip/` excluding `src/myclip/`)
- [x] Initialize Git repository & branch `feature/agent-first-myclip`
- [x] Verify Python `3.14.4` isolated `.venv` + `faster-whisper`, `ctranslate2`, `onnxruntime`, `av`, `yt-dlp`, `fastapi`, `uvicorn`, `pyyaml`
- [x] Fix unactivated `.venv` binary `PATH` lookup (`yt-dlp` in `doctor`) & lint issues
- [x] Verify real Faster-Whisper inference on spoken audio (`tests/fixtures/speech_en.wav`)
- [x] Verify real `yt-dlp` YouTube discovery call
- [x] Add `MYCLIP_MODELS_DIR` / writable fallback in `common.py`
- [x] Harden SSRF, CLI `--` injection, upload limits, CSRF origin checks (`security.py`, `web/app.py`, `media.py`, `discover.py`)
- [x] Add `tests/test_security.py` and `tests/test_whisper_live.py` + run full verification & commit Phase 0

## Phase 1 — Agent-First Foundation
- [x] Hardware detector module (`hardware.py`: CPU, RAM, VRAM, GPU, FFmpeg encoders including `h264_qsv`/`h264_mf`/`h264_nvenc`/`h264_videotoolbox`/`h264_amf`, storage)
- [x] Versioned Pydantic `JobSpec` (`schema.py`: JSON/YAML load/validate, natural-language-to-JobSpec planner)
- [x] Machine-readable CLI (`--json` output, structured progress events, `analyze`, `run`, `render`, `validate`, `status`, `brand` commands)
- [x] Cross-platform installers (`install.ps1`, `install.sh`) + `myclip setup` / `myclip doctor` upgrades
- [x] Canonical agent documentation (`docs/AGENT_GUIDE.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/myclip.mdc`, `.github/copilot-instructions.md`, `.agents/skills/myclip/SKILL.md`)

## Phase 2 — Advanced Transcription & Captions
- [x] Confidence tagging, speaker diarization / energy-turn speaker labels, punctuation restoration improvements
- [x] Multi-language support (`en`, `hi`, `hinglish`, `mr`, `ta`, `te`, `bn`, ...) + translation & dual-language captions
- [x] Expanded caption styles (`cinematic`, speaker colors, keyword highlight, custom fonts, platform-safe zones)
- [x] Multi-track OBS ingestion, directory/dedup expansion, silent-video grace, and Phase 2 tests

## Phase 3 — Multimodal Highlight Detection, Profiles & AI Director
- [x] Visual analysis (scene changes, motion intensity, face emotion/activity spikes)
- [x] Gaming analysis (configurable HUD/scoreboard/action change signals, no-dialogue visual clip support)
- [x] Content profiles (`gaming`, `podcast`, `interview`, `educational`, `tutorial`, `vlog`, `cinematic`, `sports`, `reaction`, `livestream`, `general`, `auto`)
- [x] Natural-language AI Clip Director & semantic transcript search + explainable multi-factor scoring

## Phase 4 — Editing Engine, Creator Branding & Platform Exports
- [x] Extended FFmpeg effects (speed ramps, smooth zooms, freeze frames, fades, color correction, progress bar, timed text/image overlays, lower thirds, intro/outro) — `effects.py`, `produce.py`
- [x] Audio mastering upgrades (sidechain ducking, compression, noise reduction, profanity muting, clipping check) — `effects.py`, `produce.py`
- [x] Creator Brand Kits (YouTube + Instagram + TikTok + Twitch + Kick handles, logos, custom watermarks, CTA, collision avoidance) — `branding.py`, `cli.py`, `produce.py`
- [x] Platform export profiles (`youtube_shorts`, `instagram_reels`, `tiktok`, `facebook_reels`, `youtube_landscape`, `custom`) + `clean/<id>.mp4` + thumbnail + social package — `exports.py`, `produce.py` (verified: `ruff check` clean; `pytest -v` 59 passed, 1 sandbox-skipped live whisper test)

## Phase 5 — Quality Assurance, Persistence & Reliability
- [x] SQLite job store & checkpointing with resume and cancellation (`store.py`, `pipeline.py`, `cli.py`: `status`, `resume`, `cancel`)
- [x] Automated post-render QA verifier (`qa.py`, `quality-report.json`: duration, A/V sync, loudness `ebur128`, black frames, silent spans, caption overlap/bounds, source fingerprint integrity check, auto-retry hook; verified `62 passed, 1 skipped`)

## Phase 6 — Local Web Studio Upgrades
- [x] Timeline/clip boundary adjustment (non-destructive `src.orig.mp4` trim + reset), undo/redo caption history, brand kit CRUD manager, QA report viewer, batch re-render, and job cancellation (`web/app.py`, `web/templates/index.html`; verified `63 passed, 1 skipped`)

## Phase 7 — Optional Live Stream Clipping
- [x] Rolling FFmpeg capture ring buffer, OBS directory watcher, audio spike & hotkey/trigger-file capture, incremental transcription & instant clip rendering (`live.py`, `cli.py` `myclip live`, `tests/test_phase7_live.py`; `ruff` clean, `2 passed`)

## Phase 8 — Public Distribution & Static Website
- [x] Static creator-aesthetic website (`website/index.html`, `styles.css`, `app.js`: caption preset previewer, agent docs, copy-paste install)
- [x] Complete OSS governance & docs (`SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `docs/AGENT_GUIDE.md`, `.github/ISSUE_TEMPLATE/`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/workflows/release.yml`)
- [x] License & attribution audit (`docs/THIRD_PARTY_NOTICES.md`), reproducible release ZIP builder (`scripts/package_release.py` -> `dist/myclip-v0.2.0.zip` + SHA256), and clean extracted-ZIP end-to-end verification (`doctor --json`, real Whisper `clip --prompt`, `validate --json` score `100.0`)
