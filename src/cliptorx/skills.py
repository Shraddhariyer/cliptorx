"""Portable cross-agent skill bundle installation, detection, upgrade, and MCP client config helpers."""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .common import Problem, read_json, write_json

SUPPORTED_AGENTS = (
    "antigravity",
    "claude",
    "codex",
    "cursor",
    "gemini",
    "copilot",
    "opencode",
)

INSTALL_MARKER = ".cliptorx-install.json"
LEGACY_INSTALL_MARKER = ".myclip-install.json"
MCP_SERVER_KEY = "cliptorx-mcp"


@dataclass(frozen=True)
class AgentTargetSpec:
    name: str
    display_name: str
    user_skill_rel: str
    project_skill_rel: str
    user_mcp_rel: str | None
    project_mcp_rel: str | None
    mcp_format: str  # json_mcpServers | json_vscode_servers | json_opencode | toml_codex
    docs_note: str


AGENT_SPECS: dict[str, AgentTargetSpec] = {
    "antigravity": AgentTargetSpec(
        name="antigravity",
        display_name="Google Antigravity",
        user_skill_rel=".gemini/antigravity/skills/cliptorx",
        project_skill_rel=".agents/skills/cliptorx",
        user_mcp_rel=".gemini/antigravity/mcp_config.json",
        project_mcp_rel=".agents/mcp_config.json",
        mcp_format="json_mcpServers",
        docs_note="Discovers .agents/skills/ (workspace) or ~/.gemini/antigravity/skills/ (user).",
    ),
    "claude": AgentTargetSpec(
        name="claude",
        display_name="Claude Code",
        user_skill_rel=".claude/skills/cliptorx",
        project_skill_rel=".claude/skills/cliptorx",
        user_mcp_rel=".claude.json",
        project_mcp_rel=".mcp.json",
        mcp_format="json_mcpServers_stdio",
        docs_note="Uses .claude/skills/ and project .mcp.json (or ~/.claude.json).",
    ),
    "codex": AgentTargetSpec(
        name="codex",
        display_name="OpenAI Codex",
        user_skill_rel=".codex/skills/cliptorx",
        project_skill_rel=".agents/skills/cliptorx",
        user_mcp_rel=".codex/config.toml",
        project_mcp_rel=".codex/config.toml",
        mcp_format="toml_codex",
        docs_note="Uses .agents/skills/ or $CODEX_HOME/skills/ and [mcp_servers.cliptorx-mcp] in config.toml.",
    ),
    "cursor": AgentTargetSpec(
        name="cursor",
        display_name="Cursor",
        user_skill_rel=".cursor/skills/cliptorx",
        project_skill_rel=".cursor/skills/cliptorx",
        user_mcp_rel=".cursor/mcp.json",
        project_mcp_rel=".cursor/mcp.json",
        mcp_format="json_mcpServers_stdio",
        docs_note="Discovers .cursor/skills/ or .agents/skills/ plus mcp.json.",
    ),
    "gemini": AgentTargetSpec(
        name="gemini",
        display_name="Gemini CLI",
        user_skill_rel=".gemini/skills/cliptorx",
        project_skill_rel=".gemini/skills/cliptorx",
        user_mcp_rel=".gemini/settings.json",
        project_mcp_rel=".gemini/settings.json",
        mcp_format="json_mcpServers",
        docs_note="Discovers .gemini/skills/ (or ~/.gemini/skills/) and mcpServers in settings.json.",
    ),
    "copilot": AgentTargetSpec(
        name="copilot",
        display_name="GitHub Copilot / VS Code",
        user_skill_rel=".copilot/skills/cliptorx",
        project_skill_rel=".github/skills/cliptorx",
        user_mcp_rel=None,
        project_mcp_rel=".vscode/mcp.json",
        mcp_format="json_vscode_servers",
        docs_note="Uses .github/skills/ or ~/.copilot/skills/ and .vscode/mcp.json.",
    ),
    "opencode": AgentTargetSpec(
        name="opencode",
        display_name="OpenCode",
        user_skill_rel=".config/opencode/skills/cliptorx",
        project_skill_rel=".opencode/skills/cliptorx",
        user_mcp_rel=".config/opencode/opencode.json",
        project_mcp_rel="opencode.json",
        mcp_format="json_opencode",
        docs_note="Uses .opencode/skills/, .agents/skills/, and opencode.json mcp.servers.",
    ),
}


