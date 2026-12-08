# myclip Architecture Overview

`myclip` is organized as a modular local-first Python package under `src/myclip/`:

```text
User / Coding Agent (Natural Language or YAML/JSON JobSpec)
        │
        ▼
  cli.py + schema.py (JobSpec v1.0, --prompt, --json, --jsonl-events)
        │
        ▼
  store.py (SQLite Checkpoints & Cancel Flags in myclip.db)
        │
        ├──► media.py + security.py (Local/Dir/OBS/yt-dlp + SSRF & Fingerprint)
        │
        ├──► transcribe.py (Faster-Whisper, Hinglish Romanize, Diarize, Translate)
        │
        ├──► vision.py + profiles.py + highlights.py + brains.py
        │      (Audio Spikes + Visual Motion/Cuts + Speech + Chat -> Picked Clips)
        │
        ├──► produce.py + frame.py + subs.py + effects.py + branding.py + exports.py
        │      (Smart Layouts, ASS/SRT/VTT, Mastering/Ducking, Brand Kits, Clean/Platform Exports)
        │
        └──► qa.py (quality-report.json: ebur128 LUFS, blackdetect, silencedetect, A/V sync)
```

## Parallel Interfaces

1. **IDE Agents & CLI (`cli.py`):** Structured `--json` / `--jsonl-events` interface with deterministic exit codes (`0` OK, `1` failure, `3` waiting for `--brain agent` response).
2. **Local Web Studio (`web/app.py`):** FastAPI dashboard (`127.0.0.1:8765`) for reviewing clips, trimming clip boundaries (`src.orig.mp4`), word-level caption undo/redo, visual facecam dragging, Brand Kits, batch re-rendering, and viewing QA reports.
3. **Optional Live Watcher (`live.py`):** Isolated rolling FFmpeg ring-buffer and OBS directory monitor triggered by audio spikes or trigger files (`myclip live`).
