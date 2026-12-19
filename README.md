# Cliptorx

**Raw footage. Refined stories.**

Turn long-form online videos and streams into engaging short vertical clips using your preferred AI agent. Cliptorx handles audio acquisition, Faster-Whisper transcription, highlight selection, automatic framing, animated captions, title cards, and rendering on your computer.

- **Local video & audio processing:** Audio/video downloading, Faster-Whisper transcription, OpenCV face detection, and FFmpeg rendering run locally on your machine without mandatory Cliptorx hosting.
- **Your existing AI agent:** Moment selection uses your preferred AI agent (`claude`, `codex`, `gemini`, `opencode`, or `--brain agent`). External AI agents may consume their own subscription allowance or API credits.
- **Improved transcription & multilingual captions:** Fast `tiny` scanning + `small` clip captions with hardware-aware CUDA/CPU fallback, Hindi & Hinglish options (`--language hinglish`, `--language hi`, `romanize`), and script-appropriate ASS subtitle fonts.
- **Automatic framing & deliverables:** `stack`, `crop`, and `blur` 9:16 layouts, `-14 LUFS` audio normalization, title cards, `checks/*.jpg` contact sheets, `clips.json`, and `POSTING.md`.
- **Tested on Windows:** Verified end-to-end on Windows 11. macOS and Linux scripts are included from upstream Stream Clips and are not yet end-to-end verified in this release.

## Prerequisites

- **AI Coding Agent:** Claude Code, Codex, Gemini CLI, OpenCode, or an IDE agent supporting `--brain agent`.
- **FFmpeg & FFprobe:** `winget install Gyan.FFmpeg` (Windows) · `brew install ffmpeg` (macOS)
- **JavaScript runtime (for YouTube via `yt-dlp`):** `winget install DenoLand.Deno` or Node.js
- **Python 3.9+** (Windows: `winget install Python.Python.3.12`)
- ~1–2 GB free disk space for the private Python environment and Whisper models

## Install

1. Download [`cliptorx.zip`](https://shraddhariyer.github.io/cliptorx/cliptorx.zip) (and verify against [`SHA256SUMS.txt`](https://shraddhariyer.github.io/cliptorx/SHA256SUMS.txt)).
2. Extract it into your AI agent's skills folder (or your workspace) and open a new session.
3. Ask your AI agent:
   > Read `SKILL.md` in this folder, run `scripts/setup_env.py` until it prints READY, and run `scripts/streamclips.py doctor` to verify the setup.

## Example Prompts

- *"Find today's biggest Valorant streams and make 3 clips from each."*
- *"Clip this stream: `<YouTube URL>`. Focus on the funniest moments."*
- *"Make 2 Hindi/Hinglish clips from `0:00:00-0:10:00` of `<YouTube URL>`."*

## Files

- `SKILL.md` · `AGENTS.md` · `GEMINI.md` — AI-agent skill instructions
- `scripts/setup_env.py` — creates `~/.streamclips/venv` and downloads Faster-Whisper + YuNet face models
- `scripts/streamclips.py` & `scripts/sc/` — discovery, audio-first download, transcription, framing, ASS captions, title cards, and rendering
- `watchlist.txt` — creator watchlist template
- `LICENSE` — GNU AGPL-3.0

## License & Attribution

Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](LICENSE).
Created and maintained for Cliptorx by **Shraddha Iyer** (Copyright © 2026 Shraddha Iyer), built upon the original **Stream Clips** architecture.
