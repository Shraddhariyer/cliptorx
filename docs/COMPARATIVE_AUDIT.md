# Cliptorx — Actual Comparative Audit & Root-Cause Report

**Branch:** `refactor/restore-creator-first-workflow`  
**Date:** 2026-12-11  
**Reference:** `stream-clips.zip` (21 files, extracted to `$env:TEMP\stream-clips-ref\stream-clips`)  
**License:** GNU AGPL-3.0 (`Created and developed by Shraddha Iyer. Copyright © 2026 Shraddha Iyer.`)

## 1. Direct Source Comparison (`stream-clips` vs `cliptorx`)

| Area | Original `stream-clips` | Current `cliptorx` | Behavioral Finding |
|---|---|---|---|
| **Entry & Instructions** | Single `SKILL.md` (150 lines): *"You run everything; the user only gives a topic or links."* `AGENTS.md` (8 lines) points directly to `SKILL.md`. | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursor/rules/cliptorx.mdc`, `.github/copilot-instructions.md`, `.agents/skills/cliptorx/SKILL.md`, `docs/AGENT_GUIDE.md` | **UX Regression:** Multiple instruction files duplicated details and introduced profile/MCP/venv jargon; `docs/AGENT_GUIDE.md` updated to the single-line creator welcome. |
| **Discovery (`find`)** | `sc/discover.py`: `youtube()`, `watchlist.txt`, `WHEN` (`hour`/`today`/`week`/`month`), view ranking, Twitch/Kick/YouTube. | `src/cliptorx/discover.py` + `cliptorx find` + `cliptorx clip --find` | **Parity:** Same `WHEN`, `SORT_BY_VIEWS`, `watchlist.txt`, and `--find --topic` batch clipping. |
| **Audio-First Pipeline** | `sc/pipeline.py`: `media.audio` -> block Whisper `tiny` -> volume/chat -> AI pick -> `media.clip` -> sync -> `base` subs -> 9:16 -> `POSTING.md`. | `src/cliptorx/pipeline.py`: `media.audio` -> `transcribe.scan` -> `spikes` + `chat_speed` -> `vision` (audio-only for remote) -> `brains`/`highlights` -> `media.clip` -> `POSTING.md`. | **Parity:** Remote URLs still use audio-first downloading and selective segment downloading. |
| **AI Highlight Picking** | `sc/brains.py`: `CLI_ORDER = ("claude", "codex", "gemini", "opencode")`, `NeedAgent` (exit code 3, `part_XXXXXX.prompt.txt` -> `.answer.json`), `ollama`, `heuristic`. | `src/cliptorx/brains.py` + `highlights.py` | **Parity:** `brains.choose("auto")` still selects active host CLI -> `ollama` -> `agent` (`NeedAgent` exit code 3) -> `heuristic`. |
| **Creator Outputs** | `POSTING.md`, `clips.json`, `checks/<clip>.jpg`. | `POSTING.md`, `clips.json`, `review/`, `publish/`, `PROJECT_SUMMARY.md`, thumbnails. | **Parity + Expansion:** `POSTING.md` preserved; additional `publish/` and `review/` folders are available. |
| **Public Distribution** | Local ZIP only. | GitHub Releases (`v0.3.0-beta.6`) + GitHub Pages (`website/`). | **Fixed:** Added `website/release-manifest.json` + `scripts/verify_release_links.py` + Pages CI check; verified HTTP 200 & SHA-256 match. |

## 2. Full Regression & Skipped Tests

- **Command:** `.venv\Scripts\python.exe -m pytest -rs -q`
- **Result:** `114 passed, 2 skipped in 371.06s (0:06:11)`
- **Skipped Tests (2):**
  1. `tests/test_beta_mcp_server.py:166` — `Live stdio MCP subprocess IPC requires unsandboxed Windows JobObject/pipes; set MYCLIP_LIVE_STDIO_MCP=1`
  2. `tests/test_whisper_live.py:28` — `tiny Whisper model not readable in current sandbox/cache`

## 3. Next Steps Before Publishing
- Run side-by-side real-video benchmarks (podcast, gaming, educational, Hinglish, long-duration) once authorized test media is placed in `local_test_media/`.
- Consolidate duplicate agent instruction text into `.agents/skills/cliptorx/SKILL.md` and keep `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` as thin pointers.
