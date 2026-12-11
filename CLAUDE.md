# Cliptorx — Claude Code Instructions

Follow the canonical guide at [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) and skill spec at [.agents/skills/cliptorx/SKILL.md](.agents/skills/cliptorx/SKILL.md).

- When asked to install Cliptorx, handle `install.ps1`/`install.sh`, `cliptorx doctor --json`, and `cliptorx setup --verify-smoke` internally, then present the Creator Welcome from `docs/AGENT_GUIDE.md` without CLI/venv jargon.
- Run `cliptorx doctor --json` first to inspect hardware, encoders, and installed tools.
- Prefer `--json` when running CLI commands so you can verify output paths deterministically.
- When running inside Claude Code, use `--brain claude` (or `--brain agent` / `--brain heuristic`).
- Always run `pytest -v` and `ruff check src tests` after code edits.
