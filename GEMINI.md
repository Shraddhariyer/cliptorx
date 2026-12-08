# myclip — Gemini CLI & Antigravity Instructions

Canonical guide: [docs/AGENT_GUIDE.md](docs/AGENT_GUIDE.md) · Skill: [.agents/skills/myclip/SKILL.md](.agents/skills/myclip/SKILL.md)

- Run `myclip doctor --json` first to inspect hardware, encoders, and models.
- Convert natural-language requests into validated `JobSpec` configs (`myclip clip <src> --prompt "..." --json` or `myclip run job.yaml --json`).
- Inside Gemini CLI, use `--brain gemini`, `--brain agent`, or `--brain heuristic`.
- Verify outputs with `myclip validate <outdir> --json`.
