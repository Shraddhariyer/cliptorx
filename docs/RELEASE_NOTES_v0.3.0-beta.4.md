# Cliptorx v0.3.0-beta.4 (`0.3.0b4`) — First Public Beta

**Cliptorx** — *Raw footage. Refined stories.* — is an open-source (MIT), local-first video clipping and editing engine that turns long-form video into publish-ready clips using your existing AI agent. It is the project formerly named `myclip`.

> This is a **beta / prerelease**, not a stable 1.0.

## What it does
Faster-Whisper transcription (CPU/GPU, Hinglish & mixed-language handling, diarization), multimodal highlight selection across 19 content categories with a conservative general fallback, adaptive framing (`duo`, `crop`, `blur`, `stack`, `pip`), zero-overlap animated captions, optional creator branding/watermarks, natural-language creation and post-render refinement, technical QA, SQLite checkpointing/resume, publish-ready folders, an optional loopback Web Studio, a portable agent skill, and an optional local stdio MCP server (`cliptorx-mcp`). No account, subscription, API key, or upload is required.

## Install
1. Download `cliptorx-v0.3.0b4.zip`, verify against `SHA256SUMS.txt`, extract.
2. Windows (non-admin): `powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile core` — Linux/macOS: `bash ./install.sh --profile core`.
3. `cliptorx doctor --json`, then open the folder in your IDE agent or install the portable skill (`cliptorx-skill-v0.3.0b4.zip` or `cliptorx skill install`). The skill requires the installed engine.

Prerequisites: Python 3.10–3.14, FFmpeg/FFprobe (Deno or Node only for YouTube URLs).

## Measured install footprint (Windows 11, Python 3.14.4, CPU)
| Profile | Packages | Venv size |
|---|---:|---:|
| core | 42 | 481.6 MB |
| studio | 53 | 488.3 MB |
| agent (MCP) | 59 | 522.1 MB |
| full | 68 | 528.0 MB |

Whisper models download on first use (e.g. `tiny` ≈ 149 MB cached). Source ZIP is ~0.5 MB.

## Real-world acceptance (v0.3.0b3 engine, same pipeline)
10 CC/Public-Domain recordings were processed on CPU (12.6-min podcast, 39.2-min lecture, interview, portrait multilingual speech, 720p/8K gameplay, product demo, vlogs, 15-min low-res video) with source SHA-256 immutability verified; see [docs/REAL_WORLD_ACCEPTANCE.md](REAL_WORLD_ACCEPTANCE.md). Technical QA is separate from editorial review. Release-specific checks for 0.3.0b4 are listed in the GitHub release notes.

## Migrating from myclip
Settings, creator profiles, brand kits, watchlist and `myclip.db` migrate non-destructively (`cliptorx migrate --json`, or automatically). Old files are never deleted. `MYCLIP_*` env vars are still honored.

## Verified vs. unverified environments
- **Live-tested:** Windows 11 + Python 3.14 (CLI, installer, Whisper, FFmpeg, MCP stdio, Antigravity skill discovery).
- **CI-configured (see Actions for results):** Ubuntu and Windows matrix.
- **Format/installer-verified only:** Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode skill/MCP config writers; macOS `install.sh`.

## Known limitations
- Use `--model small`/`medium`/`large-v3` and `--vocab` for non-English speech and proper nouns; `tiny` mis-transcribed Estonian and a proper name in testing.
- Pure conversational Hindi/Tamil, multi-camera studio podcasts, live streamer facecams and live full-body workout footage were not tested with real footage.
- CPU-only rendering takes roughly 1–4.5 minutes per tested video.
- Third-party IDE agents may have their own cost/usage limits.

## Licensing
MIT. Platform badges are drawn procedurally; no fonts or third-party icons are bundled. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Demo frames on the website come from Wikimedia Commons public-domain / CC BY 3.0 sources with attribution on the page.
