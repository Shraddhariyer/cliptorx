# myclip v0.3.0 — Independent Implementation & Production Readiness Audit

> **Historical record (pre-rename):** this document was written when the project was named `myclip` (releases up to `v0.3.0b3`). The project is now **Cliptorx** (`cliptorx` package/CLI, `v0.3.0b4`+). Command names, paths, and environment variables below reflect the `myclip` era; see [CHANGELOG.md](../CHANGELOG.md) for the rename and the non-destructive migration (`cliptorx migrate`).


**Audit Date:** 2026-12-09  
**Branch:** `feature/agent-first-myclip` (`v0.2.0` baseline at `c3a0f3a`)  
**Audited Host Environment:** Windows 11 (`10.0.26300`), Python `3.14.4`, FFmpeg `9.1`, 8 CPU cores, `12.6 GB` RAM, CPU-only (`cuda_devices: 0`), encoders `h264_qsv`, `h264_mf`, `libx264`.  
**Offline Cached Assets Found:** Whisper `tiny` (`%USERPROFILE%\.myclip\models\whisper`), Windows SAPI TTS (`Microsoft David Desktop`, `Microsoft Zira Desktop`). No pre-existing long real streams or GPU hardware present locally.

---

## 1. Independent Audit Classification Matrix

| Capability Area | Classification | Evidence & Honest Verification Gaps |
|---|---|---|
| Core package, `.gitignore`, CLI entrypoint, env PATH | **Fully functional and verified** | Installed cleanly in `.venv` on Python `3.14.4`; 67 unit/integration tests pass in sandbox. |
| Security helpers (`security.py`: SSRF, upload/ID validation, path traversal, Origin CSRF) | **Fully functional and verified** | 14 unit tests in `test_security.py` + ASGI CSRF `403` check verified. Need audit of temp-file & symlink edge cases + paths with spaces/non-ASCII. |
| Hardware profiler (`hardware.py`) & `JobSpec` (`schema.py`) | **Fully functional and verified** | Real CPU/RAM/disk/encoder probing works; YAML/JSON validation & `--prompt` compilation tested. |
| Remote ingestion (`yt-dlp` metadata & discovery) | **Implemented but insufficiently verified** | Live search returned 2 metadata entries; live full VOD/Livestream download, Kick/Twitch/age-restricted/cookies & resumable partial recovery not verified offline. |
| Local media ingestion & multi-track / silent video slicing (`media.py`) | **Implemented but insufficiently verified** | Synthetic multi-track + silent 2s video tested; VFR recordings, portrait-to-landscape `crop` scaling, corrupted partial frames, and spaced/non-ASCII paths need fixes & real runs. |
| Transcription engine (`transcribe.py`: Whisper, Hinglish, diarization, dual-language) | **Partially implemented** | Contraction merge, clean loops, glossary, sequence align, acoustic diarization & 1 real English 3s `speech_en.wav` run pass. Hinglish (`~95` word dict) & multi-language / Tamil-English / overlapping / noisy / rapid speech lack real Whisper audio verification. |
| Subtitle engine (`subs.py`: 6 presets, SRT/VTT, non-overlap, wrap) | **Fully functional (rendering) / Partially verified (collision)** | Zero-overlap & FFmpeg `libass` burn-in tested on short clips. Lacks caption collision detection against faces/HUDs/watermarks and caption inspection contact sheets. |
| Smart framing (`frame.py`: blur, stack, crop, duo, punch zoom) | **Partially implemented / Defect found** | **Bug found:** `crop_graph()` hardcodes `crop={cw}:{even(sh)}` which vertically stretches portrait sources targeting `16:9`. Gaming lacks bottom facecam, Picture-in-Picture, HUD/minimap/scoreboard/kill-feed protection, and game presets. |
| Highlight selection (`highlights.py`, `profiles.py`, `vision.py`) | **Partially implemented / Design gap** | **Gap found:** `pick()` lowers threshold down to `min_score=1` in heuristic mode to force clip counts (`quality-first` violated). Missing explicit setup/payoff extension, semantic topic deduplication, and quality shortfall reporting. |
| Editing engine (`effects.py`, `produce.py`) | **Partially implemented (over-claimed in tracker)** | Previous Phase 4 tracker marked freeze frames, replays, transitions, lower thirds & timed overlays complete, but `effects.py` only has `color_filter`, `fade_video_filter`, `speed_ramp_filter`, `progress_bar_filter`, `build_audio_chain`, and `stitch_intro_outro`. Missing coherent Editing Styles & Editing Decision List (`edl.json`). |
| Branding & watermarks (`branding.py`) | **Partially implemented** | Static PNG multi-handle badges + logo + CTA work on synthetic clip. Missing animated entrance/exit fades, persistent vs timed control, dynamic face/HUD-aware repositioning. |
| Creator onboarding & reusable profiles | **Missing / Partial** | Only bare `brand-kits/*.json` exists; no reusable Creator Profiles, onboarding CLI (`myclip onboard`), or natural-language preference resolution across sessions. |
| Post-render QA (`qa.py`) & SQLite persistence (`store.py`) | **Fully functional (technical QA) / Missing (agent visual review)** | `ebur128`, `blackdetect`, `silencedetect`, A/V skew, source integrity & SQLite checkpoints pass. Lacks structured visual review bundle & bounded targeted fix-and-rerender workflow (`myclip review`). |
| Output organization (`pipeline.py`, `exports.py`) | **Partially implemented** | Generates `.mp4`, `.srt`, `clean/`, `thumbnails/`, `packages/`, `POSTING.md`, `quality-report.json`. Lacks clean `PROJECT_SUMMARY.md` & editable resolved job YAML/publish status summary. |
| Local Web Studio (`web/app.py`, `index.html`) | **Partially verified (routes) / Untested live browser JS** | Route handlers & `TestClient` GET/POST/CSRF checks pass. UI interactions inside headless browser / Playwright not yet run end-to-end. |
| Optional live capture (`live.py`) | **Implemented on synthetic TS buffer** | `RollingRingBuffer`, `watch_obs_directory`, spike trigger & CLI watcher pass on synthetic `.ts` segments. Live RTMP/OBS end-to-end process stability not tested against real OBS instance. |
| Installation (`install.ps1`, `install.sh`) & clean ZIP workflow | **Implemented but insufficiently verified** | Previous ZIP verification used `PYTHONPATH=src` inside the existing dev `.venv` and reused cached `~/.myclip`. Has **not** been tested via clean `install.ps1` creating a fresh `.venv` from extracted ZIP or paths with spaces/non-ASCII chars. |
| Static website (`website/`) & governance/licensing (`docs/`) | **Implemented / Needs refinement** | Zero backend; needs real generated benchmarks, honest example comparisons, install 3-step UX, prompt copy cards, font/icon/FFmpeg license deep audit, and clean `.agents/skills/myclip/SKILL.md` sync. |

