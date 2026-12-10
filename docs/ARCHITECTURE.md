# cliptorx Architecture Overview

`cliptorx` is organized as a modular local-first Python package under `src/cliptorx/`:

```text
User / Coding Agent (Natural Language or YAML/JSON JobSpec)
        │
        ▼
  cli.py + schema.py + creator.py
  (JobSpec v1.0, Creator Profiles, --prompt, --json, --jsonl-events)
        │
        ▼
  store.py (SQLite Checkpoints & Cancel Flags in cliptorx.db)
        │
        ├──► media.py + security.py (Local/Dir/OBS/yt-dlp + SSRF & Fingerprint)
        │
        ├──► transcribe.py (Faster-Whisper, Hinglish Romanize, Diarize, Translate)
        │
        ├──► vision.py + profiles.py + highlights.py + brains.py
        │      (Audio Spikes + Visual Motion/Cuts + HUD/Chat -> Quality-First Picks)
        │
        ├──► produce.py + editing.py + frame.py + subs.py + effects.py + branding.py + exports.py
        │      (10 Editing Styles + EDL, HUD/PiP/Stack Framing, ASS/SRT/VTT, Mastering, Brand Kits)
        │
        └──► qa.py + review.py + pipeline.py
               (quality-report.json, review/<clip>/ Contact Sheets, Bounded Auto-Fix, publish/<clip>/, PROJECT_SUMMARY.md)
```

## Core Interfaces

1. **IDE Agents & CLI (`cli.py`):** Structured `--json` / `--jsonl-events` interface with deterministic exit codes (`0` OK, `1` failure, `3` waiting for `--brain agent` response), creator onboarding (`cliptorx onboard`, `cliptorx profile`), and visual QA review (`cliptorx review`).
2. **Local Web Studio (`web/app.py`):** FastAPI dashboard (`127.0.0.1:8765`) for reviewing clips, trimming clip boundaries (`src.orig.mp4`), word-level caption undo/redo, visual facecam dragging, Brand Kits, batch re-rendering, and viewing QA reports.
3. **Optional Live Watcher (`live.py`):** Isolated rolling FFmpeg ring-buffer and OBS directory monitor triggered by audio spikes or trigger files (`cliptorx live`).
