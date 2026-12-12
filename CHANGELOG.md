# Changelog

All notable changes to `cliptorx` are documented in this file.

## [0.3.0b7] - 2026-12-12 — Self-Contained Creator Skill, Multilingual Shaping & Caption-Assisted Pipeline (tag `v0.3.0-beta.7`)

### Fixed
- **Self-contained creator skill ZIP:** `cliptorx-skill-v0.3.0b7.zip` bundles the full Cliptorx processing engine alongside `SKILL.md` so AI coding agents recognize and run Cliptorx directly without manual CLI commands.
- **Multilingual Unicode shaping & typography:** Unified Pillow/libass font measurement (`resolve_font_spec`), forced `Spacing=0` for complex/Indic scripts (eliminating Devanagari dotted-circle `◌` artifacts), added Indic danda `।` phrase breaking, and raised `minimal`/`cinematic` font size floors.
- **Subject framing & YuNet auto-download:** Auto-downloads `face_yunet.onnx` (~230 KB) during setup and on first framing use, and tracks moving performers across profile turns for portrait cropping.
- **Public caption-assisted & supplied-highlights pipeline:** Added `--captions`, `--highlights`, `--snap-highlights`, and `--tx-strategy` (`auto | captions_assist | audio`) to `cliptorx clip` / `analyze` / `resume`, with non-fatal remote caption fallback and sparse local-caption fallback.
- **Interrupted job recovery & cross-drive exports:** Reconciles dead/stale running jobs to `interrupted` with cached block reuse on resume, exports audio at 48 kHz, and uses `shutil.move` for cross-drive output paths.

## [0.3.0b6] - 2026-12-11 — GNU AGPL-3.0 License & No-Code Creator Experience (tag `v0.3.0-beta.6`)

### Changed
- **License updated to GNU AGPL-3.0:** Replaced `LICENSE` with the official GNU Affero General Public License v3.0 text (`AGPL-3.0-only`). Generated videos, captions, thumbnails, and creator-owned outputs are explicitly excluded from AGPL-3.0, and prior releases (`<= v0.3.0-beta.5`) remain under their original MIT license.
- **No-code creator onboarding:** Simplified primary onboarding to `"Install Cliptorx."` with human-friendly progress updates, smart error recovery, and the streamlined Creator Welcome.

## [0.3.0b5] - 2026-12-11 — Creator-First Agent Onboarding (tag `v0.3.0-beta.5`)

### Changed
- **Creator-first agent onboarding:** Updated `docs/AGENT_GUIDE.md`, `.agents/skills/cliptorx/SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/cliptorx.mdc`, `.github/copilot-instructions.md`, and `README.md` so AI agents handle installation internally, verify with `cliptorx doctor --json` + `cliptorx setup --verify-smoke`, and transition directly into the Creator Welcome without CLI/venv jargon.
- Documented agent-assisted trending content discovery (prioritizing public-domain/CC/authorized footage with graceful fallback when browsing is unavailable), zero-config `--mode auto` defaults, zero-highlight recovery guidance, and conversational post-processing summaries.

## [0.3.0b4] - 2026-12-10 — Rebrand to Cliptorx (First Public Beta, tag `v0.3.0-beta.4`)

### Changed
- **Project renamed from `myclip` to Cliptorx** — *Raw footage. Refined stories.* Python package `cliptorx`, CLI `cliptorx`, MCP server `cliptorx-mcp` (also `cliptorx mcp`), agent skill `cliptorx`, environment variables `CLIPTORX_*` (legacy `MYCLIP_*` still honored), default data directory `~/Cliptorx`, models cache `~/.cliptorx/models` (legacy `~/.myclip/models` still read), job database `cliptorx.db`.
- New brand identity (SVG logo, icon, favicon, social preview, README banner) and a rebuilt static landing page with GitHub-Pages-ready relative asset paths.
- CI now runs Ruff + pytest on Ubuntu and Windows; added GitHub Pages deployment and prerelease-aware release workflows.

