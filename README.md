<p align="center">
  <img src="website/assets/readme-banner.png" alt="Cliptorx — Raw footage. Refined stories." width="100%" />
</p>

<h1 align="center">Cliptorx</h1>
<p align="center"><strong>Any video. Your AI. Your rules.</strong><br/><em>Raw footage. Refined stories.</em></p>

<p align="center">
  <a href="https://github.com/Shraddhariyer/cliptorx/actions/workflows/ci.yml"><img src="https://github.com/Shraddhariyer/cliptorx/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Shraddhariyer/cliptorx/releases/tag/v0.3.0-beta.4"><img src="https://img.shields.io/badge/release-v0.3.0--beta.4-B8FF2C?labelColor=0D1014" alt="Release v0.3.0-beta.4" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-B8FF2C?labelColor=0D1014" alt="MIT License" /></a>
  <a href="https://shraddhariyer.github.io/cliptorx/"><img src="https://img.shields.io/badge/Website-Live_Docs-5EEAD4?labelColor=0D1014" alt="Website" /></a>
</p>

**Cliptorx** is an open-source, local-first video clipping and editing engine that transforms long-form videos into publish-ready content using your existing AI agent — across podcasts, interviews, university lectures, tutorials, vlogs, travel, fitness, cooking, product reviews, comedy, business webinars, gaming, and general video.