---

## 2. Audit of Test Rigor (Substantive vs. Smoke Checks)

- **Substantively Verified:** `test_security.py` (real SSRF/IP/CSRF/traversal cases), `test_subs.py` (timestamp overlap verification + real `libass` burn-in), `test_transcribe.py` (BPE merge, stutter collapse, glossary, diff alignment), `test_phase4_effects_branding_exports.py` (real FFmpeg render with sidechain ducking, branding badge PNG, `clean/`, thumbnail, `youtube_landscape`), `test_phase5_qa_and_store.py` (`ebur128`, `blackdetect`, source tamper failure, resume skip).
- **Shallow / Over-Mocked Gaps:**
  - `test_phase4`, `test_phase5`, `test_phase6`, `test_phase7` stub `transcribe.transcribe` / `transcribe.scan` with synthetic timestamps instead of running Faster-Whisper.
  - Only `tests/fixtures/speech_en.wav` (`3.3s` spoken WAV) existed; no multi-speaker English dialogue (`David` + `Zira`), no noisy/low-volume speech, no VFR video, no portrait->landscape crop check, and no 30-60 minute long-duration benchmark had run.

---

## 3. v0.3.0 Execution Plan & Live Tracker

- [x] **Step 1:** Audit classification matrix & `docs/PRODUCTION_READINESS.md`
- [x] **Step 2:** Real-world & challenging media suite + long-duration benchmark metrics recorded (`scripts/run_benchmarks.py`, `tests/test_v030_media_edge_cases.py`: portrait->landscape crop/blur aspect fix, VFR `avg/r_frame_rate` clamp + `-fps_mode cfr`, spaced & non-ASCII directory fix in `subs.py`, `peak_dbfs is None` silent QA fix in `pipeline.py`, jump-cut/captions word attr preservation in `produce.py`/`subs.py`, pitch+spectral `diarize_words` upgrade)

### Recorded Benchmark Telemetry (`scripts/run_benchmarks.py`, CPU 8 cores, Python 3.14.4, Whisper `tiny` int8)