### Added
- `cliptorx migrate [--from DIR] [--to DIR] [--dry-run]` and automatic non-destructive migration of legacy `settings.json`, creator profiles, brand kits, watchlist, and `myclip.db` (copied via SQLite backup API; originals are never deleted or overwritten). Tests: `tests/test_cliptorx_migration.py`.
- `cliptorx --version`.

### Fixed
- Review contact sheets and publish packages now refresh after natural-language refinement; `--prompt` merges cleanly with explicit flags such as `--extend`; `export_clean` persisted in clip studio metadata.
- Git history scrubbed of local filesystem paths and personal sample handles before first public push.

## [0.3.0b3] - 2026-12-10 — Real-World Customer Acceptance Validation & Refinement Fixes

### Fixed
- **Post-render natural-language refinements (`src/myclip/produce.py`, `src/myclip/review.py`, `src/myclip/cli.py`, `src/myclip/mcp_server.py`)**: Preserved up to 8 seconds of trailing lookahead source headroom in `.studio/<clip>/src.mp4` for genuine clip extensions; persisted `bgm`, `cap_size`, `editing_style`, `preserve_full_frame`, `social_handles`, and `export_clean` in clip studio metadata; added natural-language post-render refinement parsing (`--prompt` on `myclip rerender`, `myclip review`, and MCP `edit_and_rerender_clip`) plus low-score clip pruning (`prune_clips`); merged explicit CLI flags (`--extend`, `--watermark-pos`, etc.) cleanly when combined with `--prompt`; and regenerated per-clip `review/` contact sheets and `publish/` folders automatically after refinement.
- **Spoken vs. silent highlight weighting (`src/myclip/highlights.py`)**: Prevented visual-only silent credit/fade windows from outscoring real spoken dialogue in interviews, podcasts, lectures, and predominantly spoken videos while preserving visual-only selection for genuinely silent footage.
- **Hinglish / code-switched Whisper fallback (`src/myclip/transcribe.py`)**: Added automatic `language=None` code-switching retry when forced `hi` returns near-zero words on audible Indian-English/mixed speech, and stripped bare punctuation-only Whisper tokens.
- **Non-gaming human framing guard (`src/myclip/frame.py`)**: Prevented upper-frame human subjects in medium/wide interviews, podcasts, lectures, and general videos from triggering gaming facecam `stack` split-screen layouts.
- **Category-accurate visual fallback titles & acronyms (`src/myclip/highlights.py`)**: Restricted `"Action & HUD Sequence"` fallback titles to gaming/action modes, cleaned `_`/`-` separators in topic labels (`Product Review`), and preserved uppercase acronyms (`FBI`, `AI`, `API`, `NASA`, `HUD`).

### Verified
- Executed end-to-end clean-room customer-journey validation across 10 authorized CC/Public-Domain videos (39.2m Stanford lecture, 12.6m FBI podcast + interrupted `myclip resume`, 1080p Estonian interview, portrait multilingual speech, 720p & 8K `7680x4320` gameplay, 1080p product demo, multi-file NASA vlogs, and 15m `320x240` video) with `10/10` source SHA-256 immutability verified (`docs/REAL_WORLD_ACCEPTANCE.md`).

## [0.3.0b2] - 2026-12-10 — Visual Collision Fixes, Universal Video Intelligence & Release Polish

### Added & Changed (Universal Video Repositioning)
- **General-Purpose 19-Category Intelligence (`profiles.py`, `vision.py`, `pipeline.py`, `frame.py`, `docs/CONTENT_CATEGORIES.md`):**
  - Expanded unified `ContentProfile` taxonomy to Podcasts, Interviews, Educational, Tutorials, Webinars, Presentations, Vlogs, Travel, Comedy, Storytelling, Business/Marketing, Product Reviews, Fitness, Cooking, Sports, News/Discussions, Gaming, Livestreams, and Reaction.
  - Upgraded `detect_content_mode(...)` with audio, visual (`hud_activity` in `auto` mode), speaker/face structure, and transcript cue fusion that falls back conservatively to `general` rather than assuming gaming.
  - Added full-frame `preserve_full_frame` handling (`layout: blur`) in `frame.plan()` and `EditingConfig` so fitness posture, cooking hands, product demos, and lecture slides remain uncropped by default.
