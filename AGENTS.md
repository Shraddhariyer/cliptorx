# myclip — Agent Instructions

Canonical guide: [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) · Skill: [.agents/skills/myclip/SKILL.md](.agents/skills/myclip/SKILL.md)

- Run `myclip doctor --json` to detect Python, FFmpeg, Whisper models, GPU/encoders, and AI brains.
- Use `myclip run job.yaml --json` or `myclip clip <source> --prompt "..." --json` for natural-language clipping.
- In Codex/OpenCode, use `--brain agent` if nested CLI calls are sandbox-restricted, or `--brain heuristic` / `--brain ollama` for local picking.
- Verify rendered outputs with `myclip validate <outdir> --json`.
- Run `pytest -v` and `ruff check src tests` after code changes.
