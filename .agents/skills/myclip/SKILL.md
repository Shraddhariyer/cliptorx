---
name: myclip
description: Turns long livestreams and local videos into captioned vertical clips (TikTok, Reels, YouTube Shorts) with accurate Whisper transcription, styled caption presets, smart speaker framing, jump cuts, and a local Web Studio.
---

# myclip Agent Skill

Turn streams (YouTube, Twitch, Kick) or local video files into polished short clips using the `myclip` package at the repository root.

## Commands

Run via installed CLI (`myclip ...`) or `python -m myclip ...`:

- `myclip doctor` — Check ffmpeg, ffprobe, deno/node, Whisper, YuNet, CUDA GPU, and AI backends.
- `myclip setup` — Install dependencies into `~/.myclip` and pre-download Whisper + YuNet models.
- `myclip find --topic "Valorant"` — Discover top recent streams.
- `myclip clip <URL_OR_LOCAL_VIDEO> --topic "GTA 6"` — Transcribe, pick moments, frame, caption, and export `.mp4` + `.srt` + `POSTING.md`.
- `myclip studio --open` — Launch the local Web Studio to preview, edit captions, drag-select facecam boxes, and re-render clips.

## Recommended Flags

- `--brain agent` — Stop with exit code 3 and write `part_*.prompt.txt` files for the host AI agent to answer, then re-run the exact same command.
- `--brain heuristic` — Run 100% offline with zero LLM calls (audio + chat + cadence scoring).
- `--brain ollama` — Use local Ollama LLM (`qwen2.5:7b` by default).
- `--language hinglish` — Transcribe mixed Hindi + English speech cleanly in Roman script.
- `--preset hormozi|pill|mrbeast|karaoke|minimal` — Select caption preset.
- `--punch-zoom` / `--jump-cuts` — Add subtle reaction zoom bursts or trim dead-air silences.
- `--cam x,y,w,h` — Override facecam box manually (or drag-select visually in `myclip studio`).
