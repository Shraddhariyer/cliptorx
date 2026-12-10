#!/usr/bin/env bash
# Non-admin one-command installer for Cliptorx (Linux & macOS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PROFILE="core"
DOWNLOAD_MODELS=0
SKIP_VERIFY=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="${2:-core}"; shift 2 ;;
    --profile=*) PROFILE="${1#*=}"; shift ;;
    --minimal) PROFILE="core"; shift ;;
    --download-models) DOWNLOAD_MODELS=1; shift ;;
    --skip-verify) SKIP_VERIFY=1; shift ;;
    *) shift ;;
  esac
done

case "$PROFILE" in
  core|studio|advanced|agent|full) ;;
  *) echo "Invalid profile '$PROFILE'. Choose: core, studio, advanced, agent, full"; exit 1 ;;
esac

echo "=== Cliptorx Installer (Unix | Profile: $PROFILE) ==="

find_python() {
  for cmd in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$cmd" >/dev/null 2>&1; then
      if "$cmd" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" 2>/dev/null; then
        command -v "$cmd"
        return 0
      fi
    fi
  done
  return 1
}

PY_EXE="$(find_python || true)"
if [ -z "$PY_EXE" ]; then
  echo "[MISSING] Python 3.10 - 3.14 not found."
  echo "Recovery: macOS -> brew install python@3.12 | Ubuntu/Debian -> sudo apt install python3 python3-venv"
  exit 1
fi

echo "[ok] Python $("$PY_EXE" -c 'import platform; print(platform.python_version())') ($PY_EXE)"

VENV_DIR="$ROOT/.venv"
VENV_PY="$VENV_DIR/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "Creating isolated user virtual environment at .venv ..."
  "$PY_EXE" -m venv "$VENV_DIR"
fi
echo "[ok] Virtual environment ready"

EXTRAS=""
if [ "$PROFILE" != "core" ]; then
  EXTRAS="[$PROFILE]"
fi

echo "Installing cliptorx$EXTRAS ..."
"$VENV_PY" -m pip install --upgrade pip --disable-pip-version-check --retries 8 --timeout 60 -q
if ! "$VENV_PY" -m pip install -e "$ROOT$EXTRAS" --disable-pip-version-check --retries 8 --timeout 60 -q; then
  echo "[ERROR] Package installation failed. Retry with:"
  echo "  $VENV_PY -m pip install --retries 15 --timeout 120 -e \"$ROOT$EXTRAS\""
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[WARN] ffmpeg not found. Recovery: brew install ffmpeg (macOS) or sudo apt install ffmpeg (Linux)"
fi
if ! command -v deno >/dev/null 2>&1 && ! command -v node >/dev/null 2>&1; then
  echo "[WARN] deno or node not found (only needed for YouTube URLs)."
fi

"$VENV_PY" -m cliptorx doctor
if [ "$DOWNLOAD_MODELS" -eq 1 ]; then
  "$VENV_PY" -m cliptorx setup --current-env --profile "$PROFILE" --download-models
fi
if [ "$SKIP_VERIFY" -eq 0 ]; then
  "$VENV_PY" -m cliptorx setup --verify-smoke
fi

echo ""
echo "READY ($PROFILE profile). Activate with: source .venv/bin/activate"
