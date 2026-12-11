# Cliptorx — Comparative Audit & Feature Parity Report

**Branch:** `refactor/restore-creator-first-workflow`  
**Date:** 2026-12-11  
**License:** GNU AGPL-3.0 (`Created and developed by Shraddha Iyer. Copyright © 2026 Shraddha Iyer.`)

## Feature Parity Matrix

| Area | Original Stream Clips | Current Cliptorx | Status & Action |
|---|---|---|---|
| **Built-in Discovery** | `sc/discover.py` (`youtube`, `watchlist.txt`, `WHEN` windows, Twitch/Kick/YouTube) | `src/cliptorx/discover.py` + `cliptorx find` | **Parity** — Restored `find --clip` for one-step discovery + batch clipping |
| **Audio-First Remote Pipeline** | Download audio -> cached block transcribe -> audio/chat -> AI pick -> segment download -> sync | `src/cliptorx/pipeline.py` (`media.audio`, `transcribe.scan`, `spikes`, `chat_speed`, `media.clip`) | **Parity** — Already audio-first for remote URLs; preserves local visual analysis |
| **AI-Agent Highlight Intelligence** | `sc/brains.py` (`CLI_ORDER`, `NeedAgent`, `ollama`, `heuristic`) | `src/cliptorx/brains.py` + `highlights.py` | **Parity** — Automatic backend selection, agent prompt/answer, Ollama, heuristic fallback |
| **Creator-Focused Outputs** | `POSTING.md` (titles, captions, hashtags, reasoning, timestamps) | `pipeline.posting_sheet` -> `POSTING.md` + `exports.py` | **Parity** — Generates `POSTING.md`, thumbnails, clean & branded variants |
| **Installation & Welcome** | `setup_env.py` + simple creator welcome | `setup_env.py`, `install.ps1`, `install.sh`, `AGENT_GUIDE.md` | **Simplified** — Updated post-install welcome to match creator-first prompt |
| **Advanced Cliptorx Capabilities** | N/A | 19 content categories, Hinglish captions, smart framing, active-speaker, QA, MCP, Web Studio | **Preserved** — Kept optional/automatic without complicating default creator flow |