| Scenario | Source Dur | Total Time | Key Timings | Clips / QA Pass | Peak RAM | Notes |
|---|---|---|---|---|---|---|
| `two_speaker_english_tts_podcast` (`David`+`Zira`) | `18.0s` | `13.14s` | `tx 3.49s`, `render 8.06s` | `1 / 1` | `332.6 MB` | Real SAPI male+female speech; detected `["Speaker 1", "Speaker 2"]` |
| `noisy_low_volume_speech` (pink noise + low voice) | `18.0s` | `7.14s` | `tx 1.31s`, `render 4.39s` | `1 / 1` | `332.6 MB` | Transcribed target words under `speech_enhance=True` |
| `multitrack_obs_track1_speech` (track 0 tone / track 1 voice) | `18.0s` | `8.07s` | `tx 1.47s`, `render 5.02s` | `1 / 1` | `332.6 MB` | Track 1 voice extracted cleanly |
| `no_audio_gameplay_visual_only` | `18.0s` | `9.93s` | silent visual fallback | `1 / 1` | - | Active-motion calibration + `peak_dbfs=None` QA guard |
| `long_35min_benchmark_stream` (`2100.0s`) | `2100.0s` | - | `vision 0.94s`, `decode_180s 0.23s` | - | `607.0 MB` (`57.76 MB` total bench disk) | Synthetic 35-min stream scaling test |
| `test_v030_media_edge_cases` (`portrait->16:9`, `VFR`, spaced non-ASCII dir) | `4.0s` | `4.38s` | FFmpeg real burn-in | `2 / 2` | - | Fixed portrait crop vertical stretch & `.srt` mkdir |

