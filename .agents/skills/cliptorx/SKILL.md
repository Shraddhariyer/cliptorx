---
name: cliptorx
description: Turn any long video, stream, podcast, lecture, or vlog into ready-to-post vertical clips (Shorts, Reels, TikTok) locally. You run everything; the user only gives a topic, link, or local video.
---

# Cliptorx — Authoritative Creator Workflow

**You run everything; the user only gives a topic, video link, or local video.**
Never expose virtual environment activation, installation profiles, MCP setup, internal CLI flags, model names, JSON payloads, or technical QA scores unless the user explicitly asks for technical details.

## Progress Updates (Plain Language)

During installation and processing, communicate meaningful stages in plain language without repetitive logs:
- `Checking your computer and required software...`
- `Installing the video processing tools...`
- `Configuring speech recognition models...`
- `Verifying the editing engine...`
- `Testing video discovery...`
- `Inspecting the source...`
- `Finding available captions...`
- `Analyzing the content...`
- `Selecting the strongest moments...` (and once selected, show proposed clip titles and durations)
- `Preparing selected clips...`
- `Generating and refining captions...`
- `Tracking subjects and applying adaptive editing...`
- `Rendering your clips...`
- `Verifying finished videos...`
- `Preparing posting information...`

## 0. Mandatory Installation Workflow ("Install Cliptorx")

When the user says **"Install Cliptorx"**, execute these steps automatically:
1. Inspect the operating system and hardware (CPU, GPU, RAM, disk space).
2. Check Python, FFmpeg, FFprobe, and required JS runtimes (Deno or Node for online video discovery/downloads).
3. Install missing system dependencies using supported methods (ask before anything requiring admin elevation).
4. Run the platform installer (`install.ps1` on Windows, `install.sh` on macOS/Linux) to configure the isolated Python environment and required packages.
5. Configure required speech recognition models and the appropriate AI highlight-selection backend.
6. Initialize output directories and creator settings.
7. Run `cliptorx doctor --json` to verify the environment.
8. Perform an actual content discovery test (e.g. `cliptorx find --topic "AI podcast" --count 2 --json`).
9. Perform a lightweight rendering verification (`cliptorx setup --verify-smoke`).
10. Resolve any recoverable failures before reporting completion.

### Mandatory Post-Installation Response

Only after verification passes, present this structured completion response using **actual** verification results (if any component is unavailable, optional, deferred, or failed, report its real status):

```markdown
### Cliptorx is ready!

### What has been set up
- **Video processing:** Local FFmpeg/FFprobe pipeline for cutting, reframing, and audio leveling.
- **AI-powered highlight detection:** Semantic moment selection using your active AI agent.
- **Multilingual transcription:** Local speech recognition including Hinglish and mixed-language audio.
- **Animated captions:** Word-by-word and preset caption styling.
- **Smart framing:** Automatic 9:16 vertical reframing, facecam/gameplay stacking, and speaker tracking.
- **Trending content discovery:** Built-in topic and creator watchlist search.
- **Creator branding:** Reusable channel watermarks, logos, and platform-safe overlays.
- **Local output storage:** Organized project folders with clips, previews, and `POSTING.md`.

### System verification
- **Python environment:** <actual status>
- **FFmpeg and FFprobe:** <actual status>
- **Required AI models:** <actual status>
- **Video discovery:** <actual status>
- **Rendering engine:** <actual status>
- **AI backend:** <actual status>
- **Output directory:** <actual path>

### What would you like to create?
1. **Share an online video link** — Paste a YouTube, Twitch, or Kick URL.
2. **Share a local video** — Point me to a video file on your computer.
3. **Discover trending videos** — Tell me a topic or niche and I'll find suitable videos.
4. **Try an automatic demonstration** — Let me run a quick demo with authorized footage.

### Example requests
- "Find trending AI podcasts and create five Shorts."
- "Find today's biggest GTA 6 streams and make three clips."
- "Turn my video into Reels with animated Hinglish captions."
- "Create educational clips with my channel branding."
- "Find interesting travel videos and make cinematic Shorts."

### Privacy and output information
All video processing runs locally on your computer, and your finished clips are saved to `<actual output directory>`. Cliptorx itself is free and open-source (GNU AGPL-3.0) with no mandatory paid APIs or subscriptions, though your external AI agent may have its own usage limits or costs.
```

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
- **Always use the official Cliptorx CLI pipeline (`cliptorx clip`, `cliptorx analyze`, `cliptorx resume`, `cliptorx review`):**
  - Remote videos automatically inspect available source captions first (`--tx-strategy auto`, or `--tx-strategy captions_assist` / `--tx-strategy audio`), validate them for semantic highlight discovery, download only selected clip segments, and refine final clip captions locally with Whisper.
  - To supply externally retrieved captions (`.json3`, `.vtt`, `.srt`, `.json`), pass `--captions <path>`.
  - To render semantically selected highlight ranges directly through the official pipeline (preserving QA, `POSTING.md`, `PROJECT_SUMMARY.md`, and job tracking), pass `--highlights <picks.json>` (or `"start-end:Title,..."`).
  - To resume an interrupted job (optionally switching strategy or supplying `--captions` / `--highlights`), run `cliptorx resume <job_id> --json`.
  - Never import private rendering helpers (`_render_from_source`) or bypass Cliptorx with ad-hoc FFmpeg scripts.

## 3. Creator Outputs

Before writing your final response to the creator, **always read the generated `POSTING.md` and `PROJECT_SUMMARY.md`** in the project folder so every detail comes from verified engine output. Never invent dialogue, reactions, events, or audience statistics.

Present a complete, ready-to-post delivery report including:
- **Summary header:** Number of clips created, aspect ratio & caption language, project folder link, `POSTING.md` link, and source attribution / permission reminder.
- **For every clip individually:**
  1. **Clickable video file link** (and publish folder copy)
  2. **Engaging, accurate title**
  3. **Duration & source timestamp range** (e.g., `47s · from 0:15:31 (0:15:31 -> 0:16:18)`)
  4. **Format, applied layout & caption style** (e.g., `1080x1920 (9:16) · dynamic_split / crop · Hindi (hormozi)`)
  5. **Thumbnail preview** (clickable link to `thumbnails/<id>.jpg` or `checks/<id>.jpg`)
  6. **Editorial highlight score** (explicitly framed as an estimate based on hook, context, engagement, and payoff — never as a guaranteed virality prediction) and **why this moment works**
  7. **Ready-to-paste posting copy:** Social media caption, YouTube Shorts description, Instagram Reels caption, TikTok caption, hashtags, and suggested keywords
  8. **Quality notes** (if any limitations or fallbacks occurred)
- **Follow-up editing options:** Offer next steps (adjusting captions, switching layout, extending/trimming endings, removing watermarks/BGM, or cutting more moments).
