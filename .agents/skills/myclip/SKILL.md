---
name: myclip
description: Universal local-first open-source video clipping and automated editing toolkit for IDE coding agents across podcasts, interviews, lectures, fitness, travel vlogs, product reviews, comedy, gaming, and general video. Transcribes multilingual/Hinglish speech with Faster-Whisper, detects multimodal highlights, adapts framing (duo, crop, blur, stack, stack_bottom, pip), burns captions, adds optional creator branding, creates publish-ready packages, and runs automated QA + visual review.
---

# myclip Skill

Operate `myclip` from any repository or workspace cleanly without modifying `myclip` source code. Check installed CLI path / skill health via `myclip skill status --json` or `myclip doctor --json`.

## Agent Workflow

1. **Inspect environment & saved creator profile**
   ```bash
   myclip doctor --json
   myclip profile show --json
   ```
   (When `myclip[agent]` MCP tools are enabled, call `doctor_hardware` and `manage_creator_profile` directly.)
   If no profile is configured, onboard once with `myclip onboard` — ask only missing fields (`creator_name`, handles, preferred mode/caption style).

2. **Compile & validate natural-language JobSpec**
   ```bash
   myclip clip "<source>" --prompt "<natural-language request>" --save-job job.yaml --dry-run --json
   ```

3. **Execute end-to-end clipping**
   ```bash
   myclip run job.yaml --jsonl-events
   # or directly:
   myclip clip "<source>" --prompt "<request>" --json
   ```
   - Supported `--brain` backends: `auto`, `agent` (for sandboxed IDE picking with exit code `3`), `heuristic` (100% offline), `ollama`, `claude`, `codex`, `gemini`, `opencode`, `openai`.
   - Over MCP (`myclip mcp`), call `start_clip_job` for non-blocking background runs and poll `get_job_status`.

4. **Visual QA Review & Bounded Fixes**
   Inspect `<outdir>/review/<clip_id>/frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, and `watermark_preview.jpg` (or use `review.json` diagnostics):
   ```bash
   myclip review "<outdir>" --auto-fix --json
   # or targeted fixes (max 2 bounded attempts):
   myclip review "<outdir>" --clip-id "<clip_id>" --fix move_captions_up,shrink_watermark --json
   ```

5. **Final Verification & Publish Outputs**
   ```bash
   myclip validate "<outdir>" --json
   ```
   Deliver paths from `<outdir>/PROJECT_SUMMARY.md` and `<outdir>/publish/<clip_id>/` (`final.mp4`, optional `clean.mp4`, `thumbnail.jpg`, `captions.srt`, `metadata.json`, `caption.txt`).

## Extended References
- Workflows & natural-language overrides: [references/AGENT_WORKFLOWS.md](references/AGENT_WORKFLOWS.md)
- Optional local stdio MCP setup: [references/MCP_SETUP.md](references/MCP_SETUP.md)
