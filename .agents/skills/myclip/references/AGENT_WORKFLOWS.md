# myclip — Agent Workflows & JobSpec Reference

Use this reference when running `myclip` inside any workspace or IDE coding agent without modifying `myclip` source files.

## 1. Non-Destructive Workflow Order
1. **Check environment once:** `myclip doctor --json` (or MCP tool `doctor_hardware`).
2. **Reuse creator preferences:** `myclip profile show --json` (only prompt for missing onboarding info via `myclip onboard` / `onboard_creator`).
3. **Compile or validate natural-language requests cleanly:**
   ```bash
   myclip clip "<source>" --prompt "<request>" --save-job job.yaml --dry-run --json
   ```
4. **Run clipping locally:**
   - Short or synchronous runs: `myclip clip "<source>" --prompt "<request>" --json` or `myclip run job.yaml --json`
   - Long streams inside MCP hosts: call `start_clip_job` (returns `job_id` immediately) and poll `get_job_status(job_id)` periodically.
5. **Inspect visual QA bundles & apply bounded fixes (max 2 attempts):**
   - Inspect `<outdir>/review/<clip_id>/frames_grid.jpg`, `caption_preview.jpg`, `framing_preview.jpg`, `watermark_preview.jpg`, and `review.json`.
   - Apply targeted fixes only when needed:
     ```bash
     myclip review "<outdir>" --clip-id "<clip_id>" --fix move_captions_up,shrink_watermark --json
     ```
6. **Verify and present outputs:**
   - Run `myclip validate "<outdir>" --json`.
   - Deliver paths under `<outdir>/publish/<clip_id>/` (`final.mp4`, `clean.mp4` when requested, `thumbnail.jpg`, `captions.srt`, `metadata.json`, `caption.txt`) and `<outdir>/PROJECT_SUMMARY.md`.

## 2. Natural-Language Override Mapping
- `"podcast"` / `"interview"` / `"lecture"` / `"fitness"` / `"cooking"` / `"travel"` / `"product review"` / `"comedy"` / `"gaming"` -> selects matching `ContentProfile` pacing, framing, and highlight scoring; `"decide which editing style would suit it best"` stays in safe `mode: auto`
- `"without cutting ..."` / `"preserving complete answers"` -> forces `jump_cuts: false` to keep setup questions, explanations, and punchlines intact
- `"entire body visible"` / `"keep slides visible"` / `"preserve the product"` -> sets `preserve_full_frame: true` + `layout: blur` so critical subjects/diagrams are never cropped off
- `"cinematic"` / `"more cinematic than usual"` -> `editing_style: cinematic`, `cap_preset: cinematic` (`minimal captions` takes precedence as `cap_preset: minimal` when requested)
- `"remove instagram"` / `"youtube only"` -> removes unwanted handle from active job without altering saved profile
- `"even when nobody is speaking"` -> multimodal `vision.py` motion/cut/HUD fallback (`--brain heuristic` or visual scoring)
- `"genuinely interesting only"` / `"quality over quantity"` -> `quality_mode: quality_first`, `min_score: 52` (returns honest shortfall if fewer strong hooks exist)
- `"clean and captioned"` -> `export_clean: true` + final captioned MP4
- `"GTA"` / `"BGMI"` / `"Valorant"` -> `--game-preset ...` preserving HUD zones (`pip`, `stack`, `stack_bottom`)
