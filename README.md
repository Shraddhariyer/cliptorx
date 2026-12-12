<p align="center">
  <img src="website/assets/readme-banner.png" alt="Cliptorx — Raw footage. Refined stories." width="100%" />
</p>

<h1 align="center">Cliptorx</h1>
<p align="center"><strong>Any video. Your AI. Your rules.</strong><br/><em>Raw footage. Refined stories.</em></p>

<p align="center">
  <a href="https://github.com/Shraddhariyer/cliptorx/actions/workflows/ci.yml"><img src="https://github.com/Shraddhariyer/cliptorx/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Shraddhariyer/cliptorx/releases/tag/v0.3.0-beta.7"><img src="https://img.shields.io/badge/release-v0.3.0--beta.7-FF6333?labelColor=111111" alt="Release v0.3.0-beta.7" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-FF6333?labelColor=111111" alt="AGPL-3.0 License" /></a>
  <a href="https://shraddhariyer.github.io/cliptorx/"><img src="https://img.shields.io/badge/Website-Live_Docs-5EEAD4?labelColor=0D1014" alt="Website" /></a>
</p>

**Cliptorx** is an open-source, local-first video clipping and editing engine that transforms long-form videos into publish-ready content using your existing AI agent — across podcasts, interviews, university lectures, tutorials, vlogs, travel, fitness, cooking, product reviews, comedy, business webinars, gaming, and general video.

- **100% Free & Local-First:** No subscriptions, no mandatory API keys, no cloud uploads, no forced watermarks, and no duration caps.
- **Website:** [https://shraddhariyer.github.io/cliptorx/](https://shraddhariyer.github.io/cliptorx/)
- **Latest Public Beta:** [`v0.3.0-beta.7` (`0.3.0b7`)](https://github.com/Shraddhariyer/cliptorx/releases/tag/v0.3.0-beta.7)

---

## Quick Installation

### Prerequisites
- **Python 3.10–3.14** (`>=3.10,<3.15`)
- **FFmpeg & FFprobe** (`winget install Gyan.FFmpeg` on Windows · `brew install ffmpeg` on macOS · `sudo apt install ffmpeg` on Linux)
- **Deno or Node.js** *(optional; only needed by `yt-dlp` for YouTube URLs)*

### Creator-First Setup (Recommended)

1. Download and extract [`cliptorx-skill-v0.3.0b7.zip`](https://github.com/Shraddhariyer/cliptorx/releases/download/v0.3.0-beta.7/cliptorx-skill-v0.3.0b7.zip) (self-contained creator skill — or [`cliptorx-v0.3.0b7.zip`](https://github.com/Shraddhariyer/cliptorx/releases/download/v0.3.0-beta.7/cliptorx-v0.3.0b7.zip) for the full repository).
2. Open the extracted folder in your AI agent (Antigravity, Claude Code, Codex, Cursor, Gemini CLI, Copilot, or OpenCode).
3. Say: **"Install Cliptorx."**
4. Share a video link or file.
5. Start creating.

### Manual CLI Installation (Advanced)

```bash
# Windows PowerShell (non-admin)
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile core

# Linux & macOS
bash ./install.sh --profile core

# Or via pip directly:
pip install -e .             # Core (clipping, Faster-Whisper, captions, branding, QA)
pip install -e ".[studio]"   # + Local FastAPI Web Studio (127.0.0.1)
pip install -e ".[agent]"    # + Optional Local Stdio MCP Server (cliptorx-mcp)
pip install -e ".[full]"     # All features + dev/test suite
```

Verify your environment:

```bash
cliptorx doctor --json
```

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

Released under the [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE). Source videos, generated clips, captions, thumbnails, and creator-owned outputs belong 100% to their creators and are not subject to AGPL-3.0.

Created and developed by Shraddha Iyer. Copyright © 2026 Shraddha Iyer.
