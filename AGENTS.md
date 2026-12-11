# Cliptorx — Agent Instructions

Canonical guide: [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) · Skill: [.agents/skills/cliptorx/SKILL.md](.agents/skills/cliptorx/SKILL.md)

- When asked to install Cliptorx, run `install.ps1` / `install.sh` + `cliptorx doctor --json` + `cliptorx setup --verify-smoke` internally, then present the Creator Welcome from `docs/AGENT_GUIDE.md` (no CLI/venv jargon unless asked).
- Run `cliptorx doctor --json` to detect Python, FFmpeg, Whisper models, GPU/encoders, and AI brains.
- Use `cliptorx run job.yaml --json` or `cliptorx clip <source> --prompt "..." --json` for natural-language clipping.
- In Codex/OpenCode, use `--brain agent` if nested CLI calls are sandbox-restricted, or `--brain heuristic` / `--brain ollama` for local picking.
- Verify rendered outputs with `cliptorx validate <outdir> --json`.
- Run `pytest -v` and `ruff check src tests` after code changes.
