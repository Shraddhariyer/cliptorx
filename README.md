# myclip

**Turn long livestreams and local videos into ready-to-post vertical clips — with accurate Whisper transcription, styled captions, smart speaker framing, and a local Web Studio.**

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
- **5 Built-in Presets (`--preset`):**
  - `hormozi`: Punchy uppercase with pop-bounce active word highlight
  - `pill`: Dark rounded card behind text for crisp readability over busy HUDs
  - `mrbeast`: High-impact bold outline, hard shadow, dual-color pop
  - `karaoke`: Classic word-by-word highlight
  - `minimal`: Clean editorial lower-third subtitles
- **Exports:** Writes `.srt` (and optional `.vtt`) alongside burned-in `.mp4` clips.

### Smart Video & Audio Editing
- **Remote URLs + Local Files:** Clip YouTube, Twitch, and Kick URLs OR local `.mp4`/`.mkv`/`.mov` recordings directly (`myclip clip my_recording.mp4`).
- **Smart Framing (`--layout`):**
  - `stack`: Facecam on top, gameplay below (auto-detects cam border via Canny edge persistence + shifts gameplay to avoid duplicate cam)
  - `crop`: Follows talking heads with **YuNet mouth-motion active-speaker switching** for 2-person podcasts/collabs
  - `duo`: Dual-speaker vertical split screen when two speakers sit side-by-side
  - `blur`: Centered frame over blurred darkened background
- **Multiple Aspect Ratios (`--aspect`):** `9:16` (1080×1920), `4:5` (1080×1350), `1:1` (1080×1080), `16:9` (1920×1080).
- **Reaction Punch-Zoom (`--punch-zoom`):** Subtle dynamic zoom bursts on audio spikes.
- **Silence Jump Cuts (`--jump-cuts`):** Automatically trims silent dead-air gaps while keeping all captions frame-synced.
- **Branding & Audio Mastering:** Title bars (`pill`, `dark`, `accent`, `none`), channel handle watermarks (`--watermark "@you"`), optional background music bed (`--bgm`), and EBU R128 `-14 LUFS` loudness normalization.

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
- **Python 3.9+**
- **FFmpeg & FFprobe**:
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`
- **Deno or Node.js** (required by `yt-dlp` for YouTube):
  - Windows: `winget install DenoLand.Deno`
  - macOS: `brew install deno`

### Install from Source

```bash
git clone https://github.com/your-username/myclip.git
cd myclip
pip install -e ".[all]"
```

Verify your environment:

```bash
myclip doctor
```

Or run the one-command setup helper (creates `~/.myclip` venv, installs dependencies, and pre-downloads Whisper + YuNet models):

```bash
myclip setup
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
├── CONTRIBUTING.md
├── watchlist.example.txt
├── src/myclip/
│   ├── cli.py           # CLI commands (find, clip, studio, rerender, doctor, setup)
│   ├── config.py        # Settings schema & validation
│   ├── common.py        # Accurate audio decoding, probing, logging
│   ├── media.py         # Local video & yt-dlp ingestion
│   ├── discover.py      # YouTube search + creator watchlist
│   ├── transcribe.py    # Whisper GPU/CPU, Hinglish romanization, token cleanup, silences
│   ├── subs.py          # Zero-overlap ASS presets, auto-wrapping, SRT/VTT export
│   ├── frame.py         # Stack, active-speaker crop, duo split, blur, punch zoom
│   ├── titlecard.py     # Title bars & watermarks
│   ├── brains.py        # Ollama, OpenAI-compatible, CLI agents, heuristic
│   ├── highlights.py    # Transcript windowing, boundary snapping, scoring
│   ├── produce.py       # Sync, jump cuts, mastering, Studio fast re-render
│   ├── pipeline.py      # End-to-end orchestration
│   └── web/             # FastAPI Web Studio backend & UI
└── tests/               # Pytest unit & FFmpeg/FastAPI integration tests
```

---

## Development & Tests

```bash
pip install -e ".[all]"
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on adding caption presets, AI backends, and submitting pull requests.