def canonical_skill_source(root: Path | None = None) -> Path:
    """Locate canonical `.agents/skills/cliptorx` bundle inside repo or packaged root."""
    candidates: list[Path] = []
    if root is not None:
        candidates.append(Path(root) / ".agents" / "skills" / "cliptorx")
    pkg_parent = Path(__file__).resolve().parents[2]
    candidates.append(pkg_parent / ".agents" / "skills" / "cliptorx")
    candidates.append(Path(__file__).resolve().parent / "bundled_skill")
    for c in candidates:
        if (c / "SKILL.md").is_file():
            return c
    raise Problem("portable Cliptorx skill bundle (.agents/skills/cliptorx/SKILL.md) not found")


def resolve_safe_executable() -> dict[str, Any]:
    """Resolve verified local Python, `cliptorx`, and `cliptorx-mcp` executable paths safely."""
    py_path = Path(sys.executable).resolve()
    py_exe = str(py_path)
    scripts_dir = py_path.parent
    exe_candidates = [
        scripts_dir / ("cliptorx.exe" if os.name == "nt" else "cliptorx"),
    ]
    which_hit = shutil.which("cliptorx")
    if which_hit:
        exe_candidates.append(Path(which_hit).resolve())

    cli_exe: str | None = None
    for cand in exe_candidates:
        if cand.is_file():
            resolved = str(cand.resolve())
            if not any(bad in resolved for bad in ("\n", "\r", "\x00")):
                cli_exe = resolved
                break

    mcp_exe_cand = scripts_dir / ("cliptorx-mcp.exe" if os.name == "nt" else "cliptorx-mcp")
    mcp_exe = str(mcp_exe_cand.resolve()) if mcp_exe_cand.is_file() else shutil.which("cliptorx-mcp")

    return {
        "python": py_exe,
        "cli": cli_exe,
        "mcp_binary": mcp_exe,
        "mcp_command": py_exe,
        "mcp_args": ["-m", "cliptorx", "mcp"],
        "cli_display": cli_exe or f'"{py_exe}" -m cliptorx',
    }


def _parse_ver(raw: str) -> tuple[int, int, int, int]:
    """Parse version like `0.3.0`, `0.3.0b4`, `0.3.0-beta.4` -> comparable tuple."""
    m = re.match(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:(?:a|b|rc|-?beta\.?|-?alpha\.?)(\d*))?", str(raw or "0.0.0"), re.I)
    if not m:
        return (0, 0, 0, 0)
    tail = m.group(0).lower()
    pre_flag = 0 if any(t in tail for t in ("a", "b", "rc", "alpha", "beta")) else 1
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre_flag)


def check_version_compatibility(installed_ver: str | None, package_ver: str = __version__) -> dict[str, Any]:
    """Compare installed skill version against the running `cliptorx` package version."""
    if not installed_ver:
        return {"compatible": False, "upgrade_needed": True, "reason": "unversioned or legacy installation"}
    iv = _parse_ver(installed_ver)
    pv = _parse_ver(package_ver)
    same_minor = (iv[0], iv[1]) == (pv[0], pv[1])
    upgrade_needed = iv < pv
    return {
        "compatible": same_minor,
        "upgrade_needed": upgrade_needed,
        "installed_version": installed_ver,
        "package_version": package_ver,
        "reason": (
            "major/minor version mismatch"
            if not same_minor
            else ("older skill build installed" if upgrade_needed else "up to date")
        ),
    }


def _agent_base_dir(agent: str, scope: str, home: Path, project_dir: Path) -> tuple[Path, Path | None]:
    spec = AGENT_SPECS[agent]
    if scope == "user":
        if agent == "codex" and os.environ.get("CODEX_HOME"):
            codex_base = Path(os.environ["CODEX_HOME"]).expanduser()
            return codex_base / "skills" / "cliptorx", codex_base / "config.toml"
        skill_p = home / spec.user_skill_rel
        mcp_p = (home / spec.user_mcp_rel) if spec.user_mcp_rel else None
        return skill_p, mcp_p
    skill_p = project_dir / spec.project_skill_rel
    mcp_p = (project_dir / spec.project_mcp_rel) if spec.project_mcp_rel else None
    return skill_p, mcp_p


