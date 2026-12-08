#!/usr/bin/env bash
# Non-admin one-command installer for myclip (Linux & macOS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

MINIMAL=0
SKIP_VERIFY=0
for arg in "$@"; do
  case "$arg" in
    --minimal) MINIMAL=1 ;;
    --skip-verify) SKIP_VERIFY=1 ;;
  esac
done

echo "=== myclip Installer (Unix) ==="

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
  echo "macOS: brew install python@3.12 | Ubuntu/Debian: sudo apt install python3 python3-venv"
  exit 1
fi

echo "[ok] Python $("$PY_EXE" -c 'import platform; print(platform.python_version())') ($PY_EXE)"

VENV_DIR="$ROOT/.venv"
VENV_PY="$VENV_DIR/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "Creating isolated virtual environment at .venv ..."
  "$PY_EXE" -m venv "$VENV_DIR"
fi
echo "[ok] Virtual environment ready"

"$VENV_PY" -m pip install --upgrade pip -q
if [ "$MINIMAL" -eq 1 ]; then
  "$VENV_PY" -m pip install -e "$ROOT" -q
else
  "$VENV_PY" -m pip install -e "$ROOT[all]" -q
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[WARN] ffmpeg not found. Install via: brew install ffmpeg (macOS) or sudo apt install ffmpeg (Linux)"
fi
if ! command -v deno >/dev/null 2>&1 && ! command -v node >/dev/null 2>&1; then
  echo "[WARN] deno or node not found (needed for YouTube URLs). Install deno or nodejs."
fi

"$VENV_PY" -m myclip doctor
if [ "$SKIP_VERIFY" -eq 0 ]; then
  "$VENV_PY" -m myclip setup --verify-smoke
fi

echo ""
echo "READY. Activate with: source .venv/bin/activate"
echo "Try: myclip studio --open"
