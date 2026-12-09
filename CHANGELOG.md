# Changelog

All notable changes to `myclip` are documented in this file.

## [0.3.0b1] - 2026-12-09 — Public Beta Release Candidate

### Added
- **Portable Cross-Agent Skill Bundle (`skills.py`, `myclip skill`):**
  - Install, inspect status, check version compatibility, remove non-destructively (with `.bak` backups), or export standalone `myclip-skill-v<version>.zip` across 7 IDE agents (`antigravity`, `claude`, `codex`, `cursor`, `gemini`, `copilot`, `opencode`).
- **Optional Local Stdio MCP Server (`mcp_server.py`, `myclip mcp`):**
  - Exposes 15 workspace-confined tools over local stdio transport (`mcp>=1.2,<3`, `[agent]` extra), including async `start_clip_job` backed by SQLite state, without modifying or coupling core CLI dependencies.
- **Tiered Installation Profiles (`install.ps1`, `install.sh`, `setup_env.py`):**
  - Defaults to slim `core` (`481.6 MB` measured venv, 42 packages) with optional `studio`, `agent`, `advanced`, and `full` extras and opt-in `-DownloadModels` / `--download-models` (`149.16 MB` Whisper `tiny` snapshot), measured in `docs/INSTALLATION.md`.
- **Natural-Language Acceptance Suite & Beta Validation Report (`docs/BETA_VALIDATION.md`):**
  - Verified all 6 Section 6 creator prompt workflows end-to-end and inspected real SAPI speech + Whisper `tiny` + gaming HUD contact sheets; explicitly documents known beta UI limits and real creator-footage blockers.

### Fixed
- Resolved Windows `MAX_PATH` (`>=240` chars) `read_json`/`write_json` failures inside nested `.studio/` clip directories (`common._win_long`).
- Refined NL profile delta compiler (`schema.py`, `creator.py`) for multi-word clip queries, selective handle removal (`"remove Instagram ..."`), watermark scaling (`0.72` / `1.25`), and `quality_first` strict threshold gating.

## [0.3.0] - 2026-12-09 — Production Refinement, HUD Intelligence & Visual QA Loop

### Added
- **Creator Onboarding & Reusable Multi-Profiles (`creator.py`, `myclip onboard`, `myclip profile`):**
  - Save creator names, social handles, channel logo, default platforms, content mode, caption language, editing style, clip durations, and watermark placement locally under `DATA_DIR/profiles/` (excluded from Git and release ZIPs).
  - Supports natural-language profile delta prompts (`"Use my usual gaming style"`, `"Use my YouTube branding but remove Instagram from this clip"`, `"Make these clips more cinematic than usual"`, `"Keep the same caption style as my previous project"`).
- **Coherent Editing Styles & Editing Decision Lists (`editing.py`, `effects.py`):**
  - Added 10 structured editing styles (`viral_gaming`, `clean_gaming`, `cinematic`, `podcast`, `educational`, `storytelling`, `funny_moments`, `minimal`, `high_energy`, `custom`), lower-thirds, freeze-moment hold helper, restrained zoom spacing, and per-clip `edl.json` audit logs.
- **Gaming HUD Intelligence & Animated Watermarks (`frame.py`, `branding.py`):**
  - Added static/edge HUD corner detection (`detect_hud_zones`), game presets (`valorant`, `cs2`, `bgmi`, `gta`, `minecraft`), bottom facecam `stack_bottom`, full-width minimap-safe `pip` overlay, face/HUD-aware watermark relocation (`avoid_rects`), and fade-animated/timed watermarks (`watermark_mode=persistent|animated|timed`).
- **Quality-First Highlight Selection (`highlights.py`):**
  - Enforced strict `min_score` gating with `quality_mode=quality_first|quantity_first`, transparent `shortfall_notice`, question/setup boundary preservation, lexical Jaccard deduplication, and distinct `editorial_score` vs `technical_qa_score`.
- **Transcription, Hinglish & Caption Collision Polish (`transcribe.py`, `subs.py`):**
  - Expanded Hinglish irregular lexicon & gaming/Indic vocabularies (BGMI, Free Fire, Tanglish, Marathi, Bengali), conservative punctuation/casing restoration, `low_confidence_review.json`, `resolve_safe_cap_y`, and `checks/*_captions.jpg` contact sheets.
