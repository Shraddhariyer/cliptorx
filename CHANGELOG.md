# Changelog

All notable changes to `myclip` are documented in this file.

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
