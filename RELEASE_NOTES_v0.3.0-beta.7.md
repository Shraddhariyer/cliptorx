# Cliptorx v0.3.0-beta.7 (`0.3.0b7`) — Self-Contained Creator Skill & Quality Fixes

Created and developed by Shraddha Iyer. Copyright © 2026 Shraddha Iyer.  
Licensed under **GNU AGPL-3.0** (`LICENSE`).

## Highlights
- **Self-Contained Creator Skill (`cliptorx-skill-v0.3.0b7.zip`):** Bundles `SKILL.md`, agent pointers, installers, and the full Cliptorx processing engine in one archive.
- **Verified Creator Onboarding (`CREATOR_READY.md`):** Setup verifies Python, FFmpeg/FFprobe, rendering, and outputs a structured creator summary.
- **Multilingual Caption Shaping:** Script-aware fonts (`Nirmala UI`, `Noto Sans Devanagari`/`Tamil`/`Telugu`, `Malgun Gothic`) with `Spacing=0` for complex scripts, grapheme-safe highlighting, and UTF-8 BOM output.
- **Portrait Subject Framing:** Automatic one-time YuNet (~230 KB) face model download and temporal performer tracking across stage movement.
- **Caption-Assisted Pipeline & Recovery:** Public `--captions`, `--highlights`, and `--tx-strategy` options, 48 kHz audio export, cross-drive `shutil.move`, and PID-aware interrupted job recovery.
