---
name: myclip
description: Local-first open-source video clipping toolkit for IDE coding agents. Transcribes multilingual/Hinglish speech with Faster-Whisper, detects multimodal highlights, frames vertical shorts (stack, stack_bottom, pip, duo, crop, blur), burns captions, adds creator branding, creates publish-ready packages, and runs automated QA + visual review.
---

# myclip Skill

Use `myclip` locally from any extracted folder or repository checkout without cloud backends, accounts, or mandatory paid APIs.

## Agent Workflow

1. **Check environment & creator profile**
   ```bash
   myclip doctor --json
   myclip profile show --json
   ```
   If no profile exists and the user hasn't provided creator handles/defaults yet, run `myclip onboard` (only asking for missing preferences).

2. **Compile & verify natural-language JobSpec**
   ```bash
   myclip clip "<source>" --prompt "<natural-language request>" --save-job job.yaml --dry-run --json
   ```

3. **Execute end-to-end clipping**
   ```bash
   myclip run job.yaml --jsonl-events
   # or directly:
   myclip clip "<source>" --prompt "<request>" --style viral_gaming --game-preset bgmi --watermark-mode animated --json
   ```
   Supported `--brain` backends: `auto`, `agent` (for sandboxed IDE reasoning with exit code `3`), `heuristic` (100% offline), `ollama`, `claude`, `codex`, `gemini`, `opencode`, `openai`.

4. **Visual QA Review & Bounded Fixes**
   Inspect generated `<outdir>/review/<clip_id>/frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, and `watermark_preview.jpg` (or fall back to `review.json` diagnostics):
   ```bash
   myclip review "<outdir>" --auto-fix --json
   # or targeted bounded fixes (max 2 passes):
   myclip review "<outdir>" --clip-id "<clip_id>" --fix move_captions_up,shrink_watermark --json
   ```

5. **Final Verification & Publish Outputs**
   ```bash
   myclip validate "<outdir>" --json
   ```
   Always report `<outdir>/PROJECT_SUMMARY.md` and `<outdir>/publish/<clip_id>/` (containing `final.mp4`, optional `clean.mp4`, `thumbnail.jpg`, `captions.srt`, `metadata.json`, `caption.txt`).

## Reference Options
- **Content profiles (`--mode`):** `auto`, `gaming`, `podcast`, `interview`, `educational`, `tutorial`, `vlog`, `cinematic`, `sports`, `reaction`, `livestream`, `general`.
- **Editing styles (`--style`):** `custom`, `viral_gaming`, `clean_gaming`, `cinematic`, `podcast`, `educational`, `storytelling`, `funny_moments`, `minimal`, `high_energy`.
- **Caption presets (`--preset`):** `hormozi`, `karaoke`, `pill`, `minimal`, `mrbeast`, `cinematic`, `none`.
- **Framing layouts (`--layout`):** `auto`, `stack`, `stack_bottom`, `pip`, `crop`, `duo`, `blur` (`--game-preset valorant|cs2|bgmi|gta|minecraft`).
- **Additional commands:** `myclip setup`, `myclip analyze`, `myclip render`, `myclip rerender`, `myclip brand`, `myclip profile`, `myclip studio --open`, `myclip live`, `myclip status`, `myclip resume`.
