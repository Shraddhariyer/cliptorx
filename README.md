# myclip

**Turn long-form videos into publish-ready clips using the AI agent you already have — podcasts, interviews, lectures, fitness, travel vlogs, product reviews, comedy, gaming, and general creators, 100% locally.**

[![CI](https://github.com/your-username/myclip/actions/workflows/ci.yml/badge.svg)](https://github.com/your-username/myclip/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Open-source & customizable:** Built as a clean `src/` Python package (`myclip`) so you can run it via CLI, launch the browser-based Web Studio, or plug it into AI coding agents. *(Rename `myclip` to your own brand anytime in `pyproject.toml` and `src/myclip/`.)*

---

## Features

### Accurate Transcription & Multilingual Captions
- **Upgraded Whisper Pipeline:** Defaults to `base` for stream scanning and `small` for clip captions (auto-uses **CUDA GPU `float16`** when available, CPU `int8` otherwise).
- **Context-Aware Prompting (`initial_prompt`):** Injects the topic, creator name, video title, and your custom vocabulary so game jargon and proper nouns are transcribed accurately.
- **Speech Preprocessing:** Optional FFmpeg high-pass + dynamic normalization reduces explosions/background noise before transcription.
- **Token & Contraction Merging:** Fixes split tokens like `"don"` + `"'t"` → `"don't"` and `"wait"` + `","` → `"wait,"`.
- **Hallucination & Stutter Filtering:** Drops phantom Whisper silence phrases and repetition loops while enforcing monotonic, non-overlapping timings.
- **Hinglish Mode (`--language hinglish`):** Uses Hindi acoustic recognition + conversational Romanization so Hinglish speech renders cleanly in Roman letters instead of garbled English homophones or unsupported boxes.
- **Custom Glossary:** Map misheard words/names (`"miss pat": "Mythpat"`) automatically.

### Modern Caption Engine (`.ass`, `.srt`, `.vtt`)
- **Zero-Overlap Engine:** Strictly prevents overlapping ASS `Dialogue` events (no double-rendered flicker).
- **Auto Line Wrapping & Safe Zones:** Measures pixel width and breaks lines cleanly inside mobile UI safe margins.
- **6 Built-in Caption Presets (`--preset`):**
  - `hormozi`: Punchy uppercase with pop-bounce active word highlight
  - `pill`: Dark rounded card behind text for crisp readability over busy HUDs
  - `mrbeast`: High-impact bold outline, hard shadow, dual-color pop
  - `karaoke`: Classic word-by-word highlight
  - `cinematic`: Un-uppercased subtitle styling (supports `--dual-subs` + `--speaker-colors`)
  - `minimal`: Clean editorial lower-third subtitles
- **Exports:** Writes `.srt`, optional `.vtt`, `clean/<id>.mp4` (`--clean`), `.jpg` thumbnails, `packages/<id>.json`, and platform variants (`--platforms`).

### Universal Content-Aware Highlight Selection & Adaptive Editing
- **19+ Content Categories + Safe Auto-Detection (`--mode auto`):** Supports Podcasts, Interviews, Education, Tutorials, Webinars, Presentations, Fitness, Cooking, Travel, Vlogs, Comedy, Storytelling, Business/Marketing, Product Reviews, News/Discussions, Sports, Gaming, Livestreams, and Reaction clips. Mixed or uncertain footage defaults conservatively to restrained `general` editing rather than forcing gaming styles.
- **Remote URLs + Local Files:** Clip local `.mp4`/`.mkv`/`.mov` recordings, directories, or supported YouTube/Twitch/Kick URLs (`myclip clip my_video.mp4 --prompt "..."`).
- **Smart Framing (`--layout`):**
  - `duo` / `crop`: Stacks two speakers vertically for podcasts/interviews or tracks active speakers smoothly via YuNet mouth-motion switching.
  - `blur`: Full-frame preservation inside vertical/custom frames so slides, fitness posture, cooking hands, or product demos never get cropped off.
  - `stack` / `stack_bottom` / `pip`: Separates webcam facecams from presentations or gameplay HUDs without overlapping captions/watermarks.
- **Multiple Aspect Ratios (`--aspect`):** `9:16` (1080×1920), `4:5` (1080×1350), `1:1` (1080×1080), `16:9` (1920×1080).
- **Content-Adaptive Effects:** Preserves setup questions (`Q&A`) and punchlines when avoiding `--jump-cuts`, supports subtle `fade_io` transitions and color presets, and restricts reaction `--punch-zoom` away from calm/minimal edits.
- **Branding & Audio Mastering:** Title bars (`pill`, `dark`, `accent`, `none`), optional channel handle watermarks (`--watermark "@you"`), background music bed (`--bgm`), and EBU R128 `-14 LUFS` loudness normalization. See [docs/CONTENT_CATEGORIES.md](docs/CONTENT_CATEGORIES.md).

### Flexible AI Moment Picking (`--brain`)
Use whichever backend you prefer — no lock-in:
- `auto`: Automatically selects host AI CLI → local Ollama → `OPENAI_API_KEY` → offline heuristic
- `ollama`: 100% free local LLMs via Ollama (`qwen2.5:7b`, etc.)
- `openai`: OpenAI or any OpenAI-compatible endpoint (`OPENAI_BASE_URL` for Groq, OpenRouter, LM Studio, Together)
- `claude`, `codex`, `gemini`, `opencode`: Subscription CLIs
- `agent`: Writes prompt/answer files for coding-agent orchestration
- `heuristic`: Zero-LLM local scorer combining dB audio spikes, chat velocity spikes, and speech energy

### Local Web Studio (`myclip studio`)
- Browse all generated clip batches and play clips in-browser
- Search streams (`Discover`) or upload/paste local videos & URLs with live progress logs
- **Interactive Transcript & Caption Editor:** Edit individual words, run Find & Replace, or download `.srt`/`.mp4`
- **Visual Facecam Picker:** Drag a box directly over a source frame to set `--cam` coordinates visually
- **One-Click Re-render:** Change caption preset, title bar, active color, Y-position, or layout and re-render in seconds

---

## Installation

### Prerequisites
- **Python 3.10&ndash;3.14** (`>=3.10,<3.15`)
- **FFmpeg & FFprobe**:
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`
- **Deno or Node.js** (required by `yt-dlp` for YouTube):
  - Windows: `winget install DenoLand.Deno`
  - macOS: `brew install deno`

### Install from Source (Tiered Profiles)

Start with the lightweight **core** clipping profile (`481.6 MB` measured venv footprint, 42 packages) or add optional groups only when needed (`studio`, `agent`, `advanced`, `full`):

```bash
# Windows (non-admin PowerShell)
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile core

# Linux / macOS
bash ./install.sh --profile core

# Or via pip directly:
pip install -e .             # Core (clipping, Faster-Whisper, captions, branding, QA)
pip install -e ".[studio]"   # + FastAPI Web Studio
pip install -e ".[agent]"    # + Optional Local Stdio MCP Server (mcp>=1.2,<3)
pip install -e ".[full]"     # All features + dev/test tools
```

See [docs/INSTALLATION.md](docs/INSTALLATION.md) for measured footprint tables, model sizes, and offline recovery instructions.

Verify your environment:

```bash
myclip doctor --json
```

Or run the Python installer (`-DownloadModels` / `--download-models` to pre-cache Whisper `tiny`):

```bash
myclip setup --profile core --verify-smoke
```

### Portable IDE Agent Skill & Optional Local MCP

Install the documented cross-agent skill bundle once so IDE agents (Antigravity, Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode) can operate `myclip` across workspaces without reading internal source code:

```bash
myclip skill status --json
myclip skill install --agent antigravity,claude,codex,cursor,gemini,copilot,opencode --scope user
```

Optionally expose `myclip` tools over local **stdio MCP** (no cloud backend, strictly workspace-confined; see [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md)):

```bash
pip install -e ".[agent]"
myclip mcp --allow-dir /path/to/videos
```

### Creator Onboarding & Visual QA Review

Save handles and editing style preferences once, then review generated clips via visual contact sheets (`frames_grid.jpg`, `caption_preview.jpg`, `watermark_preview.jpg`):

```bash
myclip onboard --name "MyChannel" --youtube "@myyt" --instagram "@myig" --mode gaming --style viral_gaming
myclip clip ./recording.mp4 --prompt "Use my usual creator profile but make the editing more cinematic." --json
myclip review ./MyClip/2026-12-09/gaming/recording --json
```

---

## Quick Start

```bash
# 1. Launch the Local Web Studio
myclip studio --open

# 2. Clip a local video file (offline heuristic or Ollama, Hormozi captions)
myclip clip ./recording.mp4 --topic "Valorant" --preset hormozi --punch-zoom

# 3. Clip a YouTube/Twitch VOD in Hinglish with custom watermark
myclip clip "https://www.youtube.com/watch?v=..." --topic "GTA 6" --language hinglish --watermark "@YourChannel"

# 4. Find top recent streams for a topic
myclip find --topic "GTA 6" --when today

# 5. Re-render a clip after editing captions or changing preset
myclip rerender ~/MyClip/2026-12-08/gta-6/creator__title 01_clip-slug --preset pill --layout stack
```

---

## Configuration (`~/MyClip/settings.json`)

Override any default from [`src/myclip/config.py`](src/myclip/config.py), or edit directly inside **Web Studio → Settings**:

```json
{
  "scan_model": "base",
  "caption_model": "small",
  "language": "hinglish",
  "cap_preset": "hormozi",
  "cap_active": "00E5FF",
  "vocabulary": ["Mythpat", "Vice City", "Lucia"],
  "glossary": {
    "miss pat": "Mythpat"
  },
  "punch_zoom": true,
  "watermark": "@YourHandle"
}
```

Set `MYCLIP_HOME` to customize where outputs and `.cache/` are stored (default: `~/MyClip`).

---

## Project Layout

```text
├── pyproject.toml
├── LICENSE
├── SECURITY.md
├── CODE_OF_CONDUCT.md
├── CHANGELOG.md
├── AGENTS.md / CLAUDE.md / GEMINI.md / .agents/skills/myclip/
├── install.ps1 / install.sh
├── scripts/package_release.py
├── website/                 # Static showcase site (website/index.html)
│   ├── docs/                    # AGENT_GUIDE.md, ARCHITECTURE.md, INSTALLATION.md, MCP_INTEGRATION.md, BETA_VALIDATION.md, PRODUCTION_READINESS.md, TROUBLESHOOTING.md, THIRD_PARTY_NOTICES.md
├── src/myclip/
│   ├── cli.py               # CLI (find, analyze, clip, run, validate, render, review, onboard, profile, skill, mcp, studio, rerender, brand, live, status, resume, cancel, doctor, setup)
│   ├── skills.py            # Portable cross-agent skill installer & bundle exporter (7 IDE targets)
│   ├── mcp_server.py        # Optional local stdio MCP server (mcp>=1.2,<3) with workspace & SSRF guards
│   ├── creator.py           # Persistent creator profiles & natural-language preference overrides
│   ├── editing.py           # 10 coherent editing styles & transparent EDL logger (edl.json)
│   ├── review.py            # Visual review contact sheets, bounded auto-fixes & PROJECT_SUMMARY.md
│   ├── schema.py            # Versioned Pydantic JobSpec (YAML/JSON) & natural-language compiler
│   ├── hardware.py          # CPU/RAM/GPU/VRAM & hardware H.264 encoder detection
│   ├── security.py          # SSRF guards, upload/filename sanitization, prompt isolation
│   ├── common.py            # Accurate audio decoding, probing, Windows long paths, JSONL events
│   ├── media.py             # Local video, directory batching, fingerprinting, OBS multi-track & yt-dlp
│   ├── discover.py          # YouTube search + creator watchlist
│   ├── transcribe.py        # Faster-Whisper GPU/CPU, Hinglish, diarization, dual-language translation
│   ├── subs.py              # Zero-overlap ASS presets, speaker colors, auto-wrapping, SRT/VTT
│   ├── frame.py             # Stack, PiP, active-speaker crop, duo split, blur, punch zoom
│   ├── vision.py            # Optical motion, scene cuts, gaming/sports HUD visual signals
│   ├── profiles.py          # 11+ content clipping profiles & auto-detection
│   ├── effects.py           # Color grade, fades, progress bar, speed ramps, ducking, profanity mute, intro/outro
│   ├── branding.py          # Multi-handle vector badges, brand kits, collision avoidance, CTAs
│   ├── exports.py           # Platform export profiles, thumbnails, clean masters, social packages
│   ├── qa.py                # Post-render QA verifier (quality-report.json: LUFS, blackdetect, A/V sync)
│   ├── store.py             # SQLite persistence & stage checkpointing (myclip.db)
│   ├── live.py              # Optional rolling live buffer & OBS directory watcher
│   ├── titlecard.py         # Title bars & watermarks
│   ├── brains.py            # Ollama, OpenAI-compatible, CLI agents, heuristic
│   ├── highlights.py        # Multimodal highlight scoring, quality_first gating & semantic search
│   ├── produce.py           # Sync, jump cuts, mastering, Studio fast re-render
│   ├── pipeline.py          # Checkpointed end-to-end orchestration & QA auto-retry
│   └── web/                 # Optional FastAPI Web Studio backend & UI (install ".[studio]")
└── tests/                   # Pytest unit, FFmpeg, MCP, skill, Whisper, & FastAPI route suites
```

---

## Development & Tests

```bash
pip install -e ".[full]"
ruff check src tests scripts
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on adding caption presets, AI backends, and submitting pull requests.