- **Content-Aware Highlight Scoring (`highlights.py`):**
  - Upgraded `heuristic_pick(...)` and `tidy(...)` to reward discourse cues (`_DISCOURSE_WORDS`), `profile_keywords`, lexical richness, preceding Q&A setup sentences, and dialogue-free visual demonstration moments in mixed timelines (`tests/test_general_purpose_engine.py`).
- **Adaptive Prompt Compilation & Neutral Onboarding (`schema.py`, `creator.py`, `cli.py`, `mcp_server.py`):**
  - Generalized `CreatorProfile`, CLI `onboard`, and MCP `onboard_creator` defaults to `auto` / `custom` / `pill` with optional `default_aspect`, `default_bgm`, `default_bgm_db`, and `min_score` overrides; fixed negative cut phrasing (`"without cutting ..."`), `"minimal captions"` priority over cinematic presets, and `"usual branding"` scoping.
  - Repositioned static `website/`, `README.md`, `docs/AGENT_GUIDE.md`, and `.agents/skills/myclip/` equally around universal creators (`local_test_media/<category>/` directories excluded from Git and release ZIPs).

### Fixed
- **Unified Overlay Collision Engine (`branding.py`, `titlecard.py`, `frame.py`, `produce.py`):**
  - Replaced independent overlay anchoring with unified layout-aware geometry solving (`resolve_title_placement`, `resolve_watermark_placement`, `resolve_lower_third_placement`, `resolve_cta_placement`) protecting PiP facecam boxes, mapped canvas HUD corners, caption bands, progress bars, and platform UI safe zones; automatically relocates, compacts, or omits conflicting optional overlays and logs exact coordinates/actions to `edl.json`.
- **Accurate Source Timestamps & Resume Restoration (`pipeline.py`, `review.py`, `cli.py`, `produce.py`):**
  - Eliminated `(0:00:00 -> 0:00:00)` resets in `PROJECT_SUMMARY.md` during post-run `myclip review`, `apply_review_adjustments`, and `rerender_clip`, while displaying original clip `Source Range` distinctly from edited output duration after jump cuts or trims.
  - Restored original output folders and runtime data directory during `myclip resume`.
- **Meaningful Offline Clip Titles & Deduplication (`highlights.py`, `review.py`):**
  - Replaced generic `<folder> INSANE GAMING moment` repeats with clause/hook extraction from actual dialogue or factual signal/timestamp phrasing (`generate_clip_title`) plus project-wide deduplication (`dedupe_clip_titles`).
- **Editing Effect Audit Closures (`schema.py`, `config.py`, `produce.py`, `editing.py`):**
  - Wired `freeze_frames` / `freeze_hold_sec`, `slow_motion` / `speed_factor`, `cta_placement`, `audio_denoise`, `audio_compress`, and `bgm_ducking` into `JobSpec` and FFmpeg rendering.
  - Fixed subtitle/caption timestamp drift (`.ass`, `.srt`, `.vtt`) under `speed_factor != 1.0` and `freeze_frames`, and bundled `platform_exports` into `publish/<clip>/platforms/`.
- **Natural-Language & Privacy Hygiene (`schema.py`, `.gitignore`, `scripts/package_release.py`):**
  - Improved `preserve_hud` matching (`"preserve important gameplay elements"`) and multi-platform prompt expansion (`"YouTube Shorts and Instagram Reels"`). Added `local_test_media/` exclusion to `.gitignore` and release packager.
  - Finalized static landing page (`website/index.html`) with 6-step creator guide and two download options (`myclip-v0.3.0b2.zip` and `myclip-skill-v0.3.0b2.zip`).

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
