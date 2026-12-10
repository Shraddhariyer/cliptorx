# myclip v0.3.0-beta — Validation & Editorial Acceptance Report

> **Historical record (pre-rename):** this document was written when the project was named `myclip` (releases up to `v0.3.0b3`). The project is now **Cliptorx** (`cliptorx` package/CLI, `v0.3.0b4`+). Command names, paths, and environment variables below reflect the `myclip` era; see [CHANGELOG.md](../CHANGELOG.md) for the rename and the non-destructive migration (`cliptorx migrate`).


This report records actual executed checks, natural-language acceptance validation, controlled real-speech/HUD visual inspection, and honest scope boundaries for the public beta candidate.

## 1. Real-Creator Footage Blocker (Section 5)

| Requirement | Current Status | Notes |
|---|---|---|
| Local real gaming VODs (GTA gameplay, facecam, no-commentary) | **BLOCKED (no media on disk)** | `StreamClips/` is empty; only `tests/fixtures/speech_en.wav` exists locally in the repo. |
| Real Hindi-English / Tamil-English creator speech | **BLOCKED (no authorized recordings)** | Native human Hinglish/Tamil noisy audio samples were not available locally. |
| Long-duration (multi-hour) creator stream benchmark | **BLOCKED (no media on disk)** | Needs an authorized 1–3+ hour local VOD before claiming real-world long-stream creator editorial quality. |

**Important distinction:** Synthetic FFmpeg test patterns and Windows SAPI TTS (`Microsoft David Desktop` + `Microsoft Zira Desktop`) validate pipeline execution, Faster-Whisper word-level ASR, audio/visual signal scoring, jump cuts, caption timing, and overlay geometry — they do **not** establish real-world creator entertainment value or noisy spontaneous Hinglish accuracy.

---

## 2. Automated Technical QA vs. Direct Visual/Editorial Review (Controlled SAPI + HUD Fixture)

Executed cleanly using Faster-Whisper `tiny` on CPU against a synthesized 30s `1280x720` @ 30 FPS gaming HUD + facecam simulation clip with two Windows SAPI speakers (`Microsoft David Desktop` & `Microsoft Zira Desktop`) and creator profile onboarding (`@EvalGamerYT`, `@EvalGamerIG`).

### Measured Technical Metrics

- **End-to-end processing (`myclip clip ... --clean --vtt`):** `202.94s` on CPU (transcription, highlight analysis, silence jump cuts, dual clean + captioned rendering)
- **Automated validation (`myclip validate`):** `valid: true`, `passed: true`, `average_score: 96.0`, `source_unmodified: true`
- **Clip 1 (`01_beta-eval-insane-gaming-moment`):** `1080x1920`, `29.91 fps`, `10.7s` rendered (`5.86s` dead silence trimmed from `1.1s–17.6s` span), `6.47 MB`, `-17.0 LUFS`, `av_skew_sec: 0.0`, `caption_overlaps: 0`, `ass_overlaps: 0`, technical QA `100/100`, editorial heuristic estimate `75/100`
- **Clip 2 (`02_beta-eval-insane-gaming-moment`):** `1080x1920`, `30.0 fps`, `6.4s`, `2.12 MB`, `-17.5 LUFS`, `av_skew_sec: 0.0`, technical QA `92/100` (warning: `1 prolonged silent pause(s) >= 2.5s`), editorial heuristic estimate `55/100`

### Direct Visual & Transcript Review Findings (`myclip review` Contact Sheets & SRT)

