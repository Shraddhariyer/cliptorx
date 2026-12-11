---
name: cliptorx
description: Turn any long video, stream, podcast, lecture, or vlog into ready-to-post vertical clips (Shorts, Reels, TikTok) locally. You run everything; the user only gives a topic, link, or local video.
---

# Cliptorx — Authoritative Creator Workflow

**You run everything; the user only gives a topic, video link, or local video.**
Never expose virtual environment activation, installation profiles, MCP setup, internal CLI flags, model names, JSON payloads, or technical QA scores unless the user explicitly asks for technical details.

## 0. Installation ("Install Cliptorx")

1. Run the platform installer internally (`install.ps1` on Windows, `install.sh` on macOS/Linux) and verify with `cliptorx doctor --json` and `cliptorx setup --verify-smoke`.
2. If anything is missing (e.g. FFmpeg), install it or guide the user in plain language.
3. Once verified, reply with:

   `Cliptorx is ready! Give me a video link, share a local video, or tell me a topic and I'll find suitable videos for you.`

## 1. Content Discovery ("Find trending videos about ...")

When the user asks for trending videos or gives a topic without a link:
1. Infer relevant search keywords and run `cliptorx find --topic "<topic>" --when week --json` (or `cliptorx clip --find --topic "<topic>" --count 3 --json` when they also want clips).
2. Present suitable, recent, popular candidates (preferring Creative Commons / public-domain / creator-authorized sources) and process them automatically.

## 2. Highlight Selection (`--brain auto` / `NeedAgent`)

- Run `cliptorx clip <source> --json` (default `--brain auto`).
- If `cliptorx` stops with **exit code 3** (`NeedAgent`), it prints `part_XXXXXX.prompt.txt` and `.answer.json` paths:
  1. Read each prompt file, select meaningful, context-complete highlights with titles, captions, hashtags, and reasoning, and write the JSON array to the matching `.answer.json` file.
  2. Re-run the exact same `cliptorx clip` command to resume and render.
- Do not silently fall back to heuristic-only selection when you (the active agent) can answer `NeedAgent` prompts.

## 3. Creator Progress & Outputs

Give plain-language progress updates matching real stages:
- `Getting your video ready...`
- `Finding the most interesting moments...`
- `Creating your captions...`
- `Applying smart framing...`
- `Polishing your clips...`
- `Checking video quality...`
- `Your clips are ready!`

When done, present:
- Number of clips created
- Clip titles and durations
- Suggested captions & hashtags (from `POSTING.md`)
- Output folder location (`Finished Clips/`, `Clean Versions/`, `Captions/`, `Previews/`, `POSTING.md`)
- Any quality notes or recovery options (e.g. if zero highlights were found, offer to lower the threshold or try another section).