*Honest limitation:* No native Hindi/Tamil SAPI TTS voices or GPU (`CUDA 0`) hardware exist in this local Windows image; local multi-hour real streamer VODs were also absent locally, so long-duration tests used a synthesized `2100s` FFmpeg stream and two-speaker English SAPI audio.
- [x] **Step 3:** Professional Editing Styles (`editing.py`: `viral_gaming`, `clean_gaming`, `cinematic`, `podcast`, `educational`, `storytelling`, `funny_moments`, `minimal`, `high_energy`, `custom`), lower-thirds, freeze hold, restrained zoom spacing, and per-clip Editing Decision List (`edl.json`; verified `2 passed` real renders + EDL inspection)
- [x] **Step 4:** Highlight quality upgrades (`quality_mode=quality_first|quantity_first`, strict `min_score` enforcement & shortfall reporting, setup/payoff boundary extension, lexical diversity dedup, separate `editorial_score` vs `technical_qa_score`; verified `9 passed` highlight/profile suite)
- [x] **Step 5:** Transcription & caption polish (`transcribe.py`: expanded Hinglish + BGMI/FreeFire/Tanglish vocabularies, conservative `restore_punctuation_and_casing`, `low_confidence_review.json`; `subs.py`: `resolve_safe_cap_y` collision shift; `produce.py`: `checks/*_captions.jpg` contact sheet; verified `17 passed`)
- [x] **Step 6:** Creator Onboarding & reusable multi-profile system (`creator.py`, `myclip onboard`, `myclip profile`, NL profile overrides incl. `"more cinematic"` / `"remove instagram"` / `"same caption style"`, last-project style memory, excluded from git & release archives; verified `20 passed` + `ruff` clean)
- [x] **Step 7:** Animated watermarks (`persistent`/`animated`/`timed` fade entrance/exit), dynamic face/HUD-aware repositioning (`resolve_safe_watermark_xy(..., avoid_rects)`), gaming HUD detection & presets (`valorant`, `cs2`, `bgmi`, `gta`, `minecraft`), and layouts (`stack_bottom`, `pip`; verified `9 passed` real FFmpeg + HUD tests)
- [x] **Step 8:** Agent-powered visual QA review bundle (`review.py`: `frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, `watermark_preview.jpg`, `review.json`), targeted bounded fix re-renders (`myclip review`, `max_attempts=2` guard + deterministic fallback), `publish/<clip>/` cleanly bundled, `PROJECT_SUMMARY.md`, and `job_resolved.yaml` (with secret redaction & Windows long-path guard; verified `5 passed`)
- [x] **Step 9:** Clean-room ZIP install via fresh isolated venv (`install.ps1`, spaces + non-ASCII path `extracted space café\myclip-v0.3.0`), security/license audit (zero `shell=True`, zero bundled proprietary fonts/icons, `StreamClips`/user data exclusion, removed hardcoded developer paths), and static website refinement (`website/`)
- [x] **Step 10:** Full `v0.3.0` lint, pytest + live Whisper tests, real SAPI/FFmpeg benchmarks, clean `dist/myclip-v0.3.0.zip` + SHA256 checksums, and full natural-language clean-room acceptance execution (`validate_score: 100.0`, `look: stack`, `publish/` + `review/` + `PROJECT_SUMMARY.md`)

---

## 4. v0.3.0b2 Editing Pipeline Effect Audit & Defect Closure

Audited every editing feature across `schema.py`, `config.py`, `editing.py`, `effects.py`, `branding.py`, `frame.py`, `subs.py`, and `produce.py`:

| Effect / Capability | Audit Status (`v0.3.0b2`) | Pipeline Connection & Honest Notes |
|---|---|---|
| Caption animations (`hormozi`, `mrbeast`, `karaoke`, `pill`, `minimal`, `cinematic`) | **Connected & Verified** | `subs.write` generates non-overlapping ASS (`\t` scale bounce on `hormozi`/`mrbeast`, per-word active color & scale emphasis on others). Fixed caption sync under `speed_factor != 1.0` and `freeze_frames`. |
| Zooms (`punch_zoom`, `max_zooms`, `zoom_intensity`) | **Connected & Verified** | Triggered at bounded `spike_db` audio spikes via `frame.punch_zoom_filter`; restrained by `min_zoom_gap_sec`. Silent clips without audio spikes intentionally do not receive synthetic jitter zooms. |
| Freeze frames (`freeze_frames`, `freeze_hold_sec`) | **Fixed & Connected** | Previously existed only standalone in `effects.freeze_moment_clip`; now wired end-to-end via `EditingConfig`, `produce._render_from_source`, `.srt`/`.vtt` shift, and `edl.json`. |
| Slow motion / Speed ramps (`slow_motion`, `speed_ramps`, `speed_factor`) | **Fixed & Connected** | Exposed `slow_motion` (`0.75x`) and `speed_factor` on `EditingConfig`; fixed `.ass`/`.srt`/`.vtt` caption timestamp rescaling (`/ spd`) alongside `setpts` + `atempo`. Applies uniform clip tempo (`0.5x`–`2.0x`), not variable mid-clip velocity curves. |
| Transitions (`fade_io`, intro/outro concat) | **Connected** | Applies FFmpeg video/audio `fade` boundaries and normalized `concat`; no arbitrary 3D/GL wipe transitions. |
| Colour correction (`color_preset`: vibrant/cinematic/clean) | **Connected & Verified** | Wired through `effects.color_filter` (`eq`). |
| Background music & audio ducking (`bgm`, `bgm_db`, `bgm_ducking`) | **Connected & Verified** | Wired through `effects.build_audio_chain` (`-stream_loop -1` + `sidechaincompress`); exposed `bgm_ducking` on `EditingConfig`. |
| Noise reduction & compression (`audio_denoise`, `audio_compress`) | **Fixed & Connected** | `afftdn=nf=-24` + `acompressor` now exposed cleanly in `EditingConfig` & prompt compiler in addition to style presets. |
| Watermarks (`social_handles`, `watermark`, `logo_path`, `watermark_mode`, `watermark_scale`) | **Connected & Unified** | Uses unified overlay collision solver (`branding.resolve_watermark_placement`) with automatic resize/relocate/omit protection. |
| CTA overlays (`cta_text`, `cta_placement`) | **Fixed & Connected** | `CallToActionConfig.placement` (`end`, `bottom`, `top`) previously dropped; now passed through `to_cfg()` and resolved collision-free in `branding.resolve_cta_placement`. |
| Lower thirds (`lower_third`) | **Fixed & Verified** | Relocated cleanly outside `caption_safe_rect` so captions (`cap_y ~ 0.70`) are never overwritten. |
| Intro and outro (`intro_path`, `outro_path`) | **Connected & Verified** | Stitched cleanly onto captioned renders (`effects.stitch_intro_outro`) while leaving `clean.mp4` untouched. |
| Gaming layouts & HUD preservation (`stack`, `stack_bottom`, `pip`, `duo`, `crop`, `blur`, `preserve_hud`) | **Fixed & Verified** | `frame.plan` exports canvas HUD rects + facecam rects into `branding.resolve_*` so title cards and watermarks avoid PiP insets & HUD corners; rendered frames verified across all 6 vertical layouts. |
| Clean & platform-specific exports (`export_clean`, `export_platforms`) | **Connected & Bundled** | Exports `clean.mp4` + `exports/<platform>/` variants and mirrors requested platform exports under `publish/<clip>/platforms/`. |