Inspected generated `frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, `watermark_preview.jpg`, `captions.srt`, `edl.json`, and `PROJECT_SUMMARY.md`:

- **Verified working visually and audibly:**
  - Faster-Whisper `tiny` transcribed the two-voice SAPI speech cleanly: *"Wait, wait, wait. Look at that car on the highway. No way he makes that jump. Clutch landing. That was insane. Check the minimap. Health is at 10%."*
  - Hormozi-style karaoke yellow active-word captions rendered crisply below the 16:9 gameplay strip with thick dark outlines and zero overlap with the bottom-left minimap HUD.
  - Top-right facecam inset was preserved inside the vertical `pip` framing while the combined YouTube + Instagram pill badge (`@EvalGamerYT · @EvalGamerIG`) shifted cleanly into the top-left safe zone.
  - Non-destructive clean outputs (`clean.mp4`) and full EDL audit logs (`packages/*.edl.json`) were produced alongside `PROJECT_SUMMARY.md`.
- **Known visual/editorial issues observed during review (to improve post-beta):**
  1. In `pip` layout, the centered top hook title pill (`title_card:pill`) slightly clips the left border of the top-right PiP facecam inset.
  2. When running against local files without an explicit trim window, `PROJECT_SUMMARY.md` displays `(0:00:00 -> 0:00:00)` for source timestamps instead of total media duration.
  3. Multiple clips selected from a local folder can inherit generic `<folder> INSANE GAMING moment` heuristic titles rather than distinct per-clip hook headlines.

---

## 3. Natural-Language Acceptance Prompts (`tests/test_beta_nl_acceptance.py`)

Verified via `pytest` without editing `myclip` source files:

1. *"Create five entertaining GTA shorts from this video. Use animated Hinglish captions, remove boring sections, preserve gameplay, and add my YouTube and Instagram handles."* — Verified `clips=5`, `game_preset="gta"`, `preserve_hud=True`, `jump_cuts=True`, `language="hinglish"`, `romanize=True`, merged YouTube + Instagram handles.
2. *"Find interesting moments even when nobody is speaking."* — Verified full end-to-end execution on a silent (zero-audio-stream) synthetic GTA HUD clip, outputting valid `1080x1920` MP4s.
3. *"Use my usual creator profile but make the editing more cinematic."* — Verified profile handles preserved while overriding `editing_style="cinematic"` and `cap_preset="cinematic"`.
4. *"Remove Instagram branding and make the YouTube watermark smaller."* — Verified real CLI render kept only YouTube handle and applied `watermark.scale=0.72`.
5. *"Generate a clean version and a captioned version for each clip."* — Verified `export.include_clean=True` produces both `final.mp4` and `clean.mp4` inside `publish/<clip>/`.
6. *"Find only genuinely interesting moments. Do not generate unnecessary clips to meet a fixed quantity."* — Verified `quality_mode="quality_first"` (`min_score >= 52`) rejects weak black-frame/silent clips (exit code `1`) and filters low-score candidates rather than padding with filler.

---

## 4. Verified vs. Expected IDE Agent Compatibility

| IDE / Coding Agent | Discovery / Skill Mechanism Tested | Verification Status |
|---|---|---|
| **Google Antigravity** | `.agents/skills/myclip/SKILL.md` + `GEMINI.md` + optional local stdio MCP (`mcp 2.3.0`) | **Verified** in this repository (`myclip skill install`, live stdio MCP IPC roundtrip tested) |
| **Claude Code** | `.claude/skills/myclip/SKILL.md` + `CLAUDE.md` + `.mcp.json` | **Structural/Format Verified** (filesystem bundle & config generation tested in isolated temp dirs; external Claude binary not executed) |
| **OpenAI Codex** | `.codex/skills/myclip/SKILL.md` + `AGENTS.md` + `.codex/config.toml` | **Structural/Format Verified** (bundle & TOML entry tested; external Codex CLI not executed) |
| **Cursor** | `.cursor/rules/myclip.mdc` + `.cursor/skills/myclip/SKILL.md` + `.cursor/mcp.json` | **Structural/Format Verified** (bundle & MCP JSON tested; Cursor IDE GUI not launched) |
| **Gemini CLI** | `.gemini/skills/myclip/SKILL.md` + `GEMINI.md` + `.gemini/settings.json` | **Structural/Format Verified** (bundle & settings JSON tested; external Gemini CLI not executed) |
| **GitHub Copilot** | `.github/copilot-instructions.md` + `.github/skills/myclip/SKILL.md` | **Structural/Format Verified** (instructions & skill copy tested; VS Code Copilot session not executed) |
| **OpenCode** | `.opencode/skills/myclip/SKILL.md` + `AGENTS.md` + `opencode.json` | **Structural/Format Verified** (bundle & JSON tested; external OpenCode CLI not executed) |
