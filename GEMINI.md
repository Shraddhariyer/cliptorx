# Cliptorx — Gemini CLI & Antigravity Instructions

Canonical guide: [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) · Skill: [.agents/skills/cliptorx/SKILL.md](.agents/skills/cliptorx/SKILL.md)

- When asked to install Cliptorx, handle `install.ps1`/`install.sh`, `cliptorx doctor --json`, and `cliptorx setup --verify-smoke` internally, then present the Creator Welcome from `docs/AGENT_GUIDE.md` without CLI/venv jargon.
- Run `cliptorx doctor --json` first to inspect hardware, encoders, and models.
- Convert natural-language requests into validated `JobSpec` configs (`cliptorx clip <src> --prompt "..." --json` or `cliptorx run job.yaml --json`).
- Inside Gemini CLI, use `--brain gemini`, `--brain agent`, or `--brain heuristic`.
- Verify outputs with `cliptorx validate <outdir> --json`.
