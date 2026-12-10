# Cliptorx — GitHub Copilot Instructions

Follow the canonical agent guide in `docs/AGENT_GUIDE.md` and `.agents/skills/cliptorx/SKILL.md`.

- Use `cliptorx doctor --json` to inspect hardware, Whisper models, and FFmpeg encoders.
- Use `cliptorx clip <source> --prompt "<instruction>" --json` or `cliptorx run job.yaml --json` for automated clipping.
- Validate outputs using `cliptorx validate <project_dir> --json`.
- Run `pytest -v` and `ruff check src tests` before finalizing code changes.
