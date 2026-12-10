# Cliptorx — Agent Instructions

Canonical guide: [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) · Skill: [.agents/skills/cliptorx/SKILL.md](.agents/skills/cliptorx/SKILL.md)

- Run `cliptorx doctor --json` to detect Python, FFmpeg, Whisper models, GPU/encoders, and AI brains.
- Use `cliptorx run job.yaml --json` or `cliptorx clip <source> --prompt "..." --json` for natural-language clipping.
- In Codex/OpenCode, use `--brain agent` if nested CLI calls are sandbox-restricted, or `--brain heuristic` / `--brain ollama` for local picking.
- Verify rendered outputs with `cliptorx validate <outdir> --json`.
- Run `pytest -v` and `ruff check src tests` after code changes.
