---
name: myclip
description: Local-first, open-source AI video clipping toolkit. Converts natural-language requests and long videos/streams into vertical shorts with accurate multilingual/Hinglish Whisper captions, smart speaker framing, branding watermarks, and QA validation.
---

# myclip Skill

Canonical documentation: [docs/AGENT_GUIDE.md](../../../docs/AGENT_GUIDE.md)

## Quick Workflow for IDE Agents

1. **Check environment & hardware:** `myclip doctor --json`
2. **Clip via natural-language prompt or JobSpec YAML:**
   - `myclip clip <URL_OR_PATH> --prompt "Find the funniest moments, 5 vertical clips, Hinglish captions" --json`
   - `myclip run job.yaml --json`
   - `myclip analyze <URL_OR_PATH> --json` (fast analysis without rendering)
3. **Verify outputs:** `myclip validate <output_dir> --json`
4. **Interactive Studio (optional):** `myclip studio --open`

## Key Flags

- `--brain auto|agent|heuristic|ollama|openai|claude|codex|gemini|opencode`
- `--mode gaming|podcast|interview|educational|tutorial|vlog|cinematic|sports|reaction|livestream|general|auto`
- `--language auto|hinglish|en|hi|mr|ta|te|bn|es`
- `--preset hormozi|pill|mrbeast|karaoke|minimal|none`
- `--layout auto|stack|crop|duo|blur` | `--aspect 9:16|4:5|1:1|16:9`
- `--punch-zoom` | `--jump-cuts` | `--watermark "@handle"`
- `--json` / `--jsonl-events` for structured machine output