- **Visual QA Review Loop & Publish Outputs (`review.py`, `myclip review`):**
  - Generates per-clip `review/<clip_id>/` contact sheets (`frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, `watermark_preview.jpg`), deterministic/heuristic diagnosis fallback, and bounded fix re-renders (`max_attempts=2`).
  - Bundles publish-ready outputs cleanly in `publish/<clip>/` (`final.mp4`, optional `clean.mp4`, `thumbnail.jpg`, `captions.srt`, `metadata.json`, `caption.txt`), plus `PROJECT_SUMMARY.md` and redacted `job_resolved.yaml`.

### Fixed & Audited
- Fixed portrait-to-landscape crop aspect distortion in `frame.crop_graph` & `blur_graph`, `peak_dbfs is None` comparison crash in QA retries, VFR framerate clamp + `-fps_mode cfr`, subtitle metadata preservation across jump cuts, `write_srt`/`write_vtt` parent dir creation, Windows `MAX_PATH` publish copies, and removed developer-local paths from Web Studio HTML & docs.
- Enriched static `website/` with interactive layout/caption before-and-after demos, honest observed benchmarks, 3-step install guide, and zero-server-upload disclosure.

## [0.2.0] - 2026-12-08 — Agent-First & Production Toolkit Overhaul

### Added
- **Agent-First Architecture & Validation:**
  - Versioned Pydantic `JobSpec` (`schema.py`) supporting YAML/JSON job configs, natural-language compilation (`--prompt`), `--dry-run`, `--save-job`, `--json`, and streaming `--jsonl-events`.
  - Hardware profiler (`hardware.py`) and JSON diagnostics (`myclip doctor --json`, `myclip status --json`).
  - Canonical AI agent guide (`docs/AGENT_GUIDE.md`) plus entry points for Antigravity, Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot, and OpenCode.
  - One-command cross-platform installers (`install.ps1`, `install.sh`, `myclip setup --verify-smoke`).
- **Ingestion & Advanced Transcription:**
  - Multi-track OBS audio stream probing/selection (`--audio-track`), directory & multi-file batch expansion, SHA-256/stat source fingerprinting, integrity checks, and silent video grace.
  - Acoustic speaker diarization (`--diarize`), speaker-colored captions (`--speaker-colors`), dual-language translated subtitles (`--dual-subs`), low-confidence tracking, domain vocabularies, and raw unedited `transcript_raw.json` preservation.
  - New `cinematic` caption preset and keyword emphasis.
- **Multimodal Highlights & Content Profiles:**
  - Visual activity analyzer (`vision.py`: motion intensity, scene cuts, gaming/sports HUD deltas).
  - 11 content profiles (`profiles.py`: Gaming, Podcast, Interview, Educational, Tutorial, Vlog, Cinematic, Sports, Reaction, Livestream, General).
  - Semantic focus search, transparent `score_breakdown` explanations, and dialogue-free visual highlight selection.
- **Editing Effects, Creator Branding & Platform Exports:**
  - FFmpeg color presets, fade in/out, animated bottom progress bar, speed ramps, audio denoiser/compressor, sidechain BGM ducking, profanity audio muting + caption masking, and intro/outro concat stitching (`effects.py`).
  - Multi-handle vector badge watermarks (YouTube, Instagram, TikTok, Twitch, Kick), custom logo overlays, caption/seam collision avoidance, and CTA end-cards (`branding.py`).
  - Platform export profiles (`exports.py`), `clean/<id>.mp4` overlay-free masters, `.jpg` thumbnails, and social metadata packages (`packages/<id>.json`).
- **QA Verifier, SQLite Store, Web Studio & Optional Live Clipping:**
  - Automated post-render QA (`qa.py`, `quality-report.json`: resolution, A/V skew, `ebur128` LUFS loudness & peak clipping, black frames, prolonged silences, subtitle overlap/bounds, source immutability, auto-retry hook).
  - Local SQLite persistence & stage checkpointing (`store.py`, `myclip resume`, `myclip cancel`).
  - Web Studio upgrades (`web/app.py`, `index.html`): non-destructive boundary trimming/reset, caption undo/redo history, Brand Kit CRUD UI, QA report viewer, batch re-render, and job cancellation.
  - Optional live rolling ring-buffer & OBS folder watcher (`live.py`, `myclip live`).
- **Static Website & Release Distribution:**
  - Zero-backend static showcase site (`website/`) and reproducible release ZIP bundler (`scripts/package_release.py`).

### Security
- Added `security.py` with SSRF URL validation, path-traversal confinement, CLI flag-injection guards, CSRF origin middleware, upload limits, and untrusted-transcript prompt sandboxing.

## [0.1.0] - Initial `myclip` Package Migration
- Migrated legacy script into `src/myclip/` package with Whisper captions, smart framing, and initial Web Studio.
