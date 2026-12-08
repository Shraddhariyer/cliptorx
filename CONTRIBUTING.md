# Contributing to myclip

Thank you for helping improve `myclip`!

## Setup for Development

```bash
git clone https://github.com/your-username/myclip.git
cd myclip
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[all]"
```

## Running Tests & Linting

```bash
pytest -v
ruff check src tests
```

## Architecture Notes

- Keep transcription post-processing deterministic and well-tested in `src/myclip/transcribe.py` and `tests/test_transcribe.py`.
- Keep all caption presets non-overlapping and margin-safe in `src/myclip/subs.py`.
- All FFmpeg filtergraphs in `src/myclip/frame.py` and `src/myclip/produce.py` should be tested with real FFmpeg invocations on synthetic inputs where possible.
- Keep the Web Studio UI dependency-light (vanilla HTML/CSS/JS + FastAPI) so no separate frontend build step is required.