def _inspect_mcp_registered(mcp_path: Path | None, fmt: str) -> bool:
    if not mcp_path or not mcp_path.is_file():
        return False
    try:
        raw = mcp_path.read_text(encoding="utf-8", errors="ignore")
        if fmt == "toml_codex":
            return bool(re.search(rf"^\s*\[mcp_servers\.{re.escape(MCP_SERVER_KEY)}\]", raw, re.M))
        data = json.loads(raw)
        if not isinstance(data, dict):
            return False
        if fmt == "json_vscode_servers":
            return MCP_SERVER_KEY in (data.get("servers") or {})
        if fmt == "json_opencode":
            return MCP_SERVER_KEY in ((data.get("mcp") or {}).get("servers") or {})
        return MCP_SERVER_KEY in (data.get("mcpServers") or {})
    except Exception:
        return False


def detect_installations(
    agents: list[str] | None = None,
    scope: str = "all",
    home: Path | None = None,
    project_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Detect existing Cliptorx skill and MCP registrations across supported IDE agents."""
    home_p = (home or Path.home()).resolve()
    proj_p = (project_dir or Path.cwd()).resolve()
    chosen = list(agents or SUPPORTED_AGENTS)
    scopes = ("user", "project") if scope == "all" else (scope,)

    rows: list[dict[str, Any]] = []
    for agent in chosen:
        if agent not in AGENT_SPECS:
            raise Problem(f"unsupported agent '{agent}'. Choose from: {', '.join(SUPPORTED_AGENTS)}")
        spec = AGENT_SPECS[agent]
        for sc in scopes:
            skill_dir, mcp_file = _agent_base_dir(agent, sc, home_p, proj_p)
            marker_p = skill_dir / INSTALL_MARKER
            legacy_marker_p = skill_dir / LEGACY_INSTALL_MARKER
            skill_md = skill_dir / "SKILL.md"
            marker = read_json(marker_p, {}) if marker_p.is_file() else (read_json(legacy_marker_p, {}) if legacy_marker_p.is_file() else {})
            installed = skill_md.is_file()
            managed = marker_p.is_file() or legacy_marker_p.is_file()
            inst_ver = marker.get("version") if isinstance(marker, dict) else None
            compat = check_version_compatibility(inst_ver, __version__) if installed else None
            mcp_ok = _inspect_mcp_registered(mcp_file, spec.mcp_format)
            rows.append({
                "agent": agent,
                "display_name": spec.display_name,
                "scope": sc,
                "skill_dir": str(skill_dir),
                "installed": installed,
                "managed_by_cliptorx": managed,
                "installed_version": inst_ver,
                "compatibility": compat,
                "executable_recorded": marker.get("cli_display") if isinstance(marker, dict) else None,
                "mcp_config_path": str(mcp_file) if mcp_file else None,
                "mcp_registered": mcp_ok,
                "docs_note": spec.docs_note,
            })
    return rows


def _upsert_mcp_config(
    mcp_path: Path,
    fmt: str,
    command: str,
    args: list[str],
    dry_run: bool = False,
) -> dict[str, Any]:
    if mcp_path.is_file():
        bak = mcp_path.with_suffix(mcp_path.suffix + ".bak")
        if not dry_run:
            shutil.copy2(mcp_path, bak)
    if fmt == "toml_codex":
        raw = mcp_path.read_text(encoding="utf-8") if mcp_path.is_file() else ""
        clean = re.sub(
            rf"(?ms)^\[mcp_servers\.{re.escape(MCP_SERVER_KEY)}\]\r?\n(?:(?!\[).*(?:\r?\n|$))*",
            "",
            raw,
        ).rstrip()
        toml_args = json.dumps(args)
        toml_cmd = json.dumps(command)
        block = f"[mcp_servers.{MCP_SERVER_KEY}]\ncommand = {toml_cmd}\nargs = {toml_args}\n"
        new_raw = (clean + "\n\n" + block).lstrip()
        if not dry_run:
            mcp_path.parent.mkdir(parents=True, exist_ok=True)
            mcp_path.write_text(new_raw, encoding="utf-8")
        return {"path": str(mcp_path), "updated": True, "format": fmt, "server_key": MCP_SERVER_KEY}

    data: dict[str, Any] = {}
    if mcp_path.is_file():
        loaded = read_json(mcp_path)
        if not isinstance(loaded, dict):
            raise Problem(f"cannot merge MCP config into non-object JSON file: {mcp_path}")
        data = loaded

    if fmt == "json_vscode_servers":
        servers = data.setdefault("servers", {})
        servers[MCP_SERVER_KEY] = {"type": "stdio", "command": command, "args": args}
    elif fmt == "json_opencode":
        mcp_blk = data.setdefault("mcp", {})
        servers = mcp_blk.setdefault("servers", {})
        servers[MCP_SERVER_KEY] = {"command": command, "args": args, "enabled": True}
    elif fmt == "json_mcpServers_stdio":
        servers = data.setdefault("mcpServers", {})
        servers[MCP_SERVER_KEY] = {"type": "stdio", "command": command, "args": args}
    else:
        servers = data.setdefault("mcpServers", {})
        servers[MCP_SERVER_KEY] = {"command": command, "args": args}

    if not dry_run:
        write_json(mcp_path, data)
    return {"path": str(mcp_path), "updated": True, "format": fmt, "server_key": MCP_SERVER_KEY}


def _remove_mcp_entry(mcp_path: Path | None, fmt: str, dry_run: bool = False) -> bool:
    if not mcp_path or not mcp_path.is_file():
        return False
    if fmt == "toml_codex":
        raw = mcp_path.read_text(encoding="utf-8")
        new_raw = re.sub(
            rf"(?ms)^\[mcp_servers\.{re.escape(MCP_SERVER_KEY)}\]\r?\n(?:(?!\[).*(?:\r?\n|$))*",
            "",
            raw,
        ).strip() + "\n"
        if new_raw == raw:
            return False
        if not dry_run:
            mcp_path.write_text(new_raw, encoding="utf-8")
        return True
    data = read_json(mcp_path)
    if not isinstance(data, dict):
        return False
    removed = False
    if fmt == "json_vscode_servers" and isinstance(data.get("servers"), dict):
        removed = data["servers"].pop(MCP_SERVER_KEY, None) is not None
    elif fmt == "json_opencode" and isinstance((data.get("mcp") or {}).get("servers"), dict):
        removed = data["mcp"]["servers"].pop(MCP_SERVER_KEY, None) is not None
    elif isinstance(data.get("mcpServers"), dict):
        removed = data["mcpServers"].pop(MCP_SERVER_KEY, None) is not None
    if removed and not dry_run:
        write_json(mcp_path, data)
    return removed


def install_skill(
    agents: list[str] | None = None,
    scope: str = "user",
    home: Path | None = None,
    project_dir: Path | None = None,
    with_mcp: bool = False,
    force: bool = False,
    dry_run: bool = False,
    source_root: Path | None = None,
) -> dict[str, Any]:
    """Install or upgrade the portable Cliptorx skill bundle cleanly for requested IDE agents."""
    if scope not in ("user", "project"):
        raise Problem("scope must be 'user' or 'project'")
    chosen = list(agents or SUPPORTED_AGENTS)
    for a in chosen:
        if a not in AGENT_SPECS:
            raise Problem(f"unsupported agent '{a}'. Supported: {', '.join(SUPPORTED_AGENTS)}")

    src_bundle = canonical_skill_source(source_root)
    home_p = (home or Path.home()).resolve()
    proj_p = (project_dir or Path.cwd()).resolve()
    exe_info = resolve_safe_executable()

    results: list[dict[str, Any]] = []
    for agent in chosen:
        spec = AGENT_SPECS[agent]
        skill_dir, mcp_file = _agent_base_dir(agent, scope, home_p, proj_p)
        same_path = src_bundle.resolve() == skill_dir.resolve()
        if skill_dir.exists() and not same_path:
            marker = skill_dir / INSTALL_MARKER
            legacy_marker = skill_dir / LEGACY_INSTALL_MARKER
            if not marker.is_file() and not legacy_marker.is_file() and not force:
                raise Problem(
                    f"{skill_dir} exists without cliptorx install marker; pass --force to replace safely"
                )
        if not dry_run and not same_path:
            skill_dir.parent.mkdir(parents=True, exist_ok=True)
            if skill_dir.exists():
                shutil.rmtree(skill_dir)
            shutil.copytree(src_bundle, skill_dir)
            write_json(
                skill_dir / INSTALL_MARKER,
                {
                    "name": "cliptorx",
                    "version": __version__,
                    "agent": agent,
                    "scope": scope,
                    "installed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    **exe_info,
                },
            )
        elif not dry_run and same_path:
            write_json(
                skill_dir / INSTALL_MARKER,
                {
                    "name": "cliptorx",
                    "version": __version__,
                    "agent": agent,
                    "scope": scope,
                    "in_place_repo": True,
                    **exe_info,
                },
            )

        mcp_res = None
        if with_mcp and mcp_file is not None:
            mcp_res = _upsert_mcp_config(
                mcp_file,
                spec.mcp_format,
                exe_info["mcp_command"],
                exe_info["mcp_args"],
                dry_run=dry_run,
            )

        results.append({
            "agent": agent,
            "scope": scope,
            "skill_dir": str(skill_dir),
            "in_place_repo": same_path,
            "mcp": mcp_res,
            "executable": exe_info["cli_display"],
        })

    return {
        "ok": True,
        "dry_run": dry_run,
        "version": __version__,
        "executable": exe_info,
        "installed": results,
    }


def remove_skill(
    agents: list[str] | None = None,
    scope: str = "user",
    home: Path | None = None,
    project_dir: Path | None = None,
    remove_mcp: bool = False,
    dry_run: bool = False,
    source_root: Path | None = None,
) -> dict[str, Any]:
    """Safely uninstall Cliptorx skill directories (refuses deleting repo source bundle in-place)."""
    if scope not in ("user", "project"):
        raise Problem("scope must be 'user' or 'project'")
    chosen = list(agents or SUPPORTED_AGENTS)
    src_bundle = canonical_skill_source(source_root)
    home_p = (home or Path.home()).resolve()
    proj_p = (project_dir or Path.cwd()).resolve()

    removed_list: list[dict[str, Any]] = []
    for agent in chosen:
        if agent not in AGENT_SPECS:
            raise Problem(f"unsupported agent '{agent}'")
        spec = AGENT_SPECS[agent]
        skill_dir, mcp_file = _agent_base_dir(agent, scope, home_p, proj_p)
        same_path = src_bundle.resolve() == skill_dir.resolve()
        skill_removed = False
        if skill_dir.exists() and not same_path:
            if not dry_run:
                shutil.rmtree(skill_dir)
            skill_removed = True
        elif same_path and (skill_dir / INSTALL_MARKER).is_file():
            if not dry_run:
                (skill_dir / INSTALL_MARKER).unlink(missing_ok=True)
            skill_removed = True
        mcp_removed = _remove_mcp_entry(mcp_file, spec.mcp_format, dry_run=dry_run) if remove_mcp else False
        removed_list.append({
            "agent": agent,
            "scope": scope,
            "skill_dir": str(skill_dir),
            "skill_removed": skill_removed,
            "mcp_removed": mcp_removed,
        })
    return {"ok": True, "dry_run": dry_run, "removed": removed_list}


def export_skill_bundle(out_dir: Path | None = None, root: Path | None = None) -> tuple[Path, Path]:
    """Package standalone portable `cliptorx-skill-v<version>.zip` + `.sha256`."""
    import hashlib

    src = canonical_skill_source(root)
    dest_dir = out_dir or ((root or Path(__file__).resolve().parents[2]) / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = f"cliptorx-skill-v{__version__}"
    zip_path = dest_dir / f"{stem}.zip"

    files = sorted(
        (p for p in src.rglob("*") if p.is_file() and p.name not in (INSTALL_MARKER, LEGACY_INSTALL_MARKER)),
        key=lambda p: p.relative_to(src).as_posix(),
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            rel = file_path.relative_to(src).as_posix()
            zi = zipfile.ZipInfo(f"cliptorx/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, file_path.read_bytes())

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sha_file = dest_dir / f"{zip_path.name}.sha256"
    sha_file.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    return zip_path, sha_file
