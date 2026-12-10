"""AI moment-picking backends: coding-agent CLIs, Ollama (local), OpenAI-compatible APIs, agent mode, and offline heuristic."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from .common import Problem

CLI_ORDER = ("claude", "codex", "gemini", "opencode")

HOST_HINTS = {
    "claude": ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"),
    "codex": ("CODEX_SANDBOX", "CODEX_MANAGED_BY_NPM", "CODEX_HOME"),
    "gemini": ("GEMINI_CLI",),
    "opencode": ("OPENCODE", "OPENCODE_BIN_PATH"),
}

TIMEOUT = 900


class NeedAgent(Exception):
    """Agent mode: prompt files are waiting for answer files."""

    def __init__(self, waiting):
        super().__init__(f"{len(waiting)} part(s) waiting for answers")
        self.waiting = waiting


class SignedOut(Problem):
    """The selected CLI backend is installed but not signed in."""


def ollama_available(host: str | None = None) -> bool:
    base = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def choose(wanted: str = "auto") -> str:
    if wanted and wanted != "auto":
        if wanted in CLI_ORDER and not shutil.which(wanted):
            raise Problem(
                f"--brain {wanted}: '{wanted}' is not installed or not on PATH. "
                "Use --brain ollama, --brain openai, --brain heuristic, or --brain agent."
            )
        if wanted == "openai" and not os.environ.get("OPENAI_API_KEY"):
            raise Problem("--brain openai requires OPENAI_API_KEY in your environment.")
        return wanted

    # Prefer the host agent CLI when running inside one
    for name, hints in HOST_HINTS.items():
        if any(os.environ.get(h) for h in hints) and shutil.which(name):
            return name
    for name in CLI_ORDER:
        if shutil.which(name):
            return name
    if ollama_available():
        return "ollama"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if any(os.environ.get(h) for hints in HOST_HINTS.values() for h in hints):
        return "agent"
    return "heuristic"


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
        env.pop(key, None)
    env["NO_COLOR"] = "1"
    return env


def _call_cli(cmd: list[str], stdin_text: str | None = None, cwd: str | None = None) -> str:
    exe = shutil.which(cmd[0]) or cmd[0]
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
            env=_child_env(),
            cwd=cwd,
        )
    except subprocess.TimeoutExpired as exc:
        raise Problem(f"{cmd[0]} did not answer within {TIMEOUT // 60} min") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        text = " | ".join(detail[-4:])[:400]
        low = text.lower()
        if any(
            k in low
            for k in (
                "authenticate", "login", "log in", "oauth", "unauthorized",
                "api key", "credentials", "not logged",
            )
        ):
            raise SignedOut(
                f"the {cmd[0]} CLI is not signed in ({text[:160]}). "
                f"Sign in once by running `{cmd[0]}`, or use --brain ollama / --brain heuristic."
            )
        raise Problem(f"{cmd[0]} failed: " + text)
    return proc.stdout


def _call_ollama(prompt: str, model: str | None = None) -> str:
    base = (os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
    chosen_model = model or os.environ.get("CLIPTORX_OLLAMA_MODEL") or os.environ.get("MYCLIP_OLLAMA_MODEL") or "qwen2.5:7b"
    payload = json.dumps({
        "model": chosen_model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return str(data.get("response") or "")
    except urllib.error.URLError as exc:
        raise Problem(f"Ollama request failed ({exc.reason}). Is `ollama serve` running?") from exc


def _call_openai(prompt: str, model: str | None = None) -> str:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise Problem("OPENAI_API_KEY is not set.")
    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    chosen_model = model or os.environ.get("CLIPTORX_OPENAI_MODEL") or os.environ.get("MYCLIP_OPENAI_MODEL") or "gpt-4o-mini"
    payload = json.dumps({
        "model": chosen_model,
        "messages": [
            {"role": "system", "content": "Reply with only a valid JSON array matching the instructions."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return str(data["choices"][0]["message"]["content"] or "")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise Problem(f"OpenAI API error {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise Problem(f"OpenAI API connection failed: {exc.reason}") from exc


def ask(brain: str, prompt: str, model: str | None = None, scratch: Path | None = None, cfg: dict | None = None) -> str:
    """Send a single highlight-picking prompt to the selected backend and return raw response text."""
    scratch = scratch or Path(tempfile.gettempdir())
    cfg = cfg or {}
    if brain == "claude":
        return _call_cli(["claude", "-p", *(["--model", model] if model else [])], prompt)
    if brain == "codex":
        out = scratch / f"codex_reply_{os.getpid()}_{id(prompt)}.txt"
        _call_cli(
            [
                "codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only",
                "--color", "never", "--output-last-message", str(out),
                *(["-m", model] if model else []), "-",
            ],
            prompt,
            cwd=str(scratch),
        )
        try:
            return out.read_text(encoding="utf-8")
        finally:
            out.unlink(missing_ok=True)
    if brain == "gemini":
        return _call_cli(
            [
                "gemini", *(["-m", model] if model else []), "-p",
                "Follow the instructions in the text above and reply with only the JSON array",
            ],
            prompt,
            cwd=str(scratch),
        )
    if brain == "opencode":
        task = scratch / f"opencode_task_{os.getpid()}_{id(prompt)}.txt"
        task.write_text(prompt, encoding="utf-8")
        try:
            return _call_cli(
                [
                    "opencode", "run", *(["-m", model] if model else []),
                    f"Read the file {task} and do exactly what it asks. "
                    "Reply with only the JSON array it asks for",
                ],
                cwd=str(scratch),
            )
        finally:
            task.unlink(missing_ok=True)
    if brain == "ollama":
        return _call_ollama(prompt, model or cfg.get("ollama_model"))
    if brain == "openai":
        return _call_openai(prompt, model or cfg.get("openai_model"))
    raise Problem(f"unknown brain '{brain}'")