- **100% Free & Local-First:** No subscriptions, no mandatory API keys, no cloud uploads, no forced watermarks, and no duration caps.
- **Website:** [https://shraddhariyer.github.io/cliptorx/](https://shraddhariyer.github.io/cliptorx/)
- **Latest Public Beta:** [`v0.3.0-beta.4` (`0.3.0b4`)](https://github.com/Shraddhariyer/cliptorx/releases/tag/v0.3.0-beta.4)
(Windows tested | macOS & Linux experimental support)
---

## Quick Installation

Choose between AI agent-assisted installation or manual installation.

### Method 1 — AI Agent Setup (Recommended)

The easiest way to get started with Cliptorx.
No need to memorize commands or manually configure dependencies.

#### Step 1: Download & Extract

- [Download Cliptorx ZIP](https://github.com/Shraddhariyer/cliptorx/releases/download/v0.3.0-beta.4/cliptorx-v0.3.0b4.zip)
- Extract the ZIP file to a folder on your computer.

#### Step 2: Open in Your AI Agent

Open the extracted folder in a compatible AI coding agent:

- Google Antigravity
- Cursor
- Claude Code
- OpenAI Codex
- Gemini CLI
- GitHub Copilot Agent Mode
- OpenCode

Your AI agent must have terminal and local filesystem access.

#### Step 3: Ask Your Agent to Install Cliptorx

Simply copy and paste this prompt into your AI agent:

```text
Install and configure Cliptorx on my system.
Detect my operating system and hardware, install all required
dependencies, and verify the installation using:

cliptorx doctor --json

Resolve any environment issues before proceeding.
```

Your AI agent handles the installation and configuration for you.

#### Step 4: Provide a Video & Start Creating

Share a supported video URL or local video file with your AI agent.

```text
Convert this video into engaging YouTube Shorts and Instagram Reels.

Identify the best highlights, add animated captions,
apply smart vertical framing, and export the clips locally.

Video: <VIDEO_URL_OR_LOCAL_FILE_PATH>
```

That's it! Let Cliptorx do the magic.

#### Step 5: Customize Your Clips

Continue editing through natural-language instructions:

- "Make the clips shorter and more engaging."
- "Add animated captions in Hinglish."
- "Add my Instagram and YouTube handles."
- "Remove unnecessary pauses."
- "Focus on the most interesting moments."
- "Change the caption style."
- "Create a clean version without branding."
- "Export the clips in 9:16 format."

No complicated editing timelines. No mandatory subscriptions.
Just your AI agent and your creativity.

---

### Method 2 — Manual Installation

Prefer working directly with the terminal?
Install and run Cliptorx using the following commands.

#### Prerequisites

- **Python 3.10–3.14** (`>=3.10,<3.15`)
- **FFmpeg & FFprobe**
- **Deno or Node.js** *(optional; may be needed by yt-dlp
  for YouTube URLs)*

#### Install FFmpeg

**Windows:**

```powershell
winget install Gyan.FFmpeg
```

**macOS:**

```bash
brew install ffmpeg
```

**Linux (Debian/Ubuntu):**

```bash
sudo apt install ffmpeg
```

#### One-Command Non-Admin Setup

Run the appropriate command from the extracted Cliptorx folder.

**Windows PowerShell (non-admin):**

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile core
```

**Linux & macOS:**

```bash
bash ./install.sh --profile core
```

#### Alternative: Install via pip

```bash
# Core (clipping, Faster-Whisper, captions, branding, QA)
pip install -e .

# Core + Local FastAPI Web Studio (127.0.0.1)
pip install -e ".[studio]"

# Core + Optional Local Stdio MCP Server (cliptorx-mcp)
pip install -e ".[agent]"

# All features + development and testing suite
pip install -e ".[full]"
```

#### Verify Your Environment

```bash
cliptorx doctor --json
```

---

### Platform Compatibility

| Platform | Status |
|---|---|
| Windows | Tested |
| macOS (Intel & Apple Silicon) | Experimental |
| Linux | Experimental |

CPU processing is supported by the underlying engine.
NVIDIA CUDA acceleration is available on compatible systems,
subject to hardware and dependency configuration.

Apple Silicon users should use CPU mode until native
Apple GPU acceleration is supported.

Google Antigravity has been tested. Other listed AI agents
are intended to be compatible but have not all been
independently verified end-to-end.

> **Note:** Cliptorx is free and open-source. Your chosen
> AI agent may have its own usage limits or subscription costs.
> Initial installation and model downloads require internet
> access. Video processing takes place locally.

For detailed installation instructions, see the
[Installation Guide](docs/INSTALLATION.md) and
[Troubleshooting Guide](docs/TROUBLESHOOTING.md).

---

## Three Ways to Run Cliptorx

### 1. Natural-Language IDE Agent or CLI (`cliptorx`)

```bash
# Automatic content detection + publish-ready vertical clips
cliptorx clip ./podcast.mp4 --prompt "Find the most insightful moments and create professional short videos." --json

# Preserve slides & complete explanations in an educational lecture
cliptorx clip ./lecture.mp4 --prompt "Create educational shorts without cutting important explanations and preserve the slides." --json

# Post-render natural-language refinement (no re-transcription!)
cliptorx rerender ./output_project 01_opening-hook \
  --prompt "Make the captions smaller, remove zoom effects, add my YouTube @MyChannel handle, and generate a clean version" \
  --extend 2.0 --json

# Verify deterministic Technical QA (streams, A/V sync, -14 LUFS loudness, zero caption overlap)
cliptorx validate ./output_project --json
```

### 2. Portable Cross-Agent Skill & Local MCP (`cliptorx-mcp`)

Install the portable skill once so compatible IDE agents (Google Antigravity, Claude Code, OpenAI Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode) can invoke Cliptorx from any media folder:

```bash
cliptorx skill install --agent antigravity,claude,codex,cursor,gemini,copilot,opencode --scope user
cliptorx skill status --json

# Optional local stdio MCP server (workspace-sandboxed, zero network sockets)
pip install -e ".[agent]"
cliptorx-mcp --allow-dir ./videos
```

### 3. Optional Local Web Studio (`127.0.0.1`)

```bash
pip install -e ".[studio]"
cliptorx studio --open
```

---

## Key Capabilities

- **19 Content Categories + Conservative Auto-Detection:** Podcasts, Interviews, Educational, Tutorials, Presentations, Webinars, Vlogs, Travel, Storytelling, Comedy, Business, Product Reviews, Fitness, Cooking, News/Discussions, Sports, Gaming, Livestreams, and General fallback ([docs/CONTENT_CATEGORIES.md](docs/CONTENT_CATEGORIES.md)).
- **Multimodal Highlight Scoring:** Combines acoustic energy, conversational discourse/Q&A markers, optical motion, scene cuts, and chat replay velocity — supporting both quiet insightful conversations and silent visual demonstrations.
- **Multilingual Faster-Whisper Transcription:** GPU `float16` / CPU `int8` inference, word-level timestamps, Hinglish Romanization + automatic code-switching recovery, acoustic speaker diarization, custom vocabulary/glossaries, and hallucination filtering.
- **Adaptive Framing & Zero-Overlap Captions:** `duo` two-speaker split, active-speaker `crop`, full-frame `blur` (preserving slides/posture/products), `stack` / `pip`, `9:16` / `4:5` / `1:1` / `16:9`, and 6 ASS presets (`pill`, `minimal`, `cinematic`, `hormozi`, `mrbeast`, `karaoke`) plus `.srt` & `.vtt`.
- **Creator Branding & Unified Collision Avoidance:** Reusable creator profiles (`cliptorx onboard`), saved brand kits, vector social badges, logos, CTAs, and `clean.mp4` masters — never forcing a Cliptorx watermark.
- **Resumable SQLite Checkpointing & QA:** Stage checkpoints (`cliptorx.db`, `cliptorx resume <job_id>`), visual contact sheets (`review/<clip>/frames_grid.jpg`), and machine-readable `quality-report.json`.
- **Backward-Compatible `myclip` Migration:** Existing `~/MyClip` settings, creator profiles, brand kits, cached `~/.myclip/models`, and `myclip.db` job databases migrate non-destructively automatically or via `cliptorx migrate --json`.

---

## Documentation

- [Agent & CLI Guide](docs/AGENT_GUIDE.md)
- [Installation & Tiered Profiles](docs/INSTALLATION.md)
- [19 Content Categories Matrix](docs/CONTENT_CATEGORIES.md)
- [Local MCP Integration (`cliptorx-mcp`)](docs/MCP_INTEGRATION.md)
- [Real-World Acceptance Report](docs/REAL_WORLD_ACCEPTANCE.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Third-Party License Notices](docs/THIRD_PARTY_NOTICES.md)
- [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Changelog](CHANGELOG.md)

---

## Development & Verification

```bash
pip install -e ".[full]"
ruff check src tests scripts
pytest -v
python scripts/package_release.py
```

## License

Released under the [MIT License](LICENSE). Source videos and generated clips belong 100% to their creators.
