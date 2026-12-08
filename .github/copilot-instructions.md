# myclip — GitHub Copilot Instructions

Follow the canonical agent guide in `docs/AGENT_GUIDE.md` and `.agents/skills/myclip/SKILL.md`.

- Use `myclip doctor --json` to inspect hardware, Whisper models, and FFmpeg encoders.
- Use `myclip clip <source> --prompt "<instruction>" --json` or `myclip run job.yaml --json` for automated clipping.
- Validate outputs using `myclip validate <project_dir> --json`.
- Run `pytest -v` and `ruff check src tests` before finalizing code changes.
