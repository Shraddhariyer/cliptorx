---
name: cliptorx
description: Universal local-first open-source video clipping and automated editing engine for IDE coding agents across podcasts, interviews, lectures, fitness, travel vlogs, product reviews, comedy, gaming, and general video. Transcribes multilingual/Hinglish speech with Faster-Whisper, detects multimodal highlights, adapts framing (duo, crop, blur, stack, stack_bottom, pip), burns captions, adds optional creator branding, creates publish-ready packages, and runs automated QA + visual review.
---

# Cliptorx Skill

Operate `cliptorx` (*Raw footage. Refined stories.*) from any repository or workspace cleanly without modifying `cliptorx` source code. Check installed CLI path / skill health via `cliptorx skill status --json` or `cliptorx doctor --json`.

## Creator-First Onboarding

When asked **"Install Cliptorx."**, handle OS/hardware detection, `.venv` setup (`install.ps1` / `install.sh`), `cliptorx doctor --json`, and `cliptorx setup --verify-smoke` internally. Never claim success unless verification passes. Then welcome the user with:
- 🎬 **Cliptorx is ready!** — *What would you like to create today?* (`1. Paste a video link`, `2. Share a video from your computer`, `3. Discover trending videos in your favourite niche`, `4. Surprise me with a demo`). Use human-friendly progress updates (`Getting your video ready...`, `Finding the most interesting moments...`, `Creating your captions...`, `Applying smart framing...`, `Polishing your clips...`, `Checking video quality...`, `Your clips are ready!`) and never expose venv/CLI/MCP jargon unless asked.

## Agent Workflow

1. **Inspect environment & saved creator profile**
   ```bash
   cliptorx doctor --json
   cliptorx profile show --json
   ```
   (When `cliptorx[agent]` MCP tools are enabled via `cliptorx-mcp`, call `doctor_hardware` and `manage_creator_profile` directly.)
   If no profile is configured, onboard once with `cliptorx onboard` — ask only missing fields (`creator_name`, handles, preferred mode/caption style). Legacy `myclip` settings, profiles, brand kits, and job databases migrate automatically or via `cliptorx migrate --json`.

2. **Compile & validate natural-language JobSpec**
   ```bash
   cliptorx clip "<source>" --prompt "<natural-language request>" --save-job job.yaml --dry-run --json
   ```

3. **Execute end-to-end clipping**
   ```bash
   cliptorx run job.yaml --jsonl-events
   # or directly:
   cliptorx clip "<source>" --prompt "<request>" --json
   ```
   - Supported `--brain` backends: `auto`, `agent` (for sandboxed IDE picking with exit code `3`), `heuristic` (100% offline), `ollama`, `claude`, `codex`, `gemini`, `opencode`, `openai`.
   - Over MCP (`cliptorx-mcp` / `cliptorx mcp`), call `start_clip_job` for non-blocking background runs and poll `get_job_status`.

4. **Visual QA Review & Natural-Language Refinement**
   Inspect `<outdir>/review/<clip_id>/frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, and `watermark_preview.jpg` (or use `review.json` diagnostics):
   ```bash
   cliptorx review "<outdir>" --auto-fix --json
   # targeted post-render natural-language refinements:
   cliptorx rerender "<outdir>" "<clip_id>" --prompt "Make captions smaller and generate a clean version" --json
   ```

5. **Final Verification & Publish Outputs**
   ```bash
   cliptorx validate "<outdir>" --json
   ```
   Deliver paths from `<outdir>/PROJECT_SUMMARY.md` and `<outdir>/publish/<clip_id>/` (`final.mp4`, optional `clean.mp4`, `thumbnail.jpg`, `captions.srt`, `metadata.json`, `caption.txt`).

## Extended References
- Workflows & natural-language overrides: [references/AGENT_WORKFLOWS.md](references/AGENT_WORKFLOWS.md)
- Optional local stdio MCP setup (`cliptorx-mcp`): [references/MCP_SETUP.md](references/MCP_SETUP.md)
